# Root-Cause & Anti-Patch Protocol

Use existing AI patches as beacons to locate and permanently fix upstream bugs.

## 1. Patch-as-Beacon Workflow
When you encounter a patch in the codebase:
1. **Classify the Patch:**
   - **Swallowed Error:** `try { ... } catch (e) {}` or `except Exception: pass`
   - **Silent Fallback:** `data?.items || []` or `"if it fails, use original value"` masking a broken contract
   - **Hardcoded Value:** Hardcoded IPs, URLs, IDs, or unexplained magic numbers instead of config/constants
   - **Stale Stored Data:** Saving derived or expiring state (e.g., signed/temporary URLs, cached totals) that should be computed on demand
   - **Timing / Retry Hack:** `setTimeout(..., 300)`, arbitrary `sleep()`, or blind retries masking an async race
   - **Type-Suppression / Fake Test:** `: any`, `@ts-ignore`, `@ts-nocheck`, `# type: ignore`, or empty/trivial assertions (`expect(true).toBe(true)`) hiding real failures
   - **Duplicate Helper / Comment Marker:** Same logic copied into 2+ files instead of reusing `utils/`/`shared/`, or `TODO` / `HACK` / `workaround`
   - **Shadow File:** `foo_fixed.ts`, `foo_v2.py`, `test_foo_manual.js`
   *(Cite `file:line` + snippet for every finding; if uncertain, explicitly mark `"unsure"` — never guess.)*
2. **Trace Upstream & Avoid Legacy Mimicry:**
   - Find who produces the bad input, null state, or race condition (`graphify path` or `rg -n` for callers), and read the upstream producer **in full**.
   - **Brownfield Guard:** If an older codebase contains legacy patches or anti-patterns, do **not** mimic them in new edits — follow the clean canonical architecture.
3. **Fix at the Source (Reuse Before Writing):**
   - Check `utils/`, `lib/`, `shared/`, or `helpers/` before creating any new utility — reuse or fix the existing shared helper instead of duplicating it.
   - Fix the contract/logic in the upstream producer and remove the downstream band-aid patch completely.
   - **Built-in Bundle / Artifact Inspection (No External Tool Needed):** If the bug only reproduces in a built Electron `.asar`, `.zip`/`.crx`, or minified bundle and `/reverse-engineer-anything` is not installed, inspect it statically first (`npx asar list` / `python -m zipfile -l`, or inspect source maps / `dist/` strings) to locate the exact mismatched module before editing source.

## 2. Self-Contained Scientific Debugging Loop
For tricky or recurring bugs, never guess-and-patch in a loop:
1. **Repro-First & Real Regression Guard:**
   - Read stack traces **bottom-up** to locate the upstream **producer** of bad data, not just the crash site.
   - If the project has a test suite (`tests/`, `*.test.*`), add **1 minimal failing regression test** first (Red -> Green) and keep it as a permanent guard. If there is no test suite, run the repro in `scratch/` and delete it after verifying.
2. **State Hypothesis Before Editing:** Name the suspected upstream cause, what evidence confirms it, and what would disprove it.
3. **Track Eliminated Theories:** Record failed hypotheses with the evidence that disproved them — never retry the same fix twice.
4. **Classify the Bug:**
   - **Deterministic (`bohrbug`):** Reproduces every time -> trace upstream caller and fix the contract.
   - **Timing / Async (`concurrency` / `heisenbug`):** Intermittent race -> fix await/lock/state ordering, never add `setTimeout` hacks.
5. **Diagnose-Only Option:** If the user asks to diagnose first (or `--diagnose`), deliver a Root Cause Report with evidence before touching any code.

## 3. Anti-Patch Self-Check (Before Finishing Any Edit)
Verify your `git diff` passes all 5 checks:
- [ ] No new empty/swallowed `catch` or `except: pass` blocks
- [ ] No new `setTimeout` / `sleep` workarounds
- [ ] No duplicated logic (extracted to 1 shared helper if needed in 2+ places)
- [ ] No new untracked `test_*`, `debug_*`, or `*_backup` files left in the repo
- [ ] Every changed line traces directly to the user's request (no unrelated style churn)
