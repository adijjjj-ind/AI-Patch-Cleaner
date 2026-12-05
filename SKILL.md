---
name: ai-patch-cleaner
description: >
  Self-contained debugging and AI slop cleanup skill to prevent band-aid patches during
  live coding, fix bugs at their upstream root cause, and safely prune unused test files
  and dead code. Includes a built-in zero-dependency graph/patch scanner, condition gate,
  undo safety, and before/after scorecards (optionally uses graphify/gsd-debug/REA).
license: Apache-2.0
metadata:
  author: Aditya
  version: 1.0.0-rc1
---

# AI Patch Cleaner (`ai-patch-cleaner`)

**Core Principle:** Never paper over a bug with a downstream patch or leave stray test files behind. Trace upstream, fix the root cause once, keep a 1-click undo safety net, and verify with proof.

---

## 1. Step 0 — User Condition Gate & Auto-Mode

First check **why** and **in what condition** the user invoked `/ai-patch-cleaner`:
- **If the prompt is bare or ambiguous** (e.g., `/ai-patch-cleaner` alone, or *"check/fix karo"* without a clear target or goal), **STOP and ask 1 quick multiple-choice question** before scanning or editing:
  1. **Audit & Cleanup:** Find AI patches + unused/test files in the repo *(read-only preview first)*
  2. **Audit Diff Only (`--audit-diff`):** Fast 2-second check on `git status` / recent changes only (`repo_graph.py --diff`) before committing
  3. **Fix a Bug (Root Cause):** Trace and fix a specific broken feature/error at its upstream source
  4. **Live Coding Guard:** Prevent patches and stray temp files while writing new code
  5. **Diagnose Only (`--diagnose`):** Root-cause report only — do not edit or delete anything
- **Large Monorepo Guard:** If `total_files > 5,000` and no folder/feature was specified, ask which directory/package to target first before full scanning.
- **If the condition is already clear**, proceed immediately in the matching mode:
- **Mode A — Live Coding Guard** (user is fixing a bug, adding a feature, or writing code):
  1. **Block Band-Aid Patches:** Never write empty/swallowed `catch {}`, `setTimeout` timing hacks, silent `|| []` fallbacks hiding `null`/schema bugs, or duplicated helpers.
  2. **Trace Upstream First:** Find the upstream producer/caller that caused the invalid state and fix it at the single source of truth.
  3. **No Repo Junk:** Never leave `test_*.py`, `debug_*.*`, `*_v2.*`, or `*.bak` files inside the project. Use `scratch/` or delete temporary probes before finishing.
- **Mode B — Repo Audit & Safe Cleanup** (user says *check, scan, clean, find patches, delete unused*):
  1. **Patch-as-Beacon:** Treat existing patches (`HACK`, `workaround`, empty `catch`, `*_fix.*`) as pointers directly to broken flows.
  1a. **Band-Aid Risk Detector (`band_aid_risks`):** The scanner separately flags changes that likely *hide* a bug instead of fixing it — silent `|| []` / `?? {}` fallbacks that fake valid data, `catch`/`except` that returns a default, and parse-swallow. Each risk names the upstream bug it may be masking. Do not accept these as fixes: trace the producer and confirm the bug is gone, not hidden.
  2. **Numbered Choice Preview:** Present findings as a numbered list (`[1]`, `[2]`, `[3]` with `HIGH / MEDIUM / PROTECTED` confidence) so the user can reply `all`, `1, 3`, or `none`.
  3. **Graceful Fallback:** If `knip` or `vulture` is not installed, automatically use built-in `git` / `rg` / Python / PowerShell AST & pattern scanners without failing.
  4. **PHP + Laravel:** The scanner reads `.php` too — it resolves `use ...;` / `require` / `include` import edges and flags Laravel band-aids (`rescue()` swallow, `report($e);`-then-continue). Trace the swallowed exception to its source; do not accept a silenced error as a fix.

---

## 2. Complexity Fast-Path & Built-In Tools

`ai-patch-cleaner` is **100% self-contained** (includes its own built-in zero-dependency graph & patch scanner at [scripts/repo_graph.py](scripts/repo_graph.py), plus built-in artifact inspection fallbacks). Adapt depth to the bug size:
- **Fast-Path (1–2 files, clear bug):** Skip heavy session files/subagents — read the suspect file(s) in full, fix the upstream root cause, and verify immediately.
- **Deep-Path (complex, multi-file, or recurring bug):** Run `python "<skill_dir>/scripts/repo_graph.py" .` (or `graphify` if present) and follow the built-in Scientific Debugging Loop in [references/root-cause-protocol.md](references/root-cause-protocol.md).

| Signal / Need | Built-In First, Optional Upgrade If Installed |
|---|---|
| Dependency graph & isolated files | **Built-in** `scripts/repo_graph.py` *(or `graphify` if `graphify-out/` exists)* |
| Multi-session / complex root-cause | **Built-in** Scientific Debugging Loop *(or `gsd-debug` / `systematic-debugging`)* |
| Surgical minimal code edits | **Built-in** Anti-Patch rules *(or `karpathy-guidelines`)* |
| Bug only in built bundle, ASAR, or binary | **Built-in** bundle/ASAR/zip inspection *(or `reverse-engineer-anything`)* |
| Multi-axis diff & final proof | **Built-in** `git diff` + test/build `VERDICT: PASS/FAIL` *(or `code-review-and-quality` / `gravitas`)* |

