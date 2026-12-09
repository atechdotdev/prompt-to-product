#!/usr/bin/env python3
"""ATECH_WINDOW_SYSTEM=wayland: the app natively on Wayland (Linux launcher).

MEASURED 2026-12-09 on Hyprland (a 2560x1600 panel at scale 1.33): upstream's
launcher forces X11, the compositor stretches the XWayland window, and the
whole app is blurry. Started natively on Wayland the same tree is sharp, but
only with XKB_CONFIG_ROOT named: without it the bundled libxkbcommon finds no
keyboard tables and Qt crashes on the first keymap.

Checked here, on temp trees with a stand-in freecad (never the real image:
that a sharp window opens is NOT VERIFIED HERE):

  - apply() inserts the block once before the launch line, is idempotent,
    and refuses an AppRun without the launch line;
  - under real bash: X11 stays the default and nothing is exported for it;
    `wayland` is taken only in a Wayland session with a Wayland backend in
    the tree, and names the first keyboard-table folder that exists; the
    caller's XKB_CONFIG_ROOT is kept; an unknown word starts on X11 and
    says so;
  - a caller's own QT_QPA_PLATFORM=wayland does not switch the app over;
  - sabotage: a missing block, and a block before upstream's own choice,
    are each reported by problems();
  - the build runs the step, verify_tree.py has the row, a dev tree gets
    the block.

    python3 branding/tests/test_apprun_window.py -> APPRUN_WINDOW_TESTS_OK
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BRANDING = os.path.dirname(HERE)
REPO = os.path.dirname(BRANDING)
sys.path.insert(0, BRANDING)
import apprun_env  # noqa: E402
import host_graphics  # noqa: E402
import window_system  # noqa: E402

BLOCK = os.path.join(BRANDING, "apprun_window_block.sh")
BUILD = os.path.join(BRANDING, "build_appimage.sh")
VERIFY = os.path.join(BRANDING, "verify_tree.py")
DEV_TREE = os.path.join(REPO, "tools", "dev_tree.py")
LAUNCH = '"${MAIN}" "$@"'
APPRUN = """#!/bin/bash
HERE="$(dirname "$(readlink -f "${0}")")"
export PREFIX=${HERE}/usr
# Fix: Use X to run on Wayland
export QT_QPA_PLATFORM=xcb
MAIN="$HERE/usr/bin/freecad"
%s
"""


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def tree(d, backend=True):
    """A stand-in image: AppRun, a freecad that prints what it was given."""
    root = os.path.join(d, "root")
    os.makedirs(os.path.join(root, "usr", "bin"))
    plat = os.path.join(root, "usr", "lib", "qt6", "plugins", "platforms")
    os.makedirs(plat)
    open(os.path.join(plat, "libqxcb.so"), "w").close()
    if backend:
        open(os.path.join(plat, "libqwayland-egl.so"), "w").close()
    with open(os.path.join(root, "AppRun"), "w", encoding="utf-8") as fh:
        fh.write(APPRUN % LAUNCH)
    os.chmod(os.path.join(root, "AppRun"), 0o755)
    fc = os.path.join(root, "usr", "bin", "freecad")
    with open(fc, "w", encoding="utf-8") as fh:
        fh.write('#!/bin/sh\necho "QPA=${QT_QPA_PLATFORM-<unset>}"\n'
                 'echo "XKB=${XKB_CONFIG_ROOT-<unset>}"\n'
                 'echo "DIRS=${ATECH_XKB_DIRS-<unset>}"\n')
    os.chmod(fc, 0o755)
    return root


def tables(d, name):
    """A folder that looks like keyboard tables (it has rules/)."""
    p = os.path.join(d, name)
    os.makedirs(os.path.join(p, "rules"))
    return p


def launch(root, env=None):
    """(QT_QPA_PLATFORM, XKB_CONFIG_ROOT, stderr) the stand-in freecad got."""
    drop = ("ATECH_WINDOW_SYSTEM", "ATECH_XKB_DIRS", "XKB_CONFIG_ROOT",
            "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")
    e = {k: v for k, v in os.environ.items() if k not in drop}
    e.update(env or {})
    r = subprocess.run([os.path.join(root, "AppRun")], env=e, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = dict(line.split("=", 1) for line in r.stdout.strip().splitlines())
    assert got["DIRS"] == "<unset>", "the block's own variable reached the app"
    return got["QPA"], got["XKB"], r.stderr


class Apply(unittest.TestCase):

    def test_inserts_the_block_once_before_the_launch_line(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            self.assertTrue(window_system.apply(root))
            src = read(os.path.join(root, "AppRun"))
            self.assertEqual(src.count(window_system.MARK), 1)
            self.assertLess(src.find(window_system.FORCED), src.find(window_system.MARK))
            self.assertLess(src.find(window_system.MARK), src.find("\n" + LAUNCH))
            self.assertTrue(src.rstrip("\n").endswith(LAUNCH))
            self.assertEqual(window_system.problems(root), [])
            self.assertEqual(subprocess.run(["bash", "-n", os.path.join(root, "AppRun")]).returncode, 0)
            self.assertFalse(window_system.apply(root))
            self.assertEqual(read(os.path.join(root, "AppRun")), src)
            self.assertTrue(os.access(os.path.join(root, "AppRun"), os.X_OK))
            self.assertEqual(sorted(os.listdir(root)), ["AppRun", "usr"])

    def test_the_launcher_is_replaced_not_written_into(self):
        # bash reads a script as it runs: an app started from the old file
        # must keep reading the old file (MEASURED: written in place, closing
        # the app ran the launch line a second time)
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            path = os.path.join(root, "AppRun")
            with open(path, encoding="utf-8") as old:
                before = os.fstat(old.fileno()).st_ino
                window_system.apply(root)
                self.assertNotEqual(os.stat(path).st_ino, before)
                self.assertNotIn(window_system.MARK, old.read())

    def test_refuses_an_apprun_without_the_launch_line(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            with open(os.path.join(root, "AppRun"), "w", encoding="utf-8") as fh:
                fh.write(APPRUN % 'exec "${MAIN}"')
            with self.assertRaises(ValueError):
                window_system.apply(root)

    def test_lives_beside_the_host_libs_block(self):
        # either order of the two steps leaves both blocks before the launch
        for first, second in ((host_graphics, window_system), (window_system, host_graphics)):
            with tempfile.TemporaryDirectory() as d:
                root = tree(d)
                usrlib = os.path.join(root, "usr", "lib")
                open(os.path.join(usrlib, "libdrm.so.2.125.0"), "w").close()
                os.symlink("libdrm.so.2.125.0", os.path.join(usrlib, "libdrm.so.2"))
                first.apply(root)
                second.apply(root)
                self.assertEqual(window_system.problems(root), [])
                self.assertEqual(host_graphics.problems(root), [])
                self.assertEqual(subprocess.run(
                    ["bash", "-n", os.path.join(root, "AppRun")]).returncode, 0)

    def test_the_names_the_block_exports(self):
        # QT_QPA_PLATFORM is in the environment snapshot already (upstream
        # exports it); XKB_CONFIG_ROOT is not, which is why the system's own
        # folder is named first: a child program gets the path it would use
        # anyway.
        self.assertEqual(sorted(apprun_env.exported_names(read(BLOCK))),
                         ["QT_QPA_PLATFORM", "XKB_CONFIG_ROOT"])
        src = read(BLOCK)
        dirs = src[src.find('ATECH_XKB_DIRS="'):].split("\n", 1)[0]
        self.assertLess(dirs.find("/usr/share/X11/xkb"), dirs.find("$HERE/usr/share/X11/xkb"))

    def test_sabotage_each_wrong_state_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d)
            path = os.path.join(root, "AppRun")
            self.assertIn("no window-system block", "; ".join(window_system.problems(root)))
            window_system.apply(root)
            good = read(path)
            # upstream stops forcing X11: the block's default no longer holds
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(good.replace("export QT_QPA_PLATFORM=xcb\n", ""))
            self.assertIn("no longer forces X11", "; ".join(window_system.problems(root)))
            # the block before upstream's line: xcb would overwrite the choice
            block = read(BLOCK).rstrip("\n")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write((APPRUN % LAUNCH).replace(
                    "# Fix: Use X to run on Wayland", block + "\n# Fix: Use X to run on Wayland"))
            self.assertIn("is before upstream's", "; ".join(window_system.problems(root)))
            r = subprocess.run([sys.executable, os.path.join(BRANDING, "window_system.py"),
                                "check", root], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("WINDOW_SYSTEM_BAD", r.stdout)


class Launch(unittest.TestCase):

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.d = self._d.name
        self.root = tree(self.d)
        window_system.apply(self.root)
        self.host = tables(self.d, "host-xkb")
        self.own = tables(self.d, "own-xkb")
        self.dirs = "%s:%s:%s" % (os.path.join(self.d, "nowhere"), self.host, self.own)
        self.wl = {"WAYLAND_DISPLAY": "wayland-1", "ATECH_WINDOW_SYSTEM": "wayland",
                   "ATECH_XKB_DIRS": self.dirs}

    def tearDown(self):
        self._d.cleanup()

    def test_x11_is_the_default_also_in_a_wayland_session(self):
        for env in ({}, {"WAYLAND_DISPLAY": "wayland-1"},
                    {"WAYLAND_DISPLAY": "wayland-1", "ATECH_WINDOW_SYSTEM": "x11"},
                    {"WAYLAND_DISPLAY": "wayland-1", "ATECH_WINDOW_SYSTEM": ""}):
            qpa, xkb, err = launch(self.root, dict(env, ATECH_XKB_DIRS=self.dirs))
            self.assertEqual((qpa, xkb, err), ("xcb", "<unset>", ""), env)

    def test_the_callers_own_qt_platform_does_not_switch_it(self):
        # people set QT_QPA_PLATFORM=wayland for every Qt program; that is
        # not a choice about this app, and upstream's line overrides it
        qpa, xkb, _err = launch(self.root, {"WAYLAND_DISPLAY": "wayland-1",
                                            "QT_QPA_PLATFORM": "wayland"})
        self.assertEqual((qpa, xkb), ("xcb", "<unset>"))

    def test_wayland_when_asked_in_a_wayland_session(self):
        qpa, xkb, err = launch(self.root, self.wl)
        self.assertEqual((qpa, xkb, err), ("wayland", self.host, ""))

    def test_the_bundled_tables_when_the_system_has_none(self):
        dirs = "%s:%s" % (os.path.join(self.d, "nowhere"), self.own)
        qpa, xkb, _err = launch(self.root, dict(self.wl, ATECH_XKB_DIRS=dirs))
        self.assertEqual((qpa, xkb), ("wayland", self.own))

    def test_the_default_folders_end_with_the_trees_own(self):
        # no ATECH_XKB_DIRS: the system's folders, then <tree>/usr/share/X11/xkb
        own = tables(os.path.join(self.root, "usr", "share", "X11"), "xkb")
        env = {k: v for k, v in self.wl.items() if k != "ATECH_XKB_DIRS"}
        qpa, xkb, _err = launch(self.root, env)
        self.assertEqual(qpa, "wayland")
        system = [p for p in ("/usr/share/X11/xkb", "/usr/share/xkeyboard-config-2")
                  if os.path.isdir(os.path.join(p, "rules"))]
        self.assertEqual(xkb, system[0] if system else own)

    def test_the_callers_tables_are_kept(self):
        qpa, xkb, _err = launch(self.root, dict(self.wl, XKB_CONFIG_ROOT="/opt/my-xkb"))
        self.assertEqual((qpa, xkb), ("wayland", "/opt/my-xkb"))

    def test_no_tables_anywhere_still_starts(self):
        qpa, xkb, _err = launch(self.root, dict(self.wl, ATECH_XKB_DIRS=os.path.join(self.d, "nowhere")))
        self.assertEqual((qpa, xkb), ("wayland", "<unset>"))

    def test_not_a_wayland_session_starts_on_x11_and_says_so(self):
        qpa, xkb, err = launch(self.root, {"ATECH_WINDOW_SYSTEM": "wayland",
                                           "ATECH_XKB_DIRS": self.dirs})
        self.assertEqual((qpa, xkb), ("xcb", "<unset>"))
        self.assertIn("not a Wayland session", err)

    def test_a_build_without_the_backend_starts_on_x11_and_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d, backend=False)
            window_system.apply(root)
            qpa, xkb, err = launch(root, self.wl)
            self.assertEqual((qpa, xkb), ("xcb", "<unset>"))
            self.assertIn("no Wayland backend", err)

    def test_an_unknown_word_starts_on_x11_and_says_so(self):
        qpa, _xkb, err = launch(self.root, dict(self.wl, ATECH_WINDOW_SYSTEM="auto"))
        self.assertEqual(qpa, "xcb")
        self.assertIn("not one of x11, wayland", err)

    def test_sabotage_without_the_session_test_x11_only_systems_would_break(self):
        path = os.path.join(self.root, "AppRun")
        src = read(path)
        cut = 'if [ -z "${WAYLAND_DISPLAY:-}" ]; then'
        self.assertEqual(src.count(cut), 1)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src.replace(cut, "if false; then"))
        qpa, _xkb, _err = launch(self.root, {"ATECH_WINDOW_SYSTEM": "wayland",
                                             "ATECH_XKB_DIRS": self.dirs})
        self.assertEqual(qpa, "wayland")     # the launch differs: the test above would fail


class Wiring(unittest.TestCase):

    def test_the_build_runs_the_step_after_the_other_apprun_edits(self):
        src = read(BUILD)
        step = src.find('python3 "$HERE/window_system.py" apply "$ROOT"')
        self.assertGreater(step, src.find('apprun_env.py" patch'))
        self.assertGreater(step, src.find('host_graphics.py" apply'))
        self.assertLess(step, src.find("4. desktop integration"))
        self.assertIn("apprun_window_block.sh", src[src.find("AppRun is MODIFIED"):])

    def test_verify_tree_has_the_row(self):
        src = read(VERIFY)
        self.assertIn('key="apprun-window-system"', src)
        self.assertIn(window_system.MARK, src)

    def test_a_dev_tree_gets_the_block(self):
        src = read(DEV_TREE)
        self.assertIn("window_system.apply(dst, name)", src)
        # never a write into a launcher an open app is still reading
        self.assertLess(src.find("_launcher_blocks(repo, dst, name +"), src.find("os.replace(tmp, os.path.join(dst, name))"))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("APPRUN_WINDOW_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
