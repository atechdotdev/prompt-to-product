"""sandbox - build model.py in a child freecadcmd, never on the GUI thread.

WHY
    runner.apply_code exec()s agent-written code inside Studio: on the main
    thread, with the user's files, network and FreeCAD's GUI in reach, and no
    timeout. A `while True:` or a runaway fillet freezes the app; a prompt
    injection runs as the user. (Release PRD R12.)

WHAT THIS DOES
    run(workspace) starts  <freecadcmd> agent_kit/check.py  as a child
    process that:
      - builds model.py in a FRESH document (the same names it gets in
        Studio: doc, App, FreeCAD) - check.py is the one child-side runner,
        shared with the agent's own self-check (PRD S09);
      - has a scratch HOME (a fresh temp dir), and - where the kernel allows -
        no network and no view of the user's home: `bwrap` (read-only root,
        tmpfs over $HOME, /tmp and /run, only the workspace writable), on
        macOS `sandbox-exec` with SEATBELT_PROFILE (no network, no file
        contents under the home folders, /Volumes or the temp folders, writes
        only to the workspace and the scratch HOME), else `unshare -rn` (no
        network, scratch HOME), else neither (reported as isolation="none",
        never silently; isolation_caveat() is the sentence Studio tells the
        user once - PRD R115);
      - is killed, with its whole process group, after `timeout` seconds;
      - writes one <Name>.brep per end result plus result.json into
        <workspace>/.atech_sandbox/ (a sub-folder: build.snapshot only scans
        the top level, so these never look like agent output).
    import_result(doc, result) then adds those BREPs to a document - the only
    step that touches FreeCAD's document, and the only one for the main thread.

    Job(...).start() / .poll() is the non-blocking form for the GUI (drive it
    from a QTimer); run() is start + wait.

    context=<json path> seeds the child's fresh document with the user's
    objects (exported as BREPs by build.py), so a script that builds around
    them sees what it would see in Studio.

    wrapper_script(ws) is the text of the agent's ./check: the same child,
    under the same isolation, printing check.py's report (PRD S09) - and,
    given context=, the same user objects Studio's build sees (R128).

    font_path() is the one TrueType font a model.py can read inside the
    sandbox (R140): the host's DejaVuSans (a path that survives a relaunch),
    else the FreeCAD tree's own copy; its folder is bound read-only and the
    prompt names it.

WHAT IS LOST vs the in-process path
    Headless there is no ViewObject: check.py records direct
    `X.ViewObject.attr = v` assignments and build.py applies them, but any
    other GUI use is skipped. Parametric features arrive as plain
    Part::Feature solids (the script, not the feature tree, is the source of
    truth). Atech modules are seated in the child with the library and
    reported as data (module, ports, board placement); Studio seats the same
    ones in the document (PRD R92) - no script needs the live document for
    that any more. Scripts that genuinely need the GUI use the in-process
    path: the IN_PROCESS_SETTING user parameter (build.build_mode says which
    and why).

This module imports nothing from FreeCAD at module level: the parent side runs
under system Python (the eval harness) or inside Studio alike.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
KIT_DIR = os.path.join(HERE, "agent_kit")
CHECK = os.path.join(KIT_DIR, "check.py")
OUT_SUBDIR = ".atech_sandbox"
DEFAULT_TIMEOUT = 60.0          # fast mode (R230)
#: R230: quality mode's build and ./check timeout. A detailed product
#: (fillets on every visible edge, grilles, wheels with treads) is far
#: heavier than a 30-line draft; r1 #16/#17 proposed 180 s.
QUALITY_TIMEOUT = 180.0
#: R1330 (docs/BUSY_COMPUTER.md): the agent's command line gives one shell
#: command at most 600 s, so ./check answers within CHECK_PATIENCE_S of
#: being asked (the lock wait included): CHECK UNFINISHED and exit code
#: CHECK_UNFINISHED_EXIT when the computer is too busy to finish by then.
#: The hard stop, for a check that cannot even say that (a long OCCT call
#: holding the GIL), is CHECK_HARD_AFTER_S later.
CHECK_PATIENCE_S = 540
CHECK_HARD_AFTER_S = 45
CHECK_UNFINISHED_EXIT = 4


def default_timeout():
    """R230: the build / ./check timeout of the agent mode (settings
    "agent_quality", $ATECH_PROMPT_MODE): QUALITY_TIMEOUT in quality mode,
    DEFAULT_TIMEOUT in fast mode. The prompt states the same number
    (build.system_prompt)."""
    try:
        from . import build
        quality = build.quality_mode()
    except Exception:                                  # noqa: BLE001
        quality = (os.environ.get("ATECH_PROMPT_MODE") or "").strip().lower() \
            != "fast"
    return QUALITY_TIMEOUT if quality else DEFAULT_TIMEOUT
MARK = "ATECH_CHECK="
# User parameter (BaseApp/Preferences/Mod/AcadAgent) that keeps the old
# in-process exec for GUI-only scripts. Read by the caller, not here.
IN_PROCESS_SETTING = "BuildInProcess"
# Files Studio writes into the workspace for the agent (build.prepare_
# workspace). Bound read-only into the child under bwrap.
# R250: the helper files atech_cad re-exports (build.KIT_MODULES) and the
# review sheet's code are kit files too - a model.py must not rewrite them.
PROTECTED = ("check", "atech_cad.py", "atech_form.py", "atech_detail.py",
             ".atech_stage.json",                      # R1721: the design stage
             "fit_user.json",                          # R1240: print results
             "review.py", "TRAPS.md", "examples",
             # R1401: build.KIT_READABLE, and the style the build is graded
             # against (a missing file is skipped)
             "atech_style.py", "atech_look.py", "atech_fea.py", "atech_mesh.py",
             "atech_hw.py",                            # R1737: the hardware calls
             "style.json")
# R140: fonts for Part.makeWireString. The usual host locations first (a
# stable path - model.py keeps it), then the bundled tree's own copy under
# _fc_root, which every mode can read (bwrap binds it). MEASURED 2026-09-25 inside the bwrap argv
# below: the tree's usr/fonts holds 31 TTFs (DejaVuSans.ttf among them) and
# /usr/share/fonts 2090 - fonts were visible all along; the agent (whose
# shell allows only ./check) never had a path to one (D56).
FONT_NAME = "DejaVuSans.ttf"
HOST_FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/TTF/DejaVuSans.ttf")
# Modes that hide the user's files from the child (RequireBwrap accepts
# these; isolation_caveat() is silent for them).
FULL_ISOLATION = ("bwrap", "seatbelt")
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
# macOS (Seatbelt). In SBPL the LAST matching rule wins, so each deny is
# followed by the narrower allows. MEASURED 2026-10-17 on macOS 26.6 with the
# FreeCAD 1.1.3 arm64 bundle:
#   - denying file-read* (metadata included) under the home folder makes
#     freecadcmd fail to initialise ("Unknown runtime error"), because it
#     stats the account's home; file-read-data hides every file's contents
#     and every folder's listing, which is what matters;
#   - FreeCAD on macOS takes its user folders from the account, not $HOME,
#     so the child also gets FREECAD_USER_HOME=<scratch> (Job/wrapper env);
#   - with this profile a model.py could not list ~/Documents, /Volumes,
#     /private/tmp or the temp folders, could not write outside the
#     workspace, could not rewrite ./check, and could not connect out, while
#     Part.makeBox built and measured normally.
# Parameters: HOME0..n (homes to hide), FC (the FreeCAD tree), WS (the
# workspace), SCRATCH (the scratch HOME), RO0..n (extra read-only folders),
# P0..n (protected workspace files).
_SEATBELT_HEAD = """(version 1)
(allow default)
(deny network*)
(deny file-read-data %(hidden)s (subpath "/Volumes") (subpath "/private/tmp")
    (subpath "/private/var/folders"))
