import html
import os

import streamlit as st

import backend

DISPOSITION = {
    "QUARANTINED": ("Needs correction", "Unreadable, incomplete or invalid. Kept aside, not loaded."),
    "DUPLICATE": ("Exact repeat", "Same reading sent twice. Counted once."),
    "CONFLICT": ("Conflicting repeat", "Same event ID, different values. Original kept."),
}
SEVERITY_COLORS = {"HIGH": "#DC2626", "MEDIUM": "#D97706", "LOW": "#2563EB", "INFO": "#64748B"}
STATUS_COLORS = {"PASS": "#16A34A", "WARN": "#D97706", "FAIL": "#DC2626", "SUCCESS": "#16A34A",
                 "WITH_EXCEPTIONS": "#D97706", "FAILED": "#DC2626", "RUNNING": "#2563EB"}
STATUS_WORDS = {"SUCCESS": "Clean run", "WITH_EXCEPTIONS": "Published, issues held back",
                "FAILED": "Stopped safely", "RUNNING": "Running"}
SUGGESTED_QUESTIONS = [
    "What happened in the last run?",
    "Was any data lost or counted twice?",
    "Which region needs attention and why?",
    "How does the anomaly score work?",
    "What should I do next?",
    "Explain Bronze, Silver and Gold simply.",
]

st.set_page_config(page_title="Playback Control", page_icon="📺", layout="wide")
st.html("""
<style>
.block-container { padding-top: 1.2rem; }
.hero { background: linear-gradient(115deg,#0B1F33 0%,#123A5A 60%,#0D9488 140%); color:#F8FAFC;
  padding:1.4rem 1.8rem; border-radius:16px; margin-bottom:.8rem; }
.hero .kicker { color:#5EEAD4; font-size:.78rem; font-weight:700; letter-spacing:.12em; margin:0; }
.hero h1 { color:#fff; font-size:1.9rem; margin:.2rem 0 .3rem 0; padding:0; }
.hero p { color:#CBD5E1; margin:0; font-size:.98rem; }
.verdict { border-radius:12px; padding:.9rem 1.2rem; margin:.4rem 0 1rem 0; font-size:1.02rem;
  border-left:8px solid; background:#fff; box-shadow:0 1px 3px rgba(15,23,42,.08); }
.kpi { background:#fff; border-radius:14px; padding:.9rem 1rem; border-top:5px solid #0D9488;
  box-shadow:0 1px 3px rgba(15,23,42,.08); height:100%; }
.kpi .label { color:#475569; font-size:.8rem; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }
.kpi .value { color:#0F172A; font-size:1.9rem; font-weight:700; line-height:1.2; }
.kpi .hint { color:#64748B; font-size:.8rem; }
.flow { display:flex; align-items:stretch; gap:.4rem; flex-wrap:wrap; margin:.3rem 0 .6rem 0; }
.flow .step { flex:1; min-width:150px; background:#fff; border-radius:12px; padding:.7rem .8rem;
  box-shadow:0 1px 3px rgba(15,23,42,.08); border-top:5px solid; }
.flow .arrow { align-self:center; color:#94A3B8; font-size:1.6rem; }
.flow .name { font-weight:700; color:#0F172A; }
.flow .num { font-size:1.35rem; font-weight:700; color:#0F172A; }
.flow .desc { color:#64748B; font-size:.78rem; }
.pill { display:inline-block; padding:.1rem .55rem; border-radius:999px; color:#fff; font-size:.75rem; font-weight:700; }
.dq { width:100%; border-collapse:collapse; font-size:.88rem; background:#fff; border-radius:12px; overflow:hidden; }
.dq td, .dq th { padding:.45rem .6rem; border-bottom:1px solid #E2E8F0; text-align:left; vertical-align:top; }
.dq th { background:#F1F5F9; color:#334155; }
.brief { background:#F0FDFA; border:1px solid #99F6E4; border-radius:12px; padding:1rem 1.1rem; white-space:pre-wrap; }
.explain { background:#F8FAFC; border-radius:12px; padding:.8rem 1rem; border:1px solid #E2E8F0; }
</style>
<div class="hero">
  <p class="kicker">PLAYBACK CONTROL &nbsp;·&nbsp; DE-053 &nbsp;·&nbsp; MEDIA IOT TELEMETRY LAKEHOUSE</p>
  <h1>Can we trust today's playback data?</h1>
  <p>See what arrived from both device providers, what was held back and why, where viewers are suffering,
  and ask the AI assistant anything in plain English. Synthetic data. Reviews never change telemetry.</p>
</div>
""")

