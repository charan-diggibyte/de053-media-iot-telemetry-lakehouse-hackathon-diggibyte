"""Build, validate and publish the Playback Control AI/BI dashboard (4 pages, custom theme, plain-English labels)."""
import argparse
import json

from render_bundle import namespace, render
from runtime import ROOT, WAREHOUSE_ID, api, execute

PATH = "/api/2.0/lakeview/dashboards"
DEFAULT_DASHBOARD_ID = "01f1fb7339241843a305e82cdc631b4f"
DEFAULT_FOLDER = "/Users/siva.c@diggibyte.com/DE-053-media-telemetry/Lakehouse"

GREEN, AMBER, RED, BLUE, TEAL, SLATE, NAVY = "#16A34A", "#D97706", "#DC2626", "#2563EB", "#0D9488", "#64748B", "#0B1F33"
COUNTER_COLORS = {NAVY: "#38BDF8", GREEN: "#22C55E", AMBER: "#F59E0B", RED: "#F87171", BLUE: "#60A5FA", TEAL: "#2DD4BF"}
REGION_COLORS = {"Chennai": RED, "Mumbai": TEAL, "Delhi": BLUE}
STATUS_COLORS = {"SUCCESS": GREEN, "WITH_EXCEPTIONS": AMBER, "FAILED": RED, "CANCELLED": SLATE, "RUNNING": BLUE}
RESULT_COLORS = {"PASS": GREEN, "WARN": AMBER, "FAIL": RED}
SEVERITY_COLORS = {"HIGH": RED, "MEDIUM": AMBER, "LOW": BLUE, "INFO": SLATE}
OUTCOME_COLORS = {"Accepted": GREEN, "Quarantined": RED, "Exact repeat": AMBER, "Conflicting repeat": "#7C3AED"}
PROVIDER_COLORS = {"Provider A (CSV)": TEAL, "Provider B (JSON)": "#7C3AED"}
THEME = {
    "canvasBackgroundColor": {"light": "#EEF2F7", "dark": "#0F172A"},
    "widgetBackgroundColor": {"light": "#FFFFFF", "dark": "#1E293B"},
    "widgetBorderColor": {"light": "#DDE3EA", "dark": "#334155"},
    "fontColor": {"light": "#0F172A", "dark": "#E2E8F0"},
    "selectionColor": {"light": TEAL, "dark": "#5EEAD4"},
    "visualizationColors": [TEAL, BLUE, AMBER, RED, "#7C3AED", SLATE, "#0891B2", "#CA8A04"],
    "widgetHeaderAlignment": "LEFT",
    "widgetCornerRadius": 10,
}
LATEST_HOUR = "WHERE event_hour=(SELECT max(event_hour) FROM playback_health_hourly)"