(allow file-read-data (subpath (param "FC")) (subpath (param "WS"))
    (subpath (param "SCRATCH"))%(ro)s)
(deny file-write*)
(allow file-write* (literal "/dev/null") (literal "/dev/zero")
    (literal "/dev/dtracehelper") (subpath "/dev/fd")
    (subpath (param "WS")) (subpath (param "SCRATCH")))
"""


# ------------------------------------------------------------- freecadcmd
#: R1467: the names freecadcmd has. Windows' FreeCAD ships FreeCADCmd.exe.
FREECADCMD_NAMES_POSIX = ("freecadcmd",)
FREECADCMD_NAMES_WINDOWS = ("FreeCADCmd.exe", "freecadcmd.exe", "FreeCADCmd")


def freecadcmd_names():
    """The file names find_freecadcmd tries, for this system."""
    if sys.platform == "win32":
        return FREECADCMD_NAMES_WINDOWS
    return FREECADCMD_NAMES_POSIX


def find_freecadcmd():
    """The bundled freecadcmd: $ATECH_FREECADCMD, then next to the running
    FreeCAD, then the repo's dist build, then PATH. None if none exists.
    On Windows the names are FreeCADCmd.exe and its spellings (R1467)."""
    names = freecadcmd_names()
    cands = [os.environ.get("ATECH_FREECADCMD")]
    try:
        import FreeCAD
        home_bin = os.path.join(FreeCAD.getHomePath(), "bin")
        cands.extend(os.path.join(home_bin, n) for n in names)
    except Exception:                                   # noqa: BLE001
        pass
    exe_dir = os.path.dirname(os.path.realpath(sys.executable or ""))
    cands.extend(os.path.join(exe_dir, n) for n in names)
    if sys.platform != "win32":
        repo = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
        cands.append(os.path.join(repo, "dist", "build", "squashfs-root", "usr",
                                  "bin", "freecadcmd"))
    cands.extend(shutil.which(n) for n in names)
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.realpath(c)
    return None


# -------------------------------------------------------------- isolation
_ISOLATION = None


def _works(argv):
    try:
        return subprocess.run(argv, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


#: The command isolation() and probe_bwrap() run to see whether bubblewrap
#: works here (a user namespace, /proc, no network).
BWRAP_PROBE = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
               "--unshare-net", "--die-with-parent", "true"]


def isolation():
    """'bwrap', 'seatbelt', 'unshare' or 'none' - probed once, by actually
    running it."""
    global _ISOLATION
    if _ISOLATION is None:
        mode = os.environ.get("ATECH_SANDBOX_ISOLATION")
        if mode in ("bwrap", "seatbelt", "unshare", "none"):
            _ISOLATION = mode
        elif sys.platform == "darwin":
            _ISOLATION = "seatbelt" if (os.access(SANDBOX_EXEC, os.X_OK) and _works(
                [SANDBOX_EXEC, "-p", "(version 1)(allow default)(deny network*)",
                 "/usr/bin/true"])) else "none"
        elif shutil.which("bwrap") and _works(BWRAP_PROBE):
            _ISOLATION = "bwrap"
        elif shutil.which("unshare") and _works(["unshare", "-rn", "true"]):
            _ISOLATION = "unshare"
        else:
            _ISOLATION = "none"
    return _ISOLATION


def probe_bwrap(timeout=10):
    """(works, stderr text) from running BWRAP_PROBE now. Not cached (the
    setup check asks again after the person installed bubblewrap).
    (False, "") when bwrap is not on PATH. Starts a process: call from a
    worker."""
    if not shutil.which("bwrap"):
        return False, ""
    try:
        out = subprocess.run(BWRAP_PROBE, stdout=subprocess.DEVNULL,
                             stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                             timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "bwrap did not answer within %d seconds" % timeout
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "%s" % (exc,)
    err = (out.stderr or b"").decode("utf-8", "replace").strip()
    return out.returncode == 0, err


def reset_isolation():
    """Forget the cached isolation() answer (setup found bubblewrap working
    after the app started); the next isolation() call probes again."""
    global _ISOLATION
    _ISOLATION = None


def _bwrap_install_hint():
    """" To install it: <command>." for this distribution, or "" when the
    command is not known (an unknown distribution, or no os-release) or
    bwrap is already installed (then the system blocks it, for example
    Ubuntu 24.04's user-namespace rule, and installing it changes nothing)."""
    if shutil.which("bwrap"):
        return ""
    try:
        from . import distro
        cmd = distro.install_command("bubblewrap")
    except Exception:                                   # noqa: BLE001
        cmd = ""
    return (" To install it: %s." % cmd) if cmd else ""


def isolation_caveat(mode=None):
    """None when builds hide the user's home (bwrap); otherwise one plain
    sentence for the USER saying what the build can still reach (R115:
    without bwrap the scratch HOME hides nothing from an absolute path)."""
    mode = mode or isolation()
    if mode in FULL_ISOLATION:
        return None
    if mode == "none" and sys.platform == "darwin":
        return ("Designs are built without isolation here (the macOS sandbox, "
                "sandbox-exec, did not work): the design script can read your "
                "files and use the network.")
    if mode == "unshare":
        return ("Designs are built without bubblewrap (bwrap) here: the design "
                "script has no network and a scratch home folder, but it can "
                "still read your files by their full path. Install bubblewrap "
                "to hide them." + _bwrap_install_hint())
    return ("Designs are built without isolation here (neither bubblewrap nor "
            "unshare works): the design script can read your files and use the "
            "network. Install bubblewrap to isolate it." + _bwrap_install_hint())


def _homes():
    """Every home folder the child must not see: $HOME AND the account's
    home from the password database - Studio started with another HOME
    (a test rig, a wrapper script) must not expose the real one."""
    out = [os.path.realpath(os.path.expanduser("~")), "/root"]
    try:
        import pwd
        out.append(os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir))
    except (ImportError, KeyError, OSError):
        pass
    return sorted({h for h in out if h and h != "/" and os.path.isdir(h)})


