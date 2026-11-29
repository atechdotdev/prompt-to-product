"""R1580: the command palette (Ctrl+K, UI spec I), headless.

Checked: every TOOL_COMMANDS and EXPORT_COMMANDS key is a row exactly once
(sabotage: rows built from a TOOL_COMMANDS copy with one key removed fail
that check); the ranking (prefix, word start, substring, letters in order;
ties keep the table order); Enter runs the top row through
shell.run_command_action with its key, Up/Down move, Esc closes; a row that
raises is logged and the palette still closes; the gear menu's entries and
the menu.settings / palette slot actions are rows, a label never twice;
Ctrl+K is in SHORTCUTS, no two SHORTCUTS share a key, and Ctrl+K opens the
palette on an installed shell; the window fits a 1280x680 screen.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      ../../../dist/build/squashfs-root/usr/bin/python \\
      -m unittest test_command_palette_r1580 -v
"""
import os
import sys
import tempfile
import types
import unittest

_TMP = tempfile.mkdtemp(prefix="atech-r1580-")
os.environ["HOME"] = os.path.join(_TMP, "home")
os.makedirs(os.environ["HOME"], exist_ok=True)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _shell_fakes as F  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

from test_shell_lifecycle import ShellCase  # noqa: E402

from acadagent import command_palette as cp  # noqa: E402
from acadagent import ui_slots  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def missing_commands(rows, shell):
    """The TOOL_COMMANDS / EXPORT_COMMANDS keys that are not exactly one
    row: {key: count}."""
    want = [k for _c, _l, _t, k in shell.TOOL_COMMANDS + shell.EXPORT_COMMANDS]
    got = [e.cmd for e in rows if e.cmd is not None]
    return {k: got.count(k) for k in want if got.count(k) != 1}


class Case(ShellCase):
    def setUp(self):
        super().setUp()
        self.shell._TOOLS.clear()
        self.shell.register_builtin_tools()
        self.ran = []
        self._real_run = self.shell.run_command_action
        self.shell.run_command_action = lambda key: self.ran.append(key)
        for slot, key in (("menu.settings", "t1580"), ("palette", "t1580"),
                          ("palette", "t1580b")):
            self.addCleanup(ui_slots.unregister, slot, key)

    def tearDown(self):
        self.shell.run_command_action = self._real_run
        d = cp._DIALOG.pop("dlg", None)
        try:
            if d is not None:
                d.close()
                d.deleteLater()
        except RuntimeError:
            pass
        self.shell._TOOLS.clear()
        self.shell.register_builtin_tools()
        super().tearDown()

    def labels(self, rows=None):
        return [e.label for e in (cp.entries() if rows is None else rows)]


class TestEntries(Case):

    def test_every_command_exactly_once(self):
        rows = cp.entries()
        self.assertEqual(missing_commands(rows, self.shell), {})
        n = len(self.shell.TOOL_COMMANDS) + len(self.shell.EXPORT_COMMANDS)
        self.assertGreaterEqual(len(rows), n)
        print("\n  [R1580] %d rows: %s" % (len(rows), ", ".join(
            "%s %d" % (s, sum(1 for e in rows if e.section == s))
            for s in cp.SECTIONS)))

    def test_sabotage_a_command_left_out_is_found(self):
        s = self.shell
        fake = types.SimpleNamespace(
            TOOL_COMMANDS=s.TOOL_COMMANDS[1:], EXPORT_COMMANDS=s.EXPORT_COMMANDS,
            SHORTCUTS=s.SHORTCUTS, key_text=s.key_text,
            run_command_action=s.run_command_action,
            _shortcut_fn=s._shortcut_fn, settings_entries=s.settings_entries,
            _TOOLS={}, click_tool=s.click_tool, run_tool=s.run_tool)
        rows = cp.entries(shell=fake)
        gone = s.TOOL_COMMANDS[0][3]
        self.assertEqual(missing_commands(rows, s), {gone: 0})

    def test_sections_in_order_and_no_label_twice(self):
        rows = cp.entries()
        order = [cp.SECTIONS.index(e.section) for e in rows]
        self.assertEqual(order, sorted(order))
        low = [e.label.lower() for e in rows]
        self.assertEqual(len(low), len(set(low)), "a label twice")
        self.assertTrue(all(not e.label.endswith("…") for e in rows))
        self.assertNotIn("Find a command", self.labels(rows))

    def test_shortcut_keys_are_shown(self):
        rows = {e.label: e for e in cp.entries()}
        self.assertEqual(rows["Measure"].key, self.shell.key_text("M"))
        self.assertEqual(rows["Chat"].key, self.shell.key_text("Ctrl+1"))
        self.assertEqual(rows["Chat"].section, "Go to")

    def test_gear_menu_and_slot_actions(self):
        got = []
        ui_slots.register_action("menu.settings", "t1580",
                                 "Set up Prompt2Product…", got.append)
        ui_slots.register_action("palette", "t1580",
                                 "Set up Prompt2Product…", got.append)
        ui_slots.register_action("palette", "t1580b", "Choose a style…",
                                 got.append)
        rows = cp.entries()
        sec = {e.label: e.section for e in rows}
        for label in ("Settings", "Appearance and navigation",
                      "Keyboard shortcuts", "Getting started", "Open terminal",
                      "Credits and open-source licences"):
            self.assertEqual(sec.get(label), "Settings", label)
        self.assertEqual(sec["Set up Prompt2Product"], "Settings")
        self.assertEqual(sec["Choose a style"], "More")
        self.assertEqual(self.labels(rows).count("Set up Prompt2Product"), 1)
        # menu.settings callbacks get the main window; palette ones the dialog
        dlg = cp.open_palette(None, rows=rows)
        [e for e in rows if e.label == "Choose a style"][0].run()
        self.assertIs(got[-1], dlg)
        [e for e in rows if e.label == "Set up Prompt2Product"][0].run()
        self.assertIs(got[-1], self.shell._mw_or_none())


