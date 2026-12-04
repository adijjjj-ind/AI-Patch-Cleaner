# Token Budget & Suspect-Reading Protocol

Prevent context bloat and token waste while guaranteeing no mid-file or end-of-file bugs are missed.

## Tier 0 — Zero-Read Repo Triage (<500 tokens)
Do **not** open or read source files during initial discovery. Use deterministic tools first:
1. If `graphify-out/graph.json` exists:
   - `graphify query "<topic>"`
   - `graphify path "<A>" "<B>"`
2. Stack-specific dead-code scanners:
   - **JS/TS:** `npx knip --reporter compact`
   - **Python:** `vulture . --min-confidence 80` or `ruff check --select F401,F841 .`
3. Universal pattern grep (`rg -n`, filenames + line numbers only):
   - Patches/hacks: `rg -n "TODO|FIXME|HACK|workaround|temp|patch|catch\s*\(\s*\)\s*\{\s*\}" src/`
   - Stray files: `git status --short` and filename globs (`*test*`, `*debug*`, `*.bak`, `*_old*`, `*_v2*`).

## Tier 1 — Full-Read on Suspect Files Only
Once Tier 0 narrows the scope to **1–3 suspect files** (the file containing a patch/bug and its upstream caller):
- **Read each suspect file completely** (in 200–400 line chunks if large).
- **Why:** Bugs frequently sit in the middle or at the end of a file (cleanup hooks, return serialization, late error handlers). Reading only ±25 lines around a patch causes repeat failures and new patches.
- **Never** read the remaining 95% of unrelated repository files.

## Tier 2 — Subagent Offload (>10 Suspect Files)
If Tier 0 flags more than 10 files:
- Delegate to a lightweight read-only subagent (`flash` / `research`) with the exact list of flagged files.
- Require a compact structured table back: `| File | Line | Type (Patch/Dead/UnusedTest) | Upstream Target | Confidence |`.
- Main agent only reads the confirmed root-cause targets in full.
