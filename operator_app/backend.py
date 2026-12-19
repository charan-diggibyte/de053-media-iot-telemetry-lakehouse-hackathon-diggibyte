"""All data access for the Playback Control app. Every query runs as the signed-in user."""

import json
import os
import re
import uuid
from datetime import date, datetime
from decimal import Decimal

from databricks import sql

MAX_QUESTION_CHARS = 500

EXCEPTIONS_SQL = """
SELECT record_id, file_id, source, file_name, line_number, batch, raw_line, event_id, device_id,
       region, disposition, reason, check_type, severity, plain_english, suggested_action,
       owner_team, priority_rank, keeper
FROM {c}.ops.exception_queue
ORDER BY priority_rank, file_name, line_number, record_id
LIMIT 500
"""

AUDIT_SQL = """
INSERT INTO {c}.ops.operator_action_audit
  (action_id, requested_at, requested_by, record_id, action, mode, outcome)
SELECT ?, current_timestamp(), session_user(), record_id, 'REVIEW_EXCEPTION', 'DRY_RUN',
        'RECORDED_NO_TELEMETRY_CHANGE'
FROM {c}.ops.exception_queue WHERE record_id=?
"""

OVERVIEW_SQL = {
    "runs": """SELECT run_id, batch, started_at, finished_at, status, stage, category, input_rows, accepted,
        quarantined, duplicates, conflicts, new_files, late_rows, anomalies
        FROM {c}.ops.pipeline_run_log ORDER BY started_at DESC LIMIT 10""",
    "dq": "SELECT check_type, check_name, records_affected, status, meaning FROM {c}.ops.dq_check_results ORDER BY check_order",
    "files": """SELECT source, file_name, batch, expected_rows, observed, accepted, quarantined, duplicates,
        conflicts, late_rows, firmware_rows, reconciled FROM {c}.ops.file_reconciliation ORDER BY file_name""",
    "layers": """SELECT (SELECT count(*) FROM {c}.bronze.raw_files) AS files,
        (SELECT count(*) FROM {c}.bronze.csv_feed_lines) AS csv_lines,
        (SELECT count(*) FROM {c}.bronze.json_feed_lines) AS json_lines,
        (SELECT count(*) FROM {c}.silver.playback_events) AS trusted,
        (SELECT count(*) FROM {c}.ops.exception_queue) AS held_back,
        (SELECT sum(events) FROM {c}.gold.playback_health_hourly) AS gold_events,
        (SELECT count(DISTINCT region) FROM {c}.gold.playback_health_hourly) AS regions,
        (SELECT count(*) FROM {c}.gold.latency_anomaly_scores WHERE prediction='HIGH') AS anomalies,
        (SELECT max(published_at) FROM {c}.gold.playback_health_hourly) AS gold_published_at""",
    "regions": """SELECT region, event_hour, events, csv_events, json_events, round(p95_ms, 1) AS p95_ms,
        stalled_devices, buffering_pct FROM {c}.gold.playback_health_hourly
        WHERE event_hour=(SELECT max(event_hour) FROM {c}.gold.playback_health_hourly) ORDER BY region""",
    "brief": """SELECT run_id, created_at, model, explanation FROM {c}.ops.ai_incident_briefs
        ORDER BY created_at DESC LIMIT 1""",
    "evaluation": """SELECT total, tp, fp, fn, tn, round(100*precision_score, 1) AS precision_pct,
        round(100*recall_score, 1) AS recall_pct FROM {c}.gold.anomaly_model_evaluation""",
    "anomalies": """SELECT device_id, region, source, event_id, round(latency_ms) AS latency_ms,
        round(mean_ms) AS typical_ms, round(z_score, 1) AS z_score FROM {c}.gold.latency_anomaly_scores
        WHERE prediction='HIGH' ORDER BY z_score DESC LIMIT 15""",
    "exception_summary": """SELECT disposition, reason, check_type, severity, plain_english, count(*) AS records
        FROM {c}.ops.exception_queue GROUP BY ALL ORDER BY records DESC""",
}

