"""Shared fixtures for the setup tests (R1460-R1463, and PKG-5's setup window).

_SetupIsolated: HOME, PATH, settings and the CLI install lists point at a
temp tree, on the REAL acadagent modules (like test_claude_cli._Isolated,
which works on a stubbed copy), so neither the developer's own claude nor
/usr/local/bin/claude can answer, and nothing is written outside the tree.

FAKE_CLAUDE: a stand-in `claude` (a small Python script). Environment:
    FAKE_CLAUDE_VERSION            what --version prints
    FAKE_CLAUDE_AUTH / _EXIT       what `auth status` prints / exits with
                                   (when $HOME/.fake-claude-signed-in exists
                                   it answers loggedIn true instead)
    FAKE_CLAUDE_AUTH_HELP / _EXIT  what `auth --help` prints / exits with
    FAKE_CLAUDE_CALLS              a file; every call appends its argv (JSON)
`auth login` prints the measured sign-in shape (SPEC-packaging 7.9, M4),
reads one line, writes $HOME/.fake-claude-signed-in and exits 0.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.environ.get("ATECH_ADDON_DIR") or os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

#: MEASURED 2026-11-29: `claude auth --help` of claude 2.1.332.
AUTH_HELP_2_1_332 = """Usage: claude auth [options] [command]

Manage authentication

Options:
  -h, --help        Display help for command

Commands:
  help [command]    display help for command
  login [options]   Sign in to your Anthropic account
  logout [options]  Log out from your Anthropic account
  status [options]  Show authentication status
