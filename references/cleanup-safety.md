# Dead-File & Unused-Test Cleanup Safety

Never delete files based on a single grep hit. Dynamic imports, config scripts, and Electron/Vite entrypoints can look unused to naive searches.

## 1. Confidence Tiers

### HIGH (Safe Delete Candidate — Still Requires User Approval)
- Untracked scratch/debug files (`debug_*`, `temp_*`, `*.bak`, `*.tmp`, `*_old.*`, `*_v2.*`)
- Ad-hoc one-off test files (`test_manual.*`, `verify_tmp.*`) not registered in CI or `package.json` / `pytest`
- Files reported as unused by **both** `knip` (or `vulture`/`graphify` 0-degree) **and** zero references in `rg` across configs/scripts.

### MEDIUM (Verify Carefully Before Proposing)
- Unused exported functions inside active modules
- Test files that exist in `tests/` for deprecated/removed features
- Files referenced only in comments or old docs.

### PROTECTED (Never Auto-Delete)
- Entrypoints (`main.*`, `index.*`, `app.*`, `preload.*`, `electron/*`)
- Package/build/lint configs (`package.json`, `tsconfig*.json`, `vite.config.*`, `pyproject.toml`, `ruff.toml`)
- Environment & secrets templates (`.env*`), database migrations, `LICENSE`, `README.md`, `SKILL.md`
- Static assets (`public/`, `assets/`) unless verified unused across HTML/CSS/build configs.

## 2. Deletion Execution Gate (Gravitas)
1. Present a concise table to the user: `| Path | Confidence | Evidence (knip/rg/graphify) | Impact |`.
2. Wait for explicit user confirmation (`Yes` / approved subset).
3. Delete only the approved files (prefer `git rm` for tracked files, or move to recycle/quarantine if non-git).
4. Run full verification (`tsc --noEmit`, `npm run build`, `pytest`) and report `VERDICT: PASS` or `VERDICT: FAIL`.
