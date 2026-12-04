import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts")))
import repo_graph


class TestRepoGraph(unittest.TestCase):
    def test_detects_patch_stray_and_skips_cli_main_as_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "cli.py"), "w", encoding="utf-8") as f:
                f.write('def run():\n    try:\n        pass\n    except Exception: pass\nif __name__ == "__main__":\n    run()\n')
            with open(os.path.join(tmp, "orphan.py"), "w", encoding="utf-8") as f:
                f.write("def unused():\n    return 1\n")
            with open(os.path.join(tmp, "debug_temp.txt"), "w", encoding="utf-8") as f:
                f.write("temp\n")

            res = repo_graph.scan_repo(tmp, diff_only=False)
            self.assertIn("debug_temp.txt", res["stray_files"])
            self.assertIn("orphan.py", res["isolated_code_files"])
            self.assertNotIn("cli.py", res["isolated_code_files"])
            self.assertTrue(any(p["kind"] == "swallowed_catch" for p in res["patches"]))

    def test_diff_mode_skips_isolated_false_positives(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = repo_graph.scan_repo(tmp, diff_only=True)
            self.assertEqual(res["isolated_code_files"], [])


if __name__ == "__main__":
    unittest.main()
