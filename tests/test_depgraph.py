import json
import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, SCRIPTS)
import depgraph  # noqa: E402
import cleanup  # noqa: E402


def w(root, rel, text=""):
    p = os.path.join(root, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(p) or root, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def edge(g, frm, to):
    return [e for e in g["edges"] if e["from"] == frm and e["to"] == to]


class TestJsNpm(unittest.TestCase):
    def test_relative_alias_dynamic_and_npm(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "src/a.js",
              "import b from './b.js';\n"
              "import c from '@/c';\n"
              "const d = import('./dyn.js');\n"
              "import _ from 'lodash';\n"
              "import s from '@scope/pkg';\n")
            w(tmp, "src/b.js", "export default 1;\n")
            w(tmp, "src/c.js", "export default 2;\n")
            w(tmp, "src/dyn.js", "export default 3;\n")
            w(tmp, "package.json", json.dumps({
                "dependencies": {"lodash": "^4", "unusedpkg": "^1"},
                "devDependencies": {"@scope/pkg": "^1"},
                "scripts": {"build": "vite build"}}))
            g = depgraph.analyze(tmp)
            self.assertTrue(edge(g, "src/a.js", "src/b.js"))
            self.assertEqual(edge(g, "src/a.js", "src/b.js")[0]["confidence"], "confirmed")
            self.assertTrue(edge(g, "src/a.js", "src/c.js"))         # @/ alias -> src/
            dyn = edge(g, "src/a.js", "src/dyn.js")[0]
            self.assertEqual(dyn["confidence"], "uncertain")          # dynamic import
            self.assertIn("lodash", g["npm"]["used"])
            self.assertIn("@scope/pkg", g["npm"]["used"])
            self.assertIn("unusedpkg", g["npm"]["unused_dependencies"])
            self.assertNotIn("lodash", g["npm"]["unused_dependencies"])
            self.assertEqual(g["npm"]["scripts"]["build"], "vite build")

    def test_missing_reference_is_unresolved_not_false_edge(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "m.js", "import x from './nope.js';\n")
            g = depgraph.analyze(tmp)
            self.assertEqual(g["edges"], [])
            self.assertTrue(any(u["ref"] == "./nope.js" for u in g["unresolved"]))

    def test_circular_dependency_detected_without_hang(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "c1.js", "import './c2.js';\n")
            w(tmp, "c2.js", "import './c1.js';\n")
            g = depgraph.analyze(tmp)
            self.assertTrue(g["cycle"])  # non-empty cycle reported
            self.assertIn("c1.js", g["cycle"])


class TestBlade(unittest.TestCase):
    def test_extends_include_and_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "resources/views/layouts/app.blade.php", "<html>@yield('c')</html>\n")
            w(tmp, "resources/views/partials/nav.blade.php", "<nav></nav>\n")
            w(tmp, "resources/views/home.blade.php",
              "@extends('layouts.app')\n@include('partials.nav')\n<x-alert/>\n")
            g = depgraph.analyze(tmp)
            self.assertTrue(edge(g, "resources/views/home.blade.php",
                                 "resources/views/layouts/app.blade.php"))
            self.assertTrue(edge(g, "resources/views/home.blade.php",
                                 "resources/views/partials/nav.blade.php"))
            # x-alert has no matching component file -> unresolved, probable (not a fact)
            self.assertTrue(any(u["kind"] == "x-component" and u["ref"] == "alert"
                                for u in g["unresolved"]))

    def test_unresolved_include_is_probable(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "resources/views/x.blade.php", "@include('does.not.exist')\n")
            g = depgraph.analyze(tmp)
            u = [u for u in g["unresolved"] if u["ref"] == "does.not.exist"]
            self.assertEqual(u[0]["confidence"], "probable")


class TestReferencedEvidence(unittest.TestCase):
    def test_referenced_rels_threshold_excludes_uncertain(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "a.js", "const d = import('./dyn.js');\n")
            w(tmp, "dyn.js", "export default 1;\n")
            self.assertNotIn("dyn.js", depgraph.referenced_rels(tmp, "probable"))
            self.assertIn("dyn.js", depgraph.referenced_rels(tmp, "uncertain"))

    def test_cleanup_refuses_to_recommend_referenced_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            w(tmp, "a.js", "import b from './b.js';\n")
            w(tmp, "b.js", "export default 1;\n")
            entries = cleanup.plan(tmp, ["b.js"])
            self.assertFalse(entries[0]["recommended"])
            self.assertIn("dependency graph", entries[0]["reason"])


if __name__ == "__main__":
    unittest.main()
