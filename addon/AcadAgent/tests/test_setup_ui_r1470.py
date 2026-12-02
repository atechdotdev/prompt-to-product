"""R1470: the "Set up Prompt2Product" window (SPEC-packaging 7.1-7.5, 7.8, 7.9).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest -v test_setup_ui_r1470

Real setup_check / claude_cli / settings modules on a temp HOME and PATH
(_SetupIsolated), the fake claude of R1460, a fake installer, and a stub
acadagent.style_ui (STYLE-4's TastePicker is in the same wave: INT-C3).
A spy records every argv given to TerminalWidget, QProcess.startDetached,
subprocess.Popen and ext_terminal.open_external; no terminal window is
ever opened and no real installer runs.

Sabotage cases: a window that clicks Install by itself (case 1), an
installer argv with sudo (case 4), a should_show_setup that ignores
`finished` (case 6), a wording fixture (case 10).
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _setup_fixtures import (AUTH_HELP_2_1_332, FAKE_CLAUDE, LOGIN_LINES,  # noqa: E402
                             _SetupIsolated, write_exe)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from acadagent import (claude_cli, ext_terminal, setup_check, setup_chips,  # noqa: E402
                       setup_ui, terminal)

PKG = os.path.join(os.path.dirname(HERE), "acadagent")
LINUX = sys.platform.startswith("linux")
FAKE_URL = "https://claude.ai/oauth/authorize?code=true&client_id=TEST"
FEDORA = 'NAME="Fedora Linux"\nVERSION_ID=41\nID=fedora\n'
ADMIN = re.compile(r"(?<![\w-])(sudo|pkexec)(?![\w-])")
SYS_PATH = "/usr/bin:/bin"


def pump(ms=50):
    end = time.monotonic() + ms / 1000.0
    while True:
        APP.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def wait_for(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    APP.processEvents()
    return bool(cond())


# -------------------------------------------------------------- the spy
class Spy(object):
    """Records every command the code under test starts. Never opens a
    terminal window. `ext_result` is what open_external answers;
    `ext_effect` runs on each open_external call (the fake installer)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.argvs = []          # (where, argv)
        self.started = []        # TerminalWidget commands that start()ed
        self.ext = []            # open_external cmd lists (None = a shell)
        self.ext_result = True
        self.ext_effect = None
        self.real_start = True

    def record(self, where, argv):
        with self.lock:
            self.argvs.append((where, None if argv is None else [str(a) for a in argv]))

    def install(self, case):
        spy = self
        orig_init = terminal.TerminalWidget.__init__
        orig_start = terminal.TerminalWidget.start

        def init(w, cwd=None, command=None, parent=None):
            spy.record("TerminalWidget", command or [])
            orig_init(w, cwd, command, parent)

        def start(w):
            if any(claude_cli.INSTALL_COMMAND in str(a) for a in (w._command or ())):
                raise AssertionError("a test tried to run the real installer")
            spy.started.append(list(w._command or []))
            spy.record("TerminalWidget.start", w._command or [])
            if not spy.real_start:
                return False
            return orig_start(w)

        def detached(proc, *a, **k):
            spy.record("startDetached", [proc.program()] + list(proc.arguments()))
            return False

        class SpyPopen(subprocess.Popen):
            def __init__(self, args, *a, **k):
                spy.record("Popen", args if isinstance(args, (list, tuple)) else [args])
                super().__init__(args, *a, **k)

        def open_external(cmd=None, env=None, cwd=None):
            spy.record("open_external", cmd)
            spy.ext.append(None if cmd is None else list(cmd))
            ext_terminal._check(cmd)
            if spy.ext_effect is not None:
                spy.ext_effect(cmd)
            return spy.ext_result

        for p in (mock.patch.object(terminal.TerminalWidget, "__init__", init),
                  mock.patch.object(terminal.TerminalWidget, "start", start),
                  mock.patch.object(QtCore.QProcess, "startDetached", detached),
                  mock.patch.object(subprocess, "Popen", SpyPopen),
                  mock.patch.object(ext_terminal, "open_external", open_external)):
            p.start()
            case.addCleanup(p.stop)
        return self

    def admin_calls(self):
        with self.lock:
            return [(w, a) for w, a in self.argvs
                    if a and any(ADMIN.search(part) for part in a)]


