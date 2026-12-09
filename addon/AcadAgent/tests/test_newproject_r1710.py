"""R1710: the New project sheet (acadagent/newproject_ui.py), headless.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_newproject_r1710 -v

    Sheet     six sections in reading order, one primary button, real radio
              buttons with names, the defaults a person in a hurry gets.
    Keys      Enter in the prompt adds a line; Ctrl+Enter starts; Esc
              cancels and keeps what was typed for the next time.
    Engine    not installed / not signed in: the primary button opens the
              setup assistant and starts nothing.
    Form      the widgets give the p2p_setup form; reference files go into
              the message the way references.find_paths reads them; too
              many modules stop the start.
    Routes    Home's Start, the chat box while Home shows, "New empty
              project", the project menu's "New project" and the chat's
              welcome "New…" open the sheet and send nothing; its primary
              button makes the project, saves setup.json with it and then
              sends the prompt (an empty prompt sends nothing).
    Mode      the project's own mode: hw_mode follows the active project's
              setup.json; the sidebar switch changes it; an old project
              follows the setting.
    Home      at 640 px (1024 x 640 with the sidebar) the page is no wider
              than the view, so Start is not cut off.

Each block has a sabotage test. HOME, the settings and the taste file are
temp folders; no engine check runs (RUN_CHECK False).
"""
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import test_chat_robustness as tcr  # noqa: E402,F401  (sets HOME, Qt, settings)

ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
if KIT not in sys.path:
    sys.path.insert(0, KIT)
_TASTE = tempfile.mkdtemp(prefix="r1710_taste_")
os.environ["ATECH_TASTE_FILE"] = os.path.join(_TASTE, "taste.json")

from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

from acadagent import hw_mode, newproject_ui as N, style, style_ui  # noqa: E402
import p2p_setup as P  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
N.NewProjectSheet.RUN_CHECK = False

BANNED = ("level", "intent", "workspace", "xhigh", ".py", ".json", "model.py",
          "setup.json", "brief")


def pump(ms=30):
    end = QtCore.QDeadlineTimer(ms)
    while not end.hasExpired():
        APP.processEvents(QtCore.QEventLoop.AllEvents, 10)


class Case(unittest.TestCase):
    def setUp(self):
        N._DRAFT["form"] = None
        style_ui.set_home_choice(style_ui.UNSET)
        self.started = []

    def tmp(self):
        d = tempfile.mkdtemp(prefix="r1710_")
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def sheet(self, text="", engine=N.READY, form=None):
        d = N.NewProjectSheet(None, text=text, form=form, engine=engine,
                              on_start=lambda m, f: self.started.append((m, f)) or "DOC")
        self.addCleanup(d.deleteLater)
        d.show()
        pump()
        return d


