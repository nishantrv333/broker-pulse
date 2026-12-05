-- 03_kpi_status.sql : compare every KPI with its target and threshold, as defined in
-- config/kpi_dictionary.csv. Two target rules:
--   trailing_mean : expected value = mean of the previous 12 periods; deviation measured in
--                   standard deviations of those periods (stock metrics are tested on their
--                   month-on-month change, so a growing balance is not flagged for growing)
--   fixed         : a service level agreed with the department head (customer experience)

CREATE OR REPLACE TABLE kpi_series AS
WITH base AS (
    SELECT f.*, d.metric_name, d.department, d.owner_role, d.unit, d.direction, d.status_basis,
           d.target_rule, d.target_value, d.amber_threshold, d.red_threshold,
           lag(f.value)     OVER p AS prev_value,
           lag(f.value, 12) OVER p AS value_12_back,
           lag(f.value, 4)  OVER p AS value_4_back
    FROM fact_kpi f JOIN dim_metric d USING (metric_id)
    WHERE f.value IS NOT NULL
    WINDOW p AS (PARTITION BY f.metric_id ORDER BY f.period_start)
), chg AS (
    SELECT *,
           value / nullif(prev_value, 0) - 1 AS pop_change,
           CASE WHEN grain = 'quarter' THEN value / nullif(value_4_back, 0) - 1
                ELSE value / nullif(value_12_back, 0) - 1 END AS yoy_change,
           CASE WHEN status_basis = 'mom_change' THEN value / nullif(prev_value, 0) - 1 ELSE value END AS test_value
    FROM base
), roll AS (
    SELECT *,
           avg(test_value)         OVER w AS expected,
           stddev_samp(test_value) OVER w AS expected_sd,
           count(test_value)       OVER w AS n_history
    FROM chg
    WINDOW w AS (PARTITION BY metric_id ORDER BY period_start ROWS BETWEEN 12 PRECEDING AND 1 PRECEDING)
)
SELECT *,
       CASE WHEN status_basis = 'mom_change' THEN prev_value * (1 + expected) ELSE expected END AS target_level,
       (test_value - expected) / nullif(expected_sd, 0) AS z_score,
       CASE direction WHEN 'higher' THEN -z_score WHEN 'lower' THEN z_score END AS adverse_z,
       CASE
           WHEN target_rule = 'context'                    THEN 'context'
           WHEN n_history < 3 OR expected_sd IS NULL        THEN 'insufficient_history'
           WHEN adverse_z >= red_threshold                 THEN 'off_track'
           WHEN adverse_z >= amber_threshold               THEN 'watch'
           WHEN adverse_z <= -2                            THEN 'favourable_outlier'
           ELSE 'on_track'
       END AS status
FROM roll
ORDER BY metric_id, period_start;

-- Customer experience snapshot (fixed SLA targets) ------------------------------------------
-- Reply KPIs only count reviews at least 72 hours old: a review posted this morning has not
-- had a fair chance to be answered (right-censoring rule).
CREATE OR REPLACE TABLE cx_snapshot AS
WITH p AS (SELECT max(review_date) AS asof, min(review_date) AS first_day FROM fact_review),
last30  AS (SELECT r.* FROM fact_review r, p WHERE r.review_date > p.asof - INTERVAL 30 DAY),
matured AS (SELECT r.* FROM fact_review r, p WHERE r.published_utc <= CAST(p.asof AS TIMESTAMP) - INTERVAL 72 HOUR),
vals AS (
    SELECT 'cx_avg_rating_30d' AS metric_id, avg(rating) AS value, count(*) AS n, 'last 30 days' AS window_label FROM last30
    UNION ALL SELECT 'cx_negative_share_30d', avg(CAST(is_negative AS INT)), count(*), 'last 30 days' FROM last30
    UNION ALL SELECT 'cx_reply_rate_negative', avg(has_reply), count(*), 'all 1-3 star reviews in sample, 72h+ old' FROM matured WHERE is_negative
    UNION ALL SELECT 'cx_reply_rate_all', avg(has_reply), count(*), 'all reviews in sample, 72h+ old' FROM matured
    UNION ALL SELECT 'cx_median_reply_hours', median(reply_hours), count(*), 'replied reviews in sample' FROM fact_review WHERE has_reply = 1
)
SELECT v.*, d.metric_name, d.department, d.owner_role, d.unit, d.direction, d.target_value,
       d.amber_threshold, d.red_threshold, p.asof AS period_start,
       CASE
           WHEN d.direction = 'higher' AND v.value < d.red_threshold   THEN 'off_track'
           WHEN d.direction = 'higher' AND v.value < d.amber_threshold THEN 'watch'
           WHEN d.direction = 'lower'  AND v.value > d.red_threshold   THEN 'off_track'
           WHEN d.direction = 'lower'  AND v.value > d.amber_threshold THEN 'watch'
           ELSE 'on_track'
       END AS status
FROM vals v JOIN dim_metric d USING (metric_id), p;

-- Latest value of every KPI, one row each: the dashboard's scorecard ---------------------------
CREATE OR REPLACE TABLE kpi_latest AS
SELECT metric_id, metric_name, department, owner_role, source_id, grain, unit, direction,
       period_start, value, prev_value, pop_change, yoy_change, target_level AS target,
       z_score, status, n_history AS n
FROM kpi_series
QUALIFY row_number() OVER (PARTITION BY metric_id ORDER BY period_start DESC) = 1
UNION ALL
SELECT metric_id, metric_name, department, owner_role, 'FPTP', 'window', unit, direction,
       period_start, value, NULL, NULL, NULL, target_value, NULL, status, n
FROM cx_snapshot;

-- Exception report: everything that needs a human this cycle -----------------------------------
CREATE OR REPLACE TABLE kpi_exceptions AS
SELECT *,
       CASE status WHEN 'off_track' THEN 1 WHEN 'watch' THEN 2 WHEN 'favourable_outlier' THEN 3 END AS priority
FROM kpi_latest
WHERE status IN ('off_track', 'watch', 'favourable_outlier')
ORDER BY priority, department;
