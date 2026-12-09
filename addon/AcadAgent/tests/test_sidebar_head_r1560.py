"""R1560: the sidebar head in three rows, and a build-mode switch that is
readable at every width (SPEC-ui F.1, F.5), headless.

    row 1  brand: (macOS: mark, wordmark, FreeCAD logo) ... All projects, hub
    row 2  the project picker, the build mode ("HardwareSwitch"), Settings
    row 3  Chat | Modules, and Parts

The page stack starts at most 136 px down in a 380 x 720 sidebar, on both
chrome layouts (ATECH_SIDEBAR_CHROME=0 Linux, =1 macOS). The build mode
shows its name AND its own icon at 300 px, and a choice in the sidebar
updates Home's copy of the switch.

Each block has a sabotage test: the fix broken on purpose, the check seen
to fail.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_sidebar_head_r1560 -v
"""
import os
import unittest
from unittest import mock

import _shell_fakes as F
from PySide6 import QtWidgets

from test_shell_lifecycle import ShellCase

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
STACK_TOP_MAX = 136


class Case(ShellCase):
    def setUp(self):
        super().setUp()
        from acadagent import hw_mode
        self.hw = hw_mode
        self._env = {k: os.environ.get(k) for k in
                     ("ATECH_SIDEBAR_CHROME", hw_mode.ENV)}
        os.environ.pop(hw_mode.ENV, None)

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def body(self, chrome):
        os.environ["ATECH_SIDEBAR_CHROME"] = chrome
        self.shell.install()
        F.pump(30)
        body = self.shell._S["body"]
        dock = self.shell._S["dock"]
        dock.setMinimumWidth(380)
        dock.setMaximumWidth(380)
        self.mw.resize(1280, 720)
        F.pump(40)
        return body

    @staticmethod
    def rows(body):
        """The head's rows that show: (widget or layout) items with at
        least one visible widget."""
        hv = body.head.layout()
        out = []
        for i in range(hv.count()):
            it = hv.itemAt(i)
            if it.widget() is not None:
                if it.widget().isVisibleTo(body):
                    out.append(it.widget())
                continue
            lay = it.layout()
            if lay is None:
                continue
            ws = [lay.itemAt(j).widget() for j in range(lay.count())]
            if any(w is not None and w.isVisibleTo(body) for w in ws):
                out.append(lay)
        return out

    @staticmethod
    def stack_top(body):
        return body.stack.geometry().top()


# ------------------------------------------------------------ three rows
class TestThreeRows(Case):
    def check_layout(self, chrome):
        body = self.body(chrome)
        self.assertEqual(body.head.objectName(), "SideHead")
        rows = self.rows(body)
        self.assertEqual(len(rows), 3, rows)
        self.assertIs(rows[0], body.brand)
        sw = body.hw_switch
        self.assertIsNotNone(sw)
        self.assertEqual(sw.objectName(), "HardwareSwitch")
        # the switch is on the picker row
        self.assertIs(sw.parentWidget(), (body.picker_row or body.picker).parentWidget())
        picker_row = rows[1]
        self.assertGreaterEqual(picker_row.indexOf(sw), 0, "not on the picker row")
        self.assertEqual([body.tabs.label(i) for i in range(2)], ["Chat", "Modules"])
        tab_row = rows[2]
        self.assertGreaterEqual(tab_row.indexOf(body.tabs), 0)
        self.assertGreaterEqual(tab_row.indexOf(body.btn_parts), 0, "Parts beside the tabs")
        self.assertTrue(body.btn_parts.isCheckable())
        self.assertEqual(body.btn_parts.text(), "Parts")
        self.assertEqual(body.parts_toggle.text(), "Parts")
        # one Sign in: the sidebar hub, not a second one on Home
        home = self.shell._S["overlay"].empty
        self.assertFalse(hasattr(home, "btn_account"))
        # macOS: the FreeCAD credit is in the brand row, not a row of its own
        self.assertIs(body.based_on.parentWidget(), body.brand)
        self.assertEqual(body.based_on.isVisibleTo(body), chrome == "1")
        return body

    def test_linux_three_rows(self):
        self.check_layout("0")

    def test_macos_three_rows(self):
        self.check_layout("1")

    def test_stack_top_at_most_136_on_both_layouts(self):
        tops = {}
        for chrome in ("0", "1"):
            body = self.body(chrome)
            self.assertEqual(body.width(), 380)
            tops[chrome] = self.stack_top(body)
            self.shell.uninstall()
            F.pump(20)
        print("\n  [R1560] stack top in a 380 x 720 sidebar: Linux %d px, "
              "macOS %d px (before: 186 / 212)" % (tops["0"], tops["1"]))
        for chrome, top in tops.items():
            self.assertLessEqual(top, STACK_TOP_MAX, (chrome, top))

    def test_sabotage_the_old_fourth_row_breaks_the_limit(self):
        with mock.patch.object(self.shell, "_HW_OWN_ROW", True):
            body = self.body("0")
            top = self.stack_top(body)
        print("\n  [R1560] sabotage (the switch's own row): stack top %d px" % top)
        self.assertGreater(top, STACK_TOP_MAX, "the <= 136 check could not fail")
        self.assertEqual(len(self.rows(body)), 4)