user_token = st.context.headers.get("X-Forwarded-Access-Token", "").strip()
if not user_token:
    st.error(
        "SQL user authorization is missing. Open the app from Databricks and approve SQL access "
        "if prompted. If no prompt appears, sign out and back in. No SQL was run."
    )
    st.stop()


def esc(value):
    return html.escape("" if value is None else str(value))


def num(value):
    try:
        return f"{int(float(value)):,}"
    except (TypeError, ValueError):
        return "—"


def pill(text, color):
    return f'<span class="pill" style="background:{color}">{esc(text)}</span>'


def load_snapshot(force=False):
    if force or "snapshot" not in st.session_state:
        with st.spinner("Reading the latest evidence from the lakehouse…"):
            st.session_state["snapshot"] = backend.overview(user_token)
            st.session_state["exceptions"] = backend.exceptions(user_token)
    return st.session_state["snapshot"], st.session_state["exceptions"]


with st.sidebar:
    st.markdown("### 📺 Playback Control")
    st.caption("All SQL runs with **your** Databricks identity and permissions.")
    if st.button("🔄 Refresh data", width="stretch"):
        load_snapshot(force=True)
    links = [("📊 Operations dashboard", os.environ.get("DASHBOARD_URL")),
             ("⚙️ Lakeflow job", os.environ.get("JOB_URL")),
             ("🧭 Trace notebook", os.environ.get("NOTEBOOK_URL"))]
    for label, url in links:
        if url:
            st.link_button(label, url, width="stretch")
    st.divider()
    st.caption("Status meanings")
    st.markdown("🟢 **Clean run** – nothing held back\n\n🟠 **Published, issues held back** – trusted data "
                "is live, bad records wait for review\n\n🔴 **Stopped safely** – nothing published, the last "
                "good scorecard stays")

try:
    snap, queue = load_snapshot()
except Exception as exc:
    st.error("Could not load the lakehouse evidence.")
    st.info(backend.safe_error(exc))
    st.stop()

layers = (snap.get("layers") or [{}])[0]
runs = snap.get("runs") or []
files = snap.get("files") or []
last = runs[0] if runs else {}
status = str(last.get("status") or "RUNNING")
reconciled = sum(str(f.get("reconciled")).lower() == "true" for f in files)

if status == "FAILED":
    verdict = (f"🔴 <b>The last run stopped safely</b> at stage <b>{esc(last.get('stage'))}</b> "
               f"({esc(last.get('category'))}). Nothing new was published; the previous trusted scorecard "
               "is still what everyone sees.")
elif status == "WITH_EXCEPTIONS":
    verdict = (f"🟠 <b>Trusted data is published.</b> {num(layers.get('held_back'))} source lines were held back "
               f"for review and {num(layers.get('anomalies'))} valid readings show unusually slow playback. "
               "Nothing was lost: every line is accounted for.")
elif status == "SUCCESS":
    verdict = "🟢 <b>All clear.</b> The last run published trusted data with nothing held back."
else:
    verdict = "🔵 <b>A run is in progress.</b> Refresh in a minute."
st.html(f'<div class="verdict" style="border-color:{STATUS_COLORS.get(status, "#2563EB")}">{verdict}'
        f'<br><span style="color:#64748B;font-size:.85rem">Last run {esc(last.get("run_id"))} · batch '
        f'{esc(last.get("batch"))} · started {esc(last.get("started_at"))} UTC</span></div>')

tab_overview, tab_desk, tab_ai, tab_how = st.tabs(
    ["🏠  Overview", "🔎  Exception desk", "🤖  AI assistant", "📘  How it works"])

