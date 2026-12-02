#!/usr/bin/env python3
"""The system's graphics driver gets the system's libdrm (Linux launcher).

MEASURED 2026-12-02 on Mesa 26.3.1 (radeonsi): with the bundled libdrm
2.4.125 in usr/lib the driver does not load ("undefined symbol:
amdgpu_va_manager_query_sw_info") and the app aborts with "Could not
initialize GLX". branding/host_graphics.py moves the bundled libdrm to
usr/lib/atech-fallback/ and inserts branding/apprun_hostlibs_block.sh.

Checked here, on temp trees with empty stand-in library files (never the real
image, never a real driver: that a window opens is NOT VERIFIED HERE):

  - apply() moves every libdrm file and link, keeps the links resolving,
    inserts the block once right before the launch line, and is idempotent;
  - under real bash the block exports nothing when the host's libdrm is as
    new or newer, and puts the fallback folder first on LD_LIBRARY_PATH when
    the host has none, an older one, or one with the old "2.4.0" file name;
  - the caller's LD_LIBRARY_PATH is kept behind the fallback folder;
  - sabotage: a libdrm left in usr/lib, a missing fallback copy and a missing
    block are each reported by problems();
  - build_appimage.sh runs the step after the other AppRun edits, and
    verify_tree.py has the row.

    python3 branding/tests/test_apprun_hostlibs.py -> APPRUN_HOSTLIBS_TESTS_OK
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BRANDING = os.path.dirname(HERE)
sys.path.insert(0, BRANDING)
import apprun_env  # noqa: E402
import host_graphics  # noqa: E402

BLOCK = os.path.join(BRANDING, "apprun_hostlibs_block.sh")
BUILD = os.path.join(BRANDING, "build_appimage.sh")
VERIFY = os.path.join(BRANDING, "verify_tree.py")
LAUNCH = '"${MAIN}" "$@"'
APPRUN = """#!/bin/bash
HERE="$(dirname "$(readlink -f "${0}")")"
export PREFIX=${HERE}/usr
MAIN="$HERE/usr/bin/freecad"
%s
"""


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def lib(folder, soname, real):
    """An empty stand-in library `real` with the usual `soname` link."""
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, real), "w").close()
    os.symlink(real, os.path.join(folder, soname))
    return os.path.join(folder, soname)


def tree(d, bundled_real="libdrm.so.2.125.0"):
    """A stand-in image: AppRun, a freecad that prints its library path."""
    root = os.path.join(d, "root")
    os.makedirs(os.path.join(root, "usr", "bin"))
    usrlib = os.path.join(root, "usr", "lib")
    lib(usrlib, "libdrm.so.2", bundled_real)
    os.symlink("libdrm.so.2", os.path.join(usrlib, "libdrm.so"))
    lib(usrlib, "libdrm_amdgpu.so.1", "libdrm_amdgpu.so.1.125.0")
    open(os.path.join(usrlib, "libdrmaa-not-a-library.txt"), "w").close()
    open(os.path.join(usrlib, "libexpat.so.1"), "w").close()
    with open(os.path.join(root, "AppRun"), "w", encoding="utf-8") as fh:
        fh.write(APPRUN % LAUNCH)
    os.chmod(os.path.join(root, "AppRun"), 0o755)
    fc = os.path.join(root, "usr", "bin", "freecad")
    with open(fc, "w", encoding="utf-8") as fh:
        fh.write('#!/bin/sh\necho "LLP=${LD_LIBRARY_PATH-<unset>}"\n')
    os.chmod(fc, 0o755)
    return root


def launch(root, host, env=None):
    e = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    e.update(env or {})
    e["ATECH_HOST_LIBDRM"] = host
    r = subprocess.run([os.path.join(root, "AppRun")], env=e, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip().split("LLP=", 1)[1]


class Apply(unittest.TestCase):

    def test_moves_the_libraries_and_inserts_the_block_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            self.assertEqual(host_graphics.apply(root), (5, True))
            usrlib = os.path.join(root, "usr", "lib")
            self.assertEqual(sorted(os.listdir(usrlib)),
                             ["atech-fallback", "libdrmaa-not-a-library.txt", "libexpat.so.1"])
            fb = os.path.join(usrlib, "atech-fallback")
            self.assertEqual(sorted(os.listdir(fb)),
                             ["libdrm.so", "libdrm.so.2", "libdrm.so.2.125.0",
                              "libdrm_amdgpu.so.1", "libdrm_amdgpu.so.1.125.0"])
            for link in ("libdrm.so", "libdrm.so.2", "libdrm_amdgpu.so.1"):
                self.assertTrue(os.path.islink(os.path.join(fb, link)), link)
                self.assertTrue(os.path.isfile(os.path.join(fb, link)), link)
            src = read(os.path.join(root, "AppRun"))
            self.assertEqual(src.count(host_graphics.MARK), 1)
            self.assertLess(src.find(host_graphics.MARK), src.find("\n" + LAUNCH))
            self.assertTrue(src.rstrip("\n").endswith(LAUNCH))
            self.assertEqual(host_graphics.problems(root), [])
            self.assertEqual(subprocess.run(["bash", "-n", os.path.join(root, "AppRun")]).returncode, 0)
            # again: nothing left to do, nothing doubled
            self.assertEqual(host_graphics.apply(root), (0, False))
            self.assertEqual(read(os.path.join(root, "AppRun")), src)

    def test_refuses_an_apprun_without_the_launch_line(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            with open(os.path.join(root, "AppRun"), "w", encoding="utf-8") as fh:
                fh.write(APPRUN % 'exec "${MAIN}"')
            with self.assertRaises(ValueError):
                host_graphics.apply(root)

    def test_the_block_adds_no_name_to_the_environment_snapshot(self):
        # LD_LIBRARY_PATH is already dropped for the children the app starts
        # (acadagent/terminal.py APPRUN_ONLY); the snapshot list stays as
        # measured from upstream's own export lines.
        self.assertEqual(apprun_env.exported_names(read(BLOCK)), [])

    def test_sabotage_each_missing_piece_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            host_graphics.apply(root)
            fb = os.path.join(root, "usr", "lib", "atech-fallback")
            # 1. a libdrm back in usr/lib
            stray = os.path.join(root, "usr", "lib", "libdrm_intel.so.1")
            open(stray, "w").close()
            self.assertIn("libdrm_intel.so.1", "; ".join(host_graphics.problems(root)))
            os.unlink(stray)
            self.assertEqual(host_graphics.problems(root), [])
            # 2. no fallback copy
            os.rename(fb, fb + ".gone")
            self.assertIn("no usr/lib/atech-fallback/libdrm.so.2",
                          "; ".join(host_graphics.problems(root)))
            os.rename(fb + ".gone", fb)
            # 3. the block taken out of AppRun
            with open(os.path.join(root, "AppRun"), "w", encoding="utf-8") as fh:
                fh.write(APPRUN % LAUNCH)
            self.assertIn("no host-libs block", "; ".join(host_graphics.problems(root)))
            r = subprocess.run([sys.executable, os.path.join(BRANDING, "host_graphics.py"),
                                "check", root], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("HOST_GRAPHICS_BAD", r.stdout)


class Launch(unittest.TestCase):

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.d = self._d.name
        self.root = tree(self.d)
        host_graphics.apply(self.root)
        self.fb = os.path.join(self.root, "usr", "lib", "atech-fallback")

    def tearDown(self):
        self._d.cleanup()

    def host(self, real):
        return lib(os.path.join(self.d, "host-" + real), "libdrm.so.2", real)

    def test_newer_host_library_is_used(self):
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.134.0")), "<unset>")

    def test_same_version_uses_the_host(self):
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.125.0")), "<unset>")

    def test_older_host_library_falls_back_to_the_bundled_one(self):
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.124.0")), self.fb)

    def test_old_style_file_name_counts_as_older(self):
        # older libdrm releases were installed as libdrm.so.2.4.0 whatever their version
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.4.0")), self.fb)

    def test_no_host_library_falls_back(self):
        self.assertEqual(launch(self.root, os.path.join(self.d, "nowhere", "libdrm.so.2")), self.fb)
        self.assertEqual(launch(self.root, ""), self.fb)

    def test_a_name_that_cannot_be_dated_falls_back(self):
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.x.0")), self.fb)

    def test_the_callers_library_path_is_kept_behind_the_fallback(self):
        got = launch(self.root, self.host("libdrm.so.2.4.0"), {"LD_LIBRARY_PATH": "/opt/mine"})
        self.assertEqual(got, self.fb + ":/opt/mine")
        got = launch(self.root, self.host("libdrm.so.2.134.0"), {"LD_LIBRARY_PATH": "/opt/mine"})
        self.assertEqual(got, "/opt/mine")

    def test_a_tree_without_the_fallback_folder_exports_nothing(self):
        os.rename(self.fb, self.fb + ".gone")
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.4.0")), "<unset>")

    def test_sabotage_without_the_version_test_the_old_host_would_win(self):
        # the comparison is what protects an old system: with it removed, the
        # same old host library is taken and the launch differs
        path = os.path.join(self.root, "AppRun")
        src = read(path)
        cut = ' || [ "$_atech_host" -lt "$_atech_own" ]'
        self.assertEqual(src.count(cut), 1)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src.replace(cut, ""))
        self.assertEqual(launch(self.root, self.host("libdrm.so.2.4.0")), "<unset>")


class Wiring(unittest.TestCase):

    def test_the_build_runs_the_step_after_the_other_apprun_edits(self):
        src = read(BUILD)
        step = src.find('python3 "$HERE/host_graphics.py" apply "$ROOT"')
        self.assertGreater(step, src.find("apprun lifecycle"))
        self.assertGreater(step, src.find('apprun_env.py" patch'))
        self.assertLess(step, src.find("4. desktop integration"))
        self.assertIn("apprun_hostlibs_block.sh", src[src.find("AppRun is MODIFIED"):])

    def test_verify_tree_has_the_row(self):
        src = read(VERIFY)
        self.assertIn('key="apprun-host-libdrm"', src)
        self.assertIn(host_graphics.MARK, src)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("APPRUN_HOSTLIBS_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