# --------------------------------------------------------- the build mode
class TestBuildModeSwitch(Case):
    def fake_store(self, start):
        store = {"mode": start}
        sets = []

        def fake_set(mode):
            sets.append(mode)
            store["mode"] = mode
            return True
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(self.hw, "get", lambda cfg=None: store["mode"]).start()
        mock.patch.object(self.hw, "set", fake_set).start()
        return sets

    @staticmethod
    def pick(sw, label):
        acts = {a.text(): a for a in sw.menu().actions()}
        acts[label].trigger()

    def test_menu_has_both_modes_full_names_exclusive(self):
        self.fake_store(self.hw.CAD_ONLY)
        body = self.body("0")
        sw = body.hw_switch
        self.assertIsInstance(sw, QtWidgets.QToolButton)
        self.assertEqual(sw.popupMode(), QtWidgets.QToolButton.InstantPopup)
        acts = sw.menu().actions()
        self.assertEqual([a.text() for a in acts], ["Only CAD", "CAD + electronics"])
        self.assertTrue(all(a.isCheckable() for a in acts))
        self.assertTrue(acts[0].actionGroup().isExclusive())
        self.assertEqual([a.isChecked() for a in acts], [True, False])
        self.assertIn("Applies from your next message.", sw.toolTip())

    def test_choice_saves_and_updates_the_sidebar(self):
        # R1710: Home has no copy of the switch any more (the New project
        # sheet asks it); with no project open the switch stores the setting.
        sets = self.fake_store(self.hw.CAD_ONLY)
        body = self.body("0")
        home = self.shell._S["overlay"].empty
        self.assertIsNone(home.home_hw)
        self.assertIsNone(home.findChild(QtWidgets.QToolButton, "HomeHardwareSwitch"))
        side = body.hw_switch
        before = (side.text(), side.icon().cacheKey())
        self.pick(side, "CAD + electronics")
        self.assertEqual(sets, [self.hw.ELECTRONICS])
        self.assertNotEqual(side.text(), before[0])
        self.assertIn(side.text(), ("CAD + electronics", "Electronics"))
        self.assertNotEqual(side.icon().cacheKey(), before[1])
        checked = [a.text() for a in side.menu().actions() if a.isChecked()]
        self.assertEqual(checked, ["CAD + electronics"])
        self.pick(side, "Only CAD")
        self.assertEqual(sets, [self.hw.ELECTRONICS, self.hw.CAD_ONLY])
        self.assertEqual(side.text(), "Only CAD")

    def at_300(self):
        """(texts, icon keys, icon images) of a 300 px sidebar's switch in
        each mode."""
        store = {"mode": self.hw.CAD_ONLY}
        texts, keys, imgs = [], [], []
        with mock.patch.object(self.hw, "get", lambda cfg=None: store["mode"]):
            body = self.shell.Sidebar(F.FakePanel(), None)
            self.addCleanup(body.deleteLater)
            body.resize(300, 720)
            body.show()
            F.pump(20)
            self.assertEqual(body.width(), 300)
            for mode in self.hw.MODES:
                store["mode"] = mode
                self.shell._sync_hw_switches()
                sw = body.hw_switch
                texts.append(sw.text())
                keys.append(sw.icon().cacheKey())
                imgs.append(sw.icon().pixmap(14, 14).toImage())
            body.hide()
        return texts, keys, imgs

    def readable(self, texts, keys, imgs):
        return (all(texts) and texts[0] != texts[1]
                and keys[0] != keys[1] and imgs[0] != imgs[1])

    def test_at_300_px_text_and_icon_differ_between_modes(self):
        texts, keys, imgs = self.at_300()
        print("\n  [R1560] 300 px sidebar: %r" % (texts,))
        self.assertEqual(texts, ["Only CAD", "Electronics"])
        self.assertTrue(self.readable(texts, keys, imgs))

    def test_sabotage_same_text_and_icon_is_caught(self):
        same = {m: "Mode" for m in self.hw.MODES}
        cpu = {m: "cpu" for m in self.hw.MODES}
        with mock.patch.object(self.shell, "HW_SHORT", same), \
                mock.patch.object(self.shell, "HW_ICONS", cpu):
            texts, keys, imgs = self.at_300()
        self.assertFalse(self.readable(texts, keys, imgs),
                         "the 'differs' check could not fail")

    def test_full_name_from_340_px(self):
        with mock.patch.object(self.hw, "get", lambda cfg=None: self.hw.ELECTRONICS):
            body = self.shell.Sidebar(F.FakePanel(), None)
            self.addCleanup(body.deleteLater)
            body.resize(380, 720)
            body.show()
            F.pump(20)
            self.assertEqual(body.hw_switch.text(), "CAD + electronics")
            body.resize(300, 720)
            F.pump(20)
            self.assertEqual(body.hw_switch.text(), "Electronics")
            body.hide()

    def test_sabotage_without_hw_mode_the_switch_is_missing(self):
        with mock.patch.object(self.hw, "get", side_effect=RuntimeError):
            self.assertIsNone(self.shell._hardware_switch())

    def test_source_keeps_the_hw_mode_calls(self):
        # test_hw_mode.TopBarSwitch reads these in the source
        import inspect
        src = inspect.getsource(self.shell._hardware_switch)
        self.assertIn("hw_mode.set(hw_mode.MODES[i])", src)
        self.assertIn("hw_mode.MODES.index(hw_mode.get())", src)


if __name__ == "__main__":
    unittest.main()
