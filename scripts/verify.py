#!/usr/bin/env python3
"""Regression-proof runner for AI-Patch-Cleaner.

Evidence over claims. A fix is only "done" when a test reproduced the bug by
FAILING before the fix, then PASSES after it. Two phases enforce that:

  python verify.py baseline --test "<cmd>" [--target "<name>"]
      Run the repro test; it MUST fail (exit != 0). State saved to
      .ai_cleaner_verify.json. If it passes, no bug was reproduced -> FAIL.

  python verify.py confirm --test "<cmd>"
      Run the same test after the fix; it MUST now pass, with the recorded
      baseline having failed. Emits VERDICT: PASS / FAIL -- <reason>.

Stdlib only; works on Windows (shell=True) and POSIX. Non-destructive: it only
runs the test command you pass and writes one JSON state file.
"""
import argparse
import json
import os
import subprocess
import sys
import time

STATE = ".ai_cleaner_verify.json"


def run_test(cmd: str) -> dict:
    t0 = time.time()
    res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return {
        "cmd": cmd,
        "exit_code": res.returncode,
        "passed": res.returncode == 0,
        "duration_s": round(time.time() - t0, 2),
        "tail": (res.stdout + res.stderr)[-2000:],
    }


def _save(state: dict) -> None:
    with open(STATE, "w", encoding="utf-8") as fp:
        json.dump(state, fp, indent=2)


def cmd_baseline(args) -> int:
    r = run_test(args.test)
    _save({"phase": "baseline", "test": args.test, "target": args.target, "baseline": r})
    if r["passed"]:
        print("VERDICT: FAIL -- baseline test PASSED; no bug reproduced. "
              "Write a test that fails first, then re-run baseline.")
        return 1
    print(f"Baseline captured: repro test FAILS as expected (exit {r['exit_code']}). "
          "Apply the root-cause fix, then run: verify.py confirm --test \"<same cmd>\"")
    return 0


def cmd_confirm(args) -> int:
    if not os.path.exists(STATE):
        print("VERDICT: FAIL -- no baseline found. Run verify.py baseline first.")
        return 1
    with open(STATE, encoding="utf-8") as fp:
        state = json.load(fp)
    base = state.get("baseline", {})
    r = run_test(args.test)
    state["phase"] = "confirm"
    state["confirm"] = r
    _save(state)
    if base.get("passed", True):
        print("VERDICT: FAIL -- baseline never failed; cannot prove a regression fix.")
        return 1
    if r["passed"]:
        print(f"VERDICT: PASS -- repro test now PASSES (was failing, exit "
              f"{base.get('exit_code')} -> {r['exit_code']}). Fix verified with evidence.")
        return 0
    print(f"VERDICT: FAIL -- test still failing after fix (exit {r['exit_code']}). "
          "Bug not fixed; trace the root cause.")
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Regression-proof runner (fail-first, then pass).")
    sub = p.add_subparsers(dest="phase", required=True)
    b = sub.add_parser("baseline", help="Run repro test; must fail before the fix.")
    b.add_argument("--test", required=True, help="Shell command that runs the repro test.")
    b.add_argument("--target", default="", help="Optional label for the failing test/case.")
    b.set_defaults(func=cmd_baseline)
    c = sub.add_parser("confirm", help="Run the same test after the fix; must pass.")
    c.add_argument("--test", required=True, help="Shell command that runs the repro test.")
    c.set_defaults(func=cmd_confirm)
    return p


if __name__ == "__main__":
    args = build_parser().parse_args()
    sys.exit(args.func(args))
