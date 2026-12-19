"""Compile the shared SQL for a target catalog, and optionally create schemas and seed the synthetic inbox.

Source SQL in this folder uses bare object names. This script qualifies every relation as
<catalog>.<layer>.<name> (for example gurram_charan.bronze.raw_files) and writes the result to
../bundle_build, which is what Databricks Asset Bundles deploys. Environments are isolated by catalog.
"""
import argparse
import base64
import json
import re
import subprocess

from fixtures import generate
from runtime import PROFILE, ROOT, WAREHOUSE_ID, execute, rows

BUILD = ROOT.parent / "bundle_build"
LAYERS = {
    "bronze": ("landing_inbox", "raw_files", "csv_feed_lines", "json_feed_lines"),
    "silver": ("record_quality_outcomes", "playback_events"),
    "gold": ("playback_health_hourly_candidate", "playback_health_hourly",
             "latency_anomaly_scores", "anomaly_model_evaluation"),
    "ops": ("pipeline_run_log", "file_reconciliation", "dq_check_results", "exception_queue",
            "ai_incident_evidence", "ai_incident_briefs", "operator_action_audit",
            "source_registry", "dq_rule_catalog"),
}
SCHEMA_COMMENTS = {
    "bronze": "Raw evidence: original files and original lines, one table per provider. Never modified.",
    "silver": "Validated data: every line with its outcome, and trusted conformed readings.",
    "gold": "Business-ready: published regional health, anomaly scores and model evaluation.",
    "ops": "Operations: run log, data quality, exceptions, AI briefs, audit trail and config.",
}
OBJECTS = {name: layer for layer, names in LAYERS.items() for name in names}
SQL_REFS = re.compile(
    r"(\b(?:FROM|JOIN|INTO|UPDATE|TABLE|VIEW)\s+(?:IF NOT EXISTS\s+|STREAM\()?)"
    r"(" + "|".join(sorted(OBJECTS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
SQL_FILES = ("bootstrap", "ingest", "transform", "publish", "explain", "failure", "console")
DEFAULT_MODEL = "system.ai.claude-haiku-5-5"


def namespace(catalog):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", catalog):
        raise ValueError("Use a lowercase SQL identifier for the catalog")
    return {name: f"{catalog}.{layer}.{name}" for name, layer in OBJECTS.items()}


def render(sql, objects):
    # Only rewrite relation references; preserve columns, aliases and CTE names.
    return SQL_REFS.sub(lambda m: m[1] + objects[m[2].lower()], sql)


def compile_sql(catalog, model=DEFAULT_MODEL):
    objects = namespace(catalog)
    BUILD.mkdir(exist_ok=True)
    for filename in SQL_FILES:
        sql = (ROOT / (filename + ".sql")).read_text(encoding="utf-8-sig")
        compiled = render(sql, objects).replace(DEFAULT_MODEL, model)
        (BUILD / (filename + ".sql")).write_text(compiled, encoding="utf8", newline="\n")
    return objects


def check_target(target, catalog, model):
    config = subprocess.run(["databricks", "bundle", "validate", "-t", target, "-p", PROFILE, "-o", "json"],
                            cwd=ROOT.parent, text=True, capture_output=True)
    if config.returncode:
        raise RuntimeError(config.stderr or config.stdout)
    variables = json.loads(config.stdout)["variables"]
    get = lambda key: variables[key].get("value") or variables[key].get("default")
    if (get("catalog"), get("ai_model")) != (catalog, model):
        raise ValueError("Render arguments must match the selected bundle target")
    if get("warehouse_id") != WAREHOUSE_ID:
        raise ValueError("Set DATABRICKS_WAREHOUSE_ID to match the bundle target")


def stage(catalog, objects):
    for layer, comment in SCHEMA_COMMENTS.items():
        execute(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{layer} COMMENT '{comment}'")
    for sql in (BUILD / "bootstrap.sql").read_text(encoding="utf8").split(";"):
        if sql.strip() and not all(line.strip().startswith("--") or not line.strip() for line in sql.splitlines()):
            execute(sql)
    for meta in generate():
        encoded = base64.b64encode((ROOT / "samples" / meta["file_name"]).read_bytes()).decode()
        execute(f"""MERGE INTO {objects['landing_inbox']} t USING (SELECT '{meta['file_id']}' file_id,
        '{meta['source']}' source,'{meta['file_name']}' file_name,'{meta['batch']}' batch,
        timestamp'{meta['arrived_at']}' arrived_at,{meta['expected_rows']} expected_rows,
        decode(unbase64('{encoded}'),'UTF-8') payload) s ON t.file_id=s.file_id
        WHEN NOT MATCHED THEN INSERT *""")
    print(rows(f"SELECT source,batch,expected_rows,sha2(payload,256)=file_id AS intact FROM {objects['landing_inbox']}"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="hackathon")
    parser.add_argument("--catalog", default="gurram_charan")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--stage", action="store_true", help="create schemas, control tables and seed the inbox")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.model):
        raise ValueError("Invalid model name")
    objects = compile_sql(args.catalog, args.model)
    check_target(args.target, args.catalog, args.model)
    if args.stage:
        stage(args.catalog, objects)


if __name__ == "__main__":
    main()
