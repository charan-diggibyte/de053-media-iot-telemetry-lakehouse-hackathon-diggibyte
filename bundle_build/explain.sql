-- Job task 4 (SQL): build compact run evidence and ask the approved model for a grounded incident brief.
CREATE OR REPLACE VIEW gurram_charan.ops.ai_incident_evidence
COMMENT 'Compact JSON evidence per batch that the AI brief is allowed to use. Counts and codes only, no raw payloads or identities.'
AS WITH per_batch AS (
 SELECT batch, sum(observed) AS input_rows, sum(accepted) AS accepted, sum(quarantined) AS quarantined,
 sum(conflicts) AS conflicts, sum(duplicates) AS duplicates, sum(late_rows) AS late_but_accepted,
 sum(firmware_rows) AS firmware_v2_rows, bool_and(reconciled) AS all_files_reconciled,
 sort_array(collect_set(file_name)) AS files
 FROM gurram_charan.ops.file_reconciliation GROUP BY batch
), high_latency AS (
 SELECT batch, count(*) AS high_latency_events, count(DISTINCT device_id) AS affected_devices,
 sort_array(collect_set(region)) AS affected_regions, round(max(z_score), 2) AS max_z,
 min(event_id) AS example_high_latency_event
 FROM gurram_charan.gold.latency_anomaly_scores WHERE prediction='HIGH' GROUP BY batch
), defects AS (
 SELECT batch, sort_array(collect_set(reason)) AS reasons FROM gurram_charan.ops.exception_queue GROUP BY batch
)
SELECT b.batch, to_json(struct(b.*, h.high_latency_events, h.affected_devices, h.affected_regions, h.max_z,
 h.example_high_latency_event, d.reasons)) AS evidence
FROM per_batch b LEFT JOIN high_latency h USING(batch) LEFT JOIN defects d USING(batch)
WHERE b.quarantined+b.conflicts+b.duplicates+coalesce(h.high_latency_events, 0)>0;

-- One model call per new evidence. A replay with identical evidence reuses the stored brief.
INSERT INTO gurram_charan.ops.ai_incident_briefs
SELECT sha2(evidence, 256), cast(:rid AS STRING), current_timestamp(), evidence, 'system.ai.claude-haiku-5-5',
 ai_query('system.ai.claude-haiku-5-5', concat(
 'You are a data-operations assistant for a media streaming company. Write a short incident brief for a ',
 'non-technical operations manager using ONLY the JSON evidence below (synthetic data). ',
 'Use exactly four lines with these labels: ',
 'What happened: (records received, accepted and held back = quarantined + duplicates + conflicts, with reason codes in plain words; late_but_accepted readings were accepted, not held back). ',
 'Business impact: (high-latency readings, affected devices and regions; these are valid readings of slow playback). ',
 'Data safety: (whether every file reconciled and that held-back records were kept for review, not loaded or deleted). ',
 'Recommended next action: (one human review step). ',
 'Never guess a root cause that is not in the evidence. Never suggest deleting or editing data. Maximum 110 words. Evidence: ',
 evidence))
FROM gurram_charan.ops.ai_incident_evidence i LEFT ANTI JOIN gurram_charan.ops.ai_incident_briefs old ON sha2(i.evidence, 256)=old.evidence_id
WHERE batch=:batch;

UPDATE gurram_charan.ops.pipeline_run_log SET stage='DONE', finished_at=current_timestamp(),
 status=IF(quarantined+duplicates+conflicts+anomalies+late_rows>0, 'WITH_EXCEPTIONS', 'SUCCESS'),
 category=IF(quarantined+duplicates+conflicts>0, 'SOURCE_DATA', IF(anomalies>0, 'PLAYBACK_LATENCY', NULL))
WHERE run_id=cast(:rid AS STRING);
