"""Small Databricks SQL Statement Execution API client using the authenticated CLI."""

import json
import os
import subprocess
import tempfile
import time


PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "diggibyte-hackathon-gurram-charan")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "8616c885dea35031")


def api(method, path, body=None):
    command = ["databricks", "api", method, path, "--profile", PROFILE, "-o", "json"]
    path_to_remove = None
    try:
        if body is not None:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".json",
                                             delete=False) as handle:
                json.dump(body, handle)
                path_to_remove = handle.name
            command.extend(["--json", "@" + path_to_remove])
        completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        if completed.returncode:
            raise RuntimeError(f"Databricks API {method} {path}: {completed.stderr.strip()}")
        return json.loads(completed.stdout) if completed.stdout.strip() else {}
    finally:
        if path_to_remove is not None:
            os.unlink(path_to_remove)


def execute(statement):
    response = api("post", "/api/2.0/sql/statements/", {
        "warehouse_id": WAREHOUSE_ID,
        "statement": statement,
        "wait_timeout": "50s",
        "on_wait_timeout": "CONTINUE",
    })
    deadline = time.monotonic() + 300
    while response["status"]["state"] in ("PENDING", "RUNNING"):
        if time.monotonic() > deadline:
            raise TimeoutError(f"SQL statement {response['statement_id']} is still running")
        time.sleep(2)
        response = api("get", "/api/2.0/sql/statements/" + response["statement_id"])
    if response["status"]["state"] != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {response['status']}")
    result = response.get("result", {})
    if result.get("next_chunk_internal_link"):
        raise RuntimeError("SQL result is paginated; narrow the query")
    return response


def rows(statement):
    response = execute(statement)
    columns = [c["name"] for c in response.get("manifest", {}).get("schema", {}).get("columns", [])]
    return [dict(zip(columns, row)) for row in response.get("result", {}).get("data_array", [])]


if __name__ == "__main__":
    print(json.dumps(rows("SELECT current_user() AS user, current_timestamp() AS now"), indent=2))
