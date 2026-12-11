#!/usr/bin/env python3
"""R1557: sync_frontend.py --check exits 0 / 1 / 2 (UI spec A.4).

A fixture css written from brand/tokens.py itself gives 0; the same
fixture with --background changed gives 1 and names `base` (sabotage);
a missing file gives 2. Pure Python.

    python3 brand/tools/test_sync_frontend_r1557.py   -> SYNC_FRONTEND_TESTS_OK
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "sync_frontend.py")
sys.path.insert(0, HERE)
import sync_frontend as sf  # noqa: E402


def fixture_css(change=None):
    """globals.css with every cited property at the tokens' value."""
    pairs = sf.cited_pairs()
    vals = sf.token_values()
    out = ['@import "tailwindcss";', "@custom-variant dark (&:where(.dark, .dark *));"]
    for mode, sel in (("light", ":root"), ("dark", ".dark")):
        out.append("%s {" % sel)
        out.append("  /* fixture */")
        out.append("  --font-sans: Inter, sans-serif;")
        for tok, prop in pairs[mode]:
            v = vals[mode][tok]
            if change and change[0] == mode and change[1] == prop:
                v = change[2]
            out.append("  %s: %s;" % (prop, v.upper()))
        out.append("}")
    out.append("body { background: var(--background); }")
    return "\n".join(out) + "\n"


def run(*args):
    p = subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True)
    return p.returncode, p.stdout


class SyncFrontend(unittest.TestCase):

    def write(self, text):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d))
        p = os.path.join(d, "globals.css")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def test_the_cited_pairs_are_read(self):
        pairs = sf.cited_pairs()
        light = dict(pairs["light"])
        self.assertEqual(light["base"], "--background")
        self.assertEqual(light["text"], "--text-primary")
        self.assertEqual(light["btn_bg"], "--button-primary-bg")
        self.assertNotIn("sunken", dict(pairs["dark"]), "AUTHORED: no property cited")
        self.assertGreaterEqual(len(pairs["light"]), 14)

    def test_same_exits_0(self):
        rc, out = run("--check", "--css", self.write(fixture_css()))
        self.assertEqual(rc, 0, out)
        self.assertNotIn("FAIL", out)
        self.assertIn("PASS same", out)

    def test_sabotage_drift_exits_1_and_names_base(self):
        rc, out = run("--check", "--css",
                      self.write(fixture_css(("light", "--background", "#ffffff"))))
        self.assertEqual(rc, 1, out)
        bad = [ln for ln in out.split("\n") if ln.startswith("FAIL")]
        self.assertEqual(len(bad), 1, out)
        self.assertIn("base", bad[0])
        self.assertIn("tokens #f5f5f5, frontend #ffffff", bad[0].lower())

    def test_missing_property_is_drift(self):
        css = fixture_css().replace("  --text-primary: #111827;\n", "")
        rc, out = run("--check", "--css", self.write(css))
        self.assertEqual(rc, 1, out)
        self.assertIn("frontend missing", out)

    def test_missing_file_exits_2(self):
        rc, out = run("--check", "--css", os.path.join(tempfile.gettempdir(), "no-such-dir", "globals.css"))
        self.assertEqual(rc, 2, out)
        self.assertIn("CANNOT DETERMINE: no frontend checkout", out)

    def test_no_env_exits_2(self):
        env = dict(os.environ)
        env.pop("ATECH_FRONTEND_DIR", None)
        p = subprocess.run([sys.executable, TOOL, "--check"], capture_output=True,
                           text=True, env=env)
        self.assertEqual(p.returncode, 2, p.stdout)

    def test_it_writes_nothing(self):
        before = {f: os.path.getmtime(os.path.join(HERE, "..", f))
                  for f in ("tokens.py",)}
        run("--check", "--css", self.write(fixture_css(("dark", "--background", "#000000"))))
        after = {f: os.path.getmtime(os.path.join(HERE, "..", f)) for f in before}
        self.assertEqual(before, after)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("SYNC_FRONTEND_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
