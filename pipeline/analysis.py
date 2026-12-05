"""Root-cause, variance and forecast analysis on top of the warehouse (warehouse.duckdb).

Returns a dict that build.py writes into the dashboard data and the management pack.
Methods are deliberately simple and explainable: base x rate variance decomposition,
log-log OLS elasticities, and an OLS forecast backtested against a naive benchmark.
"""
import numpy as np
import pandas as pd


def ols(y, X):
    X = np.column_stack([np.ones(len(y)), X])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    r2 = 1 - resid.var() / y.var()
    n, k = X.shape
    se = np.sqrt(np.diag(resid.var(ddof=k) * np.linalg.inv(X.T @ X)))
    return beta, se, r2, resid


def base_rate_decomposition(b0, r0, b1, r1):
    """Change in (base x rate) split into base effect, rate effect and interaction."""
    return {"base_effect": (b1 - b0) * r0, "rate_effect": b0 * (r1 - r0),
            "interaction": (b1 - b0) * (r1 - r0), "total": b1 * r1 - b0 * r0}


def run(con):
    ib = con.sql("SELECT * FROM stg_ibkr ORDER BY month_start").df()
    mk = con.sql("SELECT * FROM fact_market_monthly ORDER BY month_start").df()
    hood = con.sql("SELECT * FROM stg_hood ORDER BY month_start").df()
    p5 = con.sql("SELECT * FROM stg_plus500 WHERE period_type='quarter' ORDER BY period").df()
    rv = con.sql("SELECT * FROM fact_review").df()
    out = {}

    # 1. Why did trading activity change? DARTs = accounts x trades per account ----------------
    ib["rate"] = ib.darts_k / ib.total_accounts_k
    last, prev, ly = ib.iloc[-1], ib.iloc[-2], ib.iloc[-13]
    out["darts_variance"] = {
        "period": str(last.month_start)[:7],
        "yoy": {**base_rate_decomposition(ly.total_accounts_k, ly.rate, last.total_accounts_k, last.rate),
                "from": float(ly.darts_k), "to": float(last.darts_k), "compare": str(ly.month_start)[:7]},
        "mom": {**base_rate_decomposition(prev.total_accounts_k, prev.rate, last.total_accounts_k, last.rate),
                "from": float(prev.darts_k), "to": float(last.darts_k), "compare": str(prev.month_start)[:7]},
    }
    # rolling yearly decomposition for the chart: each month vs same month a year earlier
    rows = []
    for i in range(12, len(ib)):
        a, b = ib.iloc[i - 12], ib.iloc[i]
        d = base_rate_decomposition(a.total_accounts_k, a.rate, b.total_accounts_k, b.rate)
        rows.append({"m": str(b.month_start)[:7], "base": d["base_effect"], "rate": d["rate_effect"] + d["interaction"],
                     "total": d["total"]})
    out["darts_variance_series"] = rows

    # 2. Margin loans: market value effect vs deleveraging (margin = equity x leverage ratio) -----
    lev0, lev1 = prev.margin_loans_bn / prev.client_equity_bn, last.margin_loans_bn / last.client_equity_bn
    out["margin_variance"] = {**base_rate_decomposition(prev.client_equity_bn, lev0, last.client_equity_bn, lev1),
                              "from": float(prev.margin_loans_bn), "to": float(last.margin_loans_bn),
                              "lev_from": float(lev0), "lev_to": float(lev1)}

    # 3. Volatility elasticity of engagement: dlog(trades per account) on dlog(VIX) ------------
    j = ib.merge(mk, on="month_start").dropna(subset=["vix_avg"])
    dy = np.diff(np.log(j.rate.values)); dx = np.diff(np.log(j.vix_avg.values))
    beta, se, r2, _ = ols(dy, dx)
    out["vix_elasticity"] = {"beta": float(beta[1]), "se": float(se[1]), "r2": float(r2), "n": int(len(dy)),
                             "from": str(j.month_start.iloc[0])[:7], "to": str(j.month_start.iloc[-1])[:7]}
    out["vix_scatter"] = [{"m": str(m)[:7], "x": float(x), "y": float(y)} for m, x, y in zip(j.month_start.iloc[1:], dx, dy)]
    # same idea for margin leverage
    lv = np.diff(np.log((j.margin_loans_bn / j.client_equity_bn).values))
    b2, se2, r22, _ = ols(lv, dx)
    out["vix_leverage_elasticity"] = {"beta": float(b2[1]), "se": float(se2[1]), "r2": float(r22), "n": int(len(lv))}

    # crypto activity vs bitcoin volatility (Robinhood, 18 months)
    h = hood.merge(mk, on="month_start").dropna(subset=["btc_vol"])
    c = np.corrcoef(np.log(h.crypto_volume_bn), np.log(h.btc_vol))[0, 1]
    out["crypto_vs_btcvol"] = {"corr_log": float(c), "n": int(len(h))}
    eq = np.corrcoef(np.log(h.options_contracts_m), np.log(h.vix_avg))[0, 1]
    out["options_vs_vix_hood"] = {"corr_log": float(eq), "n": int(len(h))}

    # 4. Forecast DARTs for the next 3 months -------------------------------------------------
    # Engagement model, fitted on 2017-01 onward:
    #   log(rate_t) = a + rho*log(rate_t-1) + b0*log(VIX_t) + b1*log(VIX_t-1) + January + December
    # Activity is persistent (rho), reacts to changes in volatility (b0, b1) and has a January
    # lift and a December dip. Accounts are projected at the last 6 months' net-new run-rate.
    f = j[j.month_start >= pd.Timestamp("2016-12-01")].copy().reset_index(drop=True)
    f["lr"] = np.log(f.rate); f["lv"] = np.log(f.vix_avg)
    f["lr1"] = f.lr.shift(1); f["lv1"] = f.lv.shift(1); f["mo"] = f.month_start.dt.month
    f = f.dropna(subset=["lr1"]).reset_index(drop=True)

    def X(lr1, lv, lv1, mo):
        return np.column_stack([np.ones(len(lr1)), lr1, lv, lv1, (mo == 1) * 1.0, (mo == 12) * 1.0])

    def fit(df):
        b, *_ = np.linalg.lstsq(X(df.lr1.values, df.lv.values, df.lv1.values, df.mo.values), df.lr.values, rcond=None)
        res = df.lr.values - X(df.lr1.values, df.lv.values, df.lv1.values, df.mo.values) @ b
        return b, res.std(ddof=6)

    # backtest: 1-step-ahead over the last 12 months (that month's average VIX treated as known)
    errs_m, errs_n, bt = [], [], []
    for k in range(len(f) - 12, len(f)):
        b_k, _ = fit(f.iloc[:k])
        t = f.iloc[k]
        d_hat = float(np.exp(X(np.r_[t.lr1], np.r_[t.lv], np.r_[t.lv1], np.r_[t.mo]) @ b_k)[0] * t.total_accounts_k)
        naive = float(f.darts_k.iloc[k - 1])
        errs_m.append(abs(d_hat / t.darts_k - 1)); errs_n.append(abs(naive / t.darts_k - 1))
        bt.append({"m": str(t.month_start)[:7], "actual": float(t.darts_k), "model": d_hat, "naive": naive})
    out["forecast_backtest"] = {"mape_model": float(np.mean(errs_m)), "mape_naive": float(np.mean(errs_n)), "rows": bt}

    b, sd = fit(f)
    run_rate = float(ib.net_new_accounts_k.tail(6).mean())
    last_acc = float(last.total_accounts_k)
    vix_now = float(mk.vix_avg.iloc[-1])
    scen = {"calm": 15.0, "base": float(mk.vix_avg.tail(12).mean()), "stress": 30.0}
    future = [{"m": (pd.Timestamp(last.month_start) + pd.DateOffset(months=h_)).strftime("%Y-%m"),
               "accounts_k": last_acc + run_rate * h_} for h_ in range(1, 4)]
    for name, v in scen.items():
        lr_prev, lv_prev, var = float(np.log(last.rate)), float(np.log(vix_now)), 0.0
        for h_, row in enumerate(future, start=1):
            mo = int(row["m"][5:])
            mu = float((X(np.r_[lr_prev], np.r_[np.log(v)], np.r_[lv_prev], np.r_[mo]) @ b)[0])
            var = var * b[1] ** 2 + sd ** 2               # forecast error grows with the horizon
            row[name] = float(np.exp(mu) * row["accounts_k"])
            if name == "base":
                row["low80"] = float(np.exp(mu - 1.2816 * np.sqrt(var)) * row["accounts_k"])
                row["high80"] = float(np.exp(mu + 1.2816 * np.sqrt(var)) * row["accounts_k"])
            lr_prev, lv_prev = mu, float(np.log(v))
    out["forecast"] = {"rows": future, "scenario_vix": scen, "coef": {"persistence": float(b[1]), "vix": float(b[2]),
                       "vix_lag": float(b[3]), "january": float(b[4]), "december": float(b[5])},
                       "net_new_run_rate_k": run_rate, "last_vix": vix_now, "fit_from": str(f.month_start.iloc[0])[:7],
                       "history": [{"m": str(m)[:7], "darts": float(d)} for m, d in zip(ib.month_start.tail(24), ib.darts_k.tail(24))]}

    # 5. Customer experience: where the reply process breaks ---------------------------------
    asof = rv.published_utc.max().normalize()
    matured = rv[rv.published_utc <= asof - pd.Timedelta(hours=72)]
    by_star = matured.groupby("rating").agg(reviews=("rating", "size"), replied=("has_reply", "mean")).reset_index()
    out["cx_reply_by_star"] = by_star.to_dict("records")
    out["cx_reply_hours_by_group"] = {
        "positive_median_h": float(rv[(rv.rating >= 4) & (rv.has_reply == 1)].reply_hours.median()),
        "negative_replied": int(rv[(rv.rating <= 3) & (rv.has_reply == 1)].shape[0]),
        "negative_total": int((matured.rating <= 3).sum())}
    ctry = rv.groupby("country").agg(reviews=("rating", "size"), avg=("rating", "mean"), reply=("has_reply", "mean"),
                                    neg=("is_negative", "mean")).reset_index().sort_values("reviews", ascending=False)
    out["cx_by_country"] = ctry.to_dict("records")
    topics = [c for c in rv.columns if c.startswith("topic_")]
    out["cx_topics"] = [{"topic": t.replace("topic_", ""), "share_all": float(rv[t].mean()),
                         "share_negative": float(rv[rv.is_negative][t].mean()), "n_negative": int(rv.is_negative.sum())} for t in topics]
    out["cx_invited_share"] = float(rv.invited.mean())
    out["cx_first_review_share"] = float(rv.first_review.mean())

    # 6. Acquisition efficiency at the CFD peer ---------------------------------------------
    p5["payback"] = p5.auac_usd / (p5.arpu_usd / 3)
    p5["acq_spend_musd"] = p5.auac_usd * p5.new_customers / 1e6
    out["p500"] = p5[["period", "new_customers", "auac_usd", "arpu_usd", "active_customers", "revenue_musd",
                      "ebitda_musd", "payback", "acq_spend_musd"]].to_dict("records")
    return out
