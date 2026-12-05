# Broker Pulse: a master KPI dashboard for a multi-asset broker

**Live:** [presentation](https://nishantrv333.github.io/broker-pulse/) · [full dashboard](https://nishantrv333.github.io/broker-pulse/dashboard/) (GitHub Pages). Locally, open `presentation/Broker_Pulse_for_FP_Trading.html` or `dashboard/index.html`.

A working prototype of the job FP Trading's Data Analyst role describes: consolidate data from every department into one trusted source, define each KPI once with an owner and a target, catch anything off target early, explain *why* it moved, and turn that into actions department heads can follow up.

Internal broker data is private, so the prototype runs on **real public data** standing in for it: Interactive Brokers' and Robinhood's monthly operating metrics, Plus500's quarterly KPIs (the closest listed CFD peer), FRED market series, and **FP Trading's own public Trustpilot reviews**. The SQL, tests and KPI definitions carry over unchanged to internal ERP, CRM and back-office tables.

## What it found

1. **Trading is up 21% because the client base grew 35%, not because clients trade more.** At IBKR, account growth added 1.51m daily trades year on year; lower activity per account took away 0.62m. Activation and engagement need their own KPIs, separate from account growth.
2. **November's volatility shock lifted trading 20% and cut margin loans by $15.0bn**, of which $11.7bn was clients deleveraging and $3.3bn lower market values (VIX average 23.7, peak 35.9; S&P 500 down 3.1%).
3. **FP Trading answers praise, not complaints:** 1 of 6 reviews rated 1-3 stars received a public reply, against 99% of 4-5 star reviews (196 most recent reviews, 7 Oct to 4 Dec 2026). Median reply time is 35 hours.
4. **CFD acquisition benchmark:** Plus500's cost per new funded customer fell to $1,150 in Q3 2026, repaid in about 2.0 months of revenue.
5. **December outlook:** about 4.55m IBKR DARTs a day (80% range 4.05m to 5.10m). The model's one-month-ahead error is 8.3% vs 10.1% for a naive forecast.

## How the project maps to the role

| JD responsibility | Where it is in the project |
|---|---|
| Gather data from all sources into a single source of truth | 5 sources, 3 grains (day, month, quarter) landed in one star schema: `sql/01_staging.sql`, `sql/02_model.sql` |
| Master dashboard with drill-downs by department, product, customer, region and time | `dashboard/index.html`: scorecard, department tabs, product mix, reviewer country, period selectors |
| Data models, metric definitions, refresh schedules | `docs/data_model.md`, `config/kpi_dictionary.csv` (39 KPIs with owner, formula, target, thresholds, refresh), `docs/refresh_schedule.md` |
| Data quality checks; reconcile figures across systems | `sql/04_dq_checks.sql`: 26 tests, e.g. source row labels shifted in IBKR's own file (caught and proven by an accounting identity), Robinhood months printed in two releases reconciled, Plus500 quarters summed to half-year and nine-month totals |
| Recommend tools with cost, scalability, ease and fit comparisons | `docs/tool_selection.md`: Power BI, Tableau, Qlik, Looker; Fabric, Snowflake, BigQuery; costed for 10 builders and 60 viewers; UAE data residency |
| Document sources, pipelines and dashboard logic; train users | This README, `docs/`, roll-out and training plan in the tool memo |
| Daily, weekly, monthly, quarterly reports; automate them | `pipeline/build.py` writes `reports/monthly_management_pack.md`, `reports/exceptions.csv`, `reports/kpi_scorecard.csv`; `.github/workflows/refresh.yml` schedules it |
| Find bottlenecks and root causes of variances | `pipeline/analysis.py`: base x rate variance decomposition (DARTs, margin loans), volatility elasticities |
| Prioritised recommendations; follow up whether they moved the numbers | Dashboard "Root cause and actions": 5 ranked actions with owner, KPI and follow-up tracker |
| KPIs, targets and thresholds with the Performance Manager; alerts and exception reports | `sql/03_kpi_status.sql`: trailing-average or fixed-SLA targets, watch / off-track / favourable-outlier status, exception list each refresh |
| Nice to have: forecasting | 3-month DARTs forecast with calm, base and stress VIX scenarios and a 12-month backtest |

## Run it

```bash
pip install -r requirements.txt
python pipeline/build.py      # parse -> SQL layers -> quality gate -> analysis -> dashboard data and reports
open dashboard/index.html
```

`python presentation/build_presentation.py` regenerates the 10-slide presentation from the same numbers.
`pipeline/tag_reviews.py` rebuilds the de-identified review table from a local scrape (not committed).

## Sources

| Source | What | Link |
|---|---|---|
| Interactive Brokers | Historical monthly brokerage metrics, Jan 2016 to Nov 2026 | [interactivebrokers.com](https://www.interactivebrokers.com/mkt/getFileNew.php?file=latestMetric) |
| Robinhood | Monthly metrics and operating data releases, May 2025 to Oct 2026 | [June 2026 metrics](https://investors.robinhood.com/static-files/a80600f4-c4d3-4326-b0bf-38209a4ef252), [Aug 2026](https://investors.robinhood.com/static-files/5980b367-8c3d-486b-b38d-99fad8d6da70), [Oct 2026](https://investors.robinhood.com/static-files/25cdc600-ea94-4cb6-87a5-717e1d4c3112) |
| Plus500 | Quarterly KPIs, Q1 2025 to Q3 2026 | [Q1 2026](https://cdn.plus500.com/Media/Investors/Reports/Plus500_Trading_Update_Q12026.pdf), [H1 2026](https://www.londonstockexchange.com/en/news/article/PLUS/plus500-h1-2026-interim-results/17729354), [Q3 2026](https://cdn.plus500.com/Media/Investors/Reports/Plus500_Trading_Update_Q32026.pdf) |
| FRED | VIXCLS, DEXUSEU, SP500, CBBTCUSD daily | [fred.stlouisfed.org](https://fred.stlouisfed.org) |
| FP Trading reviews | Public Trustpilot reviews: dates, ratings, countries, reply times only | [trustpilot.com/review/www.fptrading.com](https://www.trustpilot.com/review/www.fptrading.com) |

## Limits

- Peer data stands in for internal data; FP Trading's own volumes, deposits and P&L are not public.
- The review sample is the 196 reviews a signed-out visitor can see; no reviewer names or review text are stored.
- Targets are rule-based starting points for the Performance Manager to agree, not company targets.
- Robinhood and Plus500 tables were transcribed from PDFs; every figure is cross-checked by the quality tests (overlapping releases, average-daily-volume arithmetic, period totals).

Built by **Nishant Vatnal** · [linkedin.com/in/nishant-vatnal](https://linkedin.com/in/nishant-vatnal) · [github.com/nishantrv333](https://github.com/nishantrv333)
