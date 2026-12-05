"""Render the short FP Trading presentation page from the same numbers as the dashboard.
Run after pipeline/build.py:  python presentation/build_presentation.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
d = json.loads((ROOT / "dashboard/data.js").read_text()[len("window.BP="):-2])
A = d["analysis"]
sc = {r["metric_id"]: r for r in d["scorecard"]}
dv, mv, p5, fc, bt = A["darts_variance"], A["margin_variance"], A["p500"], A["forecast"]["rows"][0], A["forecast_backtest"]
rs = {r["rating"]: r for r in A["cx_reply_by_star"]}
pos_n = sum(rs[k]["reviews"] for k in (4, 5) if k in rs)
pos_rate = sum(rs[k]["replied"] * rs[k]["reviews"] for k in (4, 5) if k in rs) / pos_n
neg = A["cx_reply_hours_by_group"]
nov = d["market"][-1]
dq = {s: sum(1 for x in d["dq"] if x["status"] == s) for s in ("pass", "warn", "fail")}
delev = mv["rate_effect"] + mv["interaction"]

# growth chart: last 24 months, HTML bars around a zero line
ser = A["darts_variance_series"][-24:]
pmax = max(max(r["base"], 0) + max(r["rate"], 0) for r in ser)
nmax = max(-min(r["base"], 0) - min(r["rate"], 0) for r in ser)
span = pmax + nmax
zero = pmax / span * 100
cols = []
for r in ser:
    segs, up, dn = [], 0.0, 0.0
    for v, cls in ((r["base"], "acc"), (r["rate"], "act")):
        h = abs(v) / span * 100
        if v >= 0:
            segs.append(f'<i class="{cls}" style="bottom:{100 - zero + up:.2f}%;height:{h:.2f}%"></i>'); up += h
        else:
            segs.append(f'<i class="{cls}" style="top:{zero + dn:.2f}%;height:{h:.2f}%"></i>'); dn += h
    m = r["m"]
    lab = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][int(m[5:]) - 1] + " " + m[2:4]
    cols.append(f'<div class="col" title="{lab}: accounts {r["base"]/1000:+.2f}m, activity {r["rate"]/1000:+.2f}m">{"".join(segs)}</div>')
MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
nice = lambda m: MON[int(m[5:7]) - 1] + " " + m[:4]
growth = f'<div class="gchart"><div class="zero" style="top:{zero:.2f}%"></div>{"".join(cols)}</div><div class="gx"><span>{nice(ser[0]["m"])}</span><span>{nice(ser[-1]["m"])}</span></div>'

amax = max(r["auac_usd"] for r in p5)
auac = "".join(f'<div class="hb{" now" if i == len(p5) - 1 else ""}"><span>{r["period"].replace("-", " ")}</span><b style="width:{r["auac_usd"] / amax * 100:.1f}%"></b><em>${r["auac_usd"]:,}</em></div>' for i, r in enumerate(p5))

T = {
    "POS": f"{pos_rate * 100:.0f}%", "NEG": f'{neg["negative_replied"]} of {neg["negative_total"]}',
    "NEGPCT": f'{neg["negative_replied"] / neg["negative_total"] * 100:.0f}', "POSPCT": f"{pos_rate * 100:.0f}",
    "MEDH": f'{sc["cx_median_reply_hours"]["value"]:.0f}', "NREV": str(len(d["reviews"])),
    "ACC": f'+{sc["ibkr_total_accounts"]["yoy_change"] * 100:.0f}%', "TPA": f'−{abs(sc["ibkr_trades_per_account"]["yoy_change"]) * 100:.0f}%',
    "DARTS": f'{sc["ibkr_darts"]["value"] / 1000:.2f}m', "DYOY": f'+{sc["ibkr_darts"]["yoy_change"] * 100:.0f}%',
    "ACCV": f'{sc["ibkr_total_accounts"]["value"] / 1000:.2f}m', "BASE": f'+{dv["yoy"]["base_effect"] / 1000:.2f}m',
    "RATE": f'−{abs(dv["yoy"]["rate_effect"] + dv["yoy"]["interaction"]) / 1000:.2f}m', "GROWTH": growth,
    "MOM": f'+{dv["mom"]["total"] / dv["mom"]["from"] * 100:.0f}%', "MFALL": f'−${abs(mv["total"]):.1f}bn',
    "MFROM": f'${mv["from"]:.1f}bn', "MTO": f'${mv["to"]:.1f}bn', "MMKT": f'−${abs(mv["base_effect"]):.1f}bn', "MDEL": f'−${abs(delev):.1f}bn',
    "MMKTW": f'{abs(mv["base_effect"]) / mv["from"] * 100:.2f}', "MDELW": f'{abs(delev) / mv["from"] * 100:.2f}',
    "MTOW": f'{mv["to"] / mv["from"] * 100:.2f}', "MSHARE": f'{delev / mv["total"] * 100:.0f}%',
    "VIXAVG": f'{nov["vix_avg"]:.1f}', "VIXMAX": f'{nov["vix_max"]:.1f}', "ELAS": f'{A["vix_elasticity"]["beta"] * 10:.1f}%',
    "AUAC": f'${p5[-1]["auac_usd"]:,}', "AUACY": (lambda c: f'{abs(c) * 100:.0f}% {"lower" if c < 0 else "higher"} than a year ago')(p5[-1]["auac_usd"] / p5[-5]["auac_usd"] - 1),
    "PAYR": f'{round(p5[-1]["payback"])}',
    "PAYB": f'{p5[-1]["payback"]:.1f}', "NEWC": f'+{(p5[-1]["new_customers"] / p5[-5]["new_customers"] - 1) * 100:.0f}%', "AUACBARS": auac,
    "NKPI": str(len(d["dictionary"])), "NEXC": str(len(d["exceptions"])), "NDQ": str(len(d["dq"])), "NFAIL": str(dq["fail"]),
    "NIB": str(len(d["ibkr"])), "IBFROM": nice(d["ibkr"][0]["month_start"]), "IBTO": nice(d["ibkr"][-1]["month_start"]),
    "NHOOD": str(len(d["hood"])), "HFROM": nice(d["hood"][0]["month_start"]), "HTO": nice(d["hood"][-1]["month_start"]),
    "NP5": str(len(p5)), "NFRED": f'{sum(1 for _ in open(ROOT / "data/raw/fred_daily.csv")) - 1:,}',
    "FC": f'{fc["base"] / 1000:.2f}m', "MAPE": f'{bt["mape_model"] * 100:.1f}%', "NAIVE": f'{bt["mape_naive"] * 100:.1f}%',
}
html = (ROOT / "presentation/template.html").read_text()
for k, v in T.items():
    html = html.replace("{{" + k + "}}", v)
assert "{{" not in html, html[html.index("{{"):html.index("{{") + 30]
out = ROOT / "presentation/Broker_Pulse_for_FP_Trading.html"
out.write_text(html)
print("wrote", out.relative_to(ROOT), len(html) // 1024, "KB")
