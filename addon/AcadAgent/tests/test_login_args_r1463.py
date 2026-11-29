"""R1463: the sign-in command - claude_cli.login_args / login_command_hint.

claude 2.1.332 signs in with `claude auth login` (MEASURED: its `auth --help`
lists login); an older CLI only has /login inside `claude`. login_args()
asks the CLI once per binary (a worker); login_command_hint() only reads
that answer and never starts a process (the sign-in notice is built on the
GUI thread). The panel's "Open terminal" runs [claude, auth, login].

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen $PY -m unittest -v test_login_args_r1463
"""
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _setup_fixtures import AUTH_HELP_2_1_332, _SetupIsolated  # noqa: E402


class LoginArgs(_SetupIsolated):

    def test_measured_help_gives_auth_login(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        self.assertEqual(self.claude_cli.login_args(), ("auth", "login"))
        self.assertEqual(self.claude_cli._LOGIN, {exe: ("auth", "login")})
        # Cached: the second call does not run the CLI again.
        self.assertEqual(self.claude_cli.login_args(exe), ("auth", "login"))
        self.assertEqual(self.calls_made(), [["auth", "--help"]])

    def test_help_that_fails_gives_nothing(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        self.env.set("FAKE_CLAUDE_AUTH_HELP_EXIT", "1")
        self.assertEqual(self.claude_cli.login_args(exe), ())

    def test_help_without_login_gives_nothing(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP",
                     AUTH_HELP_2_1_332.replace("  login [options]", "  logon [options]"))
        self.assertEqual(self.claude_cli.login_args(exe), ())
        # "login" inside a description is not a command line.
        self.claude_cli._LOGIN.clear()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", "Usage: claude auth\nUse login to sign in\n")
        self.assertEqual(self.claude_cli.login_args(exe), ())

    def test_no_claude(self):
        self.assertEqual(self.claude_cli.login_args(), ())
        self.assertEqual(self.claude_cli._LOGIN, {})

    def test_codex_and_cursor(self):
        for mod in (self.codex_cli, self.cursor_cli):
            self.assertEqual(mod.login_args(), mod.LOGIN_ARGS)
            self.assertEqual(mod.login_args("/x/y", 1), ("login",))
            self.assertEqual(mod.login_command_hint(), mod.LOGIN_COMMAND)
        self.assertEqual(self.claude_cli.LOGIN_ARGS, ())   # kept (r870 pins it)


class LoginHint(_SetupIsolated):

    def _no_process(self):
        self.started = []

        def refuse(*a, **k):
            self.started.append(a)
            raise AssertionError("a process was started")

        return mock.patch.multiple(subprocess, run=refuse, Popen=refuse)

    def test_hint_never_starts_a_process(self):
        cli = self.claude_cli
        exe = self.fake_claude()
        with self._no_process():
            self.assertEqual(cli.login_command_hint(), cli.LOGIN_COMMAND)   # not probed yet
            cli._LOGIN[exe] = ()
            self.assertEqual(cli.login_command_hint(), "claude, then type /login")
            self.assertEqual(cli.login_command_hint(exe), "claude, then type /login")
            cli._LOGIN[exe] = ("auth", "login")
            self.assertEqual(cli.login_command_hint(), "claude auth login")
            # Another binary's answer is not this one's.
            self.assertEqual(cli.login_command_hint("/other/claude"), cli.LOGIN_COMMAND)
        self.assertEqual(self.started, [])
        # Sabotage: a hint that asks the CLI (login_args) is caught by the
        # same spy, and gives the wrong text before a probe.
        cli._LOGIN.clear()

        def asking_hint():
            return (cli.LOGIN_COMMAND if cli.login_args() else
                    "claude, then type /login")

        with self._no_process():
            got = asking_hint()
        self.assertTrue(self.started)
        self.assertNotEqual(got, cli.LOGIN_COMMAND)

    def test_hint_after_a_real_probe(self):
        cli = self.claude_cli
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        self.env.set("FAKE_CLAUDE_AUTH_HELP_EXIT", "1")
        cli.login_args(exe)
        self.assertEqual(cli.login_command_hint(), "claude, then type /login")


class PanelOpenTerminal(_SetupIsolated):
    """panel._open_claude_terminal runs the sign-in through ext_terminal."""

    def _call(self):
        from acadagent import ext_terminal, panel
        opened = []

        def record(cmd=None, env=None, cwd=None):
            opened.append(list(cmd))
            return True

        hints = []
        fake_self = types.SimpleNamespace(
            _open_macos_terminal=lambda exe, args=(): panel.AgentPanel._open_macos_terminal(
                fake_self, exe, args),
            _flash_hint=hints.append)
        with mock.patch.object(ext_terminal, "open_external", record):
            panel.AgentPanel._open_claude_terminal(fake_self)
        return opened, hints

    def test_auth_login_when_the_cli_has_it(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        opened, hints = self._call()
        self.assertEqual(opened, [[exe, "auth", "login"]])
        self.assertEqual(hints, [])

    def test_plain_claude_for_an_older_cli(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH_HELP_EXIT", "1")
        opened, _ = self._call()
        self.assertEqual(opened, [[exe]])

    def test_codex(self):
        self.configure(engine="codex")
        opened, _ = self._call()
        self.assertEqual(opened, [["codex", "login"]])


if __name__ == "__main__":
    unittest.main()
