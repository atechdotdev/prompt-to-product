"""R1465: the app's own applications-menu entry (acadagent/integrate.py).

The check that cannot agree with integrate.py by construction is
install.sh itself: both are run on the same stand-in AppImage, each with
its own throwaway HOME, and the files they write must be the same bytes
(after the HOME path is swapped), with the same modes. A sabotaged
desktop template must make that comparison fail.

Plain Python with the built interpreter; no Qt window, no real HOME.
"""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import integrate  # noqa: E402

REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
INSTALL_SH = os.path.join(REPO, "install.sh")
BASH = shutil.which("bash") or "/bin/bash"
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
       '<rect width="16" height="16"/></svg>')
STUB = """#!/bin/sh
if [ "$1" = "--appimage-extract" ] && [ "$2" = "dev.atech.Prompt2Product.svg" ]; then
  mkdir -p squashfs-root
  cat > squashfs-root/dev.atech.Prompt2Product.svg <<'SVG'
%s
SVG
  exit 0
fi
echo stand-in %s
"""


def make_stub(folder, name="Prompt2Product-9.9.9-x86_64.AppImage", marker="one"):
    """A shell script named like the AppImage, plus SHA256SUMS next to it."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(STUB % (SVG, marker))
    os.chmod(path, 0o755)
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    with open(os.path.join(folder, "SHA256SUMS"), "w", encoding="utf-8") as fh:
        fh.write("%s  %s\n" % (digest, name))
    return path


def make_appdir(folder):
    """The fake mounted image: the icon at its root, like the built tree."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, integrate.APP_ID + ".svg"), "w", encoding="utf-8") as fh:
        fh.write(SVG + "\n")
    return folder


def make_bin(folder, fuse):
    """A PATH folder with every program of /usr/bin and /bin, without any
    fusermount (fuse False) or with fusermount3 (fuse True)."""
    os.makedirs(folder, exist_ok=True)
    for src in ("/usr/bin", "/bin"):
        try:
            names = os.listdir(src)
        except OSError:
            continue
        for n in names:
            if n.startswith("fusermount"):
                continue
            dst = os.path.join(folder, n)
            if not os.path.lexists(dst):
                os.symlink(os.path.join(src, n), dst)
    if fuse:
        dst = os.path.join(folder, "fusermount3")
        real = shutil.which("fusermount3")
        if real:
            os.symlink(real, dst)
        else:
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\nexit 0\n")
            os.chmod(dst, 0o755)
    return folder


def snapshot(home):
    """{relative path: (kind, mode, bytes or None)} of everything under home."""
    out = {}
    for root, dirs, files in os.walk(home):
        for n in dirs + files:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, home)
            st = os.lstat(p)
            if stat.S_ISDIR(st.st_mode):
                out[rel] = ("dir", None, None)
            else:
                with open(p, "rb") as fh:
                    out[rel] = ("file", stat.S_IMODE(st.st_mode), fh.read())
    return out


def run_install_sh(stub, home, bindir, tmpdir):
    env = {"HOME": home, "PATH": bindir, "TMPDIR": tmpdir, "LANG": "C"}
    return subprocess.run([BASH, INSTALL_SH, "--file", stub, "--no-claude"],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=120, check=False)


#: The files whose bytes must match after the HOME path is swapped.
TEXT_FILES = (
    ".local/share/applications/dev.atech.Prompt2Product.desktop",
    ".local/bin/prompt2product",
    ".local/share/prompt2product/INSTALLED",
)
BYTE_FILES = (
    ".local/share/prompt2product/Prompt2Product.AppImage",
    ".local/share/icons/hicolor/scalable/apps/dev.atech.Prompt2Product.svg",
)


def parity_diff(home_sh, home_py):
    """The differences between what install.sh wrote under home_sh and what
    integrate wrote under home_py; [] when they are the same."""
    a, b = snapshot(home_sh), snapshot(home_py)
    diff = []
    for rel in sorted(set(a) ^ set(b)):
        diff.append("only %s: %s" % ("install.sh" if rel in a else "integrate", rel))
    for rel in TEXT_FILES + BYTE_FILES:
        if rel not in a or rel not in b:
            diff.append("missing on one side: %s" % rel)
            continue
        want = a[rel][2]
        if rel in TEXT_FILES:
            want = want.replace(home_sh.encode(), home_py.encode())
        if want != b[rel][2]:
            diff.append("bytes differ: %s\n  install.sh %r\n  integrate  %r"
                        % (rel, want, b[rel][2]))
    for rel in sorted(set(a) & set(b)):
        if a[rel][0] != b[rel][0] or a[rel][1] != b[rel][1]:
            diff.append("mode differs: %s %s vs %s" % (rel, a[rel][:2], b[rel][:2]))
    return diff


