"""R1480: the setup window wired into the app (SPEC-packaging 7.10, PKG-6).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen ATECH_UI_PROVIDERS=1 \\
        <built python> -m unittest -v test_setup_wiring_r1480

The module sets ATECH_UI_PROVIDERS=1 itself, so the real providers
(setup_chips, style_ui) register as in the app. Real setup_check,
claude_cli, settings, panel, shell and style_ui modules on a temp HOME and
PATH (_SetupIsolated), the fake claude and fake installer of R1470, and its
spy: no terminal window opens and no real installer runs.

1. the first-run decision: ATECH_SETUP=1 opens #Setup and not the tour;
   every required check passing and ATECH_ONBOARDING=1 opens the tour and
   not #Setup; offscreen with no flag opens neither; setup.finished and a
   missing sign-in open neither (sabotage: a decision that ignores
   `finished` opens #Setup).
2. the engine notices with and without PACKAGING's registrations
   (INT-C11), and their first buttons opening the right page with no
   process started.
3. the gear menu entry after "Getting started…", the two Settings rows on
   their pages, the Home chips above the title; quit waits for the setup
   workers.
4. the chat re-checks the engine after setup_ui.EVENTS.changed with no
   click (sabotage: without the connection the notice stays): one probe
   for the changes of one check, one more for a later change in the 2 s
   gap; and on a WindowActivate while the notice shows, at most once per
   5 s.
5. the "Your style" step with the REAL style_ui.TastePicker writes the
   taste default (sabotage: Skip writes nothing).
6. the PKG-5 leftovers: "no terminal program" said on the sign-in and
   sandbox pages, "Copied" resets, plain status sentences, a developer
   engine kept on Next (sabotage: the old Next switches it).
"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ATECH_UI_PROVIDERS"] = "1"
# A private HOME before anything computes a path from it (claude_cli's
# DEFAULT_BIN, the chat folders); each case then gets its own.
_TMP = tempfile.mkdtemp(prefix="setup-wiring-")
_REAL_HOME = os.environ.get("HOME")
os.environ["HOME"] = os.path.join(_TMP, "home")
os.makedirs(os.environ["HOME"])

import test_setup_ui_r1470 as tsu  # noqa: E402  (Base, Spy, the fakes)

from PySide6 import QtCore, QtWidgets  # noqa: E402

from acadagent import (claude_cli, engine, onboarding, panel, settings,  # noqa: E402
                       setup_check, setup_chips, setup_ui, shell, style_ui,
                       ui_slots)

APP = tsu.APP
pump, wait_for = tsu.pump, tsu.wait_for
REAL_STYLE_UI = style_ui
INSTALL_BUTTONS = ["Install Claude Code", "Check again", "Use another engine…"]
SIGNIN_BUTTONS = ["Sign in here", "Open terminal", "Retry"]
UI4_INSTALL = ["Check again", "Use another engine…"]
UI4_SIGNIN = ["Open terminal", "Retry"]


def tearDownModule():
    if _REAL_HOME is not None:
        os.environ["HOME"] = _REAL_HOME
    import shutil
    shutil.rmtree(_TMP, True)


class Probes(object):
    """Counts the ClaudeProbe threads the chat starts."""

    def __init__(self, case):
        self.started = []
        real = panel.ClaudeProbe
        probes = self

        class Counting(real):
            def start(self, *a):
                probes.started.append(time.monotonic())
                return real.start(self, *a)
        p = mock.patch.object(panel, "ClaudeProbe", Counting)
        p.start()
        case.addCleanup(p.stop)

    def __len__(self):
        return len(self.started)


class Wiring(tsu.Base):
    """tsu.Base (temp HOME/PATH, spy, fake curl) with the REAL TastePicker."""

    def setUp(self):
        super().setUp()
        sys.modules["acadagent.style_ui"] = REAL_STYLE_UI
        self.configure(engine="claude")
        settings.acknowledge_privacy()
        if not os.environ.get("ATECH_FREECADCMD"):
            # the "FreeCAD" check: a stand-in program when not run by the
            # test runner (which points at the built tree's freecadcmd)
            self.env.set("ATECH_FREECADCMD", self.fake_bin(
                "freecadcmd", "#!/bin/sh\nexit 0\n"))
        self.panels = []
        self.others = []

    def tearDown(self):
        for d in list(setup_ui._OPEN):
            if d not in self.dialogs:
                self.dialogs.append(d)
        for w in self.others:
            try:
                w.close()
                w.deleteLater()
            except RuntimeError:
                pass
        for d in list(onboarding._OPEN):
            try:
                d.close()
            except RuntimeError:
                pass
        for p in self.panels:
            if not isinstance(p, _NoSetupEvents):
                try:
                    setup_ui.EVENTS.changed.disconnect(p._on_setup_changed)
                except (RuntimeError, TypeError, AttributeError):
                    pass
            try:
                p.hide()
                p.deleteLater()
            except RuntimeError:
                pass
        claude_cli.ClaudeRun.shutdown_all(3000)
        pump(100)
        # processEvents() alone never runs a deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        super().tearDown()

    # ------------------------------------------------------- helpers
    def make_panel(self, show=True, cls=panel.AgentPanel):
        p = cls()
        self.panels.append(p)
        if show:
            p.resize(520, 800)
            p.show()
        self.assertTrue(wait_for(lambda: p._backend_state != "checking", 15),
                        "the first probe never finished")
        pump(200)
        return p

    @staticmethod
    def notice_kind(p):
        """"missing", "auth" or None: the engine notice the chat shows."""
        if p._offline is None or p._offline.isHidden():
            return None
        return p._unavailable_kind if p._unavailable_kind in ("missing", "auth") else "other"

    def signed_in(self):
        open(os.path.join(self.home, ".fake-claude-signed-in"), "w").close()

    def embedded_fake_installer(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", self.fake_installer()]


# ------------------------------------------------------------------ 1
class TestFirstRun(Wiring):
    """shell._first_run_guide: setup first, the tour only when setup is not
    needed (SPEC-packaging 7.1, 7.10)."""

    def run_guide(self, decision=None):
        opened = {"setup": [], "tour": [], "decided": []}
        real_open = setup_ui.open_setup
        real_first = setup_chips._on_first_checks

        def open_setup(step=None, parent=None, checks=None):
            d = real_open(step, parent, checks)
            opened["setup"].append(d)
            return d

        def open_guide(start=0, parent=None):
            opened["tour"].append(start)
            return None

        def first(checks):
            try:
                real_first(checks)
            finally:
                opened["decided"].append(list(checks))
        patches = [mock.patch.object(setup_ui, "open_setup", open_setup),
                   mock.patch.object(onboarding, "open_guide", open_guide),
                   mock.patch.object(setup_chips, "_on_first_checks", first),
                   mock.patch.object(setup_chips, "_update_tick", lambda: None)]
        if decision is not None:
            patches.append(mock.patch.object(setup_ui, "should_show_setup", decision))
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)
        mw = QtWidgets.QMainWindow()
        self.others.append(mw)
        shell._first_run_guide(mw)
        self.assertTrue(wait_for(lambda: bool(opened["decided"]), 20),
                        "the first check never answered")
        pump(300)
        for d in opened["setup"]:
            self.dialogs.append(d)
        return opened

    def assert_setup_window(self, opened):
        self.assertEqual(len(opened["setup"]), 1, opened)
        d = opened["setup"][0]
        self.assertEqual(d.objectName(), "Setup")
        self.assertTrue(d.isVisible())
        return d

    def test_1a_atech_setup_opens_setup_not_the_tour(self):
        self.env.set("ATECH_SETUP", "1")
        self.env.set("ATECH_ONBOARDING", "1")
        opened = self.run_guide()
        d = self.assert_setup_window(opened)
        self.assertEqual(d.current(), "engine")      # no claude: the first failing step
        self.assertEqual(opened["tour"], [])

    def test_1b_all_required_pass_opens_the_tour(self):
        self.fake_claude()
        self.signed_in()
        self.env.set("ATECH_ONBOARDING", "1")
        opened = self.run_guide()
        by = {c.id: c.state for c in opened["decided"][0]}
        self.assertEqual(by, {"engine": "PASS", "signin": "PASS", "freecadcmd": "PASS"})
        self.assertEqual(opened["setup"], [])
        self.assertEqual(opened["tour"], [0])

    def test_1c_offscreen_without_a_flag_opens_neither(self):
        # and runs no start-up check: no process starts in a test run
        self.env.set("ATECH_ONBOARDING", None)
        started, tour, workers = [], [], []
        real_worker = setup_ui.CheckWorker

        class Worker(real_worker):
            def start(self, *a):
                workers.append(self.ids)
                return real_worker.start(self, *a)
        for pt in (mock.patch.object(setup_chips, "start",
                                     lambda *a, **k: started.append(a)),
                   mock.patch.object(onboarding, "open_guide",
                                     lambda *a, **k: tour.append(a)),
                   mock.patch.object(setup_ui, "CheckWorker", Worker)):
            pt.start()
            self.addCleanup(pt.stop)
        mw = QtWidgets.QMainWindow()
        self.others.append(mw)
        shell._first_run_guide(mw)
        pump(setup_chips.FIRST_CHECK_MS + 1000)
        self.assertEqual(started, [], "the start-up check ran offscreen")
        self.assertEqual(workers, [])
        self.assertEqual(tour, [])
        self.assertEqual(setup_ui._OPEN, [])

    def test_1c_offscreen_without_a_flag_registers_nothing(self):
        # In a fresh process without ATECH_UI_PROVIDERS (every other
        # offscreen test module): the shell's first-run hook must not
        # import setup_chips, whose import puts "Install Claude Code" and
        # "Sign in here" into the chat notices (INT-C1).
        import subprocess
        code = "\n".join([
            "import sys",
            "from PySide6 import QtWidgets",
            "app = QtWidgets.QApplication([])",
            "from acadagent import shell, ui_slots",
            "shell._first_run_guide(QtWidgets.QMainWindow())",
            "acts = [a for s in ('notice.engine_install', 'notice.signin', 'menu.settings')",
            "        for a, _cb in ui_slots.actions(s)]",
            "print('LOADED=%s ACTIONS=%r' % ('acadagent.setup_chips' in sys.modules, acts))",
        ])
        env = dict(os.environ, HOME=self.home, QT_QPA_PLATFORM="offscreen",
                   PYTHONPATH=os.path.dirname(HERE))
        for k in ("ATECH_UI_PROVIDERS", "ATECH_SETUP", "ATECH_ONBOARDING"):
            env.pop(k, None)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                             text=True, env=env, cwd=self.tmp, timeout=120)
        line = [x for x in out.stdout.splitlines() if x.startswith("LOADED=")]
        self.assertEqual(line, ["LOADED=False ACTIONS=[]"], out.stdout + out.stderr)

    def finished_missing_signin(self, decision=None):
        """A desktop (not offscreen) run where setup was finished once and
        the sign-in is now missing."""
        self.fake_claude()
        self.configure(engine="claude", setup={"v": 1, "finished": True})
        settings.acknowledge_privacy()
        self.env.set("ATECH_ONBOARDING", None)
        for p in (mock.patch.object(setup_chips, "offscreen", lambda env=None: False),
                  mock.patch.object(shell, "_quiet_start", lambda env=None: False)):
            p.start()
            self.addCleanup(p.stop)
        return self.run_guide(decision)

    def test_1d_finished_and_signin_missing_opens_neither(self):
        opened = self.finished_missing_signin()
        by = {c.id: c.state for c in opened["decided"][0]}
        self.assertEqual(by["signin"], "MISSING")
        self.assertEqual(opened["setup"], [])
        self.assertEqual(opened["tour"], [])      # offscreen: the tour never opens itself

    def test_1d_sabotage_ignoring_finished_opens_setup(self):
        opened = self.finished_missing_signin(decision=tsu._ignores_finished)
        self.assertEqual(len(opened["setup"]), 1,
                         "the sabotaged decision should have opened the window")
        with self.assertRaises(AssertionError):
            self.assertEqual(opened["setup"], [])


# ------------------------------------------------------------------ 2
class TestNotices(Wiring):
    """INT-C11: PACKAGING's actions first in the engine notices."""

    def missing(self, p):
        p._unavailable_kind = "missing"
        p._unavailable_why = "claude: not found"
        return p._offline_notice()

    def signed_out(self, p):
        p._unavailable_kind = "auth"
        return p._offline_notice()

    @staticmethod
    def texts(n):
        return [b.text() for b in n.buttons]

    def test_2a_install_notice_with_the_registration(self):
        self.assertTrue(ui_slots.providers_enabled())
        p = self.make_panel()
        n = self.missing(p)
        self.assertEqual(self.texts(n), INSTALL_BUTTONS)
        self.assertEqual(n.buttons[0].property("variant"), "primary")
        self.assertEqual([b.property("variant") for b in n.buttons[1:]],
                         ["secondary", "quiet"])
        n.buttons[0].click()
        pump(300)
        self.assertEqual(len(setup_ui._OPEN), 1)
        d = setup_ui._OPEN[0]
        self.assertEqual(d.objectName(), "Setup")
        self.assertIs(d.pages.currentWidget(),
                      d.findChild(QtWidgets.QWidget, "SuPage_engine"))
        pump(500)
        self.assertEqual(self.spy.started, [], "a process started after the click")
        self.assertEqual(self.spy.ext, [], "a terminal window opened after the click")

    def test_2b_signin_notice_with_the_registration(self):
        p = self.make_panel()
        n = self.signed_out(p)
        self.assertEqual(self.texts(n), SIGNIN_BUTTONS)
        self.assertEqual(n.buttons[0].property("variant"), "primary")
        n.buttons[0].click()
        pump(300)
        d = setup_ui._OPEN[0]
        self.assertIs(d.pages.currentWidget(),
                      d.findChild(QtWidgets.QWidget, "SuPage_signin"))
        self.assertEqual(self.spy.started, [])

    def test_2c_without_the_registration_the_lists_are_ui4s(self):
        for slot in ("notice.engine_install", "notice.signin"):
            ui_slots.unregister(slot, "setup")
        self.addCleanup(setup_chips._register)
        p = self.make_panel()
        self.assertEqual(self.texts(self.missing(p)), UI4_INSTALL)
        self.assertEqual(self.texts(self.signed_out(p)), UI4_SIGNIN)
        # and offscreen without the flag nothing is imported by itself
        self.env.set("ATECH_UI_PROVIDERS", None)
        self.assertFalse(ui_slots.providers_enabled())


