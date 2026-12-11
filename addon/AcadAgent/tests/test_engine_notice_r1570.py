"""R1570: the engine notices (UI spec G, INTEGRATION INT-C11).

Headless against the REAL AgentPanel, with the fakes of
test_ws_chat_panel / round6. Checked:
- not installed: the notice is the first transcript item, its title, a
  one-line body with no backtick, the install command in a selectable code
  row with a working Copy, the guide as a link and "Already installed? Set
  its path" opening Settings on the AI engine page; the action rows with
  and without a notice.engine_install registration; the Welcome's
  examples are hidden;
- signed out: the sign-in command in the code row (login_command_hint()
  when the CLI has it, LOGIN_COMMAND when not), the action rows with and
  without a notice.signin registration, the older CLI's /login in the
  Details; the Welcome keeps its examples;
- codex gets the same notice with its own name and command;
- a notice's code row and URL link survive a transcript snapshot and
  restore; a link that runs a function is not kept;
- sabotage: the old notice text fails the body checks.

RUN (the interpreter that ships):
    QT_QPA_PLATFORM=offscreen dist/build/squashfs-root/usr/bin/python \\
        -m unittest addon/AcadAgent/tests/test_engine_notice_r1570.py -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_chat_robustness as tcr  # noqa: E402  (sets HOME, Qt, settings)
import test_ws_chat_round6 as tr6  # noqa: E402

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from acadagent import claude_cli, codex_cli, engine, panel, ui_slots  # noqa: E402

wait_until = tcr.wait_until
PANEL_900x600 = tr6.PANEL_900x600
TALL = (520, 1000)

#: The not-installed notice before R1570 (panel.py at af4d5f0), kept as a
#: fixture for the sabotage case.
OLD_BODY = ("The chat runs on Claude Code, installed on this computer. "
            "Install it by running this in a terminal:\n\n"
            "    %s\n\n"
            "then sign in by running `%s`, and press Retry. "
            "Instructions: %s\n"
            "Already installed somewhere else? Set its path in "
            "Settings. Or pick another agent engine there."
            % (claude_cli.INSTALL_COMMAND, claude_cli.LOGIN_COMMAND,
               claude_cli.INSTALL_URL))
OLD_TITLE = "Claude Code not found"


def body_problems(title, body):
    """What is wrong with a notice's words (UI spec G): the body is one
    line that ends with a full stop and is short; neither has a backtick."""
    bad = []
    if "\n" in body:
        bad.append("the body has a line break")
    if not body.endswith("."):
        bad.append("the body does not end with a full stop")
    if len(body) > 140:
        bad.append("the body is %d characters" % len(body))
    if "`" in title or "`" in body:
        bad.append("a backtick")
    return bad


class _Base(tr6._Shown):

    def setUp(self):
        super().setUp()
        self.settings_calls = []
        self.patch(self.p, "_on_settings",
                   lambda page=None: self.settings_calls.append(page))
        self.addCleanup(ui_slots.unregister, "notice.engine_install", "t1570")
        self.addCleanup(ui_slots.unregister, "notice.signin", "t1570")

    def missing(self, eng=None):
        self.patch(engine, "current", lambda: eng or engine.CLAUDE)
        self.p._unavailable_kind = "missing"
        self.p._unavailable_why = "claude: not found on PATH"
        self.p._connected = False
        self.fc.mod.ActiveDocument = None

    def signed_out(self):
        self.patch(engine, "current", lambda: engine.CLAUDE)
        self.p._unavailable_kind = "auth"
        self.p._connected = False
        self.fc.mod.ActiveDocument = None

    def first_item(self):
        for i in range(self.p.stream.count()):
            w = self.p.stream.itemAt(i).widget()
            if w is not None and not w.isHidden():
                return w
        return None

    @staticmethod
    def texts(n):
        return [b.text() for b in n.buttons]

    @staticmethod
    def variants(n):
        return [b.property("variant") for b in n.buttons]


# ------------------------------------------------------------ not installed
class TestNotInstalled(_Base):

    def open(self, size=PANEL_900x600):
        self.show_at(size)
        self.missing()
        self.p.new_chat()
        self.settle(0.4)
        return self.p._offline

    def test_the_notice_comes_first_with_its_words(self):
        n = self.open()
        self.assertIsInstance(n, panel.Notice)
        self.assertIs(self.first_item(), n, "the notice is not the first item")
        self.assertEqual(n.spec[0], "Claude Code is not installed")
        body = n.findChild(QtWidgets.QLabel, "NoticeBody").text()
        self.assertEqual(body_problems(n.spec[0], body), [], body)
        # the raw reason stays behind Details, collapsed
        self.assertIsNotNone(n.detail)
        self.assertTrue(n.detail.isHidden())

    def test_code_row_is_selectable_and_copy_works(self):
        n = self.open()
        self.assertEqual(n.code_label.text(), claude_cli.INSTALL_COMMAND)
        self.assertEqual(n.code_label.property("codeText"), "true")
        self.assertEqual(n.code_row.property("codeRow"), "true")
        self.assertTrue(n.code_label.textInteractionFlags()
                        & QtCore.Qt.TextSelectableByMouse)
        cb = QtGui.QGuiApplication.clipboard()
        cb.setText("something else")
        n.copy_btn.click()
        self.assertEqual(cb.text(), claude_cli.INSTALL_COMMAND)
        self.assertEqual(n.copy_btn.text(), "Copied")
        self.assertTrue(wait_until(lambda: n.copy_btn.text() == "Copy",
                                   panel.COPIED_MS / 1000.0 + 2))
        self.assertNotIn(n.copy_btn, n.buttons, "Copy is not an action")

    def test_links_guide_and_set_its_path(self):
        n = self.open()
        html = n.links_label.text()
        self.assertIn('href="%s"' % claude_cli.INSTALL_URL, html)
        self.assertIn("How to install", html)
        self.assertIn("Already installed? Set its path", html)
        self.assertEqual(self.settings_calls, [])
        n.links_label.linkActivated.emit(panel._LINK_HREF + "1")
        self.assertEqual(self.settings_calls, ["SettingsPageEngine"])
        # the URL link opens the browser, never a function
        opened = []
        self.patch(QtGui.QDesktopServices, "openUrl",
                   staticmethod(lambda url: opened.append(url.toString())))
        n.links_label.linkActivated.emit(claude_cli.INSTALL_URL)
        self.assertEqual(opened, [claude_cli.INSTALL_URL])
        self.assertEqual(self.settings_calls, ["SettingsPageEngine"])

    def test_actions_without_a_registration(self):
        n = self.open()
        self.assertEqual(self.texts(n), ["Check again", "Use another engine…"])
        self.assertEqual(self.variants(n), ["primary", "quiet"])
        n.buttons[1].click()
        self.assertEqual(self.settings_calls, ["SettingsPageEngine"])
        probed = []
        self.patch(self.p, "_probe_backend", lambda: probed.append(1))
        n.buttons[0].click()
        self.assertEqual(probed, [1], "Check again re-checks the engine")

    def test_actions_with_a_registration(self):
        got = []
        ui_slots.register_action("notice.engine_install", "t1570",
                                 "Install Claude Code", got.append)
        n = self.open()
        self.assertEqual(self.texts(n), ["Install Claude Code", "Check again",
                                         "Use another engine…"])
        self.assertEqual(self.variants(n), ["primary", "secondary", "quiet"])
        n.buttons[0].click()
        self.assertEqual(got, [n], "the action is called with the notice")

    def test_the_welcome_examples_are_hidden(self):
        self.open(TALL)
        w = self.p._empty
        self.assertIsNotNone(w, "the Welcome's heading and pills stay")
        self.assertTrue(w.rows, "no examples: nothing to test")
        self.assertEqual([r for r in w.rows if not r.isHidden()], [])
        idx = [self.p.stream.indexOf(x) for x in (self.p._offline, w)]
        self.assertLess(idx[0], idx[1], "the notice is above the Welcome")

    def test_codex_gets_its_own_notice(self):
        n = self.p._install_notice(codex_cli)
        self.addCleanup(n.deleteLater)
        self.assertEqual(n.spec[0], "Codex is not installed")
        self.assertEqual(n.code_label.text(), codex_cli.INSTALL_COMMAND)
        self.assertIn(codex_cli.INSTALL_URL, n.links_label.text())
        body = n.findChild(QtWidgets.QLabel, "NoticeBody").text()
        self.assertIn("Codex", body)
        self.assertEqual(body_problems(n.spec[0], body), [])


# ------------------------------------------------------------------ sign-in
class TestSignIn(_Base):

    def open(self, size=PANEL_900x600):
        self.show_at(size)
        self.signed_out()
        self.p.new_chat()
        self.settle(0.4)
        return self.p._offline

    def test_words_and_code_row(self):
        n = self.open()
        self.assertEqual(n.spec[0], "Sign in to Claude Code")
        body = n.findChild(QtWidgets.QLabel, "NoticeBody").text()
        self.assertEqual(body_problems(n.spec[0], body), [], body)
        self.assertEqual(n.code_label.text(), claude_cli.login_command_hint())
        self.assertTrue(n.code_label.textInteractionFlags()
                        & QtCore.Qt.TextSelectableByMouse)
        self.assertIn("/login", n.detail.text())

    def test_code_row_follows_the_hint_and_falls_back(self):
        self.patch(claude_cli, "login_command_hint",
                   lambda exe=None: claude_cli.OLD_LOGIN_HINT)
        n = self.p._auth_notice(self.p._probe_backend_again)
        self.addCleanup(n.deleteLater)
        self.assertEqual(n.code_label.text(), claude_cli.OLD_LOGIN_HINT)
        # a tree without PKG-3's login_command_hint
        self.patch(claude_cli, "login_command_hint", None)
        n2 = self.p._auth_notice(self.p._probe_backend_again)
        self.addCleanup(n2.deleteLater)
        self.assertEqual(n2.code_label.text(), claude_cli.LOGIN_COMMAND)

    def test_actions_without_a_registration(self):
        n = self.open()
        self.assertEqual(self.texts(n), ["Open terminal", "Retry"])
        self.assertEqual(self.variants(n), ["primary", "secondary"])

    def test_actions_with_a_registration(self):
        got = []
        ui_slots.register_action("notice.signin", "t1570", "Sign in here",
                                 got.append)
        n = self.open()
        self.assertEqual(self.texts(n), ["Sign in here", "Open terminal",
                                         "Retry"])
        self.assertEqual(self.variants(n), ["primary", "secondary",
                                            "secondary"])
        n.buttons[0].click()
        self.assertEqual(got, [n])

    def test_a_registration_that_raises_is_logged_not_raised(self):
        def boom(_src):
            raise RuntimeError("setup broke")
        ui_slots.register_action("notice.signin", "t1570", "Sign in here",
                                 boom)
        n = self.open()
        n.buttons[0].click()            # must not raise into Qt
        self.assertEqual(self.texts(n)[0], "Sign in here")

    def test_the_welcome_keeps_its_examples(self):
        self.open(TALL)
        w = self.p._empty
        self.assertIsNotNone(w)
        self.assertTrue([r for r in w.rows if not r.isHidden()],
                        "the sign-in notice must not hide the examples")
        # final review (signin-notice-cut): nothing can be sent while signed
        # out, so the notice comes first, as for the install notice
        idx = [self.p.stream.indexOf(x) for x in (self.p._offline, w)]
        self.assertLess(idx[0], idx[1], "the notice is above the Welcome")

    def test_sign_in_here_is_in_view_at_900x600(self):
        """With the real 'Sign in here' action (setup registers it), every
        notice button is in view, on Home and with no document. Before the
        fix: Retry at 289 in a 273 px viewport."""
        ui_slots.register_action("notice.signin", "t1570", "Sign in here",
                                 lambda _n: None)
        for home in (True, False):
            self.show_at(PANEL_900x600)
            self.signed_out()
            self.p.set_home_shown(home)
            self.p.new_chat()
            self.settle(0.4)
            n = self.p._offline
            self.assertIs(self.first_item(), n, (home, "not the first item"))
            vp = self.p.scroll.viewport()
            self.assertEqual(self.p.scroll.verticalScrollBar().value(), 0)
            for b in n.buttons:
                bottom = b.mapTo(vp, QtCore.QPoint(0, b.height())).y()
                self.assertLessEqual(bottom, vp.height(), (home, b.text(), bottom))
        self.p.set_home_shown(False)


# ---------------------------------------------------------------- sabotage
class TestSabotage(unittest.TestCase):

    def test_the_old_words_fail_the_checks(self):
        bad = body_problems(OLD_TITLE, OLD_BODY)
        self.assertIn("the body has a line break", bad)
        self.assertIn("a backtick", bad)

    def test_the_new_words_pass(self):
        self.assertEqual(body_problems(
            "Claude Code is not installed",
            "The chat needs Claude Code on this computer. Run this in a "
            "terminal, then sign in."), [])


# ------------------------------------------------------------ round trip
class TestRoundTrip(_Base):

    def test_code_row_and_url_link_survive_snapshot_and_restore(self):
        self.p._clear_empty()
        self.p._has_messages = True
        ran = []
        self.p._add(panel.Notice(
            "Run this", "One line.", code="echo hi",
            links=[("Guide", "https://example.org/guide"),
                   ("Do it", lambda: ran.append(1))]))
        kept = self.p._snapshot("owner")
        ent = [e for e in kept["entries"] if e["kind"] == "notice"][-1]
        self.assertEqual(ent["code"], "echo hi")
        self.assertEqual(ent["links"], [["Guide", "https://example.org/guide"]])
        for n in self.p.findChildren(panel.Notice):
            n.hide()
            n.deleteLater()
        self.p._restore(kept)
        back = [n for n in self.p.findChildren(panel.Notice)
                if not n.isHidden() and n.spec[0] == "Run this"]
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0].code_label.text(), "echo hi")
        self.assertIn('href="https://example.org/guide"',
                      back[0].links_label.text())
        self.assertNotIn("Do it", back[0].links_label.text())

    def test_actions_with_their_own_variant_survive_a_restore(self):
        # An action may carry its variant as a third item (the engine
        # notices do): _restore must draw it again, not fail on unpacking.
        self.p._clear_empty()
        self.p._has_messages = True
        ran = []
        self.p._add(panel.Notice(
            "Three items", "One line.",
            actions=[("Go", lambda: ran.append("go"), "primary"),
                     ("Other", lambda: ran.append("other"), "quiet")]))
        kept = self.p._snapshot("owner")
        for n in self.p.findChildren(panel.Notice):
            n.hide()
            n.deleteLater()
        self.assertEqual(self.p._restore(kept), len(kept["entries"]))
        back = [n for n in self.p.findChildren(panel.Notice)
                if not n.isHidden() and n.spec[0] == "Three items"]
        self.assertEqual(len(back), 1)
        self.assertEqual(self.texts(back[0]), ["Go", "Other"])
        self.assertEqual(self.variants(back[0]), ["primary", "quiet"])
        back[0].buttons[1].click()
        self.assertEqual(ran, ["other"])

    def test_kept_links_from_disk_are_urls_only(self):
        self.assertEqual(panel._kept_links(
            [["a", "https://x.org"], ["b", "file:///etc/passwd"],
             ["c", "atech:link/0"], "junk", [1, 2]]),
            [("a", "https://x.org")])
        self.assertIsNone(panel._kept_code(""))
        self.assertIsNone(panel._kept_code(5))
        self.assertEqual(panel._kept_code("ls"), "ls")


if __name__ == "__main__":
    unittest.main()
