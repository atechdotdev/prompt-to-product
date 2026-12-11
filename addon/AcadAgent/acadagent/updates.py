"""The update notice: is there a newer Prompt2Product? (R1466)

Off until the user says yes (settings key `update_check` is True). Then,
at most once a day, the app asks github.com for one small file,
`latest.json` on the project's latest release, and remembers the answer.
The request carries only the app's version in its User-Agent. There is no
self-update and no install: "Download" opens the file's address in the
browser.

Thread rule (settings.update is not thread-safe): only the GUI thread
writes settings. `begin` (GUI thread, no request) says whether a fetch is
due; the caller writes `begin_writes(now)` first, then runs
`fetch_outcome` on a worker, which RETURNS the settings changes in
`Outcome.writes` and writes nothing; the worker's done slot writes them.
`check` does all of that on one thread, for tests and tools.

Plain Python, no Qt.
"""
import collections
import json
import os
import platform as _platform
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PUBLIC_REPO = "atechdotdev/prompt-to-product"                           # C1
LATEST_URL = "https://github.com/%s/releases/latest/download/latest.json" % PUBLIC_REPO
RELEASES_URL = "https://github.com/%s/releases/latest" % PUBLIC_REPO
INTERVAL_S = 24 * 3600
TIMEOUT_S = 10
MAX_BYTES = 256 * 1024
ALLOWED_HOSTS = ("github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com")
PAGE_HOSTS = ("github.com", "atech.dev", "www.atech.dev")             # where "Download" / "What's new" may open
Latest = collections.namedtuple("Latest", "version page_url notes_url asset_url asset_name")
Outcome = collections.namedtuple("Outcome", "state latest detail writes")
#: The version acadagent reports when it cannot find its VERSION file.
UNKNOWN_VERSION = "0.0.0+unknown"
#: Plain http is allowed only to these hosts, and only when the request
#: started there (ATECH_UPDATE_URL in tests).
LOCAL_HOSTS = ("127.0.0.1", "localhost")
#: The asset path every file of this project's releases has.
ASSET_PATH = "/%s/releases/download/" % PUBLIC_REPO
#: A clock that went back by more than this makes the check due again.
CLOCK_SLACK_S = 300

_VERSION = re.compile(
    r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


class UpdateError(Exception):
    """A failed fetch, with a short reason in plain words."""


# ------------------------------------------------------------ versions
def parse_version(text):
    """A comparable tuple for "0.1.4", "v0.1.4", "0.1.4-rc.1" or
    "0.1.4+build", else None. A release sorts after its prereleases;
    numeric prerelease parts compare as numbers, before text parts."""
    if not isinstance(text, str):
        return None
    m = _VERSION.match(text.strip())
    if not m:
        return None
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    pre = m.group(4)
    if not pre:
        return (major, minor, patch, 1, ())
    parts = []
    for part in pre.split("."):
        if part.isdigit():
            parts.append((0, int(part), ""))
        else:
            parts.append((1, 0, part))
    return (major, minor, patch, 0, tuple(parts))


def newer(a, b):
    """True when version `a` is newer than version `b`; False when either
    does not parse."""
    pa, pb = parse_version(a), parse_version(b)
    if pa is None or pb is None:
        return False
    return pa > pb


def _current(current):
    if current is not None:
        return str(current)
    try:
        import importlib
        pkg = importlib.import_module(__package__ or "acadagent")
        return str(getattr(pkg, "__version__", "") or UNKNOWN_VERSION)
    except Exception:                                   # noqa: BLE001
        return UNKNOWN_VERSION


def _known(current):
    return current != UNKNOWN_VERSION and parse_version(current) is not None


# ------------------------------------------------------------ settings view
def _cfg(cfg):
    if cfg is not None:
        return cfg
    try:
        from . import settings
        return settings.load()
    except Exception:                                   # noqa: BLE001
        return {}


def _env(env):
    return os.environ if env is None else env


def enabled(cfg=None, env=None):
    """The user said yes (`update_check` is True) and ATECH_UPDATE_CHECK is
    not "0". In an offscreen run (tests, the eval harness) it is also off,
    unless ATECH_UPDATE_CHECK is "1"."""
    cfg, env = _cfg(cfg), _env(env)
    flag = env.get("ATECH_UPDATE_CHECK", "")
    if cfg.get("update_check") is not True or flag == "0":
        return False
    # startswith, as every other offscreen guard: the UI grab harness and
    # the GUI scenarios run "offscreen:configfile=..."
    if (env.get("QT_QPA_PLATFORM") or "").startswith("offscreen") and flag != "1":
        return False
    return True


def due(cfg=None, now=None, env=None):
    """Enabled, and never checked, or checked 24 h ago or more, or the
    last check lies in the future (the clock went back)."""
    cfg = _cfg(cfg)
    if not enabled(cfg, env):
        return False
    now = time.time() if now is None else now
    last = cfg.get("update_check_last")
    if isinstance(last, bool) or not isinstance(last, (int, float)):
        return True
    return now - last >= INTERVAL_S or last > now + CLOCK_SLACK_S


def url(env=None):
    """ATECH_UPDATE_URL when set (tests), else LATEST_URL."""
    return _env(env).get("ATECH_UPDATE_URL") or LATEST_URL


_default_url = url


def platform_key(sys_platform=None, machine=None):
    """("linux", "x86_64"), ("macos", "arm64"), ("macos", "x86_64"), or
    None on a system with no build."""
    sp = sys.platform if sys_platform is None else sys_platform
    if machine is None:
        try:
            machine = _platform.machine()
        except Exception:                               # noqa: BLE001
            machine = ""
    if sp == "darwin":
        osname = "macos"
    elif str(sp).startswith("linux"):
        osname = "linux"
    else:
        return None
    m = (machine or "").lower()
    if m in ("arm64", "aarch64"):
        arch = "arm64"
    elif m in ("x86_64", "amd64"):
        arch = "x86_64"
    else:
        return None
    return (osname, arch)


# ------------------------------------------------------------ fetching
def _host(u):
    try:
        return (urllib.parse.urlsplit(u).hostname or "").lower()
    except ValueError:
        return ""


def _hop_ok(u, start):
    """May a request go to `u`? https on ALLOWED_HOSTS; or, when the request
    started on a local host (ATECH_UPDATE_URL in tests), http or https to
    that same host."""
    try:
        parts = urllib.parse.urlsplit(u)
    except ValueError:
        return False
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    if scheme == "https" and host in ALLOWED_HOSTS:
        return True
    start_host = _host(start)
    return (start_host in LOCAL_HOSTS and host == start_host
            and scheme in ("http", "https"))


class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, start):
        super().__init__()
        self.start = start

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _hop_ok(newurl, self.start):
            raise UpdateError("refused a redirect to %s" % (_host(newurl) or "an unknown address"))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener(start):
    handlers = [_Redirects(start)]
    if _host(start) in LOCAL_HOSTS:
        handlers.append(urllib.request.ProxyHandler({}))    # never via a proxy
    op = urllib.request.build_opener(*handlers)
    op.addheaders = []                                      # no Python-urllib User-Agent
    return op