# ------------------------------------------------------------------ 3
class TestSurfaces(Wiring):

    def test_3a_gear_menu_entry_after_getting_started(self):
        menu = shell.settings_menu(None)
        self.others.append(menu)
        menu.aboutToShow.emit()
        labels = [a.text() for a in menu.actions() if not a.isSeparator()]
        i = labels.index("Getting started…")
        self.assertEqual(labels[i + 1], "Set up Prompt2Product…", labels)
        entries = [label for label, _run in shell.settings_entries()]
        self.assertEqual(entries[entries.index("Getting started…") + 1],
                         "Set up Prompt2Product…")

    def test_3d_quit_waits_for_the_setup_workers(self):
        calls = []
        with mock.patch.object(setup_chips, "shutdown",
                               lambda *a: calls.append(a) or True), \
                mock.patch.object(shell, "join_workers", lambda *a: True), \
                mock.patch.object(shell, "_closing_now", lambda: None), \
                mock.patch.dict(shell._S, clear=True):
            shell._on_quit()
        self.assertEqual(calls, [()], "quit did not wait for the setup workers")

    def test_3b_settings_rows_on_their_pages(self):
        dlg = settings.SettingsDialog()
        self.others.append(dlg)
        dlg.show()
        pump(200)
        engine_page = dlg.findChild(QtWidgets.QWidget, "SettingsPageEngine")
        about_page = dlg.findChild(QtWidgets.QWidget, "SettingsPageAbout")
        rows = dlg.findChild(QtWidgets.QWidget, "SuSettingsSetup")
        upd = dlg.findChild(QtWidgets.QWidget, "SuSettingsUpdatesRow")
        self.assertIsNotNone(rows)
        self.assertIsNotNone(upd)
        self.assertTrue(engine_page.isAncestorOf(rows), "setup rows not on 'AI engine'")
        self.assertTrue(about_page.isAncestorOf(upd), "updates row not on 'About'")
        self.assertEqual(settings.PAGES[settings.PAGE_ENGINE][0], "AI engine")
        self.assertEqual(settings.PAGES[settings.PAGE_ABOUT][0], "About")
        # final review (settings-apply-caption): no "apply right away" line
        # above the engine form, which only Save writes
        y_engine = dlg.engine.mapTo(engine_page, QtCore.QPoint(0, 0)).y()
        above = [lab for lab in engine_page.findChildren(QtWidgets.QLabel)
                 if lab.text() == "Changes here apply right away."
                 and lab.isVisibleTo(engine_page)
                 and lab.mapTo(engine_page, QtCore.QPoint(0, 0)).y() < y_engine]
        self.assertEqual(above, [])

    def test_3c_home_chips_above_the_title(self):
        failing = [setup_check._check("engine", "MISSING", "x"),
                   setup_check._check("signin", "SKIPPED", "x"),
                   setup_check._check("freecadcmd", "PASS", "x")]
        with mock.patch.object(setup_chips, "_LAST_CHECKS", failing):
            h = shell.HomeView()
        self.others.append(h)
        h.resize(1280, 720)
        h.show()
        pump(300)
        slot = h.findChild(QtWidgets.QWidget, "HomeSetupSlot")
        chips = h.findChild(QtWidgets.QWidget, "SuHomeChips")
        title = h.findChild(QtWidgets.QLabel, "HeroTitle")
        self.assertIsNotNone(chips)
        self.assertTrue(slot.isAncestorOf(chips))
        self.assertTrue(chips.isVisibleTo(h))
        self.assertTrue(slot.isVisibleTo(h))
        self.assertEqual(chips.setup_open.text(), "Finish setup (2 left)")
        top = lambda w: w.mapTo(h, QtCore.QPoint(0, 0)).y()   # noqa: E731
        self.assertLess(top(slot) + slot.height(), top(title) + 1,
                        "the chips are not above the title")