# ------------------------------------------------------------- the sheet
class TestSheet(Case):
    def test_sections_in_reading_order(self):
        d = self.sheet("a lamp")
        keys = list(d.sections)
        self.assertEqual(keys, ["what", "out", "look", "size", "parts", "before"])
        ys = [d.sections[k].mapTo(d.inner, QtCore.QPoint(0, 0)).y() for k in keys]
        self.assertEqual(ys, sorted(ys))
        heads = [d.sections[k].head.text() for k in keys]
        self.assertEqual(heads, ["What are you making?", "What should come out?",
                                 "Look", "Size", "Parts and printing", "Before it builds"])

    def test_one_primary(self):
        d = self.sheet("a lamp")
        prim = [b for b in d.findChildren(QtWidgets.QAbstractButton)
                if b.property("variant") == "primary"]
        self.assertEqual(prim, [d.go])
        self.assertEqual(d.go.text(), "Start designing")
        self.assertEqual(d.cancel_btn.text(), "Cancel")

    def test_defaults(self):
        d = self.sheet("a lamp")
        self.assertEqual(d.value(), dict(P.default(), prompt="a lamp"))
        self.assertTrue(d.card_product.radio.isChecked())
        self.assertTrue(d.card_ask.radio.isChecked())
        self.assertTrue(d.size_radios["auto"].isChecked())
        self.assertTrue(d.mod_radios["auto"].isChecked())
        self.assertTrue(d.mod_grid.isHidden())
        self.assertTrue(d.custom_box.isHidden())
        self.assertEqual(d.printer.currentData(), "any")
        self.assertEqual(d.printer.currentText(), "Any printer")

    def test_real_radio_buttons_with_names(self):
        d = self.sheet()
        for r in (d.card_product.radio, d.card_cad.radio, d.card_ask.radio,
                  d.card_build.radio, *d.size_radios.values(),
                  *d.mod_radios.values(), *d.mat_radios.values()):
            self.assertIsInstance(r, QtWidgets.QRadioButton)
            self.assertTrue(r.accessibleName(), r.objectName())
        self.assertEqual(d.card_product.radio.accessibleDescription(),
                         N.TEXT["product_line"])
        for sp in list(d.mod_spins.values()) + d.size_spins:
            self.assertTrue(sp.accessibleName())
        self.assertEqual(d.prompt.accessibleName(), "What are you making?")

    def test_a_click_on_the_card_picks_it(self):
        d = self.sheet()
        QtTest.QTest.mouseClick(d.card_cad, QtCore.Qt.LeftButton,
                                pos=QtCore.QPoint(d.card_cad.width() - 8,
                                                  d.card_cad.height() - 8))
        self.assertTrue(d.card_cad.radio.isChecked())
        self.assertEqual(d.card_cad.property("checked"), "true")
        self.assertEqual(d.card_product.property("checked"), "false")

    def test_cad_only_hides_the_modules(self):
        d = self.sheet("a phone stand")
        d.card_cad.radio.setChecked(True)
        self.assertTrue(d.modules_box.isHidden())
        self.assertEqual(d.sections["parts"].head.text(), "Printing")
        self.assertFalse(d.printer.isHidden(), "the printer is asked either way")
        self.assertEqual(d.value()["mode"], "cad")

    def test_plain_words(self):
        for key, t in N.TEXT.items():
            low = t.lower()
            for w in BANNED:
                self.assertNotIn(w, low, key)
            self.assertNotIn("...", t, key)
        d = self.sheet()
        for lab in d.findChildren(QtWidgets.QLabel):
            for w in ("intent", "workspace", "xhigh", ".py"):
                self.assertNotIn(w, lab.text().lower())
        names = [d.mod_spins[k].accessibleName() for k in d.mod_spins]
        self.assertFalse([n for n in names if "_" in n], "plain names, not ids")

    def test_tab_order_follows_the_reading_order(self):
        d = self.sheet("a lamp")
        chain, w = [], d.prompt
        for _ in range(400):
            chain.append(w)
            w = w.nextInFocusChain()
            if w is d.prompt:
                break
        first_chip = list(d.chips.chips().values())[0]
        order = [d.prompt, d.attach_btn, d.card_product.radio, first_chip,
                 d.size_radios["auto"], d.mod_radios["auto"], d.printer,
                 d.card_ask.radio, d.cancel_btn, d.go]
        idx = [chain.index(x) for x in order]
        self.assertEqual(idx, sorted(idx))

    def test_fits_the_small_screen(self):
        d = N.NewProjectSheet(None, text="a lamp", engine=N.READY)
        self.addCleanup(d.deleteLater)
        got = style.fit_to_screen(d, N.WIDTH, N.HEIGHT,
                                  avail=QtCore.QRect(0, 0, 1024, 640))
        self.assertLessEqual(got[0], 1024 - 80)
        self.assertLessEqual(got[1], 640 - 80)
        self.assertGreaterEqual(d.minimumSizeHint().height(), 0)
        self.assertLessEqual(d.minimumSizeHint().height(), 640 - 80,
                             "the body scrolls; head and foot stay")


