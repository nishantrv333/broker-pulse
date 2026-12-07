# Data model

Star schema in DuckDB. Every KPI value lives in one long fact table, joined to its definition, so every department reads the same number from the same row.

```mermaid
erDiagram
    dim_source ||--o{ fact_kpi : "source_id"
    dim_metric ||--o{ fact_kpi : "metric_id"
    dim_date   ||--o{ fact_kpi : "period_start"
    fact_kpi   ||--|| kpi_series : "adds targets, z-scores, status"
    kpi_series ||--o{ kpi_latest : "latest row per KPI"
    kpi_latest ||--o{ kpi_exceptions : "status not on track"
    dim_metric ||--o{ cx_snapshot : "metric_id"
    fact_review ||--o{ fact_review_weekly : "week_start"
    fact_review ||--o{ cx_snapshot : "30-day and 72h-matured windows"
    fact_market_monthly ||--o{ fact_kpi : "market context KPIs"

    dim_source {
        string source_id PK
        string publisher
        string document
        string url
        string native_grain
        string publication_lag
    }
    dim_metric {
        string metric_id PK
        string department
        string owner_role
        string definition
        string formula
        string direction
        string status_basis
        string target_rule
        double amber_threshold
        double red_threshold
        string refresh
    }
    dim_date {
        date period_start PK
        int year
        int quarter
        int month
    }
    fact_kpi {
        string source_id FK
        string grain
        date period_start FK
        string metric_id FK
        double value
    }
    fact_review {
        string review_key PK
        timestamp published_utc
        int rating
        string country
        int has_reply
        double reply_hours
    }
```

## Layers

| Layer | File | What it does |
|---|---|---|
| Raw | `data/raw/` | Source files exactly as published (or transcribed with the source URL on every row) |
| Staged | `pipeline/extract_ibkr.py`, `sql/01_staging.sql` | Typed tables; Robinhood restatements resolved by latest publication date |
| Model | `sql/02_model.sql` | Dimensions, long KPI fact, market drivers, review facts |
| KPI layer | `sql/03_kpi_status.sql` | Targets, thresholds, RAG status, exception list |
| Tests | `sql/04_dq_checks.sql` | 26 completeness, accuracy, consistency, validity and timeliness tests; any `fail` stops the refresh |
| Analysis | `pipeline/analysis.py` | Variance decomposition, elasticities, forecast with backtest |
| Publish | `pipeline/build.py` | `dashboard/data.js`, `reports/*` |

## Swapping in internal data

The public sources stand in for a broker's own systems. Each internal system lands in the same staging layer and feeds the same `fact_kpi` rows, so the KPI dictionary, status rules, quality tests and dashboard stay as they are.

| Internal system | Typical tables | Replaces in this prototype | KPIs it feeds |
|---|---|---|---|
| CRM (Salesforce, Dynamics) | leads, accounts, KYC status, campaign and IB source | Plus500 new and active customers | Funnel conversion, activation by cohort, cost per funded client by channel |
| Trading platforms (MT4 / MT5 / cTrader) | trades, positions, symbols, margin calls | IBKR and Robinhood volumes and margin | Trades per active account, volume by asset class, margin-call rate |
| Payments and PSPs | deposits, withdrawals, chargebacks | Robinhood net deposits | Net deposits, first-deposit rate, withdrawal turnaround |
| IB / affiliate portal | partners, referrals, rebates | Plus500 acquisition cost | Cost and payback by IB and affiliate |
| ERP / finance | revenue, costs, rebates by entity | Plus500 revenue and EBITDA | Revenue per active client, cost per funded client |
| Support desk | tickets, first response, resolution | Trustpilot reviews | Reply and resolution time, complaint themes |

Each new source adds rows to `dim_source`, staging SQL and its own completeness and reconciliation tests (for example, platform trade counts against finance revenue, and PSP deposits against the CRM's funded flag) before it can publish.

## Status rules

- **trailing_mean**: expected value is the mean of the previous 12 periods. Stock metrics (accounts, balances) are tested on their month-on-month change, so a growing balance is not flagged for growing. `watch` at 1 standard deviation the wrong way, `off_track` at 2, `favourable_outlier` at 2 the right way (still investigated: good news can be a data error).
- **fixed**: a service level agreed with the department head (customer experience).
