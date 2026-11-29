"""R1452: acadagent.__version__ is the release version, read from VERSION.

    R1452a  __version__ equals the repository's VERSION (release_meta.read_version)
    R1452b  the shipped file (Mod/AcadAgent/VERSION, next to the package) wins
            over the repository's VERSION
    R1452c  a checkout without the shipped file reads the repository's VERSION
    R1452d  no file (or a file that is not one line): "0.0.0+unknown"
    R1452e  sabotage: the old literal "0.1.0" fails R1452a

    <bundled python> -m unittest -v test_version_r1450

No Qt, no FreeCAD.
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(ADDON))
sys.path.insert(0, ADDON)

INIT = os.path.join(ADDON, "acadagent", "__init__.py")
RELEASE_META = os.path.join(REPO, "branding", "release_meta.py")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _release_meta():
    return _load(RELEASE_META, "_r1452_release_meta")


class Version(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r1452-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.n = 0

    def _tree(self, shipped=None, repo=None, source=None):
        """A copy of the package at <tmp>/R/addon/AcadAgent/acadagent/, with
        the shipped VERSION at <tmp>/R/addon/AcadAgent/VERSION and the
        repository's at <tmp>/R/VERSION (each only when given). Returns the
        loaded copy."""
        self.n += 1
        root = os.path.join(self.tmp, "t%d" % self.n, "R")
        pkg = os.path.join(root, "addon", "AcadAgent", "acadagent")
        os.makedirs(pkg)
        with open(INIT, encoding="utf-8") as fh:
            src = fh.read()
        if source:
            src = source(src)
        with open(os.path.join(pkg, "__init__.py"), "w", encoding="utf-8") as fh:
            fh.write(src)
        for text, p in ((shipped, os.path.join(root, "addon", "AcadAgent", "VERSION")),
                        (repo, os.path.join(root, "VERSION"))):
            if text is not None:
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
        return _load(os.path.join(pkg, "__init__.py"), "_r1452_copy%d" % self.n)

    # R1452a
    def test_version_is_the_repository_version(self):
        import acadagent
        self.assertEqual(acadagent.__version__, _release_meta().read_version())

    # R1452b
    def test_shipped_file_wins(self):
        mod = self._tree(shipped="9.9.9\n", repo="1.0.0\n")
        self.assertEqual(mod.__version__, "9.9.9")
        self.assertEqual(mod._read_version(), "9.9.9")

    # R1452c
    def test_checkout_reads_repository_version(self):
        mod = self._tree(repo="# the release version\n\n2.3.4\n")
        self.assertEqual(mod.__version__, "2.3.4")

    # R1452d
    def test_no_file_is_unknown(self):
        self.assertEqual(self._tree().__version__, "0.0.0+unknown")

    def test_two_lines_do_not_count(self):
        mod = self._tree(shipped="1.0.0\n2.0.0\n", repo="3.0.0\n")
        self.assertEqual(mod.__version__, "3.0.0")
        mod = self._tree(shipped="1.0.0\n2.0.0\n")
        self.assertEqual(mod.__version__, "0.0.0+unknown")

    # R1452e
    def test_sabotage_old_literal_fails(self):
        want = _release_meta().read_version()
        if want == "0.1.0":
            self.skipTest("VERSION is 0.1.0, the old literal cannot be told apart")
        import acadagent
        self.assertNotEqual(acadagent.__version__, "0.1.0")
        old = self._tree(repo=want + "\n", source=lambda s: s.replace(
            "__version__ = _read_version()", '__version__ = "0.1.0"'))
        self.assertEqual(old.__version__, "0.1.0")
        self.assertNotEqual(old.__version__, want)     # R1452a would fail on it


if __name__ == "__main__":
    unittest.main()