# ------------------------------------------------------------------ keys
class TestKeys(Case):
    def test_enter_adds_a_line_ctrl_enter_starts(self):
        d = self.sheet("a lamp")
        d.prompt.setFocus()
        QtTest.QTest.keyClick(d.prompt, QtCore.Qt.Key_Return)
        self.assertEqual(self.started, [])
        self.assertIn("\n", d.prompt.toPlainText())
        QtTest.QTest.keyClick(d.prompt, QtCore.Qt.Key_Return, QtCore.Qt.ControlModifier)
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.started[0][0], "a lamp")

    def test_enter_in_a_line_box_does_not_start(self):
        style_ui.set_home_choice(style_ui._S().from_preset("retro"))
        d = self.sheet("a lamp")
        d.front.setFocus()
        QtTest.QTest.keyClick(d.front, QtCore.Qt.Key_Return)
        QtTest.QTest.keyClick(d.size_spins[0], QtCore.Qt.Key_Enter)
        self.assertEqual(self.started, [])
        self.assertTrue(d.isVisible())

    def test_sabotage_a_default_button_would_start_on_enter(self):
        d = self.sheet("a lamp")
        d.go.setDefault(True)
        d.front.setFocus()
        # with our keyPressEvent the dialog swallows it even then
        QtTest.QTest.keyClick(d.front, QtCore.Qt.Key_Return)
        self.assertEqual(self.started, [])
        # and QDialog's own handling (what we replace) would press it
        QtWidgets.QDialog.keyPressEvent(d, QtGui.QKeyEvent(
            QtCore.QEvent.KeyPress, QtCore.Qt.Key_Return, QtCore.Qt.NoModifier))
        self.assertEqual(len(self.started), 1)

    def test_esc_keeps_what_was_typed(self):
        got = []
        d = self.sheet("a lamp")
        d.cancelled.connect(got.append)
        d.card_cad.radio.setChecked(True)
        d.size_radios["pocket"].setChecked(True)
        QtTest.QTest.keyClick(d, QtCore.Qt.Key_Escape)
        self.assertFalse(d.isVisible())
        self.assertEqual(got, ["a lamp"])
        self.assertEqual(self.started, [])
        again = N.NewProjectSheet(None, text="", form=N._draft_for(""), engine=N.READY)
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.prompt.toPlainText(), "a lamp")
        self.assertEqual(again.value()["mode"], "cad")
        self.assertEqual(again.value()["size"]["kind"], "pocket")
        self.assertIsNone(N._draft_for("something else"), "another prompt starts fresh")

    def test_start_forgets_the_draft(self):
        d = self.sheet("a lamp")
        d.reject()
        self.assertIsNotNone(N._DRAFT["form"])
        d2 = self.sheet("a lamp", form=N._draft_for("a lamp"))
        d2.start()
        self.assertIsNone(N._DRAFT["form"])


# ---------------------------------------------------------------- engine
class TestEngine(Case):
    def test_not_installed_leads_to_setup(self):
        d = self.sheet("a lamp", engine=N.MISSING)
        self.assertEqual(d.go.text(), "Set up the AI engine…")
        self.assertEqual(d.engine_line.text(), "The AI engine is not installed yet.")
        self.assertEqual(d.engine_line.property("textRole"), "fail")
        with mock.patch.object(N.NewProjectSheet, "open_engine_setup",
                               return_value="SETUP") as op:
            self.assertEqual(d.primary(), "SETUP")
        op.assert_called_once()
        self.assertEqual(self.started, [])
        self.assertTrue(d.isVisible(), "the sheet stays, with what was typed")

    def test_not_signed_in(self):
        d = self.sheet("a lamp", engine=N.SIGNIN)
        self.assertEqual(d.go.text(), "Sign in to the AI engine…")
        d.set_engine(N.READY)
        self.assertEqual(d.go.text(), "Start designing")
        self.assertEqual(d.engine_line.text(), "The AI engine is ready.")

    def test_checking_does_not_block(self):
        d = self.sheet("a lamp", engine=N.CHECKING)
        self.assertTrue(d.go.isEnabled())
        self.assertEqual(d.go.text(), "Start designing")

    def test_states_from_checks(self):
        from acadagent import setup_check as sc
        mk = lambda e, s: [sc._check("engine", e, ""), sc._check("signin", s, "")]
        self.assertEqual(N.engine_state(mk("PASS", "PASS")), N.READY)
        self.assertEqual(N.engine_state(mk("MISSING", "SKIPPED")), N.MISSING)
        self.assertEqual(N.engine_state(mk("PASS", "MISSING")), N.SIGNIN)
        self.assertEqual(N.engine_state(mk("PASS", "UNKNOWN")), N.UNKNOWN)
        self.assertEqual(N.engine_state(None), N.UNKNOWN)

    def test_sabotage_a_ready_engine_starts(self):
        d = self.sheet("a lamp", engine=N.READY)
        d.primary()
        self.assertEqual(len(self.started), 1)


