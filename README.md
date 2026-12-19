# Playback Control — Media IoT Telemetry Lakehouse (DE-053)

> Diggibyte AI Day Hackathon · Problem **DE-053 IoT Telemetry Data Platform – Media Edition** · Databricks
> All data is **synthetic**. Nothing here contains customer, employee or production information.

Two device providers send playback telemetry (how fast video starts, how long it buffers) from smart TVs and
streaming apps. Today the business checks this by hand and cannot tell a technical glitch from bad source data.
**Playback Control** ingests both feeds into a governed lakehouse, keeps every original line as evidence, holds
bad records back with a plain-English reason, publishes a trusted regional scorecard only after a quality gate,
flags unusually slow playback with an explainable statistic, writes an AI incident brief grounded in the run
evidence, and gives operators an app (with an AI assistant) to inspect issues and record a safe, audited review.

| What | Where |
| --- | --- |
| Lakeflow job (run this) | [DE-053 \| Playback Control \| Job](https://diggibyte.databricks.com/jobs/758767151781526?o=7474644116043573) |
| ETL pipeline (a task inside the job) | [DE-053 \| Playback Control \| ETL](https://diggibyte.databricks.com/pipelines/135c827f-41fa-458b-a035-a04c6334dd0e?o=7474644116043573) |
| Dashboard (4 pages) | [DE-053 \| Playback Control](https://diggibyte.databricks.com/dashboardsv3/01f1fb7339241843a305e82cdc631b4f/published?o=7474644116043573) |
| App: overview, exception desk, AI assistant | [de053-gurram-playback-control](https://de053-gurram-playback-control-7474644116043573.aws.databricksapps.com) |
| Trace & evidence notebook | [Playback Trace and Audit](https://diggibyte.databricks.com/editor/notebooks/3902531701020608?o=7474644116043573) |
| Presentation | [`docs/DE-053-Playback-Control.pptx`](docs/DE-053-Playback-Control.pptx) (15 editable slides, speaker notes = recording script) |
| Demo recording script (3½ min) | [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) |

---

## 1. The idea in plain words (a parcel warehouse)

| Step | Real-world analogy | Lakehouse layer | What happens |
| --- | --- | --- | --- |
| 1. Receive | Mailroom logs each parcel and keeps it sealed | **Bronze** | Files are stored exactly as delivered. Each provider gets its own shelf. A parcel delivered twice is recognised by its fingerprint (SHA-256) and not stored again. |
| 2. Inspect | Inspectors open each parcel and check it | **Silver** | Every line is checked against the provider's contract. Good readings from both providers go into one common shape. Bad ones are set aside with a reason. Nothing is thrown away. |
| 3. Publish | Only checked goods go on the shop shelf | **Gold** | A quality gate proves every line is accounted for. Only then is the regional scorecard replaced. If anything fails, the last good scorecard stays. |
| 4. Explain & act | Control room watches, explains, signs off | **Ops** | Statistics flag slow playback, AI writes a brief from the evidence, an operator reviews held-back lines and records a dry-run decision. Every step is logged. |

## 2. Architecture

```text
 Provider A: Smart-TV CSV export ─┐                                         ┌─> Dashboard (4 pages)
 Provider B: App JSON Lines feed ─┤                                         ├─> App: overview, exception desk,
                                  ▼                                         │        AI assistant, dry-run review
 BRONZE  landing_inbox ─(ingest: contract check, SHA-256 dedupe)─> raw_files │
         raw_files ─(streaming, checkpointed)─> csv_feed_lines   (Provider A)│
                                             └> json_feed_lines  (Provider B)│
 SILVER  record_quality_outcomes  (every line: ACCEPTED / QUARANTINED /      │
         DUPLICATE / CONFLICT + reason; rules from ops.source_registry)       │
         playback_events          (trusted, conformed, one row per source+event)
 GOLD    playback_health_hourly_candidate ─(QUALITY GATE)─> playback_health_hourly
         latency_anomaly_scores, anomaly_model_evaluation                    │
 OPS     pipeline_run_log, pipeline_event_log, file_reconciliation,          │
         dq_check_results, exception_queue, ai_incident_evidence,            │
         ai_incident_briefs, operator_action_audit,                          ┘
         source_registry (config), dq_rule_catalog (config)

 Lakeflow job (one parameter: batch = baseline | incident | missing)
   ingest (SQL) ─> transform (Lakeflow Declarative Pipeline) ─> publish (SQL: quality gate + Gold)
   ─> explain (SQL: ai_query brief)      failure (SQL, runs only if a task failed: FAILED + category)
 Job + pipeline are deployed as code with Databricks Asset Bundles (databricks.yml, resources/lakehouse.yml).
```

### Why two Bronze tables but one Silver table? (design decision)

This is the standard medallion split: **Bronze is source-aligned, Silver is entity-aligned, Gold is business-aligned.**

* **Bronze — one table per provider** (`csv_feed_lines`, `json_feed_lines`). The providers have different formats,
  contracts, owners and failure modes. Keeping their raw lines apart means a schema change or outage in one feed
  can't break or hide the other, each can be governed and replayed on its own, and raw evidence stays exactly as
  received. (`landing_inbox` and `raw_files` hold the *file envelope* — like a mailroom log — so they track both
  providers with a `source` column.)
* **Silver — one conformed table** (`playback_events`). A playback reading is the same business thing whichever
  provider sent it. Each provider is parsed by **its own parser**, then conformed to one shape with a `source`
  lineage column. Rules, de-duplication (`source, event_id`) and downstream joins live in one place, so Gold and the
  anomaly model don't need to know there are two feeds. Adding a third provider = one Bronze table + one parser +
  one registry row.
* **Gold — business view** (`playback_health_hourly`), still showing each provider's contribution
  (`csv_events`, `json_events`).

### Why schemas `bronze / silver / gold / ops` (not `media53_*`)

Environments (dev / test / prod) are separated by **catalog**, not by schema prefix: the same code runs against
`dev_catalog.silver.playback_events` and `prod_catalog.silver.playback_events`. The prefix added noise, so it was
removed. `ops` keeps operational evidence and config together; permissions can still be granted per table.

## 3. Every table explained

Catalog: `gurram_charan`. Every table and view also carries a Unity Catalog **comment** (visible in Catalog Explorer).

### Bronze — raw evidence, never modified

| Table | Type | Grain | Purpose |
| --- | --- | --- | --- |
| `bronze.landing_inbox` | Delta table | 1 row per delivered file | Simulated drop folder: full original file content, provider, batch, promised row count, SHA-256. |
| `bronze.raw_files` | Delta, **append-only** | 1 row per unique file | Immutable file register. `MERGE` on SHA-256, so a re-delivered file is never stored twice. Records `first_run_id`. |
| `bronze.csv_feed_lines` | Streaming table | 1 row per CSV data line | Provider A lines, unchanged, with `record_id` (SHA-256 of file + line), file name, line number, header. Checkpointed: each file is split once. |
| `bronze.json_feed_lines` | Streaming table | 1 row per JSON line | Provider B lines, unchanged, same lineage columns. |

### Silver — validated

| Table | Type | Grain | Purpose |
| --- | --- | --- | --- |
| `silver.record_quality_outcomes` | Materialized view | 1 row per source line (both providers) | Parses each provider with its own parser, applies registry rules, assigns **exactly one** outcome: `ACCEPTED`, `QUARANTINED`, `DUPLICATE`, `CONFLICT`, plus `reason`, `keeper` (the accepted original) and `is_late`. Pipeline expectations report the counts. |
| `silver.playback_events` | Materialized view | 1 row per (`source`, `event_id`) | Trusted, typed, de-duplicated readings from both providers in one shape. Hard expectations: valid latency, keys present. |

### Gold — business-ready

| Table | Type | Grain | Purpose |
| --- | --- | --- | --- |
| `gold.playback_health_hourly_candidate` | Materialized view (internal) | region × UTC event hour | Staging aggregate built by the pipeline. Not for consumers. |
| `gold.playback_health_hourly` | Delta table | region × UTC event hour | **Published scorecard**: events, `csv_events`, `json_events`, devices, avg and P95 latency, late, buffering %, stalled devices (≥ 500 ms buffering), `published_by_run_id`, `published_at`. Replaced only after the quality gate. |
| `gold.latency_anomaly_scores` | View | 1 row per non-baseline reading | z-score vs the provider's baseline; `HIGH` if z > 3, `UNSCORED` if < 30 training rows or zero variance. |
| `gold.anomaly_model_evaluation` | View | 1 row | Confusion matrix, precision and recall against held-out synthetic labels. |

### Ops — logs, quality, AI, audit and config

| Table | Type | Purpose |
| --- | --- | --- |
| `ops.pipeline_run_log` | Delta table | Structured run log: run id, batch, status (`SUCCESS`, `WITH_EXCEPTIONS`, `FAILED`, `CANCELLED`), last stage, failure category, counts, `new_files`. |
| `ops.pipeline_event_log` | Lakeflow event log | Technical pipeline events (flow progress, expectation metrics) published by the pipeline. |
| `ops.file_reconciliation` | View | Per file: promised rows vs lines read vs accepted / quarantined / repeats / conflicts / late; `reconciled` = nothing lost. |
| `ops.dq_check_results` | View | 9-row scorecard covering **schema, completeness, validity, uniqueness, freshness, reconciliation**. PASS / WARN / FAIL. |
| `ops.exception_queue` | View | Held-back lines + plain-English meaning, severity, owner, safe next step, priority. Used by app and dashboard. |
| `ops.ai_incident_evidence` | View | Compact JSON evidence per batch (counts and codes only, no raw lines or identities). |
| `ops.ai_incident_briefs` | Delta table | AI brief + the exact evidence + model. Keyed by evidence hash: same evidence → no second model call. |
| `ops.operator_action_audit` | Delta table | App reviews: who, when, which record, `DRY_RUN`, `RECORDED_NO_TELEMETRY_CHANGE`. |
| `ops.source_registry` | Config table | **Metadata-driven contracts**: per provider: expected CSV header, required and allowed fields, late threshold (15 min), future-skew limit (5 min), max value. The pipeline joins to it. |
| `ops.dq_rule_catalog` | Config table | Every reason code → check type, severity, plain-English meaning, suggested action, owner. |

### Data-quality rules

| Check | Rule(s) | Outcome |
| --- | --- | --- |
| Schema | CSV header must match registry; CSV/JSON must parse; JSON required fields present; no fields outside `allowed_fields`; source must be registered | `QUARANTINED` (`CSV_HEADER_MISMATCH`, `MALFORMED_CSV`, `MALFORMED_JSON`, `MISSING_FIELD`, `UNAPPROVED_SCHEMA`, `UNREGISTERED_SOURCE`) |
| Completeness | event id, device id, region present | `QUARANTINED` (`MISSING_*`) |
| Validity | parsable time not > 5 min in future; latency and buffer numeric in range | `QUARANTINED` (`INVALID_*`) |
| Uniqueness | first valid `(source, event_id)` wins; identical repeat vs different repeat | `DUPLICATE` / `CONFLICT` (original never overwritten); gate fails on any Silver key collision |
| Freshness | arrival delay > 15 min (registry) | accepted, flagged late, counted in its **event** hour; Gold must be newer than the newest Bronze file |
| Reconciliation | promised = read = accepted + held back; Silver = accepted; Gold = Silver | gate **fails** and blocks publication |
| Source contract / dependency | every registered provider delivered an intact file (SHA-256 matches); incident needs baseline | ingest task **fails**, category `MISSING_INPUT` / `INPUT_OR_DEPENDENCY` |

Evolving source: Provider B's incident file adds a new optional field `firmware_version`. Because it is listed in
`source_registry.allowed_fields`, 124 rows are accepted and the field is carried into Silver. Any *unapproved*
new field would be quarantined as `UNAPPROVED_SCHEMA`.

## 4. Data science: explainable anomaly score

* **Input:** `latency_ms` of each valid reading and its provider (`source`).
* **Training:** baseline batch per provider → mean and sample standard deviation (≥ 30 rows, non-zero spread).
* **Score:** `z = (latency − baseline mean) / baseline std dev`; **HIGH if z > 3**.
* **Labels** (`expected_anomaly`, synthetic ground truth) are used **only** in `anomaly_model_evaluation`.
* **Result on 240 held-out readings:** TP 10, FP 1, FN 0, TN 229 → **precision 90.9 %, recall 100 %**; 11 alerts
  in Chennai and Mumbai, max z = 17.68.
* **Limitation:** injected spikes are easier than real drift; calibrate per segment on real traffic before trusting alert volume.

## 5. AI (responsible use)

| Capability | Model | Grounding | Guardrails |
| --- | --- | --- | --- |
| Incident brief (job task `explain`) | `system.ai.claude-haiku-5-5` via `ai_query` | `ops.ai_incident_evidence` JSON, stored next to the brief | Counts/codes only; fixed 4-line format; must not guess causes or suggest deleting data; one call per new evidence (replay reuses it). |
| AI assistant (app tab) | `system.ai.claude-sonnet-5-5` via `ai_query`, as the signed-in user | Live snapshot: run log, DQ checks, file totals, Gold latest hour, anomaly results, brief, table glossary | Aggregates only; answers in plain English; must say when evidence is missing; cannot run SQL or change data; question ≤ 500 chars, bound as a SQL parameter. |
| "Explain this record" (app) | same | The one line the operator is viewing + its rule | Three bullets; never suggests deleting or silently editing data. |

Verified brief (incident run): *"251 records were received. 240 were accepted and 11 were held back (5 quarantined,
4 duplicates, 2 conflicts)… 2 late-arriving readings were accepted, not held back. … All files reconciled. Held-back
records were set aside for review, not loaded or deleted. Recommended next action: an analyst should review the 11
held-back records, starting with the 2 conflicts."*

## 6. Run it (existing deployment — no setup needed)

1. **Run the job:** open the job → **Run now** (default `batch = incident`; on this populated environment it is a
   safe replay: 0 new files, nothing double counted). To choose a batch: **Run now with different settings**.
   * `baseline` – first clean delivery (2 files, 1,200 readings)
   * `incident` – faulty delivery (duplicates, conflicts, malformed, missing, invalid, late, new field, slow devices)
   * `missing` – deliberately failing delivery: ingest fails, publish is skipped, Gold stays unchanged, run log shows `FAILED / MISSING_INPUT`. The job itself shows as failed — **that is the expected outcome**.
2. **Dashboard:** refresh. Page 1 (executive), 2 (pipeline health), 3 (data quality), 4 (anomalies & AI).
3. **App:** Overview → Exception desk (search `incident.csv:123`, click **✨ Explain this record with AI**, tick the box,
   **Record dry-run review** → receipt) → AI assistant (click a suggested question) → How it works.
4. **Trace notebook:** attach to the SQL warehouse, **Run all**; cell 4 traces `csv-incident-0004`.

### What "Record dry-run review" means
It is the safe stand-in for "approve a fix". It writes one row to `ops.operator_action_audit` under your identity
(who, when, which record) and **changes no telemetry**. In production this button would trigger an approved,
reversible correction (e.g. request re-delivery); here we demonstrate the approval and audit trail in safe test mode.

## 7. Deploy from source (new environment)

Prerequisites: Python 3.10+, a recent Databricks CLI (verified with v1.10), Unity Catalog catalog with CREATE SCHEMA,
serverless SQL warehouse, serverless Lakeflow, `ai_query` access, Databricks Apps.

```powershell
databricks auth login --host https://diggibyte.databricks.com --profile diggibyte-hackathon-gurram-charan
# 1. Render catalog-qualified SQL, create schemas + control/config tables, seed the synthetic inbox
python .\lakehouse\render_bundle.py --stage
# 2. Deploy job + pipeline (Databricks Asset Bundles)
databricks bundle validate -t hackathon
databricks bundle deploy -t hackathon
# 3. Run the four scenarios in order and assert last-good Gold + replay stability (fresh catalog only)
python .\lakehouse\playback_scenarios.py --job-id <job id>
# 4. Dashboard (validates every dataset query, then publishes)
python .\lakehouse\playback_dashboard.py --app-url <app url> --job-url <job url> --notebook-url <notebook url> --dashboard-id ""
# 5. App: see operator_app/README.md
# 6. Verify end to end (after one review in the app) and run unit tests
python .\lakehouse\verify.py
python -m unittest discover -s .\lakehouse -p "test_*.py"
python -m unittest discover -s .\operator_app -p "test_*.py"
```

New environment = add a target in `databricks.yml` with its own `catalog` and `warehouse_id`, render with
`--target <t> --catalog <catalog>`, deploy with `-t <t>`. Environment variables: `DATABRICKS_CONFIG_PROFILE`,
`DATABRICKS_WAREHOUSE_ID`.

## 8. Repository layout

```text
databricks.yml                 DAB root: variables and targets
resources/lakehouse.yml        Job (5 tasks) + Lakeflow pipeline definition
lakehouse/                     SOURCE of truth (edit here)
  bootstrap.sql                Control + config tables (source_registry, dq_rule_catalog) with comments
  ingest.sql                   Task 1: run log, source contract, idempotent Bronze copy
  transform.sql                Task 2: pipeline (Bronze per provider, Silver, Gold staging)
  publish.sql                  Task 3: exception queue, reconciliation, quality gate, DS, DQ scorecard, Gold
  explain.sql                  Task 4: AI evidence + brief
  failure.sql                  Task 5: failure categorisation
  console.sql                  Trace & evidence notebook
  fixtures.py, samples/        Deterministic synthetic data generator + generated files + manifest
  render_bundle.py             Qualifies SQL per catalog -> bundle_build/, stages schemas and data
  playback_dashboard.py        Dashboard as code (4 pages, theme) + publish
  playback_scenarios.py        Runs baseline / incident / missing / replay with assertions
  verify.py                    Read-only end-to-end assertions, writes playback-evidence.json
  test_bundle.py               Unit tests (rendering, bootstrap, dashboard layout)
  playback-*.json, *.lvdash.json  Test evidence and exported dashboard definition
bundle_build/                  GENERATED by render_bundle.py (deployed by DAB; do not edit)
operator_app/                  Databricks App (Streamlit): app.py, backend.py, app.yaml, tests
docs/                          Presentation (+ generator) and demo script
dbsql.py                       Tiny SQL Statement API client used by the tools
```

## 9. Test evidence (verified 19-Dec-2026)

| Scenario | Job run | Result |
| --- | --- | --- |
| Baseline | `189651503286880` | SUCCESS · 2 new files · 1,200 accepted |
| Incident | `4195775028610` | WITH_EXCEPTIONS · 251 lines → 240 accepted, 5 quarantined, 4 repeats, 2 conflicts, 2 late (accepted), 124 rows with new field |
| Missing input (injected failure) | `54161258821909` | ingest FAILED (`SOURCE_CONTRACT`), transform/publish/explain UPSTREAM_FAILED, failure task SUCCESS, `MISSING_INPUT`, Gold unchanged |
| Replay | `862419340394449`, `406436228726178` | 0 new files, Gold still 1,440, same AI brief |

`verify.py` asserts: 1,451 lines (725 CSV + 726 JSON) → 1,440 trusted (720 per provider), 4/4 files reconciled,
no Silver key collisions, Gold = Silver = 1,440 and 27,220 ms buffering, 9 DQ checks with 0 FAIL, 11 explained
exceptions, the source-to-Gold trace, TP/FP/FN/TN = 10/1/0/229, one grounded AI brief, a DRY_RUN audit by the same
user, and the four job outcomes. The app was exercised end to end (Streamlit AppTest against live data): overview,
search, AI record explanation, AI assistant, review receipt `a0d75804-5817-40ef-b665-2e80520e4492`.

**Trace:** `incident.csv` line 6 `csv-incident-0004,csv-tv-004,2026-12-19T06:01:28+00:00,Chennai,287,900,1` →
`bronze.csv_feed_lines` (record_id) → `silver.playback_events` → `gold.playback_health_hourly` (Chennai, 06:00 UTC,
78 readings, 10 stalled devices). Its z-score flags it HIGH.

## 10. Assumptions, limitations and next steps

* **Assumptions:** UTC event time; a reading > 15 min late is still valid; first valid delivery of a key wins;
  ≥ 500 ms buffering = stall; region × hour is the business unit; the incident batch is the scoring hold-out.
* **Landing:** a Delta inbox simulates the drop folder. Production: Unity Catalog **Volume + Auto Loader**.
* **Orchestration:** runs are manual (no schedule). Next: schedule + alerts on WARN/FAIL and on Gold staleness.
* **Cancelled runs** are not auto-logged (one was marked `CANCELLED` manually). Next: job-level webhook/notification.
* **Detector:** simple, explainable baseline; calibrate on real traffic and monitor alert volume.
* **App writes:** the audit insert needs `MODIFY` on one table; production should use a narrow write identity and
  retention policy, and a real approval workflow before any corrective action.
* **CI/CD:** add GitHub Actions running unit tests, `bundle validate`, and deploy to dev/test/prod catalogs.
* **Scale:** proven for correctness under controlled faults, not throughput; load-test before a pilot.

## 11. Source control

GitHub repository: **`de053-media-iot-telemetry-lakehouse-hackathon-diggibyte`**. `.gitattributes` keeps the
sample files byte-exact (their SHA-256 is part of the source contract), and `.databricks/` (local bundle cache) is
ignored. Bundle deployment state lives in the workspace, so a fresh clone deploys to the same job and pipeline.

## 12. Cost and clean-up

Serverless SQL, serverless pipeline, app compute and AI calls each cost money. Stop the app when not demoing:
`databricks apps stop de053-gurram-playback-control -p diggibyte-hackathon-gurram-charan`.
