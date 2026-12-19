import importlib
import os
import runpy
import sys
import types
import unittest
from unittest import mock


sql = types.ModuleType("databricks.sql")
databricks = types.ModuleType("databricks")
databricks.sql = sql
with mock.patch.dict(sys.modules, {
    "databricks": databricks,
    "databricks.sql": sql,
}):
    backend = importlib.import_module("backend")


class BackendTests(unittest.TestCase):
    def test_catalog_is_configurable_and_rejects_sql(self):
        with mock.patch.dict(os.environ, {"DATA_CATALOG": "gurram_charan"}):
            self.assertIn("gurram_charan.ops.exception_queue",
                          backend.EXCEPTIONS_SQL.format(c=backend.catalog()))
        for bad in ("demo; SELECT 1", "Demo", "a.b"):
            with mock.patch.dict(os.environ, {"DATA_CATALOG": bad}):
                with self.assertRaises(ValueError):
                    backend.catalog()
        with mock.patch.dict(os.environ, {"AI_MODEL": "x'); DROP TABLE t; --"}):
            with self.assertRaises(ValueError):
                backend.model()

    def test_assistant_prompt_is_bound_as_parameter(self):
        cursor = mock.MagicMock()
        cursor.fetchone.return_value = ("answer",)
        conn = mock.MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        cm = mock.MagicMock()
        cm.__enter__.return_value = conn
        question = "what' ); DROP TABLE x; --"
        with mock.patch.object(backend, "connection", return_value=cm):
            self.assertEqual(backend.ask_assistant(question, "{}", [], "forwarded-token"), "answer")
        statement, params = cursor.execute.call_args.args
        self.assertNotIn(question, statement)
        self.assertIn(question, params[0])
        self.assertIn("ONLY the CONTEXT", params[0])
        with mock.patch.object(backend, "connection") as connect:
            for bad in ("", "  ", "x" * (backend.MAX_QUESTION_CHARS + 1)):
                with self.assertRaises(ValueError):
                    backend.ask_assistant(bad, "{}", [], "forwarded-token")
            connect.assert_not_called()

    def test_assistant_context_has_no_raw_lines(self):
        context = backend.assistant_context({"runs": [{"run_id": "1", "accepted": 5}]})
        self.assertIn("glossary", context)
        self.assertNotIn("raw_line", context)

    def test_write_is_parameterized_and_dry_run_only(self):
        cursor = mock.MagicMock()
        cursor.fetchone.return_value = (1,)
        conn = mock.MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        cm = mock.MagicMock()
        cm.__enter__.return_value = conn
        with mock.patch.object(backend, "connection", return_value=cm) as connect:
            action_id = backend.record_review("record'1", "forwarded-token")
        connect.assert_called_once_with("forwarded-token")
        query, values = cursor.execute.call_args_list[0].args
        self.assertEqual(cursor.execute.call_args.args[1], [action_id])
        self.assertIn("DRY_RUN", query)
        self.assertIn("RECORDED_NO_TELEMETRY_CHANGE", query)
        self.assertNotIn("record'1", query)
        self.assertIn("session_user()", query)
        self.assertEqual(values, [action_id, "record'1"])
        self.assertNotRegex(query.upper(), r"\b(DELETE|UPDATE|MERGE|RETRY)\b")

    def test_missing_record_never_opens_connection(self):
        with mock.patch.object(backend, "connection") as connect:
            with self.assertRaises(ValueError):
                backend.record_review("", "forwarded-token")
            connect.assert_not_called()

    def test_connection_requires_token_and_never_uses_app_credentials(self):
        with mock.patch.object(sql, "connect", create=True) as connect, mock.patch.dict(
            os.environ, {"SQL_WAREHOUSE_ID": "8616c885dea35031", "DATABRICKS_TOKEN": "unused"}
        ):
            for token in (None, "", "  "):
                with self.assertRaises(ValueError):
                    backend.connection(token)
            connect.assert_not_called()
            backend.connection("forwarded-token")
        connect.assert_called_once_with(
            server_hostname="dbc-a1adf718-02a7.cloud.databricks.com",
            http_path="/sql/1.0/warehouses/8616c885dea35031",
            access_token="forwarded-token",
        )

    def test_ui_without_consent_stops_before_sql(self):
        class StopApp(Exception):
            pass

        streamlit = mock.MagicMock()
        streamlit.context.headers = {}
        streamlit.stop.side_effect = StopApp
        with mock.patch.dict(sys.modules, {"streamlit": streamlit, "backend": backend}), \
                mock.patch.object(backend, "exceptions") as load, \
                mock.patch.object(backend, "record_review") as write:
            with self.assertRaises(StopApp):
                runpy.run_module("app")
            load.assert_not_called()
            write.assert_not_called()
        self.assertIn("SQL user authorization is missing", streamlit.error.call_args.args[0])

    def test_exception_result_and_recommendations(self):
        cursor = mock.MagicMock()
        cursor.description = [("record_id",), ("raw_line",)]
        cursor.fetchall.return_value = [("id", "raw")]
        conn = mock.MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        cm = mock.MagicMock()
        cm.__enter__.return_value = conn
        with mock.patch.object(backend, "connection", return_value=cm) as connect:
            self.assertEqual(
                backend.exceptions("forwarded-token"), [{"record_id": "id", "raw_line": "raw"}]
            )
        connect.assert_called_once_with("forwarded-token")
        self.assertIn("plain_english", backend.EXCEPTIONS_SQL)
        self.assertIn("suggested_action", backend.EXCEPTIONS_SQL)

    def test_error_never_exposes_connector_details(self):
        for detail in ["401 invalid_token", "403 forbidden", "unexpected error"]:
            result = backend.safe_error(ValueError(f"{detail}: token-value"))
            self.assertNotIn("token-value", result)
        self.assertIn("SQL consent", backend.safe_error(ValueError("401")))
        self.assertIn("Unity Catalog permissions", backend.safe_error(ValueError("403")))


if __name__ == "__main__":
    unittest.main()
