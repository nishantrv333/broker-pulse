-- 01_staging.sql : load every source as-is, typed, with its lineage columns.
-- Run from the project root (paths are relative). Engine: DuckDB.

CREATE OR REPLACE TABLE stg_ibkr AS
SELECT CAST(strptime(month, '%Y-%m') AS DATE) AS month_start, * EXCLUDE (month),
       'IBKR' AS source_id
FROM read_csv('data/staged/ibkr_monthly.csv', header = true, auto_detect = true, types = {'month': 'VARCHAR'});

-- Robinhood: several releases repeat the same month. Keep every row here; resolve later.
CREATE OR REPLACE TABLE stg_hood_long AS
SELECT source_doc, CAST(published AS DATE) AS published, source_url,
       CAST(strptime(month, '%Y-%m') AS DATE) AS month_start, metric, TRY_CAST(value AS DOUBLE) AS value
FROM read_csv('data/raw/robinhood_monthly_metrics.csv', header = true, all_varchar = true);

-- Latest publication wins for each month and metric (restatements overwrite older prints)
CREATE OR REPLACE TABLE stg_hood AS
PIVOT (
    SELECT month_start, metric, value
    FROM stg_hood_long
    QUALIFY row_number() OVER (PARTITION BY month_start, metric ORDER BY published DESC) = 1
) ON metric USING first(value)
ORDER BY month_start;

CREATE OR REPLACE TABLE stg_plus500 AS
SELECT * FROM read_csv('data/raw/plus500_kpis.csv', header = true, auto_detect = true);

CREATE OR REPLACE TABLE stg_fred AS
SELECT series_id, CAST(date AS DATE) AS obs_date,
       TRY_CAST(NULLIF(value, '.') AS DOUBLE) AS value,     -- FRED marks missing days with '.'
       value = '.' AS is_missing_marker
FROM read_csv('data/raw/fred_daily.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_reviews AS
SELECT * REPLACE (CAST(published_utc AS TIMESTAMP) AS published_utc)
FROM read_csv('data/raw/trustpilot_reviews_sample.csv', header = true, auto_detect = true);

CREATE OR REPLACE TABLE stg_kpi_dictionary AS
SELECT * FROM read_csv('config/kpi_dictionary.csv', header = true, auto_detect = true, quote = '"');