def _fc_root(fc):
    """The install tree freecadcmd needs to see (…/usr of the AppImage,
    …/Contents/Resources of the macOS bundle)."""
    return os.path.dirname(os.path.dirname(fc))


def seatbelt_profile(n_homes, n_ro, n_protected):
    """The SBPL text for sandbox-exec -p, with that many HOMEi, ROi and Pi
    parameters (values passed with -D, so no path is ever spliced into the
    profile text)."""
    hidden = " ".join('(subpath (param "HOME%d"))' % i for i in range(n_homes))
    ro = "".join(' (subpath (param "RO%d"))' % i for i in range(n_ro))
    text = _SEATBELT_HEAD % {"hidden": hidden, "ro": ro}
    if n_protected:
        text += "(deny file-write* %s)\n" % " ".join(
            '(literal (param "P%d"))' % i for i in range(n_protected))
    return text


def _seatbelt_argv(fc, workspace, home, extra_ro):
    extra_ro = tuple(extra_ro) + tuple(x for x in [_extras_dir(fc)] if x)   # R1530
    homes = _homes()
    font = font_path(fc)
    ro = []
    for p in [KIT_DIR, font and os.path.dirname(font)] + list(extra_ro):
        if p and os.path.exists(p):
            p = os.path.realpath(p)
            if p not in ro:
                ro.append(p)
    prot = [os.path.join(workspace, n) for n in PROTECTED
            if os.path.lexists(os.path.join(workspace, n))
            and not os.path.islink(os.path.join(workspace, n))]
    a = [SANDBOX_EXEC, "-p", seatbelt_profile(len(homes), len(ro), len(prot))]
    params = ([("HOME%d" % i, h) for i, h in enumerate(homes)]
              + [("RO%d" % i, p) for i, p in enumerate(ro)]
              + [("P%d" % i, p) for i, p in enumerate(prot)]
              + [("FC", os.path.realpath(_fc_root(fc))), ("WS", workspace),
                 ("SCRATCH", home)])
    for k, v in params:
        a += ["-D", "%s=%s" % (k, v)]
    return a


def font_path(fc=None):
    """The TrueType font model.py should use for text (R140): absolute,
    readable inside the sandbox in every isolation mode (bwrap binds its
    folder read-only - _argv). None when no candidate exists."""
    fc = fc or find_freecadcmd()
    # A host font first: the path is written into model.py, and the
    # AppImage's tree is mounted at a new random /tmp/.mount_* on every
    # launch, so a tree path in a saved model.py breaks the next session's
    # rebuild (round-5 review). The tree's copy is the fallback for a host
    # without DejaVu.
    cands = list(HOST_FONTS)
    if fc:
        cands.append(os.path.join(_fc_root(fc), "fonts", FONT_NAME))
    for c in cands:
        if os.path.isfile(c) and os.access(c, os.R_OK):
            return os.path.realpath(c)
    return None


def _argv(mode, fc, workspace, home, extra_ro):
    extra_ro = tuple(extra_ro) + tuple(x for x in [_extras_dir(fc)] if x)   # R1530
    base = [fc, CHECK]
    if mode == "bwrap":
        a = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--tmpfs", "/tmp", "--tmpfs", "/run"]
        for hidden in _homes():
            if os.path.isdir(hidden):
                a += ["--tmpfs", hidden]
        font = font_path(fc)
        # The font's folder is bound after the tmpfs mounts, so a font found
        # under /tmp or a home folder stays readable (R140); under the
        # FreeCAD tree it is already covered, and a second bind is harmless.
        for ro in [_fc_root(fc), KIT_DIR, font and os.path.dirname(font)] + list(extra_ro):
            if ro and os.path.exists(ro):
                ro = os.path.realpath(ro)
                a += ["--ro-bind", ro, ro]
        a += ["--bind", workspace, workspace]
        # Studio's own files in the workspace stay read-only to the child:
        # a model.py that rewrote ./check would have the agent run arbitrary
        # shell OUTSIDE the sandbox on its next ./check (MEASURED before this
        # change). A read-only bind is also a mount point, so the child can
        # neither unlink nor rename over it.
        for name in PROTECTED:
            p = os.path.join(workspace, name)
            if os.path.lexists(p) and not os.path.islink(p):
                a += ["--ro-bind", p, p]
        a += ["--bind", home, home, "--chdir", workspace, "--unshare-net", "--unshare-ipc",
              "--unshare-pid", "--die-with-parent", "--new-session"]
        return a + base
    if mode == "seatbelt":
        return _seatbelt_argv(fc, workspace, home, extra_ro) + base
    if mode == "unshare":
        return ["unshare", "-rn"] + base
    return base


#: R270: the epoch second the agent's turn started. claude_cli.ClaudeRun
#: (the app) and run_eval.claude_turn (the eval) put it in the CLI child's
#: environment; ./check forwards it to check.py (its TURN CLOCK, WS3) and
#: Job passes it on when its own process has it.
TURN_T0_ENV = "ATECH_TURN_T0"
_TURN_T0_RE = re.compile(r"^[0-9]{9,12}(\.[0-9]{1,6})?$")


def turn_t0(value=None):
    """R270: a well-formed ATECH_TURN_T0 (epoch seconds, as a string) from
    `value` or this process's environment, else "" - never free text, since
    the value is spliced into the ./check script."""
    v = os.environ.get(TURN_T0_ENV) if value is None else value
    v = ("%d" % v) if isinstance(v, (int, float)) and not isinstance(v, bool) \
        else str(v or "").strip()
    return v if _TURN_T0_RE.match(v) else ""


