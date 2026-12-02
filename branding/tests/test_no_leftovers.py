#!/usr/bin/env python3
"""No patch or merge leftovers (*.orig, *.rej) in the addon, and none in the app.

Two old copies (build.py.orig, agent_kit/check.py.orig) once shipped in
every image, inside the agent kit the agent reads. Three guards: the addon
folder has none; both build scripts leave them out of the addon tar; and
verify_tree's "no dev files" row looks for them.

    python3 branding/tests/test_no_leftovers.py   -> NO_LEFTOVERS_TESTS_OK
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
ADDON = os.path.join(REPO, "addon", "AcadAgent")
LEFTOVER = (".orig", ".rej")


def _read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def leftovers(top):
    out = []
    for dp, dns, fns in os.walk(top):
        dns[:] = [d for d in dns if d not in ("__pycache__", ".git")]
        out += [os.path.relpath(os.path.join(dp, f), top) for f in fns if f.endswith(LEFTOVER)]
    return sorted(out)


def tar_excludes(script_text):
    m = re.search(r'tar -C "\$REPO/addon" (.*?) -cf - AcadAgent', script_text, re.S)
    return re.findall(r"--exclude='?([^ '\\\n]+)'?", m.group(1)) if m else None


class NoLeftovers(unittest.TestCase):

    def test_the_addon_has_none(self):
        self.assertEqual(leftovers(ADDON), [])

    def test_sabotage_one_is_found(self):
        import tempfile
        d = tempfile.mkdtemp(prefix="atech-leftovers-")
        try:
            os.makedirs(os.path.join(d, "acadagent", "agent_kit"))
            open(os.path.join(d, "acadagent", "agent_kit", "check.py.orig"), "w").close()
            self.assertEqual(leftovers(d), [os.path.join("acadagent", "agent_kit",
                                                         "check.py.orig")])
        finally:
            import shutil
            shutil.rmtree(d, True)

    def test_both_builds_leave_them_out(self):
        for script in ("build_appimage.sh", "build_macos.sh"):
            ex = tar_excludes(_read(os.path.join(REPO, "branding", script)))
            self.assertIsNotNone(ex, script)
            for pat in ("*.orig", "*.rej"):
                self.assertIn(pat, ex, script)

    def test_verify_tree_looks_for_them(self):
        text = _read(os.path.join(REPO, "branding", "verify_tree.py"))
        block = text[text.index("# ------------------------------------------------ what must NOT ship"):
                     text.index('key="dev-files")')]
        self.assertIn('f.endswith((".orig", ".rej"))', block)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("NO_LEFTOVERS_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
