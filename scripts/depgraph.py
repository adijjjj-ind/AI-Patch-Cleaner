#!/usr/bin/env python3
"""Cross-language dependency graph for AI-Patch-Cleaner (Blade / Vue / JS-TS / npm).

Goal: not just "which files import what", but evidence of real dependency
relationships, each tagged with an honest confidence level:

  confirmed  - an explicit static import / @include / @extends that resolves to
               an existing file.
  probable   - a reference by convention (Blade <x-foo> component, a view name
               that matches a file by stem) where resolution is a best guess.
  uncertain  - a dynamic/computed reference (import(...), variable view names)
               whose target cannot be known statically.

Nothing is ever reported as "dead". The graph only tells cleanup which files
HAVE inbound references (evidence they are used); the absence of a reference is
reported as "no evidence", not proof of death.

Stdlib only; Windows + POSIX.
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repo_graph  # noqa: E402

JS_EXTS = [".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".vue"]
RESOLVE_SUFFIXES = JS_EXTS + ["/index.js", "/index.ts", "/index.vue"]

# Static `from '...'`, dynamic `import('...')`, and `require('...')`.
_IMPORT_RE = re.compile(
    r"""import\s+[^;'"]*?\s+from\s+['"]([^'"]+)['"]"""   # import x from '...'
    r"""|import\s*['"]([^'"]+)['"]"""                      # side-effect: import '...'
    r"""|import\s*\(\s*['"]([^'"]+)['"]\s*\)"""            # dynamic: import('...')
    r"""|require\s*\(\s*['"]([^'"]+)['"]\s*\)"""           # require('...')
)
# Blade directives that reference another view/layout/component.
_BLADE_RE = re.compile(
    r"@(includeIf|includeWhen|includeFirst|includeUnless|include|extends|each|component)\s*\(\s*['\"]([^'\"]+)['\"]"
)
# Blade <x-...> components (probable).
_BLADE_X_RE = re.compile(r"<x-([A-Za-z0-9][A-Za-z0-9.\-]*)")


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fp:
            return fp.read()
    except OSError:
        return ""


def _list_files(root: str) -> list[str]:
    out: list[str] = []
    for cur, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in repo_graph.SKIP_DIRS]
        for fn in files:
            out.append(os.path.relpath(os.path.join(cur, fn), root).replace("\\", "/"))
    return out


def _resolve_js(from_rel: str, spec: str, rel_set: set[str]) -> str | None:
    """Resolve a relative or @/-aliased import spec to an existing file rel."""
    if spec.startswith("@/"):
        base = "src/" + spec[2:]
    elif spec.startswith("./") or spec.startswith("../") or spec.startswith("/"):
        base = os.path.normpath(os.path.join(os.path.dirname(from_rel), spec)).replace("\\", "/")
    else:
        return None  # bare specifier -> npm, not a file edge
    base = base.lstrip("./")
    if base in rel_set:
        return base
    for suf in RESOLVE_SUFFIXES:
        cand = base + suf
        if cand in rel_set:
            return cand
    return None


def _npm_base(spec: str) -> str | None:
    if spec.startswith(".") or spec.startswith("/") or spec.startswith("@/"):
        return None
    if spec.startswith("@"):
        parts = spec.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else spec
    return spec.split("/")[0]


def _blade_index(rel_set: set[str]) -> dict[str, str]:
    """Map a Blade view name (dotted) to its file rel, e.g. 'layouts.app' ->
    resources/views/layouts/app.blade.php."""
    idx: dict[str, str] = {}
    for rel in rel_set:
        if not rel.endswith(".blade.php"):
            continue
        name = rel[:-len(".blade.php")]
        for prefix in ("resources/views/", "views/"):
            if name.startswith(prefix):
                name = name[len(prefix):]
                break
        idx[name.replace("/", ".")] = rel
    return idx


def parse_package_json(root: str, rel_set: set[str]) -> dict:
    declared: dict[str, str] = {}
    scripts: dict[str, str] = {}
    for rel in rel_set:
        if os.path.basename(rel) != "package.json":
            continue
        try:
            data = json.loads(_read(os.path.join(root, rel)))
        except (json.JSONDecodeError, ValueError):
            continue
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            if isinstance(data.get(key), dict):
                declared.update({k: str(v) for k, v in data[key].items()})
        if isinstance(data.get("scripts"), dict):
            scripts.update({k: str(v) for k, v in data["scripts"].items()})
    return {"declared": declared, "scripts": scripts}