def _passthrough_env():
    """Variables the child must inherit to find what the parent found: the
    Atech module library's location (atech_ports reads ATECH_ARTIFACTS; the
    folder itself is bound read-only through extra_path - PRD R92)."""
    out = {}
    lib = (os.environ.get("ATECH_ARTIFACTS") or "").strip()
    if lib:
        # realpath, like the bind (extra_path): a path through a symbolic
        # link does not exist inside the sandbox, so every ./check failed
        out["ATECH_ARTIFACTS"] = os.path.realpath(os.path.expanduser(lib))
    # The user's imported parts (projects/user_parts.py): the child's home is
    # a scratch folder, so it is told where they are; build._child_path binds
    # the folder read-only.
    parts = _user_parts_dir()
    if parts:
        out["P2P_PARTS"] = parts
    # R275: the agent mode reaches check.py (its R270 quality gates read
    # $ATECH_PROMPT_MODE, and env -i / the Job env drop it): without this a
    # user in fast mode (settings "agent_quality" off) got quality gates.
    out["ATECH_PROMPT_MODE"] = "quality" if _quality_mode() else "fast"
    out.update({"ATECH_P2P_EXTRAS": x for x in [_extras_dir()] if x})   # R1530
    return out


def _extras_dir(fc=None):
    """R1530: the folder of the mesh tool (manifold3d) that atech_mesh
    must find in the child, when it lies OUTSIDE the FreeCAD tree (the
    bundled usr/lib/p2p-extras is inside it and already bound read-only):
    $ATECH_P2P_EXTRAS, else this checkout's dist/extras/<platform>.
    _argv binds it read-only (not on extra_path, which would also put it
    on the child's sys.path); _passthrough_env names it. None otherwise."""
    import platform
    m = platform.machine().lower()
    m = {"amd64": "x86_64", "aarch64": "arm64"}.get(m, m)
    plat = ("linux-" if sys.platform.startswith("linux") else
            "macos-" if sys.platform == "darwin" else sys.platform + "-") + m
    repo = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
    fc = fc or find_freecadcmd()
    root = os.path.realpath(_fc_root(fc)) if fc else None
    for c in ((os.environ.get("ATECH_P2P_EXTRAS") or "").strip(),
              os.path.join(repo, "dist", "extras", plat)):
        if c and os.path.isdir(os.path.join(c, "manifold3d")):
            c = os.path.realpath(c)
            if root and (c == root or c.startswith(root + os.sep)):
                return None
            return c
    return None


