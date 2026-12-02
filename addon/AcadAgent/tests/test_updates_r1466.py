"""R1466: the update check (acadagent/updates.py).

Off until the user says yes; at most one small request a day; only the GUI
thread writes settings. Every request goes to a local http.server that
records it, so "no request" is counted, not assumed.

Plain Python, no Qt, no network beyond 127.0.0.1.
"""
import http.server
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import updates  # noqa: E402

REPO = updates.PUBLIC_REPO
DL = "https://github.com/%s/releases/download/v9.9.9/" % REPO


def latest_doc(version="9.9.9", **extra):
    doc = {
        "schema": 1, "product": "Prompt2Product", "version": version, "tag": "v" + version,
        "date": "2026-12-05", "prerelease": False, "repo": REPO,
        "page_url": "https://github.com/%s/releases/tag/v%s" % (REPO, version),
        "notes_url": "https://github.com/%s/blob/v%s/CHANGELOG.md" % (REPO, version),
        "assets": [
            {"os": "macos", "arch": "arm64", "kind": "dmg", "label": "Mac with Apple silicon",
             "name": "Prompt2Product-%s-macOS-arm64.dmg" % version,
             "url": DL + "Prompt2Product-%s-macOS-arm64.dmg" % version,
             "size": 1, "sha256": "0" * 64, "notarized": True},
            {"os": "macos", "arch": "x86_64", "kind": "dmg", "label": "Mac with an Intel processor",
             "name": "Prompt2Product-%s-macOS-x86_64.dmg" % version,
             "url": DL + "Prompt2Product-%s-macOS-x86_64.dmg" % version,
             "size": 1, "sha256": "0" * 64, "notarized": None},
            {"os": "linux", "arch": "x86_64", "kind": "appimage", "label": "Linux (x86_64)",
             "name": "Prompt2Product-%s-x86_64.AppImage" % version,
             "url": DL + "Prompt2Product-%s-x86_64.AppImage" % version,
             "size": 1, "sha256": "0" * 64},
        ],
    }
    doc.update(extra)
    return doc


class Fixture:
    """A local server: serves `body` with `status` after `delay` seconds,
    or a redirect to `location`; records every request's path and headers."""

    def __init__(self):
        self.requests = []
        self.body = json.dumps(latest_doc()).encode()
        self.status = 200
        self.delay = 0.0
        self.location = None
        fx = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):                           # noqa: N802
                fx.requests.append((self.path, dict(self.headers.items())))
                if fx.delay:
                    time.sleep(fx.delay)
                try:
                    if fx.location and self.path == "/latest.json":
                        self.send_response(302)
                        self.send_header("Location", fx.location)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self.send_response(fx.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(fx.body)))
                    self.end_headers()
                    self.wfile.write(fx.body)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d/latest.json" % self.server.server_address[1]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Recorder:
    """`save` for updates.check: records each write in order, and keeps a
    settings dict (the stand-in for settings.json)."""

    def __init__(self, cfg, fixture=None):
        self.cfg = cfg
        self.fixture = fixture
        self.log = []

    def __call__(self, changes):
        n = len(self.fixture.requests) if self.fixture else None
        self.log.append((dict(changes), n))
        self.cfg.update(changes)


class _Server(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.close)
        self.env = {"ATECH_UPDATE_URL": self.fx.url}

    def check(self, cfg, now, **kw):
        rec = Recorder(cfg, self.fx)
        out = updates.check(cfg=cfg, now=now, env=self.env, current="0.1.3", save=rec, **kw)
        return out, rec


def requests_while_off(test, check=updates.check):
    """How many requests `check` makes while the user has not said yes."""
    before = len(test.fx.requests)
    for cfg in ({}, {"update_check": None}, {"update_check": False}):
        check(cfg=dict(cfg), now=1000.0, env=test.env, current="0.1.3",
              save=Recorder(dict(cfg)))
    return len(test.fx.requests) - before