"""

#: The sign-in output after strip_ansi (MEASURED by the investigation, M4).
LOGIN_LINES = ("Opening browser to sign in…\n"
               "If the browser didn't open, visit:\n"
               "https://claude.ai/oauth/authorize?code=true&client_id=TEST\n"
               "Paste code here if prompted > ")

FAKE_CLAUDE = r'''#!%(py)s
import json, os, sys
calls = os.environ.get("FAKE_CLAUDE_CALLS")
if calls:
    with open(calls, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(sys.argv[1:]) + "\n")
args = sys.argv[1:]
home = os.environ.get("HOME") or "/nonexistent"
flag = os.path.join(home, ".fake-claude-signed-in")
if args[:1] == ["--version"]:
    sys.stdout.write(os.environ.get("FAKE_CLAUDE_VERSION", "2.1.332 (Claude Code)") + "\n")
    sys.exit(0)
if args[:2] == ["auth", "status"]:
    if os.path.exists(flag):
        sys.stdout.write(json.dumps({"loggedIn": True, "authMethod": "claude.ai"}))
        sys.exit(0)
    sys.stdout.write(os.environ.get("FAKE_CLAUDE_AUTH", '{"loggedIn": false, "authMethod": "none"}'))
    sys.exit(int(os.environ.get("FAKE_CLAUDE_AUTH_EXIT", "1")))
if args[:2] == ["auth", "--help"]:
    sys.stdout.write(os.environ.get("FAKE_CLAUDE_AUTH_HELP", ""))
    sys.exit(int(os.environ.get("FAKE_CLAUDE_AUTH_HELP_EXIT", "0")))
if args[:2] == ["auth", "login"]:
    sys.stdout.write(%(login)r)
    sys.stdout.flush()
    sys.stdin.readline()
    open(flag, "w").close()
    sys.stdout.write("\nLogin successful.\n")
    sys.exit(0)
if args[:1] == ["--help"]:
    sys.stdout.write("Usage: claude [options]\n")
    sys.exit(0)
sys.exit(0)
'''

#: A stand-in `bwrap` that fails like a kernel without user namespaces.
FAKE_BWRAP_BLOCKED = """#!/bin/sh
echo 'bwrap: setting up uid map: Permission denied' >&2
exit 1
"""


class Env(object):
    """Set environment variables for one test and restore them."""

    def __init__(self):
        self._saved = {}

    def set(self, key, value):
        if key not in self._saved:
            self._saved[key] = os.environ.get(key)
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    def restore(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._saved = {}


def write_exe(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, 0o755)
    return path


class _SetupIsolated(unittest.TestCase):
    """A temp HOME and PATH, and the REAL claude_cli / codex_cli /
    cursor_cli / sdk_tools / settings modules pointed at it."""

    #: The name of the HOME folder (test 8 uses a marker name).
    HOME_NAME = "home"

    def setUp(self):
        from acadagent import (claude_cli, codex_cli, cursor_cli, sdk_tools,
                               settings, agent_cli)
        self.claude_cli, self.codex_cli, self.cursor_cli = (
            claude_cli, codex_cli, cursor_cli)
        self.sdk_tools, self.settings, self.agent_cli = (
            sdk_tools, settings, agent_cli)
        self.tmp = tempfile.mkdtemp(prefix="setup-check-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, self.HOME_NAME)
        os.makedirs(self.home)
        self.bin = os.path.join(self.tmp, "bin")       # first on PATH
        os.makedirs(self.bin)
        self.calls = os.path.join(self.tmp, "calls.jsonl")
        self.env = Env()
        self.env.set("HOME", self.home)
        self.env.set("PATH", self.bin)
        self.env.set("SHELL", "/bin/false")   # the login-shell probe finds nothing
        self.env.set("XDG_DATA_HOME", None)
        self.env.set("APPIMAGE", None)
        self.env.set("APPDIR", None)
        self.env.set("ATECH_SANDBOX_ISOLATION", None)
        self.env.set("ATECH_OS_RELEASE", None)
        self.env.set("CODEX_API_KEY", None)
        self.env.set("OPENAI_API_KEY", None)
        self.env.set("CURSOR_API_KEY", None)
        self.env.set("FAKE_CLAUDE_CALLS", self.calls)
        for k in ("FAKE_CLAUDE_VERSION", "FAKE_CLAUDE_AUTH",
                  "FAKE_CLAUDE_AUTH_EXIT", "FAKE_CLAUDE_AUTH_HELP",
                  "FAKE_CLAUDE_AUTH_HELP_EXIT"):
            self.env.set(k, None)
        cli = claude_cli
        self._saved = {
            (cli, "DEFAULT_BIN"): cli.DEFAULT_BIN,
            (cli, "KNOWN_LOCATIONS"): cli.KNOWN_LOCATIONS,
            (cli, "NVM_GLOB"): cli.NVM_GLOB,
            (cli, "_SHELL_FOUND"): cli._SHELL_FOUND,
            (codex_cli.LOCATOR, "known"): codex_cli.LOCATOR.known,
            (codex_cli.LOCATOR, "_shell_found"): codex_cli.LOCATOR._shell_found,
            (cursor_cli.LOCATOR, "known"): cursor_cli.LOCATOR.known,
            (cursor_cli.LOCATOR, "_shell_found"): cursor_cli.LOCATOR._shell_found,
            (sdk_tools, "KNOWN"): sdk_tools.KNOWN,
            (settings, "CONFIG_PATH"): settings.CONFIG_PATH,
            (settings, "CONFIG_DIR"): settings.CONFIG_DIR,
        }
        self._caches = (dict(cli._VERSIONS), dict(cli._LOGIN),
                        dict(agent_cli._VERSIONS), list(sdk_tools._LOC))
        home_only = lambda seq: tuple(p for p in seq if p.startswith("~/"))
        cli.DEFAULT_BIN = os.path.join(self.home, ".local", "bin", "claude")
        cli.KNOWN_LOCATIONS = home_only(cli.KNOWN_LOCATIONS)
        cli._SHELL_FOUND = ""
        cli._VERSIONS.clear()
        cli._LOGIN.clear()
        agent_cli._VERSIONS.clear()
        for loc in (codex_cli.LOCATOR, cursor_cli.LOCATOR):
            loc.known = home_only(loc.known)
            loc._shell_found = ""
        sdk_tools.KNOWN = home_only(sdk_tools.KNOWN)
        del sdk_tools._LOC[:]        # rebuilt from KNOWN on first use
        settings.CONFIG_DIR = os.path.join(self.tmp, "config")
        settings.CONFIG_PATH = os.path.join(settings.CONFIG_DIR, "settings.json")

    def tearDown(self):
        for (obj, attr), val in self._saved.items():
            setattr(obj, attr, val)
        v, lg, av, loc = self._caches
        self.claude_cli._VERSIONS.clear()
        self.claude_cli._VERSIONS.update(v)
        self.claude_cli._LOGIN.clear()
        self.claude_cli._LOGIN.update(lg)
        self.agent_cli._VERSIONS.clear()
        self.agent_cli._VERSIONS.update(av)
        self.sdk_tools._LOC[:] = loc
        self.env.restore()

    # -------------------------------------------------------- helpers
    def fake_claude(self, rel=".local/bin/claude"):
        """The fake claude at HOME/<rel>; its path."""
        return write_exe(os.path.join(self.home, rel),
                         FAKE_CLAUDE % {"py": sys.executable,
                                        "login": LOGIN_LINES})

    def fake_bin(self, name, text):
        """A program `name` in the PATH folder."""
        return write_exe(os.path.join(self.bin, name), text)

    def configure(self, **cfg):
        os.makedirs(self.settings.CONFIG_DIR, exist_ok=True)
        with open(self.settings.CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh)

    def calls_made(self):
        """The argv lists the fake claude was called with, in order."""
        try:
            with open(self.calls, encoding="utf-8") as fh:
                return [json.loads(line) for line in fh if line.strip()]
        except OSError:
            return []