def _user_parts_dir():
    """$P2P_PARTS, else build.user_parts_dir() when that folder exists;
    "" in a bare sandbox."""
    env = (os.environ.get("P2P_PARTS") or "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    try:
        from . import build
        d = build.user_parts_dir()
        return d if d and os.path.isdir(d) else ""
    except Exception:                                  # noqa: BLE001
        return ""


def _quality_mode():
    """R275: build.quality_mode() (settings, then $ATECH_PROMPT_MODE); the
    env alone when build cannot be imported (a bare sandbox)."""
    try:
        from . import build
        return build.quality_mode()
    except Exception:                                  # noqa: BLE001
        return (os.environ.get("ATECH_PROMPT_MODE") or "").strip().lower() != "fast"


# R250: why a child ended without check.py's result line. A shell exit
# status (128 + n for signal n; `timeout` 124) or a Popen returncode (-n).
_SIGNAL_WHY = {
    24: "it used more CPU time than its limit (SIGXCPU - RLIMIT_CPU, "
        "check.py cpu_limit)",
    9: "it was killed (SIGKILL: the build was stopped, or the system "
       "ran out of memory)",
    14: "it ran past its hard stop (SIGALRM)",
    15: "it was stopped (SIGTERM)",
    11: "it crashed inside FreeCAD (SIGSEGV - often a geometry operation "
        "on a broken shape)",
    6: "it aborted inside FreeCAD (SIGABRT)",
    10: "it crashed inside FreeCAD (SIGBUS)",
}


def death_text(returncode, timeout=None, shell=False):
    """R250: one sentence on why the build process ended with no result.
    shell=True reads a shell exit status (128 + signal, 124 = timeout(1)),
    else a Popen returncode (negative = signal)."""
    rc = returncode
    sig = None
    if rc is None:
        return "the build process ended without a result"
    if shell:
        if rc == 124:
            sig = 14
        elif rc > 128:
            sig = rc - 128
    elif rc < 0:
        sig = -rc
    elif rc > 128:                  # bwrap / sandbox-exec pass 128 + n on
        sig = rc - 128
    if sig is None:
        return ("the build process exited with code %s without a result "
                "(FreeCAD failed to start, or model.py ended the process)" % rc)
    why = _SIGNAL_WHY.get(sig, "it was killed by signal %d" % sig)
    # R1350: the limit is model.py's own time, and a death is not a
    # verdict on how heavy the build is (docs/BUSY_COMPUTER.md)
    lim = ((" model.py's time limit is %g s of its own time." % timeout)
           if timeout else "")
    return ("the build process ended with no result: %s.%s If it happens "
            "again, build it in steps and run ./check after each to find the "
            "step that does it." % (why, lim))


# -------------------------------------------------------------------- job
class Result(object):
    """What the child built. ok is False on any failure; error says why."""

    def __init__(self, ok, error="", objects=(), timed_out=False, seconds=None,
                 isolation="none", report=None, stdout="", returncode=None,
                 out_dir=None):
        self.ok = ok
        self.error = error
        self.objects = list(objects)      # check.py's per-object facts (+ "brep")
        self.timed_out = timed_out
        self.seconds = seconds
        self.isolation = isolation
        self.report = report or {}        # check.py's full JSON line
        self.stdout = stdout
        self.returncode = returncode
        self.out_dir = out_dir

    def __repr__(self):
        return "<sandbox.Result ok=%s objects=%d timed_out=%s %.2fs %s>" % (
            self.ok, len(self.objects), self.timed_out, self.seconds or 0,
            self.isolation)


#: R1340 (docs/BUSY_COMPUTER.md): Studio's build is stopped only for a hang -
#: model.py over its own-time limit by this much (check.py stops it at the
#: limit; this is the backstop), no heartbeat for BEAT_LOST_S, or JOB_MAX_S
#: in all. A busy computer makes a build slow, never "too heavy".
MODEL_OVER_S = 20.0
BEAT_LOST_S = 600.0
JOB_MAX_S = 1800.0
#: R1340: a live-preview build runs this much nicer than the person's
#: other programs and the agent's own ./check
PREVIEW_NICE = 10


class Job(object):
    """One child build. start() returns at once; poll() never blocks.
    nice: added to the child's niceness (R1340: PREVIEW_NICE for previews)."""

    def __init__(self, workspace, script="model.py", timeout=None,
                 freecadcmd=None, extra_path=(), mode=None, render=False,
                 context=None, nice=0):
        self.workspace = os.path.realpath(workspace)
        self.script = os.path.join(self.workspace, script)
        self.timeout = float(timeout or default_timeout())   # R230
        self.fc = freecadcmd or find_freecadcmd()
        self.extra_path = [os.path.realpath(p) for p in extra_path if p]
        self.mode = mode or isolation()
        self.render = render
        self.context = context
        self.out_dir = os.path.join(self.workspace, OUT_SUBDIR)
        self.nice = int(nice or 0)
        self.proc = None
        self.result = None
        self._t0 = None
        self._home = None
        self._log = None
        self._beat = None           # (raw text, monotonic s it last changed)

    def start(self):
        if self.fc is None:
            self.result = Result(False, "freecadcmd not found (set ATECH_FREECADCMD)")
            return self
        if not os.path.isfile(self.script):
            self.result = Result(False, "no %s in %s" % (
                os.path.basename(self.script), self.workspace))
            return self
        # The previous child could leave a symlink here (it can write the
        # workspace): remove the link itself, never what it points at.
        if os.path.islink(self.out_dir) or (os.path.lexists(self.out_dir)
                                            and not os.path.isdir(self.out_dir)):
            os.unlink(self.out_dir)
        elif os.path.isdir(self.out_dir):
            shutil.rmtree(self.out_dir, ignore_errors=True)
        os.makedirs(self.out_dir)
        # realpath: the Seatbelt profile matches resolved paths, and macOS's
        # temp folder sits behind the /var -> /private/var link.
        self._home = os.path.realpath(tempfile.mkdtemp(prefix="atech-sandbox-home-"))
        env = {
            "HOME": self._home,
            "PATH": "/usr/bin:/bin",
            "LANG": os.environ.get("LANG", "C.UTF-8"),
            "TMPDIR": self._home,
            "XDG_CONFIG_HOME": os.path.join(self._home, ".config"),
            "XDG_DATA_HOME": os.path.join(self._home, ".local", "share"),
            "XDG_CACHE_HOME": os.path.join(self._home, ".cache"),
            "MPLCONFIGDIR": os.path.join(self._home, ".mpl"),
            "QT_QPA_PLATFORM": "offscreen",
            "ATECH_CHECK_SCRIPT": self.script,
            "ATECH_CHECK_OUT": self.out_dir,
            "ATECH_CHECK_PNG": (os.path.join(self.out_dir, "check.png")
                                if self.render else ""),
            "ATECH_CHECK_TIMEOUT": str(self.timeout),
            "ATECH_CHECK_PATH": os.pathsep.join(self.extra_path),
            # R1340: check.py's heartbeat (stage, model.py's own time)
            "ATECH_CHECK_BEAT": os.path.join(self._home, "beat"),
        }
        t0 = turn_t0()                     # R270: the turn clock, when in a turn
        if t0:
            env[TURN_T0_ENV] = t0
        env.update(_passthrough_env())
        if sys.platform == "darwin":
            # FreeCAD on macOS ignores $HOME for its user folders (MEASURED).
            env["FREECAD_USER_HOME"] = self._home
        if self.context:
            env["ATECH_CHECK_CONTEXT"] = self.context
        argv = _argv(self.mode, self.fc, self.workspace, self._home, self.extra_path)
        nice = shutil.which("nice") if self.nice > 0 else None
        if nice:
            argv = [nice, "-n", str(self.nice)] + argv          # R1340
        self._log = open(os.path.join(self._home, "child.log"), "w+b")
        # time.monotonic, not time.time: the timeout bounds the build's own
        # run, and time the machine spends asleep must not count (macOS:
        # mach_absolute_time, Linux: CLOCK_MONOTONIC - both stop in sleep;
        # the wall clock does not). MEASURED: with time.time() a ~50 s build
        # started with the lid closed (pmset: 45 s dark wakes between
        # minutes of sleep) was killed as "did not finish in 180 s".
        self._t0 = time.monotonic()
        self._beat = ("", self._t0)
        try:
            self.proc = subprocess.Popen(
                argv, cwd=self.workspace, env=env, stdin=subprocess.DEVNULL,
                stdout=self._log, stderr=subprocess.STDOUT,
                start_new_session=True)            # its own group: kill all of it
        except OSError as exc:
            self._finish(Result(False, "could not start the build process: %s" % exc,
                                isolation=self.mode))
        return self

    def elapsed(self):
        return 0.0 if self._t0 is None else time.monotonic() - self._t0

    def heartbeat(self):
        """check.py's last heartbeat ({"stage", "model_done", "model_own_s",
        ...}), or None. The child wrote it: parsed as JSON only, size-capped."""
        try:
            with open(os.path.join(self._home or "", "beat"), "rb") as fh:
                raw = fh.read(4096).decode("utf-8", "replace")
        except OSError:
            return None
        now = time.monotonic()
        if self._beat is None or raw != self._beat[0]:
            self._beat = (raw, now)
        try:
            rec = json.loads(raw)
        except ValueError:
            return None
        return rec if isinstance(rec, dict) else None

    def stuck(self):
        """R1340: why the child should be stopped now, or None. Only a hang:
        model.py past its own-time limit (check.py stops it there itself),
        no heartbeat for BEAT_LOST_S, or JOB_MAX_S in all - all on the
        monotonic clock, which stops while the machine sleeps."""
        rec = self.heartbeat() or {}
        own = rec.get("model_own_s")
        if (not rec.get("model_done") and isinstance(own, (int, float))
                and own > self.timeout + MODEL_OVER_S):
            return ("model.py ran longer than %g s of its own time (the time it "
                    "had the processor) and did not stop; the build process was "
                    "stopped. Look for an endless loop, or an operation that "
                    "never ends." % self.timeout)
        where = rec.get("stage")
        where = (" (it was at \"%s\")" % str(where)[:80]) if where else ""
        quiet = time.monotonic() - self._beat[1] if self._beat else self.elapsed()
        if quiet > BEAT_LOST_S:
            return ("the build gave no sign of life for %d s%s and was stopped: "
                    "an operation that never ends, or a computer too busy to "
                    "run it. Build again." % (quiet, where))
        if self.elapsed() > JOB_MAX_S:
            return ("the build ran for %d minutes%s and was stopped. Build "
                    "again when the computer is less busy." % (JOB_MAX_S / 60, where))
        return None

    def poll(self):
        """The Result when finished, else None. R1340: stops the child only
        when stuck() says it hangs - never because the computer is busy."""
        if self.result is not None:
            return self.result
        if self.proc is None:
            raise RuntimeError("sandbox.Job.poll() before start()")
        if self.proc.poll() is None:
            why = self.stuck()
            if why:
                self._kill()
                self._finish(Result(
                    False, why, timed_out=True,
                    seconds=round(self.elapsed(), 2), isolation=self.mode))
            return self.result
        self._finish(self._collect())
        return self.result

    def wait(self, tick=0.05):
        while self.poll() is None:
            time.sleep(tick)
        return self.result

    def cancel(self):
        if self.result is None and self.proc is not None:
            self._kill()
            self._finish(Result(False, "cancelled", seconds=round(self.elapsed(), 2),
                                isolation=self.mode))

    # ------------------------------------------------------------ internals
    def _kill(self):
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (OSError, AttributeError):
            try:
                self.proc.kill()
            except OSError:
                pass
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            pass

    def _collect(self):
        self._log.seek(0)
        text = self._log.read().decode("utf-8", "replace")
        secs = round(self.elapsed(), 2)
        report = None
        for line in reversed(text.splitlines()):
            if line.startswith(MARK):
                try:
                    report = json.loads(line[len(MARK):])
                except ValueError:
                    pass
                break
        if report is None:
            # R250: say WHY (a CPU limit, a crash) - never a bare exit code
            return Result(False, "%s (exit code %s):\n%s" % (
                death_text(self.proc.returncode, self.timeout),
                self.proc.returncode, text[-3000:]),
                          seconds=secs, isolation=self.mode, stdout=text,
                          returncode=self.proc.returncode)
        err = report.get("error") or ""
        timed_out = bool(report.get("timed_out"))
        ok = bool(report.get("ok"))
        if ok and not all(o.get("brep") for o in report.get("objects", [])):
            ok, err = False, "a result could not be exported: %s" % [
                o.get("brep_error") for o in report.get("objects", [])]
        return Result(ok, err, report.get("objects", []), timed_out=timed_out,
                      seconds=secs, isolation=self.mode, report=report,
                      stdout=text, returncode=self.proc.returncode,
                      out_dir=self.out_dir)

    def _finish(self, result):
        self.result = result
        if self._log is not None:
            try:
                self._log.close()
            except OSError:
                pass
        if self._home:
            shutil.rmtree(self._home, ignore_errors=True)
            self._home = None


# ------------------------------------------------ one build per version
# R1706: Studio's live preview and the agent's ./check used to build the
# same model.py at the same time (MEASURED in the saved runs: paired builds
# one second apart, and the agent's own words "the app's live preview was
# rebuilding the model alongside the check, which slows both"). The
# agent's check now leaves what it built in <chat>/SHARE_SUBDIR/<sha1 of
# model.py>/ (check.py _share_start), and a PREVIEW of that version shows
# it instead of building again. The build that ends a turn stays Studio's
# own, measured from nothing: the chat folder is the agent's to write, so
# what lies in it is good enough to look at, never to judge by.
SHARE_SUBDIR = ".atech_check_out"
SHARE_STATE = "state.json"
#: A running check touches its state file with its heartbeat (every 2 s);
#: one not touched for this long is taken for dead.
SHARE_ALIVE_S = 20.0
#: A preview waits at most this long for a running check's result.
SHARE_WAIT_S = 900.0
SHARE_OFF_ENV = "ATECH_SHARE_OFF"


def script_sha1(workspace, script="model.py"):
    """sha1 of the script's bytes (the name of its shared build), or None."""
    import hashlib
    try:
        with open(os.path.join(workspace, script), "rb") as fh:
            return hashlib.sha1(fh.read()).hexdigest()
    except OSError:
        return None


def _share_folder(workspace, sha):
    """<workspace>/SHARE_SUBDIR/<sha> when both are real folders (not
    links) inside the workspace, else None."""
    if not sha or not re.match(r"^[0-9a-f]{40}$", sha):
        return None
    root = os.path.join(os.path.realpath(workspace), SHARE_SUBDIR)
    d = os.path.join(root, sha)
    for p in (root, d):
        if os.path.islink(p) or not os.path.isdir(p):
            return None
    return d


def _read_json(path, limit=64 * 1024 * 1024):
    """The JSON object in the regular file `path`, or None. Never follows a
    link: the file is in a folder the agent and its script can write."""
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return None
        if os.path.getsize(path) > limit:
            return None
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) else None


