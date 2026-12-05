import json
import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, SCRIPTS)
import cleanup  # noqa: E402


def write(path, text="x\n"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def manifest_of(root, session):
    with open(os.path.join(root, cleanup.TRASH_DIR, session, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


class TestSafeCleanup(unittest.TestCase):
    # 1 + default dry-run
    def test_plan_is_dry_run_and_moves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "debug_note.txt")
            write(f)
            cleanup.plan(tmp, ["debug_note.txt"])
            self.assertTrue(os.path.exists(f))

    # 3 approval required
    def test_apply_without_yes_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "debug_note.txt")
            write(f)
            code = cleanup.main(["--root", tmp, "apply", "debug_note.txt"])
            self.assertEqual(code, 1)
            self.assertTrue(os.path.exists(f))

    # 4 backup + 7/8 rollback with hash verify + nested (Windows/POSIX) paths
    def test_apply_backup_then_rollback_restores_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = "sub/debug_x.txt"
            f = os.path.join(tmp, "sub", "debug_x.txt")
            write(f, "hello\n")
            before = cleanup.sha256_file(f)
            m = cleanup.apply(tmp, [rel], force=False)
            self.assertFalse(os.path.exists(f))  # moved to backup
            entry = m["entries"][0]
            self.assertEqual(entry["status"], "moved")
            self.assertEqual(entry["sha256"], before)
            res = cleanup.rollback(tmp, m["session_id"])
            self.assertEqual(res["restored"], 1)
            self.assertTrue(os.path.exists(f))
            self.assertEqual(cleanup.sha256_file(f), before)

    # 6 symlink refused
    def test_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "real.txt")
            write(target)
            link = os.path.join(tmp, "link.txt")
            try:
                os.symlink(target, link)
            except (OSError, NotImplementedError, AttributeError):
                self.skipTest("symlinks not permitted on this platform")
            entries = cleanup.plan(tmp, ["link.txt"])
            self.assertEqual(entries[0]["refused"], "is a symlink")

    # 6 path traversal / outside root refused
    def test_outside_root_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            inner = os.path.join(tmp, "proj")
            os.makedirs(inner)
            entries = cleanup.plan(inner, ["../escape.txt"])
            self.assertIn("path traversal", entries[0]["refused"])

    # 6 protected directory refused
    def test_protected_dir_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, ".git", "config"))
            entries = cleanup.plan(tmp, [".git/config"])
            self.assertIn("protected", entries[0]["refused"])

    # 9 isolated file never auto-deleted without evidence/--force
    def test_isolated_code_not_moved_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "orphan.py"), "def unused():\n    return 1\n")
            entries = cleanup.plan(tmp, ["orphan.py"])
            self.assertFalse(entries[0]["recommended"])
            self.assertEqual(entries[0]["confidence"], "low")
            m = cleanup.apply(tmp, ["orphan.py"], force=False)
            self.assertTrue(os.path.exists(os.path.join(tmp, "orphan.py")))  # not moved
            self.assertEqual([e for e in m["entries"] if e["status"] == "moved"], [])
            # with --force it moves
            m2 = cleanup.apply(tmp, ["orphan.py"], force=True)
            self.assertFalse(os.path.exists(os.path.join(tmp, "orphan.py")))
            self.assertEqual(m2["entries"][0]["status"], "moved")

    # 5 never overwrite a differing existing file on rollback
    def test_rollback_does_not_overwrite_user_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "debug_x.txt")
            write(f, "original\n")
            m = cleanup.apply(tmp, ["debug_x.txt"], force=False)
            write(f, "user wrote something new\n")  # user recreated differently
            res = cleanup.rollback(tmp, m["session_id"])
            self.assertEqual(res["restored"], 0)
            self.assertEqual(res["skipped"], 1)
            with open(f, encoding="utf-8") as fp:
                self.assertEqual(fp.read(), "user wrote something new\n")  # preserved

    # 7 interrupted cleanup recovery (manifest still in_progress)
    def test_rollback_recovers_interrupted_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "debug_x.txt")
            write(f, "data\n")
            m = cleanup.apply(tmp, ["debug_x.txt"], force=False)
            session = m["session_id"]
            mpath = os.path.join(tmp, cleanup.TRASH_DIR, session, "manifest.json")
            man = manifest_of(tmp, session)
            man["status"] = "in_progress"  # simulate interruption mid-run
            with open(mpath, "w", encoding="utf-8") as fp:
                json.dump(man, fp)
            res = cleanup.rollback(tmp, session)
            self.assertEqual(res["restored"], 1)
            self.assertTrue(os.path.exists(f))

    # 8 corrupt backup is detected, not restored
    def test_rollback_detects_corrupt_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "debug_x.txt")
            write(f, "data\n")
            m = cleanup.apply(tmp, ["debug_x.txt"], force=False)
            backup = os.path.join(tmp, m["entries"][0]["backup"].replace("/", os.sep))
            write(backup, "tampered\n")  # corrupt the backup
            res = cleanup.rollback(tmp, m["session_id"])
            self.assertEqual(res["restored"], 0)
            self.assertEqual(res["skipped"], 1)
            self.assertFalse(os.path.exists(f))  # not restored from corrupt backup

    def test_list_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "debug_x.txt"))
            cleanup.apply(tmp, ["debug_x.txt"], force=False)
            self.assertEqual(len(cleanup.list_sessions(tmp)), 1)


if __name__ == "__main__":
    unittest.main()