# ------------------------------------------------------------------ form
class TestForm(Case):
    def test_choices_make_the_form(self):
        d = self.sheet("a lamp")
        d.size_radios["custom"].setChecked(True)
        self.assertFalse(d.custom_box.isHidden())
        d.size_spins[0].setValue(150)
        d.size_spins[2].setValue(80)
        d.mod_radios["pick"].setChecked(True)
        self.assertFalse(d.mod_grid.isHidden())
        d.mod_spins["button"].setValue(2)
        d.printer.setCurrentIndex(d.printer.findData("a1mini"))
        d.mat_radios["PETG"].setChecked(True)
        d.card_build.radio.setChecked(True)
        v = d.value()
        self.assertEqual(v["size"], {"kind": "custom", "mm": [150, 0, 80]})
        self.assertEqual(v["modules"], [{"module": "button", "count": 2}])
        self.assertEqual((v["printer"], v["material"], v["ask_first"]),
                         ("a1mini", "PETG", False))
        d.load(v)
        self.assertEqual(d.value(), v, "load() puts a form back")

    def test_too_many_modules_stop_the_start(self):
        d = self.sheet("a lamp")
        d.mod_radios["pick"].setChecked(True)
        self.assertFalse(d.go.isEnabled(), "nothing picked")
        d.mod_spins["light"].setValue(12)
        self.assertTrue(d.go.isEnabled())
        d.mod_spins["speaker"].setValue(2)
        self.assertFalse(d.go.isEnabled())
        self.assertFalse(d.problem_line.isHidden())
        self.assertIn("room for", d.problem_line.text())
        self.assertIsNone(d.start())
        self.assertEqual(self.started, [])
        d.mod_radios["auto"].setChecked(True)
        self.assertTrue(d.go.isEnabled(), "the agent chooses: no problem")

    def test_reference_files_go_with_the_message(self):
        from acadagent import references
        folder = self.tmp()
        pic = os.path.join(folder, "my sketch.png")
        step = os.path.join(folder, "base.step")
        other = os.path.join(folder, "notes.txt")
        for p in (pic, step, other):
            with open(p, "wb") as fh:
                fh.write(b"x")
        d = self.sheet("a lamp like this")
        self.assertEqual(d.add_files([pic, step, other, pic]), [pic, step])
        self.assertEqual(d.refs(), [pic, step])
        self.assertFalse(d.refs_box.isHidden())
        msg = d.message()
        self.assertTrue(msg.startswith("a lamp like this"))
        self.assertEqual(references.find_paths(msg), [pic, step])
        self.assertEqual(d.value()["references"], [pic, step])
        d.remove_file(pic)
        self.assertEqual(references.find_paths(d.message()), [step])
        d.remove_file(step)
        self.assertEqual(d.message(), "a lamp like this")
        self.assertTrue(d.refs_box.isHidden())

    def test_empty_prompt_makes_an_empty_project(self):
        d = self.sheet("")
        self.assertEqual(d.go.text(), "Create empty project")
        d.prompt.setPlainText("a box")
        self.assertEqual(d.go.text(), "Start designing")

    def test_look_follows_the_home_choice(self):
        d = self.sheet("a lamp")
        self.assertTrue(d.colours_box.isHidden(), "Agent's choice: no colours")
        d.chips.chips()["preset_retro"].click()
        self.assertFalse(d.colours_box.isHidden())
        self.assertEqual(style_ui.home_choice()["preset"], "retro")
        sw = d.palettes.swatches()
        self.assertEqual(len(sw), 3)
        sw[1].click()
        self.assertEqual(style_ui.home_choice()["palette"]["name"],
                         sw[1].text())
        d.front.setText("")
        QtTest.QTest.keyClicks(d.front, "LEO")
        self.assertEqual(style_ui.home_choice()["personal"]["text"], "LEO")
        self.assertIn("radio", d.look_line.text().lower())
        # every look is offered, with no "Style:" label (the heading says it)
        keys = d.chips.chips()
        for pid in style_ui._S().PRESET_IDS:
            self.assertIn("preset_" + pid, keys)
        labels = [w.text() for w in d.chips.findChildren(QtWidgets.QLabel)]
        self.assertNotIn("Style:", labels)


