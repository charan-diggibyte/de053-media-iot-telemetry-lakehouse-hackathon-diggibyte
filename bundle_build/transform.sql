-- Job task 2: Lakeflow Declarative Pipeline (serverless, triggered by the job).
-- Streaming tables are checkpointed, so each Bronze file is split into lines exactly once.

-- BRONZE, Provider A: raw CSV lines, header removed, with file and line lineage.
CREATE OR REFRESH STREAMING TABLE gurram_charan.bronze.csv_feed_lines
(CONSTRAINT traceable EXPECT (record_id IS NOT NULL) ON VIOLATION FAIL UPDATE)
COMMENT 'Bronze, Provider A (Smart-TV player CSV export). One row per original data line, unchanged, with file and line number.'
AS
WITH lines AS (
  SELECT file_id, source, file_name, batch, arrived_at, ingested_at, first_run_id,
    substring_index(payload, chr(10), 1) AS csv_header,
    posexplode(split(regexp_replace(payload, r'\r?\n\z',''), r'\r?\n', -1)) AS (pos, raw_line)
  FROM STREAM(gurram_charan.bronze.raw_files) WHERE source='csv'
)
SELECT sha2(concat(file_id,':',pos+1),256) AS record_id, file_id, source, file_name, batch,
  arrived_at, ingested_at, first_run_id, pos+1 AS line_number, raw_line, csv_header
FROM lines WHERE pos>0;

-- BRONZE, Provider B: raw JSON Lines, one row per original line.
CREATE OR REFRESH STREAMING TABLE gurram_charan.bronze.json_feed_lines
(CONSTRAINT traceable EXPECT (record_id IS NOT NULL) ON VIOLATION FAIL UPDATE)
COMMENT 'Bronze, Provider B (streaming-app JSON Lines feed). One row per original line, unchanged, with file and line number.'
AS
WITH lines AS (
  SELECT file_id, source, file_name, batch, arrived_at, ingested_at, first_run_id,
    posexplode(split(regexp_replace(payload, r'\r?\n\z',''), r'\r?\n', -1)) AS (pos, raw_line)
  FROM STREAM(gurram_charan.bronze.raw_files) WHERE source='jsonl'
)
SELECT sha2(concat(file_id,':',pos+1),256) AS record_id, file_id, source, file_name, batch,
  arrived_at, ingested_at, first_run_id, pos+1 AS line_number, raw_line
FROM lines;

-- SILVER: every Bronze line from both providers gets exactly one outcome and reason.
-- Each provider is parsed by its own parser, then conformed to one shape. Rules come from the source registry.
CREATE OR REFRESH MATERIALIZED VIEW gurram_charan.silver.record_quality_outcomes
(CONSTRAINT readable_and_valid EXPECT (disposition <> 'QUARANTINED'),
 CONSTRAINT not_a_repeat EXPECT (disposition NOT IN ('DUPLICATE','CONFLICT')),
 CONSTRAINT on_time EXPECT (NOT is_late))
