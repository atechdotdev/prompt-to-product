#!/usr/bin/env python3
"""R1455: latest.json lists every release file with its MEASURED size and sha256.

Stand-in release files (small byte strings named like the three binaries, plus
a .zsync and .notary markers) in a temp dir. The expected sizes and hashes are
computed here from the bytes, never copied from SHA256SUMS or latest.json.
The sabotage cases change a file after SHA256SUMS was written, edit a hash, or
name a file for another version, and the script must refuse each one.

    python3 branding/tests/test_latest_json.py   -> LATEST_JSON_TESTS_OK
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BRANDING = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(BRANDING)
SCRIPT = os.path.join(BRANDING, "latest_json.py")
sys.path.insert(0, BRANDING)

import latest_json as lj  # noqa: E402
import release_meta as rm  # noqa: E402

V = "0.1.4"
BYTES = {
    rm.dmg_name(V, "arm64"): b"stand-in disk image for Apple silicon\n",
    rm.dmg_name(V, "x86_64"): b"stand-in disk image for an Intel Mac, a bit longer\n",
    rm.out_name(V): b"stand-in AppImage for Linux x86_64\n" * 3,
    rm.out_name(V) + ".zsync": b"zsync stand-in\n",
}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _release(d, version=V, notary=None, sums=True, extra=None):
    """Write stand-in release files into d; returns {name: bytes}."""
    files = {n.replace(V, version): b for n, b in BYTES.items()}
    files.update(extra or {})
    for n, b in files.items():
        with open(os.path.join(d, n), "wb") as fh:
            fh.write(b)
    for n, word in (notary or {}).items():
        with open(os.path.join(d, n.replace(V, version) + ".notary"), "w") as fh:
            fh.write(word + "\n")
    if sums:
        with open(os.path.join(d, "SHA256SUMS"), "w") as fh:
            for n in sorted(files):
                fh.write("%s  %s\n" % (_sha(files[n]), n))
    return files


def _cli(*args):
    return subprocess.run([sys.executable, SCRIPT] + list(args),
                          capture_output=True, text=True)


class Classify(unittest.TestCase):
    def test_names(self):
        self.assertEqual(lj.classify("Prompt2Product-0.1.4-macOS-arm64.dmg"),
                         ("macos", "arm64", "dmg", "0.1.4"))
        self.assertEqual(lj.classify("Prompt2Product-0.1.4-macOS-x86_64.dmg"),
                         ("macos", "x86_64", "dmg", "0.1.4"))
        self.assertEqual(lj.classify("Prompt2Product-0.1.4-x86_64.AppImage"),
                         ("linux", "x86_64", "appimage", "0.1.4"))
        self.assertEqual(lj.classify("Prompt2Product-1.0.0-rc1-macOS-arm64.dmg"),
                         ("macos", "arm64", "dmg", "1.0.0-rc1"))
        for other in ("Prompt2Product-0.1.4-x86_64.AppImage.zsync", "SHA256SUMS",
                      "Prompt2Product-0.1.4-macOS-arm64.dmg.notary", "latest.json",
                      "Prompt2Product-0.1.4-macOS-ppc.dmg", "notes.md"):
            self.assertIsNone(lj.classify(other), other)

    def test_patterns_follow_release_meta(self):
        # The names the builds really write (release_meta) must classify.
        for arch in ("arm64", "x86_64"):
            self.assertIsNotNone(lj.classify(rm.dmg_name("2.3.4", arch)))
        self.assertIsNotNone(lj.classify(rm.out_name("2.3.4")))

    def test_read_sums_binary_form(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "SHA256SUMS")
            with open(p, "w") as fh:
                fh.write("%s  a.dmg\n%s *b.AppImage\n\n" % ("A" * 64, "b" * 64))
            self.assertEqual(lj.read_sums(p), {"a.dmg": "a" * 64, "b.AppImage": "b" * 64})
            with open(p, "w") as fh:
                fh.write("not a sum line\n")
            with self.assertRaises(ValueError):
                lj.read_sums(p)

    def test_repo_constant(self):
        self.assertEqual(lj.REPO, "atechdotdev/prompt-to-product")


class Build(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.d = self._td.name

    def tearDown(self):
        self._td.cleanup()

    # 1. measured values, fixed order, valid
    def test_written_object_is_valid_and_measured(self):
        files = _release(self.d, notary={rm.dmg_name(V, "arm64"): "accepted",
                                         rm.dmg_name(V, "x86_64"): "skipped"})
        doc = lj.build(self.d, version=V, date="2026-12-05",
                       sums=os.path.join(self.d, "SHA256SUMS"))
        self.assertEqual(lj.validate(doc), [])
        self.assertEqual(doc["schema"], 1)
        self.assertEqual(doc["product"], "Prompt2Product")
        self.assertEqual(doc["tag"], "v0.1.4")
        self.assertEqual(doc["date"], "2026-12-05")
        self.assertIs(doc["prerelease"], False)
        self.assertEqual(doc["page_url"],
                         "https://github.com/atechdotdev/prompt-to-product/releases/tag/v0.1.4")
        self.assertEqual(doc["notes_url"],
                         "https://github.com/atechdotdev/prompt-to-product/blob/v0.1.4/CHANGELOG.md")
        self.assertEqual(doc["install"]["unix"],
                         "curl -fsSL https://raw.githubusercontent.com/atechdotdev/"
                         "prompt-to-product/main/install.sh | bash")
        self.assertEqual([(a["os"], a["arch"], a["kind"]) for a in doc["assets"]],
                         [("macos", "arm64", "dmg"), ("macos", "x86_64", "dmg"),
                          ("linux", "x86_64", "appimage")])
        for a in doc["assets"]:
            path = os.path.join(self.d, a["name"])
            self.assertEqual(a["size"], os.path.getsize(path))
            self.assertEqual(a["sha256"], _sha(files[a["name"]]))
            self.assertEqual(a["url"], "https://github.com/atechdotdev/prompt-to-product/"
                             "releases/download/v0.1.4/" + a["name"])
            self.assertEqual(a["label"], lj.LABELS[(a["os"], a["arch"])])
        self.assertEqual(lj.check_files(doc, self.d), [])
        # It survives a JSON round trip unchanged.
        self.assertEqual(json.loads(json.dumps(doc)), doc)

    # 2. the .zsync is not an asset; notarized from the marker files
    def test_zsync_and_notary(self):
        _release(self.d, notary={rm.dmg_name(V, "arm64"): "accepted",
                                 rm.dmg_name(V, "x86_64"): "skipped"})
        doc = lj.build(self.d, version=V, date="2026-12-05")
        names = [a["name"] for a in doc["assets"]]
        self.assertNotIn(rm.out_name(V) + ".zsync", names)
        self.assertEqual(len(names), 3)
        by = {(a["os"], a["arch"]): a for a in doc["assets"]}
        self.assertIs(by[("macos", "arm64")]["notarized"], True)
        self.assertIs(by[("macos", "x86_64")]["notarized"], False)
        self.assertNotIn("notarized", by[("linux", "x86_64")])
        os.remove(os.path.join(self.d, rm.dmg_name(V, "x86_64") + ".notary"))
        doc = lj.build(self.d, version=V, date="2026-12-05")
        self.assertIsNone(doc["assets"][1]["notarized"])
        self.assertIn("notarized", doc["assets"][1])
        with open(os.path.join(self.d, rm.dmg_name(V, "arm64") + ".notary"), "w") as fh:
            fh.write("maybe\n")
        with self.assertRaises(ValueError):
            lj.build(self.d, version=V, date="2026-12-05")

    def test_missing_platform_is_absent(self):
        _release(self.d)
        os.remove(os.path.join(self.d, rm.dmg_name(V, "x86_64")))
        doc = lj.build(self.d, version=V, date="2026-12-05")
        self.assertEqual([a["arch"] for a in doc["assets"]], ["arm64", "x86_64"])
        self.assertEqual([a["os"] for a in doc["assets"]], ["macos", "linux"])
        self.assertEqual(lj.validate(doc), [])

    def test_no_assets_is_an_error(self):
        with open(os.path.join(self.d, "SHA256SUMS"), "w") as fh:
            fh.write("")
        with self.assertRaises(ValueError):
            lj.build(self.d, version=V)

    # 3. sabotage: a file changed after SHA256SUMS was written
    def test_sabotage_byte_appended_after_sums(self):
        _release(self.d)
        victim = rm.dmg_name(V, "x86_64")
        with open(os.path.join(self.d, victim), "ab") as fh:
            fh.write(b"!")
        with self.assertRaises(ValueError) as cm:
            lj.build(self.d, version=V, sums=os.path.join(self.d, "SHA256SUMS"))
        self.assertIn(victim, str(cm.exception))
        self.assertIn("SHA256SUMS", str(cm.exception))

    def test_sabotage_cli_exits_1_naming_the_file(self):
        v = rm.read_version()      # the CLI reads VERSION, like release.yml does
        _release(self.d, version=v)
        out = os.path.join(self.d, "latest.json")
        r = _cli("--dir", self.d, "--sums", os.path.join(self.d, "SHA256SUMS"),
                 "--date", "2026-12-05", "-o", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(out))
        os.remove(out)
        victim = rm.out_name(v)
        with open(os.path.join(self.d, victim), "ab") as fh:
            fh.write(b"!")
        r = _cli("--dir", self.d, "--sums", os.path.join(self.d, "SHA256SUMS"),
                 "--date", "2026-12-05", "-o", out)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(victim, r.stderr)
        self.assertFalse(os.path.exists(out), "nothing is written on a mismatch")
        # Without --sums the DIR/SHA256SUMS next to the files is used.
        r = _cli("--dir", self.d, "--date", "2026-12-05", "-o", out)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_sabotage_edited_sha_fails_check_files(self):
        _release(self.d)
        doc = lj.build(self.d, version=V)
        self.assertEqual(lj.check_files(doc, self.d), [])
        bad = json.loads(json.dumps(doc))
        bad["assets"][2]["sha256"] = "0" * 64
        problems = lj.check_files(bad, self.d)
        self.assertEqual(len(problems), 1)
        self.assertIn(rm.out_name(V), problems[0])
        bad = json.loads(json.dumps(doc))
        bad["assets"][0]["size"] += 1
        self.assertTrue(lj.check_files(bad, self.d))
        os.remove(os.path.join(self.d, rm.dmg_name(V, "arm64")))
        self.assertTrue(lj.check_files(doc, self.d))

    # 4. another version's file; schema 2
    def test_file_of_another_version(self):
        _release(self.d, sums=False, extra={rm.out_name("0.1.3"): b"old\n"})
        with self.assertRaises(ValueError) as cm:
            lj.build(self.d, version=V)
        self.assertIn("is version 0.1.3, expected 0.1.4", str(cm.exception))

    def test_tag_must_match_version(self):
        _release(self.d)
        with self.assertRaises(ValueError):
            lj.build(self.d, version=V, tag="v9.9.9")

    def test_validate_reports_problems(self):
        _release(self.d)
        doc = lj.build(self.d, version=V, date="2026-12-05")

        def broken(fn):
            d = json.loads(json.dumps(doc))
            fn(d)
            return lj.validate(d)

        self.assertTrue(any("schema" in p for p in broken(lambda d: d.update(schema=2))))
        self.assertTrue(broken(lambda d: d.update(product="Other")))
        self.assertTrue(broken(lambda d: d.update(assets=[])))
        self.assertTrue(broken(lambda d: d["assets"].reverse()))
        self.assertTrue(broken(lambda d: d["assets"][0].update(sha256="ABC")))
        self.assertTrue(broken(lambda d: d["assets"][0].update(size=True)))
        self.assertTrue(broken(lambda d: d["assets"][0].update(url="http://elsewhere/x.dmg")))
        self.assertTrue(broken(lambda d: d["assets"][2].update(notarized=True)))
        self.assertTrue(broken(lambda d: d["assets"][0].pop("notarized")))
        self.assertTrue(broken(lambda d: d.update(date="5 Dec 2026")))
        self.assertTrue(broken(lambda d: d["assets"].append(dict(d["assets"][0]))))
        self.assertEqual(lj.validate(None), ["not a JSON object"])
        # Unknown keys are allowed (readers ignore them).
        self.assertEqual(broken(lambda d: d.update(future="x")), [])

    # 5. --check against SHA256SUMS, no binaries needed
    def test_check_against_sums_cli(self):
        v = rm.read_version()
        _release(self.d, version=v)
        out = os.path.join(self.d, "latest.json")
        r = _cli("--dir", self.d, "--sums", os.path.join(self.d, "SHA256SUMS"), "-o", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        sums = os.path.join(self.d, "SHA256SUMS")
        with tempfile.TemporaryDirectory() as only:     # just the two small files
            j = os.path.join(only, "latest.json")
            s = os.path.join(only, "SHA256SUMS")
            for src, dst in ((out, j), (sums, s)):
                with open(src) as a, open(dst, "w") as b:
                    b.write(a.read())
            r = _cli("--check", j, "--against-sums", s)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(j) as fh:
                doc = json.load(fh)
            doc["assets"][1]["sha256"] = "f" * 64
            with open(j, "w") as fh:
                json.dump(doc, fh)
            r = _cli("--check", j, "--against-sums", s)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(rm.dmg_name(v, "x86_64"), r.stderr)
        r = _cli("--check", out, "--dir", self.d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_release_yml_sequence(self):
        """The release job's latest.json step, run as written on stand-in files."""
        v = rm.read_version()
        _release(self.d, version=v, notary={rm.dmg_name(v, "arm64"): "accepted"})
        r = _cli("--dir", self.d, "--sums", os.path.join(self.d, "SHA256SUMS"),
                 "--tag", "v" + v, "--repo", "atechdotdev/prompt-to-product",
                 "--date", "2026-12-05", "-o", os.path.join(self.d, "latest.json"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = _cli("--check", os.path.join(self.d, "latest.json"), "--dir", self.d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.d, "latest.json")) as fh:
            doc = json.load(fh)
        self.assertIs(doc["assets"][0]["notarized"], True)
        self.assertIsNone(doc["assets"][1]["notarized"])

    def test_usage_errors_exit_2(self):
        self.assertEqual(_cli().returncode, 2)
        self.assertEqual(_cli("--dir", self.d).returncode, 2)
        self.assertEqual(_cli("--check", "x.json").returncode, 2)
        self.assertEqual(_cli("--check", "x.json", "--dir", self.d,
                              "--against-sums", "S").returncode, 2)
        self.assertEqual(_cli("--bogus").returncode, 2)


class Workflow(unittest.TestCase):
    """release.yml runs latest_json.py (the steps only run on a tag in CI)."""

    def test_release_yml_names_the_steps(self):
        with open(os.path.join(REPO_ROOT, ".github", "workflows", "release.yml")) as fh:
            y = fh.read()
        self.assertIn("python3 ../branding/latest_json.py --dir . --sums SHA256SUMS", y)
        self.assertIn("python3 ../branding/latest_json.py --check latest.json --dir .", y)
        self.assertIn('echo accepted > "out/$dmg.notary"', y)
        self.assertIn("rm -f ./*.notary", y)
        self.assertIn('RELEASE_FILES=$RELEASE_FILES latest.json', y)
        # The step order: SHA256SUMS, then latest.json, then the draft.
        a = y.index("name: SHA256SUMS (every platform, one file)")
        b = y.index("name: latest.json (what the download page and the app read)")
        c = y.index("name: Draft release")
        self.assertLess(a, b)
        self.assertLess(b, c)
        m1 = y.index("name: Build the macOS app and disk image")
        m2 = y.index("name: Notarization marker (read by latest_json.py)")
        m3 = y.index("name: macos-${{ matrix.arch }}")
        self.assertLess(m1, m2)
        self.assertLess(m2, m3)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("LATEST_JSON_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