# ---------------------------------------------------------------- routes
class FakeDoc(object):
    def __init__(self, name):
        self.Name = name
        self.Label = name
        self.FileName = ""
        self.Uid = "uid-" + name
        self.AtechProjectId = "uid-" + name


class FakePanel(object):
    def __init__(self, root):
        self.root = root
        self._docs = {}
        self.asked = []

    def _state_for(self, doc):
        key = doc.AtechProjectId
        if key not in self._docs:
            ws = os.path.join(self.root, key)
            os.makedirs(ws, exist_ok=True)
            self._docs[key] = types.SimpleNamespace(ws=ws, key=key)
        return self._docs[key]

    def ask(self, text):
        self.asked.append(text)

    def _active_document(self):
        return None


class TestRoutes(Case):
    def setUp(self):
        super().setUp()
        from acadagent import projects_store, shell
        self.shell, self.ps = shell, projects_store
        self.root = self.tmp()
        self.panel = FakePanel(self.root)
        self.made = []

        def create_project(name, folder):
            doc = FakeDoc("P%d" % len(self.made))
            doc.Label = name
            self.made.append(doc)
            return doc
        for obj, name, value in (
                (projects_store, "ensure_projects_dir", lambda: self.root),
                (projects_store, "create_project", create_project),
                (projects_store, "request_save", lambda doc: True),
                (shell, "_leave_home", lambda: None),
                (shell, "show_chat", lambda: self.panel),
                (shell, "chat_panel", lambda: self.panel),
                (shell, "_mw_or_none", lambda: None),
                (QtCore.QTimer, "singleShot", lambda _ms, fn: fn())):
            p = mock.patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.close_sheets)

    @staticmethod
    def close_sheets():
        for d in list(N._OPEN):
            try:
                d._done = True
                d.close()
            except RuntimeError:
                pass
        N._OPEN[:] = []

    def open_sheet(self):
        d = N.current()
        self.assertIsNotNone(d, "the New project sheet is open")
        d.set_engine(N.READY)
        return d

    def test_start_from_prompt_opens_the_sheet_and_sends_nothing(self):
        out = self.shell.start_from_prompt("a desk buddy that beeps")
        d = self.open_sheet()
        self.assertIs(out, d)
        self.assertEqual(self.made, [], "no project before the button")
        self.assertEqual(self.panel.asked, [])
        self.assertEqual(d.prompt.toPlainText(), "a desk buddy that beeps")
        d.size_radios["pocket"].setChecked(True)
        d.card_cad.radio.setChecked(True)
        doc = d.primary()
        self.assertIs(doc, self.made[0])
        self.assertEqual(self.panel.asked, ["a desk buddy that beeps"])
        ws = self.panel._state_for(doc).ws
        s = P.load(ws)
        self.assertEqual((s["mode"], s["size"]["kind"]), ("cad", "pocket"))
        self.assertTrue(s["from_sheet"])

    def test_the_setup_is_saved_before_the_prompt_is_sent(self):
        seen = []
        self.panel.ask = lambda text: seen.append(
            os.path.isfile(os.path.join(self.panel._state_for(self.made[0]).ws,
                                        "setup.json")))
        self.shell.start_from_prompt("a lamp that glows")
        self.open_sheet().primary()
        self.assertEqual(seen, [True])

    def test_home_start(self):
        home = self.shell.HomeView()
        self.addCleanup(home.deleteLater)
        home.prompt.setText("a robot that follows my cat")
        home.make_it()
        d = self.open_sheet()
        self.assertEqual(home.prompt.text(), "a robot that follows my cat",
                         "the box keeps it until the project starts")
        d.primary()
        self.assertEqual(home.prompt.text(), "")
        self.assertEqual(self.panel.asked, ["a robot that follows my cat"])

    def test_home_cancel_gives_the_text_back(self):
        home = self.shell.HomeView()
        self.addCleanup(home.deleteLater)
        home.prompt.setText("a lamp")
        home.make_it()
        d = self.open_sheet()
        d.prompt.setPlainText("a lamp for my desk")
        d.reject()
        self.assertEqual(home.prompt.text(), "a lamp for my desk")
        self.assertEqual(self.made, [])

    def test_new_empty_project(self):
        self.shell._new_project()
        d = self.open_sheet()
        self.assertEqual(d.prompt.toPlainText(), "")
        self.assertEqual(d.go.text(), "Create empty project")
        d.card_cad.radio.setChecked(True)
        doc = d.primary()
        self.assertIs(doc, self.made[0])
        self.assertTrue(doc.Label.startswith("Untitled"))
        self.assertEqual(self.panel.asked, [], "nothing is sent")
        self.assertEqual(P.load(self.panel._state_for(doc).ws)["mode"], "cad")

    def test_home_buttons_and_card_route_to_the_sheet(self):
        home = self.shell.HomeView()
        self.addCleanup(home.deleteLater)
        for b in (home.btn_new, home.new_card):
            with mock.patch.object(self.shell, "open_new_project",
                                   return_value="SHEET") as op:
                b.clicked.emit()
            op.assert_called_once_with("")
        self.assertTrue(home.btn_new.text().endswith("…"))

    def test_welcome_new_routes_to_the_sheet(self):
        from acadagent import panel as Pmod
        fake = mock.Mock(window=lambda: None, refresh_doc_pill=lambda: None)
        with mock.patch.object(self.shell, "open_new_project",
                               return_value="SHEET") as op, \
                mock.patch.dict(sys.modules, {"FreeCAD": None}):
            Pmod.AgentPanel._on_new_document(fake)
        op.assert_called_once()
        acts = Pmod.AgentPanel._nodoc_actions(mock.Mock(_crane_available=lambda: False))
        self.assertEqual(acts[0][0], "New…")

    def test_the_tour_routes_through_start_from_prompt(self):
        from acadagent import onboarding
        src = onboarding.GuideDialog.make_it
        import inspect
        self.assertIn("shell.start_from_prompt(text)", inspect.getsource(src))

    def test_sabotage_without_the_sheet_the_project_starts_at_once(self):
        with mock.patch.object(self.shell, "open_new_project", return_value=None):
            doc = self.shell.start_from_prompt("a lamp that glows")
        self.assertIs(doc, self.made[0])
        self.assertEqual(self.panel.asked, ["a lamp that glows"],
                         "the fallback is today's path: a failure never stops a start")

    def test_a_failing_setup_never_stops_the_start(self):
        with mock.patch.object(N, "on_project_started", side_effect=RuntimeError("x")):
            self.shell.start_from_prompt("a lamp that glows")
            self.open_sheet().primary()
        self.assertEqual(self.panel.asked, ["a lamp that glows"])


