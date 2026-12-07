# Broker Pulse: a master KPI dashboard for a multi-asset broker

[![build](https://github.com/nishantrv333/broker-pulse/actions/workflows/build.yml/badge.svg)](https://github.com/nishantrv333/broker-pulse/actions/workflows/build.yml)
&nbsp;**[Presentation](https://nishantrv333.github.io/broker-pulse/)** · **[Live dashboard](https://nishantrv333.github.io/broker-pulse/dashboard/)** · by [Nishant Vatnal](https://linkedin.com/in/nishant-vatnal)

A working prototype of the job FP Trading's Data Analyst role describes. It brings every department's numbers into one trusted source and defines each KPI once, with an owner and a target. It flags what is off target, explains why it moved, and turns that into actions department heads can follow up.

Internal broker data is private, so it runs on **real public data** instead: Interactive Brokers' and Robinhood's monthly operating metrics, Plus500's quarterly KPIs (the closest listed CFD peer), FRED market series, and **FP Trading's own public Trustpilot reviews**. The SQL, tests and KPI definitions carry over unchanged to internal CRM, trading-platform and back-office tables.

[![Presentation](docs/img/presentation.png)](https://nishantrv333.github.io/broker-pulse/)

## Review it in 2 minutes

1. **[Presentation](https://nishantrv333.github.io/broker-pulse/)**: 10 short slides with four findings, the skills, the data and a 90-day plan. Use ← → to move.
2. **[Live dashboard](https://nishantrv333.github.io/broker-pulse/dashboard/)**: 39 KPIs by department with targets, exceptions, root cause, actions, forecast and data quality. Click any KPI row for its history.
3. **The code**: [`sql/`](sql) (staging → star schema → KPI status → 26 quality tests), then [`pipeline/build.py`](pipeline/build.py), which runs the whole refresh and writes [`reports/`](reports).

## What it found

1. **Trading is up 21% because the client base grew 35%, not because clients trade more.** At IBKR, account growth added 1.51m daily trades year on year; lower activity per account took away 0.62m. Activation and engagement need their own KPIs, separate from account growth.
2. **November's volatility shock lifted trading 20% and cut margin loans by $15.0bn.** Of that, $11.7bn was clients cutting leverage and $3.3bn was lower market values (VIX average 23.7, peak 35.9; S&P 500 down 3.1%).
3. **A quick win for FP Trading: answer the unhappy reviews too.** 1 in 6 reviews rated 1-3 stars got a public reply, against 99% of 4-5 star reviews (196 latest reviews, 7 Oct to 4 Dec 2026). Median reply time is 35 hours. Public replies only, and a small sample: a lead to check.
4. **CFD acquisition benchmark:** Plus500's cost per new funded customer fell to $1,150 in Q3 2026, repaid in about 2.0 months of revenue.
5. **December outlook:** about 4.55m IBKR daily trades (80% range 4.05m to 5.10m). The model's one-month-ahead error is 8.3%, against 10.1% for "same as last month".

[![Dashboard](docs/img/dashboard.png)](https://nishantrv333.github.io/broker-pulse/dashboard/)

## By the numbers

| | |
|---|---|
| Sources | 5 real public sources at 3 grains (day, month, quarter) |
| KPIs | 39, each with an owner, formula, target rule, thresholds and refresh time |
| Data-quality tests | 26 that run on every build; any `fail` stops it before anything is published |
| Exceptions | 13 this cycle: 2 off track, 5 to watch, 6 favourable outliers, each with cause and next action |
| Actions | 5 ranked by effort and impact, each with an owner and the KPI that proves it worked |
| Forecast | 3 months ahead with calm, base and stress scenarios; 12-month backtest beats a naive forecast |

## How it works

```mermaid
flowchart LR
  R["Raw files<br/>IBKR · Robinhood · Plus500<br/>FRED · FP Trading reviews"] --> S["01 Staging<br/>clean, unpivot, type"]
  S --> M["02 Star schema<br/>fact_kpi + dimensions"]
  M --> K["03 KPI status<br/>targets and thresholds"]
  M --> Q["04 Quality gate<br/>26 tests"]
  Q -->|any fail stops the build| A["analysis.py<br/>variance, elasticity, forecast"]
  K --> A
  A --> D["Dashboard and presentation"]
  A --> P["Reports<br/>management pack, exceptions, scorecard"]
```

Every push rebuilds all of this from the raw files on a clean machine ([`build.yml`](.github/workflows/build.yml)); the badge above shows the latest result.

## Skills used

| Skill the role asks for | Where it shows |
|---|---|
| SQL across many sources | Joins, `UNPIVOT`/`PIVOT`, window functions and `QUALIFY` across 5 sources in [`sql/`](sql); 26 data tests in [`04_dq_checks.sql`](sql/04_dq_checks.sql) |
| BI tools | The master dashboard with drill-downs; a costed Power BI roll-out in [`docs/tool_selection.md`](docs/tool_selection.md) |
| Advanced Excel logic | Pivot, lookup and data-model logic written in SQL so it refreshes itself |
| Python | PDF table cleaning, the automated refresh and the forecast in [`pipeline/`](pipeline) (pandas, NumPy, DuckDB) |
| Warehousing, ETL and data modelling | Raw → staging → star schema with a quality gate: [`docs/data_model.md`](docs/data_model.md) |
| Statistics and root cause | Trend, base × rate variance decomposition, log-difference regression, backtested forecast: [`analysis.py`](pipeline/analysis.py) |
| ERP and CRM data | How CRM, MT4 / MT5 / cTrader, payments, IB-portal and ERP tables drop into the same model: [`docs/data_model.md`](docs/data_model.md#swapping-in-internal-data) |

## How the project maps to the role

| JD responsibility | Where it is in the project |
|---|---|
| Gather data from all sources into a single source of truth | 5 sources, 3 grains landed in one star schema: `sql/01_staging.sql`, `sql/02_model.sql` |
| Master dashboard with drill-downs by department, product, customer, region and time | `dashboard/index.html`: scorecard, department tabs, product mix, reviewer country, period selectors |
| Data models, metric definitions, refresh schedules | `docs/data_model.md`, `config/kpi_dictionary.csv` (39 KPIs), `docs/refresh_schedule.md` |
| Data quality checks; reconcile figures across systems | `sql/04_dq_checks.sql`: 26 tests. They caught shifted row labels in IBKR's own file (proven by an accounting identity), reconciled Robinhood months printed in two releases, and summed Plus500 quarters to half-year and nine-month totals |
| Recommend tools with cost, scalability, ease and fit comparisons | `docs/tool_selection.md`: Power BI, Tableau, Qlik, Looker; Fabric, Snowflake, BigQuery; costed for 10 builders and 60 viewers; UAE data residency |
| Document sources, pipelines and dashboard logic; train users | This README, `docs/`, roll-out and training plan in the tool memo |
| Daily, weekly, monthly, quarterly reports; automate them | `pipeline/build.py` writes `reports/monthly_management_pack.md`, `reports/exceptions.csv`, `reports/kpi_scorecard.csv`; schedule in `docs/refresh_schedule.md` |
| Find bottlenecks and root causes of variances | `pipeline/analysis.py`: base × rate variance decomposition (trades, margin loans), volatility elasticities |
| Prioritised recommendations; follow up whether they moved the numbers | Dashboard "Root cause and actions": 5 ranked actions with owner, KPI and follow-up tracker |
| KPIs, targets and thresholds with the Performance Manager; alerts and exception reports | `sql/03_kpi_status.sql`: trailing-average or fixed service-level targets, watch / off-track / favourable-outlier status, exception list each refresh |
| Nice to have: forecasting | 3-month forecast with calm, base and stress volatility scenarios and a 12-month backtest |

## Run it

```bash
pip install -r requirements.txt
python pipeline/build.py                  # parse → SQL layers → quality gate → analysis → dashboard data and reports
python presentation/build_presentation.py # regenerates the 10-slide presentation from the same numbers
```

Then open `dashboard/index.html` or `presentation/Broker_Pulse_for_FP_Trading.html`. `pipeline/tag_reviews.py` rebuilds the de-identified review table from a local scrape (not committed).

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
- The review sample is the 196 reviews a signed-out visitor can see, and counts public replies only; no reviewer names or review text are stored.
- Targets are rule-based starting points for the Performance Manager to agree, not company targets.
- Robinhood and Plus500 tables were transcribed from PDFs; every figure is cross-checked by the quality tests (overlapping releases, average-daily-volume arithmetic, period totals).

Built by **Nishant Vatnal** · [nishantrv333@gmail.com](mailto:nishantrv333@gmail.com) · [linkedin.com/in/nishant-vatnal](https://linkedin.com/in/nishant-vatnal) · [github.com/nishantrv333](https://github.com/nishantrv333)