class Versions(unittest.TestCase):
    def test_compare(self):
        n = updates.newer
        self.assertTrue(n("0.2.0", "0.1.9"))
        self.assertFalse(n("0.1.3", "0.1.3"))
        self.assertTrue(n("0.1.4-rc.1", "0.1.3"))
        self.assertTrue(n("0.1.4", "0.1.4-rc.1"))
        self.assertFalse(n("0.1.4-rc.1", "0.1.4"))
        self.assertTrue(n("1.0.0", "0.99.99"))
        self.assertTrue(n("0.1.4-rc.2", "0.1.4-rc.1"))
        self.assertTrue(n("0.1.4-rc.10", "0.1.4-rc.9"))   # numbers, not text
        self.assertTrue(n("0.1.4-rc", "0.1.4-1"))         # text after numbers
        self.assertFalse(n("0.1.4+b2", "0.1.4+b1"))       # build data ignored
        self.assertEqual(updates.parse_version("v0.1.3"), updates.parse_version("0.1.3"))
        for bad in ("0.1", "abc", "", None, 3, "0.1.3.4"):
            self.assertIsNone(updates.parse_version(bad), bad)
            self.assertFalse(n(bad, "0.0.1"))
            self.assertFalse(n("9.9.9", bad))

    def test_platform_key(self):
        pk = updates.platform_key
        self.assertEqual(pk("linux", "x86_64"), ("linux", "x86_64"))
        self.assertEqual(pk("darwin", "arm64"), ("macos", "arm64"))
        self.assertEqual(pk("darwin", "x86_64"), ("macos", "x86_64"))
        self.assertEqual(pk("linux", "aarch64"), ("linux", "arm64"))
        self.assertEqual(pk("win32", "AMD64"), None)
        self.assertEqual(pk("linux", "riscv64"), None)


class ReadLatest(unittest.TestCase):
    def test_rejects(self):
        self.assertIsNone(updates.read_latest(latest_doc(schema=2)))
        self.assertIsNone(updates.read_latest(latest_doc(product="Other")))
        self.assertIsNone(updates.read_latest(latest_doc(version="next")))
        self.assertIsNone(updates.read_latest([1, 2]))
        self.assertIsNone(updates.read_latest(None))

    def test_urls(self):
        for bad in ("http://evil", "javascript:x", "https://evil.example/x", 3):
            got = updates.read_latest(latest_doc(page_url=bad, notes_url=bad), ("linux", "x86_64"))
            self.assertEqual(got.page_url, updates.RELEASES_URL)
            self.assertEqual(got.notes_url, "")
        got = updates.read_latest(latest_doc(page_url="https://atech.dev/download",
                                             future_key={"a": 1}), ("linux", "x86_64"))
        self.assertEqual(got.page_url, "https://atech.dev/download")
        self.assertEqual(got.version, "9.9.9")

    def test_assets(self):
        doc = latest_doc()
        lx = updates.read_latest(doc, ("linux", "x86_64"))
        self.assertEqual(lx.asset_url, DL + "Prompt2Product-9.9.9-x86_64.AppImage")
        self.assertEqual(lx.asset_name, "Prompt2Product-9.9.9-x86_64.AppImage")
        arm = updates.read_latest(doc, ("macos", "arm64"))
        self.assertEqual(arm.asset_url, DL + "Prompt2Product-9.9.9-macOS-arm64.dmg")
        with mock.patch.object(updates, "platform_key", return_value=None):
            none = updates.read_latest(doc)
        self.assertEqual((none.asset_url, none.asset_name), ("", ""))
        self.assertEqual(updates.read_latest(doc, ("linux", "arm64")).asset_url, "")
        for bad in ("https://example.com/%s/releases/download/v9.9.9/x" % REPO,
                    "https://github.com/someone/else/releases/download/v9.9.9/x",
                    "http://github.com/%s/releases/download/v9.9.9/x" % REPO,
                    "https://github.com/%s/archive/x" % REPO,
                    # review: dots that leave this repo once a browser resolves them
                    "https://github.com/%s/releases/download/../../../../evil/x/a" % REPO,
                    "https://github.com/%s/releases/download/%%2e%%2e/%%2E%%2E/x" % REPO):
            d = latest_doc()
            d["assets"][2]["url"] = bad
            got = updates.read_latest(d, ("linux", "x86_64"))
            self.assertEqual((got.asset_url, got.asset_name), ("", ""), bad)


