#!/usr/bin/env python3
"""Evidence-based HTML report for AI-Patch-Cleaner.

Renders one self-contained HTML file (inline CSS, no external requests) covering:
  - band-aid risks and generic patches, with file:line, kind, confidence and the
    reason/evidence for each;
  - stray and isolated files (isolated shown as low-confidence, not "dead");
  - the regression-proof verification VERDICT (from .ai_cleaner_verify.json);
  - cleanup actions and rollback status (from a backup session manifest).

Security: every value taken from the repository is treated as untrusted. All such
text is secret-redacted first, then HTML-escaped, before it reaches the page --
so a file path or code snippet can never inject markup or leak a credential.

Stdlib only; Windows + POSIX.

Usage:
  python report.py --root . --out ai_patch_report.html [--session <id>|--latest]
"""
import argparse
import html
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repo_graph  # noqa: E402
import verify  # noqa: E402

try:
    import depgraph  # noqa: E402
except Exception:  # pragma: no cover
    depgraph = None

try:
    import runtime  # noqa: E402
except Exception:  # pragma: no cover
    runtime = None

try:
    import cleanup  # noqa: E402
except Exception:  # pragma: no cover - cleanup is optional for reporting
    cleanup = None

# Secret redaction, applied BEFORE escaping. Keep the key, mask the value.
_SECRET_KEY = (r"api[_-]?key|secret(?:[_-]?key)?|token|password|passwd|pwd|"
               r"access[_-]?key|client[_-]?secret|credential|auth")
# Quoted value: the whole string literal, including spaces and escaped quotes,
# across lines for backticks. The closing quote bounds it, so a following
# assignment is never consumed. (g1=key+sep, g2=quote, g3=value)
_ASSIGN_QUOTED_RE = re.compile(
    rf"(?i)(\b(?:{_SECRET_KEY})\b\s*[:=]>?\s*)(['\"`])((?:\\.|(?!\2).)*)\2",
    re.DOTALL,
)
# Unquoted value: a bare token of 6+ non-space chars after the key.
_ASSIGN_UNQUOTED_RE = re.compile(
    rf"(?i)(\b(?:{_SECRET_KEY})\b\s*[:=]>?\s*)([^\s'\"`][^\s]{{5,}})"
)
_WHOLE_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),                       # AWS access key id
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"),       # bearer token
    re.compile(r"-----BEGIN[^-]+PRIVATE KEY-----[\s\S]*?-----END[^-]+PRIVATE KEY-----"),  # key block
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),  # email
    re.compile(r"(?i)\bgh[pousr]_[A-Za-z0-9]{20,}\b"),     # GitHub token
]
_REDACTED = "[REDACTED]"


def redact(text: str) -> str:
    text = _ASSIGN_QUOTED_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{_REDACTED}{m.group(2)}", text)
    text = _ASSIGN_UNQUOTED_RE.sub(lambda m: f"{m.group(1)}{_REDACTED}", text)
    for pat in _WHOLE_PATTERNS:
        text = pat.sub(_REDACTED, text)
    return text


def safe(text: object) -> str:
    """Redact secrets, then HTML-escape. Use for ALL repository-derived text."""
    return html.escape(redact(str(text)), quote=True)


def _load_json(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, json.JSONDecodeError):
        return None


def gather(root: str, session: str | None, want_latest: bool) -> dict:
    root = os.path.abspath(root)
    scan = repo_graph.scan_repo(root, diff_only=False)
    verify = _load_json(os.path.join(root, ".ai_cleaner_verify.json"))
    manifest = None
    warning = None
    if cleanup is not None:
        sessions = cleanup.list_sessions(root)
        chosen = (sessions[-1] if want_latest and sessions else session)
        if chosen and chosen not in sessions:
            warning = f"requested cleanup session '{chosen}' was not found"
        elif chosen:
            mpath = os.path.join(root, cleanup.TRASH_DIR, chosen, "manifest.json")
            manifest = _load_json(mpath)
            if manifest is None:
                warning = f"manifest for session '{chosen}' is missing or corrupt"
    dep = None
    if depgraph is not None:
        try:
            dep = depgraph.analyze(root)
        except Exception:
            dep = None
    rt = None
    if runtime is not None:
        try:
            executed = runtime.load_executed(root)
            # Reuse the scan and dependency graph already computed above instead of
            # re-running them inside classify() (identical, deterministic results).
            confirmed = probable = None
            if dep is not None:
                confirmed = {e["to"] for e in dep["edges"]
                             if e["to"] and e["confidence"] == "confirmed"}
                probable = {e["to"] for e in dep["edges"]
                            if e["to"] and e["confidence"] in ("confirmed", "probable")}
            counts: dict[str, int] = {}
            for info in runtime.classify(root, scan=scan, confirmed=confirmed,
                                         probable=probable, executed=executed).values():
                c = info["classification"]
                counts[c] = counts.get(c, 0) + 1
            rt = {"executed": sorted(executed), "counts": counts}
        except Exception:
            rt = None
    return {"root": root, "scan": scan, "verify": verify, "manifest": manifest,
            "manifest_warning": warning, "depgraph": dep, "runtime": rt}