# ----------------------------------------------------------------------------- Overview
with tab_overview:
    kpis = [
        ("Lines received", num((layers.get("csv_lines") or 0) and float(layers["csv_lines"]) + float(layers["json_lines"])),
         "from both providers", "#0D9488"),
        ("Trusted readings", num(layers.get("trusted")), "validated, counted once", "#16A34A"),
        ("Held back", num(layers.get("held_back")), "kept aside with a reason", "#D97706"),
        ("Unusually slow", num(layers.get("anomalies")), "valid readings, z-score > 3", "#DC2626"),
        ("Files reconciled", f"{reconciled} / {len(files)}", "nothing lost or double counted", "#2563EB"),
    ]
    for col, (label, value, hint, color) in zip(st.columns(5), kpis):
        col.html(f'<div class="kpi" style="border-top-color:{color}"><div class="label">{label}</div>'
                 f'<div class="value">{value}</div><div class="hint">{hint}</div></div>')

    st.markdown("#### How the data flowed")
    steps = [
        ("Provider A · CSV", num(layers.get("csv_lines")), "Smart-TV player export, original lines", "#64748B"),
        ("Provider B · JSON", num(layers.get("json_lines")), "Streaming-app event feed, original lines", "#64748B"),
        ("Bronze · raw evidence", f"{num(layers.get('files'))} files", "Kept exactly as received, never edited", "#B45309"),
        ("Silver · checked", f"{num(layers.get('trusted'))} ✓ / {num(layers.get('held_back'))} ⚠",
         "Trusted vs held back, one shape for both providers", "#64748B"),
        ("Gold · scorecard", f"{num(layers.get('gold_events'))} readings",
         f"{num(layers.get('regions'))} regions per hour, published after the quality gate", "#CA8A04"),
    ]
    parts = []
    for i, (name, value, desc, color) in enumerate(steps):
        if i in (2, 3, 4):
            parts.append('<div class="arrow">➜</div>')
        parts.append(f'<div class="step" style="border-top-color:{color}"><div class="name">{name}</div>'
                     f'<div class="num">{value}</div><div class="desc">{desc}</div></div>')
    st.html('<div class="flow">' + "".join(parts) + "</div>")

    left, right = st.columns([3, 2], gap="large")
    with left:
        regions = snap.get("regions") or []
        hour = regions[0]["event_hour"] if regions else None
        st.markdown(f"#### Where are viewers suffering? <span style='color:#64748B;font-size:.85rem'>"
                    f"latest event hour {esc(hour)} UTC</span>", unsafe_allow_html=True)
        if regions:
            import altair as alt
            import pandas as pd
            df = pd.DataFrame([{"Region": r["region"], "P95 latency (ms)": float(r["p95_ms"] or 0),
                                "Stalled devices": int(r["stalled_devices"] or 0),
                                "Readings": int(r["events"] or 0)} for r in regions])
            base = alt.Chart(df).encode(y=alt.Y("Region:N", sort="-x", title=None))
            bars = base.mark_bar(cornerRadiusEnd=6, height=26).encode(
                x=alt.X("P95 latency (ms):Q", title="95% of readings were faster than this (ms)"),
                color=alt.Color("Stalled devices:Q", scale=alt.Scale(range=["#5EEAD4", "#DC2626"]),
                                legend=alt.Legend(title="Stalled devices")),
                tooltip=list(df.columns))
            labels = base.mark_text(align="left", dx=6, fontWeight="bold").encode(
                x="P95 latency (ms):Q", text=alt.Text("Stalled devices:Q", format="d"))
            st.altair_chart((bars + labels).properties(height=170), width="stretch")
            worst = max(regions, key=lambda r: (float(r["stalled_devices"] or 0), float(r["p95_ms"] or 0)))
            st.caption(f"Bar label = devices that buffered 500 ms or more. **{worst['region']}** needs attention: "
                       f"{num(worst['stalled_devices'])} stalled devices, P95 {worst['p95_ms']} ms.")
        else:
            st.info("No published Gold yet. Run the job with batch = baseline.")
    with right:
        st.markdown("#### 🤖 AI incident brief")
        brief = (snap.get("brief") or [None])[0]
        if brief:
            st.html(f'<div class="brief">{esc(brief["explanation"])}</div>')
            st.caption(f"Written by {brief['model']} from stored run evidence (counts only). Advisory: a human decides.")
        else:
            st.info("No incident brief yet: the last runs had nothing unusual to explain.")

    st.markdown("#### Data-quality scorecard")
    rows_html = "".join(
        f"<tr><td>{pill(d['status'], STATUS_COLORS.get(d['status'], '#64748B'))}</td><td><b>{esc(d['check_type'])}</b>"
        f"</td><td>{esc(d['check_name'])}</td><td style='text-align:right'>{num(d['records_affected'])}</td>"
        f"<td>{esc(d['meaning'])}</td></tr>" for d in snap.get("dq") or [])
    st.html('<table class="dq"><tr><th>Result</th><th>Check</th><th>Question we ask</th>'
            f'<th style="text-align:right">Records</th><th>What it means</th></tr>{rows_html}</table>')
    st.caption("PASS = clean · WARN = bad records were caught and held back, trusted data is safe · "
               "FAIL = the quality gate blocks publication and the last good scorecard stays.")

    with st.expander("Run history and file reconciliation", expanded=False):
        st.dataframe([{"Started (UTC)": r["started_at"], "Batch": r["batch"],
                       "Result": STATUS_WORDS.get(r["status"], r["status"]), "Stage": r["stage"],
                       "Category": r["category"], "Lines in": r["input_rows"], "Accepted": r["accepted"],
                       "New files": r["new_files"], "Run ID": r["run_id"]} for r in runs],
                     width="stretch", hide_index=True)
        st.caption("New files = 0 on a replay: the platform recognised files it had already ingested.")
        st.dataframe(files, width="stretch", hide_index=True)

