-- 02_model.sql : star schema. One long fact table holds every KPI value, so every team reads
-- the same number from the same row, with its source and definition attached.

-- Dimensions -------------------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_source AS
SELECT * FROM (VALUES
  ('IBKR', 'Interactive Brokers Group', 'Monthly brokerage metrics history (PDF/XLSM)',
   'https://www.interactivebrokers.com/mkt/getFileNew.php?file=latestMetric', 'month', 'Day 1 of following month'),
  ('HOOD', 'Robinhood Markets', 'Monthly metrics report and monthly operating data releases',
   'https://investors.robinhood.com', 'month', 'About day 12 of following month'),
  ('PLUS', 'Plus500 Ltd (CFD peer)', 'Quarterly trading updates and interim results',
   'https://investors.plus500.com', 'quarter', 'About 3 weeks after quarter end'),
  ('FRED', 'Federal Reserve Bank of St. Louis', 'VIXCLS, DEXUSEU, SP500, CBBTCUSD daily series',
   'https://fred.stlouisfed.org', 'day', 'Next business day'),
  ('FPTP', 'FP Trading public Trustpilot reviews', 'Review metadata (no text, no names)',
   'https://www.trustpilot.com/review/www.fptrading.com', 'event', 'Continuous')
) AS t(source_id, publisher, document, url, native_grain, publication_lag);

CREATE OR REPLACE TABLE dim_metric AS SELECT * FROM stg_kpi_dictionary;

CREATE OR REPLACE TABLE dim_date AS
SELECT CAST(d AS DATE) AS period_start, year(d) AS year, quarter(d) AS quarter, month(d) AS month,
       strftime(d, '%b %Y') AS label, year(d) || '-Q' || quarter(d) AS year_quarter
FROM range(DATE '2016-01-01', DATE '2027-01-01', INTERVAL 1 MONTH) AS r(d);

-- Market drivers (external source) ---------------------------------------------------------
CREATE OR REPLACE TABLE fact_market_monthly AS
WITH d AS (
    SELECT series_id, obs_date, value,
           ln(value / lag(value) OVER (PARTITION BY series_id ORDER BY obs_date)) AS log_ret
    FROM stg_fred WHERE value IS NOT NULL
), m AS (
    SELECT date_trunc('month', obs_date)::DATE AS month_start,
           avg(value)                   FILTER (WHERE series_id = 'VIXCLS')   AS vix_avg,
           max(value)                   FILTER (WHERE series_id = 'VIXCLS')   AS vix_max,
           avg(value)                   FILTER (WHERE series_id = 'DEXUSEU')  AS eurusd_avg,
           stddev_samp(log_ret)         FILTER (WHERE series_id = 'DEXUSEU') * sqrt(252) AS eurusd_vol,
           stddev_samp(log_ret)         FILTER (WHERE series_id = 'CBBTCUSD') * sqrt(365) AS btc_vol,
           arg_max(value, obs_date)     FILTER (WHERE series_id = 'SP500')    AS spx_close,
           arg_max(value, obs_date)     FILTER (WHERE series_id = 'CBBTCUSD') AS btc_close,
           count(*)                     FILTER (WHERE series_id = 'VIXCLS')   AS vix_obs
    FROM d GROUP BY 1
)
SELECT *, spx_close / lag(spx_close) OVER (ORDER BY month_start) - 1 AS spx_return
FROM m
WHERE vix_obs >= 15            -- drop the current, incomplete month
ORDER BY month_start;

