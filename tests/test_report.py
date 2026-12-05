import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, SCRIPTS)
import report  # noqa: E402


class TestRedactionAndEscaping(unittest.TestCase):
    def test_html_is_escaped(self):
        self.assertEqual(report.safe("<script>alert(1)</script>"),
                         "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_secret_assignment_redacted(self):
        out = report.safe('api_key = "ABCD1234SECRETVALUE"')
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("ABCD1234SECRETVALUE", out)
        self.assertIn("api_key", out)  # key kept, value masked

    def test_email_and_aws_and_bearer_redacted(self):
        for raw in ["contact me@example.com now",
                    "key AKIAABCDEFGHIJKLMNOP here",
                    "Authorization: Bearer abcdef123456TOKEN"]:
            out = report.safe(raw)
            self.assertIn("[REDACTED]", out)
        self.assertNotIn("me@example.com", report.safe("contact me@example.com now"))

    def test_redaction_happens_before_escaping(self):
        # A secret embedded in markup must be both redacted and escaped.
        out = report.safe('<b>token="SUPERSECRETTOKEN123"</b>')
        self.assertNotIn("SUPERSECRETTOKEN123", out)
        self.assertNotIn("<b>", out)


class TestBuildHtml(unittest.TestCase):
    def _data(self, **over):
        base = {
            "root": "/proj",
            "scan": {"band_aid_risks": [], "patches": [], "stray_files": [],
                     "isolated_code_files": []},
            "verify": None, "manifest": None,
        }
        base.update(over)
        return base

    def test_verdict_pass_when_baseline_failed_then_confirm_passed(self):
        d = self._data(verify={"phase": "confirm",
                               "baseline": {"passed": False, "exit_code": 1},
                               "confirm": {"passed": True, "exit_code": 0}})
        self.assertIn("PASS", report.build_html(d))

    def test_verdict_na_without_verify(self):
        self.assertIn("N/A", report.build_html(self._data()))

    def test_findings_render_with_escaped_snippet(self):
        d = self._data(scan={
            "band_aid_risks": [{"file": "a.js", "line": 3, "kind": "silent_fallback",
                                "risk": "high", "why": "fake data",
                                "snippet": 'x = y || [] /*<img>*/'}],
            "patches": [], "stray_files": ["debug.txt"], "isolated_code_files": ["orphan.py"],
        })
        htmltext = report.build_html(d)
        self.assertIn("silent_fallback", htmltext)
        self.assertIn("a.js", htmltext)
        self.assertIn("&lt;img&gt;", htmltext)   # escaped
        self.assertNotIn("<img>", htmltext)       # not raw
        self.assertIn("orphan.py", htmltext)
        self.assertIn("NOT proven dead", htmltext)

    def test_cleanup_status_rendered(self):
        d = self._data(manifest={"session_id": "s1", "status": "complete", "entries": [
            {"orig": "debug.txt", "backup": "_ai_cleaner_trash/s1/files/debug.txt",
             "status": "restored", "note": ""}]})
        htmltext = report.build_html(d)
        self.assertIn("restored", htmltext)
        self.assertIn("s1", htmltext)


class TestGenerate(unittest.TestCase):
    def test_end_to_end_writes_valid_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "svc.js"), "w", encoding="utf-8") as f:
                f.write("export const x = data || [];\n")
            out = os.path.join(tmp, "rep.html")
            report.generate(tmp, out)
            with open(out, encoding="utf-8") as f:
                htmltext = f.read()
            self.assertTrue(htmltext.startswith("<!DOCTYPE html>"))
            self.assertIn("silent_fallback", htmltext)


if __name__ == "__main__":
    unittest.main()
