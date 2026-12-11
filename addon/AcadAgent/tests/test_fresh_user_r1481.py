"""R1481: a fresh user from the doctor to a ready chat (SPEC-packaging 12, PKG-6).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
        <built python> -m unittest -v test_fresh_user_r1481

An empty temp HOME, PATH=/usr/bin:/bin, the fakes of R1470 (the fake
claude and its installer, the spy: no terminal window opens, no real
installer runs, no browser opens):

    `prompt2product --doctor` (doctor.py, a subprocess) exits 1
    -> the app starts: setup_chips.start, the chat, the Home chips
    -> "Set up Prompt2Product": install (fake installer, in the window)
    -> sign in (fake login, the code typed into the window)
    -> design sandbox (whatever this computer has: Next or Skip)
    -> your style (the REAL style_ui.TastePicker, a temp taste file)
    -> updates (unticked at first; the person ticks it) -> Done
    then setup.finished and update_check are true, Home shows no "Finish
    setup", the chat shows no missing or sign-in notice, and the doctor
    (same HOME) exits 0.

Sabotage: the same run with the sign-in step skipped ends with the doctor
exiting 1 and the chat showing the sign-in notice.
"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import test_setup_wiring_r1480 as tw  # noqa: E402  (sets the providers flag and HOME)

from PySide6 import QtWidgets  # noqa: E402

from acadagent import (claude_cli, setup_check, setup_chips, setup_ui,  # noqa: E402
                       style_ui)

DOCTOR = os.path.join(os.path.dirname(HERE), "acadagent", "doctor.py")
SYS_PATH = "/usr/bin:/bin"
pump, wait_for = tw.pump, tw.wait_for


def tearDownModule():
    tw.tearDownModule()


class FreshUser(tw.Wiring):

    def setUp(self):
        super().setUp()
        # The system folders only, as a fresh desktop session has them; the
        # test's own folder (the fake curl) last, for a machine without curl.
        self.env.set("PATH", SYS_PATH + ":" + self.bin)
        self.env.set("FAKE_CLAUDE_AUTH_HELP", tw.tsu.AUTH_HELP_2_1_332)
        self.mw = QtWidgets.QMainWindow()
        self.others.append(self.mw)

    # --------------------------------------------------------- doctor
    def doctor(self):
        env = {"HOME": self.home, "PATH": SYS_PATH, "LANG": "C.UTF-8",
               "SHELL": "/bin/false", "QT_QPA_PLATFORM": "offscreen",
               "ATECH_FREECADCMD": os.environ["ATECH_FREECADCMD"],
               "FAKE_CLAUDE_AUTH_HELP": tw.tsu.AUTH_HELP_2_1_332}
        # the app's settings file lives in the test's config folder; the
        # doctor reads ~/.config/acadagent of its HOME, so give it the same
        cfg_dir = os.path.join(self.home, ".config", "acadagent")
        os.makedirs(cfg_dir, exist_ok=True)
        if os.path.isfile(self.settings.CONFIG_PATH):
            with open(self.settings.CONFIG_PATH, encoding="utf-8") as src, \
                    open(os.path.join(cfg_dir, "settings.json"), "w",
                         encoding="utf-8") as dst:
                dst.write(src.read())
        out = subprocess.run([sys.executable, "-I", DOCTOR, "--json"],
                             capture_output=True, text=True, env=env,
                             cwd=self.tmp, timeout=120)
        data = json.loads(out.stdout)
        self.assertEqual(data["exit"], out.returncode, out.stderr)
        return out.returncode, {c["id"]: c["state"] for c in data["checks"]}

    # --------------------------------------------------------- the app
    def start_app(self):
        """What the shell does once the window is up (R1480)."""
        tour = []
        for p in (mock.patch.object(setup_chips, "_update_tick", lambda: None),):
            p.start()
            self.addCleanup(p.stop)
        setup_chips.start(self.mw, on_setup_not_needed=lambda: tour.append(1))
        self.assertTrue(wait_for(lambda: setup_chips._LAST_CHECKS is not None
                                 and bool(tour), 20),
                        "the start-up check never answered")
        self.chat = self.make_panel()
        self.chips = setup_chips.HomeChips(self.mw)
        self.others.append(self.chips)
        return tour

    def walk(self, sign_in=True):
        d = setup_ui.open_setup(None, self.mw)
        self.dialogs.append(d)
        # 1. AI engine: install it in the window (the fake installer)
        self.wait_state(d, "engine", setup_check.MISSING)
        self.assertEqual(d.current(), "engine")
        pg = d.page["engine"]
        pump(100)
        self.assertEqual(pg.btn_install.text(), "Install it for me")
        pg.btn_install.click()
        self.wait_state(d, "engine", setup_check.PASS, 15)
        self.assertTrue(wait_for(lambda: d.job_kind() is None, 10))
        self.assertTrue(wait_for(lambda: d.btn_next.isEnabled(), 5))
        pump(200)
        if d.current() == "engine":     # the window moves on by itself after
            d.btn_next.click()          # the install when nobody navigated
        # 2. sign in: the fake login prints the address, the code is typed
        self.assertEqual(d.current(), "signin")
        self.wait_state(d, "signin", setup_check.MISSING, 15)
        sp = d.page["signin"]
        if sign_in:
            self.assertTrue(wait_for(lambda: sp.btn_signin.isVisibleTo(d), 10))
            sp.btn_signin.click()
            self.assertTrue(wait_for(lambda: sp.code_row.isVisibleTo(d), 10),
                            "the code field never showed")
            sp.btn_open.click()
            sp.code_input.setText("THE-CODE")
            sp.btn_send.click()
            self.wait_state(d, "signin", setup_check.PASS, 15)
            self.assertTrue(wait_for(lambda: d.job_kind() is None, 10))
            self.assertTrue(wait_for(lambda: d.btn_next.isEnabled(), 5))
            d.btn_next.click()
        else:
            d.btn_skip.click()
        # 3. design sandbox: whatever this computer has
        if d.current() == "sandbox":
            self.assertTrue(wait_for(lambda: d.check("sandbox") is not None, 15))
            if d.check("sandbox").state == setup_check.PASS:
                d.btn_next.click()
            else:
                d.btn_skip.click()
        # 4. your style: the real picker
        self.assertEqual(d.current(), "style")
        picker = d.page["style"].picker
        self.assertIsInstance(picker, style_ui.TastePicker)
        pid = style_ui._S().PRESET_IDS[0]
        picker.tiles[pid].click()
        d.btn_next.click()
        # 5. updates: unticked until the person says yes; this one does
        self.assertEqual(d.current(), "updates")
        box = d.page["updates"].box
        self.assertFalse(box.isChecked())
        box.setChecked(True)
        d.btn_next.click()
        # 6. the summary, Done
        self.assertEqual(d.current(), "done")
        self.assertEqual(d.btn_next.text(), "Done")
        d.btn_next.click()
        pump(200)
        return pid

    def settle(self):
        """Wait until the chips and the chat measured again."""
        self.assertTrue(wait_for(lambda: not setup_ui._LIVE, 20), setup_ui._LIVE)
        # a re-probe may wait for the end of its 2 s gap (R1480)
        self.assertTrue(wait_for(lambda: self.chat._setup_probe_timer is None, 5))
        self.assertTrue(wait_for(lambda: self.chat._backend_state != "checking", 15))
        pump(300)

    # --------------------------------------------------------- the runs
    def test_fresh_user_end_to_end(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", self.fake_installer()]
        code, states = self.doctor()
        self.assertEqual(code, 1)
        self.assertEqual(states["engine"], "MISSING")
        tour = self.start_app()
        self.assertEqual(tour, [1], "offscreen: the window does not open by itself")
        self.assertEqual(self.notice_kind(self.chat), "missing")
        self.assertIn("setup", self.chips.shown())
        self.assertTrue(self.chips.setup_open.text().startswith("Finish setup"))
        pid = self.walk(sign_in=True)
        self.settle()
        cfg = self.settings_json()
        self.assertIs(cfg["setup"]["finished"], True)
        self.assertIs(cfg["update_check"], True)
        S = style_ui._S()
        self.assertEqual(S.taste_default(), S.from_preset(pid))
        self.assertNotIn("setup", self.chips.shown(), "Home still says Finish setup")
        self.assertFalse(self.chips.setup_open.isVisibleTo(self.chips))
        self.assertIsNone(self.notice_kind(self.chat),
                          "the chat still shows the %s notice" % self.notice_kind(self.chat))
        self.assertTrue(self.chat._connected)
        exe = claude_cli.find_claude()
        self.assertIn([exe, "auth", "login"], self.spy.started)
        self.assertEqual(self.opened_urls, [tw.tsu.FAKE_URL])
        code, states = self.doctor()
        self.assertEqual(states["engine"], "PASS")
        self.assertEqual(states["signin"], "PASS")
        self.assertEqual(code, 0, states)

    def test_sabotage_without_the_sign_in_the_doctor_still_fails(self):
        setup_ui.INSTALL_MODE = "embedded"
        setup_ui.INSTALL_ARGV["claude"] = ["/bin/bash", "-c", self.fake_installer()]
        code, _states = self.doctor()
        self.assertEqual(code, 1)
        self.start_app()
        self.walk(sign_in=False)
        self.settle()
        self.assertIs(self.settings_json()["setup"]["finished"], True)
        self.assertEqual(self.notice_kind(self.chat), "auth")
        self.assertIn("setup", self.chips.shown())
        code, states = self.doctor()
        self.assertEqual(states["engine"], "PASS")
        self.assertEqual(states["signin"], "MISSING")
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