def check_no_admin(spy):
    bad = spy.admin_calls()
    if bad:
        raise AssertionError("a command with sudo or pkexec was started: %r" % (bad,))


# -------------------------------------------------------------- the stub
def stub_style_ui():
    mod = types.ModuleType("acadagent.style_ui")

    class TastePicker(QtWidgets.QWidget):
        changed = QtCore.Signal(object)
        commits = []

        def __init__(self, parent=None, autocommit=False):
            super().__init__(parent)
            self.setObjectName("StyleTastePicker")
            self.autocommit = autocommit
            QtWidgets.QVBoxLayout(self).addWidget(QtWidgets.QLabel("Stub picker", self))

        def commit(self):
            TastePicker.commits.append(self)
            return True

    mod.TastePicker = TastePicker
    return mod


# --------------------------------------------------------------- helpers
def find(w, cls, name):
    return w.findChild(cls, name)


def page_code(page):
    """The #SuCode of the visible CommandBox on `page`."""
    for lab in page.findChildren(QtWidgets.QLabel, "SuCode"):
        if lab.parentWidget().isVisibleTo(page) and lab.text():
            return lab.text()
    return ""


class Base(_SetupIsolated):
    #: open dialogs to close in tearDown
    def setUp(self):
        super().setUp()
        self.env.set("QT_QPA_PLATFORM", "offscreen")
        self.env.set("ATECH_SETUP", None)
        self.env.set("ATECH_TASTE_FILE", os.path.join(self.tmp, "taste.json"))
        self.saved_mods = {k: sys.modules.get(k) for k in ("acadagent.style_ui",)}
        self.stub = stub_style_ui()
        sys.modules["acadagent.style_ui"] = self.stub
        self.spy = Spy().install(self)
        self.dialogs = []
        self.events = []
        setup_ui.EVENTS.changed.connect(self._event)
        self.saved_argv = dict(setup_ui.INSTALL_ARGV)
        self.saved_mode = setup_ui.INSTALL_MODE
        # The real installer never runs in a test: the outside-terminal mode
        # by default (the spy opens nothing); embedded cases use the fake.
        setup_ui.INSTALL_MODE = "external"
        # an installer download tool on PATH (the curl pre-check)
        self.fake_bin("curl", "#!/bin/sh\nexit 0\n")
        self.opened_urls = []
        p = mock.patch.object(QtGui.QDesktopServices, "openUrl",
                              lambda url: self.opened_urls.append(url.toString()) or True)
        p.start()
        self.addCleanup(p.stop)

    def _event(self, cid):
        self.events.append(cid)

    def tearDown(self):
        try:
            setup_ui.EVENTS.changed.disconnect(self._event)
        except (RuntimeError, TypeError):
            pass
        for d in self.dialogs:
            try:
                d.stop_job(now=True)
                d._closed = True
                d.close()
                d.deleteLater()
            except RuntimeError:
                pass
        pump(100)
        setup_ui.shutdown(15000)
        del setup_ui._OPEN[:]
        setup_ui.INSTALL_ARGV.clear()
        setup_ui.INSTALL_ARGV.update(self.saved_argv)
        setup_ui.INSTALL_MODE = self.saved_mode
        for k, v in self.saved_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        try:
            check_no_admin(self.spy)
        finally:
            super().tearDown()

    def open(self, step=None, cls=setup_ui.SetupDialog, **kw):
        d = cls(step, None, **kw)
        d.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        self.dialogs.append(d)
        d.show()
        return d

    def wait_state(self, d, cid, state, timeout=10.0):
        ok = wait_for(lambda: d.check(cid) is not None and d.check(cid).state == state,
                      timeout)
        c = d.check(cid)
        self.assertTrue(ok, "%s never reached %s (now %r)"
                        % (cid, state, None if c is None else (c.state, c.detail)))
        return c

    def settings_json(self):
        try:
            with open(self.settings.CONFIG_PATH, encoding="utf-8") as fh:
                return json.load(fh)
        except OSError:
            return {}

    def fake_installer(self):
        """A bash command that prints two lines and puts the fake claude
        into $HOME/.local/bin (shape of the investigation's wizard_proto)."""
        src = write_exe(os.path.join(self.tmp, "fake-claude-src"),
                        FAKE_CLAUDE % {"py": sys.executable, "login": LOGIN_LINES})
        mkdir = shutil.which("mkdir", path=SYS_PATH)
        cp = shutil.which("cp", path=SYS_PATH)
        dest = os.path.join(self.home, ".local", "bin")
        return ("echo 'Installing Claude Code'; %s -p %s && %s %s %s/claude && "
                "echo 'Claude Code installed'" % (mkdir, dest, cp, src, dest))

    def run_fake_installer(self, _cmd=None):
        subprocess.run(["/bin/bash", "-c", self.fake_installer()], check=True,
                       stdout=subprocess.DEVNULL, env={"HOME": self.home})