class _Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="p2p-integrate-"))
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for root, dirs, _files in os.walk(self.tmp):
            for d in dirs:
                try:
                    os.chmod(os.path.join(root, d), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def home(self, name="home"):
        h = os.path.join(self.tmp, name)
        os.makedirs(h, exist_ok=True)
        return h

    def env(self, home, **extra):
        e = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
        e.update(extra)
        return e


class Parity(_Tmp):
    """Case 1 and 7: install.sh's Linux branch and integrate write the same."""

    def _parity(self, fuse):
        rel = os.path.join(self.tmp, "rel")
        stub = make_stub(rel)
        appdir = make_appdir(os.path.join(self.tmp, "appdir"))
        bindir = make_bin(os.path.join(self.tmp, "bin"), fuse)
        shtmp = os.path.join(self.tmp, "shtmp")
        os.makedirs(shtmp)
        h1, h2 = self.home("h1"), self.home("h2")
        res = run_install_sh(stub, h1, bindir, shtmp)
        self.assertEqual(res.returncode, 0, res.stdout.decode(errors="replace"))
        r = integrate.integrate(appimage=stub, appdir=appdir,
                                env={"HOME": h2, "PATH": bindir}, mode="copy")
        self.assertTrue(r.ok, r.message)
        self.assertTrue(os.path.isfile(stub), "copy mode keeps the download")
        return h1, h2, stub, appdir, bindir

    def _check(self, fuse):
        h1, h2, _stub, _appdir, _bindir = self._parity(fuse)
        self.assertEqual(parity_diff(h1, h2), [])
        snap = snapshot(h2)
        self.assertEqual(snap[BYTE_FILES[0]][1], 0o755)
        self.assertEqual(snap[".local/bin/prompt2product"][1], 0o755)
        self.assertEqual(snap[BYTE_FILES[1]][1], 0o644)
        desktop = snap[TEXT_FILES[0]][2].decode()
        if fuse:
            self.assertNotIn("APPIMAGE_EXTRACT_AND_RUN", desktop)
        else:
            self.assertIn("Exec=env APPIMAGE_EXTRACT_AND_RUN=1 ", desktop)
        return h2

    def test_parity_fuse_present(self):
        self._check(True)

    def test_parity_fuse_absent(self):
        self._check(False)

    def test_desktop_file_validates(self):
        tool = shutil.which("desktop-file-validate")
        if not tool:
            self.skipTest("CANNOT DETERMINE: desktop-file-validate is not installed")
        h2 = self._check(True)
        p = os.path.join(h2, TEXT_FILES[0])
        res = subprocess.run([tool, p], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             check=False)
        self.assertEqual(res.returncode, 0, res.stdout.decode(errors="replace"))
        self.assertNotIn(b"error", res.stdout.lower())

    def test_sabotage_template_without_file_argument_is_caught(self):
        h1, _h2, stub, appdir, bindir = self._parity(True)
        h3 = self.home("h3")
        with mock.patch.object(integrate, "DESKTOP_TEMPLATE", "Exec={run}\n"):
            r = integrate.integrate(appimage=stub, appdir=appdir,
                                    env={"HOME": h3, "PATH": bindir}, mode="copy")
        self.assertTrue(r.ok, r.message)
        diff = parity_diff(h1, h3)
        self.assertTrue(diff, "a desktop file without %F must not pass the parity check")
        self.assertTrue(any("dev.atech.Prompt2Product.desktop" in d for d in diff), diff)


class OldNames(_Tmp):
    """Case 3: the previous names' launcher, menu entry and image go."""

    def test_old_names_removed(self):
        home = self.home()
        old = [os.path.join(home, ".local/bin/atech-atelier"),
               os.path.join(home, ".local/share/applications/dev.atech.Atelier.desktop"),
               os.path.join(home, ".local/share/applications/dev.atech.PromptToProduct.desktop"),
               os.path.join(home, ".local/share/atech-atelier/AtechAtelier.AppImage"),
               os.path.join(home, ".local/share/atech-atelier/INSTALLED"),
               os.path.join(home, ".local/bin/prompt-to-product"),
               os.path.join(home, ".local/share/prompt-to-product/PromptToProduct.AppImage")]
        for p in old:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").close()
        keep = os.path.join(home, ".local/share/prompt-to-product/my-notes.txt")
        open(keep, "w").close()
        stub = make_stub(os.path.join(self.tmp, "rel"))
        r = integrate.integrate(appimage=stub, appdir=make_appdir(os.path.join(self.tmp, "ad")),
                                env=self.env(home), mode="copy")
        self.assertTrue(r.ok, r.message)
        for p in old:
            self.assertFalse(os.path.exists(p), p)
        self.assertFalse(os.path.exists(os.path.join(home, ".local/share/atech-atelier")))
        self.assertTrue(os.path.isfile(keep), "a folder that is not empty stays")


class Offer(_Tmp):
    """Case 4: the offer_kind matrix; should_offer agrees on every row."""

    def setUp(self):
        super().setUp()
        self.h = self.home()
        self.stub = make_stub(os.path.join(self.tmp, "Downloads"),
                              "Prompt2Product-0.1.5-x86_64.AppImage")
        self.p = integrate.paths({"HOME": self.h})

    def row(self, want, env=None, cfg=None, platform="linux", ignore=False, current="0.1.5"):
        env = self.env(self.h, APPIMAGE=self.stub) if env is None else env
        cfg = {} if cfg is None else cfg
        got = integrate.offer_kind(env=env, cfg=cfg, platform=platform,
                                   ignore_declined=ignore, current=current)
        self.assertEqual(got, want, (env.get("APPIMAGE"), cfg, platform, ignore, current))
        with mock.patch.object(integrate, "_current", return_value=current):
            self.assertEqual(integrate.should_offer(env=env, cfg=cfg, platform=platform,
                                                    ignore_declined=ignore),
                             got is not None)
            self.assertEqual(integrate.offer_kind(env=env, cfg=cfg, platform=platform,
                                                  ignore_declined=ignore), got)

    def _menu(self, installed_name="Prompt2Product-0.1.4-x86_64.AppImage"):
        os.makedirs(os.path.dirname(self.p["desktop"]), exist_ok=True)
        with open(self.p["desktop"], "w") as fh:
            fh.write("[Desktop Entry]\n")
        os.makedirs(self.p["dest"], exist_ok=True)
        if installed_name:
            with open(self.p["installed"], "w") as fh:
                fh.write("%s  %s\n" % ("0" * 64, installed_name))
        elif os.path.exists(self.p["installed"]):
            os.remove(self.p["installed"])

    def test_never_offered(self):
        self.row(None, platform="darwin")
        self.row(None, platform="win32")
        self.row(None, env=self.env(self.h, APPIMAGE=self.stub, QT_QPA_PLATFORM="offscreen"))
        self.row(None, env=self.env(self.h, APPIMAGE=self.stub, ATECH_INTEGRATE="0"))
        self.row(None, env=self.env(self.h))
        self.row(None, env=self.env(self.h, APPIMAGE=os.path.join(self.tmp, "gone.AppImage")))
        os.makedirs(self.p["dest"], exist_ok=True)
        shutil.copy(self.stub, self.p["img"])
        self.row(None, env=self.env(self.h, APPIMAGE=self.p["img"]))

    def test_forced(self):
        self.row("add", env=self.env(self.h, QT_QPA_PLATFORM="offscreen", ATECH_INTEGRATE="1"))

    def test_add_and_declined(self):
        self.row("add")
        self.row(None, cfg={"integrate_declined": True})
        self.row("add", cfg={"integrate_declined": True}, ignore=True)
        self.row("add", cfg={"integrate_declined": False})

    def test_replace(self):
        self._menu("Prompt2Product-0.1.4-x86_64.AppImage")
        self.row("replace", current="0.1.5")
        self.row(None, current="0.1.4")
        self.row(None, current="0.1.3")                   # never a downgrade
        self.row("replace", current="0.1.5", cfg={"integrate_declined": True})
        self.row(None, current="0.1.5", cfg={"integrate_replace_declined": "0.1.5"})
        self.row("replace", current="0.1.5", cfg={"integrate_replace_declined": "0.1.5"},
                 ignore=True)
        self.row("replace", current="0.1.6", cfg={"integrate_replace_declined": "0.1.5"})
        self._menu("AtechAtelier-0.1.3-x86_64.AppImage")
        self.row("replace", current="0.1.5")
        self._menu(None)                                   # INSTALLED missing
        self.row("replace", current="0.1.5")
        self._menu("something.AppImage")                   # no version in the name
        self.assertIsNone(integrate.installed_version({"HOME": self.h}))
        self.row("replace", current="0.1.5")

    def test_installed_version(self):
        self._menu("Prompt2Product-0.1.4-rc.1-x86_64.AppImage")
        self.assertEqual(integrate.installed_version({"HOME": self.h}), "0.1.4-rc.1")
        self._menu(None)
        self.assertIsNone(integrate.installed_version({"HOME": self.h}))

    def test_decline(self):
        self.assertEqual(integrate.decline(), {"integrate_declined": True})
        self.assertEqual(integrate.decline("replace", "0.1.5"),
                         {"integrate_replace_declined": "0.1.5"})


class Repeat(_Tmp):
    """Case 5: twice is the same; a newer download replaces the image only."""

    def test_idempotent(self):
        home = self.home()
        env = self.env(home)
        stub = make_stub(os.path.join(self.tmp, "rel"), "Prompt2Product-0.1.4-x86_64.AppImage")
        ad = make_appdir(os.path.join(self.tmp, "ad"))
        self.assertTrue(integrate.integrate(appimage=stub, appdir=ad, env=env, mode="copy").ok)
        first = snapshot(home)
        self.assertTrue(integrate.integrate(appimage=stub, appdir=ad, env=env, mode="copy").ok)
        self.assertEqual(snapshot(home), first)
        self.assertIsNone(integrate.offer_kind(env=dict(env, APPIMAGE=stub), cfg={},
                                               platform="linux", current="0.1.4"))

    def test_replace_newer_download(self):
        home = self.home()
        env = self.env(home)
        ad = make_appdir(os.path.join(self.tmp, "ad"))
        old = make_stub(os.path.join(self.tmp, "a"), "Prompt2Product-0.1.4-x86_64.AppImage", "old")
        new = make_stub(os.path.join(self.tmp, "b"), "Prompt2Product-0.1.5-x86_64.AppImage", "new")
        self.assertTrue(integrate.integrate(appimage=old, appdir=ad, env=env, mode="copy").ok)
        p = integrate.paths(env)
        before = snapshot(home)
        self.assertEqual(integrate.offer_kind(env=dict(env, APPIMAGE=new), cfg={},
                                              platform="linux", current="0.1.5"), "replace")
        self.assertTrue(integrate.integrate(appimage=new, appdir=ad, env=env, mode="copy").ok)
        after = snapshot(home)
        with open(p["installed"]) as fh:
            self.assertTrue(fh.read().endswith("  Prompt2Product-0.1.5-x86_64.AppImage\n"))
        self.assertEqual(integrate.installed_version(env), "0.1.5")
        for rel in (TEXT_FILES[0], TEXT_FILES[1]):
            self.assertEqual(after[rel], before[rel], rel)
        with open(new, "rb") as fh:
            self.assertEqual(after[BYTE_FILES[0]][2], fh.read())
        self.assertNotEqual(after[BYTE_FILES[0]][2], before[BYTE_FILES[0]][2])
        self.assertIsNone(integrate.offer_kind(env=dict(env, APPIMAGE=new), cfg={},
                                               platform="linux", current="0.1.5"))


class Failure(_Tmp):
    """Case 6: no exception, a plain message, no half file."""

    def test_read_only_dest(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("CANNOT DETERMINE: root ignores folder permissions")
        home = self.home()
        env = self.env(home)
        dest = integrate.paths(env)["dest"]
        os.makedirs(dest)
        os.chmod(dest, 0o555)
        for mode in ("copy", "move"):
            stub = make_stub(os.path.join(self.tmp, "rel-" + mode))
            r = integrate.integrate(appimage=stub, appdir="", env=env, mode=mode)
            self.assertFalse(r.ok)
            self.assertTrue(r.message.startswith("Could not add it"), r.message)
            self.assertTrue(r.message.endswith("."), r.message)
            self.assertEqual(os.listdir(dest), [])
            self.assertTrue(os.path.isfile(stub), "the download is not lost")

    def test_read_only_bin_changes_nothing(self):
        """Review: a ~/.local/bin the user cannot write (made by a sudo pip
        install) used to stop it after the download had moved and the menu
        entry was written. Now nothing changes and the message says why."""
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("CANNOT DETERMINE: root ignores folder permissions")
        home = self.home()
        env = self.env(home)
        p = integrate.paths(env)
        os.makedirs(p["bin"])
        os.chmod(p["bin"], 0o555)
        stub = make_stub(os.path.join(home, "Downloads"))
        for mode in ("auto", "move", "copy"):
            r = integrate.integrate(appimage=stub, appdir="", env=env, mode=mode)
            self.assertFalse(r.ok, mode)
            self.assertEqual(r.message, "Could not add it to the applications menu: "
                             "the folder ~/.local/bin cannot be changed.")
            self.assertTrue(os.path.isfile(stub), "the download stays where it was")
            self.assertFalse(os.path.exists(p["img"]))
            self.assertFalse(os.path.exists(p["desktop"]))

    def test_no_space(self):
        home = self.home()
        stub = make_stub(os.path.join(self.tmp, "rel"))
        usage = shutil.disk_usage(self.tmp)._replace(free=10)
        with mock.patch.object(integrate.shutil, "disk_usage", return_value=usage):
            r = integrate.integrate(appimage=stub, appdir="", env=self.env(home), mode="copy")
        self.assertFalse(r.ok)
        self.assertTrue(r.message.startswith("Not enough free space. It needs about "), r.message)
        self.assertFalse(os.path.exists(integrate.paths(self.env(home))["img"]))

    def test_no_file(self):
        r = integrate.integrate(appimage=None, env=self.env(self.home()))
        self.assertFalse(r.ok)
        self.assertTrue(r.message.startswith("Could not add it"), r.message)


class MoveOrCopy(_Tmp):
    """Case 6b: move renames the download into place; copy keeps it."""

    def _stub(self, home):
        return make_stub(os.path.join(home, "Downloads"), "Prompt2Product-0.1.4-x86_64.AppImage")

    def test_move(self):
        home = self.home()
        env = self.env(home)
        stub = self._stub(home)
        with open(stub, "rb") as fh:
            data = fh.read()
        r = integrate.integrate(appimage=stub, appdir="", env=env, mode="move")
        self.assertTrue(r.ok, r.message)
        self.assertFalse(os.path.exists(stub))
        p = integrate.paths(env)
        with open(p["img"], "rb") as fh:
            self.assertEqual(fh.read(), data)
        self.assertEqual(stat.S_IMODE(os.stat(p["img"]).st_mode), 0o755)
        with open(p["installed"]) as fh:
            self.assertEqual(fh.read(), "%s  %s\n" % (hashlib.sha256(data).hexdigest(),
                                                      os.path.basename(stub)))
        self.assertIn("moved to ~/.local/share/prompt2product", r.message)

    def test_auto_moves_on_one_filesystem(self):
        home = self.home()
        env = self.env(home)
        stub = self._stub(home)
        self.assertTrue(integrate.same_filesystem(stub, env))
        self.assertTrue(integrate.integrate(appimage=stub, appdir="", env=env).ok)
        self.assertFalse(os.path.exists(stub))

    def test_auto_copies_across_filesystems_and_delete_on_click(self):
        home = self.home()
        env = self.env(home)
        stub = self._stub(home)
        with mock.patch.object(integrate, "same_filesystem", return_value=False):
            r = integrate.integrate(appimage=stub, appdir="", env=env)
        self.assertTrue(r.ok, r.message)
        self.assertTrue(os.path.isfile(stub), "a copy leaves the download")
        self.assertTrue(os.path.isfile(r.img))
        with mock.patch.dict(os.environ, {"HOME": home}):
            os.environ.pop("XDG_DATA_HOME", None)
            self.assertFalse(integrate.remove_download(r.img), "never the installed copy")
            self.assertTrue(os.path.isfile(r.img))
            self.assertTrue(integrate.remove_download(stub))
        self.assertFalse(os.path.exists(stub))
        self.assertFalse(integrate.remove_download(stub))

    def test_auto_copies_from_a_folder_it_cannot_change(self):
        """Review: an image in a folder the user may not change (/opt, a
        read-only disk) on the same filesystem is copied, not refused."""
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("CANNOT DETERMINE: root ignores folder permissions")
        home = self.home()
        env = self.env(home)
        stub = self._stub(home)
        os.chmod(os.path.dirname(stub), 0o555)
        r = integrate.integrate(appimage=stub, appdir="", env=env)
        self.assertTrue(r.ok, r.message)
        self.assertEqual(r.message, "Added to the applications menu.")
        self.assertTrue(os.path.isfile(stub))
        self.assertTrue(os.path.isfile(r.img))

    def test_auto_copies_when_the_rename_crosses_a_mount(self):
        """Review: same device number, another mount (a bind mount): the
        rename fails with EXDEV, and "auto" copies instead."""
        import errno
        home = self.home()
        env = self.env(home)
        stub = self._stub(home)
        real_replace = os.replace

        def replace(src, dst):
            if os.path.realpath(src) == os.path.realpath(stub):
                raise OSError(errno.EXDEV, "Invalid cross-device link")
            return real_replace(src, dst)

        with mock.patch.object(integrate.os, "replace", replace):
            r = integrate.integrate(appimage=stub, appdir="", env=env)
            self.assertTrue(r.ok, r.message)
            self.assertTrue(os.path.isfile(stub), "copied, so the download stays")
            with open(stub, "rb") as a, open(r.img, "rb") as b:
                self.assertEqual(a.read(), b.read())
            moved = integrate.integrate(appimage=stub, appdir="", env=env, mode="move")
        self.assertFalse(moved.ok, "an explicit move does not turn into a copy")

    def test_progress_is_reported(self):
        home = self.home()
        seen = []
        stub = self._stub(home)
        integrate.integrate(appimage=stub, appdir="", env=self.env(home), mode="copy",
                            progress=lambda d, t: seen.append((d, t)))
        size = os.path.getsize(stub)
        self.assertTrue(seen)
        self.assertEqual(seen[-1], (size, size))


class Pure(unittest.TestCase):
    def test_product_names(self):
        self.assertEqual(integrate.product_for("Prompt2Product-0.1.4-x86_64.AppImage"),
                         "Prompt2Product")
        self.assertEqual(integrate.product_for("PromptToProduct-0.1.3-x86_64.AppImage"),
                         "Prompt To Product")
        self.assertEqual(integrate.product_for("AtechAtelier-0.1.3-x86_64.AppImage"),
                         "Atech Atelier")
        self.assertEqual(integrate.product_for("AtechAICAD-0.1.2-x86_64.AppImage"),
                         "Atech AI CAD")
        self.assertEqual(integrate.product_for("whatever.AppImage"), "Prompt2Product")

    def test_run_command(self):
        none = lambda n: None                               # noqa: E731
        three = lambda n: "/usr/bin/fusermount3" if n == "fusermount3" else None  # noqa: E731
        self.assertEqual(integrate.run_command("/a b/x", which=none),
                         'env APPIMAGE_EXTRACT_AND_RUN=1 "/a b/x"')
        self.assertEqual(integrate.run_command("/a b/x", which=three), '"/a b/x"')

    def test_paths_follow_xdg_data_home(self):
        p = integrate.paths({"HOME": "/h", "XDG_DATA_HOME": "/d"})
        self.assertEqual(p["img"], "/d/prompt2product/Prompt2Product.AppImage")
        self.assertEqual(p["launcher"], "/h/.local/bin/prompt2product")
        self.assertEqual(integrate.paths({"HOME": "/h", "XDG_DATA_HOME": ""})["data"],
                         "/h/.local/share")

    def test_no_qt_at_import(self):
        code = ("import sys; sys.path.insert(0, %r); import acadagent.integrate, "
                "acadagent.updates, acadagent.proc_util; "
                "print('QT=' + str(any(m.startswith('PySide') for m in sys.modules)))"
                % os.path.dirname(HERE))
        res = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, check=False, timeout=60)
        self.assertIn(b"QT=False", res.stdout, res.stdout)


if __name__ == "__main__":
    unittest.main()