# ------------------------------------------------- Home in a small window
class TestHomeFits(Case):
    """1024 x 640 with the 380 px sidebar leaves Home about 640 px: the page
    must not be wider (it was 763: Start was cut off)."""

    def home_min(self, width=640, sabotage=False):
        from acadagent import shell
        style.load_fonts()
        h = shell.HomeView()
        self.addCleanup(h.deleteLater)
        h.restyle()
        if sabotage:
            h.credit.setWordWrap(False)
        h.resize(width, 600)
        h.show()
        pump(60)
        return h, h.inner.minimumSizeHint().width()

    def test_the_page_fits_640(self):
        h, w = self.home_min()
        self.assertLessEqual(w, 640)
        self.assertEqual(h.byo_layout.direction(), QtWidgets.QBoxLayout.TopToBottom)
        self.assertTrue(all(c.minimumWidth() < h.HOW_W for c in h.how_cards))
        h.resize(1100, 600)
        pump(60)
        self.assertEqual(h.byo_layout.direction(), QtWidgets.QBoxLayout.LeftToRight)
        self.assertTrue(all(c.minimumWidth() == h.HOW_W for c in h.how_cards))

    def test_sabotage_the_credit_line_unwrapped(self):
        _h, w = self.home_min(sabotage=True)
        self.assertGreater(w, 640)