def shared_state(workspace, sha, now=None):
    """"done", "running" or None for the agent's check of this version of
    the script."""
    d = _share_folder(workspace, sha)
    if d is None:
        return None
    st = _read_json(os.path.join(d, SHARE_STATE), limit=4096)
    if not st or st.get("sha1") != sha:
        return None
    if st.get("done"):
        return "done"
    try:
        beat = float(st.get("beat") or 0)
    except (TypeError, ValueError):
        return None
    now = time.time() if now is None else now
    return "running" if -5.0 <= now - beat <= SHARE_ALIVE_S else None


def shared_result(workspace, sha):
    """The Result of the agent's finished check of this version, for a
    preview; None when there is none, it is of another version, or a part
    file is missing, a link, or outside the shared folder."""
    d = _share_folder(workspace, sha)
    if d is None or shared_state(workspace, sha) != "done":
        return None
    report = _read_json(os.path.join(d, "result.json"))
    if not report or report.get("script_sha1") != sha:
        return None
    objects = report.get("objects")
    if not isinstance(objects, list):
        return None
    for o in objects:
        bp = o.get("brep") if isinstance(o, dict) else None
        if not isinstance(bp, str):
            if isinstance(o, dict) and report.get("ok"):
                return None
            continue
        # the check ran in a sandbox that may name the folder by another
        # path: the part is looked for by its file name, in OUR folder
        mine = os.path.join(d, os.path.basename(bp))
        if os.path.islink(mine) or not os.path.isfile(mine):
            return None
        o["brep"] = mine
    ok = bool(report.get("ok"))
    return Result(ok, report.get("error") or "", objects,
                  timed_out=bool(report.get("timed_out")),
                  seconds=float(report.get("seconds") or 0.0),
                  isolation=isolation(), report=report, stdout="",
                  returncode=0, out_dir=d)


