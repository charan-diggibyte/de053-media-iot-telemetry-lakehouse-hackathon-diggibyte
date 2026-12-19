-- Job task 5 (SQL): runs only if an earlier task failed. Classifies the failure for operators.
UPDATE gurram_charan.ops.pipeline_run_log SET status='FAILED', finished_at=current_timestamp(),
 category=CASE WHEN stage='INGEST' AND batch='missing' THEN 'MISSING_INPUT'
 WHEN stage='INGEST' THEN 'INPUT_OR_DEPENDENCY'
 WHEN stage='TRANSFORM' THEN 'PIPELINE_TECHNICAL'
 WHEN stage='QUALITY_GATE' THEN 'CHECK_OR_PUBLICATION'
 WHEN stage='EXPLAIN' THEN 'AI_OR_LOGGING'
 ELSE 'TECHNICAL_REVIEW' END
WHERE run_id=cast(:rid AS STRING);
SELECT run_id, stage, category FROM gurram_charan.ops.pipeline_run_log WHERE run_id=cast(:rid AS STRING);
