"""R1592: unit checks for the UI-6 (R1590) review fixes that the grab
matrix alone measured. Offscreen, no FreeCAD.

    Picker     a long project name is cut with "…" to the room the
               project picker has; text() and a short name stay whole;
               the picker never asks for more than MAX_HINT_PX.
    Words      the file manager is named for the platform; the first-run
               guide's button is "Start" (the Make it name is the product
               window's only); a failed build card names no file.
    Status     the chat's status words sit on {panel}, where accent, ok
               and fail measure at least 4.5:1 in both modes; on {hover}
               (the old background) one of them does not (sabotage).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_ui6_fixes_r1592 -v
"""
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import test_contrast_roles_r1554 as cr  # noqa: E402
import test_style_lint_r1552 as lint  # noqa: E402

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

LONG = "A very long project name that goes on and on and on forever"
SHEET = "QToolButton#ProjectPicker { padding: 0 14px; border: 1px solid grey; }"


class TestPickerElides(unittest.TestCase):

    def picker(self, text):
        from acadagent import navbar
        p = navbar.ProjectPicker()
        self.addCleanup(p.deleteLater)
        p.setStyleSheet(SHEET)
        p.setText(text)
        p.show()
        APP.processEvents()
        return p

    def test_a_long_name_is_cut_to_the_room(self):
        p = self.picker(LONG)
        for w in (120, 200, 300):
            p.resize(w, 32)
            APP.processEvents()
            shown = p.shown_text()
            self.assertTrue(shown.endswith("…"), (w, shown))
            self.assertLess(len(shown), len(LONG))
            self.assertLessEqual(p.fontMetrics().horizontalAdvance(shown), w)
            p.grab()                        # the elided paint path runs
        self.assertEqual(p.text(), LONG, "the whole name stays the text")

    def test_the_name_grows_back_with_room(self):
        p = self.picker(LONG)
        p.resize(150, 32)
        APP.processEvents()
        narrow = p.shown_text()
        p.resize(800, 32)
        APP.processEvents()
        self.assertEqual(p.shown_text(), LONG)
        self.assertNotEqual(narrow, LONG)

    def test_a_short_name_is_whole(self):
        p = self.picker("Box")
        p.resize(200, 32)
        APP.processEvents()
        self.assertEqual(p.shown_text(), "Box")

    def test_the_hint_is_capped(self):
        p = self.picker(LONG)
        self.assertLessEqual(p.sizeHint().width(), p.MAX_HINT_PX)
        self.assertGreater(p.whole_name_width(), p.MAX_HINT_PX)
        # sabotage: without the cap the hint is the whole name's width
        with mock.patch.object(type(p), "MAX_HINT_PX", 10 ** 6):
            self.assertGreater(p.sizeHint().width(), 240)


class TestWords(unittest.TestCase):

    def test_file_manager_names(self):
        from acadagent import navbar
        self.assertEqual(navbar.file_manager("darwin"), "Finder")
        self.assertEqual(navbar.file_manager("win32"), "Explorer")
        self.assertEqual(navbar.file_manager("linux"), "Files")

    def test_share_folder_tip_follows_the_platform(self):
        from acadagent import share
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(share._file_manager(), "Files")
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertEqual(share._file_manager(), "Finder")

    def test_the_guide_button_is_start(self):
        from acadagent import onboarding
        with mock.patch.object(onboarding, "mark_seen", return_value=True):
            d = onboarding.GuideDialog(0, on_start=lambda t: None)
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.btn_go.text(), "Start")
        self.assertNotIn("Make it", d.btn_go.toolTip())

    def test_the_failed_card_names_no_file(self):
        from acadagent import panel
        err = ('Traceback (most recent call last):\n'
               '  File "/x/usr/Mod/AcadAgent/runner.py", line 3, in run\n'
               '  File "/ws/model.py", line 7, in <module>\n'
               "NameError: name 'a' is not defined")
        card = panel._card_error(err)
        self.assertTrue(card.startswith("Line 7 of the script"), card)
        self.assertNotIn("model.py", card)


class TestDetailsAlwaysThere(unittest.TestCase):
    """The start-card notices say "Press Details to see why.": the Details
    button must exist even when the exception has no message."""

    def notice(self, exc):
        from acadagent import shell
        seen = []

        class P(object):
            def show_notice(self, title, body, detail=None, **kw):
                seen.append(detail)
        with mock.patch.object(shell, "chat_panel", lambda: P()), \
                mock.patch.object(shell, "_S", None):
            shell._notify("Could not open the project",
                          "Press Details to see why.", exc)
        return seen[0]

    def test_an_empty_message_still_has_a_detail(self):
        self.assertEqual(self.notice(RuntimeError()), "RuntimeError")
        self.assertEqual(self.notice(ValueError("bad file")), "bad file")

    def test_no_exception_no_detail(self):
        self.assertIsNone(self.notice(None))


class TestStatusWords(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tables = cr.tables(lint.style_facts())
        from acadagent import panel
        cls.qss = panel.PANEL_QSS

    def background(self):
        m = re.search(r"#StatusRun, #StatusOk, #StatusFail, #StatusIdle\s*\{\{(.*?)\}\}",
                      self.qss, re.S)
        self.assertIsNotNone(m, "the shared status rule")
        b = re.search(r"background:\s*\{(\w+)\}", m.group(1))
        self.assertIsNotNone(b, "the status words name their background")
        for kind in ("Run", "Ok", "Fail", "Idle"):
            rule = re.search(r"^#Status%s\s*\{\{(.*?)\}\}" % kind, self.qss, re.S | re.M)
            self.assertNotIn("background", rule.group(1),
                             "#Status%s keeps the shared background" % kind)
        return b.group(1)

    def worst(self, surface):
        out = []
        for mode, t in self.tables.items():
            for tok in ("accent", "ok", "fail", "text_2"):
                out.append((cr.ratio(t[tok], t[surface]), mode, tok))
        return min(out)

    def test_status_words_are_readable(self):
        surface = self.background()
        self.assertEqual(surface, "panel")
        r, mode, tok = self.worst(surface)
        self.assertGreaterEqual(r, cr.AA, (mode, tok, r))

    def test_sabotage_the_old_hover_background_is_not(self):
        r, _mode, _tok = self.worst("hover")
        self.assertLess(r, cr.AA)


if __name__ == "__main__":
    unittest.main()
