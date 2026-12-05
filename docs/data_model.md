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

## Status rules

- **trailing_mean**: expected value is the mean of the previous 12 periods. Stock metrics (accounts, balances) are tested on their month-on-month change, so a growing balance is not flagged for growing. `watch` at 1 standard deviation the wrong way, `off_track` at 2, `favourable_outlier` at 2 the right way (still investigated: good news can be a data error).
- **fixed**: a service level agreed with the department head (customer experience).
