#!/usr/bin/env python3
"""
Built-in zero-dependency dependency graph & AI-patch scanner for AI-Patch-Cleaner.
Works standalone without requiring external graphify, knip, or vulture installs.
"""

import ast
import io
import json
import os
import re
import subprocess
import sys
import tokenize
from collections import defaultdict

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", ".next", ".venv", "venv",
    "__pycache__", "graphify-out", ".agents", ".gemini", ".kiro", "_ai_cleaner_trash",
}
# Directories whose files are legitimately test/debug artifacts, so stray-file
# detection is suppressed inside them (a real test suite is not repo junk).
STRAY_SKIP_DIRS = {"tests", "test", "spec", "__tests__", "e2e"}
CODE_EXTS = {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".php"}
PROTECTED_NAMES = {
    "main", "index", "app", "server", "cli", "preload", "background",
    "popup", "content", "manifest", "setup", "manage", "conftest",
}

JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+['"]([^'"]+)['"]|import\s*\(\s*['"]([^'"]+)['"]\s*\)|require\s*\(\s*['"]([^'"]+)['"]\s*\))"""
)
# PHP: `use App\Models\User;` / `use App\Foo as Bar;` and require/include '...'.
PHP_IMPORT_RE = re.compile(
    r"""(?:^\s*use\s+([\\\w]+)|require(?:_once)?\s*\(?\s*['"]([^'"]+)['"]|include(?:_once)?\s*\(?\s*['"]([^'"]+)['"])""",
    re.MULTILINE,
)
PATCH_PATTERNS = [
    ("swallowed_catch", re.compile(r"catch\s*\([^)]*\)\s*\{\s*\}|except(?:\s+[^:]+)?:\s*pass\b")),
    ("hack_comment", re.compile(r"\b(TODO|FIXME|HACK|workaround|band-?aid)\b", re.IGNORECASE)),
    ("type_suppress", re.compile(r"@ts-ignore|@ts-nocheck|#\s*type:\s*ignore")),
    ("timing_hack", re.compile(r"setTimeout\s*\(|time\.sleep\s*\(")),
    ("hardcoded_url_ip", re.compile(r"http://(?!localhost\b|127\.0\.0\.1\b)[^\s'\"`>]+|\b(?:\d{1,3}\.){3}\d{1,3}\b")),
]
# `: any` is only a type-suppression smell in TypeScript; in Python/regex it is
# noise, so it is scanned separately and only for .ts/.tsx files.
TS_ANY_RE = re.compile(r":\s*any\b")
# Comment + string-literal spans, blanked before patch scanning so a pattern's
# own text inside a string or comment is not reported as a real patch.
JS_SCRUB_RE = re.compile(
    r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`",
    re.DOTALL,
)
# PHP scrub: `//` and `#` line comments, `/* */` blocks, single/double strings.
PHP_SCRUB_RE = re.compile(
    r"//[^\n]*|#[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"",
    re.DOTALL,
)
STRAY_FILE_RE = re.compile(
    r"(^test[_-]|[_-]test\.|^debug|[_-]tmp|\.bak$|\.tmp$|_old\.|_v2\.|New Text Document)",
    re.IGNORECASE,
)

# Band-aid risks: patterns that typically HIDE a bug rather than fix it. Unlike
# PATCH_PATTERNS (generic slop), each entry names the bug it may be masking so the
# agent can trace the real root cause. (kind, regex, risk, why).
BAND_AID_PATTERNS = [
    (
        "silent_fallback",
        re.compile(r"(\|\||\?\?)\s*(\[\s*\]|\{\s*\}|''|\"\"|``)"),
        "high",
        "fallback can turn missing/invalid upstream data into fake-valid data; trace the producer",
    ),
    (
        "numeric_zero_fallback",
        re.compile(r"\|\|\s*0\b"),
        "medium",
        "`|| 0` masks null/undefined/NaN; a real value of 0 is also swallowed",
    ),
    (
        "catch_returns_default",
        re.compile(r"catch\s*\([^)]*\)\s*\{\s*return\b|except(?:\s+[^:]+)?:\s*return\b"),
        "high",
        "catch/except returns a default, hiding the error instead of fixing its cause",
    ),
    (
        "parse_swallow",
        re.compile(r"JSON\.parse\b.*\bcatch\b|try\s*:\s*.*json\.loads\b"),
        "medium",
        "parse wrapped in swallow can feed malformed input downstream as if valid",
    ),
    (
        "laravel_rescue_swallow",
        re.compile(r"\brescue\s*\("),
        "high",
        "Laravel rescue() swallows the exception and returns a default; the real failure is hidden",
    ),
    (
        "laravel_report_continue",
        re.compile(r"\breport\s*\(\s*\$\w+\s*\)\s*;"),
        "medium",
        "report($e) logs the error then lets execution continue as if nothing failed",
    ),
]


def extract_python_imports(source: str) -> list[str]:
    refs: list[str] = []
    try:
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                refs.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                refs.append(node.module)
    except SyntaxError:
        pass
    return refs


def _blank_span(lines: list[str], srow: int, scol: int, erow: int, ecol: int) -> None:
    """Replace a token span with spaces, preserving line/column positions."""
    if srow == erow:
        ln = lines[srow - 1]
        lines[srow - 1] = ln[:scol] + " " * (ecol - scol) + ln[ecol:]
        return
    lines[srow - 1] = lines[srow - 1][:scol] + " " * (len(lines[srow - 1]) - scol)
    for r in range(srow, erow - 1):
        lines[r] = " " * len(lines[r])
    lines[erow - 1] = " " * ecol + lines[erow - 1][ecol:]


def scrub_python(content: str) -> str:
    """Blank out string and comment contents so patch regexes do not match them."""
    lines = content.split("\n")
    try:
        for tok in tokenize.generate_tokens(io.StringIO(content).readline):
            if tok.type in (tokenize.STRING, tokenize.COMMENT):
                _blank_span(lines, tok.start[0], tok.start[1], tok.end[0], tok.end[1])
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return content
    return "\n".join(lines)


def scrub_js(content: str) -> str:
    """Blank out JS/TS comments and string literals, preserving newlines."""
    return JS_SCRUB_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), content)


def scrub_php(content: str) -> str:
    """Blank out PHP comments and string literals, preserving newlines."""
    return PHP_SCRUB_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), content)


def extract_php_imports(source: str) -> list[str]:
    """Return referenced names/paths from PHP `use` and require/include statements."""
    refs: list[str] = []
    for m in PHP_IMPORT_RE.finditer(source):
        ref = m.group(1) or m.group(2) or m.group(3)
        if ref:
            refs.append(ref)
    return refs


def _load_band_aid_patterns() -> list:
    """Versioned patterns from patterns/band_aid_patterns_v1.json as (id, regex, priority, why).
    Missing or invalid file -> [] so the built-in list above stays in force."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "patterns", "band_aid_patterns_v1.json")
    try:
        with open(path, encoding="utf-8") as fh:
            items = json.load(fh)["patterns"]
        return [
            (i["id"], re.compile(i["regex"]), i["priority"], i["evidence_rationale"])
            for i in items
        ]
    except (OSError, ValueError, KeyError, TypeError, re.error):
        return []


_loaded_band_aid_patterns = _load_band_aid_patterns()
if _loaded_band_aid_patterns:
    BAND_AID_PATTERNS = _loaded_band_aid_patterns


def scan_file_text(rel: str, content: str) -> tuple[list[dict], list[dict]]:
    """Scan one file's source text. Returns (patches, band_aid_risks).

    Works on any source string (working-tree file or a staged git blob), so the
    pre-commit guard can scan exactly what will be committed.
    """
    is_py = rel.endswith(".py")
    is_php = rel.endswith(".php")
    if is_py:
        scrubbed = scrub_python(content)
    elif is_php:
        scrubbed = scrub_php(content)
    else:
        scrubbed = scrub_js(content)
    orig_lines = content.split("\n")
    is_ts = rel.endswith((".ts", ".tsx"))
    patches: list[dict] = []
    risks: list[dict] = []
    for idx, sline in enumerate(scrubbed.split("\n"), 1):
        snippet = orig_lines[idx - 1].strip()[:120] if idx <= len(orig_lines) else ""
        for kind, pat in PATCH_PATTERNS:
            if pat.search(sline):
                patches.append({"file": rel, "line": idx, "kind": kind, "snippet": snippet})
        if is_ts and TS_ANY_RE.search(sline):
            patches.append({"file": rel, "line": idx, "kind": "type_any", "snippet": snippet})
        for kind, pat, risk, why in BAND_AID_PATTERNS:
            if pat.search(sline):
                risks.append({
                    "file": rel, "line": idx, "kind": kind,
                    "risk": risk, "why": why, "snippet": snippet,
                })
    return patches, risks


def get_changed_files(root_dir: str) -> set[str]:
    """Return relative paths of modified/untracked files from git status."""
    changed: set[str] = set()
    try:
        res = subprocess.run(
            ["git", "-C", root_dir, "status", "--porcelain"],
            capture_output=True, text=True, timeout=10
        )
        for line in res.stdout.splitlines():
            if len(line) > 3:
                path = line[3:].strip().strip('"').replace("\\", "/")
                if " -> " in path:
                    path = path.split(" -> ", 1)[1]
                changed.add(path)
    except Exception:
        pass
    return changed


def scan_repo(root_dir: str, diff_only: bool = False) -> dict:
    root_dir = os.path.abspath(root_dir)
    changed_filter = get_changed_files(root_dir) if diff_only else None
    all_files: list[str] = []
    code_files: list[str] = []
    stray_files: list[str] = []
    patches: list[dict] = []
    band_aid_risks: list[dict] = []

    for cur, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in files:
            full = os.path.join(cur, fname)
            rel = os.path.relpath(full, root_dir).replace("\\", "/")
            if changed_filter is not None and rel not in changed_filter:
                continue
            all_files.append(rel)
            parts = set(rel.lower().split("/"))
            if STRAY_FILE_RE.search(fname) and not (parts & STRAY_SKIP_DIRS):
                stray_files.append(rel)
            _, ext = os.path.splitext(fname.lower())
            if ext in CODE_EXTS:
                code_files.append(rel)

    inbound = defaultdict(int)
    outbound = defaultdict(list)
    stem_to_files = defaultdict(list)
    cli_entry_files: set[str] = set()
    for rel in code_files:
        stem = os.path.splitext(os.path.basename(rel))[0].lower()
        stem_to_files[stem].append(rel)

    for rel in code_files:
        full = os.path.join(root_dir, rel)
        try:
            with open(full, "r", encoding="utf-8", errors="ignore") as fp:
                content = fp.read()
        except OSError:
            continue

        # Patch & band-aid scan on string/comment-scrubbed source (no self-matches).
        fp_patches, fp_risks = scan_file_text(rel, content)
        patches.extend(fp_patches)
        band_aid_risks.extend(fp_risks)

        # Dependency edges
        is_py = rel.endswith(".py")
        is_php = rel.endswith(".php")
        # Main-entry detection reuses the content already read (single read per
        # file). Both single- and double-quoted guards are checked on one string.
        if is_py and ('__name__ == "__main__"' in content or "__name__ == '__main__'" in content):
            cli_entry_files.add(rel)
        refs: list[str] = []
        if is_py:
            refs = extract_python_imports(content)
        elif is_php:
            refs = extract_php_imports(content)
        else:
            for m in JS_IMPORT_RE.finditer(content):
                ref = m.group(1) or m.group(2) or m.group(3)
                if ref:
                    refs.append(ref)

        for ref in refs:
            ref_stem = os.path.splitext(os.path.basename(ref.replace(".", "/").replace("\\", "/")))[0].lower()
            for target in stem_to_files.get(ref_stem, []):
                if target != rel:
                    outbound[rel].append(target)
                    inbound[target] += 1

    isolated = []
    if not diff_only:
        for rel in code_files:
            stem = os.path.splitext(os.path.basename(rel))[0].lower()
            if inbound[rel] == 0 and rel not in cli_entry_files and stem not in PROTECTED_NAMES and not stem.endswith(".config"):
                isolated.append(rel)

    return {
        "root": root_dir,
        "ci": _detect_ci_env(),
        "total_files": len(all_files),
        "code_files": len(code_files),
        "stray_files": stray_files,
        "isolated_code_files": isolated,
        "isolated_confidence": "low -- stem-match heuristic, not path-resolved; verify before deleting",
        "patch_count": len(patches),
        "patches": patches[:100],
        "band_aid_count": len(band_aid_risks),
        "band_aid_risks": band_aid_risks[:100],
    }


def _load_alias_map() -> dict:
    """Import aliases such as {"@/": "src/"} from env AI_PATCH_ALIAS_MAP (JSON). Bad JSON -> {}."""
    raw = os.getenv("AI_PATCH_ALIAS_MAP", "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items()}


def _detect_monorepo(root_dir: str) -> bool:
    """True when the root holds a workspace marker: nx.json, turbo.json, workspace.json,
    pnpm-workspace.yaml, lerna.json, or a package.json with "workspaces"."""
    for name in ("nx.json", "turbo.json", "workspace.json", "pnpm-workspace.yaml", "lerna.json"):
        if os.path.isfile(os.path.join(root_dir, name)):
            return True
    pkg = os.path.join(root_dir, "package.json")
    if os.path.isfile(pkg):
        try:
            with open(pkg, encoding="utf-8") as fh:
                return "workspaces" in json.load(fh)
        except (OSError, ValueError):
            return False
    return False


DYNAMIC_IMPORT_RE = re.compile(r"""\bimport\s*\(\s*(['"`])([^'"`$\n]+)\1\s*\)""")


def _track_dynamic_imports(source: str) -> dict:
    """Find literal import('path') calls. Template strings with ${} and variables are not literal."""
    found = [m.group(2) for m in DYNAMIC_IMPORT_RE.finditer(source)]
    return {"dynamic_imports": found, "count": len(found)}


if __name__ == "__main__":
    args = sys.argv[1:]
    diff_only = "--diff" in args
    paths = [a for a in args if a != "--diff"]
    target = paths[0] if paths else "."
    report = scan_repo(target, diff_only=diff_only)
    print(json.dumps(report, indent=2))



def _detect_ci_env() -> dict:
    """Detect the CI environment and return relevant environment variables.

    Returns dict with keys:
    - ci_name: name of CI system (github_actions, gitlab_ci, etc.) or None
    - ci_run_id: CI run identifier
    - ci_branch: current branch
    - ci_event_type: push, pull_request, etc.
    """
    ci_info = {
        "ci_name": None,
        "ci_run_id": None,
        "ci_branch": None,
        "ci_event_type": None,
    }

    # GitHub Actions
    if os.getenv("GITHUB_ACTIONS"):
        ci_info["ci_name"] = "github_actions"
        ci_info["ci_run_id"] = os.getenv("GITHUB_RUN_ID", "")
        ci_info["ci_branch"] = os.getenv("GITHUB_REF", "").replace("refs/heads/", "")
        ci_info["ci_event_type"] = os.getenv("GITHUB_EVENT_NAME", "push")
        if os.getenv("GITHUB_EVENT_NAME") == "pull_request":
            ci_info["ci_event_type"] = "pull_request"

    # GitLab CI
    if os.getenv("CI") and os.getenv("GITLAB_CI"):
        ci_info["ci_name"] = "gitlab_ci"
        ci_info["ci_run_id"] = os.getenv("CI_JOB_ID", "")
        ci_info["ci_branch"] = os.getenv("CI_COMMIT_REF_NAME", "")
        ci_info["ci_event_type"] = "push"

    # Azure Pipelines
    if os.getenv("BUILD_SOURCE"):
        ci_info["ci_name"] = "azure_pipelines"
        ci_info["ci_run_id"] = os.getenv("BUILD_BUILD_ID", "")
        ci_info["ci_branch"] = os.getenv("BUILD_SOURCEBRANCHNAME", "")

    # CircleCI
    if os.getenv("CIRCLECI"):
        ci_info["ci_name"] = "circleci"
        ci_info["ci_run_id"] = os.getenv("CIRCLE_BUILD_NUM", "")
        ci_info["ci_branch"] = os.getenv("CIRCLE_BRANCH", "")

    # Bitrise
    if os.getenv("BITRISE_IO"):
        ci_info["ci_name"] = "bitrise"
        ci_info["ci_run_id"] = os.getenv("BITRISE_BUILD_ID", "")
        ci_info["ci_branch"] = os.getenv("BITRISE_GIT_BRANCH", "")

    return ci_info


def _get_ci_env_var(var_name: str, default: str = "") -> str:
    """Get CI environment variable with fallback.

    Checks multiple CI systems for the same variable.
    """
    # GitHub Actions variables
    gh_vars = {
        "CI": os.getenv("GITHUB_ACTIONS"),
        "CI_RUN_ID": os.getenv("GITHUB_RUN_ID"),
        "CI_BRANCH": os.getenv("GITHUB_REF", "").replace("refs/heads/", ""),
    }

    # GitLab CI variables
    gl_vars = {
        "CI": os.getenv("CI"),
        "CI_RUN_ID": os.getenv("CI_JOB_ID"),
        "CI_BRANCH": os.getenv("CI_COMMIT_REF_NAME"),
    }

    # Azure Pipelines variables
    az_vars = {
        "CI": True,
        "CI_RUN_ID": os.getenv("BUILD_BUILD_ID"),
        "CI_BRANCH": os.getenv("BUILD_SOURCEBRANCHNAME"),
    }

    # Check in order: GitHub Actions, GitLab CI, Azure Pipelines
    if var_name in gh_vars and gh_vars[var_name] is not None:
        return gh_vars[var_name]
    if var_name in gl_vars and gl_vars[var_name] is not None:
        return gl_vars[var_name]
    if var_name in az_vars:
        return az_vars[var_name]

    return default