class Flow(_Server):
    def test_off_means_no_request(self):
        self.assertEqual(requests_while_off(self), 0)
        out, rec = self.check({}, 1000.0)
        self.assertEqual(out.state, "off")
        self.assertEqual(rec.log, [])

    def test_sabotage_due_ignoring_enabled_is_caught(self):
        real_due = updates.due

        def due_ignoring_enabled(cfg=None, now=None, env=None):
            with mock.patch.object(updates, "enabled", return_value=True):
                return real_due(cfg, now, env)

        with mock.patch.object(updates, "due", due_ignoring_enabled):
            n = requests_while_off(self)
        self.assertGreaterEqual(n, 1, "the off check must see a request a broken due() makes")

    def test_once_a_day(self):
        cfg = {"update_check": True}
        out, rec = self.check(cfg, 1000.0)
        self.assertEqual(out.state, "newer", out)
        self.assertEqual(len(self.fx.requests), 1)
        # update_check_last written first, before the request
        self.assertEqual(rec.log[0], ({"update_check_last": 1000.0}, 0))
        latest = cfg["update_latest"]
        self.assertEqual(latest["version"], "9.9.9")
        self.assertEqual(latest["at"], 1000.0)
        self.assertEqual(set(latest), {"version", "page_url", "notes_url", "asset_url",
                                       "asset_name", "at"})
        key = updates.platform_key()
        if key == ("linux", "x86_64"):
            self.assertEqual(latest["asset_url"], DL + "Prompt2Product-9.9.9-x86_64.AppImage")
        out, _ = self.check(cfg, 1000.0 + 3600)
        self.assertEqual(out.state, "not-due")
        self.assertEqual(len(self.fx.requests), 1)
        out, _ = self.check(cfg, 1000.0 + 25 * 3600)
        self.assertEqual(len(self.fx.requests), 2)
        self.assertEqual(cfg["update_check_last"], 1000.0 + 25 * 3600)

    def test_clock_went_back(self):
        cfg = {"update_check": True, "update_check_last": 100000.0}
        self.assertTrue(updates.due(cfg, now=100000.0 - 301, env={}))
        self.assertFalse(updates.due(cfg, now=100000.0 - 299, env={}))

    def test_current_version(self):
        self.fx.body = json.dumps(latest_doc("0.1.3")).encode()
        out, rec = self.check({"update_check": True}, 1000.0)
        self.assertEqual(out.state, "current")
        self.assertEqual(rec.cfg["update_latest"]["version"], "0.1.3")

    def test_fetch_outcome_writes_nothing(self):
        def boom(*a, **k):
            raise AssertionError("fetch_outcome wrote settings")

        from acadagent import settings
        with mock.patch.object(settings, "update", boom), \
                mock.patch.object(settings, "save", boom):
            out = updates.fetch_outcome(now=5.0, env=self.env, current="0.1.3")
        self.assertEqual(out.state, "newer")
        self.assertEqual(out.writes["update_latest"]["at"], 5.0)
        self.assertEqual(len(self.fx.requests), 1)

    def test_begin_makes_no_request(self):
        self.assertIsNone(updates.begin({"update_check": True}, 1.0, self.env, "0.1.3"))
        self.assertEqual(updates.begin({}, 1.0, self.env, "0.1.3").state, "off")
        self.assertEqual(updates.begin_writes(7.0), {"update_check_last": 7.0})
        self.assertEqual(self.fx.requests, [])

    def test_headers(self):
        updates.fetch_latest(self.fx.url, current="0.1.3")
        path, headers = self.fx.requests[0]
        self.assertEqual(path, "/latest.json")
        lower = {k.lower(): v for k, v in headers.items()}
        self.assertEqual(lower.pop("user-agent"), "Prompt2Product/0.1.3")
        self.assertEqual(lower.pop("accept"), "application/json")
        self.assertEqual(lower.pop("accept-encoding", "identity"), "identity")
        lower.pop("host")
        lower.pop("connection", None)
        self.assertEqual(lower, {}, "no other header (no cookie)")


class Errors(_Server):
    def test_404(self):
        self.fx.status = 404
        cfg = {"update_check": True, "update_latest": {"version": "0.1.4"}}
        out, rec = self.check(cfg, 1000.0)
        self.assertEqual(out.state, "error")
        self.assertIn("404", out.detail)
        self.assertEqual(cfg["update_check_last"], 1000.0)
        self.assertEqual(cfg["update_latest"], {"version": "0.1.4"})
        self.assertEqual(len(rec.log), 1)

    def test_too_big(self):
        self.fx.body = b" " * (updates.MAX_BYTES + 10)
        out, _ = self.check({"update_check": True}, 1000.0)
        self.assertEqual((out.state, out.detail), ("error", "too big"))

    def test_timeout(self):
        self.fx.delay = 3.0
        t0 = time.monotonic()
        with self.assertRaises(updates.UpdateError):
            updates.fetch_latest(self.fx.url, timeout=1, current="0.1.3")
        self.assertLess(time.monotonic() - t0, 2.9)

        def slow(u, current=None):
            return updates.fetch_latest(u, timeout=1, current=current)

        out, _ = self.check({"update_check": True}, 1000.0, fetch=slow)
        self.assertEqual(out.state, "error")

    def test_redirect_to_another_host_is_refused(self):
        self.fx.location = "https://example.com/x"
        out, _ = self.check({"update_check": True}, 1000.0)
        self.assertEqual(out.state, "error")
        self.assertIn("refused", out.detail)
        self.assertEqual(len(self.fx.requests), 1)

    def test_redirect_on_the_local_host_is_followed(self):
        self.fx.location = self.fx.url.replace("/latest.json", "/moved.json")
        out = updates.fetch_outcome(now=1.0, env=self.env, current="0.1.3")
        self.assertEqual(out.state, "newer", out)
        self.assertEqual([r[0] for r in self.fx.requests], ["/latest.json", "/moved.json"])

    def test_invalid_json(self):
        self.fx.body = b"{not json"
        out, _ = self.check({"update_check": True}, 1000.0)
        self.assertEqual((out.state, out.detail), ("error", "not valid JSON"))
        self.fx.body = b"[1, 2]"
        out, _ = self.check({"update_check": True}, 1000.0 + 25 * 3600)
        self.assertEqual(out.state, "error")

    def test_not_a_release(self):
        self.fx.body = json.dumps(latest_doc(schema=2)).encode()
        out, _ = self.check({"update_check": True}, 1000.0)
        self.assertEqual(out.state, "error")
        self.assertEqual(out.writes, {})

    def test_refused_start_addresses(self):
        for u in ("http://github.com/x", "https://example.com/latest.json",
                  "http://10.0.0.1/latest.json", "file:///etc/passwd"):
            with self.assertRaises(updates.UpdateError, msg=u):
                updates.fetch_latest(u, current="0.1.3")
        self.assertEqual(self.fx.requests, [])


