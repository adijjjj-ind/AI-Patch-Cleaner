import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, SCRIPTS)
import precommit_check  # noqa: E402

VERIFY = os.path.join(SCRIPTS, "verify.py")


def _run(args, cwd):
    return subprocess.run([sys.executable, VERIFY, *args], cwd=cwd,
                          capture_output=True, text=True)


class TestVerifyRunner(unittest.TestCase):
    def test_fail_first_then_pass_is_verdict_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            flag = os.path.join(tmp, "fixed.flag").replace("\\", "/")
            # Test command fails until fixed.flag exists.
            test_cmd = f'{sys.executable} -c "import os,sys; sys.exit(0 if os.path.exists(r\'{flag}\') else 1)"'
            b = _run(["baseline", "--test", test_cmd], tmp)
            self.assertEqual(b.returncode, 0)  # bug reproduced (test failed)
            self.assertIn("Baseline captured", b.stdout)
            open(flag, "w").close()  # simulate the fix
            c = _run(["confirm", "--test", test_cmd], tmp)
            self.assertEqual(c.returncode, 0)
            self.assertIn("VERDICT: PASS", c.stdout)

    def test_baseline_passing_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            test_cmd = f'{sys.executable} -c "import sys; sys.exit(0)"'
            b = _run(["baseline", "--test", test_cmd], tmp)
            self.assertEqual(b.returncode, 1)
            self.assertIn("no bug reproduced", b.stdout)

    def test_confirm_still_failing_is_verdict_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            test_cmd = f'{sys.executable} -c "import sys; sys.exit(1)"'
            _run(["baseline", "--test", test_cmd], tmp)
            c = _run(["confirm", "--test", test_cmd], tmp)
            self.assertEqual(c.returncode, 1)
            self.assertIn("VERDICT: FAIL", c.stdout)

    def test_unrelated_passing_command_cannot_fake_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            repro = f'{sys.executable} -c "import sys; sys.exit(1)"'   # fails
            unrelated = f'{sys.executable} -c "import sys; sys.exit(0)"'  # passes
            b = _run(["baseline", "--test", repro], tmp)
            self.assertEqual(b.returncode, 0)
            c = _run(["confirm", "--test", unrelated], tmp)
            self.assertEqual(c.returncode, 1)
            self.assertIn("does not match the baseline command", c.stdout)
            self.assertNotIn("VERDICT: PASS", c.stdout)

    def test_confirm_without_baseline_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = _run(["confirm", "--test", "echo hi"], tmp)
            self.assertEqual(c.returncode, 1)
            self.assertIn("no baseline", c.stdout)


class TestPreCommitGuard(unittest.TestCase):
    def _git(self, args, cwd):
        subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)

    def test_blocks_new_band_aid_and_warn_allows(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._git(["init"], tmp)
            with open(os.path.join(tmp, "svc.js"), "w", encoding="utf-8") as f:
                f.write("export const items = data || [];\n")
            self._git(["add", "svc.js"], tmp)
            code, lines = precommit_check.evaluate(tmp, warn=False)
            self.assertEqual(code, 1)
            self.assertTrue(any("silent_fallback" in ln for ln in lines))
            code_warn, _ = precommit_check.evaluate(tmp, warn=True)
            self.assertEqual(code_warn, 0)

    def test_clean_change_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._git(["init"], tmp)
            with open(os.path.join(tmp, "ok.js"), "w", encoding="utf-8") as f:
                f.write("export const x = compute(input);\n")
            self._git(["add", "ok.js"], tmp)
            code, lines = precommit_check.evaluate(tmp, warn=False)
            self.assertEqual(code, 0)
            self.assertEqual(lines, [])

    def _write(self, tmp, name, text):
        with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_staged_band_aid_blocks_even_if_worktree_cleaned(self):
        # Suspicious code is STAGED; working tree is then cleaned but NOT re-staged.
        # The guard must still block, because the staged snapshot is what commits.
        with tempfile.TemporaryDirectory() as tmp:
            self._git(["init"], tmp)
            self._write(tmp, "svc.js", "export const items = data || [];\n")
            self._git(["add", "svc.js"], tmp)
            self._write(tmp, "svc.js", "export const items = data;\n")  # unstaged cleanup
            code, lines = precommit_check.evaluate(tmp, warn=False)
            self.assertEqual(code, 1)
            self.assertTrue(any("silent_fallback" in ln for ln in lines))

    def test_clean_staged_passes_even_if_worktree_dirty(self):
        # Staged snapshot is clean; working tree has an unstaged band-aid.
        # The guard must allow, because that band-aid is not being committed.
        with tempfile.TemporaryDirectory() as tmp:
            self._git(["init"], tmp)
            self._write(tmp, "svc.js", "export const items = data;\n")
            self._git(["add", "svc.js"], tmp)
            self._write(tmp, "svc.js", "export const items = data || [];\n")  # unstaged
            code, lines = precommit_check.evaluate(tmp, warn=False)
            self.assertEqual(code, 0)
            self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main()
