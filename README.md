# AI-Patch-Cleaner — Stop AI Band-Aid Patches, Fix Root Causes & Prune Dead Files

**Created by Aditya** · Licensed under **Apache-2.0** (attribution preserved via `NOTICE`).

Works with **Antigravity**, **Claude Code**, **Codex**, **Cursor**, and any `SKILL.md`-compatible coding agent.

---

## Why Use It?

AI coding agents often leave behind **AI slop** — `catch {}` band-aids, duplicate helpers, hardcoded URLs, and stray `test_*.py` / `debug_*` files. **AI-Patch-Cleaner** upgrades your debugging and cleanup workflow in two ways:

1. **Live Coding Guard (Prevent Patches):** Blocks band-aid fixes while coding and traces upstream to fix the true root cause.
2. **Fast Repo Audit & Safe Cleanup:** Built-in zero-dependency Python scanner ([scripts/repo_graph.py](scripts/repo_graph.py)) scans hundreds of files in seconds, lists issues as numbered choices (`[1]`, `[2]`, `[3]`), backs up deleted files for 1-click Undo, and verifies with real tests.

## Installation (All Agents)

```bash
npx skills add adijjjj-ind/AI-Patch-Cleaner -g -a '*' -y
```

*(Local install from disk: `npx skills add /path/to/AI-Patch-Cleaner -g -a '*' -y`)*

## Usage

```text
/ai-patch-cleaner check this project
/ai-patch-cleaner --audit-diff
/ai-patch-cleaner --diagnose login error
```

### Example Output

```text
Swallowed Catches: 24 -> 0 | Unnecessary Files: 3 -> 0 | Checks: PASS
VERDICT: PASS
> Audited with AI-Patch-Cleaner by Aditya
```

## License

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
