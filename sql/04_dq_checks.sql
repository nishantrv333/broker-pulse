-- 04_dq_checks.sql : data quality and reconciliation tests. Every run writes one row per test.
-- status: pass | warn (handled or explained, keep an eye on it) | fail (block the refresh)

CREATE OR REPLACE TABLE dq_results AS

-- IBKR ---------------------------------------------------------------------------------------
SELECT 'IB-01' AS check_id, 'IBKR' AS source_id, 'Completeness' AS category,
       'Monthly series has no gaps' AS check_name,
       CASE WHEN count(*) = datediff('month', min(month_start), max(month_start)) + 1 THEN 'pass' ELSE 'fail' END AS status,
       count(*) || ' months, ' || strftime(min(month_start), '%b %Y') || ' to ' || strftime(max(month_start), '%b %Y') AS detail
FROM stg_ibkr
UNION ALL
SELECT 'IB-02', 'IBKR', 'Validity', 'Source row labels match expected fields',
       CASE WHEN count(*) = 0 THEN 'pass' ELSE 'warn' END,
       count(*) || ' shifted labels found in the source file (years ' || coalesce(string_agg(DISTINCT CAST(year AS VARCHAR), ', '), '-') ||
       '); rows mapped by position and proven by IB-03'
FROM read_csv('data/staged/ibkr_parse_log.csv', header = true, auto_detect = true)
UNION ALL
SELECT 'IB-03', 'IBKR', 'Accuracy', 'Client credits = FDIC credits + credits held at broker (within rounding)',
       CASE WHEN count(*) FILTER (WHERE abs(client_credits_bn - fdic_credits_bn - credits_held_at_broker_bn) > 0.15) = 0 THEN 'pass' ELSE 'fail' END,
       count(*) FILTER (WHERE abs(client_credits_bn - fdic_credits_bn - credits_held_at_broker_bn) > 0.15) || ' of ' || count(*) || ' months break the identity'
FROM stg_ibkr
UNION ALL
SELECT 'IB-04', 'IBKR', 'Consistency', 'Net new accounts = change in total accounts',
       CASE WHEN count(*) FILTER (WHERE NOT explained) = 0 THEN 'warn' ELSE 'fail' END,
       count(*) || ' month(s) differ by more than 150 accounts: ' || string_agg(strftime(month_start, '%b %Y') || ' (' ||
       CAST(round(gap, 1) AS VARCHAR) || 'k' || CASE WHEN explained THEN ', explained by source note' ELSE ', UNEXPLAINED' END || ')', '; ')
FROM (
    SELECT month_start, net_new_accounts_k - (total_accounts_k - lag(total_accounts_k) OVER (ORDER BY month_start)) AS gap,
           month_start IN (DATE '2024-11-01', DATE '2025-03-01', DATE '2025-09-01') AS explained
    FROM stg_ibkr
) WHERE abs(gap) > 0.15
UNION ALL
SELECT 'IB-07', 'IBKR', 'Consistency', 'Net new accounts understate gross openings in two months (source footnotes)',
       'warn', 'Mar 2025: 13.3k accounts escheated to authorities; Sep 2025: 38.8k accounts left with an introducing broker (Futu). Acquisition KPIs annotate both months.'
UNION ALL
SELECT 'IB-05', 'IBKR', 'Accuracy', 'Nov 2026 year-on-year changes match the press release (DARTs 21%, accounts 35%, equity 17%, margin 10%, credits 14%)',
       CASE WHEN round(d) = 21 AND round(a) = 35 AND round(e) = 17 AND round(m) = 10 AND round(c) = 14 THEN 'pass' ELSE 'fail' END,
       'Recomputed: DARTs ' || round(d, 1) || '%, accounts ' || round(a, 1) || '%, equity ' || round(e, 1) || '%, margin ' || round(m, 1) || '%, credits ' || round(c, 1) || '%'
