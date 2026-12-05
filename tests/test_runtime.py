import json
import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, SCRIPTS)
import runtime  # noqa: E402
import cleanup  # noqa: E402


def w(root, rel, text=""):
    p = os.path.join(root, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(p) or root, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


class TestParsers(unittest.TestCase):
    def test_coverage_py(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "pkg/a.py", "x")
            w(tmp, "pkg/b.py", "y")
            cov = os.path.join(tmp, "coverage.json")
            with open(cov, "w", encoding="utf-8") as f:
                json.dump({"files": {"pkg/a.py": {"summary": {"covered_lines": 5}},
                                     "pkg/b.py": {"summary": {"covered_lines": 0}}}}, f)
            ex = runtime.parse_coverage_py(tmp, cov)
            self.assertIn("pkg/a.py", ex)
            self.assertNotIn("pkg/b.py", ex)

    def test_istanbul(self):
        with tempfile.TemporaryDirectory() as tmp:
            abs_i = os.path.join(tmp, "src", "i.js")
            abs_j = os.path.join(tmp, "src", "j.js")
            w(tmp, "src/i.js", "")
            w(tmp, "src/j.js", "")
            cov = os.path.join(tmp, "coverage-final.json")
            with open(cov, "w", encoding="utf-8") as f:
                json.dump({abs_i: {"path": abs_i, "s": {"0": 1, "1": 0}},
                           abs_j: {"path": abs_j, "s": {"0": 0}}}, f)
            ex = runtime.parse_istanbul(tmp, cov)
            self.assertEqual(ex, {"src/i.js"})

    def test_clover(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = os.path.join(tmp, "src", "a.php").replace("\\", "/")
            b = os.path.join(tmp, "src", "b.php").replace("\\", "/")
            w(tmp, "src/a.php", "")
            w(tmp, "src/b.php", "")
            cov = os.path.join(tmp, "clover.xml")
            with open(cov, "w", encoding="utf-8") as f:
                f.write(f'<?xml version="1.0"?><coverage><project>'
                        f'<file name="{a}"><metrics coveredstatements="3"/></file>'
                        f'<file name="{b}"><metrics coveredstatements="0"/></file>'
                        f'</project></coverage>')
            ex = runtime.parse_clover(tmp, cov)
            self.assertEqual(ex, {"src/a.php"})

    def test_plain_list_and_outside_root_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "a.py", "")
            lst = os.path.join(tmp, "executed.txt")
            with open(lst, "w", encoding="utf-8") as f:
                f.write("a.py\n../outside.py\n")
            ex = runtime.parse_plain_list(tmp, lst)
            self.assertEqual(ex, {"a.py"})


class TestIngestAndState(unittest.TestCase):
    def test_ingest_writes_state_with_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "a.py", "")
            lst = os.path.join(tmp, "ex.txt")
            with open(lst, "w", encoding="utf-8") as f:
                f.write("a.py\n")
            state = runtime.ingest(tmp, executed_list=lst)
            self.assertEqual(state["schema"], 1)
            self.assertIn("created", state)
            self.assertIn("environment", state)
            self.assertIn("limitations", state)
            self.assertEqual(state["executed"], ["a.py"])
            self.assertEqual(runtime.load_executed(tmp), {"a.py"})


class TestClassify(unittest.TestCase):
    def test_executed_active_isolated_no_evidence_dependent_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "orphan.py", "def f():\n    return 1\n")       # isolated, not executed
            w(tmp, "used.py", "def g():\n    return 2\n")          # will be 'executed'
            w(tmp, "app/Console/Commands/Cmd.php", "<?php\n")      # runtime-dependent
            lst = os.path.join(tmp, "ex.txt")
            with open(lst, "w", encoding="utf-8") as f:
                f.write("used.py\n")
            runtime.ingest(tmp, executed_list=lst)
            cls = runtime.classify(tmp)
            self.assertEqual(cls["used.py"]["classification"], "definitely_active")
            self.assertEqual(cls["orphan.py"]["classification"], "no_evidence")
            self.assertNotIn("dead", cls["orphan.py"]["classification"])
            self.assertEqual(cls["app/Console/Commands/Cmd.php"]["classification"],
                             "runtime_dependent")


class TestCleanupIntegration(unittest.TestCase):
    def test_executed_file_not_recommended(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "used.py", "def g():\n    return 2\n")
            lst = os.path.join(tmp, "ex.txt")
            with open(lst, "w", encoding="utf-8") as f:
                f.write("used.py\n")
            runtime.ingest(tmp, executed_list=lst)
            entries = cleanup.plan(tmp, ["used.py"])
            self.assertFalse(entries[0]["recommended"])
            self.assertIn("executed at runtime", entries[0]["reason"])

    def test_runtime_dependent_file_not_recommended(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "app/Jobs/SendMail.php", "<?php\n")
            entries = cleanup.plan(tmp, ["app/Jobs/SendMail.php"])
            self.assertFalse(entries[0]["recommended"])
            self.assertIn("runtime-dependent", entries[0]["reason"])

    def test_runtime_absence_never_creates_delete_recommendation(self):
        # A file not in coverage must NOT become recommended-for-delete; runtime
        # evidence can only withhold a recommendation, never add one.
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "orphan.py", "def f():\n    return 1\n")
            w(tmp, "used.py", "def g():\n    return 2\n")
            lst = os.path.join(tmp, "ex.txt")
            with open(lst, "w", encoding="utf-8") as f:
                f.write("used.py\n")       # orphan.py deliberately NOT executed
            runtime.ingest(tmp, executed_list=lst)
            entries = cleanup.plan(tmp, ["orphan.py"])
            self.assertFalse(entries[0]["recommended"])      # still not recommended
            self.assertIn("NOT proven dead", entries[0]["reason"])


if __name__ == "__main__":
    unittest.main()