class SharedPreview(object):
    """A Job-like build of a PREVIEW that prefers what the agent's own
    ./check built of the same version of the script.

    poll(): the shared result when the check of this version is done; None
    while such a check runs (a build of our own that was started first is
    stopped: two builds of one script only slow each other); else our own
    Job (`make_job`, started on demand) decides. cancel() stops our own.
    A check that dies, or is still not done after SHARE_WAIT_S, hands over
    to our own build."""

    def __init__(self, workspace, make_job, script="model.py"):
        self.workspace = os.path.realpath(workspace)
        self.sha = script_sha1(self.workspace, script)
        self._make = make_job
        self.own = None
        self.result = None
        self.shared = False         # True when the result is the check's
        self.proc = None            # non-None once something is in flight
        self._t0 = time.monotonic()
        self._waiting_since = None

    def start(self):
        if self._state() is None:
            self._start_own()
        else:
            self.proc = self        # waiting for, or about to read, the check's
        return self

    def _state(self):
        if os.environ.get(SHARE_OFF_ENV):
            return None
        return shared_state(self.workspace, self.sha)

    def _start_own(self):
        self.own = self._make()
        self.proc = getattr(self.own, "proc", None)
        if self.proc is None and self.own is not None:
            self.result = self.own.result

    def elapsed(self):
        return time.monotonic() - self._t0

    def heartbeat(self):
        return self.own.heartbeat() if self.own is not None else None

    def poll(self):
        if self.result is not None:
            return self.result
        st = self._state()
        if st == "done":
            got = shared_result(self.workspace, self.sha)
            if got is not None:
                if self.own is not None:
                    self.own.cancel()
                self.shared = True
                self.result = got
                return got
            st = None               # unusable: our own build decides
        if st == "running":
            now = time.monotonic()
            if self._waiting_since is None:
                self._waiting_since = now
            if now - self._waiting_since <= SHARE_WAIT_S:
                if self.own is not None and self.own.result is None:
                    self.own.cancel()
                    self.own = None
                return None
        self._waiting_since = None
        if self.own is None:
            self._start_own()
            if self.result is not None or self.own is None:
                return self.result
        self.result = self.own.poll()
        return self.result

    def wait(self, tick=0.05):
        while self.poll() is None:
            time.sleep(tick)
        return self.result

    def cancel(self):
        if self.result is None:
            if self.own is not None:
                self.own.cancel()
            self.result = Result(False, "cancelled",
                                 seconds=round(self.elapsed(), 2),
                                 isolation=isolation())