-- Fact: every KPI value, long format -------------------------------------------------------
CREATE OR REPLACE TABLE fact_kpi AS
WITH ib AS (
    SELECT month_start,
        total_accounts_k                                         AS ibkr_total_accounts,
        net_new_accounts_k                                       AS ibkr_net_new_accounts,
        total_accounts_k / lag(total_accounts_k, 12) OVER (ORDER BY month_start) - 1 AS ibkr_account_growth_yoy,
        darts_k                                                  AS ibkr_darts,
        darts_k / total_accounts_k * 1000                        AS ibkr_trades_per_account,
        options_contracts_k                                      AS ibkr_options_contracts,
        futures_contracts_k                                      AS ibkr_futures_contracts,
        client_equity_bn                                         AS ibkr_client_equity,
        client_equity_bn * 1000 / total_accounts_k               AS ibkr_equity_per_account,
        client_credits_bn                                        AS ibkr_client_credits,
        margin_loans_bn                                          AS ibkr_margin_loans,
        margin_loans_bn / client_equity_bn                       AS ibkr_margin_to_equity
    FROM stg_ibkr
), hood AS (
    SELECT month_start,
        funded_customers_m       AS rh_funded_customers,
        net_deposits_bn          AS rh_net_deposits,
        net_deposits_bn * 12 / lag(total_platform_assets_bn) OVER (ORDER BY month_start) AS rh_nd_growth_ann,
        total_platform_assets_bn AS rh_platform_assets,
        equity_volume_bn         AS rh_equity_volume,
        options_contracts_m      AS rh_options_contracts,
        crypto_volume_bn         AS rh_crypto_volume,
        event_contracts_bn       AS rh_event_contracts,
        margin_book_bn           AS rh_margin_book,
        margin_book_bn / total_platform_assets_bn AS rh_margin_to_assets,
        cash_sweep_bn            AS rh_cash_sweep
    FROM stg_hood
), p5 AS (
    SELECT CAST(strptime(left(period, 4) || '-' || lpad(CAST((CAST(right(period, 1) AS INT) - 1) * 3 + 1 AS VARCHAR), 2, '0'), '%Y-%m') AS DATE) AS month_start,
        CAST(new_customers AS DOUBLE)    AS p500_new_customers,
        CAST(auac_usd AS DOUBLE)         AS p500_auac,
        auac_usd / (arpu_usd / 3.0)      AS p500_payback_months,
        CAST(active_customers AS DOUBLE) AS p500_active_customers,
        CAST(arpu_usd AS DOUBLE)         AS p500_arpu,
        revenue_musd                     AS p500_revenue,
        ebitda_musd / revenue_musd       AS p500_ebitda_margin
    FROM stg_plus500 WHERE period_type = 'quarter'
), mk AS (
    SELECT month_start, vix_avg AS mkt_vix_avg, eurusd_vol AS mkt_eurusd_vol,
           btc_vol AS mkt_btc_vol, spx_return AS mkt_spx_return
    FROM fact_market_monthly
)
SELECT 'IBKR' AS source_id, 'month' AS grain, month_start AS period_start, metric_id, value
FROM (UNPIVOT ib ON COLUMNS(* EXCLUDE month_start) INTO NAME metric_id VALUE value)
UNION ALL
SELECT 'HOOD', 'month', month_start, metric_id, value
FROM (UNPIVOT hood ON COLUMNS(* EXCLUDE month_start) INTO NAME metric_id VALUE value)
UNION ALL
SELECT 'PLUS', 'quarter', month_start, metric_id, value
FROM (UNPIVOT p5 ON COLUMNS(* EXCLUDE month_start) INTO NAME metric_id VALUE value)
UNION ALL
SELECT 'FRED', 'month', month_start, metric_id, value
FROM (UNPIVOT mk ON COLUMNS(* EXCLUDE month_start) INTO NAME metric_id VALUE value);

-- Customer experience facts (event grain -> weekly) ----------------------------------------
CREATE OR REPLACE TABLE fact_review AS
SELECT *, CAST(published_utc AS DATE) AS review_date,
       date_trunc('week', published_utc)::DATE AS week_start,
       rating <= 3 AS is_negative
FROM stg_reviews;

CREATE OR REPLACE TABLE fact_review_weekly AS
SELECT week_start,
       count(*)                          AS reviews,
       avg(rating)                       AS avg_rating,
       avg(CAST(is_negative AS INT))     AS negative_share,
       avg(has_reply)                    AS reply_rate,
       median(reply_hours)               AS median_reply_hours
FROM fact_review GROUP BY 1 ORDER BY 1;