GLOSSARY = {
    "bronze.landing_inbox": "Drop zone: files exactly as the two providers delivered them.",
    "bronze.raw_files": "Append-only register of every ingested file (SHA-256 id). A replayed file is never stored twice.",
    "bronze.csv_feed_lines": "Provider A (Smart-TV CSV export): every original line, unchanged, with file and line number.",
    "bronze.json_feed_lines": "Provider B (streaming-app JSON Lines): every original line, unchanged, with file and line number.",
    "silver.record_quality_outcomes": "Every line from both providers with its outcome (ACCEPTED, QUARANTINED, DUPLICATE, CONFLICT) and reason.",
    "silver.playback_events": "Trusted readings from both providers in one shape, de-duplicated, with the source kept on every row.",
    "gold.playback_health_hourly": "Published scorecard per region and UTC event hour: volume, p95 latency, buffering, stalled devices.",
    "gold.latency_anomaly_scores": "How unusual each valid reading is versus its provider's normal latency (z-score; HIGH above 3).",
    "gold.anomaly_model_evaluation": "How accurate the anomaly detector is on held-out synthetic labels (precision, recall).",
    "ops.pipeline_run_log": "One row per job run: status, stage reached, counts and failure category.",
    "ops.file_reconciliation": "Per file: rows promised vs lines read vs accepted and held back. reconciled=true means nothing was lost.",
    "ops.dq_check_results": "Data-quality scorecard: PASS, WARN (bad rows caught and held back) or FAIL (publication blocked).",
    "ops.exception_queue": "Held-back records with plain-English reason, severity, owner and safe next step.",
    "ops.ai_incident_briefs": "AI-written incident brief, stored with the exact evidence it was given.",
    "ops.operator_action_audit": "Who reviewed which exception and when. Dry run only, telemetry never changes.",
    "ops.source_registry": "Config: each provider's contract (required and allowed fields, thresholds).",
    "ops.dq_rule_catalog": "Config: every reason code in plain English with severity and suggested action.",
}

ASSISTANT_RULES = (
    "You are the Playback Control assistant inside a data-operations app for a media streaming company. "
    "Users are business people, not engineers. Answer the QUESTION using ONLY the CONTEXT, which is live "
    "evidence from the platform (synthetic data). Rules: plain English, no SQL unless asked, at most 150 words, "
    "short bullet points when helpful, quote the actual numbers from the CONTEXT. If the CONTEXT does not "
    "contain the answer, say so and point to where to look (app tab, dashboard page or table). You cannot "
    "run actions or change data; never claim you did. Never invent causes that are not in the evidence. "
    "Status meanings: SUCCESS = clean run; WITH_EXCEPTIONS = trusted data published and bad records held back "
    "for review; FAILED = run stopped and the previous Gold stayed published."
)


def catalog():
    value = os.environ.get("DATA_CATALOG", "gurram_charan")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value):
        raise ValueError("Invalid data catalog")
    return value


def model():
    value = os.environ.get("AI_MODEL", "system.ai.claude-sonnet-5-5")
    if not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+\.[a-z0-9_-]+", value):
        raise ValueError("Invalid AI model name")
    return value


def connection(user_token):
    if not user_token or not user_token.strip():
        raise ValueError("Databricks SQL user consent is required")
    warehouse = os.environ["SQL_WAREHOUSE_ID"]
    if not re.fullmatch(r"[a-zA-Z0-9]+", warehouse):
        raise ValueError("Invalid SQL warehouse ID")
    return sql.connect(
        server_hostname=os.environ.get("SQL_HOSTNAME", "dbc-a1adf718-02a7.cloud.databricks.com"),
        http_path=f"/sql/1.0/warehouses/{warehouse}",
        access_token=user_token,
    )


