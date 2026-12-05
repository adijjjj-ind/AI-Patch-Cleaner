# AI-Patch-Cleaner — Stop AI Band-Aid Patches, Fix Root Causes & Prune Dead Files

**Created by Aditya** · Licensed under **Apache-2.0** (attribution preserved via `NOTICE`).

Works with **Antigravity**, **Claude Code**, **Codex**, **Cursor**, and any `SKILL.md`-compatible coding agent.

---

## Why Use It?

AI coding agents often leave behind **AI slop** — `catch {}` band-aids, duplicate helpers, hardcoded URLs, and stray `test_*.py` / `debug_*` files. **AI-Patch-Cleaner** upgrades your debugging and cleanup workflow in two ways:

1. **Live Coding Guard (Prevent Patches):** Blocks band-aid fixes while coding and traces upstream to fix the true root cause.
2. **Fast Repo Audit & Safe Cleanup:** Built-in zero-dependency Python scanner ([scripts/repo_graph.py](scripts/repo_graph.py)) scans hundreds of files in seconds, lists issues as numbered choices (`[1]`, `[2]`, `[3]`), backs up deleted files for 1-click Undo, and verifies with real tests.
3. **Band-Aid Risk Detector:** Unlike generic cleanup tools, the scanner flags changes that *hide* a bug instead of fixing it — silent `|| []` / `?? {}` fallbacks that fake valid data, `catch`/`except` that returns a default, parse-swallow, and Laravel `rescue()` / `report()` swallows — and names the upstream bug each one may be masking (`band_aid_risks`). String/comment contents are scrubbed first, so pattern text inside literals is never a false positive.
4. **PHP + Laravel aware:** Scans `.php` alongside Python/JS/TS, resolves `use App\Models\User;` and `require`/`include` import edges, and carries PHP-specific band-aid patterns.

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

## Evidence-Based Verification

**Regression proof** — a fix is only verified when the repro test failed before it and passes after:

```bash
python scripts/verify.py baseline --test "<repro cmd>"   # must FAIL (bug reproduced)
# apply the root-cause fix
python scripts/verify.py confirm  --test "<same cmd>"    # must PASS -> VERDICT: PASS
```

`confirm` only emits `VERDICT: PASS` when the recorded baseline failed and the **exact same** command now passes. A different command, a missing/malformed state file, or a baseline that never failed all yield `VERDICT: FAIL`.

**Pre-commit guard** — blocks commits that add new band-aid patches:

```bash
python scripts/install_hook.py        # non-destructive; backs up any existing hook
APC_WARN=1 git commit ...             # warn instead of block
```

The guard scans the **staged git snapshot** (`git show :path`), not the working tree, so unstaged edits cannot hide a staged band-aid.

**Safe cleanup + rollback** — dry-run by default, never hard-deletes, sha256-verified undo:

```bash
python scripts/cleanup.py plan  path/to/file ...            # dry-run: evidence + confidence
python scripts/cleanup.py apply path/to/file ... --yes      # move to _ai_cleaner_trash/<session>/
python scripts/cleanup.py rollback --latest                 # restore, verifying hashes
```

Refuses symlinks, path traversal, protected dirs (`.git`, `node_modules`, ...) and anything outside the project root. Isolated code is never moved without `--force`. Rollback never overwrites a file you changed afterward and resumes after an interruption.

Crash-safe: the move is journalled before it happens, the manifest is written atomically (`os.replace` + `fsync`), and `cleanup.py recover --session <id>` reconciles the manifest with disk — a moved file is never left untracked. Rollback re-validates every manifest path (rejecting absolute, traversal, symlink, out-of-session or protected paths) and never trusts manifest contents blindly.

**Evidence HTML report** — one self-contained page with findings, file/line, confidence, the verification verdict, and cleanup/rollback status:

```bash
python scripts/report.py --root . --out ai_patch_report.html --latest
```

All repository-derived text is secret-redacted (API keys, tokens, AWS/GitHub keys, bearer tokens, emails, private-key headers) and then HTML-escaped, so a snippet can neither inject markup nor leak a credential. No external requests; opens offline.

**Dependency graph (Blade / Vue / JS-TS / npm)** — evidence of what depends on what:

```bash
python scripts/depgraph.py .
```

Resolves JS/TS/Vue imports (relative, `@/` alias, dynamic `import()`, `require`), Blade `@include`/`@extends`/`@each`/`@component` and `<x-...>` components, and npm `package.json` (declared vs actually-imported dependencies, scripts). Every edge is tagged **confirmed** (explicit, resolved), **probable** (by convention), or **uncertain** (dynamic/computed). It reports unresolved references, unused declared npm deps, and a dependency cycle if present. Cleanup uses this as evidence: a file with inbound references is never recommended for deletion. Absence of a reference is reported as "no evidence", never as proof a file is dead.

**Runtime evidence (opt-in)** — positive proof of use from coverage you already produce:

```bash
python scripts/runtime.py --root .            # auto-detect coverage.json / coverage-final.json / clover.xml
python scripts/runtime.py --list executed.txt # or a plain list of executed paths
python scripts/runtime.py --classify          # per-file: definitely_active / runtime_dependent / probably_used / no_evidence
```

It never runs or instruments your app — it ingests artifacts from your own test/run. Executed files become `definitely_active`. A file **not** executed is never called dead: framework/scheduler code (Laravel console commands, jobs, listeners, migrations, routes, `bin/`, cron) is marked `runtime_dependent` and never recommended for deletion, and everything else with no evidence is `no_evidence` (investigate), not dead. Cleanup uses execution and runtime-dependence as evidence to withhold deletion — never to add one.

### Limitations

- The pre-commit guard can be bypassed with `git commit --no-verify`; for hard enforcement add a CI check too.
- Band-aid/slop findings are **investigation triggers, not automatic bug verdicts** — `|| 0`, `setTimeout`, `rescue()` and hardcoded URLs are sometimes legitimate.
- `isolated_code_files` is a low-confidence stem-match heuristic; verify before deleting.
- PHP/Laravel analysis is regex + import-edge based, not a full AST or Composer/route graph.
- The dependency graph resolves common patterns (relative, `@/` alias, Blade view names); it does not read custom webpack/vite aliases, PSR-4 autoload maps, or framework auto-discovery. Treat `uncertain`/unresolved items as "needs a human", not dead.

## License

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
