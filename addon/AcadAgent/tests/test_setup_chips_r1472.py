"""R1472: the setup chips, the Settings rows and every PACKAGING ui_slots
registration (SPEC-packaging C8, 7.7, 8.2).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest -v test_setup_chips_r1472

Importing setup_chips only registers (no thread, timer, request or file
write: a sabotaged copy that starts a worker at import is flagged). The
chips read the real settings, integrate and updates modules on a temp
HOME; the update check talks only to a local http.server that counts
requests; settings are written on the GUI thread only.
"""
import http.server
import importlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _setup_fixtures import _SetupIsolated  # noqa: E402

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

import acadagent  # noqa: E402
from acadagent import integrate, setup_check, setup_chips, ui_slots, updates  # noqa: E402

PKG = os.path.join(os.path.dirname(HERE), "acadagent")
ASSET = ("https://github.com/atechdotdev/prompt-to-product/releases/download/"
         "v9.9.9/Prompt2Product-9.9.9-x86_64.AppImage")
PAGE = "https://github.com/atechdotdev/prompt-to-product/releases/tag/v9.9.9"
NOTES = "https://github.com/atechdotdev/prompt-to-product/releases/tag/v9.9.9#notes"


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


def _chk(cid, state):
    return setup_check._check(cid, state, "x")


ALL_PASS = [_chk("engine", "PASS"), _chk("signin", "PASS"), _chk("freecadcmd", "PASS")]
TWO_FAIL = [_chk("engine", "MISSING"), _chk("signin", "SKIPPED"), _chk("freecadcmd", "PASS")]


class _Registry(object):
    """A fresh ui_slots registry for one test, put back afterwards."""

    def __init__(self, case):
        self.saved = ({k: dict(v) for k, v in ui_slots._WIDGETS.items()},
                      {k: dict(v) for k, v in ui_slots._ACTIONS.items()},
                      set(ui_slots._TRIED))
        for d in list(ui_slots._WIDGETS.values()) + list(ui_slots._ACTIONS.values()):
            d.clear()
        case.addCleanup(self.restore)

    def restore(self):
        w, a, tried = self.saved
        for k in ui_slots._WIDGETS:
            ui_slots._WIDGETS[k].clear()
            ui_slots._WIDGETS[k].update(w[k])
        for k in ui_slots._ACTIONS:
            ui_slots._ACTIONS[k].clear()
            ui_slots._ACTIONS[k].update(a[k])
        ui_slots._TRIED.clear()
        ui_slots._TRIED.update(tried)


class _Server(object):
    """A local latest.json server that counts the requests."""

    def __init__(self, version="9.9.9"):
        doc = {"schema": 1, "product": "Prompt2Product", "version": version,
               "page_url": PAGE, "notes_url": NOTES,
               "assets": [{"os": "linux", "arch": "x86_64", "url": ASSET,
                           "name": "Prompt2Product-9.9.9-x86_64.AppImage"}]}
        body = json.dumps(doc).encode()
        hits = self.hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):                          # noqa: N802
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/latest.json" % self.httpd.server_address[1]
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.t.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Base(_SetupIsolated):
    def setUp(self):
        super().setUp()
        self.env.set("QT_QPA_PLATFORM", "offscreen")
        for k in ("ATECH_SETUP", "ATECH_INTEGRATE", "ATECH_UPDATE_CHECK",
                  "ATECH_UPDATE_URL"):
            self.env.set(k, None)
        p = mock.patch.object(acadagent, "__version__", "0.1.5")
        p.start()
        self.addCleanup(p.stop)
        self.opened = []
        p = mock.patch.object(QtGui.QDesktopServices, "openUrl",
                              lambda url: self.opened.append(url.toString()) or True)
        p.start()
        self.addCleanup(p.stop)
        self.top = QtWidgets.QWidget()
        self.top.resize(900, 300)
        self.addCleanup(self._drop_top)
        self.saved_last = setup_chips._LAST_CHECKS
        setup_chips._LAST_CHECKS = None
        self.addCleanup(setattr, setup_chips, "_LAST_CHECKS", self.saved_last)

    def _drop_top(self):
        setup_chips.shutdown(15000)
        self.top.deleteLater()
        pump(50)

    def cfg(self):
        try:
            with open(self.settings.CONFIG_PATH, encoding="utf-8") as fh:
                return json.load(fh)
        except OSError:
            return {}

    def chips(self, checks=None, latest=None):
        c = setup_chips.HomeChips(self.top)
        QtWidgets.QVBoxLayout(self.top).addWidget(c) if self.top.layout() is None \
            else self.top.layout().addWidget(c)
        self.top.show()
        c.refresh(checks=checks, latest=latest)
        pump(20)
        return c

    def visible(self, chips):
        return [k for k in setup_chips.CHIP_ORDER if chips.chips[k].isVisibleTo(chips)]

    def stub_appimage(self, name="Prompt2Product-0.1.5-x86_64.AppImage"):
        folder = os.path.join(self.home, "Downloads")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\necho stub\n")
        os.chmod(path, 0o755)
        return path