COMMENT 'Silver ledger. Every source line from both providers with its outcome: ACCEPTED, QUARANTINED, DUPLICATE or CONFLICT, plus the reason code.'
AS
WITH csv_parsed AS (
  SELECT l.*, from_csv(l.raw_line,
      'event_id STRING,device_id STRING,event_time STRING,region STRING,latency_ms STRING,buffer_ms STRING,expected_anomaly STRING,corrupt STRING',
      map('columnNameOfCorruptRecord','corrupt')) AS c
  FROM gurram_charan.bronze.csv_feed_lines l
), csv_conformed AS (
  SELECT p.record_id, p.file_id, p.source, p.file_name, p.batch, p.arrived_at, p.ingested_at,
    p.first_run_id, p.line_number, p.raw_line,
    p.c.event_id AS event_id, p.c.device_id AS device_id, p.c.event_time AS event_time_raw,
    p.c.region AS region, p.c.latency_ms AS latency_raw, p.c.buffer_ms AS buffer_raw,
    p.c.expected_anomaly AS label_raw, CAST(NULL AS STRING) AS firmware_version,
    CASE WHEN r.source IS NULL THEN 'UNREGISTERED_SOURCE'
         WHEN p.csv_header <> r.expected_header THEN 'CSV_HEADER_MISMATCH'
         WHEN p.c.corrupt IS NOT NULL THEN 'MALFORMED_CSV' END AS schema_error,
    r.late_threshold_minutes, r.max_future_skew_minutes, r.max_latency_ms
  FROM csv_parsed p LEFT JOIN gurram_charan.ops.source_registry r ON r.source=p.source
), json_parsed AS (
  SELECT l.*, from_json(l.raw_line, 'MAP<STRING,STRING>') AS j
  FROM gurram_charan.bronze.json_feed_lines l
), json_conformed AS (
  SELECT p.record_id, p.file_id, p.source, p.file_name, p.batch, p.arrived_at, p.ingested_at,
    p.first_run_id, p.line_number, p.raw_line,
    p.j['event_id'] AS event_id, p.j['device_id'] AS device_id, p.j['event_time'] AS event_time_raw,
    p.j['region'] AS region, p.j['latency_ms'] AS latency_raw, p.j['buffer_ms'] AS buffer_raw,
    p.j['expected_anomaly'] AS label_raw, p.j['firmware_version'] AS firmware_version,
    CASE WHEN r.source IS NULL THEN 'UNREGISTERED_SOURCE'
         WHEN p.j IS NULL THEN 'MALFORMED_JSON'
         WHEN size(array_except(r.required_fields, map_keys(p.j)))>0 THEN 'MISSING_FIELD'
         WHEN size(array_except(map_keys(p.j), r.allowed_fields))>0 THEN 'UNAPPROVED_SCHEMA' END AS schema_error,
    r.late_threshold_minutes, r.max_future_skew_minutes, r.max_latency_ms
  FROM json_parsed p LEFT JOIN gurram_charan.ops.source_registry r ON r.source=p.source
), typed AS (
  SELECT record_id, file_id, source, file_name, batch, arrived_at, ingested_at, first_run_id,
    line_number, raw_line, event_id, device_id, try_cast(event_time_raw AS TIMESTAMP) AS event_time,
    region, try_cast(latency_raw AS DOUBLE) AS latency_ms, try_cast(buffer_raw AS DOUBLE) AS buffer_ms,
    try_cast(label_raw AS INT) AS expected_anomaly, firmware_version, schema_error,
    late_threshold_minutes, max_future_skew_minutes, max_latency_ms
  FROM (SELECT * FROM csv_conformed UNION ALL SELECT * FROM json_conformed)
), checked AS (
  SELECT *, (unix_millis(arrived_at)-unix_millis(event_time))/60000.0 AS arrival_delay_minutes,
    coalesce(schema_error, CASE
      WHEN nullif(trim(event_id),'') IS NULL THEN 'MISSING_EVENT_ID'
      WHEN nullif(trim(device_id),'') IS NULL THEN 'MISSING_DEVICE_ID'
      WHEN nullif(trim(region),'') IS NULL THEN 'MISSING_REGION'
      WHEN event_time IS NULL
        OR (unix_millis(event_time)-unix_millis(arrived_at))/60000.0 > max_future_skew_minutes THEN 'INVALID_TIME'
      WHEN latency_ms IS NULL OR NOT(latency_ms BETWEEN 0 AND max_latency_ms) THEN 'INVALID_LATENCY'
      WHEN buffer_ms IS NULL OR NOT(buffer_ms BETWEEN 0 AND max_latency_ms) THEN 'INVALID_BUFFER'
    END) AS defect,
    to_json(struct(device_id,event_time,region,latency_ms,buffer_ms,firmware_version)) AS signature
  FROM typed
), ranked AS (
  -- First valid delivery of a (source, event_id) wins. Later copies are compared to it.
  SELECT *, first_value(record_id) OVER w AS keeper, first_value(signature) OVER w AS original
  FROM checked
  WINDOW w AS (PARTITION BY source, event_id ORDER BY (defect IS NOT NULL), ingested_at, file_id, line_number)
)
SELECT * EXCEPT(signature, original, defect, late_threshold_minutes, max_future_skew_minutes, max_latency_ms),
  CASE WHEN defect IS NOT NULL THEN 'QUARANTINED' WHEN record_id=keeper THEN 'ACCEPTED'
       WHEN signature=original THEN 'DUPLICATE' ELSE 'CONFLICT' END AS disposition,
  coalesce(defect, CASE WHEN record_id<>keeper THEN
      IF(signature=original,'SAME_KEY_SAME_PAYLOAD','SAME_KEY_DIFFERENT_PAYLOAD') END) AS reason,
  coalesce(defect IS NULL AND arrival_delay_minutes > late_threshold_minutes, false) AS is_late
FROM ranked;

-- SILVER: the trusted, conformed readings. One row per (source, event_id) from both providers.
CREATE OR REFRESH MATERIALIZED VIEW gurram_charan.silver.playback_events
(CONSTRAINT valid_latency EXPECT (latency_ms BETWEEN 0 AND 86400000) ON VIOLATION FAIL UPDATE,
 CONSTRAINT has_keys EXPECT (event_id IS NOT NULL AND device_id IS NOT NULL) ON VIOLATION FAIL UPDATE)
COMMENT 'Silver. Trusted playback readings from both providers in one conformed shape, de-duplicated, with source lineage.'
AS SELECT record_id, file_id, source, file_name, line_number, batch, first_run_id, event_id, device_id,
  event_time, region, latency_ms, buffer_ms, expected_anomaly, firmware_version,
  round(arrival_delay_minutes, 2) AS arrival_delay_minutes, is_late
FROM gurram_charan.silver.record_quality_outcomes WHERE disposition='ACCEPTED';

-- GOLD staging: regional hourly health. The job publishes it only after the quality gate passes.
CREATE OR REFRESH MATERIALIZED VIEW gurram_charan.gold.playback_health_hourly_candidate
COMMENT 'Gold staging (internal). Regional hourly playback health. Published to the Gold table only after the quality gate passes.'
AS SELECT region, date_trunc('hour', event_time) AS event_hour,
  count(*) AS events, count_if(source='csv') AS csv_events, count_if(source='jsonl') AS json_events,
  count(DISTINCT device_id) AS devices,
  round(avg(latency_ms), 2) AS avg_ms, percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_ms,
  count_if(is_late) AS late_events, count_if(buffer_ms>0) AS buffered_events,
  count(DISTINCT IF(buffer_ms>=500, device_id, NULL)) AS stalled_devices,
  sum(buffer_ms) AS total_buffer_ms
FROM gurram_charan.silver.playback_events GROUP BY region, date_trunc('hour', event_time);
