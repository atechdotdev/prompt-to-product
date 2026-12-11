"""R1562: the view bar from 23 controls to 11 (SPEC-ui F.3, F.5), headless.
R1782: 12 - Assembly video came back out of the Share menu, by name (the
person could not find how a video is made; it is now made only there).

    [Fit] [View v] | Measure Section Show Explode Simulate [Assembly video] |
    [Change v] [Share and export v] | [Full screen] [Add screenshot to context]

The View menu holds fit selection, every named view and the camera
toggles; the tools that change the design or send it somewhere sit in
"Change" and "Share and export". Every tool stays reachable (on the bar,
in a menu, or in More tools on a narrow bar), a menu entry presses the
tool's own hidden button, and M / Shift+S still press Measure / Section.

Each block has a sabotage test: the fix broken on purpose, the check seen
to fail.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_viewbar_groups_r1562 -v
"""
import unittest
from unittest import mock

import _shell_fakes as F
from PySide6 import QtWidgets

from test_integration_r380 import Case

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
MAX_CONTROLS = 12


def direct_controls(bar):
    """The bar's visible buttons and combo boxes, not counting parts of
    another control (the grab harness counts the same way)."""
    kinds = (QtWidgets.QAbstractButton, QtWidgets.QComboBox)
    ctl = [c for c in bar.findChildren(QtWidgets.QWidget)
           if isinstance(c, kinds) and c.isVisibleTo(bar)]
    ids = {id(c) for c in ctl}

    def inner(c):
        p = c.parentWidget()
        while p is not None and p is not bar:
            if id(p) in ids:
                return True
            p = p.parentWidget()
        return False
    return [c for c in ctl if not inner(c)]


class TestLevelZero(Case):
    def test_at_most_twelve_controls(self):
        bar = self.bar()
        bar.set_level(0)
        ctl = direct_controls(bar)
        names = [c.accessibleName() for c in ctl]
        print("\n  [R1562] level 0: %d controls %s" % (len(ctl), names))
        self.assertLessEqual(len(ctl), MAX_CONTROLS, names)
        for n in ("Fit all", "More views", "Measure", "Section view",
                  "Show and hide", "Exploded view", "Simulate",
                  "Make assembly video", "Change",
                  "Share and export", "Full-screen 3D",
                  "Add screenshot to context"):
            self.assertIn(n, names)
        # R1782: the video button says what it is
        video = [c for c in ctl if c.accessibleName() == "Make assembly video"][0]
        self.assertEqual(video.text(), "Assembly video")
        # the camera button that did what the primary does is gone
        self.assertFalse(hasattr(bar, "btn_shot"))
        self.assertNotIn("Add this view to the chat", names)
        self.assertEqual(bar.btn_views.text(), "View")
        self.assertEqual(bar.btn_ask.property("variant"), "primary")

    def test_view_menu_holds_the_views_and_camera(self):
        bar = self.bar()
        texts = [a.text() for a in bar.views_menu.actions() if not a.isSeparator()]
        self.assertEqual(texts, ["Fit selection", "Isometric", "Front", "Top",
                                 "Right", "Rear", "Left", "Bottom",
                                 "Perspective", "Wireframe", "Spin"])
        acts = {a.text(): a for a in bar.views_menu.actions()}
        for label, btn in (("Perspective", bar.btn_persp),
                           ("Wireframe", bar.btn_wire), ("Spin", bar.btn_spin)):
            self.assertTrue(acts[label].isCheckable())
            self.assertFalse(btn.isVisibleTo(bar), "kept, hidden")
            seen = []
            btn.toggled.disconnect()        # the camera needs a real view
            btn.toggled.connect(seen.append)
            acts[label].trigger()
            self.assertEqual(seen, [True], label)
            self.assertTrue(acts[label].isChecked(), "follows the button")
        named = []
        for b in bar._named[1:]:
            b.clicked.disconnect()
            b.clicked.connect(lambda _=False, t=b.text(): named.append(t))
        for label in ("Isometric", "Front", "Top", "Right"):
            acts[label].trigger()
        self.assertEqual(named, ["Iso", "Front", "Top", "Right"])

    def test_groups(self):
        s = self.shell
        self.assertEqual(s.TOOL_GROUPS[0], s.TOOL_INLINE)
        self.assertEqual(s.TOOL_GROUPS[0],
                         ("measure", "section", "show", "explode", "simulate",
                          "video"))
        self.assertEqual([label for _k, label, _keys in s.TOOL_MENUS],
                         ["Change", "Share and export"])
        for mkey, _label, keys in s.TOOL_MENUS:
            self.assertTrue(mkey.startswith("menu_"))
            self.assertNotIn(mkey, s.TOOL_ORDER)
            for k in keys:
                self.assertEqual(s.TOOL_DROP_LEVEL[k], 99, k)
        for k in s.TOOL_ORDER:
            self.assertIn(k, s.TOOL_DROP_LEVEL)


