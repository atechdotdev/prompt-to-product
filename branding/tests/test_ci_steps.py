#!/usr/bin/env python3
"""ci.yml runs the design lint ratchet and the round's tests that need no FreeCAD.

CONTRIBUTING.md makes "a count may go down, never up" a rule; only CI can
hold it. Each module named here was measured passing on a clean archive of
the repository with only what its CI job installs (see the step comments
in ci.yml). The test reads ci.yml as text (stdlib only), so it also runs
where PyYAML is not installed.

    python3 branding/tests/test_ci_steps.py   -> CI_STEPS_TESTS_OK
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
CI = os.path.join(REPO, ".github", "workflows", "ci.yml")
TESTS = os.path.join(REPO, "addon", "AcadAgent", "tests")

#: no Qt and no numpy: they run before PySide6 is installed
PURE = ("test_style_lint_r1552", "test_contrast_roles_r1554", "test_style_prompt_r1404",
        "test_style_robust_r1402", "test_knowledge_r1535", "test_mesh_refs_r1531",
        "test_ui_shots_frame_r1544", "test_drawing_r1520", "test_extras_r1530")
#: offscreen Qt (PySide6-Essentials 6.8.3 and numpy)
QT = ("test_style_core_r1401", "test_style_persist_r1406", "test_style_ui_r1407",
      "test_look_gate_r1408", "test_entry_kinds_r1410", "test_style_wiring_r1411",
      "test_dark_text_r1540", "test_fit_screen_r1541", "test_settings_layout_r1542",
      "test_ui_slots_r1543", "test_components_r1551", "test_fonts_r1553",
      "test_sidebar_head_r1560", "test_home_slots_r1561", "test_viewbar_groups_r1562",
      "test_engine_notice_r1570", "test_wording_r1571", "test_small_fixes_r1572",
      "test_module_pills_r1575", "test_command_palette_r1580", "test_ui_numbers_r1590",
      "test_slots_wired_r1591", "test_ui6_fixes_r1592")
BRANDING = ("test_publish_release.py", "test_no_leftovers.py",
            "test_third_party_fonts_r1553.py", "test_apprun_hostlibs.py",
            "test_apprun_window.py")


def _read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def steps(text, job):
    """[(name, body)] of one job's steps, from the text of ci.yml."""
    m = re.search(r"(?m)^  %s:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)" % re.escape(job), text, re.S)
    if not m:
        return []
    out = []
    for chunk in re.split(r"(?m)^      - ", m.group(1))[1:]:
        name = re.match(r"name: (.*)", chunk)
        out.append((name.group(1).strip() if name else "", chunk))
    return out


def problems(text):
    bad = []
    job = steps(text, "addon-pure-tests")
    names = [n for n, _b in job]
    try:
        qt_install = names.index("Install PySide6 for the Qt tests")
    except ValueError:
        return ["addon-pure-tests has no PySide6 install step"]
    for mod in PURE:
        at = [i for i, (_n, b) in enumerate(job) if re.search(r"\b%s\b" % mod, b)]
        if not at:
            bad.append("%s is not run" % mod)
        elif min(at) > qt_install:
            bad.append("%s runs only after PySide6 is installed" % mod)
    for mod in QT:
        at = [i for i, (_n, b) in enumerate(job) if re.search(r"\b%s\b" % mod, b)]
        if not at:
            bad.append("%s is not run" % mod)
        elif any(i < qt_install for i in at):
            bad.append("%s runs before PySide6 is installed" % mod)
        elif not any("QT_QPA_PLATFORM: offscreen" in job[i][1] for i in at):
            bad.append("%s runs without the offscreen platform" % mod)
    pkg = "\n".join(b for _n, b in steps(text, "packaging"))
    for t in BRANDING:
        if "branding/tests/%s" % t not in pkg:
            bad.append("packaging does not run %s" % t)
    return bad


class CiSteps(unittest.TestCase):

    def test_every_module_is_run_in_the_fitting_step(self):
        self.assertEqual(problems(_read(CI)), [])

    def test_every_named_module_exists(self):
        for mod in PURE + QT:
            self.assertTrue(os.path.isfile(os.path.join(TESTS, mod + ".py")), mod)
        for t in BRANDING:
            self.assertTrue(os.path.isfile(os.path.join(HERE, t)), t)

    def test_none_needs_freecadcmd_in_its_own_code(self):
        """A module that starts freecadcmd itself would only skip in CI;
        the two that have such a class skip it cleanly (FC is None)."""
        for mod in PURE + QT:
            text = _read(os.path.join(TESTS, mod + ".py"))
            if mod in ("test_drawing_r1520", "test_extras_r1530"):
                continue
            self.assertNotRegex(text, r"freecadcmd|ATECH_FREECADCMD", mod)

    def test_sabotage_the_lint_dropped_is_seen(self):
        text = _read(CI)
        cut = text.replace("test_style_lint_r1552 ", "", 1)
        self.assertNotEqual(cut, text)
        self.assertIn("test_style_lint_r1552 is not run", problems(cut))

    def test_sabotage_a_qt_module_in_the_pure_step_is_seen(self):
        text = _read(CI)
        cut = text.replace("test_ui_shots_frame_r1544 ", "test_ui_shots_frame_r1544 test_fonts_r1553 ", 1)
        self.assertNotEqual(cut, text)
        self.assertIn("test_fonts_r1553 runs before PySide6 is installed", problems(cut))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("CI_STEPS_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
