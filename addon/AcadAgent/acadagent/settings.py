"""settings — API key entry and backend configuration.

The key is handed to the agent backend, never stored by this addon in
plaintext of its own. opencode owns credential storage; we POST the key to
its auth endpoint and keep only the provider choice locally.

Backend is opencode FOR NOW. The harness we intend to own replaces the
client in client.py without touching this pane - see docs/prd/agent_harness.md.
"""
import json
import os
import urllib.error
import urllib.request

from PySide6 import QtCore, QtWidgets

CONFIG_DIR = os.path.join(
    os.path.expanduser("~"), ".config", "acadagent")
CONFIG_PATH = os.path.join(CONFIG_DIR, "settings.json")

DEFAULTS = {
    "backend_url": "http://127.0.0.1:4096",
    "provider": "anthropic",
    "model": "",
    # Explicit path to the `claude` binary. Empty = look in the usual places
    # (claude_cli.find_claude). For installs a desktop launch cannot see.
    "claude_path": "",
    # R870: the same for `codex` and `cursor-agent` (codex_cli, cursor_cli).
    "codex_path": "",
    "cursor_path": "",
    # R870: the model of the Codex / Cursor engine ("" = the CLI's own
    # default). A Claude alias in "agent_model" would fail either CLI.
    "codex_model": "",
    "cursor_model": "",
    # Per-turn cost is shown only on request: on a Claude subscription the
    # CLI still reports an API-equivalent dollar figure nobody is billed.
    "show_cost": False,
    # Which version of the data notice (PRIVACY_NOTICE_VERSION) the user has
    # acknowledged. None = never shown / never acknowledged.
    "privacy_ack": None,
    # The chat agent (Claude Code), passed through claude_cli.agent_argv
    # (S16/S26). "" = the CLI's own default: MEASURED 2026-09-25 with the
    # isolated launch, that is Opus (init reports claude-opus-5). Sonnet
    # becomes the default only if a full eval earns it (release PRD S26).
    "agent_model": "",
    # "" = the mode's default (R230: "xhigh" in quality mode, the CLI's own
    # in fast mode - claude_cli.agent_settings).
    "agent_effort": "",
    # --max-budget-usd per turn; 0 = no limit. None = the mode's default
    # (R230: claude_cli.QUALITY_BUDGET_USD in quality mode,
    # DEFAULT_BUDGET_USD in fast mode).
    "agent_budget_usd": None,
    # R230: how the chat agent works. "quality" (the default) = the
    # industrial-design workflow (design brief, sculpted forms, a detail
    # list, review rounds; long turns); "fast" = the draft-first prompt that
    # stops at the first CHECK PASS (the behaviour before R230). One switch
    # for the prompt (build.quality_mode), the budget/effort defaults
    # (claude_cli.agent_settings), the build and ./check timeout
    # (sandbox.default_timeout) and the panel's fix/stall limits.
    # $ATECH_PROMPT_MODE overrides it (the eval, the tests).
    "agent_quality": "quality",
    # R730: after each final build that lands cleanly, a ~25 s assembly /
    # promo video of the design (promo_video.py), saved to
    # ~/Movies/Prompt2Product/. On by default.
    "assembly_video": True,
    # R730: one short Claude reply styles each video (title, tagline, an
    # environment that suits the product, captions); off = a keyword pick.
    "assembly_video_claude": True,
    # R850: the address Get it made by Atech sends the 3D prints from (and
    # Atech replies to); typed once in that window.
    "shop_email": "",
    # R860 the signed-in Atech account: {"id", "email", "name"}; the
    # session itself is in the Keychain (account.py), never here
    "account_user": None,
}

#: R230: the agent modes (settings "agent_quality", $ATECH_PROMPT_MODE).
QUALITY, FAST = "quality", "fast"
AGENT_QUALITIES = [
    (QUALITY, "Quality - designs the whole product, takes longer"),
    (FAST, "Fast - a quick first version"),
]
#: R230: the env override of "agent_quality" (the eval harness, the tests).
MODE_ENV = "ATECH_PROMPT_MODE"
#: R275: the --effort levels (claude_cli.EFFORTS, from `claude --help`;
#: test_quality_prompt_r270 keeps the two equal) and quality mode's default
#: effort (claude_cli.QUALITY_EFFORT, kept equal by the same test). xhigh
#: stays the default until an A/B run shows "high" scores the same with
#: fewer thinking stalls (round 1: 12-19 min before the first write).
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
QUALITY_EFFORT = "xhigh"
#: R275: the env override of the MODE DEFAULT effort, for that A/B run (the
#: eval sets it per arm). It never overrides the user's own "agent_effort";
#: an unknown level is ignored.
EFFORT_ENV = "ATECH_AGENT_EFFORT"

#: Model choices offered for Claude Code (aliases the CLI resolves itself).
AGENT_MODELS = [
    ("", "Claude Code default (Opus)"),
    ("opus", "Opus"),
    ("sonnet", "Sonnet"),
    ("haiku", "Haiku"),
]

PROVIDERS = [
    ("anthropic", "Anthropic"),
    ("openai", "OpenAI"),
    ("openrouter", "OpenRouter"),
    ("opencode", "OpenCode Zen"),
]

