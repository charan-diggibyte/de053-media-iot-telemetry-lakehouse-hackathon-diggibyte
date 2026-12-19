"""Shared Databricks client and Lakeflow run status helper."""
import sys
import time

from fixtures import ROOT

sys.path.insert(0, str(ROOT.parent))
from dbsql import PROFILE, WAREHOUSE_ID, api, execute, rows


def watch(run_id):
    prior = {}
    for _ in range(180):
        info = api("get", f"/api/2.2/jobs/runs/get?run_id={run_id}")
        states = {task["task_key"]: task["state"].get("result_state", task["state"]["life_cycle_state"])
                  for task in info["tasks"]}
        if states != prior:
            print(run_id, states, flush=True)
            prior = states
        result = info["state"].get("result_state")
        if result:
            if result != "SUCCESS":
                for task in info["tasks"]:
                    if task["state"].get("result_state") == "FAILED":
                        output = api("get", f"/api/2.2/jobs/runs/get-output?run_id={task['run_id']}")
                        print((output.get("error") or task["state"].get("state_message", ""))[:600])
                raise RuntimeError(f"Run {run_id}: {result}")
            return
        time.sleep(6)
    raise TimeoutError(f"Timed out watching job run {run_id}")
