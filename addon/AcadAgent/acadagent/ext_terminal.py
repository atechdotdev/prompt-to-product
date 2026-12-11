"""ext_terminal - open the person's own desktop terminal (R1462).

Moved out of panel._open_claude_terminal so the sign-in notice and the
setup steps open a terminal the same way.

    candidates(["claude", "auth", "login"])   # every installed terminal's argv
    open_external(["claude", "auth", "login"], env)   # True when one started

Linux: the first installed terminal that QProcess.startDetached accepts,
in the order of TERMINALS. macOS: Terminal.app through a .command file
(`open` needs no Automation permission; an AppleScript `do script` would
ask the person to let the app control Terminal).

Never a command with sudo or pkexec in it: the app does not run admin
commands, it only shows them (ValueError: a programming error).
"""
import os
import re
import shlex
import shutil
import sys

#: (program, how the command goes after it). "-e", "--", "start --": the
#: flag before the command's argv; "" = the argv right after the program;
#: "-x joined": xfce4-terminal, see candidates(). ptyxis and kgx: the
#: "--" form is from their documentation, NOT VERIFIED HERE.
TERMINALS = (
    ("x-terminal-emulator", ["-e"]),
    ("xdg-terminal-exec", []),
    ("gnome-terminal", ["--"]),
    ("ptyxis", ["--"]),
    ("kgx", ["--"]),
    ("konsole", ["-e"]),
    ("xfce4-terminal", None),
    ("kitty", []),
    ("alacritty", ["-e"]),
    ("wezterm", ["start", "--"]),
    ("foot", []),
    ("xterm", ["-e"]),
)

_ADMIN = re.compile(r"(?<![\w-])(sudo|pkexec)(?![\w-])")


def _check(cmd):
    for part in cmd or ():
        if _ADMIN.search("%s" % (part,)):
            raise ValueError("ext_terminal never runs an admin command: %r"
                             % (list(cmd),))


def candidates(cmd, which=shutil.which, platform=sys.platform):
    """The full argv for each installed terminal, in TERMINALS order.
    `cmd` None = just open a shell (the program alone). Empty on macOS
    (Terminal.app is opened another way) and on Windows."""
    if not platform.startswith("linux") and "bsd" not in platform:
        return []
    out = []
    for name, lead in TERMINALS:
        path = which(name)
        if not path:
            continue
        if cmd is None:
            out.append([path])
        elif lead is None:
            # xfce4-terminal: -x takes the rest of the line as the argv, but
            # older versions split only on spaces; -e takes one string and
            # splits it like a shell, so the joined, quoted line is safe.
            out.append([path, "-e", " ".join(shlex.quote(a) for a in cmd)])
        else:
            out.append([path] + list(lead) + list(cmd))
    return out


def _env_dict(env):
    """`env` (a dict, a QProcessEnvironment or None) as a dict. None = the
    environment for a child the person types into (terminal.clean_env)."""
    if env is None:
        try:
            from . import terminal
            return terminal.clean_env()
        except Exception:                               # noqa: BLE001
            return dict(os.environ)
    if isinstance(env, dict):
        return dict(env)
    try:
        return {k: env.value(k) for k in env.keys()}
    except Exception:                                   # noqa: BLE001
        return dict(os.environ)


def _start_detached(program, args, env, cwd):
    """QProcess.startDetached with this environment and folder. True when
    the program started."""
    from PySide6 import QtCore
    proc = QtCore.QProcess()
    proc.setProgram(program)
    proc.setArguments(list(args))
    penv = QtCore.QProcessEnvironment()
    for k, v in env.items():
        penv.insert(k, v)
    proc.setProcessEnvironment(penv)
    proc.setWorkingDirectory(cwd)
    ok = proc.startDetached()   # MEASURED PySide6 6.8.3: a bool
    if isinstance(ok, tuple):
        ok = ok[0]
    return bool(ok)


def _macos_command_file(cmd, cwd):
    """A self-deleting .command file that runs `cmd` (None: a login shell)
    in `cwd`. Its path, or None."""
    import tempfile
    try:
        fd, path = tempfile.mkstemp(prefix="atech-terminal-", suffix=".command")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            line = ("exec %s" % " ".join(shlex.quote(a) for a in cmd)
                    if cmd else 'exec "${SHELL:-/bin/zsh}" -l')
            fh.write("#!/bin/sh\nrm -f %s\ncd %s 2>/dev/null\n%s\n"
                     % (shlex.quote(path), shlex.quote(cwd), line))
        os.chmod(path, 0o700)
    except OSError:
        return None
    return path


def open_external(cmd=None, env=None, cwd=None):
    """Open the desktop terminal running `cmd` (a list; None = a shell).
    True when a terminal started. `env`: the child's environment (dict or
    QProcessEnvironment; None = terminal.clean_env()). `cwd`: its folder
    (default the home folder). Raises ValueError for a sudo / pkexec
    command."""
    _check(cmd)
    cmd = None if cmd is None else [str(a) for a in cmd]
    cwd = cwd or os.path.expanduser("~")
    envd = _env_dict(env)
    if sys.platform == "darwin":
        path = _macos_command_file(cmd, cwd)
        if not path:
            return False
        return _start_detached("/usr/bin/open", ["-a", "Terminal", path],
                               envd, cwd)
    # Looked up now, not at import (a test may patch them).
    for argv in candidates(cmd, which=shutil.which, platform=sys.platform):
        try:
            if _start_detached(argv[0], argv[1:], envd, cwd):
                return True
        except Exception:                               # noqa: BLE001
            continue
    return False
