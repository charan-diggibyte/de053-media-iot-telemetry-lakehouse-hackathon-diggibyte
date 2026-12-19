import unittest

from playback_dashboard import build
from render_bundle import SQL_FILES, namespace, render
from runtime import ROOT


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.objects = namespace("test_catalog")

    def test_runtime_sql_only_targets_selected_catalog(self):
        for name in SQL_FILES:
            with self.subTest(name=name):
                compiled = render((ROOT / f"{name}.sql").read_text(encoding="utf-8-sig"), self.objects)
                self.assertNotIn("gurram_charan", compiled)
                self.assertNotIn("media53", compiled)
        compiled = render((ROOT / "transform.sql").read_text(encoding="utf8"), self.objects)
        self.assertIn("STREAM(test_catalog.bronze.raw_files) WHERE source='csv'", compiled)
        self.assertIn("STREAM(test_catalog.bronze.raw_files) WHERE source='jsonl'", compiled)
        self.assertIn("TABLE test_catalog.bronze.csv_feed_lines", compiled)
        self.assertIn("TABLE test_catalog.bronze.json_feed_lines", compiled)
        self.assertIn("VIEW test_catalog.silver.playback_events", compiled)
        self.assertIn("JOIN test_catalog.ops.source_registry", compiled)
        self.assertIn("VIEW test_catalog.gold.playback_health_hourly_candidate", compiled)

    def test_namespace_rewrites_objects_not_columns_or_ctes(self):
        query = "SELECT sum(accepted) AS raw_files FROM pipeline_run_log JOIN file_reconciliation USING(file_id)"
        self.assertEqual(render(query, self.objects),
                         "SELECT sum(accepted) AS raw_files FROM test_catalog.ops.pipeline_run_log "
                         "JOIN test_catalog.ops.file_reconciliation USING(file_id)")
        self.assertEqual(render("FROM playback_health_hourly_candidate", self.objects),
                         "FROM test_catalog.gold.playback_health_hourly_candidate")
        with self.assertRaises(ValueError):
            namespace("invalid.name")

    def test_bootstrap_splits_into_whole_statements(self):
        chunks = [c for c in (ROOT / "bootstrap.sql").read_text(encoding="utf8").split(";") if c.strip()]
        for chunk in chunks:
            code = [line for line in chunk.splitlines() if line.strip() and not line.strip().startswith("--")]
            if code:
                self.assertRegex(code[0].strip(), r"^(CREATE|INSERT)\b")

    def test_dashboard_pages_do_not_overlap_and_use_target(self):
        dashboard = build(self.objects, "https://example.com/app", "https://example.com/job")
        self.assertEqual([p["name"] for p in dashboard["pages"]], ["overview", "health", "quality", "anomalies"])
        self.assertIn("theme", dashboard["uiSettings"])
        names = {s["name"] for s in dashboard["datasets"]}
        for s in dashboard["datasets"]:
            self.assertIn("test_catalog.", "".join(s["queryLines"]))
        checked = set()
        for page in dashboard["pages"]:
            used = set()
            for cell in page["layout"]:
                pos = cell["position"]
                self.assertLessEqual(pos["x"] + pos["width"], 12)
                cells = {(x, y) for x in range(pos["x"], pos["x"] + pos["width"])
                         for y in range(pos["y"], pos["y"] + pos["height"])}
                self.assertTrue(used.isdisjoint(cells), cell["widget"]["name"])
                used.update(cells)
                spec = cell["widget"].get("spec")
                if spec:
                    self.assertTrue(spec["frame"]["title"] and spec["frame"]["description"], cell["widget"]["name"])
                checked.update(q["query"]["datasetName"] for q in cell["widget"].get("queries", []))
        self.assertEqual(names, checked)


if __name__ == "__main__":
    unittest.main()
