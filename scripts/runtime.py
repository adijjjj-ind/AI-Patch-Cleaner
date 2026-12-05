#!/usr/bin/env python3
"""Pragmatic runtime evidence for AI-Patch-Cleaner.

This module does NOT run or instrument your application. It ingests coverage
artifacts you opt in to (produced by your own test/run), normalises them to a
set of executed files, and uses that as POSITIVE evidence of use. It never runs
anything destructive and never writes to your source tree (only its own
.ai_cleaner_runtime.json state file).

Core safety rule: runtime evidence can only UPGRADE a file's status (to
"definitely_active"). A file that was NOT executed is never downgraded to dead --
"not executed" is not "unused". Rarely-run code, scheduled jobs, Laravel console
commands, event listeners, migrations and dynamically loaded modules are
recognised as "runtime_dependent" and are never recommended for deletion.

Supported opt-in evidence (auto-detected or passed explicitly):
  - coverage.py JSON report            (coverage json -o coverage.json)
  - Istanbul / nyc / c8 coverage-final (coverage/coverage-final.json)
  - Clover XML (PHPUnit/PCOV/Xdebug)   (clover.xml)
  - a plain newline-separated list of executed file paths

Stdlib only; Windows + POSIX.
"""
import argparse
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repo_graph  # noqa: E402

RUNTIME_STATE = ".ai_cleaner_runtime.json"

# Files whose use is driven by a framework/scheduler, not by static imports or a
# single test run. Never auto-delete these even without coverage.
_RUNTIME_DEP_RE = re.compile(
    r"(^|/)(app/Console/Commands/|app/Jobs/|app/Listeners/|app/Events/|"
    r"app/Observers/|app/Console/Kernel\.php|database/migrations/|database/seeders/|"
    r"database/factories/|routes/|bin/|tasks/|cron)",
    re.IGNORECASE,
)


def is_runtime_dependent(rel: str) -> bool:
    return bool(_RUNTIME_DEP_RE.search(rel))


def _rel(root: str, path: str) -> str | None:
    """Normalise a path from an artifact to a repo-relative path, or None if it
    is outside the project root."""
    if not path:
        return None
    p = path.replace("\\", "/")
    ap = p if os.path.isabs(p) else os.path.join(root, p)
    ap = os.path.abspath(ap)
    real_root = os.path.realpath(root)
    real = os.path.realpath(ap)
    if real != real_root and not real.startswith(real_root + os.sep):
        return None
    return os.path.relpath(ap, root).replace("\\", "/")


def parse_coverage_py(root: str, path: str) -> set[str]:
    out: set[str] = set()
    try:
        data = json.loads(open(path, encoding="utf-8").read())
    except (OSError, json.JSONDecodeError, ValueError):
        return out
    for fname, info in (data.get("files", {}) or {}).items():
        summary = info.get("summary", {}) if isinstance(info, dict) else {}
        executed = info.get("executed_lines") if isinstance(info, dict) else None
        if summary.get("covered_lines", 0) > 0 or (executed and len(executed) > 0):
            rel = _rel(root, fname)
            if rel:
                out.add(rel)
    return out


def parse_istanbul(root: str, path: str) -> set[str]:
    out: set[str] = set()
    try:
        data = json.loads(open(path, encoding="utf-8").read())
    except (OSError, json.JSONDecodeError, ValueError):
        return out
    for fname, info in (data or {}).items():
        counts = info.get("s", {}) if isinstance(info, dict) else {}
        if any(int(c) > 0 for c in counts.values()):
            rel = _rel(root, info.get("path", fname))
            if rel:
                out.add(rel)
    return out


def parse_clover(root: str, path: str) -> set[str]:
    out: set[str] = set()
    try:
        tree = ET.parse(path)
    except (OSError, ET.ParseError):
        return out
    for fe in tree.getroot().iter("file"):
        name = fe.get("name") or fe.get("path")
        metrics = fe.find("metrics")
        covered = 0
        if metrics is not None:
            covered = int(metrics.get("coveredstatements", 0) or 0) + \
                int(metrics.get("coveredelements", 0) or 0)
        if covered == 0:  # fall back to per-line counts
            covered = sum(1 for ln in fe.iter("line") if int(ln.get("count", 0) or 0) > 0)
        if covered > 0:
            rel = _rel(root, name)
            if rel:
                out.add(rel)
    return out


def parse_plain_list(root: str, path: str) -> set[str]:
    out: set[str] = set()
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    for ln in lines:
        rel = _rel(root, ln.strip())
        if rel:
            out.add(rel)
    return out