def _verdict(verify_state: dict | None) -> tuple[str, str]:
    # Single source of truth: the same strict validator verify.py uses. The
    # report can therefore never show PASS for malformed/tampered/inconsistent
    # state or a mismatched confirm command.
    if verify_state is None:
        return "N/A", "no verification run recorded"
    return verify.classify_state(verify_state)


def _rows(items: list[dict], cols: list[tuple[str, str]]) -> str:
    out = []
    for it in items:
        tds = "".join(f"<td>{safe(it.get(key, ''))}</td>" for _, key in cols)
        out.append(f"<tr>{tds}</tr>")
    return "\n".join(out)


def _dep_html(dep: dict | None) -> str:
    if not dep:
        return "<p class='muted'>Dependency graph unavailable.</p>"
    edges = dep.get("edges", [])
    unresolved = dep.get("unresolved", [])
    npm = dep.get("npm", {})
    cycle = dep.get("cycle", [])
    rows = _rows(edges[:200], [("From", "from"), ("Line", "line"), ("To", "to"),
                               ("Ref", "ref"), ("Kind", "kind"), ("Confidence", "confidence")])
    unused = ", ".join(safe(u) for u in npm.get("unused_dependencies", [])) or "none"
    cycle_html = (f"<p class='verdict warn'>Dependency cycle: "
                  f"{' &rarr; '.join(safe(c) for c in cycle)}</p>" if cycle else "")
    extra = ""
    if len(edges) > 200:
        extra = f"<p class='muted'>Showing 200 of {len(edges)} edges.</p>"
    return (
        f"{cycle_html}"
        f"<p>{len(edges)} resolved edges, {len(unresolved)} unresolved references. "
        f"Declared npm deps never imported: {unused}.</p>"
        "<table><thead><tr><th>From</th><th>Line</th><th>To</th><th>Ref</th><th>Kind</th>"
        f"<th>Confidence</th></tr></thead><tbody>"
        f"{rows or '<tr><td colspan=6 class=muted>No edges.</td></tr>'}</tbody></table>{extra}"
    )


def _runtime_html(rt: dict | None) -> str:
    if not rt:
        return ("<p class='muted'>No runtime evidence ingested. Run "
                "<code>runtime.py</code> with opt-in coverage to add it.</p>")
    counts = rt.get("counts", {})
    summary = ", ".join(f"{safe(k)}={v}" for k, v in sorted(counts.items())) or "none"
    executed = rt.get("executed", [])
    items = "\n".join(f"<li>{safe(x)}</li>" for x in executed[:200])
    more = f"<p class='muted'>Showing 200 of {len(executed)}.</p>" if len(executed) > 200 else ""
    return (f"<p>{len(executed)} executed file(s). Classification: {summary}.</p>"
            f"<ul>{items or '<li class=muted>None executed.</li>'}</ul>{more}")


def build_html(data: dict) -> str:
    scan = data["scan"]
    verify = data["verify"]
    manifest = data["manifest"]
    verdict, why = _verdict(verify)
    vclass = {"PASS": "ok", "FAIL": "bad", "INVALID": "bad",
              "PENDING": "warn", "N/A": "muted"}.get(verdict, "bad")

    risks = scan.get("band_aid_risks", [])
    patches = scan.get("patches", [])
    stray = scan.get("stray_files", [])
    isolated = scan.get("isolated_code_files", [])

    risk_rows = _rows(risks, [("File", "file"), ("Line", "line"), ("Kind", "kind"),
                              ("Risk", "risk"), ("Why (evidence)", "why"), ("Snippet", "snippet")])
    patch_rows = _rows(patches, [("File", "file"), ("Line", "line"),
                                 ("Kind", "kind"), ("Snippet", "snippet")])
    stray_rows = "\n".join(f"<li>{safe(s)}</li>" for s in stray)
    iso_rows = "\n".join(f"<li>{safe(s)}</li>" for s in isolated)

    warning = data.get("manifest_warning")
    cleanup_html = "<p class='muted'>No cleanup session selected.</p>"
    if warning:
        cleanup_html = f"<p class='verdict warn'>Warning: {safe(warning)}</p>"
    if manifest:
        c_rows = _rows(manifest.get("entries", []),
                       [("Original", "orig"), ("Backup", "backup"),
                        ("Status", "status"), ("Note", "note")])
        counts: dict[str, int] = {}
        for e in manifest.get("entries", []):
            counts[e.get("status", "?")] = counts.get(e.get("status", "?"), 0) + 1
        summary = ", ".join(f"{safe(k)}={v}" for k, v in counts.items())
        cleanup_html = (
            f"<p>Session <code>{safe(manifest.get('session_id'))}</code> "
            f"(status: {safe(manifest.get('status'))}). Rollback/cleanup counts: {summary}</p>"
            "<table><thead><tr><th>Original</th><th>Backup</th><th>Status</th>"
            f"<th>Note</th></tr></thead><tbody>{c_rows}</tbody></table>"
        )

    generated = time.strftime("%Y-%m-%dT%H:%M:%S")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>AI-Patch-Cleaner Evidence Report</title>