#: Placeholder shown in the key field for each provider: the key's visible
#: prefix where the vendor has one, never another vendor's.
KEY_PLACEHOLDERS = {
    "anthropic": "sk-ant-…",
    "openai": "sk-…",
    "openrouter": "sk-or-…",
    "opencode": "API key",
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            cfg.update(data)
    except (OSError, ValueError):
        pass
    return cfg


def agent_quality(cfg=None):
    """R230: "quality" or "fast" - $ATECH_PROMPT_MODE when it names one,
    else the settings' "agent_quality" (an unknown value = the default).
    A `cfg` dict passed WITHOUT the key (a caller that built its own dict,
    from before R230) keeps the fast behaviour it was written for;
    load() always carries the key, so Studio's own reads default to
    quality."""
    env = (os.environ.get(MODE_ENV) or "").strip().lower()
    if env in (QUALITY, FAST):
        return env
    if cfg is None:
        cfg = load()
    if "agent_quality" not in cfg:
        return FAST
    val = str(cfg.get("agent_quality") or "").strip().lower()
    return val if val in (QUALITY, FAST) else DEFAULTS["agent_quality"]


def quality_default_effort():
    """R275: quality mode's default effort - $ATECH_AGENT_EFFORT when it
    names a level, else QUALITY_EFFORT."""
    env = (os.environ.get(EFFORT_ENV) or "").strip().lower()
    return env if env in EFFORT_LEVELS else QUALITY_EFFORT


def mode_default_effort(cfg=None):
    """R275: the effort a turn gets when the user chose none ("Mode
    default"): quality_default_effort() in quality mode, "" (the CLI's
    own) in fast mode."""
    return quality_default_effort() if agent_quality(cfg) == QUALITY else ""


def effective_effort(cfg=None):
    """R275: the effort the next turn really runs at - the user's own
    "agent_effort" when set, else mode_default_effort(). The eval records
    it next to each turn so the A/B is measured, not assumed."""
    if cfg is None:
        cfg = load()
    own = cfg.get("agent_effort")
    own = own.strip().lower() if isinstance(own, str) else ""
    return own or mode_default_effort(cfg)


def effort_default_label():
    """The "Mode default" effort entry. Short: the full sentence was cut off
    in the combo at every window size (final review: effort-truncated); what
    each mode runs at is in effort_default_tip()."""
    return "Mode default"


def effort_default_tip():
    """R500: what BOTH modes run at (quality: quality_default_effort(),
    which follows $ATECH_AGENT_EFFORT; fast: the CLI's own)."""
    return ("Mode default: quality mode uses %s, fast mode uses Claude "
            "Code's own." % quality_default_effort())


def mode_default_budget(mode):
    """R500: the budget a turn gets in `mode` when the user set none."""
    from . import claude_cli as _cc
    return _cc.QUALITY_BUDGET_USD if mode == QUALITY else _cc.DEFAULT_BUDGET_USD


def save(cfg):
    """Write the settings. Raises OSError when the folder is not writable;
    callers show "Could not save settings" rather than a traceback."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    os.replace(tmp, CONFIG_PATH)     # never a half-written settings.json
    return CONFIG_PATH


def update(**changes):
    """Merge `changes` into the stored settings. Returns True when saved.

    Every writer goes through a merge: a dialog that rebuilt the whole dict
    used to drop keys it did not know about (the privacy acknowledgement
    would have been forgotten on the next Save)."""
    cfg = load()
    cfg.update(changes)
    try:
        save(cfg)
        return True
    except OSError:
        return False


# ------------------------------------------------------------ data notice
#: Bump when the notice text changes materially; the user is asked again.
#: 3 = the style data added (the text on the front, who it is for, the
#: person's words, mood pictures); 2 = the final wording (2026-10-03);
#: 1 was the draft shown during testing.
PRIVACY_NOTICE_VERSION = 3

#: Every statement below was read off the code, and must stay true of it:
#:   what you type + build.document_brief (document name; each solid's name,
#:   volume and size; Atech board/module names, ports and size; the 3D-view
#:   selection with picked points) -> panel._send_claude;
#:   "Add view" / "Ask about this view" PNGs -> panel._turn_images, vision;
#:   files the agent reads -> claude_cli.agent_argv (tools Read, Write, Edit,
#:   Glob, Grep and only `./check` for Bash; one --add-dir: the chat folder),
#:   including check.png, the picture ./check renders of its own build;
#:   chat folders -> build.new_workspace; the script on the objects ->
#:   build.apply (AtechAgentScript); ~/.claude -> Claude Code itself.
#:   the chat's style -> build.style_block -> atech_style.prompt_block
#:   (text on the front, "for", the note, mood picture names to Read).
#: Claude Code's own default prompt is kept (--append-system-prompt), so
#: what it adds to any session goes too. The notice makes no claim about
#: what Anthropic keeps or for how long: that is Anthropic's terms for the
#: user's own Claude account, not restated here.
PRIVACY_NOTICE_TITLE = "Before your first message"
PRIVACY_NOTICE_BODY = (
    "The chat runs Claude Code on this computer, signed in to your own "
    "Claude account. Each message you send goes to Anthropic through that "
    "account, together with:\n"
    "  - a summary of the open document: its name, each solid's name, "
    "volume and size, the Atech board and modules on it, and what you have "
    "selected in the 3D view;\n"
    "  - any picture of the 3D view you attach with \"Add view\" or "
    "\"Add screenshot to context\";\n"
    "  - the style you chose for the chat, if any: the text you want on "
    "the front, who it is for, your own words about it, and any mood "
    "pictures you added (the agent looks at them);\n"
    "  - the files the agent reads in this chat's folder while it works: "
    "its design script, the pictures it renders of its own build to check "
    "it, the Atech reference files copied there, and what its build "
    "check (./check) prints.\n"
    "Claude Code also adds what it includes in any session, such as the "
    "chat folder's path and the name of your operating system. What "
    "Anthropic does with all of this is set by the terms of your Claude "
    "account.\n"
    "Kept on this computer:\n"
    "  - one folder per chat, with the design script and pictures, in %s "
    "(you can delete old ones in Settings, under Projects and chats);\n"
    "  - the design script inside every document the agent builds into, so "
    "it is saved with your .FCStd file;\n"
    "  - Claude Code's own conversation history, under ~/.claude;\n"
    "  - these settings, in %s."
)


#: R870: the notice for the Codex and Cursor engines. The messages go to
#: another company, so each engine is acknowledged on its own
#: (privacy_ack_<engine>); Claude Code keeps "privacy_ack". Read off
#: codex_cli / cursor_cli: their sandboxes confine the agent's WRITES to the
#: chat folder, not its reads (measured for Codex: `cat ~/.zshrc` worked).
_OTHER_NOTICE_BODY = (
    "The chat runs %(product)s on this computer, signed in to your own "
    "%(account)s. Each message you send goes to %(vendor)s through that "
    "account, together with:\n"
    "  - a summary of the open document: its name, each solid's name, "
    "volume and size, the Atech board and modules on it, and what you have "
    "selected in the 3D view;\n"
    "  - any picture of the 3D view you attach with \"Add view\" or "
    "\"Add screenshot to context\";\n"
    "  - the style you chose for the chat, if any: the text you want on "
    "the front, who it is for, your own words about it, and any mood "
    "pictures you added (the agent looks at them);\n"
    "  - the files the agent reads while it works: its design script, the "
    "pictures it renders of its own build to check it, the Atech reference "
    "files copied there, and what its build check (./check) prints. "
    "%(product)s's sandbox keeps the agent's changes inside the chat's "
    "folder, but it does not stop the agent reading other files on this "
    "computer, and what it reads goes too.\n"
    "%(product)s also adds what it includes in any session, such as the "
    "chat folder's path and the name of your operating system.%(extra)s "
    "What %(vendor)s does with all of this is set by the terms of your "
    "%(account)s.\n"
    "Kept on this computer:\n"
    "  - one folder per chat, with the design script and pictures, in %%s "
    "(you can delete old ones in Settings, under Projects and chats);\n"
    "  - the design script inside every document the agent builds into, so "
    "it is saved with your .FCStd file;\n"
    "  - %(product)s's own conversation history, under %(history)s;\n"
    "  - these settings, in %%s."
)
_NOTICE_FACTS = {
    "codex": {"product": "Codex", "vendor": "OpenAI",
              "account": "OpenAI account (ChatGPT or an API key)",
              "history": "~/.codex", "extra": ""},
    "cursor": {"product": "Cursor", "vendor": "Cursor",
               "account": "Cursor account",
               "history": "~/.cursor",
               "extra": " It also uses your own Cursor MCP servers and "
                        "rules, which may send data elsewhere."},
}


def _notice_engine(cfg=None):
    """The engine the data notice is about: the selected one (an engine
    without its own notice reads as Claude Code's)."""
    if cfg is None:
        try:
            from . import engine as _engine
            name = _engine.current()
        except Exception:                              # noqa: BLE001
            name = "claude"
    else:
        name = cfg.get("engine")
    return name if name in _NOTICE_FACTS else "claude"


def _ack_key(name):
    return "privacy_ack" if name == "claude" else "privacy_ack_%s" % name


def privacy_acknowledged(cfg=None):
    name = _notice_engine(cfg)
    cfg = cfg if cfg is not None else load()
    try:
        return int(cfg.get(_ack_key(name)) or 0) >= PRIVACY_NOTICE_VERSION
    except (TypeError, ValueError):
        return False


def acknowledge_privacy():
    """Persist the acknowledgement (of the selected engine's notice).
    False when it could not be written."""
    return update(**{_ack_key(_notice_engine()): PRIVACY_NOTICE_VERSION})


def privacy_notice_body():
    name = _notice_engine()
    body = PRIVACY_NOTICE_BODY if name == "claude" else \
        _OTHER_NOTICE_BODY % _NOTICE_FACTS[name]
    return body % (chat_workspace_root(), CONFIG_PATH)


# ------------------------------------------------------ chat workspaces
def chat_workspace_root():
    """The folder build.new_workspace() creates chat-* folders in.

    Same derivation as build.new_workspace (FreeCAD's user data dir, else
    acadagent.fallback_data_root()) - kept in step by
    tests/test_chat_robustness.py, which compares the two."""
    try:
        import FreeCAD
        root = FreeCAD.getUserAppDataDir()
    except Exception:                                  # noqa: BLE001
        from . import fallback_data_root
        root = fallback_data_root()
    return os.path.join(root, "agent")


def old_workspaces(keep=(), root=None):
    """chat-* folders under the workspace root, except those in `keep` and
    those of saved projects (saved_project_workspaces, R500).
    Returns [(path, bytes)]. Only folders named chat-* are ever listed."""
    root = root or chat_workspace_root()
    # R500: a saved project's chat folders are never offered for deletion.
    keep = {os.path.realpath(k) for k in
            tuple(keep or ()) + tuple(saved_project_workspaces(root)) if k}
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return out
    for name in names:
        path = os.path.join(root, name)
        if not name.startswith("chat-") or os.path.islink(path) or \
                not os.path.isdir(path) or os.path.realpath(path) in keep:
            continue
        size = 0
        for dp, _dn, fn in os.walk(path):
            for f in fn:
                try:
                    size += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
        out.append((path, size))
    return out


def saved_project_workspaces(root=None):
    """R500: the chat folders of SAVED projects - every chat folder the
    session store (panel.sessions_path: sessions.json) records for a
    project whose file is still on disk, and the past chats
    (past_chats.json) of those projects. "Clear old chats" never deletes
    a saved project's chat."""
    root = root or chat_workspace_root()
    out = []

    def _load(name):
        try:
            with open(os.path.join(root, name), encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}
    sessions = _load("sessions.json")
    saved = set()
    for key, rec in sessions.items():
        if not isinstance(rec, dict):
            continue
        path = rec.get("path")
        if isinstance(path, str) and path and os.path.isfile(path):
            saved.add(key)
            if isinstance(rec.get("ws"), str):
                out.append(rec["ws"])
    for key, chats in _load("past_chats.json").items():
        if key in saved and isinstance(chats, list):
            out += [c["ws"] for c in chats if isinstance(c, dict)
                    and isinstance(c.get("ws"), str)]
    return out


def clear_workspaces(keep=(), root=None):
    """Delete old chat folders (never those in `keep`, never a saved
    project's (saved_project_workspaces, R500), never anything not named
    chat-*). Returns (removed_count, failed_count)."""
    import shutil
    import stat
    removed = failed = 0

    def _writable(fn, p, _exc):
        # Reference copies are made read-only on purpose (R14).
        try:
            os.chmod(p, stat.S_IWUSR | stat.S_IRUSR)
            fn(p)
        except OSError:
            pass
    for path, _size in old_workspaces(keep, root):
        try:
            shutil.rmtree(path, onerror=_writable)
        except OSError:
            pass
        if os.path.exists(path):
            failed += 1
        else:
            removed += 1
    return removed, failed


def _human(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "bytes" else \
                ("%.1f %s" % (n, unit))
        n /= 1024.0


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent settings] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def _hostport(url):
    return url.split("//")[-1].split("/")[0] or url


def key_url_ok(base_url):
    """(ok, reason) - may an API key be sent to this backend URL? (R24)

    Only over https, or plain http to this computer (127.0.0.1, ::1,
    localhost). A key typed into a free-text URL field must never cross the
    network in clear text."""
    try:
        from urllib.parse import urlsplit
        parts = urlsplit((base_url or "").strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return False, "That backend address is not a valid URL."
    if parts.scheme == "https" and host:
        return True, ""
    if parts.scheme == "http" and host in ("127.0.0.1", "::1", "localhost"):
        return True, ""
    return False, ("The key was not sent: the backend address must be "
                   "https, or http on this computer (127.0.0.1).")


def set_api_key(base_url, provider, key, timeout=20):
    """PUT the key to the backend. Returns (ok, message).

    Never reports success it did not observe. The message is plain words for
    the dialog; the raw cause goes to the Report view.
    """
    ok, why = key_url_ok(base_url)
    if not ok:
        _log("key PUT refused for %r" % (base_url,))
        return False, why
    url = "%s/auth/%s" % (base_url.rstrip("/"), provider)
    body = json.dumps({"type": "api", "key": key}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="PUT",
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.getcode()
            if 200 <= code < 300:
                return True, "Key saved."
            _log("key PUT returned HTTP %d" % code)
            return False, "The agent server did not accept the key."
    except urllib.error.HTTPError as exc:
        _log("key PUT HTTP %d: %s" % (exc.code, exc.read()[:200].decode(
            "utf-8", "replace")))
        return False, "The agent server did not accept the key."
    except (urllib.error.URLError, OSError) as exc:
        _log("key PUT failed: %r" % (exc,))
        return False, ("Could not reach the agent server at %s."
                       % _hostport(base_url))


# ------------------------------------------------------ the dialog (R1542)
#: The Settings page shown last in this session (no persistence).
_LAST_PAGE = 0

#: (list text, page objectName), in page order.
PAGES = (("AI engine", "SettingsPageEngine"),
         ("Projects and chats", "SettingsPageProjects"),
         ("Appearance", "SettingsPageAppearance"),
         ("Design style", "SettingsPageDesigns"),
         ("About", "SettingsPageAbout"))
PAGE_ENGINE, PAGE_PROJECTS, PAGE_APPEARANCE, PAGE_DESIGNS, PAGE_ABOUT = range(5)

#: ui_slots slot -> (container objectName, page index). INT-C1.
SLOTS = {"settings.setup": ("SettingsSetupSlot", PAGE_ENGINE),
         "settings.agent": ("SettingsAgentSlot", PAGE_ENGINE),
         "settings.style": ("SettingsStyleSlot", PAGE_DESIGNS),
         "settings.updates": ("SettingsUpdatesSlot", PAGE_ABOUT)}

#: Colours are tokens only (filled by style.qss with _roles()).
SETTINGS_QSS = """
#SettingsNote {{ color: {text_2}; font-size: {fs_small}px; }}
#SettingsStatus[state="ok"] {{ color: {ok}; }}
#SettingsStatus[state="fail"] {{ color: {fail}; }}
#SettingsStatus[state="idle"] {{ color: {text_2}; }}
#SettingsNav {{
    background: transparent; border: none; outline: none;
    color: {text}; font-size: {fs_body}px;
}}
#SettingsNav::item {{ padding: 8px 12px; border-radius: 8px; }}
#SettingsNav::item:hover {{ background: {hover}; }}
#SettingsNav::item:selected {{ background: {line_strong}; color: {text}; font-weight: 600; }}
"""


def _roles():
    """Values SETTINGS_QSS needs that style.tokens() may not have yet:
    `text_2` (the readable secondary text colour, UI-2) falls back to
    `text`; never `muted`, which is 4.43:1 on the light base."""
    from . import style
    t = style.tokens()
    return {"text_2": t.get("text_2") or t["text"], "fs_small": 12,
            "fs_body": 13}


def _sheet():
    """SETTINGS_QSS filled; with the shared components when style.qss
    offers them (UI-2's `components=True`)."""
    import inspect
    from . import style
    extra = _roles()
    try:
        if "components" in inspect.signature(style.qss).parameters:
            return style.qss(SETTINGS_QSS, components=True, **extra)
    except (TypeError, ValueError):
        pass
    return style.qss(SETTINGS_QSS, **extra)


def _app_version():
    try:
        from . import __version__
        return str(__version__)
    except Exception:                                  # noqa: BLE001
        return ""


def _product():
    try:
        from . import style
        return style.PRODUCT
    except Exception:                                  # noqa: BLE001
        return "Prompt2Product"


def _small_button(text, tip=""):
    """A secondary small button: style.button() once it exists (UI-2),
    else a plain QPushButton carrying the same properties."""
    try:
        from . import style
        make = getattr(style, "button", None)
        if callable(make):
            return make(text, variant="secondary", size="sm", tip=tip or None)
    except Exception as exc:                          # noqa: BLE001
        _log("button: %r" % (exc,))
    b = QtWidgets.QPushButton(text)
    b.setProperty("variant", "secondary")
    b.setProperty("controlSize", "sm")
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    return b


class _VisibilityWatch(QtCore.QObject):
    """Calls `fn` when the watched widget is shown or hidden by code."""

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def eventFilter(self, obj, ev):                   # noqa: N802
        if ev.type() in (QtCore.QEvent.ShowToParent, QtCore.QEvent.HideToParent):
            try:
                self._fn()
            except Exception as exc:                  # noqa: BLE001
                _log("settings nav: %r" % (exc,))
        return False


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, parent=None, keep_workspaces=(), page=None):
        super().__init__(parent)
        self.setObjectName("AtechSettings")
        self.setWindowTitle("Settings")
        self.setProperty("atech", "true")
        cfg = load()
        self._keep = tuple(keep_workspaces or ())

        # R1542: five short pages with a list on the left; each page
        # scrolls, the status line and the buttons never do.
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(12)
        body = QtWidgets.QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body, 1)
        self.nav = QtWidgets.QListWidget()
        self.nav.setObjectName("SettingsNav")
        self.nav.setFixedWidth(168)
        self.nav.setAccessibleName("Settings pages")
        self.nav.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.setObjectName("SettingsPages")
        body.addWidget(self.nav)
        body.addWidget(self.pages, 1)
        self._page_bodies = []
        for text, name in PAGES:
            self.nav.addItem(text)
            sc = QtWidgets.QScrollArea()
            sc.setObjectName(name)
            sc.setWidgetResizable(True)
            sc.setFrameShape(QtWidgets.QFrame.NoFrame)
            inner = QtWidgets.QWidget()
            inner.setObjectName(name + "Body")
            sc.setWidget(inner)
            # the dialog's own background shows through (no light palette
            # square behind dark text when the app palette is not set)
            sc.viewport().setAutoFillBackground(False)
            inner.setAutoFillBackground(False)
            self.pages.addWidget(sc)
            self._page_bodies.append(inner)
        self.nav.currentRowChanged.connect(self._on_page)
        self._slots = {}
        for slot, (cname, _idx) in SLOTS.items():
            c = QtWidgets.QWidget()
            c.setObjectName(cname)
            lay = QtWidgets.QVBoxLayout(c)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(8)
            c.dialog = self                 # INT-C1: factories may use it
            c.hide()                        # until a slot widget is in it
            self._slots[slot] = c

        form = QtWidgets.QFormLayout(self._page_bodies[PAGE_ENGINE])
        form.addRow(self._slots["settings.setup"])
        pform = QtWidgets.QFormLayout(self._page_bodies[PAGE_PROJECTS])
        self._form_projects = pform
        for f in (form, pform):
            # a row too wide for a narrow window puts its field under the
            # label instead of pushing the page past the window's edge
            f.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)
            f.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)

        # ENGINE first: it decides whether anything below it even applies.
        # Claude Code uses your existing Claude Code login and needs no key;
        # OpenCode and the direct API need a provider and a token.
        from . import engine as _engine
        self._engine_mod = _engine
        self.engine = QtWidgets.QComboBox()
        # R24: the public build offers Claude Code only; the dev engines
        # need ATECH_DEV_ENGINES=1.
        self._dev = _engine.dev_engines()
        for eid, title, desc in _engine.offered():
            self.engine.addItem(title, eid)
            self.engine.setItemData(self.engine.count() - 1, desc,
                                    QtCore.Qt.ToolTipRole)
        eidx = self.engine.findData(_engine.current())
        if eidx >= 0:
            self.engine.setCurrentIndex(eidx)
        self.engine.currentIndexChanged.connect(self._on_engine_changed)
        form.addRow("Agent engine", self.engine)

        self.engine_note = QtWidgets.QLabel("")
        self.engine_note.setObjectName("SettingsNote")
        self.engine_note.setWordWrap(True)
        self.engine_note.setTextInteractionFlags(
            QtCore.Qt.TextSelectableByMouse)
        form.addRow("", self.engine_note)

        # Where claude lives, for installs a desktop launch cannot see (R22).
        prow = QtWidgets.QHBoxLayout()
        self.claude_path = QtWidgets.QLineEdit(cfg.get("claude_path") or "")
        self.claude_path.setPlaceholderText("found automatically")
        self.claude_path.editingFinished.connect(self._on_engine_changed)
        browse = QtWidgets.QPushButton("Browse…")
        browse.clicked.connect(self._on_browse)
        prow.addWidget(self.claude_path, 1)
        prow.addWidget(browse)
        self._claude_row = QtWidgets.QWidget()
        self._claude_row.setLayout(prow)
        prow.setContentsMargins(0, 0, 0, 0)
        form.addRow("Claude Code", self._claude_row)
        # R870: the same for Codex and Cursor; only the selected engine's
        # row is shown (_on_engine_changed).
        self._paths = {"claude": self.claude_path}
        self._path_rows = {"claude": self._claude_row}
        for eid, label in (("codex", "Codex"), ("cursor", "Cursor CLI")):
            mod = _engine.cli(eid)
            row = QtWidgets.QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            field = QtWidgets.QLineEdit(cfg.get(mod.PATH_KEY) or "")
            field.setPlaceholderText("found automatically")
            field.editingFinished.connect(self._on_engine_changed)
            btn = QtWidgets.QPushButton("Browse…")
            btn.clicked.connect(
                lambda _=False, e=eid: self._on_browse(e))
            row.addWidget(field, 1)
            row.addWidget(btn)
            w = QtWidgets.QWidget()
            w.setLayout(row)
            form.addRow(label, w)
            self._paths[eid] = field
            self._path_rows[eid] = w

        # The chat agent's model, effort and per-turn budget (S16/S26).
        # R870: one model field per CLI engine; this box shows the selected
        # engine's and keeps the others' (self._models) until Save.
        self.agent_model = QtWidgets.QComboBox()
        self.agent_model.setEditable(True)
        self._models = {}
        for eid in _engine.CLI_ENGINES:
            val = cfg.get(_engine.cli(eid).MODEL_KEY)
            self._models[eid] = val.strip() if isinstance(val, str) else ""
        self._model_eid = None
        form.addRow("Claude model", self.agent_model)
        # R230: the agent mode (quality by default; $ATECH_PROMPT_MODE wins).
        self.agent_quality = QtWidgets.QComboBox()
        for qid, label in AGENT_QUALITIES:
            self.agent_quality.addItem(label, qid)
        qidx = self.agent_quality.findData(agent_quality(cfg))
        self.agent_quality.setCurrentIndex(max(0, qidx))
        self.agent_quality.setToolTip(
            "Quality: the agent writes a design brief, sculpts the body, works "
            "through a detail list and reviews its own renders (long replies, "
            "higher cost). Fast: a quick first version that stops at the "
            "first passing check.")
        form.addRow("Agent mode", self.agent_quality)
        self.agent_effort = QtWidgets.QComboBox()
        # R275: the label names the default the mode really uses.
        self.agent_effort.addItem(effort_default_label(), "")
        self.agent_effort.setItemData(0, effort_default_tip(),
                                      QtCore.Qt.ToolTipRole)
        self.agent_effort.setToolTip(
            "How hard Claude Code thinks before it answers. "
            + effort_default_tip())
        from . import claude_cli as _cc
        for lvl in _cc.EFFORTS:
            self.agent_effort.addItem(lvl, lvl)
        eidx2 = self.agent_effort.findData(cfg.get("agent_effort") or "")
        self.agent_effort.setCurrentIndex(max(0, eidx2))
        form.addRow("Effort", self.agent_effort)
        self.agent_budget = QtWidgets.QDoubleSpinBox()
        self.agent_budget.setRange(0.0, 100.0)
        self.agent_budget.setSingleStep(0.5)
        self.agent_budget.setDecimals(2)
        self.agent_budget.setPrefix("$ ")
        self.agent_budget.setSpecialValueText("no limit")
        # R230: the budget the next turn really gets (an unset budget shows
        # the mode's default). It is saved only when the user changes it, so
        # an untouched dialog never pins the mode default as a choice.
        try:
            shown = _cc.agent_settings(cfg)["budget"]
            self.agent_budget.setValue(float(shown or 0.0))
        except (TypeError, ValueError, KeyError):
            self.agent_budget.setValue(_cc.DEFAULT_BUDGET_USD)
        self._budget_shown = round(float(self.agent_budget.value()), 2)
        self.agent_budget.setToolTip(
            "Claude Code stops a reply that would cost more than this "
            "(what it would cost on the API). Codex and Cursor have no such "
            "limit.")
        # R500: "Use mode default" forgets the user's own budget, so the
        # mode's default applies again (and follows a mode change).
        self._budget_user = bool(cfg.get("agent_budget_user")) and \
            cfg.get("agent_budget_usd") is not None
        self._budget_reset = False
        brow = QtWidgets.QHBoxLayout()
        brow.setContentsMargins(0, 0, 0, 0)
        brow.addWidget(self.agent_budget, 1)
        self.budget_default = QtWidgets.QPushButton("Use mode default")
        self.budget_default.setAccessibleName("Use the mode's default budget")
        self.budget_default.setToolTip(
            "Forget your own budget: quality mode gets $%.0f a reply, fast "
            "mode $%.0f." % (mode_default_budget(QUALITY),
                             mode_default_budget(FAST)))
        self.budget_default.clicked.connect(self._on_budget_default)
        brow.addWidget(self.budget_default)
        self._budget_row = QtWidgets.QWidget()
        self._budget_row.setLayout(brow)
        form.addRow("Budget per reply", self._budget_row)
        self.agent_quality.currentIndexChanged.connect(self._on_mode_changed)

        # R500: where new projects go (projects_store.projects_dir).
        self._projects_folder = self._projects_dir()
        frow = QtWidgets.QHBoxLayout()
        frow.setContentsMargins(0, 0, 0, 0)
        self.projects_folder = QtWidgets.QLineEdit(self._projects_folder)
        self.projects_folder.setReadOnly(True)
        self.projects_folder.setAccessibleName("Projects folder")
        pbrowse = QtWidgets.QPushButton("Choose…")
        pbrowse.setAccessibleName("Choose the projects folder")
        pbrowse.clicked.connect(self._on_choose_projects)
        frow.addWidget(self.projects_folder, 1)
        frow.addWidget(pbrowse)
        self._projects_row = QtWidgets.QWidget()
        self._projects_row.setLayout(frow)
        pform.addRow("Projects folder", self._projects_row)

        self.backend = QtWidgets.QLineEdit(cfg["backend_url"])
        form.addRow("Backend URL", self.backend)

        self.provider = QtWidgets.QComboBox()
        for pid, label in PROVIDERS:
            self.provider.addItem(label, pid)
        idx = self.provider.findData(cfg.get("provider", "anthropic"))
        if idx >= 0:
            self.provider.setCurrentIndex(idx)
        self.provider.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow("Provider", self.provider)

        self.key = QtWidgets.QLineEdit()
        self.key.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow("API key", self.key)

        self.model = QtWidgets.QLineEdit(cfg.get("model", ""))
        self.model.setPlaceholderText("leave blank for the default model")
        form.addRow("Model", self.model)
        # INT-C1: the look check (STYLE) and other agent rows, LAST row.
        form.addRow(self._slots["settings.agent"])

        self.show_cost = QtWidgets.QCheckBox(
            "Show the reported cost of each reply")
        self.show_cost.setChecked(bool(cfg.get("show_cost")))
        self.show_cost.setToolTip(
            "On a Claude subscription this is what it would cost on the API, "
            "not what you are billed.")
        pform.addRow("", self.show_cost)

        # R730: the assembly video after each build
        self.assembly_video = QtWidgets.QCheckBox(
            "Make an assembly video after each build")
        self.assembly_video.setChecked(bool(cfg.get("assembly_video", True)))
        self.assembly_video.setToolTip(
            "A short video of the finished product, then every part going "
            "together, saved to your Movies folder. It is made in the "
            "background while you keep working.")
        pform.addRow("Video", self.assembly_video)
        self.assembly_video_claude = QtWidgets.QCheckBox(
            "Let Claude style each video (one short extra reply)")
        self.assembly_video_claude.setChecked(bool(cfg.get("assembly_video_claude", True)))
        self.assembly_video_claude.setToolTip(
            "Claude picks the title, tagline, a setting that suits the "
            "product, captions and what spins or glows. Off: chosen from "
            "the product's name, no extra reply. Used only when the agent "
            "engine is Claude Code.")
        self.assembly_video.toggled.connect(self.assembly_video_claude.setEnabled)
        self.assembly_video_claude.setEnabled(self.assembly_video.isChecked())
        pform.addRow("", self.assembly_video_claude)
        # The AI engine page's rows, and only those (_hide_row,
        # _on_engine_changed and _sync_model_box use it).
        self._form = form
        if not self._dev:
            # R24: fields that only the dev engines use are not shown at all
            # (a key field that does nothing invites a pasted secret).
            for w in (self.backend, self.provider, self.key, self.model):
                self._hide_row(w)

        # Chat folders persist; the user can delete old ones here (R02).
        wrow = QtWidgets.QHBoxLayout()
        wrow.setContentsMargins(0, 0, 0, 0)
        self.ws_info = QtWidgets.QLabel("")
        self.ws_info.setWordWrap(True)
        self.ws_btn = QtWidgets.QPushButton("Delete old chat folders")
        self.ws_btn.clicked.connect(self._on_clear_ws)
        self.ws_confirm = QtWidgets.QPushButton("")
        self.ws_confirm.hide()
        self.ws_confirm.clicked.connect(self._on_clear_ws_confirmed)
        wrow.addWidget(self.ws_btn)
        wrow.addWidget(self.ws_confirm)
        wrow.addStretch(1)
        ww = QtWidgets.QWidget()
        ww.setLayout(wrow)
        pform.addRow("Chat data", ww)
        pform.addRow("", self.ws_info)

        # R500: Theme and navigation style (shell's panel): the APP's look.
        alay = QtWidgets.QVBoxLayout(self._page_bodies[PAGE_APPEARANCE])
        alay.setContentsMargins(0, 0, 0, 0)
        self.appearance = None
        try:
            from . import shell as _shell
            self.appearance = _shell.appearance_panel(self)
            alay.addWidget(self.appearance)
        except Exception as exc:                      # noqa: BLE001
            _log("appearance panel not embedded: %r" % (exc,))
            missing = QtWidgets.QLabel(
                "The theme can be changed once the app has fully started.")
            missing.setWordWrap(True)
            missing.setProperty("textRole", "secondary")
            alay.addWidget(missing)
        alay.addStretch(1)

        # The look of the DESIGNS the agent makes (STYLE fills the slot).
        dlay = QtWidgets.QVBoxLayout(self._page_bodies[PAGE_DESIGNS])
        dlay.setContentsMargins(0, 0, 0, 0)
        dlay.setSpacing(12)
        dnote = QtWidgets.QLabel(
            "The style the agent uses when you do not pick one for a "
            "project.")
        dnote.setWordWrap(True)
        dnote.setProperty("textRole", "secondary")
        dlay.addWidget(dnote)
        dlay.addWidget(self._slots["settings.style"])
        dlay.addStretch(1)

        # About: the version, the credits, the update check (PACKAGING).
        blay = QtWidgets.QVBoxLayout(self._page_bodies[PAGE_ABOUT])
        blay.setContentsMargins(0, 0, 0, 0)
        blay.setSpacing(12)
        ver = _app_version()
        self.version_line = QtWidgets.QLabel(
            "%s %s" % (_product(), ver) if ver else _product())
        self.version_line.setObjectName("SettingsVersion")
        self.version_line.setProperty("textRole", "secondary")
        self.version_line.setTextInteractionFlags(
            QtCore.Qt.TextSelectableByMouse)
        blay.addWidget(self.version_line)
        self.credits_btn = _small_button(
            "Credits and open-source licences\u2026",
            "Show the credits and the open-source licences")
        self.credits_btn.clicked.connect(self._on_credits)
        blay.addWidget(self.credits_btn, 0, QtCore.Qt.AlignLeft)
        blay.addWidget(self._slots["settings.updates"])
        blay.addStretch(1)

        self.status = QtWidgets.QLabel("")
        self.status.setObjectName("SettingsStatus")
        self.status.setProperty("state", "idle")
        self.status.setWordWrap(True)
        # The install command shows here: it must be copyable.
        self.status.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        root.addWidget(self.status)

        btns = QtWidgets.QDialogButtonBox()
        self.test_btn = btns.addButton("Test connection",
                                       QtWidgets.QDialogButtonBox.ActionRole)
        btns.addButton(QtWidgets.QDialogButtonBox.Save)
        btns.addButton(QtWidgets.QDialogButtonBox.Cancel)
        self.test_btn.clicked.connect(self._on_test)
        btns.accepted.connect(self._on_save)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)
        self.buttons = btns

        # Long choices ("Mode default (quality: xhigh, fast: ...)") do not
        # set the page's width; their lists still show the whole text. (Before the sheet: its
        # style change makes the boxes measure themselves again.)
        for box in (self.engine, self.agent_model, self.agent_quality,
                    self.agent_effort, self.provider):
            box.setSizeAdjustPolicy(
                QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(16)
            box.view().setMinimumWidth(box.view().sizeHintForColumn(0) + 24)
        try:
            self.setStyleSheet(_sheet())
        except Exception as exc:                      # noqa: BLE001
            _log("settings style: %r" % (exc,))
        self._styled = True
        # The theme can change while Settings is open (its own Appearance
        # page switches it): the sheet above holds the colours of the mode
        # it was made in, so it is made again then (restyle, changeEvent).
        theme = getattr(self.appearance, "theme", None)
        sig = getattr(theme, "changed", None)
        if sig is not None:
            try:
                sig.connect(lambda _i: self.restyle())
            except Exception as exc:                  # noqa: BLE001
                _log("settings theme watch: %r" % (exc,))
        self._on_provider_changed()
        self._on_engine_changed()
        # What the engine fields showed when the dialog opened: Save writes
        # only what was changed HERE, so a choice made meanwhile in the setup
        # window (its engine step, "Choose the program") is not undone.
        self._shown = self._owned_values()
        self._watch_setup()
        self._fill_slots()
        self.select_page(page)
        try:
            from . import style as _style
            _style.fit_to_screen(self, 720, 560)
        except Exception as exc:                      # noqa: BLE001
            _log("settings size: %r" % (exc,))

    # ------------------------------------------------------------ theme
    def restyle(self):
        """Fill the dialog's sheet again for the mode now painted, and
        restyle the slot rows in it. Without this, a switch from dark to
        light on the Appearance page left the note and the page list in
        the dark theme's near-white text on the light background (1:1)."""
        if getattr(self, "_restyling", False):
            return
        self._restyling = True
        try:
            sheet = _sheet()
            if sheet != self.styleSheet():
                self.setStyleSheet(sheet)
            try:
                from . import ui_slots
                for slot, c in getattr(self, "_slots", {}).items():
                    for w in ui_slots.widgets(slot):
                        fn = getattr(w, "restyle", None)
                        if callable(fn) and c.isAncestorOf(w):
                            fn()
            except Exception as exc:                  # noqa: BLE001
                _log("settings slot restyle: %r" % (exc,))
        except Exception as exc:                      # noqa: BLE001
            _log("settings restyle: %r" % (exc,))
        finally:
            self._restyling = False

    def changeEvent(self, ev):                        # noqa: N802
        super().changeEvent(ev)
        # FreeCAD's sheet reload (StyleChange) or our palette (PaletteChange)
        # after a theme switch made anywhere while this dialog is open.
        if getattr(self, "_styled", False) and ev.type() in (
                QtCore.QEvent.StyleChange, QtCore.QEvent.PaletteChange):
            self.restyle()

    # ------------------------------------------------------------ pages
    def _fill_slots(self):
        """INT-C1: each reserved row is filled by whoever registered it.
        The Design style page is listed only while its slot shows."""
        try:
            from . import ui_slots
        except Exception as exc:                      # noqa: BLE001
            _log("slots: %r" % (exc,))
            ui_slots = None
        for slot, c in self._slots.items():
            if ui_slots is not None:
                ui_slots.fill(slot, c)
        self._watch_designs = _VisibilityWatch(self._sync_nav, self)
        self._slots["settings.style"].installEventFilter(self._watch_designs)
        self._sync_nav()

    def _sync_nav(self):
        item = self.nav.item(PAGE_DESIGNS)
        hide = self._slots["settings.style"].isHidden()
        if item is not None and item.isHidden() != hide:
            item.setHidden(hide)
            if hide and self.nav.currentRow() == PAGE_DESIGNS:
                self.nav.setCurrentRow(PAGE_ENGINE)

    def page_index(self, page):
        """The page index `page` names: an index (0-4), a page objectName
        ("SettingsPageEngine" ...) or a slot name ("settings.style" ...:
        the page that holds that slot's row). None for an unknown value or
        a page that is not listed now."""
        idx = None
        if isinstance(page, bool):
            idx = None
        elif isinstance(page, int):
            idx = page if 0 <= page < len(PAGES) else None
        elif isinstance(page, str):
            names = [n for _t, n in PAGES]
            if page in names:
                idx = names.index(page)
            elif page in SLOTS:
                idx = SLOTS[page][1]
        if idx is None:
            return None
        item = self.nav.item(idx)
        if item is None or item.isHidden():
            return None
        return idx

    def select_page(self, page=None):
        """Show the page `page` names (see page_index); an unknown or
        absent value shows the page used last in this session."""
        idx = self.page_index(page) if page is not None else None
        if idx is None:
            idx = self.page_index(_LAST_PAGE)
        if idx is None:
            idx = PAGE_ENGINE
        self.nav.setCurrentRow(idx)
        self.pages.setCurrentIndex(idx)
        return idx

    def _on_page(self, row):
        global _LAST_PAGE
        if 0 <= row < self.pages.count():
            self.pages.setCurrentIndex(row)
            _LAST_PAGE = row

    def _on_credits(self):
        try:
            from . import shell as _shell
            _shell._open_credits()
        except Exception as exc:                      # noqa: BLE001
            _log("credits: %r" % (exc,))

    @staticmethod
    def _projects_dir():
        try:
            from . import projects_store
            return projects_store.projects_dir()
        except Exception as exc:                      # noqa: BLE001
            _log("projects folder: %r" % (exc,))
            return ""

    def _on_choose_projects(self):
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Choose the projects folder",
            self.projects_folder.text() or os.path.expanduser("~"))
        if path:
            self.projects_folder.setText(path)

    def _on_budget_default(self):
        """R500: show the mode's default budget; Save forgets the user's."""
        self._budget_reset = True
        self._budget_user = False
        val = mode_default_budget(self.agent_quality.currentData() or QUALITY)
        self.agent_budget.setValue(val)
        self._budget_shown = round(float(self.agent_budget.value()), 2)

    def _on_mode_changed(self, *_):
        """R500: an untouched budget shows the new mode's default."""
        if self._budget_user:
            return
        if round(float(self.agent_budget.value()), 2) != self._budget_shown:
            return                      # changed in this dialog: theirs
        val = mode_default_budget(self.agent_quality.currentData() or QUALITY)
        self.agent_budget.setValue(val)
        self._budget_shown = round(float(self.agent_budget.value()), 2)

    def _hide_row(self, widget):
        try:
            self._form.setRowVisible(widget, False)
        except AttributeError:          # Qt < 6.4
            widget.hide()
            lbl = self._form.labelForField(widget)
            if lbl is not None:
                lbl.hide()

    def _on_provider_changed(self, *_):
        self.key.setPlaceholderText(
            KEY_PLACEHOLDERS.get(self.provider.currentData(), "API key"))

    def _on_browse(self, eid="claude"):
        names = {"claude": "claude", "codex": "codex",
                 "cursor": "cursor-agent"}
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Find the %s program" % names.get(eid, eid),
            os.path.expanduser("~"))
        if path:
            self._paths[eid].setText(path)
            self._on_engine_changed()

    def _claude_ready(self, eid="claude"):
        """(ok, text) for the path in the engine's field, without saving
        it (R870: any CLI engine)."""
        if eid == "claude":
            from . import claude_cli as mod
            finder = mod.find_claude
        else:
            mod = self._engine_mod.cli(eid)
            finder = mod.find
        typed = self._paths[eid].text().strip()
        exe = finder(explicit=typed)
        if typed and exe is None:
            return False, ("There is no program at that path. Leave it "
                           "empty to search the usual places.")
        if exe:
            return True, "%s: %s" % (mod.PRODUCT, exe)
        return False, ("%s was not found. Install it by running "
                       "this in a terminal:\n    %s\nthen run `%s`. "
                       "Instructions: %s. Or set its path above."
                       % (mod.PRODUCT, mod.INSTALL_COMMAND,
                          mod.LOGIN_COMMAND, mod.INSTALL_URL))

    def _sync_model_box(self, eid):
        """R870: show engine `eid`'s model choices and value; keep what the
        box held for the engine it showed before."""
        if self._model_eid in self._models:
            self._models[self._model_eid] = self._agent_model_value()
        if eid not in self._models or eid == self._model_eid:
            return
        self._model_eid = eid
        mod = self._engine_mod.cli(eid)
        choices = AGENT_MODELS if eid == "claude" else \
            [("", "%s default" % mod.PRODUCT)]
        self.agent_model.blockSignals(True)
        self.agent_model.clear()
        for mid, label in choices:
            self.agent_model.addItem(label, mid)
        cur = self._models[eid]
        midx = self.agent_model.findData(cur)
        if midx >= 0:
            self.agent_model.setCurrentIndex(midx)
        else:
            self.agent_model.setEditText(cur)
        self.agent_model.blockSignals(False)
        lbl = self._form.labelForField(self.agent_model)
        if lbl is not None:
            lbl.setText("%s model" % mod.PRODUCT.split()[0])

    def _on_engine_changed(self, *_):
        """Only show credential fields for engines that actually use them.

        A key field that does nothing is worse than an absent one: it invites
        the user to paste a secret that will never be read.
        """
        eid = self.engine.currentData()
        uses = self._engine_mod.uses_provider(eid)
        for w in (self.provider, self.key, self.model):
            w.setEnabled(uses)
        self.backend.setEnabled(eid == self._engine_mod.OPENCODE)
        self.test_btn.setEnabled(eid == self._engine_mod.OPENCODE)
        self.test_btn.setVisible(self._dev)
        is_cli = eid in self._engine_mod.CLI_ENGINES
        for key, row in self._path_rows.items():
            row.setEnabled(key == eid)
            try:
                self._form.setRowVisible(row, key == eid or (
                    not is_cli and key == "claude"))
            except AttributeError:          # Qt < 6.4
                pass
        mod = self._engine_mod.cli(eid) if is_cli else None
        self._sync_model_box(eid)
        self.agent_model.setEnabled(is_cli)
        self.agent_quality.setEnabled(is_cli)
        self.agent_effort.setEnabled(bool(mod and mod.HAS_EFFORT))
        self.agent_budget.setEnabled(bool(mod and mod.HAS_BUDGET))
        self.budget_default.setEnabled(bool(mod and mod.HAS_BUDGET))
        desc = next((d for i, t, d in self._engine_mod.ENGINES if i == eid), "")
        if is_cli:
            ok, text = self._claude_ready(eid)
            self.engine_note.setText(desc)
            self._set_status(text, ok)
            return
        ok, why = self._engine_mod.available(eid)
        self.engine_note.setText(desc if ok else "%s\n%s" % (desc, why))
        self._set_status("Ready." if ok else "Not available right now.", ok)

    def _set_status(self, text, ok=None):
        """The status line; its colour comes from the dialog's sheet
        (#SettingsStatus[state=...]), so it follows the theme."""
        state = {True: "ok", False: "fail"}.get(ok, "idle")
        self.status.setText(text)
        if self.status.property("state") != state:
            self.status.setProperty("state", state)
            st = self.status.style()
            st.unpolish(self.status)
            st.polish(self.status)

    def _on_test(self):
        base = self.backend.text().strip().rstrip("/")
        url = base + "/api/health"
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                ok = 200 <= resp.getcode() < 300
                self._set_status("The agent server answered." if ok else
                                 "The agent server answered with an error.",
                                 ok)
        except Exception as exc:                  # noqa: BLE001
            _log("health test failed: %r" % (exc,))
            self._set_status("Could not reach the agent server at %s."
                             % _hostport(base), False)

    # ------------------------------------------- keys other windows write
    def _owned_values(self):
        """The engine keys as the fields hold them now, in Save's form.
        Other windows write these keys too (the setup window's engine step
        and "Choose the program"), so Save compares against what the dialog
        showed (self._shown) and leaves an untouched key alone."""
        models = dict(self._models)
        if self._model_eid in models:
            models[self._model_eid] = self._agent_model_value()
        return {
            "engine": self.engine.currentData(),
            "claude_path": self.claude_path.text().strip(),
            "codex_path": self._paths["codex"].text().strip(),
            "cursor_path": self._paths["cursor"].text().strip(),
            "agent_model": models.get("claude", ""),
            "codex_model": models.get("codex", ""),
            "cursor_model": models.get("cursor", ""),
            "agent_effort": self.agent_effort.currentData() or "",
            "agent_quality": self.agent_quality.currentData() or QUALITY,
        }

    def _watch_setup(self):
        """The setup window can be opened from this dialog (Set up
        Prompt2Product). When it reports a change, the engine and program
        fields the user has not touched here show the stored values again."""
        try:
            from . import setup_ui
            setup_ui.EVENTS.changed.connect(self._reload_engine_fields)
            self._setup_events = setup_ui.EVENTS
        except Exception as exc:                      # noqa: BLE001
            _log("settings setup watch: %r" % (exc,))
            self._setup_events = None

    def _reload_engine_fields(self, *_):
        try:
            cfg = load()
            shown = getattr(self, "_shown", None) or {}
            now = self._owned_values()
            eng = self._engine_mod.current()
            if now.get("engine") == shown.get("engine") and eng != now.get("engine"):
                idx = self.engine.findData(eng)
                if idx >= 0:
                    self.engine.blockSignals(True)
                    self.engine.setCurrentIndex(idx)
                    self.engine.blockSignals(False)
                    shown["engine"] = eng
            for eid, key in (("claude", "claude_path"), ("codex", "codex_path"),
                             ("cursor", "cursor_path")):
                stored = (cfg.get(key) or "").strip()
                if now.get(key) == shown.get(key) and stored != now.get(key):
                    self._paths[eid].setText(stored)
                    shown[key] = stored
            self._on_engine_changed()
        except RuntimeError:                          # dialog already gone
            pass
        except Exception as exc:                      # noqa: BLE001
            _log("settings reload: %r" % (exc,))

    def done(self, r):                                # noqa: D401
        ev = getattr(self, "_setup_events", None)
        if ev is not None:
            try:
                ev.changed.disconnect(self._reload_engine_fields)
            except (RuntimeError, TypeError):
                pass
            self._setup_events = None
        super().done(r)

    def _agent_model_value(self):
        """The model alias: the chosen item's data, or typed text."""
        text = self.agent_model.currentText().strip()
        idx = self.agent_model.findText(text)
        if idx >= 0:
            return self.agent_model.itemData(idx) or ""
        return text

    def _on_clear_ws(self):
        old = old_workspaces(self._keep)
        if not old:
            self.ws_info.setText("No old chat folders to delete.")
            self.ws_confirm.hide()
            return
        total = sum(n for _p, n in old)
        self.ws_info.setText(
            "%d folder%s, %s, in %s. The chats open now and the chats of "
            "saved projects are kept."
            % (len(old), "" if len(old) == 1 else "s", _human(total),
               chat_workspace_root()))
        self.ws_confirm.setText("Delete %d folder%s"
                                % (len(old), "" if len(old) == 1 else "s"))
        self.ws_confirm.show()

    def _on_clear_ws_confirmed(self):
        removed, failed = clear_workspaces(self._keep)
        self.ws_confirm.hide()
        if failed:
            self.ws_info.setText("Deleted %d; %d could not be deleted."
                                 % (removed, failed))
        else:
            self.ws_info.setText("Deleted %d old chat folder%s."
                                 % (removed, "" if removed == 1 else "s"))

    def _on_save(self):
        eid = self.engine.currentData()
        if self._model_eid in self._models:
            self._models[self._model_eid] = self._agent_model_value()
        changes = {
            "backend_url": self.backend.text().strip(),
            "provider": self.provider.currentData(),
            "model": self.model.text().strip(),
            "engine": eid,
            "claude_path": self.claude_path.text().strip(),
            "codex_path": self._paths["codex"].text().strip(),
            "cursor_path": self._paths["cursor"].text().strip(),
            "show_cost": bool(self.show_cost.isChecked()),
            "assembly_video": bool(self.assembly_video.isChecked()),
            "assembly_video_claude": bool(self.assembly_video_claude.isChecked()),
            "agent_model": self._models.get("claude", ""),
            "codex_model": self._models.get("codex", ""),
            "cursor_model": self._models.get("cursor", ""),
            "agent_effort": self.agent_effort.currentData() or "",
            "agent_quality": self.agent_quality.currentData() or QUALITY,
        }
        budget = round(float(self.agent_budget.value()), 2)
        if budget != self._budget_shown:
            # R230: an explicit budget - it wins over the mode default.
            changes["agent_budget_usd"] = budget
            changes["agent_budget_user"] = True
        elif self._budget_reset:
            # R500: "Use mode default": no budget of the user's own.
            changes["agent_budget_usd"] = None
            changes["agent_budget_user"] = False
        if not self._dev:
            # Hidden fields keep their stored values.
            for k in ("backend_url", "provider", "model"):
                changes.pop(k)
        # Keys the user did not change here keep what is stored: the setup
        # window may have written them while this dialog was open (final
        # review: Save undid its engine and program choice).
        for k, v in (getattr(self, "_shown", None) or {}).items():
            if k in changes and changes[k] == v:
                changes.pop(k)
        key = self.key.text().strip()
        # A key is only sent to a backend that will store it. Claude Code has
        # its own auth and no endpoint to PUT a key to.
        if key and not self._engine_mod.uses_provider(eid):
            self._set_status("%s uses its own sign-in; the API key "
                             "was not used." % self._engine_mod.label(eid),
                             None)
            key = ""
        if key:
            ok, msg = set_api_key(self.backend.text().strip(),
                                  self.provider.currentData(),
                                  key)
            if not ok:
                self._set_status(msg, False)
                return
            self._set_status(msg, True)
        if key and eid == "api":
            changes["api_key_set"] = True
        cfg = load()                 # merge: keep keys this dialog not owns
        cfg.update(changes)
        try:
            save(cfg)
        except OSError as exc:
            _log("save failed: %r" % (exc,))
            self._set_status("Could not save settings. Check that %s is "
                             "writable." % CONFIG_DIR, False)
            return
        folder = self.projects_folder.text().strip()
        if folder and folder != self._projects_folder:
            try:
                from . import projects_store
                if not projects_store.set_projects_dir(folder):
                    raise OSError("not saved")
                self._projects_folder = folder
            except Exception as exc:                  # noqa: BLE001
                _log("projects folder not saved: %r" % (exc,))
                self._set_status("Settings saved, but the projects folder "
                                 "could not be changed.", False)
                return
        self._set_status("Saved", True)
        QtCore.QTimer.singleShot(500, self.accept)


def open_dialog(parent=None, keep_workspaces=(), page=None):
    """Show the dialog. True when the user saved (the caller re-probes).

    page: the page to open on: an index (0-4), a page objectName
    ("SettingsPageEngine" ...) or a slot name ("settings.style",
    "settings.updates" ...: the page that holds that row). Unknown values
    open the page used last (C7)."""
    dlg = SettingsDialog(parent, keep_workspaces=keep_workspaces, page=page)
    return bool(dlg.exec())      # QDialog.Accepted == 1
