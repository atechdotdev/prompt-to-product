"""setup_check - is this computer ready to make things? (R1460)

One list of measured facts, shared by `prompt2product --doctor` (doctor.py)
and the "Set up Prompt2Product" window. Each check answers PASS, MISSING,
SKIPPED or UNKNOWN, in plain words, with the command or page that fixes it.

    checks = run_checks()                 # worker only: starts processes
    print(report_text(checks))            # the doctor's text
    exit_code(checks)                     # 0 ready, 1 something missing, 2 could not tell

RULES
    Top-level imports are stdlib only: the detectors (engine, claude_cli,
    sandbox, sdk_tools) are imported inside each check, and a check whose
    detector fails to import or raises answers UNKNOWN with the error,
    never PASS. No QApplication, no FreeCAD, no file writes, no network.
    Every call measures again (a PASS is never cached): run_checks with
    deep=True first clears the detectors' own caches. deep=False starts
    no process; the checks that need one answer UNKNOWN "Not checked yet.".
    Paths are shown with ~ for the home folder (tilde()); the user name
    never appears in a report.
"""
import collections
import os
import re
import shutil
import sys

PASS, MISSING, SKIPPED, UNKNOWN = "PASS", "MISSING", "SKIPPED", "UNKNOWN"
STATES = (PASS, MISSING, SKIPPED, UNKNOWN)

Check = collections.namedtuple(
    "Check", "id title state detail fix_command fix_url required runnable")
InstallAction = collections.namedtuple(
    "InstallAction", "label command note url runnable")

DOWNLOAD_URL = "https://github.com/atechdotdev/prompt-to-product/releases/latest"
README_BWRAP_URL = ("https://github.com/atechdotdev/prompt-to-product"
                    "#bubblewrap-is-installed-but-does-not-work")
UV_URL = "https://docs.astral.sh/uv/getting-started/installation/"

#: The order of run_checks() when no ids are given (platform filters apply).
ORDER = ("engine", "signin", "freecadcmd", "sandbox", "fuse",
         "desktop_entry", "sdk", "serial")
TITLES = {
    "engine": "AI engine",
    "signin": "Signed in",
    "freecadcmd": "FreeCAD",
    "sandbox": "Design sandbox",
    "fuse": "AppImage support",
    "desktop_entry": "Applications menu",
    "sdk": "Atech SDK",
    "serial": "USB board access",
}
REQUIRED = ("engine", "signin", "freecadcmd")
NOT_YET = "Not checked yet."
APP_ID = "dev.atech.Prompt2Product"
#: The groups that may open a USB serial port, in the order asked.
SERIAL_GROUPS = ("dialout", "uucp")

#: The engine the last run_checks() call checked (report_json names it).
_last_engine = None


def _check(cid, state, detail, fix_command="", fix_url="", runnable=False,
           title=None):
    return Check(cid, title or TITLES.get(cid.split(":")[0], cid), state,
                 detail, fix_command or "", fix_url or "",
                 cid.split(":")[0] in REQUIRED, bool(runnable))


