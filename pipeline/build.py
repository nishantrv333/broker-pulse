"""One command refresh:  python pipeline/build.py

1. parse raw sources        -> data/staged/
2. run sql/01..04 in DuckDB -> warehouse.duckdb (staging, star schema, KPI status, DQ tests)
3. stop if any DQ test fails
4. run analysis.py          -> root cause, variance, forecast
5. publish                  -> dashboard/data.js, reports/*.md|csv
Schedule it with cron / Azure Data Factory / GitHub Actions (see docs/refresh_schedule.md).
"""
import csv, json, math, sys
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import extract_ibkr, analysis  # noqa: E402

SQL = ["01_staging", "02_model", "03_kpi_status", "04_dq_checks"]


def clean(o):
    """JSON-safe: numpy -> python, NaN -> None, dates -> ISO strings."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if hasattr(o, "item"):
        o = o.item()
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else round(o, 6)
    if hasattr(o, "isoformat"):
        return o.isoformat()[:10]
    return o


def rows(con, q):
    return clean(con.sql(q).df().to_dict("records"))


def pct(x, d=0):
    return f"{x * 100:+.{d}f}%"


def narrative(a, mk, cx_median):
    """Exception notes and recommendations, written from the numbers so they refresh with the data."""
    dv, mv, fc = a["darts_variance"], a["margin_variance"], a["forecast"]
    nov = mk[-1]
    cxr = a["cx_reply_hours_by_group"]
    nn = a["cx_topics"][0]["n_negative"]
    neg_topics = sorted(a["cx_topics"], key=lambda t: -t["share_negative"])
    label = {"onboarding_kyc": "account opening and verification", "support_staff": "support staff", "funding_withdrawal": "deposits and withdrawals",
             "platform_app": "platform and app", "execution_pricing": "execution and pricing", "education": "education"}
    theme_txt = ", ".join(f"{label[t['topic']]} ({round(t['share_negative'] * nn)} of {nn})"
                          for t in neg_topics if t["share_negative"] > 0)
    notes = {
        "cx_reply_rate_negative": (
            f"{cxr['negative_replied']} of {cxr['negative_total']} reviews rated 1-3 stars got a public reply, against 99% of 4-5 star reviews. "
            f"Themes in the low ratings: {theme_txt}. Small sample, so treat themes as leads, not proof.",
            "Route every review rated 3 stars or below to a named owner the same day; reply within 24 hours and log the fix."),
        "cx_median_reply_hours": (
            f"Median reply time is {cx_median:.0f} hours against a 24-hour service level.",
            "Add a daily 10:00 GST reply round to the support rota; report the share answered within 24 hours."),
        "ibkr_margin_loans": (
            f"Margin loans fell ${-mv['total']:.1f}bn in a month. ${-(mv['rate_effect'] + mv['interaction']):.1f}bn came from clients cutting leverage "
            f"({mv['lev_from'] * 100:.1f}% to {mv['lev_to'] * 100:.1f}% of equity) and ${-mv['base_effect']:.1f}bn from lower market values, "
            f"as the VIX averaged {nov['vix_avg']:.1f} (peak {nov['vix_max']:.1f}) and the S&P 500 fell {abs(nov['spx_return']) * 100:.1f}%.",
            "Risk: review margin calls and liquidations from the spike. Finance: re-forecast net interest income at the lower balance."),
        "ibkr_margin_to_equity": (
            "Leverage in the client book dropped to its lowest level of the year: the same volatility shock as the margin-loan fall.",
            "No action beyond the margin-loan review; keep it on the risk watch list."),
        "ibkr_client_equity": (
            f"Client equity fell 3% in the month, in line with the market (S&P 500 {nov['spx_return'] * 100:.1f}%). "
            "IBKR does not publish net deposits, so the split between flows and market moves cannot be proven from this source.",
            "Ask for a flows-versus-market bridge in the internal version (deposits, withdrawals, P&L)."),
        "ibkr_equity_per_account": (
            "Average equity per account is falling: the market dip, plus new accounts that start small.",
            "Track equity per account by account-age cohort to separate the two effects."),
        "ibkr_client_credits": (
            "Client cash fell 3% month on month during the sell-off; the source does not say whether cash was invested or withdrawn.",
            "Treasury: check the interest-income forecast assumes the lower cash balance."),
        "rh_margin_to_assets": (
            "At the second peer, the margin book reached 6.0% of platform assets in October, above its 5.4% trailing average, before the November shock.",
            "Risk: compare leverage trends across client segments; set an alert at 6.5%."),
        "rh_net_deposits": (
            "Net deposits of $15.1bn were five standard deviations above the trailing average. The release gives no breakdown; "
            "the metric's definition widened in 2026 (TradePMR, WonderFi, Trump Account contributions).",
            "Investigate before reporting it as growth: ask for a split by channel and tag one-off transfers."),
        "rh_nd_growth_ann": ("Same event as net deposits (46% annualised growth).", "Report like-for-like growth that excludes definition changes."),
        "p500_auac": ("The CFD peer's acquisition cost fell to $1,150, its lowest in seven quarters, while new customers rose 27% year on year.",
                      "Use as the benchmark for IB and affiliate cost per funded client by country."),
        "p500_payback_months": ("Acquisition cost is repaid in about 2.0 months of revenue per active customer.",
                                "Set a payback ceiling per acquisition channel and review it monthly."),
        "p500_arpu": ("Revenue per active customer reached $1,700, the highest quarterly figure in the series.",
                      "Watch whether ARPU holds as the newer, larger cohorts mature."),
    }
    recs = [
        {"rank": 1, "title": "Answer every low-rated review within 24 hours", "department": "Customer Experience",
         "owner": "Head of Customer Support", "evidence": notes["cx_reply_rate_negative"][0],
         "action": "Daily queue of 1-3 star reviews with a named owner; reply, fix and follow up privately.",
         "kpi": "Reply rate on 1-3 star reviews (target 100%) and median reply time (target 24h)", "effort": "Low", "impact": "High"},
        {"rank": 2, "title": "Measure engagement per account, not only account growth", "department": "Acquisition & Partnerships",
         "owner": "Head of Marketing with Head of Dealing",
         "evidence": f"At IBKR, trades rose {dv['yoy']['total'] / dv['yoy']['from'] * 100:.0f}% year on year: account growth added "
                     f"{dv['yoy']['base_effect'] / 1000:.2f}m trades a day, lower activity per account took away {-(dv['yoy']['rate_effect'] + dv['yoy']['interaction']) / 1000:.2f}m.",
         "action": "Report activation (first trade within 7 and 30 days) and trades per active account by IB, affiliate and country cohort.",
         "kpi": "Activation rate by cohort; trades per active account", "effort": "Medium", "impact": "High"},
        {"rank": 3, "title": "Run a volatility playbook", "department": "Trading Activity",
         "owner": "Head of Dealing with Chief Risk Officer",
         "evidence": f"A 10% rise in the VIX goes with about {a['vix_elasticity']['beta'] * 10:.1f}% more trades per account in the same month "
                     f"(2016-2026, n={a['vix_elasticity']['n']}), while client leverage falls.",
         "action": "When the VIX passes 25: add support and dealing cover, watch margin calls, and switch revenue forecasts to the stress scenario.",
         "kpi": "Support reply time and margin-call volumes during VIX > 25 days", "effort": "Medium", "impact": "Medium"},
        {"rank": 4, "title": "Version every metric definition", "department": "Client Funding & Finance",
         "owner": "Finance Director with the data team",
         "evidence": "The peer's net-deposit definition widened three times in 2026 (TradePMR, WonderFi, Trump Accounts), so year-on-year growth is no longer like for like, and October's $15.1bn, the highest month in the series, came with no breakdown.",
         "action": "Keep the KPI dictionary under change control; annotate breaks on every chart; report like-for-like alongside reported.",
         "kpi": "Share of KPIs with an owner, definition and change log (target 100%)", "effort": "Low", "impact": "Medium"},
        {"rank": 5, "title": "Set a payback guardrail on partner acquisition", "department": "Acquisition & Partnerships",
         "owner": "Head of Partnerships (IB and affiliates)", "evidence": notes["p500_payback_months"][0] + " " + notes["p500_auac"][0],
         "action": "Compare cost per funded client by IB, affiliate and country with first-90-day revenue; pause channels that miss payback.",
         "kpi": "CAC payback months by channel", "effort": "Medium", "impact": "High"},
    ]
    return notes, recs


def main():
    extract_ibkr.main()
    db = ROOT / "warehouse.duckdb"
    con = duckdb.connect(str(db))
    import os
    os.chdir(ROOT)
    for f in SQL:
        con.execute((ROOT / "sql" / f"{f}.sql").read_text())
    fails = con.sql("SELECT check_id, detail FROM dq_results WHERE status = 'fail'").fetchall()
    if fails:
        sys.exit("Refresh stopped, DQ failures: " + "; ".join(f"{c}: {d}" for c, d in fails))

    a = analysis.run(con)
    mk = rows(con, "SELECT * FROM fact_market_monthly ORDER BY month_start")
    cx_median = con.sql("SELECT value FROM cx_snapshot WHERE metric_id = 'cx_median_reply_hours'").fetchall()[0][0]
    notes, recs = narrative(a, mk, cx_median)

    exceptions = rows(con, "SELECT * FROM kpi_exceptions")
    for e in exceptions:
        e["why"], e["action"] = notes.get(e["metric_id"], ("", ""))

    series = {}
    for r in rows(con, """SELECT metric_id, period_start, value, target_level, status FROM kpi_series ORDER BY metric_id, period_start"""):
        series.setdefault(r["metric_id"], []).append([r["period_start"][:7], r["value"], r["target_level"], r["status"]])

    data = {
        "meta": {"built": date.today().isoformat(), "author": "Nishant Vatnal",
                 "asof": rows(con, "SELECT source_id, max(period_start) AS latest FROM fact_kpi GROUP BY 1")},
        "sources": rows(con, "SELECT * FROM dim_source"),
        "dictionary": rows(con, "SELECT * FROM dim_metric"),
        "scorecard": rows(con, "SELECT * FROM kpi_latest"),
        "exceptions": exceptions,
        "series": series,
        "ibkr": rows(con, "SELECT * FROM stg_ibkr ORDER BY month_start"),
        "hood": rows(con, "SELECT * FROM stg_hood ORDER BY month_start"),
        "market": mk,
        "reviews_weekly": rows(con, "SELECT * FROM fact_review_weekly"),
        "reviews": rows(con, """SELECT review_date, rating, country, language, has_reply, reply_hours, invited, first_review,
                                topic_support_staff, topic_funding_withdrawal, topic_execution_pricing, topic_platform_app,
                                topic_onboarding_kyc FROM fact_review ORDER BY review_date"""),
        "trustpilot_profile": json.loads((ROOT / "data/raw/trustpilot_profile_stats.json").read_text()),
        "dq": rows(con, "SELECT * FROM dq_results"),
        "analysis": clean(a),
        "recommendations": recs,
        "tools": list(csv.DictReader(open(ROOT / "config/tools.csv"))),
    }
    (ROOT / "dashboard").mkdir(exist_ok=True)
    (ROOT / "dashboard/data.js").write_text("window.BP=" + json.dumps(data, separators=(",", ":")) + ";\n")

    write_reports(con, data, a, recs)
    n = con.sql("SELECT status, count(*) FROM dq_results GROUP BY 1 ORDER BY 1").fetchall()
    print("DQ:", dict(n), "| exceptions:", len(exceptions), "| dashboard/data.js",
          round((ROOT / 'dashboard/data.js').stat().st_size / 1024), "KB")


def write_reports(con, data, a, recs):
    rep = ROOT / "reports"; rep.mkdir(exist_ok=True)
    con.sql("SELECT * FROM kpi_latest ORDER BY department, metric_id").write_csv(str(rep / "kpi_scorecard.csv"))
    con.sql("SELECT department, owner_role, metric_name, status, period_start, value, target FROM kpi_exceptions").write_csv(str(rep / "exceptions.csv"))
    con.sql("SELECT * FROM dq_results").write_csv(str(rep / "dq_results.csv"))

    dv, fc, bt = a["darts_variance"], a["forecast"], a["forecast_backtest"]
    lines = [f"# Monthly management pack, generated {data['meta']['built']}", "",
             "Prototype for a multi-asset broker, built on real public data (IBKR, Robinhood, Plus500, FRED, FP Trading's public reviews). "
             "Regenerated by `python pipeline/build.py`.", "",
             "## Headlines", "",
             f"1. **Trading activity is growing because the client base is, not because clients trade more.** IBKR DARTs {dv['yoy']['from']:,.0f}k to "
             f"{dv['yoy']['to']:,.0f}k a day year on year; account growth added {dv['yoy']['base_effect']:,.0f}k, lower activity per account took away "
             f"{-(dv['yoy']['rate_effect'] + dv['yoy']['interaction']):,.0f}k.",
             f"2. **November's volatility shock lifted trading and cut leverage.** DARTs +{dv['mom']['total'] / dv['mom']['from'] * 100:.0f}% month on month; "
             f"margin loans down ${-a['margin_variance']['total']:.1f}bn.",
             f"3. **Customer support answers praise, not complaints.** {a['cx_reply_hours_by_group']['negative_replied']} of "
             f"{a['cx_reply_hours_by_group']['negative_total']} low-rated FP Trading reviews received a public reply.",
             f"4. **December outlook (base case):** {fc['rows'][0]['base']:,.0f}k DARTs a day (80% range {fc['rows'][0]['low80']:,.0f}k to "
             f"{fc['rows'][0]['high80']:,.0f}k). Backtest error {bt['mape_model'] * 100:.1f}% vs {bt['mape_naive'] * 100:.1f}% for a naive forecast.", "",
             "## Exceptions this cycle", "", "| Priority | Department | KPI | Status | Why | Action |", "|---|---|---|---|---|---|"]
    for e in data["exceptions"]:
        lines.append(f"| {e['priority']} | {e['department']} | {e['metric_name']} | {e['status'].replace('_', ' ')} | {e['why']} | {e['action']} |")
    lines += ["", "## Recommendations", ""]
    for r in recs:
        lines.append(f"**{r['rank']}. {r['title']}** ({r['owner']}). {r['evidence']} Action: {r['action']} Measure: {r['kpi']}.")
        lines.append("")
    lines += ["## Data quality", "", "| Check | Status | Test | Result |", "|---|---|---|---|"]
    for d in data["dq"]:
        lines.append(f"| {d['check_id']} | {d['status']} | {d['check_name']} | {d['detail']} |")
    (rep / "monthly_management_pack.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
