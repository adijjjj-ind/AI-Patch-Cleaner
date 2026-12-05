#!/usr/bin/env python3
"""Cross-language dependency graph for AI-Patch-Cleaner (Blade / Vue / JS-TS / npm).

Evidence of real dependency relationships, each tagged with an honest confidence:
  confirmed  - explicit static import / export-from / @include / @extends that
               resolves to an existing file.
  probable   - a reference by convention (Blade <x-foo>, a view name) that could
               not be resolved to a file but is a plausible target.
  uncertain  - a dynamic/computed reference: import(var), require(expr), a dynamic
               literal import, or a Blade directive with a computed view name.

Nothing is reported as "dead". The graph only tells cleanup which files HAVE
inbound references at a given confidence; absence of a reference is "no evidence",
never proof of death. Cleanup uses >= 'probable' as evidence -- never 'uncertain'.

Stdlib only; Windows + POSIX.
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repo_graph  # noqa: E402

JS_EXTS = (".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".vue")
RESOLVE_SUFFIXES = list(JS_EXTS) + ["/index.js", "/index.ts", "/index.vue"]
_CONF_ORDER = {"confirmed": 2, "probable": 1, "uncertain": 0}

# Literal imports: import-from, export-from (re-export), side-effect, dynamic
# literal import('...'), require('...').
_IMPORT_RE = re.compile(
    r"""import\s+[^;'"]*?\s+from\s+['"]([^'"]+)['"]"""
    r"""|export\s+[^;'"]*?\s+from\s+['"]([^'"]+)['"]"""
    r"""|import\s*['"]([^'"]+)['"]"""
    r"""|import\s*\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|require\s*\(\s*['"]([^'"]+)['"]\s*\)"""
)
# Computed (non-literal) dynamic import / require -> uncertain, unresolvable.
_COMPUTED_RE = re.compile(r"""\b(import|require)\s*\(\s*(?!['"])""")
_JS_COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)

_BLADE_DIR_RE = re.compile(
    r"@(includeIf|includeWhen|includeUnless|includeFirst|include|extends|each|component)\b\s*\(([^)]*)\)",
    re.DOTALL,
)
_BLADE_X_RE = re.compile(r"<x-([A-Za-z0-9][A-Za-z0-9.\-]*)")
_STR_RE = re.compile(r"['\"]([^'\"]+)['\"]")
_BLADE_COMMENT_RE = re.compile(r"\{\{--.*?--\}\}", re.DOTALL)


def _blank(match_text: str) -> str:
    return re.sub(r"[^\n]", " ", match_text)


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fp:
            return fp.read()
    except OSError:
        return ""


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _list_files(root: str) -> list[str]:
    out: list[str] = []
    for cur, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in repo_graph.SKIP_DIRS]
        for fn in files:
            out.append(os.path.relpath(os.path.join(cur, fn), root).replace("\\", "/"))
    return out


def _resolve_js(from_rel: str, spec: str, rel_set: set[str]) -> str | None:
    """Resolve a relative or @/-aliased spec to an existing file rel, or None.
    Never strips arbitrary characters; an import escaping the root is not mapped."""
    if spec.startswith("@/"):
        base = os.path.normpath("src/" + spec[2:]).replace("\\", "/")
    elif spec[:1] == "." or spec[:1] == "/":
        base = os.path.normpath(os.path.join(os.path.dirname(from_rel), spec)).replace("\\", "/")
    else:
        return None  # bare specifier -> npm, not a file edge
    if base == ".." or base.startswith("../") or base.startswith("/") or os.path.isabs(base):
        return None  # escapes the project root
    if base in rel_set:
        return base
    for suf in RESOLVE_SUFFIXES:
        if base + suf in rel_set:
            return base + suf
    return None


def _npm_base(spec: str) -> str | None:
    if spec[:1] in (".", "/") or spec.startswith("@/"):
        return None
    if spec.startswith("@"):
        parts = spec.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else spec
    return spec.split("/")[0]


def _blade_index(rel_set: set[str]) -> dict[str, str]:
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


def _packages(root: str, rel_set: set[str]) -> list[dict]:
    """Every package.json becomes a workspace rooted at its directory."""
    pkgs: list[dict] = []
    for rel in rel_set:
        if os.path.basename(rel) != "package.json":
            continue
        try:
            data = json.loads(_read(os.path.join(root, rel)))
        except (json.JSONDecodeError, ValueError):
            continue
        declared: dict[str, str] = {}
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            if isinstance(data.get(key), dict):
                declared.update({k: str(v) for k, v in data[key].items()})
        scripts = {k: str(v) for k, v in data.get("scripts", {}).items()} \
            if isinstance(data.get("scripts"), dict) else {}
        pkgdir = os.path.dirname(rel)
        pkgs.append({"dir": pkgdir, "declared": declared, "scripts": scripts,
                     "used": set()})
    # deepest dir first so a file maps to its nearest package
    pkgs.sort(key=lambda p: len(p["dir"]), reverse=True)
    return pkgs


def _owning_package(pkgs: list[dict], rel: str) -> dict | None:
    for p in pkgs:
        d = p["dir"]
        if d == "" or rel == d or rel.startswith(d + "/"):
            return p
    return None


