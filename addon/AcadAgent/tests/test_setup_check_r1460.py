"""R1460: setup_check and distro - the measured setup facts (SPEC-packaging 6.2, 6.3, 6.7).

Built python (the real acadagent modules; no QApplication):
    cd addon/AcadAgent/tests && $PY -m unittest -v test_setup_check_r1460
"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _setup_fixtures import (AUTH_HELP_2_1_332, FAKE_BWRAP_BLOCKED,  # noqa: E402
                             _SetupIsolated, write_exe)

from acadagent import distro, sandbox, setup_check as sc  # noqa: E402

LINUX = sys.platform.startswith("linux")

OS_RELEASES = {
    "ubuntu": ('NAME="Ubuntu"\nVERSION_ID="24.04"\nID=ubuntu\nID_LIKE=debian\n', "apt"),
    "fedora": ('NAME="Fedora Linux"\nVERSION_ID=41\nID=fedora\n', "dnf"),
    "arch": ('NAME="Arch Linux"\nID=arch\n', "pacman"),
    "cachyos": ('NAME="CachyOS Linux"\nID=cachyos\nID_LIKE=arch\n', "pacman"),
    "tumbleweed": ('NAME="openSUSE Tumbleweed"\nID="opensuse-tumbleweed"\n'
                   'ID_LIKE="opensuse suse"\n', "zypper"),
    "alpine": ('NAME="Alpine Linux"\nID=alpine\n', "apk"),
    "unknown": ('NAME="Somewhere OS"\nID=somewhere\nID_LIKE=nowhere\n', ""),
}


def _by_id(checks):
    return {c.id: c for c in checks}


def _state_of(auth_result):
    """The signin state mapping run_checks uses for auth_status()'s first
    value (True / False / None). Kept as a copy here so a sabotaged copy
    can be checked against case 4's assertion."""
    return {True: sc.PASS, False: sc.MISSING}.get(auth_result, sc.UNKNOWN)


