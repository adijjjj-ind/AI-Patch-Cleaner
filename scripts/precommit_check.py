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


def evaluate(root: str, warn: bool) -> tuple[int, list[str]]:
    """Return (exit_code, message_lines) for the repo at root."""
    report = repo_graph.scan_repo(root, diff_only=True)
    risks = report.get("band_aid_risks", [])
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
