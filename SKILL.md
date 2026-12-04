---
name: rootguard
description: >
  Find and fix root causes instead of AI band-aid patches, prevent temporary/junk
  files, and safely prune dead code and unused test files with minimal token waste.
  Combines graph-aware triage (graphify, knip, vulture), full-file suspect reading,
  optional binary/bundle tracing (REA), and evidence-backed verification.
license: MIT
---

# RootGuard — Root-Cause Hygiene & Dead-File Pruning

**Core Principle:** Fix the upstream root cause, never leave band-aid patches or stray test files behind, and never burn tokens reading unrelated files.

---

## 1. The 5 Non-Negotiable Rules

1. **No Junk Files in Repo:** Never create `test_*.py`, `debug_*.*`, `*_v2.*`, `*_backup.*`, or one-off scratch scripts inside the repository. Use a dedicated `scratch/` directory outside repo tracking, or delete temporary probes before finishing.
2. **Patch-as-Beacon (Jump Straight to the Leak):** When a repo already has patches (`catch {}`, `TODO/HACK`, `workaround`, `*_fix.*`, `setTimeout` hacks), treat those patches as direct pointers to the broken flow — jump straight to that file and its upstream callers.
3. **Narrow First, Read Suspects in FULL:**
   - **Skip 95% unrelated files** using deterministic triage (`graphify`, `knip`, `vulture`, `rg -n`).
   - **Read suspect/target files COMPLETELY** (chunked if large) so bugs hidden in the middle or end of a file are never missed. See [token-budget.md](references/token-budget.md).
4. **Fix the Root, Remove the Patch:** Never stack a new workaround on top of an old patch. Trace upstream to the single source of truth, apply the minimal surgical fix, and delete the obsolete band-aid. See [root-cause-protocol.md](references/root-cause-protocol.md).
5. **Confirm Before Deleting + Verify After:** Never blindly delete files. Classify findings into `HIGH / MEDIUM / PROTECTED`, present exact evidence and paths, get user confirmation, delete/fix, and run build/tests (`VERDICT: PASS/FAIL`). See [cleanup-safety.md](references/cleanup-safety.md).

---

## 2. Workflow

### Step 1: Deterministic Triage (Zero-Read)
Run only the tools that match the project stack:
- **Knowledge Graph (if `graphify-out/graph.json` exists):**
  - `graphify query "<symptom or module>"` and `graphify path "<symptom>" "<entry>"`
  - Inspect isolated (`0`-degree) nodes for orphaned files.
- **JS / TS (`package.json`):** `npx knip --reporter compact` (unused files, exports, dependencies).
- **Python (`pyproject.toml` / `requirements.txt`):** `vulture .` or `ruff check --select F401,F841 .`.
- **AI Patch & Slop Scan (Universal):**
  - Search for swallowed catches, `HACK`/`FIXME`/`workaround`, duplicate helpers, and stray `test_*`/`debug_*`/`*.bak` files via `rg -n`.
- **Shipped Binary / Bundle / ASAR Root Cause (Optional):**
  - If the bug only reproduces in a built bundle, Electron ASAR, or compiled binary where source doesn't explain behavior, use `/reverse-engineer-anything` (`analyze_javascript_application` / `open_binary`) statically to trace the true root cause.

> If `>10` suspect files are flagged, offload initial classification to a lightweight read-only subagent returning `{file, line, kind, confidence}` to protect context.

### Step 2: Full-Read & Root-Cause Trace
- Read the flagged patch/bug file **in full** plus its direct upstream caller(s).
- Identify **why** the patch was added and what upstream invariant failed (null state, schema mismatch, race condition, wrong return shape).

### Step 3: Surgical Root Fix + Anti-Patch Diff Check
- Apply the **minimum surgical change** at the upstream source of truth (Karpathy *Simplicity First*).
- Remove the old band-aid patch and any orphaned imports/variables your edit created.
- Check your own diff: no empty `catch`, no silent fallback hiding bugs, no unrequested refactoring of unrelated code.

### Step 4: Safe Dead-File Pruning
- Present candidate deletions grouped by confidence (`HIGH` / `MEDIUM` / `PROTECTED`).
- Wait for explicit user approval before removing files.

### Step 5: Evidence-Backed Verification (Gravitas Gate)
- Run actual project checks (`tsc --noEmit`, `npm test`, `pytest`, `npm run build`).
- If `graphify-out/` exists, run `graphify update .`.
- Report exact command output and end with:
  - `VERDICT: PASS` (all checks passed after final edit)
  - or `VERDICT: FAIL -- <reason>` (with failing output).

---

## 3. Deep References (Load Only When Needed)

| File | Load When |
|------|-----------|
| [references/token-budget.md](references/token-budget.md) | Large repo triage or subagent offload |
| [references/root-cause-protocol.md](references/root-cause-protocol.md) | Tracing & replacing existing AI patches |
| [references/cleanup-safety.md](references/cleanup-safety.md) | Auditing & deleting unused/test files |