def _find_cycle(edges: list[dict]) -> list[str]:
    """Return one dependency cycle (list of file rels) if any, else []."""
    graph: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if e["to"]:
            graph[e["from"]].append(e["to"])
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = defaultdict(int)
    stack: list[str] = []

    def dfs(node: str) -> list[str]:
        color[node] = GRAY
        stack.append(node)
        for nxt in graph.get(node, []):
            if color[nxt] == GRAY:
                return stack[stack.index(nxt):] + [nxt]
            if color[nxt] == WHITE:
                found = dfs(nxt)
                if found:
                    return found
        stack.pop()
        color[node] = BLACK
        return []

    for n in list(graph):
        if color[n] == WHITE:
            found = dfs(n)
            if found:
                return found
    return []


def analyze(root: str) -> dict:
    root = os.path.abspath(root)
    all_rels = _list_files(root)
    rel_set = set(all_rels)
    blade_idx = _blade_index(rel_set)

    edges: list[dict] = []
    unresolved: list[dict] = []
    npm_used: set[str] = set()

    for rel in all_rels:
        _, ext = os.path.splitext(rel.lower())
        is_js = ext in (".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".vue")
        is_blade = rel.endswith(".blade.php")
        if not (is_js or is_blade):
            continue
        content = _read(os.path.join(root, rel))

        if is_js:
            for m in _IMPORT_RE.finditer(content):
                from_spec, side_spec, dyn_spec, req_spec = m.groups()
                spec = from_spec or side_spec or dyn_spec or req_spec
                if not spec:
                    continue
                npm = _npm_base(spec)
                if npm:
                    npm_used.add(npm)
                    continue
                target = _resolve_js(rel, spec, rel_set)
                confidence = "uncertain" if dyn_spec else "confirmed"
                kind = "dynamic_import" if dyn_spec else "import"
                if target:
                    edges.append({"from": rel, "to": target, "ref": spec,
                                  "kind": kind, "confidence": confidence})
                else:
                    unresolved.append({"from": rel, "to": None, "ref": spec,
                                       "kind": kind, "confidence": "uncertain"})

        if is_blade:
            for m in _BLADE_RE.finditer(content):
                directive, name = m.group(1), m.group(2)
                target = blade_idx.get(name)
                if target:
                    edges.append({"from": rel, "to": target, "ref": name,
                                  "kind": f"@{directive}", "confidence": "confirmed"})
                else:
                    unresolved.append({"from": rel, "to": None, "ref": name,
                                       "kind": f"@{directive}", "confidence": "probable"})
            for m in _BLADE_X_RE.finditer(content):
                comp = m.group(1)
                dotted = "components." + comp.replace("-", "")
                target = blade_idx.get(dotted) or blade_idx.get(comp)
                if target:
                    edges.append({"from": rel, "to": target, "ref": comp,
                                  "kind": "x-component", "confidence": "probable"})
                else:
                    unresolved.append({"from": rel, "to": None, "ref": comp,
                                       "kind": "x-component", "confidence": "probable"})

    inbound: dict[str, int] = defaultdict(int)
    for e in edges:
        inbound[e["to"]] += 1

    npm_info = parse_package_json(root, rel_set)
    declared = npm_info["declared"]
    unused = sorted(set(declared) - npm_used)

    return {
        "root": root,
        "edges": edges,
        "unresolved": unresolved,
        "referenced": dict(inbound),
        "npm": {
            "declared": sorted(declared),
            "used": sorted(npm_used),
            "unused_dependencies": unused,
            "scripts": npm_info["scripts"],
        },
        "cycle": _find_cycle(edges),
    }


def referenced_rels(root: str, min_confidence: str = "probable") -> set[str]:
    """Files that have inbound references at >= the given confidence (evidence of
    use). 'confirmed' only, or 'probable' and above. Used by cleanup as evidence."""
    order = {"confirmed": 2, "probable": 1, "uncertain": 0}
    threshold = order.get(min_confidence, 1)
    g = analyze(root)
    out: set[str] = set()
    for e in g["edges"]:
        if e["to"] and order.get(e["confidence"], 0) >= threshold:
            out.add(e["to"])
    return out


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(analyze(target), indent=2))