# ------------------------------------------------------- the project's mode
class TestProjectMode(Case):
    def setUp(self):
        super().setUp()
        from acadagent import shell
        self.shell = shell
        self.root = self.tmp()
        self.panel = FakePanel(self.root)
        self.doc = FakeDoc("A")
        self.fc = types.SimpleNamespace(ActiveDocument=self.doc)
        for obj, name, value in ((shell, "chat_panel", lambda: self.panel),
                                 (N, "_active_doc", lambda: self.fc.ActiveDocument)):
            p = mock.patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        self._env = os.environ.pop(hw_mode.ENV, None)
        self.addCleanup(self.restore_env)
        N.install()
        self.addCleanup(hw_mode.set_project_source, None)

    def restore_env(self):
        if self._env is not None:
            os.environ[hw_mode.ENV] = self._env

    def test_the_active_project_decides(self):
        cfg = {hw_mode.KEY: "electronics"}
        self.assertIsNone(hw_mode.project_mode(), "an old project: no mode of its own")
        self.assertEqual(hw_mode.get(cfg), "electronics")
        P.save({"mode": "cad"}, self.panel._state_for(self.doc).ws)
        self.assertEqual(hw_mode.get(cfg), "cad_only")
        self.fc.ActiveDocument = FakeDoc("B")
        self.assertEqual(hw_mode.get(cfg), "electronics", "another project")
        self.fc.ActiveDocument = None
        self.assertEqual(hw_mode.get({hw_mode.KEY: "cad_only"}), "cad_only")

    def test_the_switch_changes_the_open_project(self):
        cfg = {hw_mode.KEY: "electronics"}
        with mock.patch.object(hw_mode, "set") as glob:
            self.assertTrue(self.shell._set_project_mode("cad_only"))
        glob.assert_not_called()
        s = P.load(self.panel._state_for(self.doc).ws)
        self.assertEqual(s["mode"], "cad")
        self.assertFalse(s["from_sheet"], "only the mode: the brief ignores it")
        self.assertEqual(hw_mode.get(cfg), "cad_only")
        self.fc.ActiveDocument = None
        self.assertFalse(self.shell._set_project_mode("cad_only"),
                         "no project: the switch stores the setting")

    def test_the_mode_comes_back_from_the_file(self):
        import json
        import zipfile
        from acadagent import projects_store as ps
        f = os.path.join(self.root, "saved.FCStd")
        with zipfile.ZipFile(f, "w") as zf:
            zf.writestr(ps.CHAT_FILES + "setup.json", json.dumps({"mode": "cad"}))
        doc = FakeDoc("C")
        doc.FileName = f
        self.fc.ActiveDocument = doc
        self.assertEqual(hw_mode.get({}), "cad_only", "no chat yet: read from the file")

    def test_sabotage_without_the_source_the_setting_rules(self):
        P.save({"mode": "cad"}, self.panel._state_for(self.doc).ws)
        hw_mode.set_project_source(None)
        self.assertEqual(hw_mode.get({hw_mode.KEY: "electronics"}), "electronics")


if __name__ == "__main__":
    unittest.main()