_AUTODETECT = [
    ("coverage_py", "coverage.json", parse_coverage_py),
    ("istanbul", os.path.join("coverage", "coverage-final.json"), parse_istanbul),
    ("clover", "clover.xml", parse_clover),
]


def ingest(root: str, coverage_py: str | None = None, istanbul: str | None = None,
           clover: str | None = None, executed_list: str | None = None) -> dict:
    root = os.path.abspath(root)
    executed: set[str] = set()
    sources: list[dict] = []

    def add(kind: str, path: str, parser) -> None:
        if path and os.path.exists(path):
            found = parser(root, path)
            executed.update(found)
            sources.append({"type": kind, "path": os.path.abspath(path),
                            "files": len(found),
                            "mtime": time.strftime("%Y-%m-%dT%H:%M:%S",
                                                   time.localtime(os.path.getmtime(path)))})

    if coverage_py:
        add("coverage_py", coverage_py, parse_coverage_py)
    if istanbul:
        add("istanbul", istanbul, parse_istanbul)
    if clover:
        add("clover", clover, parse_clover)
    if executed_list:
        add("plain_list", executed_list, parse_plain_list)
    if not (coverage_py or istanbul or clover or executed_list):
        for kind, rel, parser in _AUTODETECT:
            add(kind, os.path.join(root, rel), parser)

    state = {
        "schema": 1,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "environment": f"{sys.platform} python{sys.version_info.major}.{sys.version_info.minor}",
        "sources": sources,
        "executed": sorted(executed),
        "limitations": ("Evidence of execution only. Absence from this list is NOT "
                        "proof a file is unused -- rarely-run code, scheduled jobs, "
                        "console commands, listeners and dynamic loads may be missing."),
    }
    with open(os.path.join(root, RUNTIME_STATE), "w", encoding="utf-8") as fp:
        json.dump(state, fp, indent=2)
    return state


def load_executed(root: str) -> set[str]:
    try:
        with open(os.path.join(root, RUNTIME_STATE), encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, json.JSONDecodeError):
        return set()
    if data.get("schema") != 1:
        return set()
    return set(data.get("executed", []))


def classify(root: str, scan: dict | None = None, confirmed: set | None = None,
             probable: set | None = None, executed: set | None = None) -> dict:
    """Combine static graph + runtime evidence into per-file classification for
    cleanup-relevant files. Never returns a 'dead' verdict.

    Callers that already have a scan / dependency graph (e.g. the report) may pass
    them in to avoid recomputing -- results are identical, just not re-scanned."""
    root = os.path.abspath(root)
    if scan is None:
        scan = repo_graph.scan_repo(root, diff_only=False)
    if confirmed is None or probable is None:
        import depgraph
        g = depgraph.analyze(root)
        if confirmed is None:
            confirmed = {e["to"] for e in g["edges"]
                         if e["to"] and e["confidence"] == "confirmed"}
        if probable is None:
            probable = {e["to"] for e in g["edges"]
                        if e["to"] and e["confidence"] in ("confirmed", "probable")}
    if executed is None:
        executed = load_executed(root)
    candidates = set(scan.get("isolated_code_files", [])) | set(scan.get("stray_files", [])) \
        | executed
    out: dict[str, dict] = {}
    for rel in sorted(candidates):
        if rel in executed:
            cls, why = "definitely_active", "executed at runtime"
        elif rel in confirmed:
            cls, why = "definitely_active", "confirmed static reference"
        elif is_runtime_dependent(rel):
            cls, why = "runtime_dependent", ("framework/scheduler-driven "
                                             "(command/job/listener/migration/route)")
        elif rel in probable:
            cls, why = "probably_used", "probable static reference"
        else:
            cls, why = "no_evidence", ("no static or runtime evidence of use -- "
                                       "investigate; NOT proven dead")
        out[rel] = {"classification": cls, "why": why}
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Ingest opt-in runtime coverage evidence.")
    p.add_argument("--root", default=".")
    p.add_argument("--coverage-py")
    p.add_argument("--istanbul")
    p.add_argument("--clover")
    p.add_argument("--list", dest="executed_list")
    p.add_argument("--classify", action="store_true",
                   help="Print per-file classification instead of ingesting.")
    args = p.parse_args(argv)
    if args.classify:
        print(json.dumps(classify(args.root), indent=2))
        return 0
    state = ingest(args.root, args.coverage_py, args.istanbul, args.clover, args.executed_list)
    print(f"Runtime evidence: {len(state['executed'])} executed file(s) from "
          f"{len(state['sources'])} source(s). State: {RUNTIME_STATE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
