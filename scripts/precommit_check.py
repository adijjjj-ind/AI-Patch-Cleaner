#!/usr/bin/env python3
"""Pre-commit guard for AI-Patch-Cleaner.

Runs the band-aid scanner on the changed/staged files only and blocks the commit
when a NEW band-aid risk (a patch that likely hides a bug) is found. Set the
environment variable APC_WARN=1 to warn instead of block.

Install it with: python scripts/install_hook.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repo_graph  # noqa: E402


def _staged_paths(root: str) -> list[str]:
    """Paths staged for commit (added/copied/modified/renamed; deletions excluded)."""
    res = subprocess.run(
        ["git", "-C", root, "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True, text=True,
    )
    return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]


def _staged_content(root: str, path: str) -> str | None:
    """Read a file's STAGED contents from the git index (`git show :path`),
    not the working tree -- so unstaged edits cannot hide a staged band-aid."""
    res = subprocess.run(
        ["git", "-C", root, "show", f":{path}"],
        capture_output=True, text=True, errors="ignore",
    )
    return res.stdout if res.returncode == 0 else None


def evaluate(root: str, warn: bool) -> tuple[int, list[str]]:
    """Return (exit_code, message_lines) by scanning the STAGED snapshot of root."""
    risks: list[dict] = []
    for path in _staged_paths(root):
        _, ext = os.path.splitext(path.lower())
        if ext not in repo_graph.CODE_EXTS:
            continue
        content = _staged_content(root, path)
        if content is None:
            continue
        _, file_risks = repo_graph.scan_file_text(path, content)
        risks.extend(file_risks)
    if not risks:
        return 0, []
    lines = ["AI-Patch-Cleaner: band-aid risk(s) in changed files "
             "(a patch that may HIDE a bug, not fix it):"]
    for r in risks:
        lines.append(f"  [{r['risk'].upper()}] {r['file']}:{r['line']} "
                     f"{r['kind']} -- {r['why']}")
    if warn:
        lines.append("APC_WARN=1 set -> warning only, commit allowed.")
        return 0, lines
    lines.append("Commit blocked. Fix the root cause, or set APC_WARN=1 to commit anyway.")
    return 1, lines


def main() -> int:
    res = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    root = res.stdout.strip() or "."
    code, lines = evaluate(root, warn=os.environ.get("APC_WARN") == "1")
    for ln in lines:
        print(ln)
    return code


if __name__ == "__main__":
    sys.exit(main())
