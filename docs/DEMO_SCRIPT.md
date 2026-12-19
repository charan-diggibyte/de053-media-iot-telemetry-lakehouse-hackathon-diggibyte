# Demo video script — 3 min 30 s

Target: about 480 spoken words (about 140 words per minute). Record full screen at 100% browser zoom, signed in to
Databricks. Use Teams, OBS or Windows Snipping Tool (Win + Shift + R).

**Open these tabs before you start, in this order:** slides (slide 4) · job (Runs tab) · dashboard page 1 · app ·
dashboard page 4. Don't start a job run while recording. Use the runs that are already there.

| Time | Screen | What you say (read it as written) |
| --- | --- | --- |
| **0:00 – 0:25** | Slide 1, then slide 2 | "Hi, I'm Gurram. This is Playback Control, my solution for DE-053. Two device providers send playback telemetry from smart TVs and streaming apps. Today teams check it by hand and can't tell a technical glitch from bad source data. I built a lakehouse that keeps every original record, publishes only trusted numbers, explains problems with statistics and AI, and keeps a human in control. All data is synthetic." |
| **0:25 – 0:55** | Slide 4 (architecture) | "Bronze keeps the raw lines exactly as received, one table per provider, because each feed has its own format and owner. Silver checks every line and conforms both feeds into one trusted table. Gold is the regional scorecard, published only after a quality gate. Ops holds the run log, quality checks, AI briefs and audit. One Lakeflow job runs it, and it is deployed as code with Asset Bundles." |
| **0:55 – 1:25** | Job → Runs tab | "Here are the runs. Baseline loaded 1,200 clean readings. The incident batch had injected faults. Its run succeeded with exceptions: trusted data was published and bad records were held back. This red run is my deliberate failure, a missing delivery. Ingest stopped, nothing was published, and the failure was logged as MISSING_INPUT. The last good scorecard stayed. The replays found zero new files, so nothing was counted twice." |
| **1:25 – 2:05** | Dashboard page 1 | "On the dashboard: 1,451 lines came in, 1,440 are trusted, 11 were held back with a reason, and all four files reconcile, so nothing was lost. No quality check failed. Chennai has all 10 stalled devices in the latest hour. The AI brief summarises the run from stored evidence and recommends a human review of the conflicts first." |
| **2:05 – 2:50** | App → Exception desk | Type `incident.csv:123` in search. "In the app, an operator finds a held-back line and sees the original text, the rule in plain English and who owns it." Click **✨ Explain this record with AI**. "AI explains it: an exact repeat, counted once." Tick the box, click **Record dry-run review**. "Recording a review writes an audit entry under my name. No telemetry is changed." |
| **2:50 – 3:15** | App → AI assistant | Click **"Was any data lost or counted twice?"**. "Business users can ask questions in plain English. The answer comes only from live run evidence, with real numbers, and the assistant can't change data." |
| **3:15 – 3:30** | Dashboard page 4 (or slide 15) | "Anomalies use an explainable z-score against each provider's normal: 90.9% precision and 100% recall on held-out data. Trusted numbers, explainable issues, safe actions. Thank you." |

## If something is slow
* The AI calls can take 5–10 seconds. Keep talking while the spinner shows.
* If the app asks for SQL access, approve it before recording.
* Short on time? Skip the AI-assistant step. The video still runs about 3 minutes.

The slide speaker notes contain a longer narration for a live presentation (about 12 minutes).