def wrapper_script(workspace, extra_path=(), freecadcmd=None, mode=None,
                   timeout=None, context=None, turn_start=None):
    """The text of the agent's ./check (PRD S09): build model.py in the same
    isolated child Studio uses, print check.py's lines, write check.png.

    context: the JSON index of the user's objects (build._export_context,
    written when the turn starts) - the same seed Studio's own build gets,
    so ./check sees what model.py will see in Studio (R128). Its folder
    must be in extra_path (bound read-only).

    The agent is allowed to run exactly this file, so it must not be a way
    around the sandbox: it runs check.py under the same bwrap/unshare argv,
    with a scratch HOME, one check at a time (flock), and a hard `timeout`
    on top of check.py's own. Returns None when no freecadcmd is found.

    R270: ATECH_TURN_T0 (the turn's start, epoch s) reaches check.py: the
    value in the environment ./check runs in (the agent's shell inherits it
    from the CLI child, claude_cli / run_eval), else `turn_start` or this
    process's own ATECH_TURN_T0 baked in at write time, else empty. ./check
    also prints how long it waited for .check.lock and how long the build
    ran (ATECH_CHECK_TIMING), so the eval can tell contention from the
    agent's own iteration speed."""
    import shlex
    fc = freecadcmd or find_freecadcmd()
    if fc is None:
        return None
    # R230: the mode's timeout (180 s in quality mode) - ./check passes it
    # to check.py as ATECH_CHECK_TIMEOUT, so the agent's own check is as
    # long as Studio's build.
    timeout = float(timeout or default_timeout())
    ws = os.path.realpath(workspace)
    mode = mode or isolation()
    extra = [os.path.realpath(p) for p in extra_path if p]
    placeholder = "/@ATECH_HOME@"
    argv = _argv(mode, fc, ws, placeholder, extra)

    def _q(a):
        # The scratch HOME is made when ./check runs; the placeholder may
        # be a whole argument (bwrap) or part of one (-D SCRATCH=..., seatbelt).
        if placeholder not in a:
            return shlex.quote(a)
        pre, post = a.split(placeholder, 1)
        return ((shlex.quote(pre) if pre else "") + '"$h"'
                + (shlex.quote(post) if post else ""))
    cmd = " ".join(_q(a) for a in argv)
    env = {
        "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
        "ATECH_CHECK_SCRIPT": os.path.join(ws, "model.py"),
        "ATECH_CHECK_PNG": os.path.join(ws, "check.png"),
        "ATECH_CHECK_TIMEOUT": str(timeout),
        "ATECH_CHECK_PATH": os.pathsep.join(extra),
        # R1703: the freecadcmd the pair helpers start (atech_pairs)
        "ATECH_CHECK_FC": fc,
        # R1706: what this check builds is left for Studio's live preview
        "ATECH_CHECK_SHARE": os.path.join(ws, SHARE_SUBDIR),
    }
    if context:
        env["ATECH_CHECK_CONTEXT"] = os.path.realpath(context)
    env.update(_passthrough_env())
    env_s = " ".join("%s=%s" % (k, shlex.quote(v)) for k, v in env.items())
    # R270: the runtime value wins (a later turn re-uses this file in the
    # eval); the baked one is digits only (turn_t0), safe inside the quotes.
    env_s += ' %s="${%s:-%s}"' % (TURN_T0_ENV, TURN_T0_ENV, turn_t0(turn_start))
    # R1705: the agent gets a digest it can read whole; every line goes to
    # check_report.txt / .json in the chat folder (check.py). R1768: a
    # person or a test that wants every line on the screen runs
    # ATECH_CHECK_DIGEST=0 ./check (the agent may only run ./check as it
    # is; check.py takes nothing but "1" as on).
    env_s += ' ATECH_CHECK_DIGEST="${ATECH_CHECK_DIGEST:-1}"'
    # FreeCAD on macOS takes its user folders from the account, not $HOME.
    fc_home = ' FREECAD_USER_HOME="$h"' if sys.platform == "darwin" else ""
    return """#!/bin/sh
# Prompt2Product self-check - written by Prompt2Product, rewritten every turn.
# Builds model.py headless in a sandbox, prints what it measured, writes
# check.png. The last line is CHECK PASS, CHECK FAIL: <reasons>, or CHECK
# UNFINISHED: <why> when the computer was too busy to finish (run it again).
cd %(ws)s || exit 3
h=$(mktemp -d "${TMPDIR:-/tmp}/atech-check-home-XXXXXX") || exit 3
h=$(cd "$h" && pwd -P) || exit 3
# R1325: the exit status and the start time go in a folder of our own, never
# in $h - the sandboxed child can write $h, and a planted "a[$(cmd)]" read
# into $((...)) runs cmd here, outside the sandbox (bash is /bin/sh on many
# systems). What is read back is digits or nothing.
m=$(mktemp -d "${TMPDIR:-/tmp}/atech-check-meta-XXXXXX") || exit 3
trap 'rm -rf "$h" "$m"' EXIT INT TERM
# R1330: the agent waits at most %(patience)d s from now (lock wait
# included): at the patience check.py ends with CHECK UNFINISHED (exit 4);
# the hard stop is %(hard_after)d s later, for a check that cannot even say so.
# A broker that queued the request passes when it was asked.
t_ask=$(date +%%s)
case ${ATECH_CHECK_ASKED:-} in
  ''|*[!0-9]*) ;;
  *) if [ "$ATECH_CHECK_ASKED" -le "$t_ask" ] && \
        [ "$ATECH_CHECK_ASKED" -ge $((t_ask - %(patience)d)) ]; then
       t_ask=$ATECH_CHECK_ASKED; fi ;;
esac
hard_at=$((t_ask + %(patience)d + %(hard_after)d))
left=$((t_ask + %(patience)d - $(date +%%s)))
[ "$left" -gt 1 ] || left=1
lock=""
if command -v flock >/dev/null 2>&1; then lock="flock -w $left .check.lock"
elif command -v lockf >/dev/null 2>&1; then lock="lockf -t $left .check.lock"; fi
stop=-
if command -v timeout >/dev/null 2>&1; then stop=$(command -v timeout)
elif command -v perl >/dev/null 2>&1; then stop=$(command -v perl); fi
env -i HOME="$h" TMPDIR="$h" XDG_CONFIG_HOME="$h/.config" \
    XDG_DATA_HOME="$h/.local/share" XDG_CACHE_HOME="$h/.cache" \
    MPLCONFIGDIR="$h/.mpl"%(fc_home)s %(env)s \
    ATECH_CHECK_ASKED="$t_ask" ATECH_CHECK_PATIENCE=%(patience)d ATECH_CHECK_BEAT="$h/beat" \
    $lock /bin/sh -c 'now=$(date +%%s); echo "$now" >"$0.t"
s=$(($1 - now)); [ "$s" -gt 20 ] || s=20; k=$2; shift 2
case $k in
  */timeout) "$k" -k 5 "$s" "$@" ;;
  */perl) "$k" -e "alarm(shift);exec(@ARGV)||exit(127)" "$s" "$@" ;;
  *) "$@" ;;
esac
echo $? >"$0"' "$m/rc" "$hard_at" "$stop" %(cmd)s >"$h/out" 2>&1
rc=$?
t_end=$(date +%%s)
# R250: the child's own status (lockf turns a signal into 70)
[ -s "$m/rc" ] && rc=$(cat "$m/rc")
case $rc in ''|*[!0-9]*) rc=1 ;; esac
# R270: seconds spent waiting for .check.lock vs building (contention)
if [ -s "$m/rc.t" ]; then t_got=$(cat "$m/rc.t"); else t_got=$t_end; fi
case $t_got in ''|*[!0-9]*) t_got=$t_end ;; esac
echo "ATECH_CHECK_TIMING lock_wait_s=$((t_got - t_ask)) run_s=$((t_end - t_got))"
cat "$h/out"
# R250: a child killed by a signal or the hard stop prints nothing - say so.
# R1330: the check's last sign of life (check.py's heartbeat: the child
# wrote it, so it is printed, never read as shell).
if ! grep -Eq '^CHECK (PASS|FAIL|UNFINISHED)' "$h/out"; then
  beat=$(head -n 1 "$h/beat.txt" 2>/dev/null | cut -c1-400 | tr -d '\\000-\\037')
  waited=$((t_end - t_ask))
  again="This is not a fault in model.py: run ./check again (nothing needs to change)."
  if [ ! -s "$m/rc.t" ]; then
    echo "CHECK UNFINISHED: the computer is busy - another ./check held .check.lock for all of the $waited s this one could wait, so it never started. $again"
    exit %(unfinished)d
  fi
  case $rc in
    124|142|137)
      if [ "$rc" -ne 137 ] || [ "$t_end" -ge $((hard_at - 2)) ]; then
        echo "CHECK UNFINISHED: the computer is busy - the check did not answer within $waited s and was stopped (its last sign of life: ${beat:-none}). $again If it stops at the same place again while the computer is idle, that step never ends."
        exit %(unfinished)d
      fi
      why="it was killed (SIGKILL: out of memory?)" ;;
    152) why="model.py used more processor time than its limit (SIGXCPU: an endless loop, or an operation that never ends, spinning every core)" ;;
    139|138) why="it crashed inside FreeCAD (a geometry operation on a broken shape)" ;;
    134) why="it aborted inside FreeCAD" ;;
    *) why="the build process exited with code $rc" ;;
  esac
  [ -n "$beat" ] && why="$why; it was at: $beat"
  echo "ERROR: the check produced no result: $why."
  echo "CHECK FAIL: no result ($why)"
  [ "$rc" -eq 0 ] && rc=1
fi
exit $rc
""" % {"ws": shlex.quote(ws), "env": env_s, "cmd": cmd, "fc_home": fc_home,
       "patience": CHECK_PATIENCE_S, "hard_after": CHECK_HARD_AFTER_S,
       "unfinished": CHECK_UNFINISHED_EXIT}


def run(workspace, script="model.py", timeout=None, **kw):
    """Build model.py in a child process and wait. Returns a Result."""
    return Job(workspace, script, timeout, **kw).start().wait()


# ------------------------------------------------------------ main thread
def import_result(doc, result):
    """Add a successful Result's solids to `doc` as Part::Feature objects with
    the names and labels model.py gave them. MAIN THREAD ONLY. Returns the
    created objects; raises ValueError on a failed result."""
    import Part
    if not result.ok:
        raise ValueError("refusing to import a failed build: %s" % result.error)
    made = []
    for o in result.objects:
        shape = Part.Shape()
        shape.read(o["brep"])
        obj = doc.addObject("Part::Feature", o.get("name") or "Body")
        obj.Shape = shape
        if o.get("label"):
            obj.Label = o["label"]
        made.append(obj)
    doc.recompute()
    return made
