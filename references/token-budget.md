# Token Budget & Suspect-Reading Protocol

Avoid wasting tokens on unrelated files while **never** cutting corners on the files that actually matter for finding and fixing the bug.

## Tier 0 — Zero-Read Repo Triage
Use deterministic tools first so you do not read 95% of unrelated files:
1. If `graphify-out/graph.json` exists:
   - `graphify query "<topic>"`
   - `graphify path "<A>" "<B>"`
2. Stack-specific dead-code scanners:
   - **JS/TS:** `npx knip --reporter compact`
   - **Python:** `vulture . --min-confidence 80` or `ruff check --select F401,F841 .`
3. Universal pattern grep (`rg -n` or Python `re` scan, filenames + line numbers only):
   - Patches/hacks: `TODO|FIXME|HACK|workaround|temp|patch|catch\s*\([^)]*\)\s*\{\s*\}`
   - Stray files: `git status --short` and filename globs (`*test*`, `*debug*`, `*.bak`, `*_old*`, `*_v2*`).

## Tier 1 — Full-Read on Suspect Files (Spend Tokens Where Needed)
Once Tier 0 narrows the scope to suspect/patch files and their upstream callers:
- **Read each suspect file completely** (in 200–400 line chunks if large).
- **Never skimp on tokens here:** Bugs frequently sit in the middle or at the end of a file, or in an upstream caller. Spend whatever tokens are required to understand the full flow and fix the true root cause.

## Tier 2 — Subagent Offload (>10 Suspect Files)
If Tier 0 flags more than 10 files:
- Delegate initial classification to a read-only `research` subagent returning a structured table: `| File | Line | Type (Patch/Dead/UnusedTest) | Upstream Target | Confidence |`.
- Main agent then reads the confirmed root-cause targets in full.