# ----------------------------------------------------------------------------- Exception desk
with tab_desk:
    st.markdown("#### Held-back records, explained")
    st.caption("Every line that was not loaded is here with the rule it broke, in plain English, and a safe next step.")
    if not queue:
        st.success("Nothing is held back. Normal readings do not need a review.")
    else:
        counts = st.columns(3)
        for col, (key, (label, hint)) in zip(counts, DISPOSITION.items()):
            col.html(f'<div class="kpi" style="border-top-color:#D97706"><div class="label">{label}</div>'
                     f'<div class="value">{sum(r["disposition"] == key for r in queue)}</div>'
                     f'<div class="hint">{hint}</div></div>')
        st.write("")
        f1, f2, f3 = st.columns([1, 1, 2])
        severity = f1.selectbox("Severity", ["All", "HIGH", "MEDIUM", "LOW", "INFO"])
        disposition = f2.selectbox("Type", ["All"] + list(DISPOSITION),
                                   format_func=lambda v: DISPOSITION.get(v, (v,))[0])
        search = f3.text_input("Search file:line, event or device", placeholder="e.g. incident.csv:123").strip().casefold()
        matches = [r for r in queue
                   if (severity == "All" or r["severity"] == severity)
                   and (disposition == "All" or r["disposition"] == disposition)
                   and (not search or search in " ".join((f"{r['file_name']}:{r['line_number']}",
                                                          str(r.get("event_id") or ""),
                                                          str(r.get("device_id") or ""))).casefold())]
        if not matches:
            st.info("No matching records. Clear the search or change the filters.")
        else:
            by_id = {r["record_id"]: r for r in matches}
            record_id = st.selectbox(
                f"Choose a record ({len(matches)} shown, highest severity first)", list(by_id),
                format_func=lambda rid: (f"[{by_id[rid]['severity']}] {by_id[rid]['file_name']}:"
                                         f"{by_id[rid]['line_number']} · {by_id[rid]['reason']}"))
            row = by_id[record_id]
            left, right = st.columns([3, 2], gap="large")
            with left:
                with st.container(border=True):
                    st.markdown("**① Original source line (exactly as delivered)**")
                    st.caption(f"{row['file_name']} · line {row['line_number']} · provider {row['source']}")
                    st.code(str(row.get("raw_line") or ""), language=None, wrap_lines=True)
                    with st.expander("Lineage identifiers"):
                        st.text(f"Record ID: {record_id}\nFile SHA-256: {row['file_id']}")
                        if row.get("keeper") and row["keeper"] != record_id and row["disposition"] != "QUARANTINED":
                            st.text(f"Accepted original record ID: {row['keeper']}")
            with right:
                with st.container(border=True):
                    st.html(f"<b>② Why it was held back</b><br>{pill(row['severity'], SEVERITY_COLORS.get(row['severity'], '#64748B'))} "
                            f"{pill(DISPOSITION[row['disposition']][0], '#475569')} {pill(row['check_type'], '#0D9488')}"
                            f"<p style='margin:.6rem 0 .2rem 0'>{esc(row['plain_english'])}</p>"
                            f"<p style='margin:.2rem 0'><b>Next step:</b> {esc(row['suggested_action'])}</p>"
                            f"<p style='margin:.2rem 0;color:#64748B'>Owner: {esc(row['owner_team'])} · Rule: "
                            f"<code>{esc(row['reason'])}</code></p>")
                    cache = st.session_state.setdefault("explanations", {})
                    if st.button("✨ Explain this record with AI", key=f"explain_{record_id}", width="stretch"):
                        try:
                            with st.spinner("Asking the model…"):
                                cache[record_id] = backend.explain_record(row, user_token)
                        except Exception as exc:
                            st.warning(backend.safe_error(exc))
                    if record_id in cache:
                        with st.container(border=True):
                            st.markdown(cache[record_id])
                        st.caption("AI explanation of this one line. Advisory only.")

            st.markdown("**③ Record your review (safe dry run)**")
            with st.form(f"dry_run_{record_id}", clear_on_submit=True):
                st.write("This writes one audit entry under your name. It does **not** retry a job or change, "
                         "replace or delete any data. In production this is where an approved fix would be triggered.")
                confirmed = st.checkbox("I reviewed the original source line and the reason.")
                submitted = st.form_submit_button("Record dry-run review", type="primary")
            if submitted and not confirmed:
                st.warning("Tick the confirmation box before recording.")
            elif submitted:
                try:
                    action_id = backend.record_review(record_id, user_token)
                    st.session_state["last_review"] = (record_id, action_id)
                    st.session_state.pop("my_reviews", None)
                except Exception as exc:
                    st.error("The audit write failed or could not be confirmed. No telemetry action was attempted. "
                             "Check the audit table before retrying.")
                    st.info(backend.safe_error(exc))
            last_review = st.session_state.get("last_review")
            if last_review and last_review[0] == record_id:
                st.success(f"✅ Review recorded. No telemetry changed. Audit receipt: {last_review[1]}")
            if "my_reviews" not in st.session_state:
                try:
                    st.session_state["my_reviews"] = backend.my_reviews(user_token)
                except Exception:
                    st.session_state["my_reviews"] = []
            if st.session_state["my_reviews"]:
                with st.expander("My latest reviews (from ops.operator_action_audit)"):
                    st.dataframe(st.session_state["my_reviews"], width="stretch", hide_index=True)

