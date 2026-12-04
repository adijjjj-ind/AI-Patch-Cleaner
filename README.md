# RootGuard (`rootguard`)

An open-source AI agent skill for **root-cause bug fixing, anti-patch hygiene, token-efficient triage, and safe dead-file cleanup**.

Designed for **Antigravity**, **Claude Code**, **Codex**, **Cursor**, and any `SKILL.md`-compatible coding agent.

## What It Solves

AI coding agents often leave behind:
- Band-aid patches (`catch {}`, `setTimeout` hacks, silent `|| []` fallbacks, duplicated helpers)
- Stray temporary test/debug files (`test_fix.py`, `debug_v2.js`, `*.bak`)
- Token waste from reading dozens of unrelated files instead of targeting the broken flow

**RootGuard** enforces:
1. **No Junk Creation:** Temporary probes stay out of the repo or are pruned before completion.
2. **Patch-as-Beacon:** Existing patches point directly to the broken upstream flow.
3. **Zero-Read Triage + Full Suspect Read:** Filter 95% of unrelated files with `knip` / `vulture` / `graphify` / `rg`, then read the **1–3 suspect files completely** so mid-file or end-of-file bugs are never missed.
4. **Root Fix + Safe Deletion Gate:** Propose `HIGH / MEDIUM / PROTECTED` cleanup lists, wait for confirmation, fix upstream, and verify with build/tests (`VERDICT: PASS`).

## Installation

Install globally across Antigravity, Claude Code, Codex, Cursor, and other agents:

```bash
npx skills add E:\rootguard -g -a '*' -y
```
*(Or from GitHub once pushed: `npx skills add <your-username>/rootguard -g -a '*' -y`)*

## Usage

Invoke in any project:

```text
/rootguard scan this repo for AI patches, unused test files, and dead code — fix root causes safely
```

## License

MIT
