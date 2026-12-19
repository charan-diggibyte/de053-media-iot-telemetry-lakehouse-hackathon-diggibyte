"""Exercise the isolated bundle in order, checking last-good Gold and replay."""
import argparse
import json

from runtime import ROOT, api, rows, watch
from render_bundle import namespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", type=int, required=True)
    parser.add_argument("--baseline-run", type=int)
    parser.add_argument("--catalog", default="gurram_charan")
    args = parser.parse_args()
    obj = namespace(args.catalog)

    def snapshot():
        return dict(
            gold=rows(f"SELECT * EXCEPT(published_at, published_by_run_id) "
                      f"FROM {obj['playback_health_hourly']} ORDER BY region,event_hour"),
            files=rows(f"SELECT file_id FROM {obj['raw_files']} ORDER BY file_id"),
            ai=rows(f"SELECT evidence_id FROM {obj['ai_incident_briefs']} ORDER BY evidence_id"),
        )

    def run(batch, rid=None):
        if rid is None:
            rid = api("post", "/api/2.2/jobs/run-now",
                      dict(job_id=args.job_id, job_parameters={"batch": batch}))["run_id"]
        print(f"{batch}: {rid}", flush=True)
        try:
            watch(rid)
        except RuntimeError:
            if batch != "missing":
                raise
        record, = rows(f"SELECT * FROM {obj['pipeline_run_log']} WHERE run_id='{rid}'")
        result = api("get", f"/api/2.2/jobs/runs/get?run_id={rid}")
        assert result["job_id"] == args.job_id
        return dict(ledger=record, result=result["state"]["result_state"],
                    tasks={t["task_key"]: t["state"].get("result_state") for t in result["tasks"]})

    baseline = run("baseline", args.baseline_run)
    assert baseline["result"] == "SUCCESS" and baseline["ledger"]["accepted"] == "1200"
    before = snapshot()
    assert sum(int(r["events"]) for r in before["gold"]) == 1200
    assert len(before["files"]) == 2 and not before["ai"]
    incident = run("incident")
    assert incident["result"] == "SUCCESS" and incident["ledger"]["accepted"] == "240"
    assert incident["ledger"]["new_files"] == "2" and incident["ledger"]["status"] == "WITH_EXCEPTIONS"
    after = snapshot()
    assert sum(int(r["events"]) for r in after["gold"]) == 1440
    assert sum(float(r["total_buffer_ms"]) for r in after["gold"]) == 27220
    assert len(after["files"]) == 4 and len(after["ai"]) == 1
    missing = run("missing")
    assert missing["ledger"]["status"] == "FAILED" and missing["ledger"]["category"] == "MISSING_INPUT"
    assert missing["tasks"]["ingest"] == "FAILED" and missing["tasks"]["publish"] == "UPSTREAM_FAILED"
    assert missing["tasks"]["failure"] == "SUCCESS"
    assert snapshot() == after
    replay = run("incident")
    assert replay["result"] == "SUCCESS" and replay["ledger"]["new_files"] == "0"
    assert snapshot() == after
    (ROOT / "playback-scenarios.json").write_text(json.dumps(
        dict(baseline=baseline, incident=incident, missing=missing, replay=replay, last_good=after),
        indent=2), encoding="utf8")
    print("PASS: baseline, incident, failed delivery leaves Gold untouched, replay stable", flush=True)


if __name__ == "__main__":
    main()
