# Demo recording script (about 8 minutes)

Record with Teams, OBS or the Windows Snipping Tool (Win + Shift + R). Full screen, browser zoom 100%, signed in
to Databricks. Open these tabs **before** recording: job, dashboard, app, trace notebook, slides.
Data is synthetic; say so once at the start.

| # | Time | Show | Say (short version) |
| --- | --- | --- | --- |
| 1 | 0:00 | Slides 1–3 | "Two device providers send playback telemetry. Teams can't tell a glitch from bad data. Playback Control makes the data trustworthy, explains problems and keeps humans in control." |
| 2 | 0:45 | Slides 4–5 | Architecture. "Bronze is one table per provider, kept exactly as received. Silver conforms both into one trusted shape. Gold is the regional scorecard. Ops holds logs, quality, AI and audit." |
| 3 | 1:45 | **Job** → Runs tab | Show the four runs: baseline (green), incident (green, with exceptions), missing (red — *expected*: the injected failure), replay. Open the missing run: ingest failed, publish skipped, failure task recorded `MISSING_INPUT`. Optionally click **Run now** (safe replay). |
| 4 | 2:45 | **Dashboard p1** | "1,451 lines in, 1,440 trusted, 11 held back, 11 unusually slow, 4 of 4 files reconciled, 0 checks failed. Chennai has all 10 stalled devices." Read the AI brief. |
| 5 | 3:30 | **Dashboard p2–p3** | Run outcomes; where every line of each file went; DQ scorecard (PASS/WARN meaning); exception queue in plain English. |
| 6 | 4:15 | **Dashboard p4** | z-score explained in one sentence; precision 90.9%, recall 100%, 1 false alarm; the evidence the AI was given. |
| 7 | 5:00 | **App → Overview** | Verdict banner, data-flow strip, region chart, AI brief, DQ table. |
| 8 | 5:30 | **App → Exception desk** | Search `incident.csv:123` → raw line, plain-English reason, owner. Click **✨ Explain this record with AI**. Tick the box → **Record dry-run review** → show the receipt. "No telemetry changed; only an audit row." |
| 9 | 6:30 | **App → AI assistant** | Click "Was any data lost or counted twice?" then "Which region needs attention and why?". "Answers come only from live evidence; it can't change data." |
| 10 | 7:15 | **Notebook** | Cell 4: trace `csv-incident-0004` from `incident.csv` line 6 to Gold Chennai 06:00. Last cell: your audit receipt. |
| 11 | 7:45 | Slides 14–15 | Limitations and next steps; close: "Trusted numbers. Explainable issues. Safe actions." |

Tip: the slide speaker notes contain a full narration for every slide.