def fetch_latest(url=None, timeout=TIMEOUT_S, opener=None, current=None):
    """GET latest.json and return it as a dict. Headers: exactly
    User-Agent: Prompt2Product/<current> and Accept: application/json.
    Raises UpdateError with a short reason on any failure."""
    target = url or _default_url()
    if not _hop_ok(target, target):
        raise UpdateError("refused the address %s" % (_host(target) or target))
    req = urllib.request.Request(target, headers={
        "User-Agent": "Prompt2Product/%s" % _current(current),
        "Accept": "application/json",
    })
    op = opener if opener is not None else _opener(target)
    try:
        resp = op.open(req, timeout=timeout)
        try:
            body = resp.read(MAX_BYTES + 1)
        finally:
            resp.close()
    except UpdateError:
        raise
    except urllib.error.HTTPError as exc:
        raise UpdateError("the server answered %s" % exc.code) from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, UpdateError):
            raise reason from None
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise UpdateError("timed out") from None
        raise UpdateError("could not connect (%s)" % reason) from None
    except (socket.timeout, TimeoutError):
        raise UpdateError("timed out") from None
    except OSError as exc:
        raise UpdateError("could not connect (%s)" % (exc.strerror or exc)) from None
    except Exception as exc:                            # noqa: BLE001
        raise UpdateError("failed (%s)" % exc) from None
    if len(body) > MAX_BYTES:
        raise UpdateError("too big")
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise UpdateError("not valid JSON") from None
    if not isinstance(doc, dict):
        raise UpdateError("not valid JSON")
    return doc


def _https_on(u, hosts):
    if not isinstance(u, str):
        return False
    try:
        parts = urllib.parse.urlsplit(u)
    except ValueError:
        return False
    return parts.scheme == "https" and (parts.hostname or "").lower() in hosts


def _asset_ok(u):
    if not _https_on(u, ("github.com",)):
        return False
    path = urllib.parse.urlsplit(u).path
    # "/<repo>/releases/download/../../../other/x" leaves this repo once the
    # browser resolves the dots (also when they are written as %2e).
    segments = urllib.parse.unquote(path).replace("\\", "/").split("/")
    if any(s in (".", "..") for s in segments):
        return False
    return path.startswith(ASSET_PATH)