class Notice(unittest.TestCase):
    def cached(self, version="0.1.5", **extra):
        c = {"version": version,
             "page_url": "https://github.com/%s/releases/tag/v%s" % (REPO, version),
             "notes_url": "", "asset_url": DL + "Prompt2Product-0.1.5-x86_64.AppImage",
             "asset_name": "Prompt2Product-0.1.5-x86_64.AppImage", "at": 1.0}
        c.update(extra)
        return c

    def test_pending_and_dismiss(self):
        cfg = {"update_latest": self.cached()}
        got = updates.pending_notice(cfg, current="0.1.4", platform=("linux", "x86_64"))
        self.assertEqual(got.version, "0.1.5")
        self.assertEqual(got.asset_name, "Prompt2Product-0.1.5-x86_64.AppImage")
        self.assertIsNone(updates.pending_notice(cfg, current="0.1.5"))
        self.assertIsNone(updates.pending_notice(cfg, current="0.1.6"))
        self.assertIsNone(updates.pending_notice({}, current="0.1.4"))
        cfg.update(updates.dismiss("0.1.5"))
        self.assertEqual(cfg["update_dismissed"], "0.1.5")
        self.assertIsNone(updates.pending_notice(cfg, current="0.1.4"))
        cfg["update_latest"] = self.cached("0.1.6")
        self.assertEqual(updates.pending_notice(cfg, current="0.1.4").version, "0.1.6")

    def test_cached_addresses_checked_again(self):
        cfg = {"update_latest": self.cached(page_url="javascript:x",
                                            asset_url="https://evil.example/x")}
        got = updates.pending_notice(cfg, current="0.1.4", platform=("linux", "x86_64"))
        self.assertEqual(got.page_url, updates.RELEASES_URL)
        self.assertEqual((got.asset_url, got.asset_name), ("", ""))


class Switches(_Server):
    def test_env_off(self):
        cfg = {"update_check": True}
        env = dict(self.env, ATECH_UPDATE_CHECK="0")
        out = updates.check(cfg=cfg, now=1.0, env=env, current="0.1.3", save=Recorder(cfg))
        self.assertEqual(out.state, "off")
        self.assertEqual(self.fx.requests, [])
        self.assertFalse(updates.enabled(cfg, env))

    def test_offscreen_off_unless_forced(self):
        cfg = {"update_check": True}
        self.assertFalse(updates.enabled(cfg, {"QT_QPA_PLATFORM": "offscreen"}))
        # the grab harness's form (final review: updates-offscreen-guard)
        self.assertFalse(updates.enabled(cfg, {"QT_QPA_PLATFORM":
                                               "offscreen:configfile=/tmp/x.conf"}))
        self.assertTrue(updates.enabled(cfg, {"QT_QPA_PLATFORM": "offscreen",
                                              "ATECH_UPDATE_CHECK": "1"}))
        self.assertTrue(updates.enabled(cfg, {"QT_QPA_PLATFORM": "xcb"}))
        self.assertTrue(updates.enabled(cfg, {}))
        self.assertEqual(updates.url({}), updates.LATEST_URL)
        self.assertEqual(updates.LATEST_URL,
                         "https://github.com/atechdotdev/prompt-to-product/releases/latest/"
                         "download/latest.json")

    def test_unknown_version(self):
        cfg = {"update_check": True,
               "update_latest": {"version": "9.9.9", "page_url": "", "notes_url": "",
                                 "asset_url": "", "asset_name": "", "at": 1.0}}
        rec = Recorder(cfg, self.fx)
        out = updates.check(cfg=cfg, now=1.0, env=self.env, current="0.0.0+unknown", save=rec)
        self.assertEqual((out.state, out.detail), ("error", "unknown app version"))
        self.assertEqual(self.fx.requests, [])
        self.assertEqual(rec.log, [])
        self.assertIsNone(updates.pending_notice(cfg, current="0.0.0+unknown"))


if __name__ == "__main__":
    unittest.main()