# ------------------------------------------------------------------ 4
class _NoSetupEvents(panel.AgentPanel):
    """Sabotage: the panel without its EVENTS.changed connection."""

    def _connect_setup_events(self):
        self._setup_probe_at = self._activate_probe_at = None
        self._setup_probe_timer = None
        self._setup_batch = False
        return False


class TestReprobe(Wiring):

    def install_through_the_window(self):
        self.embedded_fake_installer()
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        pg = d.page["engine"]
        pg.btn_install.click()
        return d

    def test_4a_setup_change_reprobes_with_no_click(self):
        probes = Probes(self)
        p = self.make_panel()
        self.assertEqual(self.notice_kind(p), "missing")
        before = len(probes)
        self.signed_in()            # the person signs in later; here at once
        d = self.install_through_the_window()
        self.wait_state(d, "engine", setup_check.PASS, 15)
        t0 = time.monotonic()
        self.assertTrue(wait_for(lambda: self.notice_kind(p) is None
                                 and p._backend_state != "checking", 10),
                        "the missing notice is still there: %r" % (self.notice_kind(p),))
        self.assertLess(time.monotonic() - t0, 10)
        pump(2500)                  # nothing else comes after it
        self.assertEqual(len(probes) - before, 1, probes.started)
        self.assertIn("engine", self.events)
        self.assertTrue(p._connected)

    def test_4a_sabotage_without_the_connection_the_notice_stays(self):
        probes = Probes(self)
        p = self.make_panel(cls=_NoSetupEvents)
        self.assertEqual(self.notice_kind(p), "missing")
        before = len(probes)
        self.signed_in()
        d = self.install_through_the_window()
        self.wait_state(d, "engine", setup_check.PASS, 15)
        pump(10000)
        self.assertEqual(self.notice_kind(p), "missing",
                         "without the connection the notice should have stayed")
        self.assertEqual(len(probes), before)

    def test_4b_changes_close_together_probe_once(self):
        probes = Probes(self)
        p = self.make_panel()
        before = len(probes)
        setup_ui.EVENTS.changed.emit("engine")
        setup_ui.EVENTS.changed.emit("signin")
        setup_ui.EVENTS.changed.emit("done")
        pump(2500)
        self.assertEqual(len(probes) - before, 1, probes.started)
        # a change after the 2 s gap is checked again
        self.assertTrue(wait_for(lambda: p._backend_state != "checking", 15))
        setup_ui.EVENTS.changed.emit("signin")
        pump(100)
        self.assertEqual(len(probes) - before, 2, probes.started)

    def test_4b_a_later_change_in_the_gap_is_not_lost(self):
        probes = Probes(self)
        p = self.make_panel()
        before = len(probes)
        setup_ui.EVENTS.changed.emit("engine")
        pump(300)                           # signed in a moment later
        setup_ui.EVENTS.changed.emit("signin")
        setup_ui.EVENTS.changed.emit("done")
        pump(300)
        self.assertEqual(len(probes) - before, 1, "a second probe within 2 s")
        self.assertTrue(wait_for(lambda: len(probes) - before == 2, 3),
                        "the later change was never checked")
        pump(2500)
        self.assertEqual(len(probes) - before, 2, probes.started)
        gap = probes.started[-1] - probes.started[-2]
        self.assertGreaterEqual(gap, panel.AgentPanel.SETUP_REPROBE_S - 0.05)

    def activate(self, p):
        QtWidgets.QApplication.sendEvent(p.window(),
                                         QtCore.QEvent(QtCore.QEvent.WindowActivate))

    def test_4c_window_activate_reprobes_once_per_5_s(self):
        probes = Probes(self)
        p = self.make_panel()
        self.assertEqual(self.notice_kind(p), "missing")
        pump(300)
        p._activate_probe_at = None         # the window's own activation on show
        before = len(probes)
        self.activate(p)
        pump(100)
        self.assertEqual(len(probes) - before, 1, "no probe on WindowActivate")
        self.assertTrue(wait_for(lambda: p._backend_state != "checking", 15))
        self.assertEqual(self.notice_kind(p), "missing")
        self.activate(p)                    # within 5 s: none
        pump(300)
        self.assertEqual(len(probes) - before, 1, "a second probe within 5 s")
        # five seconds later it may check again
        p._activate_probe_at -= panel.AgentPanel.ACTIVATE_REPROBE_S
        self.activate(p)
        pump(100)
        self.assertEqual(len(probes) - before, 2)

    def test_4d_no_probe_on_activate_without_a_notice(self):
        self.fake_claude()
        self.signed_in()
        probes = Probes(self)
        p = self.make_panel()
        self.assertIsNone(self.notice_kind(p))
        p._activate_probe_at = None
        before = len(probes)
        self.activate(p)
        pump(200)
        self.assertEqual(len(probes), before)

    def test_4e_activate_watch_follows_the_main_window(self):
        mw = QtWidgets.QMainWindow()
        self.others.append(mw)
        probes = Probes(self)
        p = self.make_panel(show=False)
        mw.setCentralWidget(p)
        mw.show()
        pump(300)
        self.assertIs(p._activate_watch._window, mw)
        self.assertTrue(wait_for(lambda: p._backend_state != "checking", 15))
        p._activate_probe_at = None
        before = len(probes)
        QtWidgets.QApplication.sendEvent(mw, QtCore.QEvent(QtCore.QEvent.WindowActivate))
        pump(100)
        self.assertEqual(len(probes) - before, 1)