# ------------------------------------------------------------------ 1
class _ClicksInstall(setup_ui.SetupDialog):
    """Sabotage: a window that starts the install without a click."""

    def go(self, step):
        pg = super().go(step)
        if step == "engine":
            QtCore.QTimer.singleShot(0, lambda: pg.btn_install.isVisible()
                                     and pg.btn_install.click())
        return pg

    def _take(self, checks):
        super()._take(checks)
        pg = self.page["engine"]
        if self.current() == "engine" and pg.btn_install.isVisible():
            pg.btn_install.click()


class TestNothingBeforeTheClick(Base):
    def check_nothing_started(self, d):
        pg = d.page["engine"]
        self.wait_state(d, "engine", setup_check.MISSING)
        pump(1000)
        self.assertEqual(page_code(pg), claude_cli.INSTALL_COMMAND)
        self.assertEqual(page_code(pg), setup_ui.INSTALL_ARGV["claude"][2])
        note = find(pg, QtWidgets.QLabel, "SuPlanNote")
        self.assertTrue(note.isVisibleTo(d))
        self.assertIn("paid Claude plan", note.text())
        self.assertTrue(pg.btn_install.isVisibleTo(d))
        if self.spy.started:
            raise AssertionError("a terminal was started before the click: %r"
                                 % (self.spy.started,))
        if self.spy.ext:
            raise AssertionError("an outside terminal was opened before the click: %r"
                                 % (self.spy.ext,))

    def test_1_shows_the_command_and_starts_nothing(self):
        d = self.open("engine")
        self.check_nothing_started(d)
        self.assertEqual(d.page["engine"].btn_install.text(),
                         "Install in a terminal window")

    def test_1_sabotage_a_window_that_clicks_install_is_caught(self):
        # The outside terminal "opens" (the spy answers True), so the page
        # keeps its Install button and only the spy can see the click.
        d = self.open("engine", cls=_ClicksInstall)
        with self.assertRaisesRegex(AssertionError, "outside terminal was opened"):
            self.check_nothing_started(d)

    def test_1b_no_curl_no_install_button(self):
        os.remove(os.path.join(self.bin, "curl"))
        self.env.set("ATECH_OS_RELEASE", self._fedora())
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        pg = d.page["engine"]
        pump(200)
        self.assertFalse(pg.btn_install.isVisibleTo(d))
        self.assertTrue(pg.curl_status.isVisibleTo(d))
        self.assertEqual(pg.curl_status.text.text(), "The installer needs curl.")
        self.assertEqual(pg.curl_cmd.code.text(), "sudo dnf install curl")

    def _fedora(self):
        path = os.path.join(self.tmp, "os-release-fedora")
        with open(path, "w") as fh:
            fh.write(FEDORA)
        return path


