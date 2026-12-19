-- Databricks notebook source
-- MAGIC %md
-- MAGIC # DE-053 Playback Control | Trace & evidence notebook
-- MAGIC
-- MAGIC Read-only queries that prove the platform works. Attach to your SQL warehouse and click Run all.
-- MAGIC
-- MAGIC | Schema | What it holds |
-- MAGIC | --- | --- |
-- MAGIC | `bronze` | Original files and original lines, one table per provider (`csv_feed_lines`, `json_feed_lines`) |
-- MAGIC | `silver` | Every line with its outcome (`record_quality_outcomes`) and the trusted, conformed readings (`playback_events`) |
-- MAGIC | `gold` | Published regional health (`playback_health_hourly`), anomaly scores and model evaluation |
-- MAGIC | `ops` | Run log, reconciliation, DQ scorecard, exception queue, AI briefs, audit, and the config tables |

-- COMMAND ----------
-- MAGIC %md ## 1. Run log: what each job run did

-- COMMAND ----------
SELECT * FROM gurram_charan.ops.pipeline_run_log ORDER BY started_at DESC;

-- COMMAND ----------
-- MAGIC %md ## 2. Data-quality scorecard and file reconciliation

-- COMMAND ----------
SELECT * FROM gurram_charan.ops.dq_check_results ORDER BY check_order;

-- COMMAND ----------
SELECT * FROM gurram_charan.ops.file_reconciliation ORDER BY file_name;

-- COMMAND ----------
-- MAGIC %md ## 3. Held-back records, explained

-- COMMAND ----------
SELECT priority_rank, severity, file_name, line_number, disposition, reason, plain_english, suggested_action, raw_line
FROM gurram_charan.ops.exception_queue ORDER BY priority_rank, file_name, line_number;

-- COMMAND ----------
-- MAGIC %md ## 4. Trace one reading from the provider file to the published Gold number

-- COMMAND ----------
SELECT b.file_name, b.line_number, b.raw_line, b.record_id, s.source, s.event_id, s.region,
  g.event_hour, g.events, g.p95_ms, g.published_by_run_id
FROM gurram_charan.bronze.csv_feed_lines b
JOIN gurram_charan.silver.playback_events s USING(record_id)
JOIN gurram_charan.gold.playback_health_hourly g ON s.region=g.region AND date_trunc('hour', s.event_time)=g.event_hour
WHERE s.event_id='csv-incident-0004';

-- COMMAND ----------
-- MAGIC %md ## 5. Anomaly detection: scores and held-out evaluation

-- COMMAND ----------
SELECT event_id, source, region, device_id, latency_ms, n, round(mean_ms,2) AS mean_ms, round(sd_ms,2) AS sd_ms,
  round(z_score,2) AS z_score, prediction, expected_anomaly
FROM gurram_charan.gold.latency_anomaly_scores WHERE prediction<>'NORMAL' ORDER BY z_score DESC;

-- COMMAND ----------
SELECT * FROM gurram_charan.gold.anomaly_model_evaluation;

-- COMMAND ----------
-- MAGIC %md ## 6. AI brief (with the exact evidence it was given) and operator audit trail

-- COMMAND ----------
SELECT run_id, created_at, model, explanation, evidence FROM gurram_charan.ops.ai_incident_briefs ORDER BY created_at DESC;

-- COMMAND ----------
SELECT requested_at, requested_by, action_id, record_id, action, mode, outcome
FROM gurram_charan.ops.operator_action_audit ORDER BY requested_at DESC;
