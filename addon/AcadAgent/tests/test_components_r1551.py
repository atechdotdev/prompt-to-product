"""R1551: the components sheet and style.button() (UI spec B).

One button per variant x size is built with style.button() under a host
whose sheet is style.qss("", components=True), in both modes, and drawn
offscreen: the heights, the square icon buttons, the focus ring that keeps
the box, and the fills are measured from pixels.

    QT_QPA_PLATFORM=offscreen python -m unittest -v test_components_r1551
"""
import os
import re
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from acadagent import panel, shell, style
except ImportError:                                    # no Qt here
    style = None

MODES = ("light", "dark")
HEIGHTS = {"sm": 28, "md": 32, "lg": 36}


def _px(w, x, y):
    img = w.grab().toImage()
    return img.pixelColor(x, y).name()


def _fill(w):
    """A fill pixel clear of the text and the 1-2 px border."""
    img = w.grab().toImage()
    return img.pixelColor(img.width() // 2, 4).name()


@unittest.skipIf(style is None, "PySide6 not installed")
class Components(unittest.TestCase):

    def host(self, m, sheet=None):
        h = QtWidgets.QWidget()
        h.setObjectName("Host")
        t = style.tokens(m)
        h.setStyleSheet("QWidget#Host {{ background: {panel}; }}".format(**t)
                        + (sheet if sheet is not None else style.qss("", m=m, components=True)))
        lay = QtWidgets.QVBoxLayout(h)
        h._lay = lay
        h.resize(360, 900)
        self.addCleanup(h.deleteLater)
        return h

    def show(self, h):
        h.show()
        for _ in range(3):
            _APP.processEvents()

    def build(self, m, sheet=None, size_prop="controlSize"):
        h = self.host(m, sheet)
        rows = {}
        for v in style.VARIANTS:
            for s in style.SIZES:
                if size_prop == "controlSize":
                    b = style.button("Check again", v, s)
                else:
                    b = QtWidgets.QPushButton("Check again")
                    b.setProperty("variant", v)
                    b.setProperty(size_prop, s)
                h._lay.addWidget(b)
                rows[(v, s)] = b
        self.show(h)
        return h, rows

    # ---------------------------------------------------------- heights
    def test_heights_per_size_both_modes(self):
        for m in MODES:
            _h, rows = self.build(m)
            for (v, s), b in rows.items():
                want = 28 if v == "chip" else HEIGHTS[s]   # a chip is always small
                self.assertEqual(b.height(), want, "%s %s/%s" % (m, v, s))

    def test_sabotage_size_property_never_matches(self):
        """[size="sm"] never matched (size is a QWidget Q_PROPERTY): with
        the property renamed back, every size draws at md (or the chip's
        28), which proves the heights test sees controlSize."""
        sheet = style.qss("", m="light", reset=False)
        sheet += style.COMPONENTS_QSS.replace("controlSize", "size").format(
            **dict(style.tokens("light"), **style.SCALE_KEYS,
                   UI=style._pick(style.UI_FAMILIES), MONO=style._pick(style.MONO_FAMILIES),
                   arrow_icon="darkgray"))
        _h, rows = self.build("light", sheet=sheet, size_prop="size")
        for s in style.SIZES:
            got = {b.height() for (v, ss), b in rows.items() if ss == s}
            self.assertEqual(got, {28, 32}, s)

    def test_icon_only_is_square(self):
        for m in MODES:
            h = self.host(m)
            bs = {}
            for s in style.SIZES:
                b = style.button("", "quiet", s, icon="settings", tip="Settings")
                h._lay.addWidget(b)
                bs[s] = b
            self.show(h)
            for s, b in bs.items():
                self.assertEqual(b.property("iconOnly"), "true")
                self.assertEqual((b.width(), b.height()), (HEIGHTS[s], HEIGHTS[s]), (m, s))
                self.assertEqual(b.accessibleName(), "Settings")

    def test_focus_ring_keeps_the_box(self):
        for m in MODES:
            h = self.host(m)
            bs = [style.button("Check again", "secondary", s) for s in style.SIZES]
            bs.append(style.button("Retro", "chip", "sm"))
            for b in bs:
                h._lay.addWidget(b)
            self.show(h)
            h.activateWindow()
            for b in bs:
                before = (b.sizeHint(), b.height())
                b.setFocus(QtCore.Qt.TabFocusReason)
                _APP.processEvents()
                if not b.hasFocus():
                    self.skipTest("CANNOT DETERMINE: no focus offscreen")
                b.style().unpolish(b)
                b.style().polish(b)
                _APP.processEvents()
                self.assertEqual((b.sizeHint(), b.height()), before, (m, b.text()))
                ring = _px(b, b.width() // 2, 0)
                self.assertEqual(ring, QtGui.QColor(style.tokens(m)["accent"]).name(),
                                 "%s: the ring is the accent" % m)

    # ------------------------------------------------------------ fills
    def test_fills(self):
        for m in MODES:
            t = style.tokens(m)
            h = self.host(m)
            prim = style.button("Make it", "primary")
            dis = style.button("Make it", "primary")
            dis.setEnabled(False)
            chip = style.button("Retro", "chip", "sm", checkable=True)
            chip.setChecked(True)
            sec = style.button("Cancel", "secondary")
            for b in (prim, dis, chip, sec):
                h._lay.addWidget(b)
            self.show(h)
            name = lambda k: QtGui.QColor(t[k]).name()   # noqa: E731
            self.assertEqual(_fill(prim), name("btn_bg"), m)
            self.assertEqual(_fill(dis), name("line_strong"), m)
            self.assertEqual(_fill(sec), name("panel"), m)
            self.assertEqual(_fill(chip), name("hover"), m)
            self.assertNotEqual(_fill(chip), name("btn_bg"),
                                "%s: a checked chip is not a second primary" % m)
            # the checked chip's outline is the text colour (left edge, mid height)
            self.assertEqual(_px(chip, chip.width() // 2, 0), name("text"), m)

    def test_id_rule_beats_the_variant(self):
        """Cascade case G: an #Id rule with a background wins over the
        [variant] rule, so a migrated button must lose its #Id look rules
        (B.1). The migrated sheets below carry none."""
        h = self.host("light", style.qss("#Legacy {{ background: #ff0000; }}", m="light",  # design-ok: probe colour
                                         components=True))
        b = style.button("legacy", "primary", name="Legacy")
        h._lay.addWidget(b)
        self.show(h)
        self.assertEqual(_fill(b), "#ff0000")

    def test_migrated_sheets_have_no_id_look_rules(self):
        gone = {"PANEL_QSS": (panel.PANEL_QSS, ("#NoticeBtn", "#ChipBtn", "#GhostBtn")),
                "SHEET_QSS": (shell.SHEET_QSS, ("#SheetBtn", "#SheetLink")),
                "HINT_QSS": (shell.HINT_QSS, ("#HintBtn", "#HintLink")),
                "TOPBAR_QSS": (shell.TOPBAR_QSS, ("#TopBtn",))}
        for name, (text, ids) in gone.items():
            text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            for i in ids:
                self.assertNotRegex(text, re.escape(i) + r"\b[^{]*\{\{", "%s %s" % (name, i))

    # ------------------------------------------------------------ helpers
    def test_button_contract(self):
        b = style.button("Go", "primary", "lg", tip="Start", name="HeroGo",
                         checkable=True)
        self.assertIsInstance(b, QtWidgets.QPushButton)
        self.assertEqual(b.objectName(), "HeroGo")
        self.assertEqual(b.property("variant"), "primary")
        self.assertEqual(b.property("controlSize"), "lg")
        self.assertIsNone(b.property("iconOnly"))
        self.assertEqual(b.toolTip(), "Start")
        self.assertEqual(b.accessibleName(), "Go")
        self.assertTrue(b.isCheckable())
        self.assertEqual(b.cursor().shape(), QtCore.Qt.PointingHandCursor)
        t = style.button("", "quiet", tool=True, icon="menu", tip="More")
        self.assertIsInstance(t, QtWidgets.QToolButton)
        self.assertEqual(t.property("iconOnly"), "true")
        self.assertFalse(t.icon().isNull())
        for bad in ({"variant": "primery"}, {"size": "xl"}, {"icon": "nope"}):
            with self.assertRaises(ValueError):
                style.button("x", **bad)

    def test_on_click_errors_are_logged_not_raised(self):
        calls = []

        def boom():
            calls.append(1)
            raise RuntimeError("boom")
        logged = []
        orig = style._log
        style._log = lambda msg, warn=False: logged.append(msg)
        try:
            b = style.button("Go", on_click=boom)
            b.click()
        finally:
            style._log = orig
        self.assertEqual(calls, [1])
        self.assertTrue(logged and "boom" in logged[0])

    def test_set_variant_repolishes_a_shown_button(self):
        t = style.tokens("light")
        h = self.host("light")
        b = style.button("Save", "secondary")
        c = style.button("Save", "secondary")
        h._lay.addWidget(b)
        h._lay.addWidget(c)
        self.show(h)
        self.assertEqual(_fill(b), QtGui.QColor(t["panel"]).name())
        style.set_variant(b, "primary")
        _APP.processEvents()
        self.assertEqual(_fill(b), QtGui.QColor(t["btn_bg"]).name())
        # sabotage (case F): the property alone, without the re-polish
        c.setProperty("variant", "primary")
        _APP.processEvents()
        self.assertEqual(_fill(c), QtGui.QColor(t["panel"]).name(),
                         "a live property change needs the re-polish")
        with self.assertRaises(ValueError):
            style.set_variant(b, "primery")

    def test_restyle_button_draws_the_icon_in_the_variant_colour(self):
        b = style.button("", "primary", "md", icon="check", tip="Done")
        style.restyle_button(b, "light")
        img = b.icon().pixmap(b.icon().availableSizes()[0]).toImage()
        cols = {img.pixelColor(x, y).name() for x in range(img.width())
                for y in range(img.height()) if img.pixelColor(x, y).alpha() > 250}
        self.assertIn(QtGui.QColor(style.tokens("light")["btn_text"]).name(), cols)
        style.restyle_button(b, "dark")
        img = b.icon().pixmap(b.icon().availableSizes()[0]).toImage()
        cols = {img.pixelColor(x, y).name() for x in range(img.width())
                for y in range(img.height()) if img.pixelColor(x, y).alpha() > 250}
        self.assertIn(QtGui.QColor(style.tokens("dark")["btn_text"]).name(), cols)

    def test_qss_reads_components_at_call_time(self):
        orig = style.COMPONENTS_QSS
        try:
            style.COMPONENTS_QSS = "/* patched {text} */"
            out = style.qss("", m="light", components=True, reset=False)
        finally:
            style.COMPONENTS_QSS = orig
        self.assertIn("/* patched %s */" % style.tokens("light")["text"], out)
        self.assertNotIn("variant", style.qss("", m="light", reset=False))

    def test_surface_roots_pass_components(self):
        """B.2: the chat panel and the modules page set their own sheets
        and are built standalone in tests, so their restyle passes
        components=True (without it the Notice pills have no look)."""
        import inspect
        from acadagent import modules_page
        self.assertIn("style.qss(PANEL_QSS, components=True)",
                      inspect.getsource(panel.AgentPanel.restyle))
        self.assertIn("style.qss(PAGE_QSS, components=True)",
                      inspect.getsource(modules_page.ModulesPage.restyle))
        self.assertIn("style.qss(SHEET_QSS, components=True)",
                      inspect.getsource(shell._sheet_dialog))

    def test_sheet_dialog_buttons(self):
        dlg, lay = shell._sheet_dialog("Keyboard shortcuts")
        self.addCleanup(dlg.deleteLater)
        self.assertIn('[variant="primary"]', dlg.styleSheet())
        ok = style.button("Done", "primary", name="SheetBtn")
        lay.addWidget(ok)
        dlg.show()
        _APP.processEvents()
        self.assertEqual(ok.height(), 32)
        self.assertEqual(_fill(ok), QtGui.QColor(style.tokens()["btn_bg"]).name())
        dlg.close()

    def test_notice_buttons_have_their_variants(self):
        n = panel.Notice("Title", "Body", actions=[("Retry", lambda: None),
                                                   ("Settings", lambda: None)],
                         detail="trace")
        self.addCleanup(n.deleteLater)
        self.assertEqual([b.property("variant") for b in n.buttons],
                         ["primary", "secondary"])
        self.assertEqual({b.objectName() for b in n.buttons}, {"NoticeBtn"})
        self.assertEqual(n._detail_btn.property("variant"), "quiet")
        self.assertEqual(n._detail_btn.objectName(), "GhostBtn")
        w = panel.Welcome("Hello", "Sub", actions=[("Sample", lambda: None),
                                                   ("New", lambda: None)])
        self.addCleanup(w.deleteLater)
        pills = [b for b in w.findChildren(QtWidgets.QPushButton)
                 if b.objectName() == "NoticeBtn"]
        self.assertEqual([b.property("variant") for b in pills], ["secondary", "secondary"])

    def test_tool_card_buttons_keep_a_look(self):
        """The #NoticeBtn rules are gone from PANEL_QSS, so EVERY button
        named NoticeBtn needs a variant, the tool card's Retry, Stop and
        "Go back to this build" too. Without one they lost the pill and
        fell back to the plain platform button (review of UI-2)."""
        for m in MODES:
            t = style.tokens(m)
            h = self.host(m)
            card = panel.ToolCard("Build", "box.py")
            card.set_stall("Still waiting", action=lambda: None, stop=lambda: None)
            card.set_action("Go back to this build", lambda: None)
            h._lay.addWidget(card)
            self.show(h)
            btns = [b for b in card.findChildren(QtWidgets.QPushButton)
                    if b.objectName() == "NoticeBtn"]
            self.assertEqual(len(btns), 3)
            for b in btns:
                self.assertEqual(b.property("variant"), "secondary", b.text())
                self.assertEqual(b.height(), 28, "%s %s" % (m, b.text()))
                self.assertEqual(_fill(b), QtGui.QColor(t["panel"]).name(),
                                 "%s %s" % (m, b.text()))

    def test_every_notice_btn_has_a_variant(self):
        """Sabotage for the test above: a NoticeBtn made the old way (no
        variant) under the same sheet is not 28 px high, so the height
        check can fail."""
        h = self.host("light")
        old = QtWidgets.QPushButton("Retry")
        old.setObjectName("NoticeBtn")
        h._lay.addWidget(old)
        self.show(h)
        self.assertIsNone(old.property("variant"))
        self.assertNotEqual(old.height(), 28)

    # --------------------------------------------------------------- cost
    def test_restyle_cost_is_small(self):
        """B.2: about 10 roots get the components; 200 widgets in all.
        Appending the sheet may cost at most 40 ms more (min of 5 runs).
        The time is this process's CPU time, not the wall clock: other test
        runs on a busy machine stretched the wall time of the same work from
        30 ms to 135 ms and failed the check for no reason of ours."""
        roots = []
        for _ in range(10):
            r = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(r)
            for i in range(20):
                w = (style.button("b%d" % i, style.VARIANTS[i % 5]) if i % 2
                     else QtWidgets.QLabel("l%d" % i))
                lay.addWidget(w)
            r.show()
            roots.append(r)
            self.addCleanup(r.deleteLater)
        _APP.processEvents()

        def run(comp):
            best = 1e9
            for _ in range(5):
                t0 = time.process_time()
                for r in roots:
                    r.setStyleSheet(style.qss(panel.PANEL_QSS, m="light", components=comp))
                    for w in r.findChildren(QtWidgets.QWidget):
                        w.ensurePolished()
                _APP.processEvents()
                best = min(best, time.process_time() - t0)
            return best
        base, comp = run(False), run(True)
        print("\n  [R1551] restyle of 10 roots / 200 widgets (CPU): %.1f ms, with components %.1f ms"
              % (base * 1e3, comp * 1e3))
        self.assertLess(comp - base, 0.040)


if __name__ == "__main__":
    unittest.main()
