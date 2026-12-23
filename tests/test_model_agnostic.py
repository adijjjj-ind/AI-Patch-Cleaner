import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import repo_graph  # noqa: E402


class TestModelAgnostic(unittest.TestCase):
    def test_dynamic_import_literal_only(self):
        r = repo_graph._track_dynamic_imports("const a = import('foo'); const b = import(x); import(`./${n}`)")
        self.assertEqual(r["dynamic_imports"], ["foo"])
        self.assertEqual(r["count"], 1)

    def test_monorepo_marker(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(repo_graph._detect_monorepo(d))
            open(os.path.join(d, "turbo.json"), "w").write("{}")
            self.assertTrue(repo_graph._detect_monorepo(d))

    def test_monorepo_workspaces_in_package_json(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "package.json"), "w") as f:
                json.dump({"workspaces": ["a"]}, f)
            self.assertTrue(repo_graph._detect_monorepo(d))

    def test_alias_map_env(self):
        old = os.environ.get("AI_PATCH_ALIAS_MAP")
        try:
            os.environ["AI_PATCH_ALIAS_MAP"] = '{"@/": "src/"}'
            self.assertEqual(repo_graph._load_alias_map(), {"@/": "src/"})
            os.environ["AI_PATCH_ALIAS_MAP"] = "not json"
            self.assertEqual(repo_graph._load_alias_map(), {})
            del os.environ["AI_PATCH_ALIAS_MAP"]
            self.assertEqual(repo_graph._load_alias_map(), {})
        finally:
            if old is not None:
                os.environ["AI_PATCH_ALIAS_MAP"] = old

    def test_patterns_file_has_15(self):
        p = os.path.join(os.path.dirname(__file__), "..", "patterns", "band_aid_patterns_v1.json")
        self.assertEqual(len(json.load(open(p, encoding="utf-8"))["patterns"]), 15)

    def test_json_patterns_drive_scanner(self):
        self.assertEqual(len(repo_graph._loaded_band_aid_patterns), 15)
        self.assertIs(repo_graph.BAND_AID_PATTERNS, repo_graph._loaded_band_aid_patterns)
        _, risks = repo_graph.scan_file_text("a.js", "const x = data || [];\n")
        self.assertIn("silent_fallback", [r["kind"] for r in risks])

    def test_scan_repo_reports_ci(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("ci", repo_graph.scan_repo(d))


if __name__ == "__main__":
    unittest.main()