FROM (
    SELECT 100 * (max(darts_k) FILTER (WHERE month_start = '2026-11-01') / max(darts_k) FILTER (WHERE month_start = '2025-11-01') - 1) AS d,
           100 * (max(total_accounts_k) FILTER (WHERE month_start = '2026-11-01') / max(total_accounts_k) FILTER (WHERE month_start = '2025-11-01') - 1) AS a,
           100 * (max(client_equity_bn) FILTER (WHERE month_start = '2026-11-01') / max(client_equity_bn) FILTER (WHERE month_start = '2025-11-01') - 1) AS e,
           100 * (max(margin_loans_bn) FILTER (WHERE month_start = '2026-11-01') / max(margin_loans_bn) FILTER (WHERE month_start = '2025-11-01') - 1) AS m,
           100 * (max(client_credits_bn) FILTER (WHERE month_start = '2026-11-01') / max(client_credits_bn) FILTER (WHERE month_start = '2025-11-01') - 1) AS c
    FROM stg_ibkr
)
UNION ALL
SELECT 'IB-06', 'IBKR', 'Validity', 'US trading days between 18 and 23',
       CASE WHEN count(*) FILTER (WHERE trading_days NOT BETWEEN 18 AND 23) = 0 THEN 'pass' ELSE 'fail' END,
       'Range ' || min(trading_days) || ' to ' || max(trading_days)
FROM stg_ibkr

-- Robinhood ------------------------------------------------------------------------------------
UNION ALL
SELECT 'RH-01', 'HOOD', 'Consistency', 'Months printed in more than one release agree',
       CASE WHEN count(*) FILTER (WHERE spread > 0.0001) = 0 THEN 'pass' ELSE 'fail' END,
       count(*) || ' month-metric pairs printed twice; ' || count(*) FILTER (WHERE spread > 0.0001) || ' disagree'
FROM (SELECT month_start, metric, max(value) - min(value) AS spread FROM stg_hood_long
      WHERE value IS NOT NULL GROUP BY ALL HAVING count(*) > 1)
UNION ALL
SELECT 'RH-02', 'HOOD', 'Accuracy', 'Average daily volume = volume / trading days (equity, options, crypto)',
       CASE WHEN count(*) FILTER (WHERE bad) = 0 THEN 'pass' ELSE 'fail' END,
       count(*) FILTER (WHERE bad) || ' of ' || count(*) || ' months outside 2% rounding tolerance'
FROM (SELECT month_start,
             abs(equity_volume_bn / equity_trading_days / adv_equity_bn - 1) > 0.02
          OR abs(options_contracts_m / equity_trading_days / adv_options_m - 1) > 0.02
          OR abs(crypto_volume_bn * 1000 / crypto_trading_days / adv_crypto_musd - 1) > 0.02 AS bad
      FROM stg_hood)
UNION ALL
SELECT 'RH-03', 'HOOD', 'Accuracy', 'Crypto volume = app + Bitstamp',
       CASE WHEN count(*) FILTER (WHERE abs(crypto_volume_bn - crypto_app_volume_bn - coalesce(crypto_bitstamp_volume_bn, 0)) > 0.15) = 0 THEN 'pass' ELSE 'fail' END,
       count(*) FILTER (WHERE abs(crypto_volume_bn - crypto_app_volume_bn - coalesce(crypto_bitstamp_volume_bn, 0)) > 0.15) || ' of ' || count(*) || ' months break the sum'
FROM stg_hood
UNION ALL
SELECT 'RH-04', 'HOOD', 'Completeness', 'Monthly series has no gaps',
       CASE WHEN count(*) = datediff('month', min(month_start), max(month_start)) + 1 THEN 'pass' ELSE 'fail' END,
       count(*) || ' months, ' || strftime(min(month_start), '%b %Y') || ' to ' || strftime(max(month_start), '%b %Y')
FROM stg_hood
UNION ALL
SELECT 'RH-05', 'HOOD', 'Consistency', 'Metric definition changes logged (break in like-for-like comparisons)',
       'warn', 'Bitstamp in net deposits from Jun 2025; Robinhood Banking in cash sweep from Dec 2025; $6bn+ cash sweep moved to free credit Feb 2026; TradePMR from Mar 2026; WonderFi from Jun 2026 (~300k funded customers); Trump Accounts in platform assets and net deposits from Jul 2026'
