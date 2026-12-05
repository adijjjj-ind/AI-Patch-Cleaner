#!/usr/bin/env python3
"""Safe cleanup + rollback for AI-Patch-Cleaner.

Safety model (all non-negotiable):
- Dry-run is the DEFAULT. `plan` never touches disk. `apply` refuses without --yes.
- Nothing is hard-deleted. Files are MOVED into a timestamped backup
  (_ai_cleaner_trash/<session>/files/...) with a sha256 manifest -> fully reversible.
- Every target is validated: symlinks, path traversal, protected directories and
  anything outside the project root are refused.
- Rollback verifies the backup's sha256, restores, then verifies the restored
  file's sha256 against the manifest. It never overwrites a differing existing
  file (your newer changes are preserved).
- The manifest is flushed after every move, so an interrupted cleanup or an
  interrupted rollback can be resumed safely.

Usage:
  python cleanup.py plan   <path> [<path> ...]        # dry-run (default), shows evidence
  python cleanup.py apply  <path> [<path> ...] --yes  # move to backup (explicit approval)
  python cleanup.py rollback [--session <id>|--latest]
  python cleanup.py list

Stdlib only; Windows + POSIX.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repo_graph  # noqa: E402

TRASH_DIR = "_ai_cleaner_trash"
PROTECTED = repo_graph.SKIP_DIRS | {".git"}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_safe(root: str, target: str) -> tuple[str, str, str | None]:
    """Return (abspath, rel, refusal). refusal is None when the path is safe to move."""
    root = os.path.abspath(root)
    ap = target if os.path.isabs(target) else os.path.join(root, target)
    ap = os.path.abspath(ap)
    # Reject symlinks outright (a link could point outside the project).
    if os.path.islink(ap):
        return ap, target, "is a symlink"
    real_root = os.path.realpath(root)
    real = os.path.realpath(ap)
    if real != real_root and not real.startswith(real_root + os.sep):
        return ap, target, "resolves outside the project root (path traversal)"
    rel = os.path.relpath(ap, root).replace("\\", "/")
    parts = set(rel.split("/"))
    if parts & PROTECTED:
        return ap, rel, "inside a protected directory"
    if not os.path.exists(ap):
        return ap, rel, "does not exist"
    if not os.path.isfile(ap):
        return ap, rel, "is not a regular file"
    return ap, rel, None


def _evidence(root: str, scan: dict) -> dict:
    stray = set(scan.get("stray_files", []))
    isolated = set(scan.get("isolated_code_files", []))
    return {"stray": stray, "isolated": isolated}


def classify(rel: str, ev: dict) -> tuple[str, bool, str]:
    """Return (confidence, recommended, reason)."""
    _, ext = os.path.splitext(rel.lower())
    is_code = ext in repo_graph.CODE_EXTS
    if rel in ev["stray"]:
        return "medium", True, "matches stray/temp-file pattern (test_/debug/.bak/_v2 ...)"
    if rel in ev["isolated"]:
        # Requirement: never call an isolated file 'definitely dead'.
        return "low", False, ("no static references found (stem-match heuristic) -- "
                              "NOT proven dead; verify before deleting (use --force)")
    if is_code:
        return "low", False, "appears referenced or unanalyzed code -- not recommended (use --force)"
    return "unknown", True, "non-code file selected explicitly"


def plan(root: str, targets: list[str]) -> list[dict]:
    scan = repo_graph.scan_repo(root, diff_only=False)
    ev = _evidence(root, scan)
    entries: list[dict] = []
    for t in targets:
        ap, rel, refusal = resolve_safe(root, t)
        if refusal:
            entries.append({"target": t, "rel": rel, "refused": refusal, "recommended": False})
            continue
        conf, rec, reason = classify(rel, ev)
        entries.append({
            "target": t, "rel": rel, "abspath": ap, "refused": None,
            "confidence": conf, "recommended": rec, "reason": reason,
            "size": os.path.getsize(ap),
        })
    return entries


def print_plan(entries: list[dict]) -> None:
    print("CLEANUP PLAN (dry-run -- nothing has been moved):")
    for e in entries:
        if e["refused"]:
            print(f"  [REFUSED] {e['rel']} -- {e['refused']}")
        else:
            flag = "OK" if e["recommended"] else "NEEDS --force"
            print(f"  [{e['confidence'].upper():7}] [{flag}] {e['rel']} "
                  f"({e['size']} B) -- {e['reason']}")
    movable = [e for e in entries if not e["refused"]]
    print(f"Totals: {len(movable)} movable, "
          f"{sum(1 for e in entries if e['refused'])} refused. "
          "Run `apply ... --yes` to move the OK ones to backup.")


def _session_dir(root: str, session: str) -> str:
    return os.path.join(root, TRASH_DIR, session)


def apply(root: str, targets: list[str], force: bool) -> dict:
    root = os.path.abspath(root)
    entries = plan(root, targets)
    to_move = [e for e in entries if not e["refused"] and (e["recommended"] or force)]
    session = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    sdir = _session_dir(root, session)
    files_dir = os.path.join(sdir, "files")
    os.makedirs(files_dir, exist_ok=True)
    manifest = {
        "schema": 1, "session_id": session, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "root": root, "status": "in_progress", "entries": [],
    }
    mpath = os.path.join(sdir, "manifest.json")

    def flush():
        with open(mpath, "w", encoding="utf-8") as fp:
            json.dump(manifest, fp, indent=2)

    flush()
    for e in to_move:
        src = e["abspath"]
        digest = sha256_file(src)
        backup = os.path.join(files_dir, e["rel"].replace("/", os.sep))
        if os.path.exists(backup):
            manifest["entries"].append({"orig": e["rel"], "status": "skipped",
                                        "note": "backup path already exists"})
            flush()
            continue
        os.makedirs(os.path.dirname(backup) or files_dir, exist_ok=True)
        shutil.move(src, backup)
        manifest["entries"].append({
            "orig": e["rel"], "backup": os.path.relpath(backup, root).replace("\\", "/"),
            "sha256": digest, "size": e["size"], "status": "moved",
        })
        flush()  # per-entry flush -> interruption-safe
    manifest["status"] = "complete"
    flush()
    moved = sum(1 for x in manifest["entries"] if x["status"] == "moved")
    print(f"Moved {moved} file(s) to backup session {session}.")
    print(f"Undo: python cleanup.py rollback --session {session}")
    return manifest


def _load_manifest(root: str, session: str) -> dict:
    with open(os.path.join(_session_dir(root, session), "manifest.json"), encoding="utf-8") as fp:
        return json.load(fp)


def list_sessions(root: str) -> list[str]:
    base = os.path.join(root, TRASH_DIR)
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base)
                  if os.path.isfile(os.path.join(base, d, "manifest.json")))


def rollback(root: str, session: str | None) -> dict:
    root = os.path.abspath(root)
    sessions = list_sessions(root)
    if not sessions:
        print("No backup sessions found.")
        return {"restored": 0, "skipped": 0}
    session = session or sessions[-1]
    if session not in sessions:
        print(f"Session {session} not found. Available: {', '.join(sessions)}")
        return {"restored": 0, "skipped": 0}
    manifest = _load_manifest(root, session)
    mpath = os.path.join(_session_dir(root, session), "manifest.json")
    restored = skipped = 0
    for e in manifest["entries"]:
        if e.get("status") != "moved":
            continue
        backup = os.path.join(root, e["backup"].replace("/", os.sep))
        dest = os.path.join(root, e["orig"].replace("/", os.sep))
        if not os.path.exists(backup):
            e["status"] = "rollback_missing_backup"
            skipped += 1
            continue
        if sha256_file(backup) != e["sha256"]:
            e["status"] = "rollback_backup_corrupt"
            skipped += 1
            continue
        if os.path.exists(dest):
            # Never discard the user's newer file.
            if sha256_file(dest) == e["sha256"]:
                e["status"] = "restored"  # already identical
                restored += 1
            else:
                e["status"] = "rollback_skipped_dest_exists"
                skipped += 1
                print(f"  SKIP {e['orig']} -- a differing file already exists; not overwriting.")
            continue
        os.makedirs(os.path.dirname(dest) or root, exist_ok=True)
        shutil.move(backup, dest)
        if sha256_file(dest) != e["sha256"]:
            e["status"] = "rollback_verify_failed"
            skipped += 1
            print(f"  FAIL {e['orig']} -- restored hash mismatch.")
            continue
        e["status"] = "restored"
        restored += 1
        with open(mpath, "w", encoding="utf-8") as fp:  # flush per entry
            json.dump(manifest, fp, indent=2)
    with open(mpath, "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, indent=2)
    print(f"Rollback {session}: {restored} restored, {skipped} skipped.")
    return {"restored": restored, "skipped": skipped, "session": session}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Safe cleanup + rollback (dry-run by default).")
    p.add_argument("--root", default=".", help="Project root (default: cwd).")
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan", help="Dry-run: show what would be moved, with evidence.")
    pl.add_argument("targets", nargs="+")
    ap = sub.add_parser("apply", help="Move targets to backup (requires --yes).")
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--yes", action="store_true", help="Explicit approval to move files.")
    ap.add_argument("--force", action="store_true", help="Include low-confidence/not-recommended targets.")
    rb = sub.add_parser("rollback", help="Restore a backup session.")
    g = rb.add_mutually_exclusive_group()
    g.add_argument("--session")
    g.add_argument("--latest", action="store_true")
    sub.add_parser("list", help="List backup sessions.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.root
    if args.cmd == "plan":
        print_plan(plan(root, args.targets))
        return 0
    if args.cmd == "apply":
        if not args.yes:
            print("Refusing to move files without --yes. Dry-run plan:")
            print_plan(plan(root, args.targets))
            return 1
        apply(root, args.targets, force=args.force)
        return 0
    if args.cmd == "rollback":
        rollback(root, None if args.latest else args.session)
        return 0
    if args.cmd == "list":
        sessions = list_sessions(root)
        print("Backup sessions:" if sessions else "No backup sessions.")
        for s in sessions:
            print(f"  {s}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