class TestLabelAtWidth(Case):
    def level_for(self, bar, viewport_px):
        """The level Overlay.place picks for a viewport this wide."""
        avail = viewport_px - 24
        first = 2 if viewport_px < self.shell.PILL_ICONS_PX else 0
        for level in range(first, bar.MAX_LEVEL + 1):
            bar.set_level(level)
            bar.adjustSize()
            if bar.sizeHint().width() <= avail:
                break
        return bar.level

    def test_label_kept_at_1000_and_900_px(self):
        bar = self.bar()
        for px in (1000, 900):
            lvl = self.level_for(bar, px)
            print("\n  [R1562] %d px viewport: level %d, bar %d px"
                  % (px, lvl, bar.sizeHint().width()))
            self.assertTrue(bar.btn_ask.text().strip(), px)
        bar.set_level(3)
        self.assertEqual(bar.btn_ask.text(), "")
        self.assertFalse(bar.btn_full.isVisibleTo(bar))

    def test_narrow_menus_show_icons_with_names_in_tooltips(self):
        bar = self.bar()
        bar.set_level(2)
        for b in bar.tool_menus.values():
            self.assertEqual(b.text(), "")
            self.assertFalse(b.icon().isNull())
            self.assertIn(b.toolTip(), ("Change", "Share and export"))
        bar.set_level(1)
        self.assertEqual(bar.btn_views.text(), "")


class TestReachable(Case):
    def reachable(self, bar):
        """Every tool key one can reach at some level: on the bar, in a
        menu, or in More tools."""
        found = set()
        for lvl in range(bar.MAX_LEVEL + 1):
            bar.set_level(lvl)
            for k, w in bar._tool_widgets.items():
                if w.isVisibleTo(bar):
                    found.add(k)
            labels = {bar.tool_label(k): k for k in bar._tool_widgets}
            for mkey, b in bar.tool_menus.items():
                if b.isVisibleTo(bar):
                    found.update(labels[t] for t in bar._fill_tool_menu(mkey))
            if bar.btn_more_tools.isVisibleTo(bar):
                found.update(labels[t] for t in bar._fill_more_tools())
        bar.set_level(0)
        return found

    def test_every_tool_is_reachable(self):
        bar = self.bar()
        self.assertEqual(self.reachable(bar), set(self.shell.TOOL_ORDER))

    def test_sabotage_colour_in_no_list_is_caught(self):
        s = self.shell
        menus = tuple((k, label, tuple(x for x in keys if x != "colour"))
                      for k, label, keys in s.TOOL_MENUS)
        with mock.patch.object(s, "TOOL_MENUS", menus):
            bar = self.bar()
            bar.mount_tools()
            self.assertNotIn("colour", self.reachable(bar),
                             "the reachability check could not fail")

    def test_menu_entries_press_the_hidden_buttons(self):
        s = self.shell
        hits = []
        for _m, _label, keys in s.TOOL_MENUS:
            for k in keys:
                def make(view_bar, k=k):
                    b = QtWidgets.QPushButton("")
                    b.clicked.connect(lambda _=False: hits.append(k))
                    return b
                s.register_view_tool(k, make, label="Tool " + k)
        bar = self.bar()
        want = []
        for mkey, _label, keys in s.TOOL_MENUS:
            self.assertTrue(bar.tool_menus[mkey].isVisibleTo(bar))
            for k in keys:
                self.assertFalse(bar._tool_widgets[k].isVisibleTo(bar), k)
            texts = bar._fill_tool_menu(mkey)
            self.assertEqual(texts, ["Tool " + k for k in keys])
            for a in bar.tool_menus[mkey].menu().actions():
                a.trigger()
            want += list(keys)
        self.assertEqual(hits, want)

    def popup_points(self, sabotage=False):
        """(where a hidden "colour" button's own popup would open, the
        Change button's bottom-left), both global, after the Change menu's
        entry pressed it."""
        s = self.shell
        seen = []

        def make(view_bar):
            b = QtWidgets.QPushButton("")
            # as export_tools' Colour: a menu under its own button
            b.clicked.connect(lambda _=False: seen.append(
                b.mapToGlobal(b.rect().bottomLeft())))
            return b
        s.register_view_tool("colour", make, label="Colour")
        bar = self.bar()
        self.mw.resize(1280, 720)
        F.pump(40)
        btn = bar.tool_menus["menu_change"]
        self.assertTrue(btn.isVisibleTo(bar))
        bar._fill_tool_menu("menu_change")
        acts = {a.text(): a for a in btn.menu().actions()}
        if sabotage:        # the pre-fix press: the hidden button as it is
            with mock.patch.object(type(bar), "_press_hidden",
                                   staticmethod(lambda w, a: w.click())):
                acts["Colour"].trigger()
        else:
            acts["Colour"].trigger()
        return seen[0], btn.mapToGlobal(btn.rect().bottomLeft())

    def test_a_menu_tool_opens_its_popup_under_the_menu(self):
        got, want = self.popup_points()
        self.assertEqual(got, want)

    def test_sabotage_unmoved_hidden_button_opens_elsewhere(self):
        got, want = self.popup_points(sabotage=True)
        self.assertNotEqual(got, want, "the anchor check could not fail")

    def test_m_and_shift_s_still_press_measure_and_section(self):
        s = self.shell
        bar = self.bar()
        pressed = []
        for k in ("measure", "section"):
            w = bar._tool_widgets[k]
            w.toggled.disconnect()          # the cards need a real 3D view
            w.clicked.connect(lambda _=False, k=k: pressed.append(k))
        s._shortcut_fn("measure")()
        s._shortcut_fn("section")()
        self.assertEqual(pressed, ["measure", "section"])
        self.assertEqual(self.ran, [], "FreeCAD's own commands not run")


if __name__ == "__main__":
    unittest.main()