# ------------------------------------------------------------------ 5
class TestStyleStep(Wiring):

    def style_mod(self):
        return style_ui._S()

    def test_5_real_picker_writes_the_default(self):
        S = self.style_mod()
        self.assertIsNone(S.taste_default())
        d = self.open("style")
        self.assertIn("style", d.shown_steps())
        pg = d.page["style"]
        self.assertIsInstance(pg.picker, REAL_STYLE_UI.TastePicker)
        self.assertFalse(pg.picker.autocommit)
        pid = S.PRESET_IDS[0]
        pg.picker.tiles[pid].click()
        pump(50)
        self.assertIsNone(S.taste_default(), "the picker wrote before Next")
        d.btn_next.click()
        self.assertEqual(d.current(), "updates")
        self.assertEqual(S.taste_default(), S.from_preset(pid))
        self.assertTrue(os.path.isfile(os.environ["ATECH_TASTE_FILE"]))
        self.assertFalse(pg.status.isVisibleTo(d), pg.status.text.text())

    def test_5_sabotage_skip_writes_nothing(self):
        S = self.style_mod()
        d = self.open("style")
        pg = d.page["style"]
        pid = S.PRESET_IDS[0]
        pg.picker.tiles[pid].click()
        d.btn_skip.click()
        self.assertEqual(d.current(), "updates")
        with self.assertRaises(AssertionError):
            self.assertEqual(S.taste_default(), S.from_preset(pid))
        self.assertFalse(os.path.exists(os.environ["ATECH_TASTE_FILE"]))


