"""R1591: the reserved slots hold the REAL widgets of the other areas
(INT-C1), headless, with the providers imported as in the app
(ATECH_UI_PROVIDERS=1, the taste file and HOME in a temp folder).

    Home      HomeStyleSlot holds STYLE's HomeStyleChips, HomeSetupSlot
              holds PACKAGING's SuHomeChips; the chip row gets the whole
              width, a bare button is left-aligned (it does not fill it).
    Composer  ComposerStyleSlot holds ComposerStyleBar.
    Settings  SettingsStyleSlot holds StyleTastePicker; SettingsUpdatesSlot
              and SettingsAgentSlot are not empty.
    Routing   the Home chip "Retro" picked, then a message sent from the
              sidebar composer while Home shows (no document): the real
              shell.start_from_prompt opens the New project sheet (R1710),
              its button makes the project and STYLE's hook
              writes style.json (preset retro) in the new chat's workspace
              before the (fake) ask.

Sabotage: with ATECH_UI_PROVIDERS=0 the same slots stay empty (so the
checks above read the real providers, not something left registered), and
a style.json is not written without the chip.

Each case imports the providers afresh: their registrations, the
"already tried" set of ui_slots and the provider modules are dropped first.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_slots_wired_r1591 -v
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import test_chat_robustness as tcr  # noqa: E402  (sets HOME, Qt, settings)
import test_ws_chat_panel as twp  # noqa: E402

from PySide6 import QtCore, QtWidgets  # noqa: E402

import acadagent  # noqa: E402
from acadagent import capture, panel, ui_slots  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
_TASTE = tempfile.mkdtemp(prefix="r1591_taste_")


def fresh_providers(flag):
    """Forget every registration and provider import, then set
    ATECH_UI_PROVIDERS to `flag`: the next fill() imports the providers
    (and they register) only when the flag allows it."""
    for reg in (ui_slots._WIDGETS, ui_slots._ACTIONS):
        for slot in reg:
            reg[slot].clear()
    ui_slots._TRIED.clear()
    for name in ui_slots.PROVIDERS:
        sys.modules.pop(name, None)
        short = name.rsplit(".", 1)[-1]
        if hasattr(acadagent, short):
            delattr(acadagent, short)
    os.environ["ATECH_UI_PROVIDERS"] = flag


def mine(container):
    """The live widgets ui_slots.fill put in `container`."""
    return [w for w in getattr(container, ui_slots._MINE, ())
            if ui_slots._alive(w)]


def names(container):
    return [w.objectName() for w in mine(container)]


class Providers(object):
    FLAG = "1"

    def use_providers(self):
        old = os.environ.get("ATECH_UI_PROVIDERS")

        def restore():
            fresh_providers(old if old is not None else "")
            if old is None:
                os.environ.pop("ATECH_UI_PROVIDERS", None)
        self.addCleanup(restore)
        fresh_providers(self.FLAG)


# ------------------------------------------------------------------ Home
class TestHomeSlots(Providers, unittest.TestCase):

    def setUp(self):
        self.use_providers()
        from acadagent import shell
        self.shell = shell
        self.h = shell.HomeView()
        self.h.resize(1000, 800)
        self.addCleanup(self.h.deleteLater)

    def test_real_style_chips_and_setup_chips(self):
        self.assertEqual(names(self.h.style_slot), ["HomeStyleChips"])
        self.assertEqual(names(self.h.setup_slot), ["SuHomeChips"])
        chips = self.h.style_slot.findChild(QtWidgets.QWidget, "HomeStyleChips")
        self.assertIn("preset_retro", chips.chips())
        self.assertFalse(self.h.style_slot.isHidden(), "the chips show")

    def test_the_style_chips_get_the_whole_row(self):
        # R1590 after-shots: aligned left, the wrapping chip row shrank to
        # one 32 px column and cut every chip
        self.h.show()
        APP.processEvents()
        chips = self.h.style_slot.findChild(QtWidgets.QWidget, "HomeStyleChips")
        self.assertGreater(self.h.style_slot.width(), 200)   # beside the mode switch
        self.assertGreater(chips.width(), self.h.style_slot.width() - 4)
        for c in chips.chips().values():
            if c.isVisible():
                vis = c.visibleRegion().boundingRect()
                self.assertGreaterEqual(vis.width(), c.width() - 1, c.text())

    def test_a_bare_button_is_left_aligned(self):
        # what a provider gets in a Home slot: its own width, at the left
        b = QtWidgets.QPushButton("Finish setup (2 left)")
        ui_slots.register("home.setup", "zz_r1591", lambda parent: b)
        self.addCleanup(ui_slots._WIDGETS["home.setup"].pop, "zz_r1591", None)
        ui_slots.fill("home.setup", self.h.setup_slot)
        self.assertIn(b, mine(self.h.setup_slot))
        self.h.show()
        APP.processEvents()
        self.assertGreater(self.h.setup_slot.width(), 400)
        self.assertLess(b.width(), self.h.setup_slot.width() // 2)
        self.assertEqual(b.x(), 0)

    def test_sabotage_aligned_chips_shrink_to_one_column(self):
        # what the first R1590 fill did with the chip row
        chips = self.h.style_slot.findChild(QtWidgets.QWidget, "HomeStyleChips")
        lay = self.h.style_slot.layout()
        lay.removeWidget(chips)
        lay.addWidget(chips, 0, ui_slots.HOME_ALIGN)
        self.h.show()
        APP.processEvents()
        self.assertLess(chips.width(), self.h.style_slot.width() // 2)

    def test_sabotage_without_the_alignment_it_fills_the_row(self):
        b = QtWidgets.QPushButton("Finish setup (2 left)")
        lay = self.h.setup_slot.layout()
        for w in mine(self.h.setup_slot):
            lay.removeWidget(w)
            w.hide()
        lay.addWidget(b)
        self.h.setup_slot.show()
        self.h.show()
        APP.processEvents()
        self.assertGreater(b.width(), self.h.setup_slot.width() - 4)


class TestHomeSlotsSabotage(TestHomeSlots):
    FLAG = "0"

    def test_real_style_chips_and_setup_chips(self):
        self.assertEqual(names(self.h.style_slot), [])
        self.assertEqual(names(self.h.setup_slot), [])
        self.assertTrue(self.h.style_slot.isHidden())

    def test_a_bare_button_is_left_aligned(self):
        pass

    def test_the_style_chips_get_the_whole_row(self):
        self.assertIsNone(self.h.style_slot.findChild(QtWidgets.QWidget, "HomeStyleChips"))

    def test_sabotage_aligned_chips_shrink_to_one_column(self):
        pass

    def test_sabotage_without_the_alignment_it_fills_the_row(self):
        pass


# -------------------------------------------------------------- Settings
class TestSettingsSlots(Providers, unittest.TestCase):

    def dialog(self):
        from acadagent import settings as S
        d = S.SettingsDialog()
        self.addCleanup(d.deleteLater)
        return d

    def slot(self, d, name):
        c = d.findChild(QtWidgets.QWidget, name)
        self.assertIsNotNone(c, name)
        return c

    def test_settings_rows_are_the_real_ones(self):
        self.use_providers()
        d = self.dialog()
        style_slot = self.slot(d, "SettingsStyleSlot")
        self.assertIsNotNone(style_slot.findChild(QtWidgets.QWidget, "StyleTastePicker"))
        self.assertTrue(mine(self.slot(d, "SettingsUpdatesSlot")))
        self.assertTrue(mine(self.slot(d, "SettingsAgentSlot")))
        self.assertTrue(mine(self.slot(d, "SettingsSetupSlot")))

    def test_sabotage_no_providers_no_rows(self):
        self.FLAG = "0"
        self.use_providers()
        d = self.dialog()
        for name in ("SettingsStyleSlot", "SettingsUpdatesSlot",
                     "SettingsAgentSlot", "SettingsSetupSlot"):
            self.assertEqual(mine(self.slot(d, name)), [], name)
        self.assertIsNone(d.findChild(QtWidgets.QWidget, "StyleTastePicker"))


# ------------------------------------------------- composer and routing
class PanelWithProviders(Providers, twp.Case):

    def setUp(self):
        self.use_providers()
        super().setUp()


class TestComposerSlot(PanelWithProviders):

    def test_the_style_bar_is_in_the_composer_slot(self):
        self.assertEqual(names(self.p.style_slot), ["ComposerStyleBar"])

    def test_the_bar_repaints_with_the_panel(self):
        # R1590: the bar carries its own sheet; panel.restyle reaches it
        bar = mine(self.p.style_slot)[0]
        seen = []
        self.patch(bar, "restyle", lambda: seen.append(1))
        self.p.restyle()
        self.assertEqual(seen, [1])


class TestComposerSlotSabotage(PanelWithProviders):
    FLAG = "0"

    def test_the_style_bar_is_in_the_composer_slot(self):
        self.assertEqual(names(self.p.style_slot), [])
        self.assertTrue(self.p.style_slot.isHidden())


class TestHomeChipThenSidebarSend(PanelWithProviders):
    """The Retro chip on Home, then a message from the sidebar composer
    while Home shows: the project gets style.json with Retro."""

    TEXT = "a 60 x 40 x 20 mm box with a lid"

    def setUp(self):
        super().setUp()
        from acadagent import projects_store, shell
        self.shell = shell
        self.folder = tempfile.mkdtemp(prefix="r1591_projects_")
        self.asked = []
        made = []

        def create_project(name, folder):
            doc = self.fc.add(twp._Doc(name, "uid-r1591-%d" % len(made)))
            self.fc.mod.ActiveDocument = doc
            made.append(doc)
            return doc
        self.made = made
        self.patch(projects_store, "ensure_projects_dir", lambda: self.folder)
        self.patch(projects_store, "create_project", create_project)
        self.patch(shell, "_leave_home", lambda: None)
        self.patch(shell, "show_chat", lambda: self.p)
        self.patch(shell, "chat_panel", lambda: self.p)
        self.patch(self.p, "ask", lambda text: self.asked.append(text))
        from acadagent import newproject_ui
        self.patch(newproject_ui.NewProjectSheet, "RUN_CHECK", False)
        self.home = shell.HomeView()
        self.addCleanup(self.home.deleteLater)

    def send_from_sidebar(self):
        self.assertIsNone(self.fc.mod.ActiveDocument)
        self.p.set_home_shown(True)
        self.p.input.setPlainText(self.TEXT)
        self.p._on_send()
        # R1710: the New project sheet opens with the message in it; its
        # primary button starts the project
        from acadagent import newproject_ui
        sheet = newproject_ui.current()
        self.assertIsNotNone(sheet, "the New project sheet opened")
        self.assertEqual(self.asked, [], "nothing sent before the sheet's button")
        self.assertEqual(sheet.prompt.toPlainText(), self.TEXT)
        sheet.set_engine(newproject_ui.READY)
        sheet.primary()
        deadline = QtCore.QDeadlineTimer(5000)
        while not self.asked and not deadline.hasExpired():
            APP.processEvents(QtCore.QEventLoop.AllEvents, 50)
        self.assertEqual(self.asked, [self.TEXT], "the fake ask got the message")
        self.assertEqual(len(self.made), 1, "one project was made")
        return self.p._state_for(self.made[0])

    def test_retro_chip_then_sidebar_send_writes_style_json(self):
        chips = self.home.style_slot.findChild(QtWidgets.QWidget, "HomeStyleChips")
        self.assertIsNotNone(chips, "the real Home chips")
        chips.chips()["preset_retro"].click()
        st = self.send_from_sidebar()
        path = os.path.join(st.ws, "style.json")
        self.assertTrue(os.path.isfile(path), path)
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        self.assertEqual(d.get("preset"), "retro", d)
        # the chip was used once: Home starts over
        self.assertTrue(chips.chips()["agent"].isChecked())

    def test_sabotage_no_chip_no_style_json(self):
        st = self.send_from_sidebar()
        self.assertFalse(os.path.isfile(os.path.join(st.ws, "style.json")))


class TestFirstSendFromHomeKeepsTheNotice(PanelWithProviders):
    """R1590 (UI-6 run 6, MEASURED): on a new install Home's Start sent
    while the chat still showed Home's transcript. The data notice came up
    there, the next document poll switched to the new project's chat, and
    the notice and the message went with Home's transcript: an empty chat,
    nothing sent. Now the send follows the new document first."""

    TEXT = "a 60 x 40 x 20 mm box with a lid"

    def setUp(self):
        super().setUp()
        from acadagent import engine, settings as cfgmod
        self.patch(engine, "is_cli", lambda: True)
        cfgmod.update(privacy_ack=1)            # an old acknowledgement: asks again
        self.assertFalse(cfgmod.privacy_acknowledged())
        self.p._privacy_ok = False
        self.p.refresh_doc_pill(force=True)     # Home: no document on screen
        doc = self.fc.add(twp._Doc("Box", "uid-r1590-first"))
        self.fc.mod.ActiveDocument = doc        # Start made it, no poll yet

    def notice_on_screen(self):
        n = getattr(self.p, "_privacy_notice", None)
        return n is not None and ui_slots._alive(n) and n.isVisibleTo(self.p)

    def test_the_notice_and_the_text_survive_the_poll(self):
        self.p.show()
        self.assertFalse(self.p.ask(self.TEXT), "the notice holds the message")
        self.p.refresh_doc_pill()               # the 800 ms document poll
        APP.processEvents()
        self.assertTrue(self.notice_on_screen())
        self.assertEqual(self.p.input.toPlainText(), self.TEXT)

    def test_sabotage_without_following_first_both_are_lost(self):
        self.p.show()
        real = self.p._follow_active_doc
        self.p._follow_active_doc = lambda *a, **k: False
        self.assertFalse(self.p.ask(self.TEXT))
        self.p._follow_active_doc = real
        self.p.refresh_doc_pill()
        APP.processEvents()
        self.assertFalse(self.notice_on_screen() and
                         self.p.input.toPlainText() == self.TEXT)


def setUpModule():
    """As test_ws_chat_panel: HOME private for every case here; the taste
    file in a temp folder (no taste: Agent's choice is the start chip)."""
    os.makedirs(os.path.join(tcr._TMP, "home"), exist_ok=True)
    os.environ["HOME"] = os.path.join(tcr._TMP, "home")
    os.environ["ATECH_TASTE_FILE"] = os.path.join(_TASTE, "taste.json")
    capture.cleanup_session_dir()


def tearDownModule():
    os.environ.pop("ATECH_TASTE_FILE", None)
    tcr.tearDownModule()


if __name__ == "__main__":
    unittest.main()
