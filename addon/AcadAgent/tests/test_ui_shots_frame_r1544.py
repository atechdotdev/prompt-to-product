"""R1544: the screenshot harness frame (tools/ui_shots/, INT-C10).

    cd addon/AcadAgent/tests && python3 -m unittest test_ui_shots_frame_r1544

Pure Python (no Qt, no FreeCAD): any python3 runs it.
- The plug-in loader reads surfaces/*.py in name order and returns every
  (area, name, build_fn); a plug-in that raises at import, or whose
  SURFACES is malformed, is recorded in `errors` and the others still load.
  Sabotage: the same loader stopping at the first error loses the good one.
- `--only surfaces:NAME` keeps one file.
- No personal path in tools/ui_shots (the harness defaults to the
  repository it is in and to $ATECH_APP_TREE).
- The harness starts the app with ATECH_UI_PROVIDERS=1 and records the
  text boxes and the three manifest numbers (read from its source: the
  in-app side only runs inside FreeCAD).
"""
import importlib.util
import inspect
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SHOTS = os.path.join(REPO, "tools", "ui_shots")


def load_grab():
    spec = importlib.util.spec_from_file_location("grab_ui_r1544",
                                                  os.path.join(SHOTS, "grab_ui.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = '''
def build_a(ctx):
    return None


def build_b(ctx):
    return None


SURFACES = [("alpha", build_a), ("beta", build_b)]
'''
RAISES = "raise RuntimeError('this plug-in is broken')\n"
BAD_SHAPE = "SURFACES = [('gamma', 'not callable')]\n"


class TestLoader(unittest.TestCase):
    def setUp(self):
        self.g = load_grab()
        self.dir = tempfile.mkdtemp(prefix="ui-shots-r1544-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        # name order: the broken ones come FIRST
        for name, text in (("a_broken.py", RAISES), ("b_shape.py", BAD_SHAPE),
                           ("c_good.py", GOOD), ("_private.py", RAISES),
                           ("notes.txt", RAISES)):
            with open(os.path.join(self.dir, name), "w") as fh:
                fh.write(text)

    def test_good_plugins_load_and_errors_are_recorded(self):
        errors = []
        got = self.g.load_surfaces(self.dir, errors=errors)
        self.assertEqual([(a, n) for a, n, _f in got], [("c_good", "alpha"), ("c_good", "beta")])
        self.assertTrue(all(callable(f) for _a, _n, f in got))
        self.assertEqual([e["step"] for e in errors], ["surfaces:a_broken", "surfaces:b_shape"])
        self.assertIn("this plug-in is broken", errors[0]["error"])
        self.assertIn("not callable", errors[1]["error"])

    def test_only_keeps_one_file(self):
        errors = []
        got = self.g.load_surfaces(self.dir, only={"c_good"}, errors=errors)
        self.assertEqual(len(got), 2)
        self.assertEqual(errors, [])
        self.assertEqual(self.g.load_surfaces(self.dir, only={"zzz"}), [])

    def test_missing_folder_is_an_error_not_a_crash(self):
        errors = []
        self.assertEqual(self.g.load_surfaces(os.path.join(self.dir, "nope"), errors=errors), [])
        self.assertEqual(len(errors), 1)

    def test_sabotage_stopping_at_the_first_error_loses_the_good_one(self):
        src = inspect.getsource(self.g.load_surfaces)
        self.assertEqual(src.count("            continue\n        out += found"), 1)
        broken = src.replace("            continue\n        out += found",
                             "            break\n        out += found")
        ns = {"os": os}
        exec(compile(broken, "sabotage", "exec"), ns)
        errors = []
        got = ns["load_surfaces"](self.dir, errors=errors)
        self.assertEqual(got, [])                      # the good plug-in is lost
        self.assertEqual(len(errors), 1)

    def test_the_shipped_surfaces_folder_loads(self):
        errors = []
        self.g.load_surfaces(os.path.join(SHOTS, "surfaces"), errors=errors)
        self.assertEqual(errors, [])
        self.assertTrue(os.path.isfile(os.path.join(SHOTS, "surfaces", "__init__.py")))
        self.assertTrue(os.path.isfile(os.path.join(SHOTS, "surfaces", "README.md")))


def personal_paths(folder):
    """file:line of every home-folder path under `folder`."""
    hits = []
    for dp, _dn, fn in os.walk(folder):
        for f in fn:
            if f.endswith(".pyc"):
                continue
            with open(os.path.join(dp, f), encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    if "/home/" in line or "/Users/" in line:
                        hits.append("%s:%d" % (f, i))
    return hits


class TestNoPersonalPaths(unittest.TestCase):
    def test_no_home_paths(self):
        self.assertEqual(personal_paths(SHOTS), [])

    def test_defaults_are_the_repository_and_the_env(self):
        g = load_grab()
        self.assertEqual(os.path.realpath(g.DEFAULT_REPO), os.path.realpath(REPO))
        src = inspect.getsource(g.launch)
        self.assertIn('os.environ.get("ATECH_APP_TREE")', src)
        self.assertIn('"dist", "build", "squashfs-root"', src)

    def test_sabotage_the_scan_sees_a_home_path(self):
        d = tempfile.mkdtemp(prefix="ui-shots-r1544-")
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "grab_ui.py"), "w") as fh:
            fh.write('import os\nDEFAULT_REPO = "/' + 'home/someone/checkout"\n')
        self.assertEqual(personal_paths(d), ["grab_ui.py:2"])


class TestHarnessFrame(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SHOTS, "grab_ui.py"), encoding="utf-8") as fh:
            self.src = fh.read()

    def test_providers_on_and_the_manifest_fields(self):
        self.assertIn('"ATECH_UI_PROVIDERS": "1"', self.src)
        for key in ('"sidebar_head_height"', '"viewbar_controls"', '"fonts"',
                    'rec["texts"] = text_boxes(w)', '"sizeHint_width"',
                    '"surface_" + name', 'style.qss("{UI}", reset=False)'):
            self.assertIn(key, self.src)
        self.assertIn("surfaces", self.load_groups())

    def load_groups(self):
        return load_grab().GROUPS

    def test_contrast_and_zoom_are_there(self):
        for name in ("contrast.py", "zoom.py"):
            self.assertTrue(os.path.isfile(os.path.join(SHOTS, name)), name)
        with open(os.path.join(SHOTS, "contrast.py"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("def ratio(", text)
        self.assertIn("def measure(", text)


if __name__ == "__main__":
    unittest.main()