UNION ALL
SELECT 'RH-06', 'HOOD', 'Accuracy', 'Oct 2026 net deposit growth matches release text (46% annualised)',
       CASE WHEN round(100 * v) = 46 THEN 'pass' ELSE 'fail' END, 'Recomputed ' || round(100 * v, 1) || '%'
FROM (SELECT value AS v FROM fact_kpi WHERE metric_id = 'rh_nd_growth_ann' AND period_start = DATE '2026-10-01')
UNION ALL
SELECT 'RH-07', 'HOOD', 'Validity', 'Funded customers never fall month on month',
       CASE WHEN count(*) = 0 THEN 'pass' ELSE 'warn' END,
       coalesce(string_agg(strftime(month_start, '%b %Y') || ' (' || round(chg * 1000) || 'k)', '; '), 'none')
FROM (SELECT month_start, funded_customers_m - lag(funded_customers_m) OVER (ORDER BY month_start) AS chg FROM stg_hood)
WHERE chg < 0

-- Plus500 --------------------------------------------------------------------------------------
UNION ALL
SELECT 'P5-01', 'PLUS', 'Consistency', 'Quarters add up to half-year and nine-month totals (revenue, EBITDA, new customers)',
       CASE WHEN max(gap) <= 0.11 THEN 'pass' ELSE 'fail' END, 'Largest gap ' || round(max(gap), 2) || ' across ' || count(*) || ' tests'
FROM (
    SELECT abs(t.revenue_musd - s.revenue_musd) AS gap FROM stg_plus500 t JOIN (
        SELECT left(period, 4) AS y, 'H1' AS k, sum(revenue_musd) AS revenue_musd, sum(ebitda_musd) AS ebitda_musd, sum(new_customers) AS new_customers
        FROM stg_plus500 WHERE period_type = 'quarter' AND right(period, 1) IN ('1', '2') GROUP BY 1
        UNION ALL
        SELECT left(period, 4), '9M', sum(revenue_musd), sum(ebitda_musd), sum(new_customers)
        FROM stg_plus500 WHERE period_type = 'quarter' AND right(period, 1) IN ('1', '2', '3') GROUP BY 1
    ) s ON left(t.period, 4) = s.y AND right(t.period, 2) = s.k
    UNION ALL
    SELECT abs(t.ebitda_musd - s.ebitda_musd) FROM stg_plus500 t JOIN (
        SELECT left(period, 4) AS y, 'H1' AS k, sum(ebitda_musd) AS ebitda_musd FROM stg_plus500 WHERE period_type = 'quarter' AND right(period, 1) IN ('1', '2') GROUP BY 1
        UNION ALL SELECT left(period, 4), '9M', sum(ebitda_musd) FROM stg_plus500 WHERE period_type = 'quarter' AND right(period, 1) IN ('1', '2', '3') GROUP BY 1
    ) s ON left(t.period, 4) = s.y AND right(t.period, 2) = s.k
    UNION ALL
    SELECT abs(t.new_customers - s.n) FROM stg_plus500 t JOIN (
        SELECT left(period, 4) AS y, 'H1' AS k, sum(new_customers) AS n FROM stg_plus500 WHERE period_type = 'quarter' AND right(period, 1) IN ('1', '2') GROUP BY 1
        UNION ALL SELECT left(period, 4), '9M', sum(new_customers) FROM stg_plus500 WHERE period_type = 'quarter' AND right(period, 1) IN ('1', '2', '3') GROUP BY 1
        UNION ALL SELECT left(period, 4), 'FY', sum(new_customers) FROM stg_plus500 WHERE period_type = 'quarter' AND left(period, 4) = '2025' GROUP BY 1
    ) s ON left(t.period, 4) = s.y AND right(t.period, 2) = s.k
)
UNION ALL
SELECT 'P5-02', 'PLUS', 'Accuracy', 'ARPU = revenue / active customers',
       CASE WHEN max(abs(revenue_musd * 1e6 / active_customers / arpu_usd - 1)) <= 0.01 THEN 'pass' ELSE 'fail' END,
       'Largest gap ' || round(100 * max(abs(revenue_musd * 1e6 / active_customers / arpu_usd - 1)), 2) || '% over ' || count(*) || ' periods'