# ------------------------------------------------------------- privacy
def _homes(home=None):
    out = [home, os.environ.get("HOME"), os.path.expanduser("~")]
    try:
        import pwd
        out.append(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception:                                   # noqa: BLE001
        pass
    seen = []
    for h in out:
        h = (h or "").rstrip("/")
        if h and h not in seen:
            seen.append(h)
            real = os.path.realpath(h)
            if real != h and real not in seen and real.rstrip("/"):
                seen.append(real)
    return seen


def tilde(text, home=None):
    """`text` with every home folder ($HOME, ~, the account's home in the
    password database, and `home`) shown as ~, longest first, and the
    mounted AppImage ($APPDIR) shown as <image>."""
    text = "%s" % (text if text is not None else "",)
    pairs = [(h, "~") for h in _homes(home)]
    appdir = (os.environ.get("APPDIR") or "").rstrip("/")
    if appdir:
        pairs.append((appdir, "<image>"))
    for old, new in sorted(pairs, key=lambda p: len(p[0]), reverse=True):
        text = re.sub(re.escape(old) + r"(?![\w-])", new, text)
    return text


# ------------------------------------------------------------- helpers
def short_version(v):
    """The first dotted number in a CLI's --version answer ("2.1.332
    (Claude Code)" -> "2.1.332"), else the whole answer."""
    v = (v or "").strip()
    m = re.search(r"\d+(?:\.\d+)+", v)
    return m.group(0) if m else v


def _first_line(text, limit=200):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()[:limit]
    return ""


def _signin_method(name, detail):
    """How the CLI says it is signed in, without an e-mail address."""
    detail = (detail or "").strip()
    if name != "claude":
        m = re.search(r"\busing\s+(.+)", detail, re.I)
        detail = m.group(1).strip() if m else ""
    detail = detail.rstrip(".").strip()
    if "@" in detail or "\n" in detail or len(detail) > 40:
        return ""
    return detail


def _clear_caches():
    """Forget every cached detector answer, so a deep run measures again."""
    try:
        from . import claude_cli
        claude_cli._VERSIONS.clear()
        claude_cli._SHELL_FOUND = None
    except Exception:                                   # noqa: BLE001
        pass
    try:
        from . import agent_cli
        agent_cli._VERSIONS.clear()
    except Exception:                                   # noqa: BLE001
        pass
    for name in ("codex_cli", "cursor_cli"):
        try:
            mod = __import__("%s.%s" % (__package__, name), fromlist=["LOCATOR"])
            mod.LOCATOR._shell_found = None
        except Exception:                               # noqa: BLE001
            pass
    try:
        from . import sdk_tools
        for loc in sdk_tools._LOC:
            loc._shell_found = None
    except Exception:                                   # noqa: BLE001
        pass


def _broken(cid, exc):
    return _check(cid, UNKNOWN, "The app could not run this check: %s"
                  % (_first_line("%s" % (exc,)) or type(exc).__name__))


# -------------------------------------------------------------- checks
def _engine_check(name, deep, cid="engine", home=None):
    from . import engine as eng
    if name not in eng.CLI_ENGINES:
        return _check(cid, UNKNOWN, "The setup check covers Claude Code, "
                      "Codex and Cursor only.")
    mod = eng.cli(name)
    product = mod.PRODUCT
    configured = mod.configured_path()
    exe = mod.locate() if deep else mod.find()
    if not exe:
        if configured:
            return _check(cid, MISSING, tilde(
                "There is no program at the path set in Settings: "
                "%s." % configured, home))
        if not deep:
            return _check(cid, UNKNOWN, NOT_YET)
        return _check(cid, MISSING, "%s is not installed, or the app cannot "
                      "find it." % product, mod.INSTALL_COMMAND,
                      mod.INSTALL_URL, runnable=(name == "claude"))
    if not deep:
        return _check(cid, UNKNOWN, NOT_YET)
    v = mod.version()
    if not v:
        return _check(cid, UNKNOWN, tilde(
            "%s is at %s, but it did not answer when asked for its "
            "version." % (product, exe), home))
    return _check(cid, PASS, tilde("%s %s, at %s."
                                   % (product, short_version(v), exe), home))


def _signin_check(name, engine_check, deep):
    if engine_check.state == MISSING:
        return _check("signin", SKIPPED, "Install the AI engine first.")
    if not deep:
        return _check("signin", UNKNOWN, NOT_YET)
    if engine_check.state != PASS:
        return _check("signin", UNKNOWN, "The app could not check the AI "
                      "engine, so it could not check the sign-in.")
    from . import engine as eng
    mod = eng.cli(name)
    ok, detail = mod.auth_status()
    if ok is True:
        method = _signin_method(name, detail)
        return _check("signin", PASS, "Signed in (%s)." % method if method
                      else "Signed in.")
    if ok is False:
        exe = mod.find() or ""
        args = tuple(mod.login_args())
        if args:
            fix = " ".join([os.path.basename(exe) or name] + list(args))
        else:
            fix = mod.LOGIN_COMMAND
        return _check("signin", MISSING, "Not signed in.", fix,
                      runnable=(name == "claude" and bool(args)))
    reason = _first_line("%s" % (detail or ""), 120)
    return _check("signin", UNKNOWN, "The app could not tell if you are "
                  "signed in." + (" (%s)" % reason if reason else ""))


def _freecadcmd_check(home=None):
    from . import sandbox
    path = sandbox.find_freecadcmd()
    if path:
        return _check("freecadcmd", PASS, tilde(
            "FreeCAD's command-line program, at %s." % path, home))
    return _check("freecadcmd", MISSING, "The app is not complete. "
                  "Download it again.", fix_url=DOWNLOAD_URL)


def _sandbox_check(deep, env, info):
    from . import distro
    forced = env.get("ATECH_SANDBOX_ISOLATION")
    if forced not in ("bwrap", "seatbelt", "unshare", "none"):
        forced = None
    if sys.platform == "darwin":
        if forced:
            mode = forced
        elif not deep:
            return _check("sandbox", UNKNOWN, NOT_YET)
        else:
            from . import sandbox
            mode = sandbox.isolation()
        if mode == "seatbelt":
            return _check("sandbox", PASS, "The macOS sandbox works.")
        return _check("sandbox", MISSING, "The macOS sandbox did not work "
                      "here.")
    not_installed = _check(
        "sandbox", MISSING, "Bubblewrap is not installed. A design script "
        "can still read your files by their full path.",
        distro.install_command("bubblewrap", info), README_BWRAP_URL)
    if forced == "bwrap":
        return _check("sandbox", PASS, "Bubblewrap works. Design scripts "
                      "are isolated.")
    if forced:
        return not_installed
    if not deep:
        return _check("sandbox", UNKNOWN, NOT_YET)
    from . import sandbox
    works, err = sandbox.probe_bwrap()
    if works:
        return _check("sandbox", PASS, "Bubblewrap works. Design scripts "
                      "are isolated.")
    if not err and not shutil.which("bwrap"):
        return not_installed
    return _check("sandbox", MISSING, "Bubblewrap is installed, but the "
                  "system blocked it: %s"
                  % (_first_line(err, 200) or "it did not start."),
                  fix_url=README_BWRAP_URL)


def _fuse_check(info):
    from . import distro
    if shutil.which("fusermount3") or shutil.which("fusermount"):
        return _check("fuse", PASS, "FUSE is installed.")
    return _check("fuse", MISSING, "FUSE is not installed, so the app "
                  "unpacks itself at every start. That is slower.",
                  distro.install_command("fuse3", info))


def _desktop_path(env):
    home = env.get("HOME") or os.path.expanduser("~")
    data = env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    return os.path.join(data, "applications", APP_ID + ".desktop")


def _desktop_check(env):
    try:
        from . import integrate                         # PKG-4, when merged
        ok = bool(integrate.is_integrated(env))
    except Exception:                                   # noqa: BLE001
        ok = os.path.isfile(_desktop_path(env))
    if ok:
        return _check("desktop_entry", PASS, "Prompt2Product is in your "
                      "applications menu.")
    return _check("desktop_entry", MISSING, "Prompt2Product is not in your "
                  "applications menu yet.")


def _uv(env):
    if shutil.which("uv"):
        return True
    home = env.get("HOME") or os.path.expanduser("~")
    return any(os.path.isfile(os.path.join(home, p)) and
               os.access(os.path.join(home, p), os.X_OK)
               for p in (".local/bin/uv", ".cargo/bin/uv"))


def _sdk_check(deep, env, home=None):
    from . import sdk_tools
    path = sdk_tools.locate() if deep else sdk_tools.find()
    if path:
        note = sdk_tools.version_note(path)             # R1785
        return _check("sdk", PASS, tilde("Atech SDK at %s. Used for the "
                                         "board's firmware.%s"
                                         % (path, " " + note if note else ""), home))
    if not deep:
        return _check("sdk", UNKNOWN, NOT_YET)
    detail = "Not installed. You need it only for the board's firmware."
    if _uv(env):
        return _check("sdk", MISSING, detail, sdk_tools.INSTALL_COMMAND)
    return _check("sdk", MISSING, detail + " It installs with uv, which is "
                  "not installed.", fix_url=UV_URL)


def _serial_check():
    """None when no serial group exists on this system."""
    import grp
    groups = []
    for g in SERIAL_GROUPS:
        try:
            groups.append((g, grp.getgrnam(g).gr_gid))
        except KeyError:
            continue
    if not groups:
        return None
    mine = set(os.getgroups()) | {os.getgid()}
    if any(gid in mine for _, gid in groups):
        return _check("serial", PASS, "You can use the board over USB.")
    g = groups[0][0]
    return _check("serial", MISSING, "To upload firmware over USB, your "
                  "user must be in the %s group. Log out and back in after."
                  % g, "sudo usermod -aG %s $USER" % g)


def _applies(cid, env):
    plat = sys.platform
    linux = plat.startswith("linux")
    if cid == "sandbox":
        return linux or plat == "darwin"
    if cid in ("fuse", "desktop_entry"):
        return linux and bool(env.get("APPIMAGE"))
    if cid == "serial":
        return linux
    return True


def _os_release(env, os_release):
    from . import distro
    if isinstance(os_release, dict):
        return os_release
    if isinstance(os_release, str) and os_release:
        return distro.read_os_release(os_release)
    return distro.read_os_release(env.get(distro.ENV) or None)


# ----------------------------------------------------------------- API
def run_checks(ids=None, *, engine=None, deep=True, env=None, os_release=None):
    """The checks `ids` (default ORDER, for this platform), in ORDER.
    `engine`: the CLI engine to check (default the selected one). `env`:
    the environment to read APPIMAGE, HOME, XDG_DATA_HOME and
    ATECH_SANDBOX_ISOLATION from (default os.environ; the detectors read
    os.environ). `os_release`: os-release data (a dict, or a file path)
    instead of this computer's. deep=False starts no process. Worker only
    when deep (login shell, --version, auth status, the bwrap probe)."""
    global _last_engine
    env = os.environ if env is None else env
    want = [c for c in ORDER if (ids is None or c in ids) and _applies(c, env)]
    if deep:
        _clear_caches()
    try:
        info = _os_release(env, os_release)
    except Exception:                                   # noqa: BLE001
        info = {}
    out = []
    eng_check = None
    name = engine
    if "engine" in want or "signin" in want:
        try:
            if name is None:
                from . import engine as eng
                name = eng.current()
            _last_engine = name
            eng_check = _engine_check(name, deep)
        except Exception as exc:                        # noqa: BLE001
            eng_check = _broken("engine", exc)
    for cid in want:
        try:
            if cid == "engine":
                c = eng_check
            elif cid == "signin":
                c = _signin_check(name, eng_check, deep)
            elif cid == "freecadcmd":
                c = _freecadcmd_check()
            elif cid == "sandbox":
                c = _sandbox_check(deep, env, info)
            elif cid == "fuse":
                c = _fuse_check(info)
            elif cid == "desktop_entry":
                c = _desktop_check(env)
            elif cid == "sdk":
                c = _sdk_check(deep, env)
            elif cid == "serial":
                c = _serial_check()
            else:
                c = None
        except Exception as exc:                        # noqa: BLE001
            c = _broken(cid, exc)
        if c is not None:
            out.append(c)
    return out


def engine_choices(*, deep=True):
    """One Check per CLI engine (ids "engine:claude", "engine:codex",
    "engine:cursor"), the same states as the "engine" check."""
    if deep:
        _clear_caches()
    try:
        from . import engine as eng
        names = eng.CLI_ENGINES
    except Exception as exc:                            # noqa: BLE001
        return [_broken("engine", exc)]
    out = []
    for name in names:
        cid = "engine:%s" % name
        try:
            out.append(_engine_check(name, deep, cid))
        except Exception as exc:                        # noqa: BLE001
            out.append(_broken(cid, exc))
    return out


def _install_actions():
    from . import claude_cli, codex_cli, cursor_cli
    return {
        "claude": InstallAction(
            "Install Claude Code", claude_cli.INSTALL_COMMAND,
            "From claude.ai. It needs about 400 MB in your home folder and "
            "no admin password.", claude_cli.INSTALL_URL, True),
        "codex": InstallAction(
            "How to install Codex", codex_cli.INSTALL_COMMAND,
            "It needs Node.js. Run the command in a terminal.",
            codex_cli.INSTALL_URL, False),
        "cursor": InstallAction(
            "How to install Cursor CLI", cursor_cli.INSTALL_COMMAND,
            "Run the command in a terminal.", cursor_cli.INSTALL_URL, False),
    }


def __getattr__(name):
    """INSTALL_ACTIONS is built on first use: its strings live in the CLI
    modules, which import Qt (the top of this module stays stdlib only)."""
    if name == "INSTALL_ACTIONS":
        val = _install_actions()
        globals()["INSTALL_ACTIONS"] = val
        return val
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def install_action(engine=None):
    """INSTALL_ACTIONS[engine] (default the selected engine), or None when
    that engine's program is found. Runs locate(): worker only."""
    from . import engine as eng
    name = engine or eng.current()
    actions = globals().get("INSTALL_ACTIONS") or __getattr__("INSTALL_ACTIONS")
    if name not in actions:
        return None
    if eng.cli(name).locate():
        return None
    return actions[name]


def required_failing(checks):
    """The required checks that are not PASS."""
    return [c for c in checks if c.required and c.state != PASS]


def exit_code(checks):
    """0 when every required check passes; 1 when one is MISSING (or
    SKIPPED, which only follows a missing engine); else 2 (a required
    check could not tell)."""
    bad = required_failing(checks)
    if any(c.state in (MISSING, SKIPPED) for c in bad):
        return 1
    return 2 if bad else 0


def system_line():
    """"Linux x86_64 (CachyOS)" / "Darwin arm64 (macOS 15.1)"."""
    import platform
    name = "%s %s" % (platform.system(), platform.machine())
    extra = ""
    if sys.platform == "darwin":
        ver = platform.mac_ver()[0]
        extra = ("macOS %s" % ver) if ver else ""
    elif sys.platform.startswith("linux"):
        try:
            from . import distro
            extra = distro.read_os_release().get("NAME", "")
        except Exception:                               # noqa: BLE001
            extra = ""
    return ("%s (%s)" % (name, extra)) if extra else name


def _version():
    try:
        from . import __version__
        return __version__
    except Exception:                                   # noqa: BLE001
        return "0.0.0+unknown"


def _product():
    try:
        from . import PRODUCT
        return PRODUCT
    except Exception:                                   # noqa: BLE001
        return "Prompt2Product"


def report_text(checks, *, home=None):
    """The doctor's text: a header, one line per check, a Fix: or See:
    line under each one that is not PASS and has one, and the count of
    required checks that pass. Home folders show as ~."""
    lines = ["%s %s setup check" % (_product(), _version()),
             "System: %s" % system_line()]
    for c in checks:
        lines.append("  %-8s %-18s %s" % (c.state, c.title, c.detail))
        if c.state == MISSING:
            if c.fix_command:
                lines.append("           Fix: %s" % c.fix_command)
            elif c.fix_url:
                lines.append("           See: %s" % c.fix_url)
    req = [c for c in checks if c.required]
    lines.append("Required: %d of %d pass."
                 % (sum(1 for c in req if c.state == PASS), len(req)))
    return tilde("\n".join(lines) + "\n", home)


def report_json(checks, *, home=None):
    """The doctor's --json object (schema 1). Home folders show as ~."""
    req = [c for c in checks if c.required]
    return {
        "schema": 1,
        "product": _product(),
        "version": _version(),
        "system": tilde(system_line(), home),
        "engine": _last_engine or "",
        "checks": [{"id": c.id, "title": c.title, "state": c.state,
                    "required": c.required, "detail": tilde(c.detail, home),
                    "fix_command": tilde(c.fix_command, home),
                    "fix_url": c.fix_url}
                   for c in checks],
        "required_pass": sum(1 for c in req if c.state == PASS),
        "required_total": len(req),
        "exit": exit_code(checks),
    }
