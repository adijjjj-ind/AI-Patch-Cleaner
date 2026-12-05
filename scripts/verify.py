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
import uuid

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


def _valid_result(r: object) -> bool:
    return (isinstance(r, dict) and isinstance(r.get("passed"), bool)
            and isinstance(r.get("exit_code"), int))


def _valid_ts(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        time.strptime(value, "%Y-%m-%dT%H:%M:%S")
        return True
    except ValueError:
        return False


def classify_state(state: object) -> tuple[str, str]:
    """Strict, single source of truth for a verification verdict.

    Returns one of PASS / FAIL / PENDING / INVALID with a reason. PASS is only
    returned when the whole protocol is intact: valid schema/session/timestamps,
    well-formed baseline AND confirm results, the confirm command equal to the
    baseline command, the baseline FAILED and the confirm PASSED. A verdict is
    never inferred from two boolean fields alone.
    """
    if not isinstance(state, dict):
        return "INVALID", "verification state is not an object"
    if (state.get("schema") != 1 or not state.get("session_id")
            or not state.get("test")):
        return "INVALID", "missing/old schema, session id or test"
    if not _valid_ts(state.get("created")):
        return "INVALID", "missing or badly formatted created timestamp"
    base = state.get("baseline")
    if not _valid_result(base):
        return "INVALID", "malformed or missing baseline result"
    phase = state.get("phase")
    if phase not in ("baseline", "confirm"):
        return "INVALID", "missing or invalid phase"
    has_confirm = "confirm" in state
    if phase == "baseline":
        if has_confirm:
            return "INVALID", "inconsistent state: phase is baseline but confirm is present"
        if base.get("passed"):
            return "FAIL", "baseline passed; no bug was reproduced"
        return "PENDING", "baseline captured; fix not yet confirmed"
    # phase == "confirm"
    if not _valid_result(state.get("confirm")):
        return "INVALID", "malformed or missing confirm result"
    if not _valid_ts(state.get("confirmed")):
        return "INVALID", "missing or badly formatted confirm timestamp"
    if state.get("confirm_test") != state.get("test"):
        return "INVALID", "confirm command does not match the baseline command"
    if base.get("passed"):
        return "FAIL", "baseline never failed; cannot prove a regression fix"
    if state["confirm"].get("passed"):
        return "PASS", "repro test failed at baseline and passes after the fix"
    return "FAIL", "test still failing after the fix"


def cmd_baseline(args) -> int:
    r = run_test(args.test)
    _save({
        "schema": 1,
        "session_id": uuid.uuid4().hex,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "phase": "baseline",
        "test": args.test,
        "target": args.target,
        "baseline": r,
    })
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
    try:
        with open(STATE, encoding="utf-8") as fp:
            state = json.load(fp)
    except (json.JSONDecodeError, OSError):
        print(f"VERDICT: FAIL -- verification state {STATE} is missing or malformed. "
              "Re-run baseline.")
        return 1
    # Reject malformed / incomplete state (schema, session id, baseline result).
    base = state.get("baseline")
    if (state.get("schema") != 1 or not state.get("session_id")
            or not state.get("test") or not isinstance(base, dict)
            or "passed" not in base):
        print("VERDICT: FAIL -- verification state is incomplete or from an older format. "
              "Re-run baseline.")
        return 1
    # Integrity: confirm MUST use the exact command recorded at baseline, or the
    # proof is meaningless (an unrelated passing command could fake a PASS).
    if args.test != state["test"]:
        print("VERDICT: FAIL -- confirm command does not match the baseline command.\n"
              f"  baseline: {state['test']}\n  confirm : {args.test}\n"
              "Run confirm with the exact same repro test.")
        return 1
    if base.get("passed", True):
        print("VERDICT: FAIL -- baseline never failed; cannot prove a regression fix.")
        return 1
    r = run_test(args.test)
    state["phase"] = "confirm"
    state["confirmed"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    state["confirm_test"] = args.test
    state["confirm"] = r
    _save(state)
    if r["passed"]:
        print(f"VERDICT: PASS -- repro test now PASSES (was failing, exit "
              f"{base.get('exit_code')} -> {r['exit_code']}). Fix verified with evidence. "
              f"session {state['session_id']}.")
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
