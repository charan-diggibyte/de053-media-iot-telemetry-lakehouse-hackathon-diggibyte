-- Job task 1 (SQL): log the run, check the delivery contract, copy new files into Bronze.
MERGE INTO gurram_charan.ops.pipeline_run_log t USING (SELECT cast(:rid AS STRING) run_id, :batch batch) s ON t.run_id=s.run_id
WHEN MATCHED THEN UPDATE SET status='RUNNING', stage='INGEST', finished_at=NULL, category=NULL
WHEN NOT MATCHED THEN INSERT(run_id,batch,started_at,status,stage)
VALUES(s.run_id,s.batch,current_timestamp(),'RUNNING','INGEST');

-- Source contract: both registered providers must have delivered an intact file.
SELECT assert_true(count(*)=(SELECT count(*) FROM gurram_charan.ops.source_registry) AND count(DISTINCT i.source)=count(*) AND
  bool_and(i.expected_rows>0 AND sha2(i.payload,256)=i.file_id AND r.source IS NOT NULL),
  'SOURCE_CONTRACT: expected one intact file from every registered provider for the requested batch')
FROM gurram_charan.bronze.landing_inbox i LEFT JOIN gurram_charan.ops.source_registry r ON r.source=i.source WHERE i.batch=:batch;

-- Dependency: an incident batch is only meaningful after the baseline exists.
SELECT assert_true(:batch='baseline' OR count(*)=(SELECT count(*) FROM gurram_charan.ops.source_registry),
  'DEPENDENCY: run the baseline batch first')
FROM gurram_charan.bronze.raw_files WHERE batch='baseline';

-- Idempotent copy: a file whose SHA-256 is already in Bronze is skipped, never duplicated.
MERGE INTO gurram_charan.bronze.raw_files t USING (SELECT * FROM gurram_charan.bronze.landing_inbox WHERE batch=:batch) s
ON t.file_id=s.file_id
WHEN NOT MATCHED THEN INSERT(file_id,source,file_name,batch,arrived_at,expected_rows,payload,ingested_at,first_run_id)
VALUES(s.file_id,s.source,s.file_name,s.batch,s.arrived_at,
  s.expected_rows,s.payload,current_timestamp(),cast(:rid AS STRING));
UPDATE gurram_charan.ops.pipeline_run_log SET stage='TRANSFORM' WHERE run_id=cast(:rid AS STRING);