# --------------------------------------------------------------------- 1
def _side_effects(load):
    """What `load()` does besides registering: thread starts, timers,
    requests and settings writes, recorded."""
    seen = []
    with mock.patch.object(QtCore.QThread, "start",
                           lambda self, *a: seen.append(("thread", type(self).__name__))), \
            mock.patch.object(QtCore.QTimer, "singleShot",
                              lambda *a, **k: seen.append(("timer", a[:1]))), \
            mock.patch.object(urllib.request, "urlopen",
                              lambda *a, **k: seen.append(("urlopen", a[:1]))), \
            mock.patch("acadagent.settings.update",
                       lambda **k: seen.append(("settings", k))), \
            mock.patch("acadagent.settings.save",
                       lambda *a: seen.append(("settings", a))):
        load()
    return seen


def _load_copy(extra):
    """setup_chips' own source with `extra` appended, imported as another
    module of the package (the sabotage copy)."""
    with open(os.path.join(PKG, "setup_chips.py"), encoding="utf-8") as fh:
        src = fh.read() + "\n" + extra + "\n"
    import tempfile
    d = tempfile.mkdtemp(prefix="chips-copy-")
    path = os.path.join(d, "setup_chips_copy.py")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
    spec = importlib.util.spec_from_file_location("acadagent.setup_chips_copy", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestRegistrations(Base):
    def setUp(self):
        super().setUp()
        self.reg = _Registry(self)

    def test_1_import_registers_and_does_nothing_else(self):
        seen = _side_effects(lambda: importlib.reload(setup_chips))
        self.assertEqual(seen, [])
        self.assertIn("setup", ui_slots._WIDGETS["home.setup"])
        self.assertIn("setup", ui_slots._WIDGETS["settings.setup"])
        self.assertIn("updates", ui_slots._WIDGETS["settings.updates"])

    def test_1_sabotage_a_worker_at_import_is_flagged(self):
        seen = _side_effects(lambda: _load_copy("_keep(UpdateWorker()).start()"))
        self.assertTrue(any(s[0] == "thread" for s in seen), seen)
        seen = _side_effects(lambda: _load_copy(
            "QtCore.QTimer.singleShot(UPDATE_CHECK_MS, _update_tick)"))
        self.assertTrue(any(s[0] == "timer" for s in seen), seen)

    def test_1_actions(self):
        importlib.reload(setup_chips)

        def no_process(*a, **k):
            raise AssertionError("a process was started: %r" % (a[:1],))
        with mock.patch.object(subprocess, "run", no_process), \
                mock.patch.object(subprocess, "Popen", no_process):
            got = ui_slots.actions("notice.engine_install")
            self.assertEqual([t for t, _cb in got], ["Install Claude Code"])
            self.assertTrue(callable(got[0][1]))
            self.configure(engine="codex")
            self.assertEqual([t for t, _ in ui_slots.actions("notice.engine_install")],
                             ["How to install Codex"])
            self.configure()
            self.assertEqual([t for t, _ in ui_slots.actions("notice.signin")],
                             ["Sign in here"])
            menu = [t for t, _ in ui_slots.actions("menu.settings")]
            self.assertEqual(menu, ["Set up Prompt2Product…"])
            self.env.set("ATECH_INTEGRATE", "1")
            menu = [t for t, _ in ui_slots.actions("menu.settings")]
            self.assertEqual(menu, ["Set up Prompt2Product…", "Add to applications menu"])
            self.assertEqual([t for t, _ in ui_slots.actions("palette")],
                             ["Set up Prompt2Product…"])

    def test_1_callbacks_open_the_window_at_the_step(self):
        importlib.reload(setup_chips)
        calls = []
        from acadagent import setup_ui
        with mock.patch.object(setup_ui, "open_setup",
                               lambda step=None, parent=None, **k: calls.append(step)):
            dict(ui_slots.actions("notice.engine_install"))["Install Claude Code"](None)
            dict(ui_slots.actions("notice.signin"))["Sign in here"](self.top)
            dict(ui_slots.actions("menu.settings"))["Set up Prompt2Product…"](self.top)
        self.assertEqual(calls, ["engine", "signin", None])

    def test_1_widget_slots(self):
        importlib.reload(setup_chips)
        for slot, name in (("home.setup", "SuHomeChips"),
                           ("settings.setup", "SuSettingsSetup"),
                           ("settings.updates", "SuSettingsUpdatesRow")):
            box = QtWidgets.QWidget(self.top)
            box.home = None
            made = ui_slots.fill(slot, box)
            self.assertEqual([w.objectName() for w in made], [name], slot)


# --------------------------------------------------------------------- 2
class TestSetupChip(Base):
    def test_2_finish_setup_and_hide(self):
        c = self.chips(TWO_FAIL)
        self.assertEqual(self.visible(c), ["setup"])
        btn = c.chips["setup"].findChild(QtWidgets.QPushButton, "SuChipOpen")
        self.assertEqual(btn.text(), "Finish setup (2 left)")
        self.assertEqual(btn.property("variant"), "chip")
        close = c.chips["setup"].findChild(QtWidgets.QPushButton, "SuChipClose")
        self.assertEqual(close.accessibleName(), "Hide")
        close.click()
        self.assertIs(self.cfg()["setup"]["chip_dismissed"], True)
        self.assertEqual(self.visible(c), [])

    def test_2b_click_opens_setup(self):
        c = self.chips(TWO_FAIL)
        from acadagent import setup_ui
        calls = []
        with mock.patch.object(setup_ui, "open_setup",
                               lambda step=None, parent=None, **k: calls.append(step)):
            c.chips["setup"].findChild(QtWidgets.QPushButton, "SuChipOpen").click()
        self.assertEqual(calls, [None])

    def test_2c_no_primary_on_home(self):
        self.env.set("ATECH_INTEGRATE", "1")
        self.env.set("ATECH_SETUP", "1")
        c = self.chips(TWO_FAIL, latest=updates.Latest("9.9.9", PAGE, NOTES, ASSET, "x"))
        variants = {b.property("variant") for b in c.findChildren(QtWidgets.QPushButton)}
        self.assertTrue(variants <= {"chip", "secondary", "quiet"}, variants)
        self.assertEqual(len(self.visible(c)), 2)      # at most two at once
        self.assertEqual(self.visible(c), ["setup", "menu"])


# --------------------------------------------------------------------- 3
class TestMenuChip(Base):
    def setUp(self):
        super().setUp()
        self.env.set("ATECH_INTEGRATE", "1")

    def test_3_add_offer_and_not_now(self):
        c = self.chips(ALL_PASS)
        self.assertIn("menu", self.visible(c))
        text = c.chips["menu"].findChild(QtWidgets.QLabel, "SuChipText").text()
        self.assertEqual(text, "Add Prompt2Product to your applications menu")
        c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipNotNow").click()
        self.assertIs(self.cfg()["integrate_declined"], True)
        self.assertNotIn("menu", self.visible(c))

    def _add(self, c):
        c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipAdd").click()
        self.assertTrue(wait_for(lambda: c._worker is None, 15))
        return c.chips["menu"].findChild(QtWidgets.QLabel, "SuChipText").text()

    def test_3b_add_moves_the_download(self):
        stub = self.stub_appimage()
        self.env.set("APPIMAGE", stub)
        c = self.chips(ALL_PASS)
        text = self._add(c)
        self.assertTrue(text.startswith("Added."), text)
        self.assertIn("moved", text)
        self.assertFalse(os.path.exists(stub))
        self.assertTrue(os.path.isfile(integrate.paths()["desktop"]))
        self.assertIn("menu", self.visible(c))           # the message stays a while

    def test_3c_copy_offers_to_delete_the_download(self):
        stub = self.stub_appimage()
        self.env.set("APPIMAGE", stub)
        with mock.patch.object(integrate, "same_filesystem", lambda *a, **k: False):
            c = self.chips(ALL_PASS)
            text = self._add(c)
        self.assertEqual(text, "Added to your applications menu.")
        self.assertTrue(os.path.exists(stub))
        delete = c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipDeleteDownload")
        self.assertTrue(delete.isVisibleTo(c))
        delete.click()
        self.assertFalse(os.path.exists(stub))
        self.assertEqual(c.chips["menu"].findChild(QtWidgets.QLabel, "SuChipText").text(),
                         "Deleted.")

    def test_3d_replace_names_both_versions(self):
        p = integrate.paths()
        os.makedirs(p["apps"], exist_ok=True)
        os.makedirs(p["dest"], exist_ok=True)
        with open(p["desktop"], "w") as fh:
            fh.write("[Desktop Entry]\n")
        with open(p["installed"], "w") as fh:
            fh.write("%s  Prompt2Product-0.1.4-x86_64.AppImage\n" % ("0" * 64))
        c = self.chips(ALL_PASS)
        text = c.chips["menu"].findChild(QtWidgets.QLabel, "SuChipText").text()
        self.assertEqual(text, "Your applications menu starts version 0.1.4. Use this "
                               "version (0.1.5) instead?")
        self.assertEqual(c.chips["menu"].findChild(QtWidgets.QPushButton,
                                                   "SuChipAdd").text(), "Use this version")
        c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipNotNow").click()
        self.assertEqual(self.cfg()["integrate_replace_declined"], "0.1.5")


# --------------------------------------------------------------------- 4
class TestUpdateChip(Base):
    def cache(self, version="9.9.9", asset=ASSET):
        self.configure(update_check=True, update_latest={
            "version": version, "page_url": PAGE, "notes_url": NOTES,
            "asset_url": asset, "asset_name": "x", "at": 1.0})

    def test_4_download_opens_the_file(self):
        self.cache()
        c = self.chips(ALL_PASS)
        self.assertEqual(self.visible(c), ["update"])
        chip = c.chips["update"]
        self.assertEqual(chip.findChild(QtWidgets.QLabel, "SuChipText").text(),
                         "Version 9.9.9 is out")
        self.assertEqual(chip.toolTip(), "You have 0.1.5.")
        chip.findChild(QtWidgets.QPushButton, "SuChipDownload").click()
        self.assertEqual(self.opened, [ASSET])
        chip.findChild(QtWidgets.QPushButton, "SuChipNotes").click()
        self.assertEqual(self.opened, [ASSET, NOTES])
        chip.findChild(QtWidgets.QPushButton, "SuChipClose").click()
        self.assertEqual(self.cfg()["update_dismissed"], "9.9.9")
        self.assertEqual(self.visible(c), [])

    def test_4b_without_a_file_it_opens_the_page(self):
        self.cache(asset="")
        c = self.chips(ALL_PASS)
        c.chips["update"].findChild(QtWidgets.QPushButton, "SuChipDownload").click()
        self.assertEqual(self.opened, [PAGE])

    def test_4c_not_newer_no_chip(self):
        self.cache(version="0.1.5")
        c = self.chips(ALL_PASS)
        self.assertNotIn("update", self.visible(c))


# --------------------------------------------------------------------- 5
class TestAskChip(Base):
    def setUp(self):
        super().setUp()
        self.env.set("ATECH_SETUP", "1")
        self.server = _Server()
        self.addCleanup(self.server.close)
        self.env.set("ATECH_UPDATE_URL", self.server.url)
        self.env.set("ATECH_UPDATE_CHECK", "1")

    def test_5_shown_after_a_good_start_only(self):
        c = self.chips(ALL_PASS)
        self.assertEqual(self.visible(c), ["ask"])
        self.assertEqual(c.chips["ask"].findChild(QtWidgets.QLabel, "SuChipText").text(),
                         "Tell me when a new version is out?")
        self.assertNotIn("ask", self.visible(self.chips(TWO_FAIL)))
        self.assertNotIn("ask", self.visible(self.chips(None)))
        self.configure(update_check=False)
        self.assertNotIn("ask", self.visible(self.chips(ALL_PASS)))
        self.configure(update_check=True)
        self.assertNotIn("ask", self.visible(self.chips(ALL_PASS)))
        self.env.set("ATECH_SETUP", None)              # offscreen, not forced
        self.configure()
        self.assertNotIn("ask", self.visible(self.chips(ALL_PASS)))

    def test_5b_no_request_before_yes(self):
        c = self.chips(ALL_PASS)
        pump(300)
        self.assertEqual(self.server.hits, [])
        c.chips["ask"].findChild(QtWidgets.QPushButton, "SuChipYes").click()
        self.assertIs(self.cfg()["update_check"], True)
        self.assertTrue(wait_for(lambda: len(self.server.hits) == 1, 10), self.server.hits)
        self.assertTrue(wait_for(lambda: "update_latest" in self.cfg(), 10))
        self.assertTrue(wait_for(lambda: "update" in self.visible(c), 5))
        self.assertNotIn("ask", self.visible(c))

    def test_5c_no_thanks(self):
        c = self.chips(ALL_PASS)
        c.chips["ask"].findChild(QtWidgets.QPushButton, "SuChipNo").click()
        self.assertIs(self.cfg()["update_check"], False)
        pump(200)
        self.assertEqual(self.server.hits, [])
        self.assertNotIn("ask", self.visible(c))


# --------------------------------------------------------------------- 6
class TestSettingsRows(Base):
    def test_6_updates_row(self):
        w = setup_chips.settings_updates_row(self.top)
        box = w.findChild(QtWidgets.QCheckBox, "SuSettingsUpdates")
        self.assertEqual(box.text(), "Tell me when a new version is out")
        self.assertFalse(box.isChecked())
        box.setChecked(True)
        self.assertIs(self.cfg()["update_check"], True)
        box.setChecked(False)
        self.assertIs(self.cfg()["update_check"], False)
        self.assertEqual(w.findChild(QtWidgets.QLabel, "SuCaption").text(),
                         "Changes here apply right away.")

    def test_6b_setup_rows(self):
        w = setup_chips.settings_setup_rows(self.top)
        self.assertEqual(w.objectName(), "SuSettingsSetup")
        # final review (settings-apply-caption): these rows are buttons; the
        # caption sat on top of the engine form that Save writes
        self.assertIsNone(w.findChild(QtWidgets.QLabel, "SuCaption"))
        self.assertEqual(w.findChild(QtWidgets.QPushButton, "SuOpenSetup").text(),
                         "Set up Prompt2Product…")
        self.assertFalse(w.findChild(QtWidgets.QPushButton,
                                     "SuSettingsIntegrate").isVisibleTo(w))
        from acadagent import setup_ui
        calls = []
        with mock.patch.object(setup_ui, "open_setup",
                               lambda step=None, parent=None, **k: calls.append(step)):
            w.findChild(QtWidgets.QPushButton, "SuSettingsExtras").click()
            w.findChild(QtWidgets.QPushButton, "SuOpenSetup").click()
        self.assertEqual(calls, ["tools", None])
        self.env.set("ATECH_INTEGRATE", "1")
        w2 = setup_chips.settings_setup_rows(self.top)
        self.assertTrue(w2.findChild(QtWidgets.QPushButton,
                                     "SuSettingsIntegrate").isVisibleTo(w2))

    def test_6c_setup_report_is_copied(self):
        self.env.set("ATECH_SANDBOX_ISOLATION", "bwrap")
        w = setup_chips.settings_setup_rows(self.top)
        APP.clipboard().setText("")
        w.findChild(QtWidgets.QPushButton, "SuSettingsReport").click()
        self.assertTrue(wait_for(lambda: "setup check" in APP.clipboard().text(), 20))
        self.assertNotIn(self.home, APP.clipboard().text())


# --------------------------------------------------------------------- 7
class TestGuiThreadWrites(Base):
    def test_7_workers_never_write_settings(self):
        self.env.set("ATECH_INTEGRATE", "1")
        self.env.set("ATECH_UPDATE_CHECK", "1")
        server = _Server()
        self.addCleanup(server.close)
        self.env.set("ATECH_UPDATE_URL", server.url)
        self.configure(update_check=True)
        stub = self.stub_appimage()
        self.env.set("APPIMAGE", stub)
        threads = []
        real = self.settings.update

        def record(**kw):
            threads.append((QtCore.QThread.currentThread(), sorted(kw)))
            return real(**kw)
        with mock.patch.object(self.settings, "update", record):
            w = setup_chips.start_update_check()
            self.assertIsInstance(w, setup_chips.UpdateWorker)
            self.assertTrue(wait_for(lambda: any("update_latest" in k for _t, k in threads), 10))
            c = self.chips(ALL_PASS)
            c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipAdd").click()
            self.assertTrue(wait_for(lambda: c._worker is None, 15))
            c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipNotNow").click() \
                if c.chips["menu"].findChild(QtWidgets.QPushButton, "SuChipNotNow").isVisibleTo(c) \
                else None
        main = APP.thread()
        keys = [k for _t, k in threads]
        self.assertIn(["update_check_last"], keys)
        self.assertIn(["update_latest"], keys)
        bad = [(t, k) for t, k in threads if t is not main]
        self.assertEqual(bad, [])
        self.assertEqual(len(server.hits), 1)

    def test_7_sabotage_a_worker_that_writes_is_caught(self):
        orig = setup_chips.UpdateWorker.run

        def writes(worker):
            orig(worker)
            self.settings.update(**worker.result.writes)
        with mock.patch.object(setup_chips.UpdateWorker, "run", writes):
            with self.assertRaises(AssertionError):
                self.test_7_workers_never_write_settings()

    def test_7b_start_makes_no_request_when_off(self):
        server = _Server()
        self.addCleanup(server.close)
        self.env.set("ATECH_UPDATE_URL", server.url)
        out = setup_chips.start_update_check()
        self.assertIsInstance(out, updates.Outcome)
        self.assertEqual(out.state, "off")
        pump(200)
        self.assertEqual(server.hits, [])


if __name__ == "__main__":
    unittest.main()
