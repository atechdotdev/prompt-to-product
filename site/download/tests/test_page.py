#!/usr/bin/env python3
"""R1459: the reference download page (site/download/), checked end to end.

1. tokens.css is fresh (build_tokens.py --check), with a stale-copy sabotage.
2. Contrast (WCAG) for every (text colour, surface) pair download.css really
   uses, in light and dark, computed from tokens.css; sabotage: muted text on
   the page background fails. No literal colour and no --p2p-dim text.
3. The node unit tests pass; sabotage: a copy of download.js that always
   claims to know the Mac's chip makes them fail.
4. Headless chromium renders the page from a local server (latest.json
   served, delayed 1.5 s, or 404) with --virtual-time-budget=10000 on every
   call; the DOM after the fetch is read. A 360 px wide frame must not scroll
   sideways (sabotage: a too-wide rule does). With P2P_SHOTS set, light, dark
   and 390 px wide screenshots are saved there (for a human look, not a gate).

A missing node or chromium is CANNOT DETERMINE (a skip), never a pass.

    python3 site/download/tests/test_page.py   -> DOWNLOAD_PAGE_TESTS_OK
"""
import html.parser
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(SITE))
BUILD_TOKENS = os.path.join(SITE, "build_tokens.py")
TOKENS_CSS = os.path.join(SITE, "tokens.css")
DOWNLOAD_CSS = os.path.join(SITE, "download.css")
DOWNLOAD_JS = os.path.join(SITE, "download.js")
INDEX = os.path.join(SITE, "index.html")
SAMPLE = os.path.join(SITE, "latest.sample.json")
NODE_TEST = os.path.join(HERE, "download.test.js")
RELEASES = "https://github.com/atechdotdev/prompt-to-product/releases/latest"
AA = 4.5

NODE = shutil.which("node")
CHROMIUM = os.environ.get("P2P_CHROMIUM") or next(
    (p for p in (shutil.which(n) for n in ("chromium", "chromium-browser", "google-chrome",
                                            "google-chrome-stable")) if p), None)

UA = {
    "linux": "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "safari_mac": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                  "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "windows": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
}
WINDOWS_SENTENCE = "Prompt2Product does not run on Windows yet. It runs on a Mac or a Linux computer."


