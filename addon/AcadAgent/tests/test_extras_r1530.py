"""R1530: the pinned mesh tool (manifold3d) and how it reaches the app.

  TestLock          branding/extras.lock: one linux-x86_64 line, the pinned
                    URL, sha256 and size of manifold3d 3.5.5
  TestFetch         branding/fetch_extras.py on a fake wheel (a zip with a
                    top-level .so and .pyi, a manifold3d/ decoy folder, a
                    dist-info licence and RECORD): exactly the .so, the .pyi
                    and LICENSE.manifold3d are unpacked; a wrong sha256 or
                    size is refused (cached or downloaded); --verify fails on
                    a flipped byte and on an extra file; an unknown platform
                    exits 2
  TestBundling      build_appimage.sh section 3e before 3d and the licence
                    in EXTRA_LICENSES; build_macos.sh untouched; the
                    verify_tree rows; NOTICE, CREDITS, .gitignore; the
                    libraries linked into the .so (nanobind, Clipper2,
                    oneTBB) credited, LICENSE.nanobind shipped
  TestSandboxHooks  sandbox._extras_dir: a dev extras folder outside the
                    FreeCAD tree is named to the child (ATECH_P2P_EXTRAS) and
                    bound read-only, never put on its sys.path; inside the
                    tree or absent: nothing changes
  MeshUnderFreeCAD  tests/fc_mesh_isolation_r1530.py (stages A-D) and
                    tests/fc_mesh_r1530.py (the atech_mesh API and the
                    sandbox ./check) under freecadcmd, and stage D's two
                    sabotage runs. Skipped when the unpacked manifold3d is
                    not found: put it in place with
                        python3 branding/fetch_extras.py --platform linux-x86_64 \\
                            --into dist/extras/linux-x86_64
                    or point $ATECH_P2P_EXTRAS at such a folder.

Plain Python (FreeCAD only through freecadcmd):
    ATECH_FREECADCMD=<freecadcmd> python3 -m unittest -v test_extras_r1530
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(ADDON))
BRANDING = os.path.join(REPO, "branding")
FETCH = os.path.join(BRANDING, "fetch_extras.py")
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

from acadagent import sandbox  # noqa: E402

PIN = {"platform": "linux-x86_64",
       "file": "manifold3d-3.5.5-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
       "sha256": "6c242777e90ddc90d61a6846562b2356d87b03ea04a9b2035b534124fdffb733",
       "size": 1340657}
SO = "manifold3d.cpython-311-x86_64-linux-gnu.so"
#: libraries linked into the wheel's .so (measured: its strings, and ldd
#: needs no shared copy of them) and what NOTICE must say of each
STATIC_LIBS = {"nanobind": ("nanobind", "BSD-3-Clause"),
               "Clipper2": ("Clipper2", "BSL-1.0"),
               "oneTBB": ("oneTBB", "2022.3.0", "Apache-2.0")}
#: a byte string in the .so that shows each one is inside
STATIC_MARKERS = {"nanobind": b"nanobind", "Clipper2": b"Clipper2Lib",
                  "oneTBB": b"oneTBB: VERSION"}


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def fetch(*args, env=None):
    p = subprocess.run([sys.executable, FETCH] + list(args), capture_output=True,
                       text=True, timeout=120, env=env)
    return p.returncode, p.stdout + p.stderr


class TestLock(unittest.TestCase):
    def test_the_pin(self):
        lines = [ln.split() for ln in read(os.path.join(BRANDING, "extras.lock")).splitlines()
                 if ln.strip() and not ln.startswith("#")]
        self.assertEqual(len(lines), 1, lines)
        plat, url, digest, size = lines[0]
        self.assertEqual(plat, PIN["platform"])
        self.assertTrue(url.startswith("https://files.pythonhosted.org/"), url)
        self.assertTrue(url.endswith("/" + PIN["file"]), url)
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(digest, PIN["sha256"])
        self.assertEqual(int(size), PIN["size"])
        self.assertNotIn("latest", url.lower())


class TestFetch(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="atech-r1530-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.wheel = os.path.join(self.d, "src", "manifold3d-9.9.9-cp311-cp311-linux_x86_64.whl")
        os.makedirs(os.path.dirname(self.wheel))
        with zipfile.ZipFile(self.wheel, "w") as z:
            z.writestr(SO, b"\x7fELF fake shared object")
            z.writestr("manifold3d.pyi", "def f() -> int: ...\n")
            z.writestr("manifold3d/__init__.py", "raise SystemExit('decoy')\n")
            z.writestr("manifold3d/evil.so", b"decoy")
            z.writestr("manifold3d-9.9.9.dist-info/licenses/LICENSE", "Apache License\n")
            z.writestr("manifold3d-9.9.9.dist-info/licenses/AUTHORS", "someone\n")
            z.writestr("manifold3d-9.9.9.dist-info/RECORD", "x\n")
            z.writestr("other.so", b"not ours")
        self.cache = os.path.join(self.d, "cache")
        self.dest = os.path.join(self.d, "dest")

    def lock(self, digest=None, size=None, plat="linux-x86_64"):
        p = os.path.join(self.d, "extras.lock")
        with open(p, "w") as fh:
            fh.write("# test\n%s file://%s %s %d\n" % (
                plat, self.wheel, digest or sha(self.wheel),
                size if size is not None else os.path.getsize(self.wheel)))
        return p

    def files(self):
        out = set()
        for dp, _dns, fns in os.walk(self.dest):
            for f in fns:
                out.add(os.path.relpath(os.path.join(dp, f), self.dest).replace(os.sep, "/"))
        return out

    def test_download_and_unpack_exactly_three_files(self):
        rc, out = fetch("--platform", "linux-x86_64", "--into", self.dest,
                        "--cache", self.cache, "--lock", self.lock())
        self.assertEqual(rc, 0, out)
        self.assertIn("EXTRAS_OK=3", out)
        self.assertIn("EXTRAS_VERSION=manifold3d 9.9.9", out)
        self.assertEqual(self.files(), {"manifold3d/" + SO, "manifold3d/manifold3d.pyi",
                                        "LICENSE.manifold3d", "MANIFEST.sha256"})
        self.assertEqual(read(os.path.join(self.dest, "LICENSE.manifold3d")), "Apache License\n")
        self.assertTrue(os.access(os.path.join(self.dest, "manifold3d", SO), os.X_OK))
        man = read(os.path.join(self.dest, "MANIFEST.sha256"))
        self.assertEqual(len(man.splitlines()), 3)
        self.assertIn("%s  manifold3d/%s" % (sha(os.path.join(self.dest, "manifold3d", SO)), SO),
                      man)
        # --offline now works from the cache, and a re-run replaces, not adds.
        rc, out = fetch("--platform", "linux-x86_64", "--into", self.dest,
                        "--cache", self.cache, "--lock", self.lock(), "--offline")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.files()), 4)

    def test_wrong_hash_or_size_is_refused(self):
        for kw in ({"digest": "0" * 64}, {"size": 1}):
            rc, out = fetch("--platform", "linux-x86_64", "--into", self.dest,
                            "--cache", self.cache, "--lock", self.lock(**kw))
            self.assertEqual(rc, 1, out)
            self.assertIn("refused", out)
            self.assertFalse(os.path.exists(self.dest), out)
            self.assertEqual(os.listdir(self.cache), [], "a refused download was kept")

    def test_a_bad_cached_copy_is_refused_offline(self):
        os.makedirs(self.cache)
        shutil.copy(self.wheel, self.cache)
        with open(os.path.join(self.cache, os.path.basename(self.wheel)), "ab") as fh:
            fh.write(b"x")
        rc, out = fetch("--platform", "linux-x86_64", "--into", self.dest,
                        "--cache", self.cache, "--lock", self.lock(), "--offline")
        self.assertEqual(rc, 1, out)
        self.assertIn("does not match", out)
        self.assertFalse(os.path.exists(self.dest))

    def test_verify_fails_on_a_flipped_byte_and_an_extra_file(self):
        rc, out = fetch("--platform", "linux-x86_64", "--into", self.dest,
                        "--cache", self.cache, "--lock", self.lock())
        self.assertEqual(rc, 0, out)
        rc, out = fetch("--verify", self.dest)
        self.assertEqual(rc, 0, out)
        self.assertIn("EXTRAS_VERIFY=OK", out)
        so = os.path.join(self.dest, "manifold3d", SO)
        with open(so, "r+b") as fh:
            b = fh.read(1)
            fh.seek(0)
            fh.write(bytes([b[0] ^ 1]))
        rc, out = fetch("--verify", self.dest)
        self.assertEqual(rc, 1, out)
        self.assertIn("changed manifold3d/" + SO, out)
        with open(so, "r+b") as fh:
            fh.write(b)
        self.assertEqual(fetch("--verify", self.dest)[0], 0)
        with open(os.path.join(self.dest, "manifold3d", "extra.py"), "w") as fh:
            fh.write("")
        rc, out = fetch("--verify", self.dest)
        self.assertEqual(rc, 1, out)
        self.assertIn("not in the manifest: manifold3d/extra.py", out)

    def test_unknown_platform_exits_2(self):
        rc, out = fetch("--platform", "plan9-mips", "--into", self.dest,
                        "--cache", self.cache)
        self.assertEqual(rc, 2, out)
        self.assertIn("no pinned wheel for plan9-mips", out)
        self.assertEqual(fetch("--into", self.dest)[0], 2)

    def test_cache_from_the_environment(self):
        env = dict(os.environ, ATECH_EXTRAS_CACHE=self.cache)
        rc, out = fetch("--platform", "linux-x86_64", "--into", self.dest,
                        "--lock", self.lock(), env=env)
        self.assertEqual(rc, 0, out)
        self.assertEqual(os.listdir(self.cache), [os.path.basename(self.wheel)])


class TestBundling(unittest.TestCase):
    def test_build_appimage_section_3e(self):
        s = read(os.path.join(BRANDING, "build_appimage.sh"))
        i3e = s.index("# ------------------------------------------- "
                      "3e. p2p-extras (manifold3d, R1530)")
        i3d = s.index("# --------------------------------------------------- 3d. AppRun")
        i3c = s.index('say "mcp addon bundled"')
        self.assertLess(i3c, i3e)
        self.assertLess(i3e, i3d)
        sec = s[i3e:i3d]
        self.assertIn('"$HERE/fetch_extras.py" --platform linux-x86_64', sec)
        self.assertIn('--into "$ROOT/usr/lib/p2p-extras"', sec)
        self.assertIn("|| fail", sec)
        m = re.search(r"EXTRA_LICENSES=\(([^)]*)\)", s)
        self.assertIn("LICENSE.manifold3d", m.group(1).split())
        lic = read(os.path.join(BRANDING, "third_party", "LICENSE.manifold3d"))
        self.assertIn("Apache License", lic)
        self.assertIn("Version 2.0, January 2004", lic)

    def test_macos_build_is_unchanged(self):
        s = read(os.path.join(BRANDING, "build_macos.sh"))
        for word in ("manifold", "p2p-extras", "fetch_extras"):
            self.assertNotIn(word, s)

    def test_verify_tree_rows(self):
        s = read(os.path.join(BRANDING, "verify_tree.py"))
        block = s[s.index("# ------------------------------------------------ "
                          "p2p-extras: manifold3d (R1530)"):
                  s.index("# ------------------------------------------------ "
                          "desktop integration")]
        for want in ('"manifold3d present"', '"manifold3d runs"',
                     '"third_party/LICENSE.manifold3d"', "MANIFEST.sha256", "6429.36",
                     "timeout=30", '"-I", "-B"', "not bundled on macOS this round"):
            self.assertIn(want, block)

    def test_notices(self):
        notice = read(os.path.join(BRANDING, "third_party", "NOTICE.third_party"))
        tail = notice[notice.rindex("\n\n"):]
        for want in ("manifold3d", "3.5.5", "Apache-2.0", "https://github.com/elalish/manifold",
                     "unmodified", "usr/lib/p2p-extras/", "Linux app only",
                     "LICENSE.manifold3d"):
            self.assertIn(want, tail)
        credits = read(os.path.join(REPO, "CREDITS.md")).splitlines()
        i = next(n for n, ln in enumerate(credits) if ln.startswith("| **AppImage type-2 runtime**"))
        self.assertTrue(credits[i + 1].startswith("| **manifold3d**"), credits[i + 1])
        self.assertIn("Apache-2.0", credits[i + 1])
        self.assertIn("LICENSE.manifold3d", credits[i + 1])
        self.assertIn("dist/extras/", read(os.path.join(REPO, ".gitignore")).splitlines())

    def test_static_libraries_are_credited(self):
        """The wheel's .so has nanobind (BSD-3-Clause), Clipper2 (BSL-1.0)
        and oneTBB (Apache-2.0) linked in; the wheel ships no notice for
        them. nanobind's licence asks for its notice in the documentation
        of a binary copy, so its text ships as LICENSE.nanobind."""
        notice = read(os.path.join(BRANDING, "third_party", "NOTICE.third_party"))
        tail = notice[notice.rindex("\n\n"):]
        for want in STATIC_LIBS.values():
            for w in want:
                self.assertIn(w, tail)
        self.assertIn("LICENSE.nanobind", tail)
        self.assertIn("Wenzel Jakob", tail)
        credits = [ln for ln in read(os.path.join(REPO, "CREDITS.md")).splitlines()
                   if ln.startswith("| **manifold3d**")]
        self.assertEqual(len(credits), 1)
        for w in ("nanobind", "BSD-3-Clause", "Clipper2", "BSL-1.0", "oneTBB",
                  "LICENSE.nanobind"):
            self.assertIn(w, credits[0])
        s = read(os.path.join(BRANDING, "build_appimage.sh"))
        m = re.search(r"EXTRA_LICENSES=\(([^)]*)\)", s)
        self.assertIn("LICENSE.nanobind", m.group(1).split())
        lic = read(os.path.join(BRANDING, "third_party", "LICENSE.nanobind"))
        self.assertIn("Copyright (c) 2022 Wenzel Jakob", lic)
        self.assertIn("Redistributions in binary form must reproduce", lic)
        self.assertIn('"third_party/LICENSE.nanobind"',
                      read(os.path.join(BRANDING, "verify_tree.py")))

    def test_every_library_found_in_the_so_is_credited(self):
        """When the unpacked .so is at hand: each library whose marker is
        in its bytes must be named in NOTICE (a newer pin that links in
        something else then fails here)."""
        so = None
        for d in ((os.environ.get("ATECH_P2P_EXTRAS") or "").strip(),
                  os.path.join(REPO, "dist", "extras", "linux-x86_64")):
            p = os.path.join(d, "manifold3d", SO) if d else ""
            if p and os.path.isfile(p):
                so = p
                break
        if so is None:
            self.skipTest("the manifold3d .so is not unpacked here (branding/fetch_extras.py)")
        with open(so, "rb") as fh:
            data = fh.read()
        notice = read(os.path.join(BRANDING, "third_party", "NOTICE.third_party"))
        tail = notice[notice.rindex("\n\n"):]
        found = [name for name, marker in STATIC_MARKERS.items() if marker in data]
        self.assertEqual(sorted(found), sorted(STATIC_MARKERS))
        for name in found:
            self.assertIn(name, tail)


class TestSandboxHooks(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="atech-r1530-sb-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.fc = os.path.join(self.d, "fc", "usr", "bin", "freecadcmd")
        os.makedirs(os.path.dirname(self.fc))
        with open(self.fc, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(self.fc, 0o755)
        self.extras = os.path.join(self.d, "extras")
        os.makedirs(os.path.join(self.extras, "manifold3d"))
        self.ws = os.path.join(self.d, "ws")
        os.makedirs(self.ws)

    def env(self, value):
        e = {k: v for k, v in os.environ.items() if k != "ATECH_P2P_EXTRAS"}
        if value:
            e["ATECH_P2P_EXTRAS"] = value
        e["ATECH_FREECADCMD"] = self.fc
        return mock.patch.dict(os.environ, e, clear=True)

    def test_dev_extras_are_named_and_bound_read_only(self):
        with self.env(self.extras):
            self.assertEqual(sandbox._extras_dir(), self.extras)
            self.assertEqual(sandbox._passthrough_env().get("ATECH_P2P_EXTRAS"), self.extras)
            a = sandbox._argv("bwrap", self.fc, self.ws, self.d, ())
            pairs = list(zip(a, a[1:], a[2:]))
            self.assertIn(("--ro-bind", self.extras, self.extras), pairs)
            b = sandbox._seatbelt_argv(self.fc, self.ws, self.d, ())
            self.assertTrue(any(x.startswith("RO") and x.endswith("=" + self.extras)
                                for x in b), b)
            text = sandbox.wrapper_script(self.ws, freecadcmd=self.fc, mode="bwrap")
            self.assertIn("ATECH_P2P_EXTRAS=" + self.extras, text)
            self.assertIn("ATECH_CHECK_PATH='' ", text)       # not on the child's sys.path

    def test_absent_or_inside_the_tree_changes_nothing(self):
        with self.env(""):
            base = sandbox._argv("bwrap", self.fc, self.ws, self.d, ())
        with self.env(os.path.join(self.d, "nowhere")):
            self.assertIsNone(sandbox._extras_dir())
            self.assertNotIn("ATECH_P2P_EXTRAS", sandbox._passthrough_env())
            self.assertEqual(sandbox._argv("bwrap", self.fc, self.ws, self.d, ()), base)
        inside = os.path.join(self.d, "fc", "usr", "lib", "p2p-extras")
        os.makedirs(os.path.join(inside, "manifold3d"))
        with self.env(inside):
            self.assertIsNone(sandbox._extras_dir())
            self.assertNotIn("ATECH_P2P_EXTRAS", sandbox._passthrough_env())

    def test_a_folder_without_the_tool_is_not_extras(self):
        empty = os.path.join(self.d, "empty")
        os.makedirs(empty)
        with self.env(empty):
            self.assertIsNone(sandbox._extras_dir())


def _freecadcmd():
    fc = os.environ.get("ATECH_FREECADCMD") or sandbox.find_freecadcmd()
    return fc if fc and os.access(fc, os.X_OK) else None


class MeshUnderFreeCAD(unittest.TestCase):
    """The two freecadcmd scripts; each prints FC_MESH_OK, FC_MESH_FAIL <n>
    or FC_MESH_SKIP <why>."""

    def run_fc(self, script, timeout=1200, **env):
        fc = _freecadcmd()
        if not fc:
            self.skipTest("no freecadcmd (set ATECH_FREECADCMD)")
        home = tempfile.mkdtemp(prefix="atech-r1530-home-")
        self.addCleanup(shutil.rmtree, home, True)
        e = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen", **env)
        p = subprocess.run([fc, os.path.join(HERE, script)], cwd=home, env=e,
                           capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        out = (p.stdout + p.stderr).decode("utf-8", "replace")
        m = re.search(r"^FC_MESH_SKIP (.*)$", out, re.M)
        if m:
            self.skipTest("manifold3d not found (%s): run branding/fetch_extras.py "
                          "--platform linux-x86_64 --into dist/extras/linux-x86_64, "
                          "or set ATECH_P2P_EXTRAS" % m.group(1))
        lines = "\n".join(ln for ln in out.splitlines()
                          if ln.startswith(("PASS ", "FAIL ", "FC_MESH", "SANDBOX", "SKIP ")))
        return out, lines

    def test_isolation_stages_a_to_d(self):
        out, lines = self.run_fc("fc_mesh_isolation_r1530.py")
        print("\n" + lines)
        self.assertRegex(out, r"(?m)^FC_MESH_OK$", lines or out[-3000:])
        for stage in ("stage A", "stage B", "stage C (early", "stage C (late", "stage D"):
            self.assertRegex(out, r"(?m)^PASS %s" % re.escape(stage), lines)

    def test_stage_d_sabotage_fails(self):
        for how in ("kill", "volume"):
            out, lines = self.run_fc("fc_mesh_isolation_r1530.py", FC_MESH_STAGES="D",
                                     STAGE_D_SABOTAGE=how)
            self.assertRegex(out, r"(?m)^FAIL stage D", lines or out[-3000:])
            self.assertRegex(out, r"(?m)^FC_MESH_FAIL 1$", lines)

    def test_atech_mesh_api_and_sandbox(self):
        out, lines = self.run_fc("fc_mesh_r1530.py")
        print("\n" + lines)
        self.assertRegex(out, r"(?m)^FC_MESH_OK$", lines or out[-3000:])
        for name in ("cut ", "cut cache hit", "no model.py: no cache",
                     "read-only cache: still a result", "not a mesh file",
                     "union", "section dumbbell",
                     "section gap (sabotage)", "open mesh", "killed child", "alive after",
                     "copy finds its child", "missing: available() False",
                     "missing: cut raises MeshError"):
            self.assertRegex(out, r"(?m)^PASS %s" % re.escape(name), lines)


if __name__ == "__main__":
    unittest.main()
