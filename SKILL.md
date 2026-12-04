---
name: ai-patch-cleaner
description: >
  Prevent AI band-aid patches during live coding, fix bugs at their upstream root cause,
  and safely find and delete unused test files, dead code, and stray scripts.
  Automatically chains installed helper skills (graphify, systematic-debugging,
  karpathy-guidelines, gravitas, code-review-and-quality, reverse-engineer-anything)
  to locate and verify fixes fast.
license: MIT
---

# AI Patch Cleaner (`ai-patch-cleaner`)

**Core Principle:** Never paper over a bug with a downstream patch or leave stray test files behind. Trace upstream, fix the root cause once, and verify with proof.

---

## 1. Two Operating Modes

### Mode A — Live Coding Guard (Prevent Patches While Building/Fixing)
Use alongside normal coding tasks to stop band-aid fixes before they happen:
1. **Block Band-Aid Patches:** Never write empty/swallowed `catch {}`, `setTimeout` timing hacks, silent `|| []` fallbacks that hide `null`/schema bugs, or copy-pasted duplicate helpers.
2. **Trace Upstream First:** When a symptom appears, find what upstream producer/caller generated the invalid state and fix it at the single source of truth.
3. **No Repo Junk:** Never leave `test_*.py`, `debug_*.*`, `*_v2.*`, or `*.bak` files inside the project. Run one-off probes in `scratch/` or delete them before finishing.

### Mode B — Repo Audit & Dead-File Pruning
Use on existing repos to clean accumulated AI patches, unused test files, and dead code:
1. **Patch-as-Beacon:** Existing patches (`HACK`, `workaround`, empty `catch`, `*_fix.*`) point directly to broken flows — jump straight to those files and their callers.
2. **Safe Deletion Gate:** Classify candidates into `HIGH / MEDIUM / PROTECTED`, present exact evidence, wait for explicit user approval, then delete and verify.

---

## 2. Auto-Skill Router (Find & Fix Bugs Fast)

At the start of a non-trivial bug or cleanup task, check which helper skills/tools are installed in the user's environment (e.g., `~/.agents/skills/` or `~/.claude/skills/`) and **automatically invoke the ones that fit the problem**:

| Signal / Need | Auto-Invoke Skill / Tool |
|---|---|
| `graphify-out/graph.json` exists | **`graphify`** (`query` / `path` / `explain`, then `graphify update .` after edits) |
| Root cause unclear or recurring bug | **`systematic-debugging`** (structured root-cause isolation before any edit) |
| Writing/refactoring the fix | **`karpathy-guidelines`** (surgical minimal diff, no speculative bloat) |
| Bug only in built bundle, ASAR, or binary | **`reverse-engineer-anything`** (static bundle/binary inspection) |
| Multi-axis diff / PR check | **`code-review-and-quality`** |
| Final proof & completion gate | **`gravitas`** (run real tests/build/typecheck; end with `VERDICT: PASS/FAIL`) |

---

## 3. Token & Reading Policy (Accuracy First, No Unrelated Waste)

- **Narrow First:** Run zero-read triage (`graphify`, `npx knip`, `vulture`, `rg`) to skip unrelated files. See [references/token-budget.md](references/token-budget.md).
- **Read Suspects in FULL:** Once a file is flagged as a suspect or contains a patch, **read it completely** (chunked if large) plus its upstream caller(s). **Spend the tokens needed** so mid-file or end-of-file bugs are never missed.

---

## 4. Verification Gate

1. Check `git diff` against [references/root-cause-protocol.md](references/root-cause-protocol.md) (zero new patches or stray files).
2. For deletions, follow [references/cleanup-safety.md](references/cleanup-safety.md).
3. Run project checks (`tsc --noEmit`, `npm test`, `pytest`, `npm run build`) and `graphify update .` if applicable.
4. End every non-trivial run with `VERDICT: PASS` or `VERDICT: FAIL -- <reason>`.

---

## 5. Deep References

| File | Load When |
|---|---|
| [references/token-budget.md](references/token-budget.md) | Large repo triage or subagent offload |
| [references/root-cause-protocol.md](references/root-cause-protocol.md) | Tracing & replacing existing AI patches |
| [references/cleanup-safety.md](references/cleanup-safety.md) | Auditing & deleting unused/test files |