def _read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ contrast
# WCAG 2 relative luminance and contrast ratio, written here on purpose (not
# imported from build_tokens.py), so the check does not share code with the
# generator it checks.
def _channel(v):
    v /= 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def _lum(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def ratio(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def css_rules(css):
    """[(prelude, body)] for every style rule; @media blocks are flattened."""
    out, i, s = [], 0, strip_comments(css)
    while True:
        j = s.find("{", i)
        if j < 0:
            return out
        depth, k = 1, j + 1
        while depth:
            if k >= len(s):
                raise ValueError("unbalanced braces in CSS")
            depth += {"{": 1, "}": -1}.get(s[k], 0)
            k += 1
        prelude, body = s[i:j].strip(), s[j + 1:k - 1]
        if prelude.startswith("@"):
            out += css_rules(body)
        else:
            out.append((prelude, body))
        i = k


def declarations(body):
    d = {}
    for part in body.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip().lower()] = v.strip()
    return d


def token_sets(css):
    """{"light": {...}, "dark": {...}} from tokens.css; the two dark blocks must agree."""
    blocks = {}
    for prelude, body in css_rules(css):
        vals = dict(re.findall(r"(--p2p-[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,8})\s*;", body))
        blocks[prelude] = vals
    light = blocks.get(":root")
    dark = blocks.get(':root[data-theme="dark"]')
    media = blocks.get(':root:not([data-theme="light"])')
    if not light or not dark or dark != media:
        raise ValueError("tokens.css needs :root, the dark media block and "
                         ':root[data-theme="dark"], with the same dark values')
    return {"light": light, "dark": dark}


_VAR = re.compile(r"^var\(\s*(--p2p-[a-z0-9-]+)\s*\)$")


def colour_pairs(css):
    """({(text var, surface var)}, [problems]) for the rules in `css`."""
    pairs, problems = set(), []
    for prelude, body in css_rules(css):
        d = declarations(body)
        colour = d.get("color")
        bg = d.get("background-color", d.get("background"))
        cvar = bgvar = None
        if colour is not None:
            m = _VAR.match(colour)
            if m:
                cvar = m.group(1)
            elif colour.lower() not in ("inherit", "currentcolor"):
                problems.append("%s: color %r is not a var(--p2p-*)" % (prelude, colour))
        if bg is not None:
            m = _VAR.match(bg)
            if m:
                bgvar = m.group(1)
            elif bg.lower() not in ("transparent", "none", "inherit"):
                problems.append("%s: background %r is not a var(--p2p-*)" % (prelude, bg))
        if bgvar and not cvar:
            problems.append("%s paints %s but does not name its text colour" % (prelude, bgvar))
        if not cvar:
            continue
        if cvar == "--p2p-dim":
            problems.append("%s uses --p2p-dim for text (2.5:1 on white)" % prelude)
        for sel in prelude.split(","):
            if bgvar:
                surface = bgvar
            elif ".btn-primary" in sel:
                surface = "--p2p-btn-bg"
            elif ".card" in sel:
                surface = "--p2p-panel"
            else:
                surface = "--p2p-base"
            pairs.add((cvar, surface))
    return pairs, problems


def contrast_problems(css, tokens):
    pairs, problems = colour_pairs(css)
    for mode, vals in tokens.items():
        for fg, bg in sorted(pairs):
            if fg not in vals or bg not in vals:
                problems.append("%s: %s or %s is not in tokens.css" % (mode, fg, bg))
                continue
            r = ratio(vals[fg], vals[bg])
            if r < AA:
                problems.append("%s: %s on %s is %.2f:1, below %.1f" % (mode, fg, bg, r, AA))
    return pairs, problems


def hex_outside_comments(css):
    return re.findall(r"#[0-9a-fA-F]{3,8}\b", strip_comments(css))


class Tokens(unittest.TestCase):
    def test_fresh(self):
        r = subprocess.run([sys.executable, BUILD_TOKENS, "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sabotage_stale_copy(self):
        css = _read(TOKENS_CSS)
        self.assertIn("--p2p-muted: #6b7280;", css)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tokens.css")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(css.replace("--p2p-muted: #6b7280;", "--p2p-muted: #6b7281;", 1))
            r = subprocess.run([sys.executable, BUILD_TOKENS, "--check", "--css", p],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("stale", r.stderr)

    def test_header_says_generated(self):
        self.assertTrue(_read(TOKENS_CSS).startswith(
            "/* Generated by site/download/build_tokens.py from brand/tokens.py. Do not edit. */"))


class Contrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokens = token_sets(_read(TOKENS_CSS))
        cls.css = _read(DOWNLOAD_CSS)

    def test_formula(self):
        # Fixed points of the WCAG formula, and the value the UI area measured
        # for light muted text on the page background.
        self.assertAlmostEqual(ratio("#000000", "#ffffff"), 21.0, places=2)
        self.assertAlmostEqual(ratio("#777777", "#777777"), 1.0, places=6)
        self.assertAlmostEqual(ratio(self.tokens["light"]["--p2p-muted"],
                                     self.tokens["light"]["--p2p-base"]), 4.43, places=2)

    def test_every_pair_passes(self):
        pairs, problems = contrast_problems(self.css, self.tokens)
        self.assertEqual(problems, [])
        for want in (("--p2p-text", "--p2p-base"), ("--p2p-text", "--p2p-panel"),
                     ("--p2p-muted", "--p2p-panel"), ("--p2p-btn-text", "--p2p-btn-bg")):
            self.assertIn(want, pairs)
        print("\n  contrast pairs checked: %s" % ", ".join(
            "%s/%s" % (f[6:], b[6:]) for f, b in sorted(pairs)), file=sys.stderr)

    def test_sabotage_muted_on_base(self):
        bad = self.css + "\nheader .by { color: var(--p2p-muted) }\n"
        _, problems = contrast_problems(bad, self.tokens)
        self.assertTrue(any("light: --p2p-muted on --p2p-base is 4.43:1" in p for p in problems),
                        problems)

    def test_sabotage_dim_and_unpaired_surface(self):
        _, problems = contrast_problems(self.css + "\n.card .x { color: var(--p2p-dim) }\n",
                                        self.tokens)
        self.assertTrue(any("--p2p-dim" in p for p in problems), problems)
        _, problems = contrast_problems(self.css + "\n.y { background: var(--p2p-sunken) }\n",
                                        self.tokens)
        self.assertTrue(any("does not name its text colour" in p for p in problems), problems)

    def test_no_literal_colours(self):
        self.assertEqual(hex_outside_comments(self.css), [])
        self.assertEqual(hex_outside_comments(self.css + "\na { color: #123456 }"), ["#123456"])
        self.assertNotRegex(strip_comments(self.css), r"\b(rgb|rgba|hsl|hsla)\(")
        _, problems = contrast_problems(self.css + "\na { color: red }", self.tokens)
        self.assertTrue(problems)

    def test_every_var_is_defined(self):
        used = set(re.findall(r"var\(\s*(--p2p-[a-z0-9-]+)", self.css))
        for mode, vals in self.tokens.items():
            self.assertEqual(sorted(used - set(vals)), [], mode)


class Markup(unittest.TestCase):
    def test_sections_and_no_external_requests(self):
        page = _read(INDEX)
        for needle in ('<header id="top">', '<section id="hero">', '<p id="version" hidden>',
                       '<section id="get" class="card"', '<section id="first-open"',
                       '<section id="others"', '<section id="needs"', '<section id="terminal"',
                       '<code id="oneliner">', "<footer>", "<noscript>", 'id="offline"',
                       '<meta name="p2p-latest" content="latest.json">'):
            self.assertIn(needle, page)
        # Only same-folder scripts and stylesheets: no CDN, no web fonts, no analytics.
        for tag in re.findall(r"<(?:script|link)\b[^>]*>", page):
            self.assertNotRegex(tag, r"(src|href)=\"(https?:)?//", tag)
        self.assertNotIn("@import", _read(DOWNLOAD_CSS))
        self.assertNotIn("url(", strip_comments(_read(DOWNLOAD_CSS)))
        # The one fetch is the meta's URL.
        js = _read(DOWNLOAD_JS)
        self.assertEqual(len(re.findall(r"\bfetch\(", js)), 1)
        self.assertNotIn("XMLHttpRequest", js)
        self.assertNotIn("innerHTML", js)

    def test_writing_rules(self):
        for p in (INDEX, DOWNLOAD_JS):
            text = _read(p)
            self.assertNotIn("—", text, p)       # no em-dash
            self.assertNotIn("Preview", text, p)
        self.assertIn('href="%s"' % RELEASES, _read(INDEX))

    def test_needs_does_not_turn_away_pay_per_use(self):
        """The setup offers a Claude plan, an Anthropic Console account that
        pays per use, Codex and Cursor: "Before you start" must not say a
        Claude plan is the only way, and latest.json's requires.agent
        neither."""
        page = _read(INDEX)
        sec = re.search(r'<section id="needs".*?</section>', page, re.S).group(0)
        self.assertNotRegex(sec, r"You need a Claude plan")
        for word in ("Claude plan", "pays per use", "Codex", "Cursor"):
            self.assertIn(word, sec)
        sys.path.insert(0, os.path.join(REPO, "branding"))
        try:
            import latest_json
        finally:
            sys.path.pop(0)
        with open(SAMPLE, encoding="utf-8") as fh:
            agent = json.load(fh)["requires"]["agent"]
        self.assertEqual(agent, latest_json.REQUIRES["agent"])
        self.assertIn("pays per use", agent)

    def test_sample_is_a_valid_latest_json(self):
        sys.path.insert(0, os.path.join(REPO, "branding"))
        try:
            import latest_json
        finally:
            sys.path.pop(0)
        with open(SAMPLE, encoding="utf-8") as fh:
            self.assertEqual(latest_json.validate(json.load(fh)), [])


@unittest.skipUnless(NODE, "CANNOT DETERMINE: node is not installed")
class NodeTests(unittest.TestCase):
    def _run(self, js=None):
        env = dict(os.environ)
        env.pop("P2P_DOWNLOAD_JS", None)
        if js:
            env["P2P_DOWNLOAD_JS"] = js
        # Name the file: node 21+ reads a folder argument as a module path.
        return subprocess.run([NODE, "--test", NODE_TEST], capture_output=True, text=True,
                              env=env, cwd=REPO, timeout=120)

    def test_unit_tests_pass(self):
        r = self._run()
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        # Node 23+ prints the spec summary ("ℹ fail 0"); node 18 to 22 print
        # TAP ("# fail 0") when the output is not a terminal, as here and in CI.
        self.assertRegex(r.stdout, r"(?m)^(?:ℹ|#) fail 0$")
        self.assertRegex(r.stdout, r"(?m)^(?:ℹ|#) pass [1-9]\d*$")

    def test_sabotage_arch_always_sure(self):
        src = _read(DOWNLOAD_JS)
        old = 'var out = {os: "other", arch: null, archSure: false, mobile: false};'
        self.assertEqual(src.count(old), 1, "the sabotage replacement must apply exactly once")
        with tempfile.TemporaryDirectory() as d:
            copy = os.path.join(d, "download.js")
            with open(copy, "w", encoding="utf-8") as fh:
                fh.write(src.replace(old, old.replace("archSure: false", "archSure: true")))
            r = self._run(copy)
        self.assertNotEqual(r.returncode, 0, r.stdout[-2000:])


# ------------------------------------------------------------------ render
MEASURE = b"""<!doctype html><html><body style="margin:0">
<iframe id="f" src="/index.html" style="width:360px;height:800px;border:0"></iframe>
<pre id="m">waiting</pre>
<script>
var n = 0;
function parse(c) {
  var m = /rgba?\\(([^)]+)\\)/.exec(c || "");
  if (!m) return null;
  var p = m[1].split(/[\\s,\\/]+/).filter(Boolean).map(Number);
  return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1};
}
function lum(c) {
  function f(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}
function ratio(a, b) {
  var x = lum(a), y = lum(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
function surface(el, win) {
  for (var e = el; e; e = e.parentElement) {
    var c = parse(win.getComputedStyle(e).backgroundColor);
    if (c && c.a > 0) return c;
  }
  return {r: 255, g: 255, b: 255, a: 1};
}
function contrast(d, win) {
  // Every visible element with its own text: rendered text colour against the
  // first painted background behind it (the real cascade, not the CSS file).
  var out = {checked: 0, min: 99, fail: []};
  var all = d.body.querySelectorAll("*");
  for (var i = 0; i < all.length; i++) {
    var el = all[i];
    if (/^(SCRIPT|STYLE|NOSCRIPT)$/.test(el.tagName) || !el.getClientRects().length) continue;
    var own = "";
    for (var k = 0; k < el.childNodes.length; k++) {
      if (el.childNodes[k].nodeType === 3) own += el.childNodes[k].nodeValue;
    }
    own = own.trim();
    if (!own) continue;
    var r = ratio(parse(win.getComputedStyle(el).color), surface(el, win));
    out.checked++;
    out.min = Math.min(out.min, r);
    if (r < 4.5) out.fail.push(el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") +
                               (el.className ? "." + el.className : "") + " " +
                               r.toFixed(2) + " '" + own.slice(0, 40) + "'");
  }
  return out;
}
function poll() {
  var f = document.getElementById("f");
  var d = f.contentDocument;
  if (d && d.getElementById("primary") && d.documentElement.getAttribute("data-note")) {
    var e = d.documentElement;
    var c = contrast(d, f.contentWindow);
    document.getElementById("m").textContent = JSON.stringify(
      {scroll: e.scrollWidth, client: e.clientWidth, checked: c.checked,
       min: Math.round(c.min * 100) / 100, fail: c.fail});
    return;
  }
  if (++n < 200) setTimeout(poll, 50);
}
window.addEventListener("load", poll);
</script></body></html>"""


class _Handler(http.server.SimpleHTTPRequestHandler):
    mode = "ok"          # ok | delay | missing | wide | cascade

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=SITE, **kw)

    def log_message(self, *a):
        pass

    def _send(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass        # chromium already left (the no-budget sabotage case)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/latest.json":
            if self.mode == "missing":
                return self._send(b"not found", "text/plain", 404)
            if self.mode == "delay":
                time.sleep(1.5)
            with open(SAMPLE, "rb") as fh:
                return self._send(fh.read(), "application/json")
        if path == "/__measure.html":
            return self._send(MEASURE, "text/html")
        if path == "/download.css" and self.mode == "wide":
            with open(DOWNLOAD_CSS, "rb") as fh:
                return self._send(fh.read() + b"\n.wrap { min-width: 600px; }\n", "text/css")
        if path == "/download.css" and self.mode == "cascade":
            # The rule this page once had: it outranks .btn-primary.
            with open(DOWNLOAD_CSS, "rb") as fh:
                return self._send(fh.read() + b"\n.card a { color: var(--p2p-text); }\n",
                                  "text/css")
        return super().do_GET()


class _Server:
    def __init__(self, mode):
        handler = type("H", (_Handler,), {"mode": mode})
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = "http://127.0.0.1:%d/" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.srv.shutdown()
        self.srv.server_close()


def chromium(url, *, ua=None, extra=(), budget=True, dump=True):
    with tempfile.TemporaryDirectory() as prof:
        argv = [CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars",
                "--user-data-dir=" + prof]
        if budget:
            argv.append("--virtual-time-budget=10000")
        if ua:
            argv.append("--user-agent=" + ua)
        argv += list(extra)
        if dump:
            argv.append("--dump-dom")
        argv.append(url)
        r = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    return r.stdout


class _Ids(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids[a["id"]] = dict(a, tag=tag)


def page_ids(dom):
    # With scripting on, <noscript> holds raw text, not elements: drop it.
    p = _Ids()
    p.feed(re.sub(r"<noscript>.*?</noscript>", "", dom, flags=re.S))
    return p.ids


@unittest.skipUnless(CHROMIUM, "CANNOT DETERMINE: chromium is not installed")
class Render(unittest.TestCase):
    def render(self, mode, ua, budget=True):
        with _Server(mode) as s:
            dom = chromium(s.url + "index.html", ua=ua, budget=budget)
        self.assertIn("<html", dom, "chromium printed no DOM")
        return dom, page_ids(dom)

    def test_linux(self):
        dom, ids = self.render("ok", UA["linux"])
        self.assertTrue(ids["primary"]["href"].endswith("-x86_64.AppImage"), ids.get("primary"))
        self.assertIn("Version 0.1.4, 5 December 2026.", dom)
        self.assertIn("chmod +x Prompt2Product-0.1.4-x86_64.AppImage", dom)
        self.assertNotIn("hidden", ids["others"])

    def test_safari_mac_guess(self):
        dom, ids = self.render("ok", UA["safari_mac"])
        self.assertTrue(ids["primary"]["href"].endswith("-macOS-arm64.dmg"), ids.get("primary"))
        self.assertTrue(ids["alt"]["href"].endswith("-macOS-x86_64.dmg"), ids.get("alt"))
        self.assertIn("Not sure which Mac you have?", dom)
        self.assertIn("Open the disk image and drag Prompt2Product to Applications.", dom)

    def test_windows(self):
        dom, ids = self.render("ok", UA["windows"])
        self.assertIn(WINDOWS_SENTENCE, dom)
        self.assertNotIn("primary", ids)

    def test_delayed_fetch_still_loads(self):
        # The budget makes chromium wait for the fetch of latest.json.
        dom, ids = self.render("delay", UA["linux"])
        self.assertTrue(ids["primary"]["href"].endswith("-x86_64.AppImage"), ids.get("primary"))

    def test_sabotage_delayed_fetch_without_budget(self):
        # Without the budget the dump comes before the 1.5 s answer: the
        # delayed case above can fail, so it measures something.
        dom, ids = self.render("delay", UA["linux"], budget=False)
        self.assertNotIn("primary", ids)

    def test_offline(self):
        dom, ids = self.render("missing", UA["linux"])
        self.assertIn("offline", ids)
        self.assertEqual(ids["primary"]["href"], RELEASES)
        self.assertIn("hidden", ids["version"])
        self.assertIn("hidden", ids["others"])

    def _measure(self, mode, dark=False, ua="safari_mac"):
        extra = ["--window-size=800,900"] + (["--force-dark-mode"] if dark else [])
        with _Server(mode) as s:
            dom = chromium(s.url + "__measure.html", ua=UA[ua], extra=extra)
        m = re.search(r'<pre id="m">(\{.*?\})</pre>', dom, re.S)
        self.assertIsNotNone(m, "the 360 px frame reported nothing")
        return json.loads(html.unescape(m.group(1)))

    def test_no_sideways_scroll_at_360(self):
        m = self._measure("ok")
        self.assertEqual(m["client"], 360)
        self.assertLessEqual(m["scroll"], m["client"])

    def test_sabotage_wide_rule_scrolls(self):
        m = self._measure("wide")
        self.assertGreater(m["scroll"], m["client"])

    def test_rendered_contrast(self):
        # The cascade as chromium draws it: every visible text against the
        # surface behind it, light and dark, Mac (the fullest state) and Linux.
        for dark in (False, True):
            for ua in ("safari_mac", "linux"):
                m = self._measure("ok", dark=dark, ua=ua)
                self.assertGreater(m["checked"], 20, m)
                self.assertEqual(m["fail"], [], (ua, "dark" if dark else "light", m))
                self.assertGreaterEqual(m["min"], AA)

    def test_sabotage_rendered_contrast(self):
        # ".card a" outranks ".btn-primary": the button text vanishes.
        m = self._measure("cascade")
        self.assertTrue(any(f.startswith("a#primary.btn-primary") for f in m["fail"]), m)

    @unittest.skipUnless(os.environ.get("P2P_SHOTS"), "P2P_SHOTS not set (screenshots are optional)")
    def test_screenshots(self):
        out = os.environ["P2P_SHOTS"]
        os.makedirs(out, exist_ok=True)
        shots = [("light-mac-1280.png", "safari_mac", "1280,900", False),
                 ("dark-mac-1280.png", "safari_mac", "1280,900", True),
                 ("light-mac-390.png", "safari_mac", "390,844", False),
                 ("dark-linux-390.png", "linux", "390,844", True),
                 ("light-linux-1280-full.png", "linux", "1280,1800", False),
                 ("light-mac-390-full.png", "safari_mac", "390,2600", False)]
        with _Server("ok") as s:
            for name, ua, size, dark in shots:
                path = os.path.join(out, name)
                extra = ["--screenshot=" + path, "--window-size=" + size]
                if dark:
                    extra.append("--force-dark-mode")
                chromium(s.url + "index.html", ua=UA[ua], extra=extra, dump=False)
                self.assertTrue(os.path.isfile(path), path)
        print("\n  screenshots in %s" % out, file=sys.stderr)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    skipped = [str(t) for t, why in r.skipped if why.startswith("CANNOT DETERMINE")]
    if skipped:
        print("CANNOT DETERMINE: %d test(s) skipped: %s" % (len(skipped), ", ".join(skipped)))
    if r.wasSuccessful() and not skipped:
        print("DOWNLOAD_PAGE_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