# ------------------------------------------------------------------ 6
class TestLeftovers(Wiring):
    """The PKG-5 leftovers fixed in this round (WAVE2-NOTES)."""

    def test_6a_no_terminal_found_is_said_on_the_signin_page(self):
        self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", "")         # an older Claude Code
        self.env.set("FAKE_CLAUDE_AUTH_HELP_EXIT", "1")
        self.spy.ext_result = False
        d = self.open("signin")
        self.wait_state(d, "signin", setup_check.MISSING)
        pg = d.page["signin"]
        pump(100)
        self.assertTrue(pg.btn_terminal.isVisibleTo(d))
        pg.btn_terminal.click()
        pump(100)
        self.assertEqual(len(self.spy.ext), 1)
        self.assertTrue(pg.hint.isVisibleTo(d))
        self.assertTrue(pg.hint.text().startswith("No terminal program was found."),
                        pg.hint.text())
        self.assertIn("run claude", pg.hint.text())
        self.assertNotIn(self.home, pg.hint.text())
        self.assertFalse(pg.btn_terminal.isVisibleTo(d))

    @unittest.skipUnless(tsu.LINUX, "the bubblewrap command is Linux only")
    def test_6b_no_terminal_found_is_said_on_the_sandbox_page(self):
        path = os.path.join(self.tmp, "os-release-fedora")
        with open(path, "w") as fh:
            fh.write(tsu.FEDORA)
        self.env.set("ATECH_OS_RELEASE", path)
        self.env.set("ATECH_SANDBOX_ISOLATION", "unshare")
        self.spy.ext_result = False
        d = self.open("sandbox")
        self.wait_state(d, "sandbox", setup_check.MISSING)
        pg = d.page["sandbox"]
        pump(100)
        pg.btn_terminal.click()
        pump(100)
        self.assertEqual(self.spy.ext, [None])
        self.assertTrue(pg.hint.text().startswith("No terminal program was found."))
        self.assertTrue(pg.cmd.isVisibleTo(d), "the command must stay to copy")
        self.assertFalse(pg.btn_terminal.isVisibleTo(d))

    def test_6c_copied_resets(self):
        with mock.patch.object(setup_ui, "COPIED_MS", 100):
            d = self.open("done")
            pg = d.page["done"]
            pg.btn_report.click()
            self.assertTrue(wait_for(lambda: pg.btn_report.text() == "Copied", 15))
            self.assertTrue(wait_for(lambda: pg.btn_report.text() == "Copy setup report", 3))

    def test_6d_status_lines_are_sentences(self):
        c = setup_check._check
        M, P, S, U = (setup_check.MISSING, setup_check.PASS, setup_check.SKIPPED,
                      setup_check.UNKNOWN)
        self.assertEqual(setup_ui.status_text(c("signin", M, "x")), "Not signed in.")
        self.assertEqual(setup_ui.status_text(c("signin", P, "x")), "Signed in.")
        self.assertEqual(setup_ui.status_text(c("engine", M, "x")),
                         "The AI engine is not ready.")
        self.assertEqual(setup_ui.status_text(c("freecadcmd", P, "x")), "FreeCAD is ready.")
        self.assertEqual(setup_ui.status_text(c("sandbox", U, "x")),
                         "The app could not check the design sandbox.")
        for cid in setup_check.ORDER:
            for st in (M, P, S, U):
                text = setup_ui.status_text(c(cid, st, "x"))
                self.assertNotIn(":", text, (cid, st, text))
                self.assertTrue(text.endswith("."), text)
        d = self.open("done")
        self.wait_state(d, "signin", S)
        texts = [r.text.text() for r in d.page["done"]._rows.values()]
        self.assertFalse([t for t in texts if ": " in t], texts)
        # a detail that says the same as the line is not shown twice
        row = setup_ui.StatusRow()
        self.others.append(row)
        row.set_check(c("signin", M, "Not signed in."))
        self.assertEqual(row.text.text(), "Not signed in.")
        self.assertTrue(row.detail.isHidden())

    def test_6e_a_developer_engine_is_kept_on_next(self):
        self.env.set("ATECH_DEV_ENGINES", "1")
        self.configure(engine="api")
        self.assertEqual(engine.current(), "api")
        d = self.open("engine")
        pg = d.page["engine"]
        self.assertFalse(any(rb.isChecked() for rb in pg.cards.values()))
        self.assertTrue(pg.dev_note.isVisibleTo(d))
        d.btn_next.click()
        self.assertEqual(engine.current(), "api", "Next switched the engine by itself")
        # a picked card still switches
        d.go("engine")
        pg.cards["codex"].setChecked(True)
        self.assertFalse(pg.dev_note.isVisibleTo(d))
        d.btn_next.click()
        self.assertEqual(engine.current(), "codex")

    def test_6e_sabotage_the_old_next_switches(self):
        self.env.set("ATECH_DEV_ENGINES", "1")
        self.configure(engine="api")
        d = self.open("engine")
        pg = d.page["engine"]
        pg.user_picked = True               # what the old page did on every Next
        d.btn_next.click()
        with self.assertRaises(AssertionError):
            self.assertEqual(engine.current(), "api")


if __name__ == "__main__":
    unittest.main()