def read_latest(doc, platform=None):
    """The Latest that a latest.json document names, or None when it is not
    schema 1 of Prompt2Product with a valid version. Addresses that are not
    https on the expected hosts are replaced (page_url: RELEASES_URL;
    notes_url and the asset: ""). The asset is the file for `platform`
    (default platform_key())."""
    if not isinstance(doc, dict):
        return None
    if doc.get("schema") != 1 or doc.get("product") != "Prompt2Product":
        return None
    version = doc.get("version")
    if parse_version(version) is None:
        return None
    page = doc.get("page_url")
    page = page if _https_on(page, PAGE_HOSTS) else RELEASES_URL
    notes = doc.get("notes_url")
    notes = notes if _https_on(notes, PAGE_HOSTS) else ""
    plat = platform_key() if platform is None else platform
    asset_url = asset_name = ""
    if plat:
        assets = doc.get("assets")
        for a in assets if isinstance(assets, list) else ():
            if not isinstance(a, dict):
                continue
            if (a.get("os"), a.get("arch")) != tuple(plat):
                continue
            if _asset_ok(a.get("url")):
                asset_url = a["url"]
                name = a.get("name")
                asset_name = (name if isinstance(name, str) and name
                              else os.path.basename(urllib.parse.urlsplit(asset_url).path))
            break
    return Latest(version.strip(), page, notes, asset_url, asset_name)


# ------------------------------------------------------------ the flow
def _log(text):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("Prompt2Product update check: %s\n" % text)
    except Exception:                                   # noqa: BLE001
        pass


def begin(cfg=None, now=None, env=None, current=None):
    """GUI thread; makes no request. None when a fetch is due now (the
    caller writes begin_writes(now), then runs fetch_outcome on a worker);
    else the Outcome: off, not-due, or error "unknown app version"."""
    cfg = _cfg(cfg)
    now = time.time() if now is None else now
    if not due(cfg, now, env):
        state = "not-due" if enabled(cfg, env) else "off"
        return Outcome(state, None, "", {})
    if not _known(_current(current)):
        return Outcome("error", None, "unknown app version", {})
    return None


def begin_writes(now):
    """Written before the request, so a failing network is not retried at
    every start."""
    return {"update_check_last": now}


def fetch_outcome(now=None, env=None, current=None, fetch=fetch_latest):
    """WORKER thread: fetch and return the Outcome. Writes NOTHING; the
    settings changes are in Outcome.writes (update_latest on success)."""
    now = time.time() if now is None else now
    current = _current(current)
    try:
        doc = fetch(url(env), current=current)
    except UpdateError as exc:
        _log(str(exc))
        return Outcome("error", None, str(exc), {})
    except Exception as exc:                            # noqa: BLE001
        _log(str(exc))
        return Outcome("error", None, "failed (%s)" % exc, {})
    latest = read_latest(doc)
    if latest is None:
        _log("the answer is not a Prompt2Product release")
        return Outcome("error", None, "not a Prompt2Product release", {})
    writes = {"update_latest": {
        "version": latest.version, "page_url": latest.page_url,
        "notes_url": latest.notes_url, "asset_url": latest.asset_url,
        "asset_name": latest.asset_name, "at": now}}
    state = "newer" if newer(latest.version, current) else "current"
    return Outcome(state, latest, "", writes)


def check(cfg=None, now=None, env=None, current=None, fetch=fetch_latest, save=None):
    """begin, write, fetch_outcome, write - on one thread (tests, tools)."""
    if save is None:
        def save(changes):
            from . import settings
            settings.update(**changes)
    cfg = _cfg(cfg)
    now = time.time() if now is None else now
    out = begin(cfg, now, env, current)
    if out is not None:
        return out
    save(begin_writes(now))
    out = fetch_outcome(now, env, current, fetch)
    if out.writes:
        save(out.writes)
    return out


def pending_notice(cfg=None, current=None, platform=None):
    """The cached answer (update_latest) as a Latest when it is newer than
    this app and not the version the user closed; else None. No request.
    Its addresses are checked again like read_latest's; with a `platform`
    that has no build (platform_key() None) the asset is ""."""
    cfg = _cfg(cfg)
    current = _current(current)
    if not _known(current):
        return None
    cached = cfg.get("update_latest")
    if not isinstance(cached, dict):
        return None
    version = cached.get("version")
    if not newer(version, current) or version == cfg.get("update_dismissed", ""):
        return None
    page = cached.get("page_url")
    page = page if _https_on(page, PAGE_HOSTS) else RELEASES_URL
    notes = cached.get("notes_url")
    notes = notes if _https_on(notes, PAGE_HOSTS) else ""
    asset_url = cached.get("asset_url")
    asset_name = cached.get("asset_name")
    plat = platform_key() if platform is None else platform
    if not plat or not _asset_ok(asset_url):
        asset_url = asset_name = ""
    if not isinstance(asset_name, str):
        asset_name = ""
    return Latest(version, page, notes, asset_url, asset_name)


def dismiss(version):
    """The settings change for closing the chip of `version`."""
    return {"update_dismissed": version}