<style>
 body{{font:14px/1.5 system-ui,Segoe UI,Arial,sans-serif;margin:2rem;color:#1b1b1b;background:#fafafa}}
 h1{{font-size:1.5rem}} h2{{font-size:1.1rem;margin-top:2rem;border-bottom:1px solid #ddd;padding-bottom:.3rem}}
 table{{border-collapse:collapse;width:100%;margin:.5rem 0;background:#fff}}
 th,td{{border:1px solid #e0e0e0;padding:.4rem .6rem;text-align:left;vertical-align:top}}
 th{{background:#f0f0f0}} code{{background:#f0f0f0;padding:.1rem .3rem;border-radius:3px}}
 .verdict{{display:inline-block;padding:.3rem .8rem;border-radius:4px;font-weight:700}}
 .ok{{background:#1f7a1f;color:#fff}} .bad{{background:#b00020;color:#fff}}
 .warn{{background:#b8860b;color:#fff}} .muted{{color:#777}}
 .tiles{{display:flex;gap:1rem;flex-wrap:wrap;margin:1rem 0}}
 .tile{{background:#fff;border:1px solid #e0e0e0;border-radius:6px;padding:.8rem 1.2rem;min-width:7rem}}
 .tile b{{display:block;font-size:1.6rem}}
</style></head><body>
<h1>AI-Patch-Cleaner — Evidence Report</h1>
<p class="muted">Repository: <code>{safe(data['root'])}</code> · generated {safe(generated)}</p>

<h2>Verification</h2>
<p>Regression-proof verdict: <span class="verdict {vclass}">{safe(verdict)}</span>
 &nbsp;<span class="muted">{safe(why)}</span></p>

<div class="tiles">
 <div class="tile"><b>{len(risks)}</b>band-aid risks</div>
 <div class="tile"><b>{len(patches)}</b>generic patches</div>
 <div class="tile"><b>{len(stray)}</b>stray files</div>
 <div class="tile"><b>{len(isolated)}</b>isolated files</div>
</div>

  <details class="risk-table">
    <summary class="risk-toggle">Band-aid risks</summary>
  <table><thead><tr><th>File</th><th>Line</th><th>Kind</th><th>Risk</th><th>Why (evidence)</th><th>Snippet</th></tr></thead><tbody><h2>Band-aid risks (patches that may hide a bug)</h2>
<table><thead><tr><th>File</th><th>Line</th><th>Kind</th><th>Risk</th>
<th>Why (evidence)</th><th>Snippet</th></tr></thead>
<tbody>{risk_rows or '<tr><td colspan="6" class="muted">None found.</td></tr>'}</tbody></table>

  <details class="patches-table">
    <summary class="patches-toggle">Generic patches</summary>
  <table><thead><tr><th>File</th><th>Line</th><th>Kind</th><th>Snippet</th></tr></thead><tbody><h2>Generic patches &amp; slop</h2>
<table><thead><tr><th>File</th><th>Line</th><th>Kind</th><th>Snippet</th></tr></thead>
<tbody>{patch_rows or '<tr><td colspan="4" class="muted">None found.</td></tr>'}</tbody></table>

<h2>Stray / temp files</h2>
<details class="stray-files">
  <summary class="stray-toggle">Stray / temp files</summary>
<ul>{stray_rows or '<li class="muted">None.</li>'}</ul>

  <details class="isolated-files">
    <summary class="isolated-toggle">Isolated files</summary>
<ul><h2>Isolated files <span class="muted">(low confidence — stem-match heuristic, NOT proven dead)</span></h2>
<ul>{iso_rows or '<li class="muted">None.</li>'}</ul>

<h2>Dependency graph <span class="muted">(confidence: confirmed / probable / uncertain)</span></h2>
{_dep_html(data.get('depgraph'))}

<h2>Runtime evidence <span class="muted">(opt-in coverage; absence is NOT proof of death)</span></h2>
{_runtime_html(data.get('runtime'))}

<h2>Cleanup &amp; rollback</h2>
{cleanup_html}

<p class="muted">Findings are investigation triggers, not automatic bug verdicts.
Repository content is secret-redacted and HTML-escaped.
&gt; Audited with AI-Patch-Cleaner by Aditya</p>
</body></html>
"""


def generate(root: str, out: str, session: str | None = None, want_latest: bool = False) -> str:
    data = gather(root, session, want_latest)
    html_text = build_html(data)
    with open(out, "w", encoding="utf-8") as fp:
        fp.write(html_text)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate an evidence-based HTML report.")
    p.add_argument("--root", default=".")
    p.add_argument("--out", default="ai_patch_report.html")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--session")
    g.add_argument("--latest", action="store_true")
    args = p.parse_args(argv)
    out = generate(args.root, args.out, session=args.session, want_latest=args.latest)
    print(f"Report written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
