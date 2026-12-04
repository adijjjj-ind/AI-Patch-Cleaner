# Root-Cause & Anti-Patch Protocol

Use existing AI patches as beacons to locate and permanently fix upstream bugs.

## 1. Patch-as-Beacon Workflow
When you encounter a patch in the codebase:
1. **Classify the Patch:**
   - **Swallowed Error:** `try { ... } catch (e) {}` or `except Exception: pass`
   - **Silent Fallback:** `data?.items || []` masking a broken API/schema contract
   - **Timing Hack:** `setTimeout(..., 300)` or arbitrary `sleep()` masking an async race
   - **Duplicate Helper:** Same logic copied into 2+ files with slight tweaks
   - **Shadow File:** `foo_fixed.ts`, `foo_v2.py`, `test_foo_manual.js`
2. **Trace Upstream:**
   - Find who produces the bad input, null state, or race condition (`graphify path` or `rg -n` for callers).
   - Read the upstream producer **in full**.
3. **Fix at the Source:**
   - Fix the contract/logic in the upstream producer (or shared helper).
   - Remove the downstream band-aid patch completely.
   - If the bug involves a compiled/bundled runtime where source doesn't match behavior, inspect the shipped bundle/binary statically via `/reverse-engineer-anything` before editing.

## 2. Scientific Debugging Loop (Learned from `gsd-debug`)
For tricky or recurring bugs, never guess-and-patch in a loop:
1. **State Hypothesis Before Editing:** Name the suspected upstream cause, what evidence confirms it, and what would disprove it.
2. **Track Eliminated Theories:** Record failed hypotheses with the evidence that disproved them — never retry the same fix twice.
3. **Classify the Bug:**
   - **Deterministic (`bohrbug`):** Reproduces every time → trace upstream caller and fix the contract.
   - **Timing / Async (`concurrency` / `heisenbug`):** Intermittent race → fix await/lock/state ordering, never add `setTimeout` hacks.
4. **Diagnose-Only Option:** If the user asks to diagnose first (or `--diagnose`), deliver a Root Cause Report with evidence before touching any code.

## 3. Anti-Patch Self-Check (Before Finishing Any Edit)
Verify your `git diff` passes all 5 checks:
- [ ] No new empty/swallowed `catch` or `except: pass` blocks
- [ ] No new `setTimeout` / `sleep` workarounds
- [ ] No duplicated logic (extracted to 1 shared helper if needed in 2+ places)
- [ ] No new untracked `test_*`, `debug_*`, or `*_backup` files left in the repo
- [ ] Every changed line traces directly to the user's request (no unrelated style churn)
