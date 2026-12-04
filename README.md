# AI Patch Cleaner (`ai-patch-cleaner`)

An open-source AI agent skill that **prevents AI band-aid patches during coding**, **traces and fixes root causes upstream**, **auto-routes installed debugging/graph skills**, and **safely prunes unused test files and dead code**.

Works with **Antigravity**, **Claude Code**, **Codex**, **Cursor**, and any `SKILL.md`-compatible coding agent.

## What It Does

1. **Live Coding Guard (Mode A):** Stops agents from writing swallowed `catch {}` blocks, `setTimeout` workarounds, silent fallbacks, duplicate helpers, or stray `test_*` / `debug_*` files — forcing a clean upstream root fix instead.
2. **Repo Audit & Cleanup (Mode B):** Uses deterministic scanners (`knip`, `vulture`, `graphify`, `rg`) to find existing AI patches and dead/unused files, then safely deletes them after confirmation.
3. **Auto-Skill Router:** Automatically detects and uses installed helper skills (`graphify`, `systematic-debugging`, `karpathy-guidelines`, `gravitas`, `code-review-and-quality`, `reverse-engineer-anything`) when needed to locate and verify bugs fast.
4. **Accuracy-First Token Policy:** Skips unrelated files via Tier 0 triage, then reads suspect/patch files **in full** so mid-file or end-of-file bugs are never missed.

## Installation

Install globally across Antigravity, Claude Code, Codex, Cursor, and other agents:

```bash
npx skills add E:\ai-patch-cleaner -g -a '*' -y
```
*(Or from GitHub once pushed: `npx skills add <your-username>/ai-patch-cleaner -g -a '*' -y`)*

## Usage

- **During coding / bug fixing:**
  ```text
  /ai-patch-cleaner fix this bug at the root cause — no band-aid patches or stray test files
  ```
- **For repo cleanup:**
  ```text
  /ai-patch-cleaner check this repo for AI patches, unused test files, and dead code
  ```

## License

MIT