class TestRank(unittest.TestCase):
    ROWS = [cp.Entry("Measure", "Tools", "", None, "measure"),
            cp.Entry("Section view", "Tools", "", None, "section"),
            cp.Entry("Export for print", "Export and share", "", None, "export"),
            cp.Entry("Bill of materials", "Export and share", "", None, "bom"),
            cp.Entry("Show every part again", "Go to", "", None)]

    def test_scores(self):
        self.assertEqual(cp.score("meas", "Measure"), 4)
        self.assertEqual(cp.score("view", "Section view"), 3)
        self.assertEqual(cp.score("xpo", "Export for print"), 2)
        self.assertEqual(cp.score("bom", "Bill of materials"), 1)
        self.assertEqual(cp.score("zz", "Measure"), 0)

    def test_order_and_ties(self):
        self.assertEqual([e.label for e in cp.rank("", self.ROWS)],
                         [e.label for e in self.ROWS])
        # 4 a prefix, 3 a word start, then the substrings in table order
        self.assertEqual([e.label for e in cp.rank("e", self.ROWS)],
                         ["Export for print", "Show every part again",
                          "Measure", "Section view", "Bill of materials"])
        self.assertEqual(cp.rank("qqq", self.ROWS), [])


class TestRankReal(Case):

    def test_meas_and_xpo(self):
        self.assertEqual(cp.rank("meas")[0].label, "Measure")
        top = cp.rank("xpo")[0]
        self.assertEqual(top.section, "Export and share", top)
        self.assertIn("Export", top.label)


class TestDialog(Case):

    def test_names_and_enter_runs_the_top_row(self):
        dlg = cp.open_palette(None)
        self.assertEqual(dlg.objectName(), "CommandPalette")
        self.assertIs(dlg.findChild(QtWidgets.QLineEdit, "PaletteInput"), dlg.input)
        self.assertIs(dlg.findChild(QtWidgets.QListView, "PaletteList"), dlg.list)
        self.assertEqual(dlg.input.placeholderText(), "Type a command…")
        foot = dlg.findChild(QtWidgets.QLabel, "PaletteFooter")
        self.assertEqual(foot.property("textRole"), "caption")
        dlg.input.setText("meas")
        self.assertEqual(dlg.current().label, "Measure")
        QtTest.QTest.keyClick(dlg.input, QtCore.Qt.Key_Return)
        self.assertEqual(self.ran, ["measure"])
        self.assertFalse(dlg.isVisible(), "Enter closes the palette")

    def test_up_down_and_escape(self):
        dlg = cp.open_palette(None)
        dlg.input.setText("e")
        first = dlg.current()
        QtTest.QTest.keyClick(dlg.input, QtCore.Qt.Key_Down)
        self.assertIsNot(dlg.current(), first)
        QtTest.QTest.keyClick(dlg.input, QtCore.Qt.Key_Up)
        self.assertIs(dlg.current(), first)
        QtTest.QTest.keyClick(dlg.input, QtCore.Qt.Key_Escape)
        self.assertFalse(dlg.isVisible())
        self.assertEqual(self.ran, [])

    def test_a_row_that_raises_closes_quietly(self):
        def boom():
            raise RuntimeError("broken tool")
        dlg = cp.open_palette(None, rows=[cp.Entry("Broken", "Tools", "", boom)])
        self.assertIsNone(dlg.run_current())
        self.assertFalse(dlg.isVisible())

    def test_fits_a_1280x680_screen(self):
        dlg = cp.open_palette(None)
        avail = QtCore.QRect(0, 0, 1280, 680)
        dlg.place(avail=avail)
        self.assertLessEqual(dlg.width(), 1280)
        self.assertLessEqual(dlg.height(), 680 - 2 * 40)
        self.assertLessEqual(dlg.height(), cp.MAX_HEIGHT)
        tiny = QtCore.QRect(0, 0, 500, 300)
        dlg.place(avail=tiny)
        self.assertLessEqual(dlg.width(), 500)
        self.assertLessEqual(dlg.height(), 300)


class TestShortcut(Case):

    def test_ctrl_k_row_and_unique_keys(self):
        rows = {sid: key for sid, key, _t, _s in self.shell.SHORTCUTS}
        self.assertEqual(rows.get("palette"), "Ctrl+K")
        seqs = [QtGui.QKeySequence(k) for _i, k, _t, _s in self.shell.SHORTCUTS]
        for i, a in enumerate(seqs):
            for b in seqs[i + 1:]:
                self.assertNotEqual(a, b, a.toString())

    def test_ctrl_k_opens_the_palette(self):
        s = self.shell
        s.install()
        F.pump(20)
        sc = s._S["shortcuts"]["palette"]
        self.assertEqual(sc.key(), QtGui.QKeySequence("Ctrl+K"))
        sc.activated.emit()
        F.pump(10)
        dlg = cp._DIALOG.get("dlg")
        self.assertIsNotNone(dlg)
        self.assertEqual(dlg.objectName(), "CommandPalette")
        self.assertTrue(dlg.isVisible())


if __name__ == "__main__":
    unittest.main()