def _find_cycle(edges: list[dict]) -> list[str]:
    """Return one dependency cycle (iterative DFS; safe for deep/large graphs)."""
    graph: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if e["to"]:
            graph[e["from"]].append(e["to"])
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = defaultdict(int)
    for start in list(graph):
        if color[start] != WHITE:
            continue
        stack = [(start, iter(graph.get(start, [])))]
        path = [start]
        color[start] = GRAY
        while stack:
            _node, it = stack[-1]
            advanced = False
            for nxt in it:
                if color[nxt] == GRAY:
                    return path[path.index(nxt):] + [nxt]
                if color[nxt] == WHITE:
                    color[nxt] = GRAY
                    path.append(nxt)
                    stack.append((nxt, iter(graph.get(nxt, []))))
                    advanced = True
                    break
            if not advanced:
                color[stack.pop()[0]] = BLACK
                path.pop()
    return []


def analyze(root: str) -> dict:
    root = os.path.abspath(root)
    all_rels = _list_files(root)
    rel_set = set(all_rels)
    blade_idx = _blade_index(rel_set)
    pkgs = _packages(root, rel_set)

    edges: list[dict] = []
    unresolved: list[dict] = []

    for rel in all_rels:
        _, ext = os.path.splitext(rel.lower())
        is_js = ext in JS_EXTS
        is_blade = rel.endswith(".blade.php")
        if not (is_js or is_blade):
            continue
        raw = _read(os.path.join(root, rel))

        if is_js:
            content = _JS_COMMENT_RE.sub(lambda m: _blank(m.group(0)), raw)  # blank comments
            owner = _owning_package(pkgs, rel)
            for m in _IMPORT_RE.finditer(content):
                imp, exp, side, dyn, req = m.groups()
                spec = imp or exp or side or dyn or req
                line = _line_of(content, m.start())
                npm = _npm_base(spec)
                if npm:
                    if owner is not None:
                        owner["used"].add(npm)
                    continue
                target = _resolve_js(rel, spec, rel_set)
                if exp:
                    kind, conf = "reexport", "confirmed"
                elif dyn:
                    kind, conf = "dynamic_import", "uncertain"
                else:
                    kind, conf = "import", "confirmed"
                if target:
                    edges.append({"from": rel, "to": target, "ref": spec, "line": line,
                                  "kind": kind, "confidence": conf})
                else:
                    unresolved.append({"from": rel, "to": None, "ref": spec, "line": line,
                                       "kind": kind, "confidence": "uncertain"})
            for m in _COMPUTED_RE.finditer(content):
                unresolved.append({"from": rel, "to": None, "ref": "(computed)",
                                   "line": _line_of(content, m.start()),
                                   "kind": f"computed_{m.group(1)}", "confidence": "uncertain"})

        if is_blade:
            content = _BLADE_COMMENT_RE.sub(lambda m: _blank(m.group(0)), raw)
            for m in _BLADE_DIR_RE.finditer(content):
                directive, args = m.group(1), m.group(2)
                line = _line_of(content, m.start())
                names = _STR_RE.findall(args)
                if not names:
                    unresolved.append({"from": rel, "to": None, "ref": "(computed)", "line": line,
                                       "kind": f"@{directive}", "confidence": "uncertain"})
                    continue
                for name in names:
                    target = blade_idx.get(name)
                    if target:
                        edges.append({"from": rel, "to": target, "ref": name, "line": line,
                                      "kind": f"@{directive}", "confidence": "confirmed"})
                    else:
                        unresolved.append({"from": rel, "to": None, "ref": name, "line": line,
                                           "kind": f"@{directive}", "confidence": "probable"})
            for m in _BLADE_X_RE.finditer(content):
                comp = m.group(1)
                line = _line_of(content, m.start())
                target = blade_idx.get("components." + comp.replace("-", "")) or blade_idx.get(comp)
                if target:
                    edges.append({"from": rel, "to": target, "ref": comp, "line": line,
                                  "kind": "x-component", "confidence": "probable"})
                else:
                    unresolved.append({"from": rel, "to": None, "ref": comp, "line": line,
                                       "kind": "x-component", "confidence": "probable"})

    inbound: dict[str, int] = defaultdict(int)
    for e in edges:
        inbound[e["to"]] += 1

    all_used: set[str] = set()
    pkg_out = []
    agg_unused: set[str] = set()
    for p in pkgs:
        unused = sorted(set(p["declared"]) - p["used"])
        agg_unused.update(unused)
        all_used.update(p["used"])
        pkg_out.append({"dir": p["dir"], "declared": sorted(p["declared"]),
                        "used": sorted(p["used"]), "unused": unused,
                        "scripts": p["scripts"]})

    return {
        "root": root,
        "edges": edges,
        "unresolved": unresolved,
        "referenced": dict(inbound),
        "npm": {
            "packages": pkg_out,
            "used": sorted(all_used),
            "unused_dependencies": sorted(agg_unused),
            "scripts": {k: v for p in pkg_out for k, v in p["scripts"].items()},
        },
        "cycle": _find_cycle(edges),
    }


def referenced_counts(root: str, min_confidence: str = "probable") -> dict[str, int]:
    """Files with inbound references at >= min_confidence, mapped to a count.
    This is the single confidence-aware evidence API cleanup relies on."""
    threshold = _CONF_ORDER.get(min_confidence, 1)
    counts: dict[str, int] = defaultdict(int)
    for e in analyze(root)["edges"]:
        if e["to"] and _CONF_ORDER.get(e["confidence"], 0) >= threshold:
            counts[e["to"]] += 1
    return dict(counts)


def referenced_rels(root: str, min_confidence: str = "probable") -> set[str]:
    return set(referenced_counts(root, min_confidence))


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(analyze(target), indent=2))
