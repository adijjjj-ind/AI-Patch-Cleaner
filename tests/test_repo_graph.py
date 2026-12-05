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

    def test_both_main_guard_quote_styles_not_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "cli_sq.py"), "w", encoding="utf-8") as f:
                f.write("def run():\n    pass\nif __name__ == '__main__':\n    run()\n")
            with open(os.path.join(tmp, "cli_dq.py"), "w", encoding="utf-8") as f:
                f.write('def run():\n    pass\nif __name__ == "__main__":\n    run()\n')
            with open(os.path.join(tmp, "orphan.py"), "w", encoding="utf-8") as f:
                f.write("def unused():\n    return 1\n")
            res = repo_graph.scan_repo(tmp, diff_only=False)
            self.assertNotIn("cli_sq.py", res["isolated_code_files"])
            self.assertNotIn("cli_dq.py", res["isolated_code_files"])
            self.assertIn("orphan.py", res["isolated_code_files"])  # ordinary file still isolated

    def test_diff_mode_skips_isolated_false_positives(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = repo_graph.scan_repo(tmp, diff_only=True)
            self.assertEqual(res["isolated_code_files"], [])

    def test_catch_inside_string_not_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "app.js"), "w", encoding="utf-8") as f:
                f.write('const msg = "catch (e) {}";\n// catch (e) {}\nexport const x = 1;\n')
            res = repo_graph.scan_repo(tmp, diff_only=False)
            self.assertFalse(any(p["kind"] == "swallowed_catch" for p in res["patches"]))

    def test_py_any_not_flagged_but_ts_any_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "conf.py"), "w", encoding="utf-8") as f:
                f.write("opts = {}\nopts['x'] = any([1])\nval: any = 1\n")
            with open(os.path.join(tmp, "m.ts"), "w", encoding="utf-8") as f:
                f.write("let v: any = 1;\n")
            res = repo_graph.scan_repo(tmp, diff_only=False)
            kinds = {(p["file"], p["kind"]) for p in res["patches"]}
            self.assertNotIn(("conf.py", "type_any"), kinds)
            self.assertIn(("m.ts", "type_any"), kinds)

    def test_band_aid_detects_silent_fallback_and_catch_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "svc.js"), "w", encoding="utf-8") as f:
                f.write(
                    "export function load(d) {\n"
                    "  const items = d.items || [];\n"
                    "  try { return parse(d); } catch (e) { return {}; }\n"
                    "}\n"
                )
            res = repo_graph.scan_repo(tmp, diff_only=False)
            kinds = {r["kind"] for r in res["band_aid_risks"]}
            self.assertIn("silent_fallback", kinds)
            self.assertIn("catch_returns_default", kinds)
            self.assertTrue(all("why" in r and r["risk"] for r in res["band_aid_risks"]))

    def test_band_aid_ignores_fallback_inside_string(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "s.js"), "w", encoding="utf-8") as f:
                f.write('export const doc = "use x || [] here";\n')
            res = repo_graph.scan_repo(tmp, diff_only=False)
            self.assertEqual(res["band_aid_risks"], [])

    def test_php_laravel_band_aids_and_import_edge(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "User.php"), "w", encoding="utf-8") as f:
                f.write("<?php\nnamespace App\\Models;\nclass User {}\n")
            with open(os.path.join(tmp, "Service.php"), "w", encoding="utf-8") as f:
                f.write(
                    "<?php\nuse App\\Models\\User;\n"
                    "function load($d) {\n"
                    "  $items = $d['items'] ?? [];\n"
                    "  return rescue(fn() => risky(), []);\n"
                    "  // rescue(fake) in a comment must not match\n"
                    "}\n"
                )
            res = repo_graph.scan_repo(tmp, diff_only=False)
            kinds = {r["kind"] for r in res["band_aid_risks"]}
            self.assertIn("silent_fallback", kinds)
            self.assertIn("laravel_rescue_swallow", kinds)
            # exactly one rescue match -> the commented one is scrubbed out
            rescue_hits = [r for r in res["band_aid_risks"] if r["kind"] == "laravel_rescue_swallow"]
            self.assertEqual(len(rescue_hits), 1)
            # `use App\Models\User` resolves User.php as imported, not isolated
            self.assertNotIn("User.php", res["isolated_code_files"])

    def test_test_dir_file_not_stray(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "tests"))
            with open(os.path.join(tmp, "tests", "test_x.py"), "w", encoding="utf-8") as f:
                f.write("def test_ok():\n    assert True\n")
            res = repo_graph.scan_repo(tmp, diff_only=False)
            self.assertNotIn("tests/test_x.py", res["stray_files"])


if __name__ == "__main__":
    unittest.main()
