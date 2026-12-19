-- Job task 3 (SQL): quality gate, operational views, anomaly scoring, then publish Gold.
UPDATE gurram_charan.ops.pipeline_run_log SET stage='QUALITY_GATE' WHERE run_id=cast(:rid AS STRING);

-- OPS: work queue of held-back records, explained with the rule catalog and prioritised by severity.
CREATE OR REPLACE VIEW gurram_charan.ops.exception_queue
COMMENT 'Every source line that was not accepted, with the rule in plain English, severity, owner and the safe next step.'
AS SELECT o.record_id, o.file_id, o.source, o.file_name, o.line_number, o.batch, o.raw_line,
  o.event_id, o.device_id, o.region, o.disposition, o.reason, o.arrival_delay_minutes, o.keeper,
  coalesce(r.check_type, 'UNKNOWN') AS check_type, coalesce(r.severity, 'HIGH') AS severity,
  coalesce(r.plain_english, 'Unknown rule. Escalate to data engineering.') AS plain_english,
  coalesce(r.suggested_action, 'Review the raw line and escalate.') AS suggested_action,
  coalesce(r.owner_team, 'Data engineering') AS owner_team,
  CASE coalesce(r.severity, 'HIGH') WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 WHEN 'LOW' THEN 3 ELSE 4 END AS priority_rank
FROM gurram_charan.silver.record_quality_outcomes o LEFT JOIN gurram_charan.ops.dq_rule_catalog r ON r.rule_code=o.reason
WHERE o.disposition<>'ACCEPTED';

-- OPS: per-file reconciliation. Every promised line must be accounted for exactly once.
CREATE OR REPLACE VIEW gurram_charan.ops.file_reconciliation
COMMENT 'Per file: rows promised by the provider vs lines read vs accepted, quarantined, duplicate and conflict. reconciled = true means nothing was lost.'
AS WITH counts AS (
 SELECT file_id, count(*) AS observed, count(DISTINCT record_id) AS distinct_records,
   count_if(disposition='ACCEPTED') AS accepted, count_if(disposition='QUARANTINED') AS quarantined,
   count_if(disposition='DUPLICATE') AS duplicates, count_if(disposition='CONFLICT') AS conflicts,
   count_if(disposition='ACCEPTED' AND is_late) AS late_rows,
   count_if(disposition='QUARANTINED' AND reason IN ('CSV_HEADER_MISMATCH','MALFORMED_CSV','MALFORMED_JSON','MISSING_FIELD','UNAPPROVED_SCHEMA','UNREGISTERED_SOURCE')) AS schema_errors,
   count_if(firmware_version IS NOT NULL) AS firmware_rows,
   count_if(reason LIKE 'MISSING%') AS incomplete
 FROM gurram_charan.silver.record_quality_outcomes GROUP BY file_id
), silver AS (SELECT file_id, count(*) AS persisted FROM gurram_charan.silver.playback_events GROUP BY file_id)
SELECT f.file_id, f.source, f.file_name, f.batch, f.first_run_id, f.expected_rows, c.* EXCEPT(file_id),
 coalesce(s.persisted, 0) AS silver_rows,
 coalesce(f.expected_rows=c.observed AND c.distinct_records=c.observed AND
   c.observed=c.accepted+c.quarantined+c.duplicates+c.conflicts AND
   coalesce(s.persisted, 0)=c.accepted, false) AS reconciled
FROM gurram_charan.bronze.raw_files f LEFT JOIN counts c USING(file_id) LEFT JOIN silver s USING(file_id);

-- QUALITY GATE: any failure stops the job here and the previous Gold stays published.
SELECT assert_true(count(*)>0 AND bool_and(reconciled), 'QUALITY: file reconciliation failed')
FROM gurram_charan.ops.file_reconciliation;
SELECT assert_true(count(*)=count(DISTINCT struct(source, event_id)), 'QUALITY: Silver key collision')
FROM gurram_charan.silver.playback_events;
SELECT assert_true(sum(events)=(SELECT count(*) FROM gurram_charan.silver.playback_events), 'QUALITY: Gold does not match Silver')
FROM gurram_charan.gold.playback_health_hourly_candidate;

-- GOLD (data science): explainable latency anomaly score per valid reading.
-- Baseline = mean and standard deviation of the baseline batch of each provider. Labels are never used here.
CREATE OR REPLACE VIEW gurram_charan.gold.latency_anomaly_scores
COMMENT 'Gold. z-score of each non-baseline reading against its provider baseline. HIGH means more than 3 standard deviations slower than normal.'
AS WITH training AS (
  SELECT source, count(*) AS n, avg(latency_ms) AS mean_ms, stddev_samp(latency_ms) AS sd_ms
  FROM gurram_charan.silver.playback_events WHERE batch='baseline' GROUP BY source
), scored AS (
  SELECT e.*, t.n, t.mean_ms, t.sd_ms,
    CASE WHEN t.n>=30 AND t.sd_ms>0 THEN (e.latency_ms-t.mean_ms)/t.sd_ms END AS z_score
  FROM gurram_charan.silver.playback_events e LEFT JOIN training t USING(source) WHERE e.batch<>'baseline'
)
SELECT *, CASE WHEN z_score IS NULL THEN 'UNSCORED' WHEN z_score>3 THEN 'HIGH' ELSE 'NORMAL' END AS prediction
FROM scored;

