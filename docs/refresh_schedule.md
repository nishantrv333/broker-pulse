# Refresh schedule and report calendar

| Source | Publishes | Pipeline picks it up | Reports affected |
|---|---|---|---|
| IBKR monthly metrics | 1st business day of the month | Same day, 10:00 GST | Monthly pack, trading and risk pages |
| Robinhood operating data | About the 12th of the month | Same day, 10:00 GST | Funding, trading and risk pages |
| Plus500 trading updates | About 3 weeks after quarter end | Same day | Acquisition benchmarks |
| FRED market series | Next business day | Daily 06:00 GST | Market context, volatility alerts |
| FP Trading reviews | Continuous | Daily 06:00 GST | Customer experience page, daily exception email |

## Report calendar

| Report | Audience | When | Contents |
|---|---|---|---|
| Daily exceptions | Department heads | 07:00 GST | Only KPIs that changed status; reviews rated 1-3 stars awaiting a reply |
| Weekly scorecard | Management | Monday 09:00 GST | All KPIs, RAG status, week-on-week change |
| Monthly management pack | Management and Performance Manager | 2nd business day | Headlines, exceptions with root cause, actions and owners, follow-up on last month's actions |
| Quarterly KPI review | Performance Manager and department heads | First week of the quarter | Targets and thresholds still right? Definition changes? |

## Automation

`python pipeline/build.py` is the whole refresh. Any data-quality `fail` stops it before anything is published. In production it runs from Azure Data Factory or a scheduler such as the GitHub Actions workflow in `.github/workflows/refresh.yml`.
