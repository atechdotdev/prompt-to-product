#!/usr/bin/env python3
"""publish_release.sh: a release published by hand is one the app and the
download page can see.

The app's update check and the download page read
/releases/latest/download/latest.json, and GitHub's "latest" never points
at a prerelease. So the hand path must publish the latest release (no
--prerelease) and upload latest.json, built and checked by latest_json.py
the way release.yml does it.

A stand-in AppImage (the type-2 magic at offset 8, nothing else) in a temp
dist. The dry run must name latest.json in its command and write nothing;
--execute runs a fake `gh` that keeps the files it is given, and the
uploaded latest.json must pass latest_json.py --check against them.

    python3 branding/tests/test_publish_release.py   -> PUBLISH_RELEASE_TESTS_OK
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BRANDING = os.path.dirname(HERE)
SCRIPT = os.path.join(BRANDING, "publish_release.sh")
LATEST = os.path.join(BRANDING, "latest_json.py")
GH_REPO = "atechdotdev/prompt-to-product"
sys.path.insert(0, BRANDING)

import release_meta as rm  # noqa: E402

FAKE_GH = """#!/bin/sh
# a stand-in for the GitHub CLI: keep the arguments and the files
printf '%s\\n' "$@" > "$GH_CAPTURE/args"
for a in "$@"; do
  if [ -f "$a" ]; then cp "$a" "$GH_CAPTURE/"; fi
done
"""


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class PublishRelease(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atech-publish-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dist = os.path.join(self.tmp, "dist")
        os.makedirs(self.dist)
        self.version = rm.read_version()
        self.img = rm.out_name(self.version)
        with open(os.path.join(self.dist, self.img), "wb") as fh:
            fh.write(b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\x00" * 501)
        self._sums()
        self.bin = os.path.join(self.tmp, "bin")
        self.capture = os.path.join(self.tmp, "capture")
        os.makedirs(self.bin)
        os.makedirs(self.capture)
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w") as fh:
            fh.write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)

    def _sums(self, names=None):
        names = names or [self.img]
        with open(os.path.join(self.dist, "SHA256SUMS"), "w") as fh:
            for n in names:
                fh.write("%s  %s\n" % (_sha(os.path.join(self.dist, n)), n))

    def run_script(self, execute=False):
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ.get("PATH", ""),
                   GH_CAPTURE=self.capture, ATECH_PUBLISH_CONFIRM=GH_REPO)
        argv = ["bash", SCRIPT, "--dist", self.dist] + (["--execute"] if execute else [])
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=120)

    def test_dry_run_names_latest_json_and_is_not_a_prerelease(self):
        before = sorted(os.listdir(self.dist))
        sums = _sha(os.path.join(self.dist, "SHA256SUMS"))
        p = self.run_script()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        cmd = [ln for ln in p.stdout.splitlines() if ln.startswith("command ")]
        self.assertEqual(len(cmd), 1, p.stdout)
        self.assertIn("latest.json", cmd[0])
        self.assertNotIn("--prerelease", cmd[0])
        self.assertIn("--latest", cmd[0])
        self.assertIn("latest release", p.stdout)
        self.assertIn("latest.json  version %s, %s" % (self.version, self.img), p.stdout)
        # a dry run writes nothing
        self.assertEqual(sorted(os.listdir(self.dist)), before)
        self.assertEqual(_sha(os.path.join(self.dist, "SHA256SUMS")), sums)
        self.assertFalse(os.path.exists(os.path.join(self.capture, "args")))

    def test_execute_uploads_a_latest_json_that_matches(self):
        p = self.run_script(execute=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.capture, "args")) as fh:
            args = fh.read().split("\n")
        self.assertNotIn("--prerelease", args)
        self.assertIn("--latest", args)
        got = sorted(f for f in os.listdir(self.capture) if f != "args")
        self.assertEqual(got, sorted([self.img, "SHA256SUMS", "latest.json"]))
        c = subprocess.run([sys.executable, LATEST, "--check",
                            os.path.join(self.capture, "latest.json"), "--dir", self.capture],
                           capture_output=True, text=True)
        self.assertEqual(c.returncode, 0, c.stdout + c.stderr)
        with open(os.path.join(self.capture, "latest.json")) as fh:
            doc = json.load(fh)
        self.assertFalse(doc["prerelease"])
        self.assertEqual(doc["tag"], "v" + self.version)
        self.assertEqual(doc["repo"], GH_REPO)
        self.assertEqual([a["name"] for a in doc["assets"]], [self.img])
        # the uploaded SHA256SUMS covers latest.json, once, and every file matches
        with open(os.path.join(self.capture, "SHA256SUMS")) as fh:
            lines = fh.read().splitlines()
        self.assertEqual(sum(1 for ln in lines if ln.endswith("  latest.json")), 1)
        s = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=self.capture,
                           capture_output=True, text=True)
        self.assertEqual(s.returncode, 0, s.stdout + s.stderr)

    def test_execute_twice_keeps_one_latest_json_line(self):
        self.assertEqual(self.run_script(execute=True).returncode, 0)
        p = self.run_script(execute=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.dist, "SHA256SUMS")) as fh:
            lines = fh.read().splitlines()
        self.assertEqual(sum(1 for ln in lines if ln.endswith("  latest.json")), 1)

    def test_a_disk_image_in_dist_is_not_listed(self):
        """Only the AppImage is uploaded, so latest.json must not offer a
        disk image that happens to lie in the same folder."""
        dmg = rm.dmg_name(self.version, "arm64")
        with open(os.path.join(self.dist, dmg), "wb") as fh:
            fh.write(b"stand-in disk image\n")
        self._sums([self.img, dmg])
        p = self.run_script()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("latest.json  version %s, %s\n" % (self.version, self.img), p.stdout)

    def test_sabotage_a_wrong_sum_stops_it(self):
        with open(os.path.join(self.dist, "SHA256SUMS"), "w") as fh:
            fh.write("%s  %s\n" % ("0" * 64, self.img))
        p = self.run_script(execute=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.capture, "args")))
        self.assertFalse(os.path.exists(os.path.join(self.dist, "latest.json")))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("PUBLISH_RELEASE_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
