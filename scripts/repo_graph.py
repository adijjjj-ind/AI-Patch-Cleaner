#!/usr/bin/env python3
"""
Built-in zero-dependency dependency graph & AI-patch scanner for AI-Patch-Cleaner.
Works standalone without requiring external graphify, knip, or vulture installs.
"""

import ast
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", ".next", ".venv", "venv",
    "__pycache__", "graphify-out", ".agents", ".gemini", ".kiro", "_ai_cleaner_trash",
}
CODE_EXTS = {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs"}
PROTECTED_NAMES = {
    "main", "index", "app", "server", "cli", "preload", "background",
    "popup", "content", "manifest", "setup", "manage", "conftest",
}

JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+['"]([^'"]+)['"]|import\s*\(\s*['"]([^'"]+)['"]\s*\)|require\s*\(\s*['"]([^'"]+)['"]\s*\))"""
)
PATCH_PATTERNS = [
    ("swallowed_catch", re.compile(r"catch\s*\([^)]*\)\s*\{\s*\}|except(?:\s+[^:]+)?:\s*pass\b")),
    ("hack_comment", re.compile(r"\b(TODO|FIXME|HACK|workaround|band-?aid)\b", re.IGNORECASE)),
    ("type_suppress", re.compile(r"@ts-ignore|@ts-nocheck|#\s*type:\s*ignore|:\s*any\b")),
    ("timing_hack", re.compile(r"setTimeout\s*\(|time\.sleep\s*\(")),
    ("hardcoded_url_ip", re.compile(r"http://(?!localhost\b|127\.0\.0\.1\b)[^\s'\"`>]+|\b(?:\d{1,3}\.){3}\d{1,3}\b")),
]
STRAY_FILE_RE = re.compile(
    r"(^test[_-]|[_-]test\.|^debug|[_-]tmp|\.bak$|\.tmp$|_old\.|_v2\.|New Text Document)",
    re.IGNORECASE,
)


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

    for cur, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in files:
            full = os.path.join(cur, fname)
            rel = os.path.relpath(full, root_dir).replace("\\", "/")
            if changed_filter is not None and rel not in changed_filter:
                continue
            all_files.append(rel)
            if STRAY_FILE_RE.search(fname):
                stray_files.append(rel)
            _, ext = os.path.splitext(fname.lower())
            if ext in CODE_EXTS:
                code_files.append(rel)

    inbound = defaultdict(int)
    outbound = defaultdict(list)
    stem_to_files = defaultdict(list)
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

        # Patch & slop scan
        for idx, line in enumerate(content.splitlines(), 1):
            for kind, pat in PATCH_PATTERNS:
                if pat.search(line):
                    patches.append({
                        "file": rel,
                        "line": idx,
                        "kind": kind,
                        "snippet": line.strip()[:120],
                    })

        # Dependency edges
        refs: list[str] = []
        if rel.endswith(".py"):
            refs = extract_python_imports(content)
        else:
            for m in JS_IMPORT_RE.finditer(content):
                ref = m.group(1) or m.group(2) or m.group(3)
                if ref:
                    refs.append(ref)

        for ref in refs:
            ref_stem = os.path.splitext(os.path.basename(ref.replace(".", "/")))[0].lower()
            for target in stem_to_files.get(ref_stem, []):
                if target != rel:
                    outbound[rel].append(target)
                    inbound[target] += 1

    isolated = []
    cli_entry_files: set[str] = set()
    if not diff_only:
        for rel in code_files:
            full = os.path.join(root_dir, rel)
            try:
                with open(full, "r", encoding="utf-8", errors="ignore") as fp:
                    if '__name__ == "__main__"' in fp.read() or "__name__ == '__main__'" in fp.read():
                        cli_entry_files.add(rel)
            except OSError:
                pass
        for rel in code_files:
            stem = os.path.splitext(os.path.basename(rel))[0].lower()
            if inbound[rel] == 0 and rel not in cli_entry_files and stem not in PROTECTED_NAMES and not stem.endswith(".config"):
                isolated.append(rel)

    return {
        "root": root_dir,
        "total_files": len(all_files),
        "code_files": len(code_files),
        "stray_files": stray_files,
        "isolated_code_files": isolated,
        "patch_count": len(patches),
        "patches": patches[:100],
    }


if __name__ == "__main__":
    args = sys.argv[1:]
    diff_only = "--diff" in args
    paths = [a for a in args if a != "--diff"]
    target = paths[0] if paths else "."
    report = scan_repo(target, diff_only=diff_only)
    print(json.dumps(report, indent=2))
