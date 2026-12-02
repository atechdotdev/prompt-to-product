"""R1542: Settings as five short pages that fit the screen (SPEC-ui E).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest test_settings_layout_r1542

- five pages in a list ("AI engine", "Projects and chats", "Appearance",
  "Design style", "About"), title "Settings"; "Design style" is listed only
  while its slot holds a row;
- the reserved rows (ui_slots, INT-C1): settings.setup first and
  settings.agent last on the AI engine page, settings.style on Design
  style, settings.updates on About; a raising factory leaves the dialog
  working and the row hidden;
- open_dialog(page=...) by index, page name or slot name;
- Save merges: a slot row that wrote settings.json at once is not undone
  (sabotage: a Save that writes only its own keys loses it);
- the note under the engine reads >= 4.5:1 in light and dark, with the
  `text` fallback and with a `text_2` token (sabotage: a dim note fails);
- fit_to_screen is honoured and every page scrolls;
- no literal colour in the dialog's code (sabotage: #9BA4BE is found);
- wording: W1, W18, W19.
"""
import inspect
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
for p in (ADDON, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_TMP = tempfile.mkdtemp(prefix="settings-r1542-")
os.environ["HOME"] = os.path.join(_TMP, "home")
os.makedirs(os.environ["HOME"], exist_ok=True)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from acadagent import settings as cfgmod  # noqa: E402

cfgmod.CONFIG_DIR = os.path.join(_TMP, "config")
cfgmod.CONFIG_PATH = os.path.join(cfgmod.CONFIG_DIR, "settings.json")

from acadagent import style, ui_screen, ui_slots  # noqa: E402

import test_dark_text_r1540 as dark  # noqa: E402  (the pixel helpers)

PAGES = ["AI engine", "Projects and chats", "Appearance", "Design style", "About"]


def pump():
    for _ in range(3):
        APP.processEvents()


def item_contrast(nav, row):
    """(background, strongest pixel, ratio) of one list item's box, as the
    window draws it (an item that is not selected: no item background)."""
    from collections import Counter
    win = nav.window()
    img = win.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    r = nav.visualItemRect(nav.item(row))
    tl = nav.viewport().mapTo(win, r.topLeft())
    sub = img.copy(QtCore.QRect(tl, r.size()))
    px = [QtGui.QColor(sub.pixel(x, y)).getRgb()[:3]
          for y in range(sub.height()) for x in range(sub.width())]
    bg = Counter(px).most_common(1)[0][0]
    fg = max(px, key=lambda p: abs(dark.lum(p) - dark.lum(bg)))
    return bg, fg, dark.ratio(bg, fg)


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = {k: dict(v) for k, v in ui_slots._WIDGETS.items()}
        for d in ui_slots._WIDGETS.values():
            d.clear()
        self.last = cfgmod._LAST_PAGE
        cfgmod._LAST_PAGE = 0
        try:
            os.remove(cfgmod.CONFIG_PATH)
        except OSError:
            pass

    def tearDown(self):
        for k, v in self.saved.items():
            ui_slots._WIDGETS[k].clear()
            ui_slots._WIDGETS[k].update(v)
        cfgmod._LAST_PAGE = self.last
        pump()

    def dialog(self, **kw):
        d = cfgmod.SettingsDialog(**kw)
        self.addCleanup(d.deleteLater)
        return d


class TestPages(Base):
    def test_five_pages_title_and_names(self):
        d = self.dialog()
        self.assertEqual(d.windowTitle(), "Settings")
        self.assertEqual(d.objectName(), "AtechSettings")
        self.assertEqual([d.nav.item(i).text() for i in range(d.nav.count())], PAGES)
        self.assertEqual(d.nav.objectName(), "SettingsNav")
        self.assertEqual(d.pages.objectName(), "SettingsPages")
        names = [d.pages.widget(i).objectName() for i in range(d.pages.count())]
        self.assertEqual(names, ["SettingsPageEngine", "SettingsPageProjects",
                                 "SettingsPageAppearance", "SettingsPageDesigns",
                                 "SettingsPageAbout"])
        for i in range(d.pages.count()):
            self.assertIsInstance(d.pages.widget(i), QtWidgets.QScrollArea)
        self.assertEqual(d.status.objectName(), "SettingsStatus")
        self.assertEqual(d.engine_note.objectName(), "SettingsNote")
        # the status line and the buttons are outside the pages
        self.assertFalse(d.pages.isAncestorOf(d.status))
        self.assertFalse(d.pages.isAncestorOf(d.test_btn))

    def test_engine_rows_are_the_form(self):
        d = self.dialog()
        engine_page = d._form.parentWidget()
        self.assertIs(engine_page, d.pages.widget(0).widget())
        for w in (d.engine, d.agent_budget, d.agent_model, d.backend, d.key):
            self.assertTrue(engine_page.isAncestorOf(w), w)
        for w in (d.projects_folder, d.show_cost, d.ws_btn, d.assembly_video):
            self.assertFalse(engine_page.isAncestorOf(w), w)
            self.assertTrue(d.pages.widget(1).isAncestorOf(w), w)
        # the reserved rows: setup first, agent LAST
        first = d._form.itemAt(0, QtWidgets.QFormLayout.SpanningRole)
        self.assertIs(first.widget(), d.findChild(QtWidgets.QWidget, "SettingsSetupSlot"))
        last = d._form.itemAt(d._form.rowCount() - 1, QtWidgets.QFormLayout.SpanningRole)
        self.assertIs(last.widget(), d.findChild(QtWidgets.QWidget, "SettingsAgentSlot"))
        self.assertTrue(d.pages.widget(3).isAncestorOf(
            d.findChild(QtWidgets.QWidget, "SettingsStyleSlot")))
        self.assertTrue(d.pages.widget(4).isAncestorOf(
            d.findChild(QtWidgets.QWidget, "SettingsUpdatesSlot")))

    def test_design_style_listed_only_with_a_row(self):
        d = self.dialog()
        self.assertTrue(d.nav.item(3).isHidden())
        self.assertTrue(d.findChild(QtWidgets.QWidget, "SettingsStyleSlot").isHidden())
        ui_slots.register("settings.style", "taste",
                          lambda c: QtWidgets.QLabel("Your style", c))
        d2 = self.dialog()
        self.assertFalse(d2.nav.item(3).isHidden())
        slot = d2.findChild(QtWidgets.QWidget, "SettingsStyleSlot")
        self.assertFalse(slot.isHidden())
        # the row hides itself: the page leaves the list
        slot.findChild(QtWidgets.QLabel).hide()
        self.assertTrue(d2.nav.item(3).isHidden())

    def test_slot_rows_and_a_raising_factory(self):
        seen = {}

        def row(c):
            seen["dialog"] = c.dialog
            return QtWidgets.QCheckBox("Tell me when a new version is out", c)
        ui_slots.register("settings.updates", "updates", row)

        def boom(c):
            raise RuntimeError("setup row broke")
        ui_slots.register("settings.setup", "setup", boom)
        d = self.dialog()
        slot = d.findChild(QtWidgets.QWidget, "SettingsUpdatesSlot")
        box = slot.findChild(QtWidgets.QCheckBox)
        self.assertEqual(box.text(), "Tell me when a new version is out")
        self.assertIs(seen["dialog"], d)
        self.assertFalse(slot.isHidden())
        self.assertTrue(d.findChild(QtWidgets.QWidget, "SettingsSetupSlot").isHidden())
        self.assertTrue(d.findChild(QtWidgets.QWidget, "SettingsAgentSlot").isHidden())
        # the dialog still works
        d._on_save()
        self.assertEqual(d.status.text(), "Saved")

    def test_open_dialog_page(self):
        ui_slots.register("settings.style", "taste",
                          lambda c: QtWidgets.QLabel("Your style", c))
        shown = []

        def fake_exec(dlg):
            shown.append(dlg.pages.currentIndex())
            dlg.deleteLater()
            return 0
        with mock.patch.object(cfgmod.SettingsDialog, "exec", fake_exec):
            for page, want in (("settings.style", 3), (3, 3),
                               ("SettingsPageAbout", 4), ("settings.updates", 4),
                               ("settings.setup", 0), ("settings.agent", 0),
                               (1, 1), ("SettingsPageAppearance", 2)):
                self.assertFalse(cfgmod.open_dialog(page=page))
                self.assertEqual(shown[-1], want, page)
            # unknown values: the page used last
            cfgmod.open_dialog(page="no such page")
            self.assertEqual(shown[-1], 2)
            cfgmod.open_dialog(page=99)
            self.assertEqual(shown[-1], 2)
            cfgmod.open_dialog()
            self.assertEqual(shown[-1], 2)
        # a hidden page is not opened
        ui_slots.unregister("settings.style", "taste")
        with mock.patch.object(cfgmod.SettingsDialog, "exec", fake_exec):
            cfgmod._LAST_PAGE = 4
            cfgmod.open_dialog(page="settings.style")
            self.assertEqual(shown[-1], 4)

    def test_save_never_undoes_a_slot_row(self):
        def row(c):
            box = QtWidgets.QCheckBox("Tell me when a new version is out", c)
            box.toggled.connect(lambda on: cfgmod.update(update_check=on))
            return box
        ui_slots.register("settings.updates", "updates", row)
        d = self.dialog()
        d.findChild(QtWidgets.QWidget, "SettingsUpdatesSlot") \
            .findChild(QtWidgets.QCheckBox).setChecked(True)
        self.assertIs(cfgmod.load().get("update_check"), True)
        d._on_save()
        self.assertIs(cfgmod.load().get("update_check"), True)

    def test_sabotage_a_save_without_the_merge_loses_the_row(self):
        cfgmod.update(update_check=True)
        src = inspect.getsource(cfgmod.SettingsDialog._on_save)
        self.assertIn("cfg = load()", src)
        broken = src.replace("cfg = load()", "cfg = {}")
        ns = dict(vars(cfgmod))
        exec(compile("if True:\n" + broken, "sabotage", "exec"), ns)
        d = self.dialog()
        ns["_on_save"](d)
        self.assertIsNone(cfgmod.load().get("update_check"))  # the check would fail

    # ---- final review: settings-save-reverts-setup
    def test_save_keeps_what_the_setup_window_set_meanwhile(self):
        """The setup window, opened from this dialog, picks an engine and a
        program; Save on the dialog (fields untouched) must not undo it."""
        from acadagent import engine
        with mock.patch.dict(os.environ, {"ATECH_DEV_ENGINES": "1"}):
            cfgmod.update(engine="claude", claude_path="")
            d = self.dialog()
            engine.select("codex")                   # EnginePage.on_next
            cfgmod.update(claude_path="/x/claude")   # EnginePage.choose
            d._on_save()
            cfg = cfgmod.load()
            self.assertEqual(cfg.get("engine"), "codex")
            self.assertEqual(cfg.get("claude_path"), "/x/claude")

    def test_save_still_writes_what_was_changed_here(self):
        from acadagent import engine
        with mock.patch.dict(os.environ, {"ATECH_DEV_ENGINES": "1"}):
            cfgmod.update(engine="claude", claude_path="")
            d = self.dialog()
            cfgmod.update(claude_path="/x/claude")   # written elsewhere
            d.claude_path.setText("/typed/claude")   # then typed here
            d.engine.setCurrentIndex(d.engine.findData("codex"))
            d._on_save()
            cfg = cfgmod.load()
            self.assertEqual(cfg.get("claude_path"), "/typed/claude")
            self.assertEqual(cfg.get("engine"), "codex")
            self.assertEqual(engine.current(), "codex")

    def test_setup_change_refreshes_untouched_engine_fields(self):
        from acadagent import engine, setup_ui
        with mock.patch.dict(os.environ, {"ATECH_DEV_ENGINES": "1"}):
            cfgmod.update(engine="claude", claude_path="")
            d = self.dialog()
            engine.select("codex")
            cfgmod.update(claude_path="/x/claude")
            setup_ui.EVENTS.changed.emit("engine")
            self.assertEqual(d.engine.currentData(), "codex")
            self.assertEqual(d.claude_path.text(), "/x/claude")
            d.reject()                               # disconnects
            setup_ui.EVENTS.changed.emit("engine")   # no error after close

    def test_sabotage_save_without_the_untouched_filter_reverts(self):
        from acadagent import engine
        src = inspect.getsource(cfgmod.SettingsDialog._on_save)
        self.assertIn('getattr(self, "_shown", None)', src)
        broken = src.replace('getattr(self, "_shown", None)', "None")
        ns = dict(vars(cfgmod))
        exec(compile("if True:\n" + broken, "sabotage", "exec"), ns)
        with mock.patch.dict(os.environ, {"ATECH_DEV_ENGINES": "1"}):
            cfgmod.update(engine="claude", claude_path="")
            d = self.dialog()
            engine.select("codex")
            ns["_on_save"](d)
            self.assertEqual(cfgmod.load().get("engine"), "claude")

    def test_fit_to_screen_is_honoured(self):
        with mock.patch.object(ui_screen, "_available",
                               lambda w: QtCore.QRect(0, 0, 1280, 680)):
            d = self.dialog()
        self.assertLessEqual(d.height(), 680 - 2 * 40)
        self.assertEqual((d.width(), d.height()), (720, 560))
        self.assertLessEqual(d.minimumSizeHint().height(), 640)
        # a small screen: the window shrinks, the pages scroll
        with mock.patch.object(ui_screen, "_available",
                               lambda w: QtCore.QRect(0, 0, 1024, 500)):
            d2 = self.dialog()
        self.assertLessEqual(d2.height(), 420)
        # Sabotage: the old fixed size does not fit that screen.
        with mock.patch.object(ui_screen, "_available",
                               lambda w: QtCore.QRect(0, 0, 1024, 500)), \
                mock.patch.object(style, "fit_to_screen",
                                  lambda w, a=None, b=None, *x, **k: w.resize(a, b)):
            d3 = self.dialog()
        self.assertGreater(d3.height(), 420)

    def test_no_literal_colour(self):
        hexre = re.compile(r"#[0-9a-fA-F]{6}\b")
        src = inspect.getsource(cfgmod.SettingsDialog)
        self.assertEqual(hexre.findall(src), [])
        self.assertEqual(hexre.findall(cfgmod.SETTINGS_QSS), [])
        sabotaged = src.replace('self.engine_note.setObjectName("SettingsNote")',
                                'self.engine_note.setStyleSheet("color: #9BA4BE;")')
        self.assertNotEqual(sabotaged, src)
        self.assertEqual(hexre.findall(sabotaged), ["#9BA4BE"])

    def test_status_colour_follows_the_state(self):
        d = self.dialog()
        d.resize(720, 560)
        d.show()
        pump()
        for ok, state, key in ((True, "ok", "ok"), (False, "fail", "fail"),
                               (None, "idle", None)):
            d._set_status("Status words here", ok)
            pump()
            self.assertEqual(d.status.property("state"), state)
            if key:
                self.assertEqual(d.status.palette().color(QtGui.QPalette.WindowText).name(),
                                 style.tokens()[key])
        self.assertEqual(d.status.styleSheet(), "")


class TestWording(Base):
    def test_w1_w18_w19(self):
        d = self.dialog()
        self.assertEqual(d.windowTitle(), "Settings")                 # W1
        self.assertEqual(d.ws_btn.text(), "Delete old chat folders")  # W18
        for tip in (d.agent_budget.toolTip(), d.show_cost.toolTip()):  # W19
            self.assertIn("what it would cost on the API", tip)
            self.assertNotIn("API-equivalent", tip)
        src = inspect.getsource(cfgmod.SettingsDialog)
        for old in ("Agent Settings", "Clear old chat workspaces", "API-equivalent"):
            self.assertNotIn(old, src)

    def test_about_page(self):
        d = self.dialog()
        about = d.pages.widget(4)
        self.assertTrue(about.isAncestorOf(d.version_line))
        self.assertTrue(d.version_line.text().startswith(style.PRODUCT))
        self.assertTrue(about.isAncestorOf(d.credits_btn))
        self.assertEqual(d.credits_btn.text(), "Credits and open-source licences…")
        self.assertNotIn("&", d.credits_btn.text())


class TestNoteContrast(Base):
    """#SettingsNote against the dialog, as the app draws it: the real
    Atech sheet on the application, the palette of the mode."""

    def setUp(self):
        super().setUp()
        self.pal0 = QtGui.QPalette(APP.palette())
        self.saved_pal = dict(ui_screen._SAVED)

    def tearDown(self):
        APP.setStyleSheet("")
        APP.setPalette(self.pal0)
        ui_screen._SAVED.clear()
        ui_screen._SAVED.update(self.saved_pal)
        super().tearDown()

    def note_ratio(self, m):
        with open(dark.SHEETS[m], encoding="utf-8") as fh:
            APP.setStyleSheet(fh.read())
        with mock.patch.object(style, "mode", lambda: m):
            style.apply_palette(m, force=True)
            d = self.dialog()
            d.engine_note.setText("Uses your Claude Code sign-in. Nothing to set up here.")
            d.resize(720, 560)
            d.select_page(0)
            d.show()
            pump()
            bg, fg, r = dark.text_contrast(d.engine_note)
            d.hide()
        self.assertEqual(bg, dark.hexrgb(style.tokens(m)["base"]), m)
        return r

    def test_note_reads_with_the_fallback(self):
        for m in ("light", "dark"):
            self.assertNotIn("text_2", style.tokens(m)) if "text_2" not in style.LIGHT else None
            self.assertGreaterEqual(self.note_ratio(m), 4.5, m)

    def test_note_reads_with_a_text_2_token(self):
        fake = {"light": "#5f6672", "dark": "#a0a0a0"}
        with mock.patch.dict(style.LIGHT, {"text_2": fake["light"]}), \
                mock.patch.dict(style.DARK, {"text_2": fake["dark"]}):
            for m in ("light", "dark"):
                self.assertGreaterEqual(self.note_ratio(m), 4.5, m)

    def switch_ratios(self, first, then):
        """Open Settings in `first`, then switch the app to `then` the way
        a theme change does (FreeCAD reloads its sheet, our palette
        follows) while the dialog stays open: (note, page list) ratios."""
        cur = {"m": first}

        def paint(m):
            cur["m"] = m
            with open(dark.SHEETS[m], encoding="utf-8") as fh:
                APP.setStyleSheet(fh.read())
            style.apply_palette(m, force=True)
            pump()
        with mock.patch.object(style, "mode", lambda: cur["m"]):
            paint(first)
            d = self.dialog()
            d.engine_note.setText("Uses your Claude Code sign-in. Nothing to set up here.")
            d.resize(720, 560)
            d.select_page(0)
            d.show()
            pump()
            paint(then)
            out = (dark.text_contrast(d.engine_note), item_contrast(d.nav, 1))
            d.hide()
        for bg, _fg, _r in out:
            self.assertEqual(bg, dark.hexrgb(style.tokens(then)["base"]), then)
        return [r for _bg, _fg, r in out]

    def test_theme_switch_while_open_keeps_the_text_readable(self):
        """The Appearance page switches the theme inside this dialog: its
        own sheet (note, page list) must follow (it read 1:1 before)."""
        for first, then in (("dark", "light"), ("light", "dark")):
            for r in self.switch_ratios(first, then):
                self.assertGreaterEqual(r, 4.5, (first, then, r))

    def test_sabotage_a_dialog_that_keeps_its_first_sheet(self):
        """Without restyle the note keeps the FIRST mode's secondary text
        colour on the new mode's base. Before UI-2 that colour fell back
        to the near-white `text` (1.0:1 on light); with UI-2's `text_2`
        it is a mid grey: MEASURED 2.40:1 (dark to light) and 3.26:1
        (light to dark), against 5.31 and 7.22 with restyle. So the stale
        note must fail the 4.5 bar the real case passes, and its ratio
        must be the one of the first mode's colour (the sheet was kept),
        not just any low number."""
        for first, then in (("dark", "light"), ("light", "dark")):
            with mock.patch.object(cfgmod.SettingsDialog, "restyle", lambda self: None):
                note, nav = self.switch_ratios(first, then)
            t1 = style.tokens(first)
            stale = dark.ratio(dark.hexrgb(t1.get("text_2") or t1["text"]),
                               dark.hexrgb(style.tokens(then)["base"]))
            self.assertLess(note, 3.6, (first, then, note))
            self.assertAlmostEqual(note, stale, delta=0.25, msg=(first, then, note, stale))
            self.assertLess(nav, 2.0, (first, then, nav))

    def test_the_open_page_is_marked_in_both_modes(self):
        """The selected page's row stands out from the dialog (with
        `hover` it was #f3f4f6 on #f5f5f5 in light: no visible mark)."""
        for m in ("light", "dark"):
            with open(dark.SHEETS[m], encoding="utf-8") as fh:
                APP.setStyleSheet(fh.read())
            with mock.patch.object(style, "mode", lambda m=m: m):
                style.apply_palette(m, force=True)
                d = self.dialog()
                d.resize(720, 560)
                d.select_page(2)
                d.show()
                pump()
                sel_bg = item_contrast(d.nav, 2)[0]
                other_bg = item_contrast(d.nav, 1)[0]
                d.hide()
            self.assertEqual(other_bg, dark.hexrgb(style.tokens(m)["base"]), m)
            self.assertGreaterEqual(dark.ratio(sel_bg, other_bg), 1.25,
                                    (m, sel_bg, other_bg))

    def test_the_appearance_theme_switch_restyles_the_dialog(self):
        """The direct path: the embedded panel's theme pills."""
        from acadagent import shell

        class Pills(QtCore.QObject):
            changed = QtCore.Signal(int)

        def panel(parent=None):
            w = QtWidgets.QWidget(parent)
            w.theme = Pills(w)
            return w
        calls = []
        with mock.patch.object(shell, "appearance_panel", panel):
            d = self.dialog()
        with mock.patch.object(cfgmod.SettingsDialog, "restyle",
                               lambda self: calls.append(self)):
            d.appearance.theme.changed.emit(1)
        self.assertEqual(calls, [d])

    def test_sabotage_a_dim_note_fails(self):
        with mock.patch.dict(style.LIGHT, {"text_2": style.LIGHT["dim"]}), \
                mock.patch.dict(style.DARK, {"text_2": style.DARK["dim"]}):
            for m in ("light", "dark"):
                self.assertLess(self.note_ratio(m), 4.5, m)


if __name__ == "__main__":
    unittest.main()
