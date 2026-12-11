"""R1553: the bundled Inter and Geist Mono fonts (UI spec D).

The files are the unmodified release files (sha256 in fonts/SOURCES.json),
style.load_fonts() registers them so the app's 'Inter' resolves on every
computer, and a missing file falls back to the installed fonts.

    QT_QPA_PLATFORM=offscreen python -m unittest -v test_fonts_r1553
"""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
FONTS = os.path.join(ADDON, "acadagent", "fonts")
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

#: UI spec D.1 (MEASURED there; the zips were downloaded again and checked
#: by UI-2 before the files were committed).
D1 = {
    "Inter-Regular.ttf": "40d692fce188e4471e2b3cba937be967878f631ad3ebbbdcd587687c7ebe0c82",
    "Inter-Medium.ttf": "97ad806f526e41546d46365bb3a393145f75b7b1568913db74549ad8b8dba872",
    "Inter-SemiBold.ttf": "78a843fade9d4612a5567302fb595b56976eb5fcebf4fea5a5912d638bafcde3",
    "Inter-Bold.ttf": "288316099b1e0a47a4716d159098005eef7c0066921f34e3200393dbdb01947f",
    "OFL-Inter.txt": "262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a",
    "GeistMono-Regular.ttf": "686914333e77a620c85b35481064788deb33fc25f69901bdbf296c1bbc26a7fe",
    "GeistMono-Medium.ttf": "34c0828460d47e697655bc9d730027a4b8baf6e6c9aa46f5f32b653b4797cf36",
    "GeistMono-SemiBold.ttf": "70b2e3e4218e8bfeed9bf01049411316457936f965e49291863c16f0dafc59a6",
    "OFL-GeistMono.txt": "021caa749f89fecd7c2e40a50499de29e84d2bc19251659b47d499c2fbfffc17",
}

