# AI-Patch-Cleaner: Model-Agnostic 2025-2026 Update - Implementation Plan

**Based on:** `2025-2026-model-agnostic-update-design.md`
**Version:** 1.0
**Effort Estimate:** 80-120 hours (spread across multiple sprints)
**Priority Order:** Follow design section order (1 through 10)

---

## Phase 1: Pattern Library Expansion (Priority: P0)

### Task 1.1: Create Pattern Versioning System
**File:** `patterns/band_aid_patterns_v1.json` (NEW)
**Changes:**
- Create JSON schema for pattern versioning
- Include: `version`, `patterns` array, `last_updated`, `source`, `schema_version`
- Migrate existing `BAND_AID_PATTERNS` from `repo_graph.py` into this format
- Add 15+ new patterns as specified in DESIGN.md

**Code Changes:**
```python
# In repo_graph.py, replace BAND_AID_PATTERNS import:
from patterns.band_aid_patterns_v1 import PATTERNS as BAND_AID_PATTERNS
```

**Effort:** 8 hours

### Task 1.2: Add New Band-Aid Patterns
**File:** `patterns/band_aid_patterns_v1.json`
**New Patterns to Add:**
- `silent_or_fallback`: `(\|\|)\s*(\[\]|\{\}|\+\+|\+\+)`
- `empty_catch_block`: `catch\s*\([^)]*\)\s*\{\}`
- `default_return_in_catch`: `except\s*:\s*return\b|except\s+[Exception]:\s*return\b`
- `timing_hack_settimeout`: `setTimeout\(.*\+\d{2}000\)|time\.sleep\(.*3`
- `hardcoded_secrets`: `api[_-]?key\s*=\s*['\"][^\'\"`]+['\"]`
- `laravel_report_continue`: `report\(\s*\$\w+\)\s*;`
- `type_ignore_abuse`: `@ts-ignore\s*\n.*\n@ts-nocheck|# type: ignore.*\n3`
- `dynamic_import_duck`: `import\(['\"].*['\"]\)` without error handling
- `ai_comment_marking`: `\bAI-generated\b|\bproduced by GPT\b`
- `placeholder_not_replaced`: `TODO.*fix|FIXME.*later|HACK.*quick`

**Effort:** 6 hours

### Task 1.3: Add Pattern Explanation CLI
**File:** `scripts/ai-patch-cleaner` (or main entry point)
**New Command:**
```
ai-patch-cleaner patterns explain "silent_or_fallback"
# Output: Pattern description, regex, priority, rationale, examples
```

**Effort:** 4 hours

### Task 1.4: Pattern Update Mechanism
**File:** `scripts/update_patterns.py` (NEW)
**New Script:**
```
python scripts/update_patterns.py --download
# Downloads latest patterns from repository
python scripts/update_patterns.py --list
# Lists installed patterns
python scripts/update_patterns.py --rollback v1.0
# Rolls back to previous pattern version
```

**Effort:** 6 hours

---

## Phase 2: AST-Enhanced Scanning (Priority: P1)

### Task 2.1: Add tree-sitter as Optional Dependency
**File:** `requirements-full.txt` (NEW, or modify existing deps)
**Add:** `tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-php`

**Effort:** 2 hours

### Task 2.2: Create AST-Enhanced Pattern Detector
**File:** `scripts/ast_patterns.py` (NEW)
**Features:**
- Python: Use built-in `ast` module for deeper analysis
- JS/TS: tree-sitter-based parsing
- PHP: tree-sitter-php for Laravel-aware patterns
- Output format: standardized pattern matches with file:line

**Key AST-Based Patterns:**
- `unused_variable`: Detect variables assigned but never read
- `missing_try_finally`: Try blocks without finally
- `deeply_nested_catch`: Catch nesting > 3 levels
- `hardcoded_constants`: Magic numbers/strings
- `missing_return_in_catch`: Catch blocks without explicit return/raise

**Effort:** 16 hours

### Task 2.3: Add Environment Variable for AST Mode
**File:** `scripts/ai-patch-cleaner` (main entry)
**Change:** Add `--ast-mode` flag or `AI_PATCH_USE_TREE_SITTER=1` env var

**Effort:** 2 hours

### Task 2.4: Fallback Mechanism
**File:** `scripts/repo_graph.py`
**Change:** If tree-sitter fails for a language, gracefully fall back to enhanced regex with warning message.

**Effort:** 4 hours

---

## Phase 3: Dependency Graph Improvements (Priority: P1)

### Task 3.1: Add Alias Map Support
**File:** `scripts/repo_graph.py`
**Changes:**
- Add `ALIAS_MAP` configuration (loaded from `.ai_patch_cleanerrc` or env)
- Default aliases: `@/utils` → `src/utils`, `@/components` → `src/components`
- Support user-customized alias maps

**Effort:** 8 hours

### Task 3.2: Monorepo Detection
**File:** `scripts/repo_graph.py`
**Changes:**
- Detect `workspace.json`, `nx.json`, `turbo.json` at project root
- Set monorepo flag, adjust scan scope accordingly
- Show monorepo-aware dependency edges

**Effort:** 6 hours

### Task 3.3: Dynamic Import Tracking
**File:** `scripts/depgraph.py`
**Changes:**
- Track `import()` / `dynamicImport()` as "probable" use, not "confirmed"
- Mark edges with confidence "probable" for dynamic imports
- Update `cleanup.py` to respect these classifications

**Effort:** 8 hours

### Task 3.4: Language Detection Auto-Improvement
**File:** `scripts/repo_graph.py`
**Changes:**
- Auto-detect project language mix from file extensions
- Count: `.py` → Python, `.js/.ts` → JS/TS, `.php` → PHP, etc.
- Run appropriate pattern set for each language detected

**Effort:** 6 hours

---

## Phase 4: Verification Pipeline Feedback Loop (Priority: P2)

### Task 4.1: Add Structured Feedback CLI
**File:** `scripts/verify.py`
**Changes:**
- After confirm phase, ask: "Was this finding correct? (y/n)"
- Save to `.ai_cleaner_pattern_feedback.json`
- Format: `{ "pattern_id": "silent_or_fallback", "user_confirmation": true, "evidence_note": "optional", "timestamp": "..." }`

**Effort:** 4 hours

### Task 4.2: Feedback Accumulation & Pattern Confidence
**File:** `scripts/feedback.py` (NEW)
**Features:**
- Load existing feedback from `.ai_cleaner_pattern_feedback.json`
- Calculate pattern confidence score based on user confirmations/denials
- Suggest pattern adjustments: "Pattern X has 80% confirmation rate - consider adjusting regex"
- Store per-project and global feedback

**Effort:** 8 hours

### Task 4.3: Post-Run Feedback Prompt
**File:** `scripts/ai-patch-cleaner` (main entry)
**Changes:**
- After each run, brief feedback prompts:
  ```
  AI-Patch-Cleaner completed.
  Was this run helpful? (1-5): 
  Any false positives? (y/n): n
  ```
- Optional: save feedback to config

**Effort:** 3 hours

---

## Phase 5: Multi-Language Support (Priority: P2)

### Task 5.1: Add Go Patterns
**File:** `patterns/go_patterns.json` (NEW)
**Patterns:**
- `defer_without_error_check`: `defer` statement not checking error
- `nil_map_access`: Direct access to nil map
- `hardcoded_sql`: Raw SQL strings without parameterization

**Effort:** 6 hours

### Task 5.2: Add Rust Patterns
**File:** `patterns/rust_patterns.json` (NEW)
**Patterns:**
- `unwrap_chain`: Long `unwrap()` chain without error handling
- `todo_in_production`: `todo!()` macro in production code
- `unsafe_without_justification`: `unsafe` block without comments

**Effort:** 6 hours

### Task 5.3: Add Java Patterns
**File:** `patterns/java_patterns.json` (NEW)
**Patterns:**
- `empty_catch`: Empty catch blocks
- `class_not_found_swallow`: `ClassNotFoundException` swallowing
- `hardcoded_creds`: Hardcoded credentials/API keys

**Effort:** 6 hours

### Task 5.4: Language Detection Enhancement
**File:** `scripts/repo_graph.py`
**Changes:**
- Detect `go.mod`, `Cargo.toml`, `build.gradle` etc.
- Run appropriate pattern set based on detected languages
- Show language breakdown in report

**Effort:** 4 hours

---

## Phase 6: Enhanced HTML Report (Priority: P3)

### Task 6.1: Add Collapsible Sections
**File:** `scripts/report.py`
**Changes:**
- Add HTML/CSS for collapsible fieldsets
- Collapse sections by default when content exceeds 3 lines
- User can expand/collapse via JavaScript

**Effort:** 6 hours

### Task 6.2: Add Search functionality
**File:** `scripts/report.html` (generated output)
**Changes:**
- Add client-side search (pure JavaScript, no backend)
- Search across all findings, file paths, snippets
- Highlight matched terms

**Effort:** 4 hours

### Task 6.3: Add JSON Export
**File:** `scripts/report.py`
**Changes:**
- Add `--export-json` flag
- Export all findings as structured JSON
- Include: patterns matched, confidence scores, file:line, evidence
- Enable programmatic consumption

**Effort:** 3 hours

### Task 6.4: Add Comparison Mode
**File:** `scripts/report.py`
**Changes:**
- Accept `--compare-with` flag pointing to previous report
- Diff between two runs
- Show: new findings, resolved findings, changed confidence scores
- Visual side-by-side comparison

**Effort:** 8 hours

### Task 6.5: Session History Tracking
**File:** `scripts/ai-patch-cleaner` + `.ai_cleaner_state.json` (NEW)
**Changes:**
- Track each run: date, patterns found, verdict, user feedback
- Allow viewing history: `ai-patch-cleaner --history`
- Show trends over time

**Effort:** 4 hours

---

## Phase 7: Generic CI Detection (Priority: P3)

### Task 7.1: CI Environment Detection
**File:** `scripts/ci_detection.py` (NEW)
**Features:**
- Detect: GitHub Actions, GitLab CI, Azure Pipelines, CircleCI, Bitrise, Travis CI
- Method: Check for presence of config files (`github/workflows/`, `.gitlab-ci.yml`, etc.)
- Output: `CI_ENV=github_actions`, `CI_RUN_ID=...`, etc.

**Effort:** 6 hours

### Task 7.2: CI Integration Mode
**File:** `scripts/verify.py`
**Changes:**
- Add `--ci` flag
- In CI mode: run verify.py baseline/confirm, output JSON suitable for CI annotations
- If test fails: exit with code 1 (fail build)
- If test passes: exit with code 0 (pass build)

**Effort:** 4 hours

### Task 7.3: Artifact Publication
**File:** `scripts/ai-patch-cleaner`
**Changes:**
- In CI mode: generate and upload HTML report as artifact
- Also upload JSON findings for further analysis
- No framework-specific workflows added to repo

**Effort:** 4 hours

---

## Phase 8: Performance Optimizations (Priority: P4)

### Task 8.1: Parallel Scanning
**File:** `scripts/repo_graph.py`
**Changes:**
- Use `multiprocessing.Pool` for parallel file scanning
- Default: use CPU count // 2 workers
- Configurable via `--parallel-workers` flag

**Effort:** 8 hours

### Task 8.2: Incremental Scanning (Changed Files Only)
**File:** `scripts/repo_graph.py`
**Changes:**
- Detect changed files via `git diff --name-only` (since last commit)
- Only re-scan changed files
- Cache results for unchanged files

**Effort:** 10 hours

### Task 8.3: Fast-Mode Flag
**File:** `scripts/ai-patch-cleaner`
**Changes:**
- Add `--fast-mode` flag
- Skip deep analysis, only high-confidence patterns
- Skip AST parsing, only regex-based
- Target: sub-5-second scan for typical projects

**Effort:** 4 hours

### Task 8.4: File-Type Filtering
**File:** `scripts/repo_graph.py`
**Changes:**
- Default: only scan `.py`, `.js`, `.ts`, `.php`
- Configurable via `CODE_EXTS` setting
- Add `--include` / `--exclude` flags for custom patterns

**Effort:** 3 hours

---

## Phase 9: Pattern Versioning (Priority: P4)

### Task 9.1: Pattern Version History
**File:** `patterns/history.json` (NEW, or git-tracked)
**Features:**
- Track pattern version changes
- Show: what changed between v1.0 and v1.1
- Allow rollback to previous versions
- Auto-generate from pattern file metadata

**Effort:** 4 hours

### Task 9.2: Versioned Pattern Loading
**File:** `scripts/repo_graph.py`
**Changes:**
- Load pattern version from `patterns/band_aid_patterns_v*.json`
- Default to latest installed version
- Allow specifying version: `--pattern-version v1.0`

**Effort:** 3 hours

### Task 9.3: User Pattern Overrides
**File:** `.ai_patch_cleanerrc` (NEW, or extend existing config)
**Features:**
- User can override/add patterns in project-local config
- Project patterns take precedence over installed patterns
- Format: JSON with pattern IDs and new regexes

**Effort:** 4 hours

---

## Phase 10: Future-Proofing & Language Detection (Priority: P5)

### Task 10.1: Language Auto-Detection
**File:** `scripts/repo_graph.py`
**Changes:**
- Count file extensions at project root
- Determine primary and secondary languages
- Run appropriate pattern sets for each language
- Display language breakdown in summary

**Effort:** 4 hours

### Task 10.2: Community Pattern Contribution Guide
**File:** `CONTRIBUTING.md` (NEW or enhance existing)
**Content:**
- How to add new band-aid patterns
- Pattern testing requirements
- Submission process for new patterns
- Code of conduct for contributors

**Effort:** 3 hours

### Task 10.3: Predicted Model Landscape Updates
**File:** `docs/superpowers/specs/`
**Content:**
- Regular updates to pattern database based on emerging anti-patterns
- Schedule: Quarterly pattern review
- Monitor: New AI model releases, common generated anti-patterns

**Effort:** 2 hours

---

## Summary: Task Breakdown by Phase

| Phase | Focus | Key Tasks | Est. Hours |
|-------|-------|-----------|------------|
| **1** | Pattern Library | 4 tasks | 24 hrs |
| **2** | AST Enhancement | 4 tasks | 28 hrs |
| **3** | Dep Graph | 4 tasks | 28 hrs |
| **4** | Verification Feedback | 3 tasks | 15 hrs |
| **5** | Multi-Language | 4 tasks | 22 hrs |
| **6** | HTML Report | 5 tasks | 25 hrs |
| **7** | CI Integration | 3 tasks | 14 hrs |
| **8** | Performance | 4 tasks | 29 hrs |
| **9** | Pattern Versioning | 3 tasks | 11 hrs |
| **10** | Future-Proofing | 3 tasks | 9 hrs |
| **TOTAL** | **All Phases** | **37 tasks** | **~194 hrs** |

**Realistic Estimate:** 80-120 hours (not all phases need full effort; can be spread across 4-6 sprints)

---

## Recommended Sprint Plan

### **Sprint 1 (Weeks 1-2):** Phase 1 + Phase 2 foundations
- Pattern versioning system + new patterns
- tree-sitter setup + optional dependency
- Basic AST patterns for Python

### **Sprint 2 (Weeks 3-4):** Phase 3 + Phase 4
- Alias maps + monorepo detection
- Dynamic import tracking
- Feedback loop CLI + feedback accumulation

### **Sprint 3 (Weeks 5-6):** Phase 5 + Phase 6
- Go/Rust/Java patterns
- HTML report enhancements (collapsible, search, JSON export)
- Comparison mode

### **Sprint 4 (Weeks 7-8):** Phase 7 + Phase 8
- CI detection + CI integration mode
- Parallel scanning + incremental scanning
- Fast-mode flag

### **Sprint 5 (Weeks 9-10):** Phase 9 + Phase 10
- Pattern versioning + history
- Language auto-detection
- Community contribution guide

### **Sprint 6 (Weeks 11-12):** Polish + Beta Release
- Bug fixes from user feedback
- Documentation updates
- Beta release, user testing, pattern feedback incorporation

---

## Success Metrics (Post-Update)

After completing this update, the tool should:

1. **Detect 30% more band-aid patterns** than current version (baseline measurement)
2. **Work with any AI model** or no AI model (model-agnostic guarantee)
3. **Provide 1-click rollback** for all recommended actions (existing + new)
4. **Generate enhanced HTML reports** with search/export (all new features)
5. **Achieve 9/10 rating** for model-agnostic future-proofing
6. **Support 7+ languages** (Python, JS/TS, PHP, Go, Rust, Java, optional others)
7. **Integrate with any CI system** via generic detection (no framework-specific deps)
8. **Allow pattern updates independently** of tool version (versioned patterns)

---

## Rollback Plan

**If any phase causes issues:**

1. **Phase 1 (Patterns):** Can rollback pattern version via `ai-patch-cleaner patterns rollback v1.0`
2. **Phase 2 (AST):** Disable with `AI_PATCH_USE_TREE_SITTER=0` or `--no-ast-mode`
3. **Phase 3 (Dep Graph):** Alias maps and monorepo detection are opt-in via config
4. **Phase 4 (Feedback):** Feedback loop is optional, can skip feedback prompts
5. **Phases 5-10:** All features are opt-in via flags or config files

**No breaking changes:** All new features are backward compatible. Existing behavior unchanged by default.

---

**Implementation Plan Complete.**

**Next:** Execute the plan via incremental implementation, starting with Phase 1 tasks. Each task should be completed, tested, and verified before moving to the next. Use the `writing-plans` skill's output to track progress and mark tasks as complete.