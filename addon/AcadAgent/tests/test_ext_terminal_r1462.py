"""R1462: ext_terminal - the person's own desktop terminal (SPEC-packaging 6.5).

No terminal is started: QProcess.startDetached is replaced by a recorder.

    cd addon/AcadAgent/tests && $PY -m unittest -v test_ext_terminal_r1462
"""
import os
import shlex
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import ext_terminal  # noqa: E402

ALL = [name for name, _ in ext_terminal.TERMINALS]
CMD = ["claude", "auth", "login"]


def fake_which(installed):
    return lambda name: ("/usr/bin/" + name) if name in installed else None


class Candidates(unittest.TestCase):

    def test_order_and_argv(self):
        got = ext_terminal.candidates(CMD, which=fake_which(set(ALL)), platform="linux")
        want = [
            ["/usr/bin/x-terminal-emulator", "-e"] + CMD,
            ["/usr/bin/xdg-terminal-exec"] + CMD,
            ["/usr/bin/gnome-terminal", "--"] + CMD,
            ["/usr/bin/ptyxis", "--"] + CMD,
            ["/usr/bin/kgx", "--"] + CMD,
            ["/usr/bin/konsole", "-e"] + CMD,
            ["/usr/bin/xfce4-terminal", "-e", "claude auth login"],
            ["/usr/bin/kitty"] + CMD,
            ["/usr/bin/alacritty", "-e"] + CMD,
            ["/usr/bin/wezterm", "start", "--"] + CMD,
            ["/usr/bin/foot"] + CMD,
            ["/usr/bin/xterm", "-e"] + CMD,
        ]
        self.assertEqual(got, want)

    def test_only_installed_ones(self):
        got = ext_terminal.candidates(CMD, which=fake_which({"xterm", "konsole"}),
                                      platform="linux")
        self.assertEqual([a[0] for a in got], ["/usr/bin/konsole", "/usr/bin/xterm"])
        self.assertEqual(ext_terminal.candidates(CMD, which=fake_which(set()),
                                                 platform="linux"), [])

    def test_no_command_gives_the_bare_programs(self):
        got = ext_terminal.candidates(None, which=fake_which(set(ALL)), platform="linux")
        self.assertEqual(got, [["/usr/bin/" + n] for n in ALL])

    def test_xfce4_joins_with_shell_quoting(self):
        cmd = ["/bin/bash", "-c", "echo 'hi there'; read -r _"]
        got = ext_terminal.candidates(cmd, which=fake_which({"xfce4-terminal"}),
                                      platform="linux")
        self.assertEqual(got[0][:2], ["/usr/bin/xfce4-terminal", "-e"])
        self.assertEqual(len(got[0]), 3)
        self.assertEqual(shlex.split(got[0][2]), cmd)
        # Sabotage: a plain space join (the old code) does not split back.
        self.assertNotEqual(shlex.split(" ".join(cmd)), cmd)

    def test_not_on_macos(self):
        self.assertEqual(ext_terminal.candidates(CMD, which=fake_which(set(ALL)),
                                                 platform="darwin"), [])


class OpenExternal(unittest.TestCase):

    def setUp(self):
        self.started = []
        self.accept = set()

        def rec(program, args, env, cwd):
            self.started.append((program, list(args), env, cwd))
            return program in self.accept

        p = mock.patch.object(ext_terminal, "_start_detached", rec)
        p.start()
        self.addCleanup(p.stop)

    def test_admin_commands_are_refused(self):
        for cmd in (["sudo", "x"], ["pkexec", "x"], ["/usr/bin/sudo", "apt", "install"],
                    ["/bin/bash", "-c", "sudo apt install bubblewrap"]):
            with self.assertRaises(ValueError, msg=cmd):
                ext_terminal.open_external(cmd)
        self.assertEqual(self.started, [])
        # Not a false alarm on words that only contain the letters.
        with mock.patch.object(ext_terminal.shutil, "which", fake_which(set())):
            self.assertFalse(ext_terminal.open_external(["pseudo-tool", "--sudoers-x"]))

    @unittest.skipIf(sys.platform == "darwin", "the Linux path")
    def test_first_accepted_terminal_wins(self):
        self.accept = {"/usr/bin/konsole"}
        with mock.patch.object(ext_terminal.shutil, "which",
                               fake_which({"gnome-terminal", "konsole", "xterm"})):
            ok = ext_terminal.open_external(CMD, {"A": "1"}, "/tmp")
        self.assertTrue(ok)
        self.assertEqual([s[0] for s in self.started],
                         ["/usr/bin/gnome-terminal", "/usr/bin/konsole"])
        self.assertEqual(self.started[1][1], ["-e"] + CMD)
        self.assertEqual(self.started[1][2], {"A": "1"})
        self.assertEqual(self.started[1][3], "/tmp")

    @unittest.skipIf(sys.platform == "darwin", "the Linux path")
    def test_no_terminal_is_false(self):
        with mock.patch.object(ext_terminal.shutil, "which", fake_which(set())):
            self.assertFalse(ext_terminal.open_external(CMD))
        self.assertEqual(self.started, [])

    @unittest.skipIf(sys.platform == "darwin", "the Linux path")
    def test_default_env_is_the_clean_one(self):
        self.accept = {"/usr/bin/xterm"}
        with mock.patch.object(ext_terminal.shutil, "which", fake_which({"xterm"})), \
                mock.patch.dict(os.environ, {"PYTHONHOME": "/image/usr"}):
            self.assertTrue(ext_terminal.open_external())
        program, args, env, cwd = self.started[0]
        self.assertEqual((program, args), ("/usr/bin/xterm", []))
        self.assertNotIn("PYTHONHOME", env)
        self.assertEqual(cwd, os.path.expanduser("~"))

    def test_macos_runs_a_command_file(self):
        self.accept = {"/usr/bin/open"}
        with mock.patch.object(ext_terminal.sys, "platform", "darwin"):
            self.assertTrue(ext_terminal.open_external(CMD, {}, "/tmp"))
        program, args, _, _ = self.started[0]
        self.assertEqual(program, "/usr/bin/open")
        self.assertEqual(args[:2], ["-a", "Terminal"])
        path = args[2]
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        self.assertTrue(path.endswith(".command"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("exec claude auth login\n", text)
        self.assertIn("rm -f %s" % shlex.quote(path), text)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)


if __name__ == "__main__":
    unittest.main()