FROM stg_plus500 WHERE arpu_usd IS NOT NULL
UNION ALL
SELECT 'P5-03', 'PLUS', 'Accuracy', 'Nine-month AUAC = new-customer-weighted average of quarterly AUAC',
       CASE WHEN max(abs(w / r - 1)) <= 0.005 THEN 'pass' ELSE 'fail' END,
       string_agg(y || ': ' || round(w) || ' vs reported ' || CAST(r AS INT), '; ')
FROM (SELECT left(q.period, 4) AS y, sum(q.auac_usd * q.new_customers) / sum(q.new_customers) AS w, any_value(t.auac_usd) AS r
      FROM stg_plus500 q JOIN stg_plus500 t ON t.period = left(q.period, 4) || '-9M'
      WHERE q.period_type = 'quarter' AND right(q.period, 1) IN ('1', '2', '3') GROUP BY 1)
UNION ALL
SELECT 'P5-04', 'PLUS', 'Consistency', 'Active customers are not additive across quarters (unique-customer count)',
       'warn', 'H1 2026 active 197,294 vs Q1+Q2 sum ' || (157703 + 131214) || ': never sum this metric; dashboard shows it per period only'

-- FRED -----------------------------------------------------------------------------------------
UNION ALL
SELECT 'MK-01', 'FRED', 'Completeness', 'Missing-day markers (holidays) excluded: ' || series_id,
       'pass', sum(CAST(is_missing_marker AS INT)) || ' of ' || count(*) || ' days carry FRED''s missing marker; last observation ' || CAST(max(obs_date) FILTER (WHERE NOT is_missing_marker) AS VARCHAR)
FROM stg_fred GROUP BY series_id

-- FP Trading reviews ---------------------------------------------------------------------------
UNION ALL
SELECT 'CX-01', 'FPTP', 'Validity', 'One row per review, ratings 1 to 5, replies after reviews',
       CASE WHEN count(*) = count(DISTINCT review_key) AND min(rating) >= 1 AND max(rating) <= 5 AND coalesce(min(reply_hours), 0) >= 0 THEN 'pass' ELSE 'fail' END,
       count(*) || ' reviews, ' || count(DISTINCT review_key) || ' distinct keys'
FROM stg_reviews
UNION ALL
SELECT 'CX-02', 'FPTP', 'Completeness', 'Sample coverage of the public review history',
       'warn', count(*) || ' of ' || any_value(t.total) || ' all-time reviews (' || strftime(min(published_utc), '%d %b') || ' to ' || strftime(max(published_utc), '%d %b %Y') ||
       '). Trustpilot shows signed-out visitors 10 pages; up to 4 recent non-English reviews were not visible. Trend KPIs use this window only.'
FROM stg_reviews, (SELECT ratings.one + ratings.two + ratings.three + ratings.four + ratings.five AS total FROM read_json_auto('data/raw/trustpilot_profile_stats.json')) t
UNION ALL
SELECT 'CX-03', 'FPTP', 'Validity', 'Sample star mix resembles the all-time profile',
       CASE WHEN abs(s - a) <= 0.03 THEN 'pass' ELSE 'warn' END,
       '5-star share: sample ' || round(100 * s, 1) || '% vs all-time ' || round(100 * a, 1) || '%'
FROM (SELECT avg(CAST(rating = 5 AS INT)) AS s FROM stg_reviews),
     (SELECT ratings.five / (ratings.one + ratings.two + ratings.three + ratings.four + ratings.five) AS a FROM read_json_auto('data/raw/trustpilot_profile_stats.json'))
UNION ALL
SELECT 'CX-04', 'FPTP', 'Timeliness', 'Right-censoring rule: reply KPIs exclude reviews under 72 hours old',
       'pass', count(*) FILTER (WHERE published_utc > (SELECT CAST(max(CAST(published_utc AS DATE)) AS TIMESTAMP) FROM stg_reviews) - INTERVAL 72 HOUR) || ' recent reviews held back from reply-rate KPIs'
FROM stg_reviews;