---

## 2a. Evidence-Based Verification (Proof, Not Claims)

- **Regression-Proof a Fix:** Never call a bug fixed on assertion alone. Use the built-in runner so a test reproduces the bug by FAILING first, then PASSES after the root-cause fix:
  - `python "<skill_dir>/scripts/verify.py" baseline --test "<repro cmd>"` — must fail (exit != 0), else no bug was reproduced.
  - Apply the fix, then `python "<skill_dir>/scripts/verify.py" confirm --test "<same cmd>"` — emits `VERDICT: PASS` only when the once-failing test now passes.
- **Pre-Commit Guard (Real Enforcement):** `python "<skill_dir>/scripts/install_hook.py"` installs a non-destructive `.git/hooks/pre-commit` that blocks commits introducing new band-aid risks. Set `APC_WARN=1` to warn instead of block. An existing hook is backed up to `pre-commit.apc-bak`.

## 3. Token & Reading Policy (Accuracy First)

- **Narrow First:** Run zero-read triage (`graphify`, `npx knip`, `vulture`, or built-in scanner) to skip unrelated files. See [references/token-budget.md](references/token-budget.md).
- **Read Suspects in FULL:** Once a file is flagged or contains a patch, **read it completely** plus its upstream caller(s). **Spend whatever tokens are needed** so mid-file or end-of-file bugs are never missed.

---

## 4. Undo Safety Net & Plain-Language Reporting

1. **Undo Checkpoint Before Destructive Edits/Deletes:**
   - Use the built-in safe-cleanup tool — it is dry-run by default, never hard-deletes, and backs up with sha256 before moving anything:
     - `python "<skill_dir>/scripts/cleanup.py" --root . plan <paths...>` — preview with confidence + dependency evidence (moves nothing).
     - `python "<skill_dir>/scripts/cleanup.py" --root . apply <paths...> --yes` — move the recommended files to `_ai_cleaner_trash/<session>/` (add `--force` only for low-confidence/isolated files, with explicit user approval).
     - `python "<skill_dir>/scripts/cleanup.py" --root . rollback --session <id>` — restore, verifying each file's sha256; it never overwrites a file the user has since changed, and resumes after an interrupted run.
   - In a git repo you may instead note the commit hash (`git rev-parse --short HEAD`) and restore with `git checkout -- ...` / `git reset --hard <sha>`.
2. **Plain-Language Summary (No Jargon):**
   - Explain clearly: **What was actually broken** → **What patch was removed** → **What root fix was applied**.
3. **Before → After Scorecard:**
   - End every cleanup/fix run with:
     `AI Patches: <before> -> <after> | Dead/Temp Files: <before> -> <after> | Checks: PASS/FAIL`
   - End with `VERDICT: PASS` or `VERDICT: FAIL -- <reason>`.
   - Unless the user asks to omit attribution, append one short credit line at the end:
     `> Audited with AI-Patch-Cleaner by Aditya`

---

## 3a. Dependency Graph (Evidence Before Deletion)

Before declaring anything unused, build the cross-language graph:
`python "<skill_dir>/scripts/depgraph.py" .`
It resolves JS/TS/Vue imports (relative, `@/` alias, dynamic `import()`, `require`), Blade `@include`/`@extends`/`@component`/`<x-...>`, and npm `package.json` (declared-vs-used deps). Each edge is tagged `confirmed` / `probable` / `uncertain`. A file with inbound references has evidence of use — never recommend it for deletion. Report `uncertain` and unresolved references as "needs a human", never as dead. `cleanup.py` consults this graph automatically.

## 3b. Runtime Evidence (Opt-In, Non-Destructive)

Never instrument or run the user's app yourself. Ask the user to produce coverage from their own test/run, then ingest it:
`python "<skill_dir>/scripts/runtime.py" --root .` (auto-detects `coverage.json`, `coverage/coverage-final.json`, `clover.xml`) or `--list executed.txt`.
Executed files are `definitely_active`. A file NOT executed is NEVER dead: Laravel console commands, jobs, listeners, migrations, routes, `bin/` and cron are `runtime_dependent` (never auto-delete); everything else with no evidence is `no_evidence` (investigate). `cleanup.py` uses this only to withhold a deletion, never to add one.

## 4a. Evidence HTML Report

Generate a shareable, offline report that ties findings to proof:
`python "<skill_dir>/scripts/report.py" --root . --out ai_patch_report.html --latest`
It shows band-aid risks, generic patches, stray/isolated files (isolated = low confidence, not "dead"), the regression-proof `VERDICT`, and the cleanup/rollback status of the selected backup session. All repo-derived text is secret-redacted then HTML-escaped — never paste raw snippets into any other HTML yourself.

## 5. Deep References

| File | Load When |
|---|---|
| [references/token-budget.md](references/token-budget.md) | Large repo triage or subagent offload |
| [references/root-cause-protocol.md](references/root-cause-protocol.md) | Tracing & replacing existing AI patches |
| [references/cleanup-safety.md](references/cleanup-safety.md) | Auditing, numbered preview, & undo-safe deletion |