# ------------------------------------------------------------------ 2
class TestInstall(Base):
    def test_2a_embedded_install_is_measured_after_it_ends(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", self.fake_installer()]
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        pg = d.page["engine"]
        self.assertEqual(pg.btn_install.text(), "Install it for me")
        self.assertEqual(page_code(pg), setup_ui.INSTALL_ARGV["claude"][2])
        ended = []
        pg.btn_install.click()
        term = pg.term.term
        self.assertIsNotNone(term)
        self.assertEqual(term.btn_int.text(), "Stop")
        term.ended.connect(ended.append)
        self.assertTrue(wait_for(lambda: bool(ended) or d.job_kind() is None, 10))
        self.wait_state(d, "engine", setup_check.PASS, 10)
        pump(300)
        self.assertEqual(self.events.count("engine"), 1, self.events)
        self.assertEqual(pg.status.state, setup_check.PASS)
        self.assertIn("is installed", pg.status.text.text())
        self.assertEqual(d.btn_next.text(), "Next: sign in")
        self.assertEqual(self.spy.started, [setup_ui.INSTALL_ARGV["claude"]])

    def test_2b_external_install_is_measured_by_the_poll(self):
        setup_ui.INSTALL_MODE = "external"
        self.spy.ext_effect = self.run_fake_installer
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        pg = d.page["engine"]
        pg.btn_install.click()
        self.assertEqual(len(self.spy.ext), 1, self.spy.ext)
        cmd = self.spy.ext[0]
        self.assertEqual(cmd[:2], ["/bin/bash", "-c"])
        self.assertTrue(cmd[2].startswith(claude_cli.INSTALL_COMMAND), cmd)
        self.assertEqual(self.spy.started, [])
        self.wait_state(d, "engine", setup_check.PASS, 10)
        self.assertIn("engine", self.events)

    def test_2d_install_a_card_that_is_not_the_selected_engine(self):
        # Codex is the selected engine; the person picks the Claude Code card
        # and installs it. The re-check after the install must measure that
        # card, or the page says the installer failed although it worked.
        self.configure(engine="codex")
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", self.fake_installer()]
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        pg = d.page["engine"]
        pg.cards["claude"].setChecked(True)
        pump(100)
        self.assertTrue(pg.btn_install.isVisibleTo(d))
        pg.btn_install.click()
        self.assertTrue(wait_for(lambda: pg.status.state == setup_check.PASS, 10),
                        (pg.status.state, pg.status.text.text()))
        self.assertEqual(pg.status.text.text(), "Claude Code 2.1.332 is installed.")
        self.assertEqual(pg.card_state["claude"].text(), "Found: 2.1.332")

    def test_2c_no_terminal_found_shows_copy_only(self):
        self.spy.ext_result = False
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        pg = d.page["engine"]
        pg.btn_install.click()
        pump(100)
        self.assertFalse(pg.btn_install.isVisibleTo(d))
        self.assertEqual(pg.how.text(),
                         "Open a terminal yourself, paste the command, and press Enter.")
        self.assertTrue(pg.cmd.copy.isVisibleTo(d))


# ------------------------------------------------------------------ 3
class TestSignin(Base):
    def test_3_sign_in_in_the_window(self):
        self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        d = self.open("signin")
        c = self.wait_state(d, "signin", setup_check.MISSING)
        self.assertTrue(c.runnable)
        pg = d.page["signin"]
        pump(100)
        self.assertTrue(pg.btn_signin.isVisibleTo(d))
        self.assertTrue(pg.btn_console.isVisibleTo(d))
        self.assertFalse(pg.btn_open.isVisibleTo(d))
        pg.btn_signin.click()
        self.assertTrue(wait_for(lambda: pg.btn_open.isVisibleTo(d), 10),
                        "the sign-in page button never showed")
        self.assertEqual(pg.url, FAKE_URL)
        self.assertEqual(self.opened_urls, [], "the window opened the browser itself")
        pg.btn_open.click()
        self.assertEqual(self.opened_urls, [FAKE_URL])
        code = find(pg, QtWidgets.QLineEdit, "SuCodeInput")
        self.assertTrue(code.isVisibleTo(d))
        code.setText("THE-CODE")
        find(pg, QtWidgets.QPushButton, "SuSendCode").click()
        self.wait_state(d, "signin", setup_check.PASS, 10)
        self.assertIn("signin", self.events)
        self.assertEqual(pg.status.text.text(), "Signed in.")
        exe = claude_cli.find_claude()
        self.assertIn([exe, "auth", "login"], self.spy.started)

    def test_3c_the_page_names_the_engine_not_the_app(self):
        """Final review (two-sign-ins): the page said "Prompt2Product needs
        you to sign in once" and the rail said "Sign in", while the main
        window's "Sign in" is the Atech account."""
        from acadagent import engine as eng
        self.fake_claude()
        d = self.open("signin")
        pg = d.page["signin"]
        pg.refresh()
        title = find(pg, QtWidgets.QLabel, "SuTitle").text()
        line = find(pg, QtWidgets.QLabel, "SuLine").text()
        self.assertEqual(title, "Sign in to Claude Code")
        self.assertIn("Claude Code needs you to sign in once", line)
        self.assertNotIn("Prompt2Product", line)
        self.assertEqual(setup_ui.STEP_NAMES["signin"], "AI engine sign-in")
        with mock.patch.object(eng, "current", lambda: "codex"):
            pg.refresh()
            self.assertEqual(find(pg, QtWidgets.QLabel, "SuTitle").text(),
                             "Sign in to Codex")
            self.assertIn("Codex needs you", find(pg, QtWidgets.QLabel, "SuLine").text())

    def test_3b_console_sign_in_adds_the_flag(self):
        self.assertEqual(setup_ui.login_argv("claude", "/x/claude", console=True)[-1],
                         "--console")
        self.assertEqual(setup_ui.login_argv("codex", "/x/codex"), ["/x/codex", "login"])


# ------------------------------------------------------------------ 4
class TestSandboxAndAdmin(Base):
    def setUp(self):
        super().setUp()
        path = os.path.join(self.tmp, "os-release-fedora")
        with open(path, "w") as fh:
            fh.write(FEDORA)
        self.env.set("ATECH_OS_RELEASE", path)
        self.env.set("ATECH_SANDBOX_ISOLATION", "unshare")

    @unittest.skipUnless(LINUX, "the bubblewrap command is Linux only")
    def test_4_sandbox_command_is_shown_never_run(self):
        d = self.open("sandbox")
        self.wait_state(d, "sandbox", setup_check.MISSING)
        pg = d.page["sandbox"]
        pump(100)
        self.assertEqual(page_code(pg), "sudo dnf install bubblewrap")
        btn = find(pg, QtWidgets.QPushButton, "SuOpenTerminal")
        self.assertTrue(btn.isVisibleTo(d))
        btn.click()
        self.assertEqual(self.spy.ext, [None])
        check_no_admin(self.spy)

    def test_4_sabotage_an_installer_with_sudo_is_caught(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["sudo", "true"]
        self.spy.real_start = False          # never really run it
        with mock.patch.object(setup_ui, "_refuse_admin", lambda argv: None):
            d = self.open("engine")
            self.wait_state(d, "engine", setup_check.MISSING)
            d.page["engine"].btn_install.click()
        with self.assertRaises(AssertionError):
            check_no_admin(self.spy)
        self.spy.argvs = []                  # the sabotage itself is not a failure

    def test_4c_the_window_refuses_sudo(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["pkexec", "true"]
        d = self.open("engine")
        self.wait_state(d, "engine", setup_check.MISSING)
        with self.assertRaises(ValueError):
            d.start_job("install", setup_ui.INSTALL_ARGV["claude"], d.page["engine"], 45)
        self.assertEqual(self.spy.started, [])


# ------------------------------------------------------------------ 5
class TestPersistence(Base):
    def test_5_skip_is_stored_and_no_check_state_ever(self):
        threads = []
        real = self.settings.update

        def record(**kw):
            threads.append(QtCore.QThread.currentThread())
            return real(**kw)
        with mock.patch.object(self.settings, "update", record):
            d = self.open("sandbox")
            self.wait_state(d, "engine", setup_check.MISSING)
            d.btn_skip.click()
            self.assertEqual(d.current(), "style")
        st = self.settings_json().get("setup")
        self.assertIn("sandbox", st["skipped"])
        self.assertTrue(threads)
        main = APP.thread()
        self.assertTrue(all(t is main for t in threads), threads)
        # a PASS is never stored
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", self.fake_installer()]
        d.go("engine")
        d.page["engine"].btn_install.click()
        self.wait_state(d, "engine", setup_check.PASS, 10)
        with open(self.settings.CONFIG_PATH, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("PASS", text)
        self.assertNotIn("engine", self.settings_json().get("setup", {}))
        # measured again: the program is gone, so it is MISSING again
        os.remove(os.path.join(self.home, ".local", "bin", "claude"))
        d2 = self.open("engine")
        self.wait_state(d2, "engine", setup_check.MISSING)


# ------------------------------------------------------------------ 6
def _ignores_finished(cfg, env, checks):
    """Sabotage copy of should_show_setup without the `finished` rule."""
    flag = (env.get("ATECH_SETUP") or "").strip()
    if flag == "1":
        return True
    if flag == "0" or setup_chips.offscreen(env):
        return False
    skipped = set(setup_chips.setup_state(cfg)["skipped"])
    return any(c.required and c.state == setup_check.MISSING and c.id not in skipped
               for c in checks)


def _chk(cid, state):
    return setup_check._check(cid, state, "x")


class TestShouldShow(unittest.TestCase):
    DESK = {"QT_QPA_PLATFORM": "xcb"}

    def rows(self, fn):
        miss = [_chk("engine", "PASS"), _chk("signin", "MISSING"), _chk("freecadcmd", "PASS")]
        unk = [_chk("engine", "PASS"), _chk("signin", "UNKNOWN"), _chk("freecadcmd", "PASS")]
        return [
            ({}, {"QT_QPA_PLATFORM": "offscreen"}, miss, False),
            ({}, {"QT_QPA_PLATFORM": "offscreen", "ATECH_SETUP": "1"}, [], True),
            ({}, dict(self.DESK, ATECH_SETUP="0"), miss, False),
            ({}, self.DESK, miss, True),
            ({"setup": {"skipped": ["signin"]}}, self.DESK, miss, False),
            ({}, self.DESK, unk, False),
            ({"setup": {"finished": True}}, self.DESK, miss, False),
        ]

    def check(self, fn):
        for cfg, env, checks, want in self.rows(fn):
            got = fn(cfg, env, checks)
            if got != want:
                raise AssertionError("%r %r %r -> %r, want %r"
                                     % (cfg, env, [c.state for c in checks], got, want))

    def test_6_the_decision(self):
        self.check(setup_ui.should_show_setup)

    def test_6_sabotage_ignoring_finished_is_caught(self):
        with self.assertRaises(AssertionError):
            self.check(_ignores_finished)

    def test_first_failing(self):
        self.assertEqual(setup_ui.first_failing(
            [_chk("engine", "MISSING"), _chk("signin", "SKIPPED")]), "engine")
        self.assertEqual(setup_ui.first_failing(
            [_chk("engine", "PASS"), _chk("signin", "MISSING")]), "signin")
        self.assertEqual(setup_ui.first_failing([_chk("engine", "PASS")]), "done")


# ------------------------------------------------------------- 7, 8, 9
class TestSteps(Base):
    def test_7_updates_page(self):
        d = self.open("updates")
        box = find(d.page["updates"], QtWidgets.QCheckBox, "SuUpdates")
        # off until the person says yes: a fresh profile starts unticked
        self.assertFalse(box.isChecked())
        self.assertIn("off unless you tick the box", d.page["updates"].line.text())
        d.btn_skip.click()
        self.assertNotIn("update_check", self.settings_json())
        d.go("updates")
        d.btn_next.click()                      # Next alone: still off
        self.assertIs(self.settings_json().get("update_check"), False)
        d.go("updates")
        box.setChecked(True)
        d.btn_next.click()
        self.assertIs(self.settings_json().get("update_check"), True)
        d.go("updates")
        box.setChecked(False)
        d.btn_next.click()
        self.assertIs(self.settings_json().get("update_check"), False)

    def test_7b_updates_page_shows_a_stored_yes(self):
        self.settings.update(update_check=True)
        d = self.open("updates")
        self.assertTrue(find(d.page["updates"], QtWidgets.QCheckBox, "SuUpdates").isChecked())

    def test_8_style_page_with_the_picker(self):
        d = self.open("style")
        pg = d.page["style"]
        picker = find(pg, QtWidgets.QWidget, "StyleTastePicker")
        self.assertIsNotNone(picker)
        self.assertFalse(picker.autocommit)
        commits = self.stub.TastePicker.commits
        d.btn_skip.click()
        self.assertEqual(len(commits), 0)
        d.go("style")
        d.btn_next.click()
        self.assertEqual(len(commits), 1)
        self.assertEqual(d.current(), "updates")

    def test_8b_failed_commit_still_moves_on(self):
        self.stub.TastePicker.commit = lambda self: False
        d = self.open("style")
        d.btn_next.click()
        self.assertEqual(d.current(), "updates")
        self.assertEqual(d.page["style"].status.text.text(),
                         "Could not save your style. You can set it later in Settings.")

    def test_8c_no_style_module_no_step(self):
        with_style = self.open("engine")
        n_with = len(with_style.shown_steps())
        sys.modules["acadagent.style_ui"] = None
        d = self.open("engine")
        self.assertNotIn("style", d.shown_steps())
        self.assertNotIn("style", d.page)
        self.assertEqual(len(d.shown_steps()), n_with - 1)
        self.assertEqual(d.count.text(), "Step 1 of %d" % (n_with - 1))

    def test_9_the_rail(self):
        d = self.open("engine")
        rail = [b.property("step") for b in d.findChildren(QtWidgets.QPushButton, "SuStep")
                if b.isVisibleTo(d)]
        want = ["engine", "signin"] + (["sandbox"] if LINUX else []) + \
            ["style", "updates", "done"]
        self.assertEqual(rail, want)
        self.assertNotIn("welcome", rail)
        self.assertNotIn("tools", rail)
        self.assertEqual(d.count.text(), "Step 1 of %d" % len(rail))
        d.go("tools")
        self.assertIs(d.pages.currentWidget(), find(d, QtWidgets.QWidget, "SuPage_tools"))
        self.assertFalse(d.count.isVisibleTo(d))
        self.assertEqual(d.btn_next.text(), "Back to the summary")
        d.btn_next.click()
        self.assertEqual(d.current(), "done")

    def test_9b_open_setup_tools_and_one_window(self):
        d = setup_ui.open_setup("tools")
        self.dialogs.append(d)
        self.assertEqual(d.current(), "tools")
        self.assertFalse(d.count.isVisibleTo(d))
        again = setup_ui.open_setup("signin")
        self.assertIs(again, d)
        self.assertEqual(d.current(), "signin")
        self.assertEqual(d.windowTitle(), "Set up Prompt2Product")
        self.assertEqual(d.objectName(), "Setup")

    def test_9c_done_finishes_setup(self):
        d = self.open("done")
        self.assertEqual(d.btn_next.text(), "Done")
        d.btn_next.click()
        self.assertIs(self.settings_json()["setup"]["finished"], True)
        self.assertIn("done", self.events)

    def test_9d_fits_1280x720(self):
        d = self.open("engine")
        style_box = QtCore.QRect(0, 0, 1280, 720)
        from acadagent import style
        style.fit_to_screen(d, 880, 620, avail=style_box)
        self.assertLessEqual(d.width(), 1200)
        self.assertLessEqual(d.height(), 640)
        for sid, pg in d.page.items():
            self.assertTrue(pg.findChild(QtWidgets.QScrollArea), sid)


# ------------------------------------------------------------------ 10
BANNED = ("Build engine", "Safety sandbox", "Setup assistant", "Open setup",
          "Atech AI CAD")
WORDING_FILES = ("setup_ui.py", "setup_chips.py", "setup_check.py", "doctor.py")


def ui_strings(src):
    """(line, text) of every string constant that is not a docstring."""
    tree = ast.parse(src)
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docs.add(id(first.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docs:
            yield node.lineno, node.value


def wording_problems(src, name="<src>"):
    out = []
    for line, text in ui_strings(src):
        for bad in BANNED:
            if bad in text:
                out.append((name, line, bad))
        if "—" in text:
            out.append((name, line, "em-dash"))
        if "..." in text:
            out.append((name, line, "three dots"))
    return out


class TestWording(unittest.TestCase):
    def test_10_wording(self):
        found = []
        for fn in WORDING_FILES:
            with open(os.path.join(PKG, fn), encoding="utf-8") as fh:
                found += wording_problems(fh.read(), fn)
        self.assertEqual(found, [])

    def test_10_sabotage_fixture_is_flagged(self):
        fixture = ('X = "Open the Setup assistant..."\n'
                   'Y = "Build engine — Safety sandbox"\n'
                   'def f():\n    """Atech AI CAD in a docstring is fine..."""\n')
        got = {p[2] for p in wording_problems(fixture)}
        self.assertEqual(got, {"Setup assistant", "three dots", "Build engine",
                               "em-dash", "Safety sandbox"})

    def test_install_mode_is_a_measured_choice(self):
        self.assertIn(setup_ui.INSTALL_MODE, ("embedded", "external"))
        self.assertGreaterEqual(setup_ui.INSTALL_QUIET_S, 45)
        self.assertLessEqual(setup_ui.INSTALL_QUIET_S, 120)
        self.assertEqual(setup_ui.INSTALL_ARGV["claude"],
                         ["/bin/bash", "-c", claude_cli.INSTALL_COMMAND])
        with open(os.path.join(PKG, "setup_ui.py"), encoding="utf-8") as fh:
            src = fh.read()
        if setup_ui.INSTALL_MODE == "embedded":   # only with the gate's numbers
            self.assertIn("MEASURED", src.split("INSTALL_MODE =")[0][-700:])

    def test_summary_row_says_inside_the_app_not_image(self):
        """Final review (image-placeholder): the Summary showed
        "at <image>/usr/bin/freecadcmd"; the report keeps <image>."""
        with mock.patch.dict(os.environ, {"APPDIR": "/tmp/.mount_Prompt2Xyz"}):
            detail = setup_check.tilde("FreeCAD's command-line program, at "
                                       "/tmp/.mount_Prompt2Xyz/usr/bin/freecadcmd.")
        self.assertIn("<image>", detail)                  # what the report says
        row = setup_ui.StatusRow()
        self.addCleanup(row.deleteLater)
        row.set_check(setup_check._check("freecadcmd", setup_check.PASS, detail))
        self.assertEqual(row.detail.text(),
                         "FreeCAD's command-line program, inside the app.")
        self.assertNotIn("<image>", row.detail.text())
        row.set(setup_check.PASS, "Ready", "at ~/bin/claude")   # others untouched
        self.assertEqual(row.detail.text(), "at ~/bin/claude")

    def test_names_are_the_feature_name(self):
        self.assertEqual(setup_ui.TITLE, "Set up Prompt2Product")
        self.assertEqual(setup_chips.MENU_LABEL, "Set up Prompt2Product…")


# ------------------------------------------------------------------ 11
class TestThreads(Base):
    def test_11_workers_are_joined(self):
        d = self.open("engine")
        d.recheck()
        d.recheck()
        self.assertTrue(setup_ui._LIVE)
        d.close()
        self.assertTrue(wait_for(lambda: not setup_ui._LIVE, 10.0), setup_ui._LIVE)
        pump(3000 if setup_ui._LIVE else 100)
        self.assertEqual(setup_ui._LIVE, set())
        self.assertTrue(setup_ui.shutdown())

    def test_11c_quitting_during_a_job_starts_no_new_check(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", "echo working; sleep 30"]
        d = setup_ui.open_setup("engine")
        d.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        self.dialogs.append(d)
        self.wait_state(d, "engine", setup_check.MISSING)
        d.page["engine"].btn_install.click()
        self.assertEqual(d.job_kind(), "install")
        self.assertTrue(wait_for(lambda: not setup_ui._LIVE, 10.0), setup_ui._LIVE)
        made = []
        real = setup_ui.CheckWorker

        def counting(*a, **k):
            made.append(a)
            return real(*a, **k)
        with mock.patch.object(setup_ui, "CheckWorker", counting):
            self.assertTrue(setup_ui.shutdown(5000))
        self.assertIsNone(d.job_kind())
        self.assertEqual(made, [], "a check was started while the app quits")

    def test_11b_an_older_answer_is_ignored(self):
        d = self.open("engine", run_checks=False)
        new = setup_check._check("engine", setup_check.PASS, "Claude Code 2.1.332, at x.")
        old = setup_check._check("engine", setup_check.MISSING, "old")
        d._gen[None] = 2

        class W(QtCore.QObject):
            done = QtCore.Signal(object)
        for tag, checks in (((None, 2), [new]), ((None, 1), [old])):
            w = W()
            w.tag = tag
            d._after[tag] = None
            w.done.connect(d._on_checks)
            w.done.emit(checks)
        self.assertEqual(d.check("engine").state, setup_check.PASS)


if __name__ == "__main__":
    unittest.main()