-- GOLD (data science): held-out evaluation of the detector against the synthetic labels.
CREATE OR REPLACE VIEW gurram_charan.gold.anomaly_model_evaluation
COMMENT 'Gold. Confusion matrix, precision and recall of the anomaly detector on held-out synthetic labels.'
AS WITH metrics AS (
 SELECT count(*) AS total,
 count_if(prediction='HIGH' AND expected_anomaly=1) AS tp,
 count_if(prediction='HIGH' AND expected_anomaly=0) AS fp,
 count_if(prediction='NORMAL' AND expected_anomaly=1) AS fn,
 count_if(prediction='NORMAL' AND expected_anomaly=0) AS tn
 FROM gurram_charan.gold.latency_anomaly_scores
)
SELECT *, total-tp-fp-fn-tn AS excluded, try_divide(tp, tp+fp) AS precision_score,
  try_divide(tp, tp+fn) AS recall_score FROM metrics;

-- GOLD: publish atomically. Replaces the previous snapshot only when every gate above passed.
CREATE OR REPLACE TABLE gurram_charan.gold.playback_health_hourly
COMMENT 'Gold. Published regional playback health per UTC event hour: volume, latency, buffering, stalls and per-provider counts.'
AS SELECT *, round(100.0*buffered_events/events, 2) AS buffering_pct,
  cast(:rid AS STRING) AS published_by_run_id, current_timestamp() AS published_at
FROM gurram_charan.gold.playback_health_hourly_candidate;

-- OPS: data-quality scorecard covering schema, completeness, validity, uniqueness, freshness and reconciliation.
CREATE OR REPLACE VIEW gurram_charan.ops.dq_check_results
COMMENT 'One row per data-quality check. PASS = clean. WARN = bad records were caught and held back, trusted data is safe. FAIL = the gate blocks publication.'
AS WITH o AS (SELECT * FROM gurram_charan.silver.record_quality_outcomes),
f AS (SELECT * FROM gurram_charan.ops.file_reconciliation),
g AS (SELECT max(published_at) AS published_at, sum(events) AS events FROM gurram_charan.gold.playback_health_hourly),
checks AS (
 SELECT 1 AS check_order, 'SCHEMA' AS check_type, 'Source structure matches the contract' AS check_name,
   count_if(reason IN ('CSV_HEADER_MISMATCH','MALFORMED_CSV','MALFORMED_JSON','MISSING_FIELD','UNAPPROVED_SCHEMA','UNREGISTERED_SOURCE')) AS affected,
   'WARN' AS status_if_affected, 'Broken or off-contract lines are quarantined, not loaded.' AS meaning FROM o
 UNION ALL SELECT 2, 'COMPLETENESS', 'Required values are present',
   count_if(reason LIKE 'MISSING%'), 'WARN', 'Readings without an ID, device or region are quarantined.' FROM o
 UNION ALL SELECT 3, 'VALIDITY', 'Values are in an allowed range',
   count_if(reason LIKE 'INVALID%'), 'WARN', 'Unreadable times or out-of-range latency and buffering are quarantined.' FROM o
 UNION ALL SELECT 4, 'UNIQUENESS', 'Each reading is counted once',
   count_if(disposition IN ('DUPLICATE','CONFLICT')), 'WARN', 'Repeats are held back. Conflicting repeats never overwrite the original.' FROM o
 UNION ALL SELECT 5, 'UNIQUENESS', 'Silver has one row per source and event ID',
   (SELECT count(*)-count(DISTINCT struct(source, event_id)) FROM gurram_charan.silver.playback_events), 'FAIL', 'Any collision would block publication.'
 UNION ALL SELECT 6, 'FRESHNESS', 'Readings arrived on time',
   count_if(disposition='ACCEPTED' AND is_late), 'WARN', 'Late readings are accepted and counted in the hour they happened.' FROM o
 UNION ALL SELECT 7, 'FRESHNESS', 'Gold includes every ingested file',
   (SELECT count(*) FROM gurram_charan.bronze.raw_files WHERE ingested_at > (SELECT published_at FROM g)), 'FAIL', 'Gold was published after the newest Bronze file.'
 UNION ALL SELECT 8, 'RECONCILIATION', 'Every promised line is accounted for',
   (SELECT count_if(NOT reconciled) FROM f), 'FAIL', 'Provider row count = lines read = accepted + held back, for every file.'
 UNION ALL SELECT 9, 'RECONCILIATION', 'Gold totals equal Silver',
   (SELECT abs(coalesce((SELECT events FROM g), 0) - count(*)) FROM gurram_charan.silver.playback_events), 'FAIL', 'Published Gold event count equals trusted Silver rows.'
)
SELECT check_order, check_type, check_name, affected AS records_affected,
  CASE WHEN affected=0 THEN 'PASS' ELSE status_if_affected END AS status, meaning
FROM checks;

MERGE INTO gurram_charan.ops.pipeline_run_log r USING (
 SELECT sum(observed) input_rows, sum(accepted) accepted, sum(quarantined) quarantined,
   sum(duplicates) duplicates, sum(conflicts) conflicts, sum(late_rows) late_rows,
   count_if(first_run_id=cast(:rid AS STRING)) new_files,
   (SELECT count(*) FROM gurram_charan.gold.latency_anomaly_scores WHERE batch=:batch AND prediction='HIGH') anomalies
 FROM gurram_charan.ops.file_reconciliation WHERE batch=:batch
) q ON r.run_id=cast(:rid AS STRING)
WHEN MATCHED THEN UPDATE SET stage='EXPLAIN', input_rows=q.input_rows, accepted=q.accepted,
 quarantined=q.quarantined, duplicates=q.duplicates, conflicts=q.conflicts, new_files=q.new_files,
 late_rows=q.late_rows, anomalies=q.anomalies;
