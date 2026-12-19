# Playback Control app (Databricks App, Streamlit)

Four tabs for business users:

| Tab | What it does |
| --- | --- |
| 🏠 Overview | Verdict banner (can we trust the data?), KPIs, data-flow strip Bronze → Silver → Gold, region chart, AI incident brief, data-quality scorecard, run history and file reconciliation. |
| 🔎 Exception desk | Held-back records ordered by severity, with the original line, plain-English reason, owner and safe next step. **✨ Explain this record with AI**. **Record dry-run review** writes one audit row and changes no telemetry. |
| 🤖 AI assistant | Chat with suggested questions. Answers only from a live evidence snapshot (aggregates, statuses, codes, table glossary). Cannot run actions or change data. |
| 📘 How it works | The four steps in plain words, what every table is for, why it is safe. |

## Security model

* On-behalf-of-user OAuth: every query (including `ai_query`) runs with the signed-in user's token and permissions.
  The only requested user API scope is `sql` (`sql-scope.json`). The app never falls back to its service principal
  and never displays or stores the token.
* The only write is a parameterised `INSERT` into `ops.operator_action_audit` (`DRY_RUN`,
  `RECORDED_NO_TELEMETRY_CHANGE`), confirmed by a read-back. Questions to the assistant are bound as SQL parameters
  and limited to 500 characters. Connector errors are mapped to safe messages.

## Permissions per user

`USE CATALOG` on `gurram_charan`; `USE SCHEMA` + `SELECT` on `bronze`, `silver`, `gold`, `ops`;
`MODIFY` on `ops.operator_action_audit`; `CAN USE` on the SQL warehouse; access to the AI model used by `ai_query`;
`CAN USE` on the app.

## Configuration (`app.yaml`)

`SQL_WAREHOUSE_ID`, `SQL_HOSTNAME` (canonical workspace host), `DATA_CATALOG`, `AI_MODEL`
(default `system.ai.claude-sonnet-5-5`), and optional sidebar links `DASHBOARD_URL`, `JOB_URL`, `NOTEBOOK_URL`.

## Deploy / update

```powershell
$p = 'diggibyte-hackathon-gurram-charan'
$app = 'de053-gurram-playback-control'
$path = '/Users/<your-user>/DE-053-media-telemetry/PlaybackControlApp'
databricks apps create $app -p $p                      # first time only
databricks workspace import-dir .\operator_app $path --overwrite -p $p
databricks apps create-update $app --json '@operator_app\sql-scope.json' -p $p   # first time only: user scope "sql"
databricks apps deploy $app --source-code-path "/Workspace$path" -p $p
databricks apps logs $app -p $p
```

Open the app from Databricks and accept the SQL consent prompt on first use.

## Tests

`python -m unittest discover -s .\operator_app -p "test_*.py"` (no network needed; the SQL connector is mocked).