try:
    from PySide6 import QtGui, QtWidgets
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from acadagent import style
except ImportError:                                    # no Qt here
    style = None


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class FontFiles(unittest.TestCase):
    """Pure file checks: run with any python3."""

    def test_sources_json_matches_the_files_and_d1(self):
        with open(os.path.join(FONTS, "SOURCES.json"), encoding="utf-8") as fh:
            src = json.load(fh)
        rows = {r["file"]: r for r in src["files"]}
        self.assertEqual(set(rows), set(D1))
        for name, want in D1.items():
            path = os.path.join(FONTS, name)
            self.assertTrue(os.path.isfile(path), name)
            self.assertEqual(rows[name]["sha256"], want, name)
            self.assertEqual(_sha(path), want, name)
            self.assertEqual(os.path.getsize(path), rows[name]["bytes"], name)
        rel = src["releases"]
        self.assertEqual(rel["inter"]["zip_sha256"],
                         "9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e")
        self.assertEqual(rel["geist"]["zip_sha256"],
                         "15f066d58dcb99fb10014a49913009fdaf41e464cfb8851a44b44e593c95d3d8")

    def test_font_files_tuple_is_the_seven_ttf(self):
        if style is None:
            self.skipTest("PySide6 not installed")
        self.assertEqual(set(style.FONT_FILES),
                         {n for n in D1 if n.endswith(".ttf")})
        self.assertEqual(os.path.realpath(style.FONT_DIR), os.path.realpath(FONTS))

    def test_sabotage_a_changed_byte_is_seen(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Inter-Bold.ttf")
            with open(os.path.join(FONTS, "Inter-Bold.ttf"), "rb") as fh:
                data = bytearray(fh.read())
            data[100] ^= 0xFF
            with open(p, "wb") as fh:
                fh.write(data)
            self.assertNotEqual(_sha(p), D1["Inter-Bold.ttf"])


@unittest.skipIf(style is None, "PySide6 not installed")
class LoadFonts(unittest.TestCase):

    def setUp(self):
        self._reset()
        self.loaded = style.load_fonts()

    def tearDown(self):
        # leave the process as the app runs: the real fonts loaded
        self._reset()
        style.load_fonts()

    @staticmethod
    def _reset():
        QtGui.QFontDatabase.removeAllApplicationFonts()
        style._LOADED.clear()
        style._PICKED.clear()
        style.FONT_GROUPING_OK = None

    def test_families_load(self):
        self.assertEqual(self.loaded, {"Inter": True, "Geist Mono": True})
        fams = QtGui.QFontDatabase.families()
        self.assertIn("Inter", fams)
        self.assertIn("Geist Mono", fams)

    def test_semibold_is_an_exact_match(self):
        f = QtGui.QFont("Inter")
        f.setPixelSize(13)
        f.setWeight(QtGui.QFont.Weight(600))
        fi = QtGui.QFontInfo(f)
        print("\n  [R1553] Inter 600 -> %r %r exact=%s" % (fi.family(), fi.styleName(),
                                                          fi.exactMatch()))
        self.assertEqual(fi.family(), "Inter")
        self.assertEqual(fi.styleName(), "SemiBold")
        self.assertTrue(fi.exactMatch())

    def test_geist_mono_is_fixed_pitch(self):
        f = QtGui.QFont("Geist Mono")
        f.setPixelSize(11)
        fi = QtGui.QFontInfo(f)
        self.assertEqual(fi.family(), "Geist Mono")
        self.assertTrue(fi.fixedPitch())

    def test_qss_names_inter(self):
        self.assertEqual(style.qss("{UI}", m="light", reset=False), "'Inter'")
        self.assertEqual(style.qss("{MONO}", m="dark", reset=False), "'Geist Mono'")

    def test_grouping_ok_here(self):
        self.assertIs(style.FONT_GROUPING_OK, True)
        styles = QtGui.QFontDatabase.styles("Inter")
        self.assertIn("Medium", styles)
        self.assertIn("SemiBold", styles)

    def test_once_per_process(self):
        with mock.patch.object(QtGui.QFontDatabase, "addApplicationFont",
                               side_effect=AssertionError("loaded twice")):
            self.assertEqual(style.load_fonts(), self.loaded)

    def test_sabotage_empty_font_dir_falls_back(self):
        self._reset()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(style, "FONT_DIR", d), \
                mock.patch.object(style, "_log") as log:
            got = style.load_fonts()
            picked = style._pick(style.UI_FAMILIES)
        self.assertEqual(got, {"Inter": False, "Geist Mono": False})
        self.assertTrue(log.called, "a failed load is logged")
        if "Inter" in QtGui.QFontDatabase.families():
            self.skipTest("CANNOT DETERMINE: Inter is installed system-wide here")
        self.assertNotEqual(picked, "'Inter'")
        print("\n  [R1553] without the bundled files: UI font %s" % picked)

    def test_sabotage_grouping_by_legacy_family_name(self):
        """A platform that groups by nameID 1 ('Inter SemiBold' as its own
        family) shows only Regular and Bold under 'Inter'."""
        self._reset()
        with mock.patch.object(QtGui.QFontDatabase, "styles",
                               return_value=["Regular", "Bold"]), \
                mock.patch.object(style, "_log") as log:
            style.load_fonts()
        self.assertIs(style.FONT_GROUPING_OK, False)
        msg = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("Inter styles missing", msg)
        self.assertIn("SemiBold", msg)

    def test_no_app_returns_false_and_retries_later(self):
        self._reset()
        with mock.patch.object(QtGui.QGuiApplication, "instance", return_value=None):
            self.assertEqual(style.load_fonts(), {"Inter": False, "Geist Mono": False})
        self.assertEqual(style._LOADED, {}, "nothing cached without an app")
        self.assertEqual(style.load_fonts(), {"Inter": True, "Geist Mono": True})

    def test_core_application_only_does_not_abort(self):
        """QGuiApplication.instance() also returns a plain QCoreApplication,
        and QFontDatabase then aborts the process (MEASURED: core dump).
        A process with only a QCoreApplication gets all False and lives
        on. Sabotage: with an `instance() is None` guard the child dies
        before it prints its marker."""
        import subprocess
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from PySide6 import QtCore\n"
                "app = QtCore.QCoreApplication([])\n"
                "from acadagent import style\n"
                "print('LOADED', style.load_fonts(), flush=True)\n"
                "print('CORE_APP_OK', flush=True)\n") % ADDON
        env = dict(os.environ)
        env.pop("QT_QPA_PLATFORM", None)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                           text=True, timeout=120, env=env)
        self.assertIn("CORE_APP_OK", r.stdout, "rc=%s %s" % (r.returncode, r.stderr[-400:]))
        self.assertIn("'Inter': False", r.stdout)


class CallSites(unittest.TestCase):
    """H4 / H5: InitGui loads the fonts after the migrate block; shell.install
    loads them on its first line."""

    def test_initgui_after_migrate(self):
        with open(os.path.join(ADDON, "InitGui.py"), encoding="utf-8") as fh:
            text = fh.read()
        mig = text.index("_migrate.migrate()")
        load = text.index("_style.load_fonts()")
        wb = text.index("class AcadAgentWorkbench")
        self.assertLess(mig, load)
        self.assertLess(load, wb)

    def test_shell_install_first_line(self):
        import ast
        with open(os.path.join(ADDON, "acadagent", "shell.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == "install")
        first = fn.body[1]           # body[0] is the docstring
        self.assertEqual(ast.unparse(first), "style.load_fonts()")


if __name__ == "__main__":
    unittest.main()
