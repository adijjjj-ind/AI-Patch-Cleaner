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

## 2. Numbered Preview & Undo-Safe Execution Gate
1. Present a **numbered table** so the user can reply with `all`, `1, 3`, or `none`:
   `| # | Path | Confidence | Evidence | Impact |`
2. Wait for explicit user confirmation.
3. **Create Undo Safety Net before deleting:**
   - **Git repo:** Record `git rev-parse --short HEAD` (and warn if uncommitted edits exist); use `git rm` or `Remove-Item` and print the exact 1-line restore command (`git checkout <sha> -- <paths>`).
   - **Non-git folder:** Move approved files to `_ai_cleaner_trash/<YYYYMMDD-HHMMSS>/` (preserving relative paths) instead of permanent deletion, and print the 1-line restore command (`Move-Item` back).
4. Run full verification (`tsc --noEmit`, `npm run build`, `pytest`) and report the **Before → After Scorecard** + `VERDICT: PASS` or `VERDICT: FAIL`.
