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

    def test_private_key_block_redacted(self):
        pem = ("-----BEGIN RSA PRIVATE KEY-----\n"
               "MIIEowIBAAKCAQEA1234567890abcdef\n-----END RSA PRIVATE KEY-----")
        out = report.safe(pem)
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("MIIEowIBAAKCAQEA1234567890abcdef", out)

    def test_multiword_quoted_values_fully_redacted(self):
        for raw, body in [
            ('password = "alpha bravo charlie"', "alpha bravo charlie"),
            ("api_key: 'delta echo foxtrot'", "delta echo foxtrot"),
            ('token = `golf\nhotel\nindia`', "golf hotel india"),  # backtick, multiline
        ]:
            out = report.safe(raw)
            self.assertIn("[REDACTED]", out)
            for frag in body.split():
                self.assertNotIn(frag, out)  # no body fragment survives

    def test_escaped_quote_inside_value(self):
        out = report.safe(r'password = "a\"b secret"')
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("secret", out)

    def test_unquoted_secret_redacted(self):
        out = report.safe("export API_KEY=abcdef123456")
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("abcdef123456", out)

    def test_next_assignment_not_consumed(self):
        out = report.safe('token="ABCDEF"; name="keepme"')
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("ABCDEF", out)
        self.assertIn("keepme", out)   # unrelated assignment preserved

    def test_generated_html_contains_no_secret(self):
        d = {"root": "/p", "verify": None, "manifest": None,
             "scan": {"band_aid_risks": [{"file": "c.js", "line": 1, "kind": "x",
                                          "risk": "high", "why": "w",
                                          "snippet": 'password = "SUPER SECRET VALUE"; token="hunter2"'}],
                      "patches": [], "stray_files": [], "isolated_code_files": []}}
        htmltext = report.build_html(d)
        self.assertNotIn("SUPER SECRET VALUE", htmltext)
        self.assertNotIn("hunter2", htmltext)

    def test_quoted_value_with_spaces(self):
        # The value is non-space after the quote; the token up to the next space
        # must be masked and the rest of the sentence preserved.
        out = report.safe('password="hunter2secret" and then continue')
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("hunter2secret", out)
        self.assertIn("continue", out)


VALID = {
    "schema": 1, "session_id": "abc123", "created": "2026-12-05T10:00:00",
    "phase": "confirm", "test": "pytest -k bug",
    "baseline": {"passed": False, "exit_code": 1},
    "confirmed": "2026-12-05T10:05:00", "confirm_test": "pytest -k bug",
    "confirm": {"passed": True, "exit_code": 0},
}


class TestVerdictIntegrity(unittest.TestCase):
    def _v(self, **over):
        s = dict(VALID)
        s.update(over)
        return report._verdict(s)[0]

    def test_valid_complete_state_is_pass(self):
        self.assertEqual(self._v(), "PASS")

    def test_mismatched_confirm_command_is_invalid(self):
        self.assertEqual(self._v(confirm_test="pytest -k other"), "INVALID")

    def test_missing_session_id_is_invalid(self):
        self.assertEqual(self._v(session_id=""), "INVALID")

    def test_missing_timestamp_is_invalid(self):
        self.assertEqual(self._v(confirmed=""), "INVALID")

    def test_malformed_confirm_structure_is_invalid(self):
        self.assertEqual(self._v(confirm={"exit_code": 0}), "INVALID")

    def test_malformed_baseline_structure_is_invalid(self):
        self.assertEqual(self._v(baseline="oops"), "INVALID")

    def test_tampered_baseline_passed_true_is_fail(self):
        # Attacker flips baseline to passed=True to fake a proven fix.
        self.assertEqual(self._v(baseline={"passed": True, "exit_code": 0}), "FAIL")

    def test_old_schema_is_invalid(self):
        self.assertEqual(self._v(schema=None), "INVALID")

    def test_invalid_timestamp_format_is_invalid(self):
        self.assertEqual(self._v(created="05-12-2026 10:00"), "INVALID")
        self.assertEqual(self._v(confirmed="not-a-time"), "INVALID")

    def test_inconsistent_phase_is_invalid(self):
        self.assertEqual(self._v(phase="baseline"), "INVALID")  # confirm present
        self.assertEqual(self._v(phase="bogus"), "INVALID")

    def test_wrong_result_types_are_invalid(self):
        self.assertEqual(self._v(baseline={"passed": "no", "exit_code": 1}), "INVALID")
        self.assertEqual(self._v(confirm={"passed": True, "exit_code": "0"}), "INVALID")

    def test_missing_verification_state_is_na_not_pass(self):
        self.assertEqual(report._verdict(None)[0], "N/A")

    def test_report_never_shows_pass_for_tampered_state(self):
        d = {"root": "/p", "verify": dict(VALID, confirm_test="DIFFERENT"),
             "manifest": None, "scan": {"band_aid_risks": [], "patches": [],
                                        "stray_files": [], "isolated_code_files": []}}
        htmltext = report.build_html(d)
        self.assertIn("INVALID", htmltext)
        # the verdict pill must not say PASS
        self.assertNotIn(">PASS<", htmltext)


class TestManifestWarning(unittest.TestCase):
    def test_corrupt_manifest_shows_warning_not_fabricated_status(self):
        import cleanup
        with tempfile.TemporaryDirectory() as tmp:
            session = "20260101-000000-badc0ffe"
            sdir = os.path.join(tmp, cleanup.TRASH_DIR, session)
            os.makedirs(sdir)
            with open(os.path.join(sdir, "manifest.json"), "w", encoding="utf-8") as f:
                f.write("{ this is not valid json ]")
            data = report.gather(tmp, session=session, want_latest=False)
            self.assertIsNone(data["manifest"])
            self.assertIn("corrupt", data["manifest_warning"])
            htmltext = report.build_html(data)
            self.assertIn("Warning", htmltext)

    def test_missing_session_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = report.gather(tmp, session="nope-000000-00000000", want_latest=False)
            self.assertIn("not found", data["manifest_warning"])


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
        # Full, valid protocol state -> PASS (strict validation now requires
        # schema/session/timestamps/matching command, not two booleans alone).
        d = self._data(verify={
            "schema": 1, "session_id": "s1", "created": "2026-12-05T10:00:00",
            "phase": "confirm", "test": "pytest -k bug",
            "baseline": {"passed": False, "exit_code": 1},
            "confirmed": "2026-12-05T10:05:00", "confirm_test": "pytest -k bug",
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