# ----------------------------------------------------------------------------- AI assistant
with tab_ai:
    st.markdown("#### Ask anything about the platform, in plain English")
    st.caption("The assistant reads live evidence from the lakehouse (run log, quality checks, file totals, "
               "Gold scorecard, anomaly results, AI brief and a table glossary). It cannot run actions or change data.")
    history = st.session_state.setdefault("chat", [])
    chips = st.columns(3)
    for i, question in enumerate(SUGGESTED_QUESTIONS):
        if chips[i % 3].button(question, key=f"chip_{i}", width="stretch"):
            st.session_state["pending_question"] = question
    for turn in history:
        with st.chat_message(turn["role"], avatar="🧑" if turn["role"] == "user" else "🤖"):
            st.markdown(turn["content"])
    typed = st.chat_input("Ask e.g. 'Why were 11 lines held back?'")
    question = typed or st.session_state.pop("pending_question", None)
    if question:
        with st.chat_message("user", avatar="🧑"):
            st.markdown(question)
        with st.chat_message("assistant", avatar="🤖"):
            try:
                with st.spinner("Reading the evidence…"):
                    answer = backend.ask_assistant(question, backend.assistant_context(snap), history, user_token)
            except ValueError as exc:
                answer = str(exc)
            except Exception as exc:
                answer = backend.safe_error(exc)
            st.markdown(answer)
        history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": answer}])
    if history and st.button("Clear conversation"):
        st.session_state["chat"] = []
        st.rerun()
    with st.expander("What evidence does the assistant see?"):
        st.caption("Aggregated counts, statuses and codes only. No raw source lines or user identities.")
        st.json({k: (f"{len(v)} rows" if isinstance(v, list) else v) for k, v in snap.items()})

# ----------------------------------------------------------------------------- How it works
with tab_how:
    st.markdown("#### The platform in four steps (think of a parcel warehouse)")
    cols = st.columns(4)
    explain = [
        ("📥 1. Receive (Bronze)", "Two providers drop files. We log each parcel and keep it sealed, exactly as it "
         "arrived. Each provider gets its own shelf (csv_feed_lines, json_feed_lines). A parcel delivered twice is "
         "recognised by its fingerprint (SHA-256) and not stored again."),
        ("🔍 2. Inspect (Silver)", "Every line is opened and checked against the provider's contract: readable, "
         "complete, valid, not a repeat. Good readings from both providers are put into one common shape. Bad ones "
         "are set aside with a reason. Nothing is thrown away."),
        ("📈 3. Publish (Gold)", "A quality gate confirms every line is accounted for. Only then is the regional "
         "scorecard replaced. If anything fails, yesterday's trusted scorecard stays up."),
        ("🧠 4. Explain & act (Ops)", "Statistics flag unusually slow playback. AI writes a short brief from the "
         "evidence. An operator inspects held-back lines here and records a review. Every step is logged."),
    ]
    for col, (title, body) in zip(cols, explain):
        with col.container(border=True):
            st.markdown(f"**{title}**")
            st.write(body)
    st.markdown("#### What each table is for")
    st.dataframe([{"Table": k, "What it holds": v} for k, v in backend.GLOSSARY.items()],
                 width="stretch", hide_index=True)
    st.markdown("#### Why is it safe?")
    st.markdown(
        "- **No silent data loss:** every source line ends in exactly one bucket, and the reconciliation check proves it.\n"
        "- **Safe retries:** re-running a batch adds zero files and never double counts.\n"
        "- **Human in control:** AI only advises. The review button writes an audit entry and changes no telemetry.\n"
        "- **Your identity:** the app reads and writes with your own Databricks permissions, not a shared account."
    )