def build(objects, app_url, job_url, notebook_url=""):
    datasets, pages = [], {}

    def frame(title, description):
        return dict(title=title, showTitle=True, description=description, showDescription=bool(description))

    def scale(kind, colors=None):
        result = dict(type=kind)
        if colors:
            result["mappings"] = [dict(value=k, color=v) for k, v in colors.items()]
        return result

    def add(page, key, title, description, select, fields, pos, spec_encodings, kind):
        datasets.append(dict(name=key, displayName=title, queryLines=[render(select, objects)]))
        version = {"counter": 2, "table": 2, "bar": 3, "line": 3, "pie": 3}[kind]
        query = dict(datasetName=key, disaggregated=True,
                     fields=[dict(name=f, expression=f"`{f}`") for f in fields])
        pages[page].append(dict(
            widget=dict(name="w_" + key, queries=[dict(name="main_query", query=query)],
                        spec=dict(version=version, widgetType=kind, encodings=spec_encodings,
                                  frame=frame(title, description))),
            position=dict(zip(("x", "y", "width", "height"), pos))))

    def counter(page, key, title, description, select, pos, color, fmt="{{ @formatted }}"):
        # Mid-tone colours stay readable on both the light and the dark dashboard theme.
        add(page, key, title, description, select, ["value"], pos,
            dict(value=dict(fieldName="value", displayName=title, formatTemplate=fmt,
                            format=dict(type="number-plain", abbreviation="none",
                                        decimalPlaces=dict(type="max", places=1)),
                            style=dict(bold=True, color=COUNTER_COLORS.get(color, color), fontSize=40))),
            "counter")

    def table(page, key, title, description, select, columns, pos):
        add(page, key, title, description, select, [c for c, _ in columns], pos,
            dict(columns=[dict(fieldName=c, displayName=label) for c, label in columns]), "table")

    def bar(page, key, title, description, select, x, y, pos, color=None, colors=None, horizontal=False,
            x_kind="categorical"):
        fields = [x[0], y[0]] + ([color[0]] if color else [])
        enc = dict(x=dict(fieldName=x[0], displayName=x[1], scale=scale(x_kind)),
                   y=dict(fieldName=y[0], displayName=y[1], scale=scale("quantitative")),
                   label=dict(show=True))
        if horizontal:
            enc["x"], enc["y"] = (dict(fieldName=y[0], displayName=y[1], scale=scale("quantitative")),
                                  dict(fieldName=x[0], displayName=x[1], scale=scale("categorical")))
        if color:
            enc["color"] = dict(fieldName=color[0], displayName=color[1], scale=scale("categorical", colors),
                                legend=dict(position="bottom"))
        add(page, key, title, description, select, fields, pos, enc, "bar")

    def text(page, key, lines, pos):
        pages[page].append(dict(widget=dict(name=key, multilineTextboxSpec=dict(lines=lines)),
                                position=dict(zip(("x", "y", "width", "height"), pos))))

    for p in ("overview", "health", "quality", "anomalies"):
        pages[p] = []

    # ------------------------------------------------------------------ 1. Executive overview
    text("overview", "t_overview", [
        "# 📺 Playback Control · Media IoT Telemetry\n",
        "Two device providers (**Provider A: Smart-TV CSV export**, **Provider B: streaming-app JSON feed**) send "
        "playback readings. The platform keeps the originals (**Bronze**), checks every line (**Silver**) and publishes "
        "a trusted regional scorecard (**Gold**) only after a quality gate passes. All data is synthetic. Times are UTC.\n",
        f"**Next step:** investigate held-back lines in the [Exception desk app]({app_url}) · "
        f"run the pipeline from the [Lakeflow job]({job_url})" + (f" · trace a record in the [notebook]({notebook_url})" if notebook_url else ""),
    ], (0, 0, 12, 3))
    counter("overview", "k_received", "Lines received", "Every source line from both providers, kept in Bronze",
            "SELECT (SELECT count(*) FROM csv_feed_lines)+(SELECT count(*) FROM json_feed_lines) AS value",
            (0, 3, 2, 3), NAVY)
    counter("overview", "k_trusted", "Trusted readings", "Validated, de-duplicated, published to Gold",
            "SELECT sum(events) AS value FROM playback_health_hourly", (2, 3, 2, 3), GREEN)
    counter("overview", "k_held", "Held back for review", "Kept aside with a reason. Not lost, not loaded",
            "SELECT count(*) AS value FROM exception_queue", (4, 3, 2, 3), AMBER)
    counter("overview", "k_slow", "Unusually slow readings", "Valid readings > 3 standard deviations slower than normal",
            "SELECT count(*) AS value FROM latency_anomaly_scores WHERE prediction='HIGH'", (6, 3, 2, 3), RED)
    counter("overview", "k_files", "Files reconciled", "Out of 4 files: promised rows = lines read = accepted + held back",
            "SELECT count_if(reconciled) AS value FROM file_reconciliation",
            (8, 3, 2, 3), BLUE)
    counter("overview", "k_dq", "Quality checks failed", "Out of 9 checks. 0 = nothing blocked publication. See page 3",
            "SELECT count_if(status='FAIL') AS value FROM dq_check_results",
            (10, 3, 2, 3), TEAL)
    bar("overview", "c_p95", "Playback delay by region · latest event hour",
        "P95 latency: 95% of readings were faster than this. Higher = worse viewing experience",
        f"SELECT region, round(p95_ms, 1) AS p95_latency_ms FROM playback_health_hourly {LATEST_HOUR}",
        ("region", "Region"), ("p95_latency_ms", "P95 latency (ms)"), (0, 6, 4, 6),
        color=("region", "Region"), colors=REGION_COLORS)
    bar("overview", "c_stalls", "Stalled devices by region · latest event hour",
        "Devices that buffered for 500 ms or more. This is where viewers are suffering",
        f"SELECT region, stalled_devices FROM playback_health_hourly {LATEST_HOUR}",
        ("region", "Region"), ("stalled_devices", "Stalled devices"), (4, 6, 4, 6),
        color=("region", "Region"), colors=REGION_COLORS)
    bar("overview", "c_provider_mix", "Trusted readings by provider and region",
        "Both providers feed one scorecard. Gold still shows who contributed what",
        """SELECT region, 'Provider A (CSV)' AS provider, sum(csv_events) AS readings FROM playback_health_hourly GROUP BY region
        UNION ALL SELECT region, 'Provider B (JSON)', sum(json_events) FROM playback_health_hourly GROUP BY region""",
        ("region", "Region"), ("readings", "Trusted readings"), (8, 6, 4, 6),
        color=("provider", "Provider"), colors=PROVIDER_COLORS)
    add("overview", "c_trend", "Readings per hour by region",
        "Volume of trusted readings in each UTC event hour. Late arrivals are counted in the hour they happened",
        "SELECT event_hour, region, events FROM playback_health_hourly",
        ["event_hour", "events", "region"], (0, 12, 7, 6),
        dict(x=dict(fieldName="event_hour", displayName="Event hour (UTC)", scale=scale("temporal")),
             y=dict(fieldName="events", displayName="Trusted readings", scale=scale("quantitative")),
             color=dict(fieldName="region", displayName="Region", scale=scale("categorical", REGION_COLORS),
                        legend=dict(position="bottom"))), "bar")
    table("overview", "t_brief", "🤖 AI incident brief · advisory, a human decides",
          "Written by the approved model from stored run evidence (counts and codes only, no raw data)",
          "SELECT explanation, run_id, model, created_at FROM ai_incident_briefs ORDER BY created_at DESC LIMIT 1",
          [("explanation", "Brief"), ("run_id", "Job run"), ("model", "Model"), ("created_at", "Written at (UTC)")],
          (7, 12, 5, 6))

    # ------------------------------------------------------------------ 2. Pipeline health
    text("health", "t_health", [
        "## ⚙️ Pipeline health · did every run behave safely?\n",
        "Each job run: **ingest** (check delivery, copy new files) → **transform** (Lakeflow pipeline) → **publish** "
        "(quality gate, then Gold) → **explain** (AI brief). If any step fails, the run stops, the failure is "
        "categorised, and the **previous Gold stays published**. A replay adds **0 new files**, so nothing is counted twice.",
    ], (0, 0, 12, 3))
    for i, (key, title, desc, where, color) in enumerate([
        ("k_runs", "Job runs", "All runs recorded in the run log", "", NAVY),
        ("k_clean", "Published", "Clean or with issues held back", "WHERE status IN ('SUCCESS','WITH_EXCEPTIONS')", GREEN),
        ("k_failed", "Stopped safely", "Failed runs. Nothing was published", "WHERE status='FAILED'", RED),
        ("k_replays", "Safe replays", "Re-runs that found 0 new files", "WHERE new_files=0", BLUE),
    ]):
        counter("health", key, title, desc, f"SELECT count(*) AS value FROM pipeline_run_log {where}",
                (3 * i, 3, 3, 3), color)
    bar("health", "c_outcomes", "Run outcomes", "SUCCESS = clean · WITH_EXCEPTIONS = published, issues held back · FAILED = stopped safely",
        "SELECT status, count(*) AS runs FROM pipeline_run_log GROUP BY status",
        ("status", "Outcome"), ("runs", "Runs"), (0, 6, 4, 6), color=("status", "Outcome"), colors=STATUS_COLORS)
    table("health", "t_runs", "Run history · newest first", "Stage = last step reached. Category explains why a run failed or had exceptions",
          """SELECT started_at, batch, status, stage, coalesce(category, '-') AS category, input_rows, accepted,
          quarantined + duplicates + conflicts AS held_back, coalesce(new_files, 0) AS new_files, run_id
          FROM pipeline_run_log ORDER BY started_at DESC LIMIT 15""",
          [("started_at", "Started (UTC)"), ("batch", "Batch"), ("status", "Outcome"), ("stage", "Stage reached"),
           ("category", "Category"), ("input_rows", "Lines in"), ("accepted", "Accepted"), ("held_back", "Held back"),
           ("new_files", "New files"), ("run_id", "Job run ID")], (4, 6, 8, 6))
    bar("health", "c_file_outcomes", "Where every line of every file went",
        "Each delivered file split into outcomes. Bars add up to the rows the provider promised",
        """SELECT file_name, 'Accepted' AS outcome, accepted AS lines FROM file_reconciliation
        UNION ALL SELECT file_name, 'Quarantined', quarantined FROM file_reconciliation
        UNION ALL SELECT file_name, 'Exact repeat', duplicates FROM file_reconciliation
        UNION ALL SELECT file_name, 'Conflicting repeat', conflicts FROM file_reconciliation""",
        ("file_name", "File"), ("lines", "Lines"), (0, 12, 6, 6), color=("outcome", "Outcome"), colors=OUTCOME_COLORS)
    table("health", "t_files", "File reconciliation · nothing lost, nothing double counted",
          "reconciled = true when promised rows = lines read = accepted + quarantined + repeats, and Silver holds exactly the accepted rows",
          """SELECT file_name, source, batch, expected_rows, observed, accepted, quarantined, duplicates, conflicts,
          late_rows, firmware_rows, reconciled FROM file_reconciliation ORDER BY file_name""",
          [("file_name", "File"), ("source", "Provider"), ("batch", "Batch"), ("expected_rows", "Promised"),
           ("observed", "Read"), ("accepted", "Accepted"), ("quarantined", "Quarantined"), ("duplicates", "Repeats"),
           ("conflicts", "Conflicts"), ("late_rows", "Late (accepted)"), ("firmware_rows", "New firmware field"),
           ("reconciled", "Reconciled")], (6, 12, 6, 6))

    # ------------------------------------------------------------------ 3. Data quality
    text("quality", "t_quality", [
        "## ✅ Data quality · what was checked, what was caught\n",
        "**PASS** = clean · **WARN** = bad records were caught and held back, trusted data is safe · "
        "**FAIL** = the quality gate blocks publication. Rules and their plain-English meaning come from the "
        "config tables `ops.source_registry` and `ops.dq_rule_catalog`.",
    ], (0, 0, 12, 2))
    table("quality", "t_dq", "Data-quality scorecard · 9 checks",
          "Schema, completeness, validity, uniqueness, freshness and reconciliation",
          """SELECT CASE status WHEN 'PASS' THEN '🟢 PASS' WHEN 'WARN' THEN '🟠 WARN' ELSE '🔴 FAIL' END AS result,
          check_type, check_name, records_affected, meaning FROM dq_check_results ORDER BY check_order""",
          [("result", "Result"), ("check_type", "Check type"), ("check_name", "Question we ask"),
           ("records_affected", "Records"), ("meaning", "What it means")], (0, 2, 7, 7))
    bar("quality", "c_reasons", "Held-back records by reason",
        "Colour = severity. HIGH needs the source owner; LOW is an exact repeat that was safely ignored",
        """SELECT plain_english AS reason_text, reason, severity, count(*) AS records FROM exception_queue GROUP BY ALL""",
        ("reason", "Reason code"), ("records", "Records"), (7, 2, 5, 7), color=("severity", "Severity"),
        colors=SEVERITY_COLORS, horizontal=True)
    table("quality", "t_queue", "Exception queue · highest priority first",
          "Open the Exception desk app to inspect a line, ask the AI to explain it and record a review",
          """SELECT severity, CASE disposition WHEN 'QUARANTINED' THEN 'Needs correction' WHEN 'DUPLICATE' THEN 'Exact repeat'
          ELSE 'Conflicting repeat' END AS type, concat(file_name, ':', line_number) AS source_line, plain_english,
          suggested_action, owner_team, raw_line FROM exception_queue ORDER BY priority_rank, file_name, line_number""",
          [("severity", "Severity"), ("type", "Type"), ("source_line", "File:line"), ("plain_english", "What is wrong"),
           ("suggested_action", "Safe next step"), ("owner_team", "Owner"), ("raw_line", "Original line")],
          (0, 9, 12, 7))

    # ------------------------------------------------------------------ 4. Anomalies & AI
    text("anomalies", "t_anom", [
        "## 📈 Anomalies & AI · explainable, measured, human-approved\n",
        "**How the score works:** for each provider we learn normal latency from the baseline batch (mean and spread). "
        "A reading's **z-score** = (its latency − normal) ÷ spread. **Above 3 = unusually slow.** Synthetic labels are "
        "used only to measure accuracy, never to score. The AI brief summarises the evidence; an operator decides.",
    ], (0, 0, 12, 3))
    for i, (key, title, desc, sel, color, fmt) in enumerate([
        ("k_alerts", "Slow-playback alerts", "Valid readings with z-score above 3",
         "SELECT count(*) AS value FROM latency_anomaly_scores WHERE prediction='HIGH'", RED, "{{ @formatted }}"),
        ("k_precision", "Precision", "Of the alerts raised, how many were real",
         "SELECT round(100*precision_score, 1) AS value FROM anomaly_model_evaluation", GREEN, "{{ @formatted }}%"),
        ("k_recall", "Recall", "Of the real slow readings, how many we caught",
         "SELECT round(100*recall_score, 1) AS value FROM anomaly_model_evaluation", GREEN, "{{ @formatted }}%"),
        ("k_false", "False alarms", "Normal readings flagged by mistake",
         "SELECT fp AS value FROM anomaly_model_evaluation", AMBER, "{{ @formatted }}"),
    ]):
        counter("anomalies", key, title, desc, sel, (3 * i, 3, 3, 3), color, fmt)
    bar("anomalies", "c_z", "How unusual each alert is (z-score)",
        "Bar = standard deviations slower than the provider's normal. Threshold is 3",
        """SELECT concat(device_id, ' · ', event_id) AS reading, round(z_score, 1) AS z_score, region
        FROM latency_anomaly_scores WHERE prediction='HIGH'""",
        ("reading", "Device · event"), ("z_score", "z-score"), (0, 6, 7, 7), color=("region", "Region"),
        colors=REGION_COLORS, horizontal=True)
    table("anomalies", "t_confusion", "Accuracy check on 240 held-out readings",
          "Confusion matrix against the synthetic ground-truth labels",
          """SELECT 'Truly slow' AS actual, tp AS flagged_slow, fn AS not_flagged FROM anomaly_model_evaluation
          UNION ALL SELECT 'Truly normal', fp, tn FROM anomaly_model_evaluation""",
          [("actual", "Reality"), ("flagged_slow", "Flagged slow"), ("not_flagged", "Not flagged")], (7, 6, 5, 3))
    table("anomalies", "t_alerts", "Alert evidence · actual vs normal",
          "Typical = provider baseline mean. Spread = baseline standard deviation",
          """SELECT device_id, region, source, round(latency_ms) AS latency_ms, round(mean_ms, 1) AS typical_ms,
          round(sd_ms, 1) AS spread_ms, round(z_score, 1) AS z_score FROM latency_anomaly_scores
          WHERE prediction='HIGH' ORDER BY z_score DESC""",
          [("device_id", "Device"), ("region", "Region"), ("source", "Provider"), ("latency_ms", "Latency ms"),
           ("typical_ms", "Typical ms"), ("spread_ms", "Spread ms"), ("z_score", "z")], (7, 9, 5, 4))
    table("anomalies", "t_evidence", "Exact evidence the AI was given",
          "Stored next to every brief so any statement can be checked. One model call per new evidence",
          "SELECT run_id, model, evidence FROM ai_incident_briefs ORDER BY created_at DESC LIMIT 5",
          [("run_id", "Job run"), ("model", "Model"), ("evidence", "Evidence JSON")], (0, 13, 7, 4))
    table("anomalies", "t_audit", "Operator review audit trail",
          "Dry-run reviews from the app. Who reviewed what, when. No telemetry is ever changed",
          """SELECT requested_at, requested_by, record_id, mode, outcome FROM operator_action_audit
          ORDER BY requested_at DESC LIMIT 20""",
          [("requested_at", "When (UTC)"), ("requested_by", "Operator"), ("record_id", "Record"), ("mode", "Mode"),
           ("outcome", "Outcome")], (7, 13, 5, 4))

    titles = {"overview": "1 · Executive overview", "health": "2 · Pipeline health",
              "quality": "3 · Data quality & exceptions", "anomalies": "4 · Anomalies & AI"}
    return dict(datasets=datasets, uiSettings=dict(theme=THEME), pages=[
        dict(name=key, displayName=titles[key], layout=layout, pageType="PAGE_TYPE_CANVAS", layoutVersion="GRID_V1")
        for key, layout in pages.items()])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default="gurram_charan")
    parser.add_argument("--app-url", required=True)
    parser.add_argument("--job-url", required=True)
    parser.add_argument("--notebook-url", default="")
    parser.add_argument("--dashboard-id", default=DEFAULT_DASHBOARD_ID, help="update this dashboard; empty = create")
    parser.add_argument("--parent-path", default=DEFAULT_FOLDER)
    args = parser.parse_args()
    definition = build(namespace(args.catalog), args.app_url, args.job_url, args.notebook_url)
    claims = {q["query"]["datasetName"]: {f["name"] for f in q["query"]["fields"]}
              for page in definition["pages"] for cell in page["layout"] for q in cell["widget"].get("queries", [])}
    for dataset in definition["datasets"]:
        result = execute(f"SELECT * FROM ({''.join(dataset['queryLines'])}) LIMIT 1")
        actual = {c["name"] for c in result["manifest"]["schema"]["columns"]}
        if not claims[dataset["name"]] <= actual:
            raise ValueError(f"Missing columns for {dataset['name']}: {claims[dataset['name']] - actual}")
    (ROOT / "playback-control.lvdash.json").write_text(json.dumps(definition, indent=2), encoding="utf8")
    body = dict(display_name="DE-053 | Playback Control", serialized_dashboard=json.dumps(definition),
                warehouse_id=WAREHOUSE_ID)
    if args.dashboard_id:
        dashboard_id = args.dashboard_id
        api("patch", f"{PATH}/{dashboard_id}", body)
    else:
        dashboard_id = api("post", PATH, dict(**body, parent_path=args.parent_path))["dashboard_id"]
    published = api("post", f"{PATH}/{dashboard_id}/published", dict(embed_credentials=False, warehouse_id=WAREHOUSE_ID))
    print(json.dumps(dict(dashboard_id=dashboard_id, published=bool(published), datasets=len(claims))))


if __name__ == "__main__":
    main()
