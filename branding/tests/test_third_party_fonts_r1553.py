#!/usr/bin/env python3
"""R1553: the bundled fonts' licences reach the image and the credits.

The licence texts in branding/third_party/ (copied into the doc folder by
both build scripts) must be byte-identical to the ones next to the fonts,
NOTICE.third_party and CREDITS.md must name both fonts and their licence,
the build scripts must install both files and verify_tree must ask for
them and for every font file.

    python3 branding/tests/test_third_party_fonts_r1553.py   -> THIRD_PARTY_FONTS_TESTS_OK
"""
import hashlib
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
TP = os.path.join(REPO, "branding", "third_party")
FONTS = os.path.join(REPO, "addon", "AcadAgent", "acadagent", "fonts")
PAIRS = (("LICENSE.Inter", "OFL-Inter.txt"), ("LICENSE.GeistMono", "OFL-GeistMono.txt"))


def _read(p, mode="r"):
    with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
        return fh.read()


def _sha(p):
    return hashlib.sha256(_read(p, "rb")).hexdigest()


def notice_blocks(text):
    """{block title: block text} of NOTICE.third_party (blank-line split)."""
    out = {}
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip("\n").split("\n")
        if lines and lines[0] and not lines[0].startswith(" "):
            out[lines[0].strip()] = block
    return out


def font_problems(notice, credits):
    bad = []
    blocks = notice_blocks(notice)
    for name, lic in (("Inter", "LICENSE.Inter"), ("Geist Mono", "LICENSE.GeistMono")):
        b = blocks.get(name)
        if b is None:
            bad.append("NOTICE has no %s block" % name)
        else:
            if "Open Font License" not in b:
                bad.append("NOTICE %s: no Open Font License" % name)
            if lic not in b:
                bad.append("NOTICE %s: no %s" % (name, lic))
        rows = [ln for ln in credits.split("\n") if ln.startswith("| **%s**" % name)]
        if len(rows) != 1:
            bad.append("CREDITS: %d rows for %s" % (len(rows), name))
        elif "Open Font License" not in rows[0] or lic not in rows[0]:
            bad.append("CREDITS %s row lacks the licence" % name)
    if "no brand fonts are bundled" in credits:
        bad.append("CREDITS still says no brand fonts are bundled")
    return bad


class ThirdPartyFonts(unittest.TestCase):

    def test_licence_texts_are_byte_identical(self):
        for tp, local in PAIRS:
            self.assertEqual(_sha(os.path.join(TP, tp)), _sha(os.path.join(FONTS, local)), tp)
            self.assertIn("SIL OPEN FONT LICENSE Version 1.1", _read(os.path.join(TP, tp)))

    def test_notice_and_credits_name_both_fonts(self):
        notice = _read(os.path.join(TP, "NOTICE.third_party"))
        credits = _read(os.path.join(REPO, "CREDITS.md"))
        self.assertEqual(font_problems(notice, credits), [])

    def test_sabotage_a_missing_block_is_seen(self):
        notice = _read(os.path.join(TP, "NOTICE.third_party"))
        credits = _read(os.path.join(REPO, "CREDITS.md"))
        cut = re.sub(r"\nGeist Mono\n(?:  .*\n)+", "\n", notice)
        self.assertNotEqual(cut, notice)
        self.assertIn("NOTICE has no Geist Mono block", font_problems(cut, credits))
        cut = "\n".join(ln for ln in credits.split("\n") if not ln.startswith("| **Inter**"))
        self.assertIn("CREDITS: 0 rows for Inter", font_problems(notice, cut))

    def test_build_scripts_install_both_licences(self):
        for script in ("build_appimage.sh", "build_macos.sh"):
            text = _read(os.path.join(REPO, "branding", script))
            line = [ln for ln in text.replace("\\\n", " ").split("\n")
                    if "LICENSE.Lucide" in ln and "install" in ln]
            self.assertEqual(len(line), 1, script)
            for tp, _ in PAIRS:
                self.assertIn('"$HERE/third_party/%s"' % tp, line[0], script)

    def test_verify_tree_asks_for_them(self):
        text = _read(os.path.join(REPO, "branding", "verify_tree.py"))
        for tp, _ in PAIRS:
            self.assertIn('"third_party/%s"' % tp, text)
        self.assertIn('os.path.join(home, "Mod", "AcadAgent", "acadagent", "fonts"', text)
        self.assertIn("SOURCES.json", text)
        self.assertNotIn("acadagent." + "theme", text)    # theme.py is deleted (R1550)

    def test_the_addon_tar_carries_the_fonts(self):
        """No new copy step: the build's addon tar excludes only tests,
        caches and .pyc (build_appimage.sh section 3)."""
        text = _read(os.path.join(REPO, "branding", "build_appimage.sh"))
        m = re.search(r"tar -C \"\$REPO/addon\" (.*?) -cf - AcadAgent", text, re.S)
        self.assertIsNotNone(m)
        excl = re.findall(r"--exclude=('?)([^ '\\\n]+)\1", m.group(1))
        pats = [p for _q, p in excl]
        import fnmatch
        for fn in os.listdir(FONTS):
            for p in pats:
                self.assertFalse(fnmatch.fnmatch(fn, p) or p == "fonts", (fn, p))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("THIRD_PARTY_FONTS_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