class SetupCheckCases(_SetupIsolated):

    def setUp(self):
        super().setUp()
        self.env.set("ATECH_SANDBOX_ISOLATION", "bwrap")   # no bwrap probe needed

    # 1 ----------------------------------------------------------------
    def test_01_nothing_installed(self):
        checks = _by_id(sc.run_checks(engine="claude"))
        eng = checks["engine"]
        self.assertEqual(eng.state, sc.MISSING)
        self.assertEqual(eng.title, "AI engine")
        self.assertTrue(eng.required)
        self.assertEqual(eng.fix_command, self.claude_cli.INSTALL_COMMAND)
        self.assertEqual(eng.fix_url, self.claude_cli.INSTALL_URL)
        self.assertTrue(eng.runnable)
        self.assertEqual(checks["signin"].state, sc.SKIPPED)
        self.assertEqual(checks["signin"].detail, "Install the AI engine first.")
        act = sc.install_action("claude")
        self.assertIs(act, sc.INSTALL_ACTIONS["claude"])
        self.assertEqual(act.label, "Install Claude Code")
        self.assertEqual(act.command, self.claude_cli.INSTALL_COMMAND)
        self.assertTrue(act.runnable)
        self.assertFalse(sc.INSTALL_ACTIONS["codex"].runnable)
        self.assertFalse(sc.INSTALL_ACTIONS["cursor"].runnable)
        self.assertEqual(sc.exit_code(list(checks.values())), 1)
        # Codex is never installed by the app (runnable False).
        codex = _by_id(sc.run_checks(["engine"], engine="codex"))["engine"]
        self.assertEqual(codex.state, sc.MISSING)
        self.assertFalse(codex.runnable)
        self.assertEqual(codex.fix_command, self.codex_cli.INSTALL_COMMAND)

    def test_01b_titles_and_order(self):
        checks = sc.run_checks(engine="claude")
        ids = [c.id for c in checks]
        self.assertEqual(ids[:4], ["engine", "signin", "freecadcmd", "sandbox"])
        self.assertEqual([c.title for c in checks[:4]],
                         ["AI engine", "Signed in", "FreeCAD", "Design sandbox"])
        self.assertEqual([c.required for c in checks[:4]], [True, True, True, False])
        self.assertEqual(ids, [i for i in sc.ORDER if i in ids])
        # fuse and the menu entry only inside an AppImage.
        self.assertNotIn("fuse", ids)
        self.assertNotIn("desktop_entry", ids)
        app = sc.run_checks(env=dict(os.environ, APPIMAGE="/x/P.AppImage"),
                            engine="claude", deep=False)
        self.assertIn("fuse", [c.id for c in app])
        self.assertIn("desktop_entry", [c.id for c in app])
        for words in ("Build engine", "Safety sandbox"):
            for c in checks:
                self.assertNotIn(words, c.title + c.detail)

    # 2 ----------------------------------------------------------------
    def test_02_signed_out_with_auth_login(self):
        self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH", '{"loggedIn": false}')
        self.env.set("FAKE_CLAUDE_AUTH_EXIT", "1")
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        checks = _by_id(sc.run_checks(engine="claude"))
        self.assertEqual(checks["engine"].state, sc.PASS)
        s = checks["signin"]
        self.assertEqual(s.state, sc.MISSING)
        self.assertEqual(s.detail, "Not signed in.")
        self.assertEqual(s.fix_command, "claude auth login")
        self.assertTrue(s.runnable)
        self.assertEqual(sc.exit_code(list(checks.values())), 1)

    def test_02b_signed_out_older_cli(self):
        self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH", '{"loggedIn": false}')
        self.env.set("FAKE_CLAUDE_AUTH_HELP_EXIT", "1")
        s = _by_id(sc.run_checks(["signin"], engine="claude"))["signin"]
        self.assertEqual(s.state, sc.MISSING)
        self.assertEqual(s.fix_command, self.claude_cli.LOGIN_COMMAND)
        self.assertFalse(s.runnable)

    # 3 ----------------------------------------------------------------
    def test_03_signed_in(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH", '{"loggedIn": true, "authMethod": "claude.ai"}')
        self.env.set("FAKE_CLAUDE_AUTH_EXIT", "0")
        checks = sc.run_checks(engine="claude")
        by = _by_id(checks)
        self.assertEqual(by["signin"].state, sc.PASS)
        self.assertEqual(by["signin"].detail, "Signed in (claude.ai).")
        # The version without the product name repeated, the path with ~.
        self.assertEqual(by["engine"].detail,
                         "Claude Code 2.1.332, at ~/.local/bin/claude.")
        self.assertNotIn(self.home, by["engine"].detail)
        self.assertTrue(os.path.isfile(exe))
        if by["freecadcmd"].state == sc.PASS:
            self.assertEqual(sc.exit_code(checks), 0)
        else:
            self.skipTest("no freecadcmd found here (set ATECH_FREECADCMD)")

    # 4 ----------------------------------------------------------------
    def test_04_garbage_auth_is_unknown(self):
        self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH", "garbage")
        self.env.set("FAKE_CLAUDE_AUTH_EXIT", "0")
        checks = sc.run_checks(engine="claude")
        by = _by_id(checks)
        self.assertEqual(by["signin"].state, sc.UNKNOWN)
        self.assertIn("could not tell", by["signin"].detail)
        with mock.patch.object(sandbox, "find_freecadcmd", return_value="/fc/freecadcmd"):
            self.assertEqual(sc.exit_code(sc.run_checks(engine="claude")), 2)
        # The mapping the assertion pins, and a sabotaged copy that reads
        # "could not tell" as signed in: the same assertion must fail on it.
        ok, _ = self.claude_cli.auth_status()
        self.assertIsNone(ok)
        self.assertEqual(_state_of(ok), sc.UNKNOWN)
        sabotaged = lambda r: {True: sc.PASS, False: sc.MISSING,
                               None: sc.PASS}.get(r, sc.UNKNOWN)
        with self.assertRaises(AssertionError):
            self.assertEqual(sabotaged(ok), sc.UNKNOWN)

    # 5 ----------------------------------------------------------------
    def test_05_pass_is_not_cached(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH", '{"loggedIn": true, "authMethod": "claude.ai"}')
        self.env.set("FAKE_CLAUDE_AUTH_EXIT", "0")
        self.assertEqual(_by_id(sc.run_checks(engine="claude"))["engine"].state, sc.PASS)
        # The CLI updated itself while the app ran: the next run asks again
        # (claude_cli caches --version per binary; run_checks clears it).
        self.env.set("FAKE_CLAUDE_VERSION", "2.1.400 (Claude Code)")
        self.assertIn("Claude Code 2.1.400,",
                      _by_id(sc.run_checks(engine="claude"))["engine"].detail)
        os.remove(exe)
        again = _by_id(sc.run_checks(engine="claude"))
        self.assertEqual(again["engine"].state, sc.MISSING)
        self.assertEqual(again["signin"].state, sc.SKIPPED)

    def test_05b_wrong_path_in_settings(self):
        self.configure(claude_path=os.path.join(self.home, "nope", "claude"))
        eng = _by_id(sc.run_checks(["engine"], engine="claude"))["engine"]
        self.assertEqual(eng.state, sc.MISSING)
        self.assertIn("path set in Settings: ~/nope/claude.", eng.detail)
        self.assertEqual(eng.fix_command, "")

    # 6 ----------------------------------------------------------------
    @unittest.skipUnless(LINUX, "the bubblewrap check is Linux only")
    def test_06_sandbox_commands_per_distro(self):
        self.env.set("ATECH_SANDBOX_ISOLATION", "unshare")
        for name, (text, mgr) in OS_RELEASES.items():
            path = os.path.join(self.tmp, "os-release-" + name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            self.env.set("ATECH_OS_RELEASE", path)
            c = _by_id(sc.run_checks(["sandbox"]))["sandbox"]
            self.assertEqual(c.state, sc.MISSING, name)
            self.assertFalse(c.required)
            self.assertIn("Bubblewrap is not installed", c.detail)
            want = distro.PACKAGES["bubblewrap"].get(mgr, "")
            self.assertEqual(c.fix_command, want, name)
            self.assertEqual(c.fix_url, sc.README_BWRAP_URL)
            self.assertEqual(distro.package_manager(distro.parse_os_release(text)), mgr)
        self.assertEqual(distro.install_command("bubblewrap", distro.parse_os_release(
            OS_RELEASES["cachyos"][0])), "sudo pacman -S bubblewrap")
        self.assertEqual(distro.install_command("bubblewrap", distro.parse_os_release(
            OS_RELEASES["ubuntu"][0])), "sudo apt install bubblewrap")

    @unittest.skipUnless(LINUX, "the bubblewrap check is Linux only")
    def test_06b_bwrap_blocked_and_forced(self):
        self.env.set("ATECH_SANDBOX_ISOLATION", None)
        self.fake_bin("bwrap", FAKE_BWRAP_BLOCKED)
        works, err = sandbox.probe_bwrap()
        self.assertFalse(works)
        self.assertIn("setting up uid map: Permission denied", err)
        c = _by_id(sc.run_checks(["sandbox"]))["sandbox"]
        self.assertEqual(c.state, sc.MISSING)
        self.assertIn("system blocked it: bwrap: setting up uid map: Permission denied",
                      c.detail)
        self.assertEqual(c.fix_command, "")
        os.remove(os.path.join(self.bin, "bwrap"))
        self.assertEqual(sandbox.probe_bwrap(), (False, ""))
        self.assertIn("not installed", _by_id(sc.run_checks(["sandbox"]))["sandbox"].detail)
        self.env.set("ATECH_SANDBOX_ISOLATION", "bwrap")
        c = _by_id(sc.run_checks(["sandbox"]))["sandbox"]
        self.assertEqual(c.state, sc.PASS)
        self.assertEqual(c.detail, "Bubblewrap works. Design scripts are isolated.")

    @unittest.skipUnless(LINUX, "the bubblewrap check is Linux only")
    def test_06c_isolation_caveat_names_the_command(self):
        path = os.path.join(self.tmp, "os-release")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(OS_RELEASES["fedora"][0])
        self.env.set("ATECH_OS_RELEASE", path)
        for mode in ("unshare", "none"):
            text = sandbox.isolation_caveat(mode)
            self.assertTrue(text.endswith(" To install it: sudo dnf install bubblewrap."),
                            text)
        # bwrap installed but blocked (Ubuntu 24.04): no install command,
        # installing it again would change nothing.
        self.fake_bin("bwrap", FAKE_BWRAP_BLOCKED)
        for mode in ("unshare", "none"):
            self.assertNotIn("To install it", sandbox.isolation_caveat(mode))
        os.remove(os.path.join(self.bin, "bwrap"))
        self.assertIn("To install it", sandbox.isolation_caveat("unshare"))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(OS_RELEASES["unknown"][0])
        self.assertNotIn("To install it", sandbox.isolation_caveat("unshare"))
        self.assertIn("full path", sandbox.isolation_caveat("unshare"))
        self.assertIsNone(sandbox.isolation_caveat("bwrap"))
        # reset_isolation forgets the cached answer.
        saved = sandbox._ISOLATION
        try:
            sandbox._ISOLATION = "none"
            sandbox.reset_isolation()
            self.assertIsNone(sandbox._ISOLATION)
        finally:
            sandbox._ISOLATION = saved
        self.assertEqual(sandbox.BWRAP_PROBE[0], "bwrap")
        self.assertIn("--unshare-net", sandbox.BWRAP_PROBE)

    # 7 ----------------------------------------------------------------
    def test_07_freecadcmd_missing(self):
        with mock.patch.object(sandbox, "find_freecadcmd", return_value=None):
            c = _by_id(sc.run_checks(["freecadcmd"]))["freecadcmd"]
        self.assertEqual(c.state, sc.MISSING)
        self.assertTrue(c.required)
        self.assertEqual(c.title, "FreeCAD")
        self.assertEqual(c.fix_url, sc.DOWNLOAD_URL)
        self.assertEqual(sc.exit_code([c]), 1)

    def test_07b_a_detector_that_raises_is_unknown(self):
        with mock.patch.object(sandbox, "find_freecadcmd", side_effect=RuntimeError("boom")):
            c = _by_id(sc.run_checks(["freecadcmd"]))["freecadcmd"]
        self.assertEqual(c.state, sc.UNKNOWN)
        self.assertIn("boom", c.detail)
        self.assertEqual(sc.exit_code([c]), 2)

    # 8 ----------------------------------------------------------------
    def test_08_reports_never_show_home(self):
        exe = self.fake_claude()
        self.env.set("FAKE_CLAUDE_AUTH", '{"loggedIn": false}')
        self.env.set("FAKE_CLAUDE_AUTH_HELP", AUTH_HELP_2_1_332)
        checks = sc.run_checks(engine="claude")
        text = sc.report_text(checks, home=self.home)
        js = sc.report_json(checks, home=self.home)
        dumped = json.dumps(js)
        for out in (text, dumped):
            self.assertNotIn(self.MARK, out)
            self.assertNotIn(self.home, out)
        self.assertIn("~/.local/bin/claude", text)
        self.assertIn("  PASS     AI engine          Claude Code 2.1.332, at ~/", text)
        self.assertIn("  MISSING  Signed in          Not signed in.\n"
                      "           Fix: claude auth login\n", text)
        self.assertNotIn("(Claude Code)", text)
        self.assertRegex(text.splitlines()[0], r"^Prompt2Product \S+ setup check$")
        self.assertTrue(text.splitlines()[1].startswith("System: "))
        self.assertRegex(text, r"Required: \d of 3 pass\.\n$")
        self.assertEqual(json.loads(dumped), js)
        self.assertEqual(js["schema"], 1)
        self.assertEqual(js["engine"], "claude")
        self.assertEqual(js["exit"], sc.exit_code(checks))
        self.assertEqual(js["required_total"], 3)
        self.assertEqual(set(js["checks"][0]),
                         {"id", "title", "state", "required", "detail",
                          "fix_command", "fix_url"})
        # tilde(): the marker is gone, a look-alike folder is left alone.
        self.assertEqual(sc.tilde(exe, self.home), "~/.local/bin/claude")
        self.assertEqual(sc.tilde(self.home + "x/a", self.home), self.home + "x/a")
        self.env.set("APPDIR", os.path.join(self.tmp, ".mount_P2Pabc"))
        self.assertEqual(sc.tilde(os.path.join(self.tmp, ".mount_P2Pabc", "usr", "bin")),
                         "<image>/usr/bin")

    MARK = "zz-home-marker-q7"
    HOME_NAME = "zz-home-marker-q7"

    # 9 ----------------------------------------------------------------
    def test_09_shallow_starts_no_process(self):
        self.fake_claude()
        self.env.set("ATECH_SANDBOX_ISOLATION", None)

        started = []

        def refuse(*a, **k):
            started.append(a)
            raise AssertionError("a process was started: %r" % (a,))

        with mock.patch.object(subprocess, "run", refuse), \
                mock.patch.object(subprocess, "Popen", refuse):
            checks = _by_id(sc.run_checks(engine="claude", deep=False))
            choices = sc.engine_choices(deep=False)
        self.assertEqual(started, [])
        for cid in ("engine", "signin"):
            self.assertEqual(checks[cid].state, sc.UNKNOWN, cid)
            self.assertEqual(checks[cid].detail, "Not checked yet.")
        if LINUX:
            self.assertEqual(checks["sandbox"].state, sc.UNKNOWN)
        self.assertEqual([c.id for c in choices],
                         ["engine:claude", "engine:codex", "engine:cursor"])
        # Sabotage: the same spy catches a deep run (claude --version), and
        # the check that could not ask says so instead of passing.
        with mock.patch.object(subprocess, "run", refuse), \
                mock.patch.object(subprocess, "Popen", refuse):
            deep = _by_id(sc.run_checks(["engine"], engine="claude"))
        self.assertTrue(started)
        self.assertEqual(deep["engine"].state, sc.UNKNOWN)
        self.assertIn("did not answer", deep["engine"].detail)

    def test_09b_engine_choices(self):
        self.fake_claude()
        got = _by_id(sc.engine_choices())
        self.assertEqual(got["engine:claude"].state, sc.PASS)
        self.assertEqual(got["engine:codex"].state, sc.MISSING)
        self.assertEqual(got["engine:cursor"].state, sc.MISSING)
        self.assertEqual(got["engine:claude"].title, "AI engine")
        self.assertTrue(got["engine:claude"].required)
        self.assertIsNone(sc.install_action("claude"))
        self.assertEqual(sc.install_action("codex").label, "How to install Codex")
        self.assertEqual(sc.install_action("cursor").label, "How to install Cursor CLI")

    # 10 ---------------------------------------------------------------
    def test_10_parse_os_release(self):
        info = distro.parse_os_release(
            '# a comment\n\nNAME="openSUSE Tumbleweed"\n'
            "ID='opensuse-tumbleweed'\n  ID_LIKE=\"opensuse suse\"  \n"
            'PRETTY_NAME="A \\"quoted\\" name"\nnot a line\n=nokey\n')
        self.assertEqual(info["NAME"], "openSUSE Tumbleweed")
        self.assertEqual(info["ID"], "opensuse-tumbleweed")
        self.assertEqual(info["ID_LIKE"], "opensuse suse")
        self.assertEqual(info["PRETTY_NAME"], 'A "quoted" name')
        self.assertNotIn("", info)
        self.assertEqual(distro.package_manager(info), "zypper")
        self.assertEqual(distro.package_manager({}), "")
        # ID wins over ID_LIKE; ID_LIKE words are tried in order.
        self.assertEqual(distro.package_manager({"ID": "arch", "ID_LIKE": "debian"}), "pacman")
        self.assertEqual(distro.package_manager({"ID": "x", "ID_LIKE": "y fedora debian"}), "dnf")
        self.assertEqual(distro.parse_os_release("#ID=arch\n# ID=arch\nID=alpine\n"),
                         {"ID": "alpine"})
        self.assertEqual(distro.install_command("bubblewrap", {}), "")
        self.assertEqual(distro.install_command("no-such-package", {"ID": "arch"}), "")
        path = os.path.join(self.tmp, "osr")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("ID=alpine\n")
        self.env.set("ATECH_OS_RELEASE", path)
        self.assertEqual(distro.read_os_release(), {"ID": "alpine"})
        self.assertEqual(distro.install_command("fuse3"), "sudo apk add fuse3")
        self.assertEqual(distro.read_os_release(os.path.join(self.tmp, "nope")), {})

    # extras -----------------------------------------------------------
    def test_11_optional_checks(self):
        env = dict(os.environ, APPIMAGE=os.path.join(self.tmp, "P.AppImage"))
        by = _by_id(sc.run_checks(env=env, os_release={"ID": "ubuntu"}))
        if LINUX:
            self.assertEqual(by["fuse"].state, sc.MISSING)     # PATH has no fusermount
            self.assertEqual(by["fuse"].fix_command, "sudo apt install fuse3")
            self.assertEqual(by["desktop_entry"].state, sc.MISSING)
            write_exe(os.path.join(self.home, ".local", "share", "applications",
                                   "dev.atech.Prompt2Product.desktop"), "[Desktop Entry]\n")
            self.fake_bin("fusermount3", "#!/bin/sh\nexit 0\n")
            by = _by_id(sc.run_checks(env=env, os_release={"ID": "ubuntu"}))
            self.assertEqual(by["fuse"].state, sc.PASS)
            self.assertEqual(by["desktop_entry"].state, sc.PASS)
        sdk = by["sdk"]
        self.assertEqual(sdk.state, sc.MISSING)
        self.assertIn("It installs with uv", sdk.detail)        # no uv on PATH
        self.assertEqual(sdk.fix_url, sc.UV_URL)
        self.fake_bin("uv", "#!/bin/sh\nexit 0\n")
        sdk = _by_id(sc.run_checks(["sdk"]))["sdk"]
        from acadagent import sdk_tools
        # R1785: the release the app is made for, not whatever is newest
        self.assertEqual(sdk.fix_command, sdk_tools.INSTALL_COMMAND)
        self.assertRegex(sdk.fix_command, r"^uv tool install atech==\d")
        self.assertFalse(sdk.required)
        self.assertEqual(sc.short_version("2.1.332 (Claude Code)"), "2.1.332")
        self.assertEqual(sc.short_version("codex-cli 0.162.1"), "0.162.1")
        self.assertEqual(sc.short_version("weird"), "weird")
        self.assertEqual(sc.required_failing([]), [])

    def test_12_exit_codes(self):
        mk = lambda cid, state, req=True: sc.Check(cid, cid, state, "", "", "", req, False)
        self.assertEqual(sc.exit_code([mk("a", sc.PASS), mk("b", sc.MISSING, False)]), 0)
        self.assertEqual(sc.exit_code([mk("a", sc.PASS), mk("b", sc.UNKNOWN)]), 2)
        self.assertEqual(sc.exit_code([mk("a", sc.UNKNOWN), mk("b", sc.MISSING)]), 1)
        self.assertEqual(sc.exit_code([mk("a", sc.SKIPPED)]), 1)
        self.assertEqual([c.id for c in sc.required_failing(
            [mk("a", sc.PASS), mk("b", sc.UNKNOWN), mk("c", sc.MISSING, False)])], ["b"])


if __name__ == "__main__":
    unittest.main()