def _fetch(cursor, statement, params=None):
    cursor.execute(statement, params) if params is not None else cursor.execute(statement)
    names = [col[0] for col in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def overview(user_token):
    c = catalog()
    with connection(user_token) as conn, conn.cursor() as cursor:
        return {key: _fetch(cursor, query.format(c=c)) for key, query in OVERVIEW_SQL.items()}


def exceptions(user_token):
    with connection(user_token) as conn, conn.cursor() as cursor:
        return _fetch(cursor, EXCEPTIONS_SQL.format(c=catalog()))


def my_reviews(user_token):
    with connection(user_token) as conn, conn.cursor() as cursor:
        return _fetch(cursor, f"""SELECT requested_at, action_id, record_id, mode, outcome
            FROM {catalog()}.ops.operator_action_audit WHERE requested_by=session_user()
            ORDER BY requested_at DESC LIMIT 5""")


def record_review(record_id, user_token):
    if not record_id:
        raise ValueError("A record ID is required")
    action_id = str(uuid.uuid4())
    c = catalog()
    with connection(user_token) as conn, conn.cursor() as cursor:
        cursor.execute(AUDIT_SQL.format(c=c), [action_id, str(record_id)])
        cursor.execute(f"SELECT count(*) FROM {c}.ops.operator_action_audit WHERE action_id=?", [action_id])
        if cursor.fetchone()[0] != 1:
            raise ValueError("Audit row not confirmed")
    return action_id


def _default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def assistant_context(snapshot):
    """Compact, grounded evidence for the assistant: aggregates and codes only, no raw source lines."""
    return json.dumps({"glossary": GLOSSARY, **snapshot}, default=_default, separators=(",", ":"))


def _ai(prompt, user_token):
    with connection(user_token) as conn, conn.cursor() as cursor:
        cursor.execute(f"SELECT ai_query('{model()}', ?) AS answer", [prompt])
        answer = cursor.fetchone()[0]
    return str(answer or "").strip() or "The model returned an empty answer. Please try again."


def ask_assistant(question, context, history, user_token):
    question = str(question or "").strip()
    if not question:
        raise ValueError("Please type a question")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"Please keep questions under {MAX_QUESTION_CHARS} characters")
    recent = "\n".join(f"{turn['role'].upper()}: {turn['content'][:600]}" for turn in (history or [])[-4:])
    prompt = (f"{ASSISTANT_RULES}\n\nCONTEXT (JSON):\n{context}\n\nCONVERSATION SO FAR:\n{recent or '(none)'}"
              f"\n\nQUESTION: {question}")
    return _ai(prompt, user_token)


def explain_record(row, user_token):
    fields = {k: row.get(k) for k in ("file_name", "line_number", "source", "disposition", "reason",
                                       "check_type", "severity", "plain_english", "suggested_action",
                                       "owner_team", "raw_line")}
    fields["same_key_as_accepted_record"] = bool(row.get("keeper") and row.get("keeper") != row.get("record_id")
                                                 and row.get("disposition") != "QUARANTINED")
    prompt = ("You help a non-technical operations user understand one held-back telemetry record (synthetic data). "
              "Using ONLY the JSON below, answer in three short bullets labelled 'What is wrong', "
              "'Why it was held back' and 'What to do next'. Point to the exact value in raw_line when relevant. "
              "Never suggest deleting or silently editing data. Maximum 90 words.\n"
              + json.dumps(fields, default=_default))
    return _ai(prompt, user_token)


def safe_error(exc):
    # Connector messages may contain credentials or request details; never render them.
    message = str(exc).lower()
    if re.search(r"\b401\b|unauthenticated|invalid[_ ]token|expired[_ ]token|token (has )?expired|"
                 r"insufficient[_ ]scope|invalid[_ ]scope", message):
        return ("Databricks rejected the SQL user authorization. Reopen the app, sign in, "
                "and grant SQL consent if prompted.")
    if re.search(r"\b403\b|permission.denied|insufficient.privileges|not authorized|forbidden",
                 message):
        return ("Databricks denied access. Verify SQL consent and your existing warehouse "
                "and Unity Catalog permissions for this operation.")
    if re.search(r"ai_query|serving|endpoint|rate.limit|quota|budget", message):
        return "The AI model is unavailable right now (endpoint, quota or budget). The data views still work."
    return "The SQL operation failed. Check warehouse availability or contact the app administrator."
