# Prompt2Product on Windows

This page says where a Windows version stands, what stops it, and the plan.
Line numbers are from the commit that added this page. They drift; the
function names do not.

## 1. Status

There is no Windows build this round. Nothing here has run on a Windows
computer. The facts below come from reading the code and from tests that
pretend to be Windows on Linux.

Phase 1 (round R1467) changed two things in the code:

- **Stopping a turn no longer crashes without `os.killpg`.** Windows has no
  `os.killpg`. `ClaudeRun._signal_group` in `acadagent/claude_cli.py` called
  it directly and raised `AttributeError` there. Now every place that stops
  a child process calls `acadagent/proc_util.py`'s `signal_group(proc, sig)`.
  It signals the process group where `os.killpg` exists. Without it, it calls
  `proc.terminate()`, or `proc.kill()` for SIGKILL. The callers are
  `ClaudeRun._signal_group`, `check_broker.Broker._kill` and
  `promo_video.VideoJob.cancel`. `terminal.py` and `sandbox.py` keep their own
  code: the terminal dock cannot run on Windows anyway, and `sandbox.py`
  already falls back to `proc.kill()` (it catches `AttributeError`).
- **`find_freecadcmd` knows the Windows names.** On Windows it tries
  `FreeCADCmd.exe`, `freecadcmd.exe` and `FreeCADCmd`, in FreeCAD's own `bin`
  folder, next to the running Python, and on `PATH`. On Linux and macOS
  nothing changed (`sandbox.py`, `freecadcmd_names` and `find_freecadcmd`).

`addon/AcadAgent/tests/test_windows_phase1_r1467.py` checks both, with
`os.killpg` taken away and `sys.platform` set to `win32`.

### Running the pure tests on Windows

The tests that need neither FreeCAD nor a POSIX shell can run with any
Python 3.11 that has PySide6:

```
cd addon\AcadAgent\tests
python -m unittest test_windows_phase1_r1467 test_updates_r1466 test_claude_cli test_engine
```

Not measured on Windows. Some of these may still fail there for reasons this
page lists below.

## 2. What stops the core loop

The core loop is: the user asks, the agent writes a script, `./check` builds
it, the model shows up. Four things stop it on Windows.

1. **Finding freecadcmd.** Fixed in phase 1 (section 1). Without it,
   `find_freecadcmd()` returned None and `wrapper_script` made no `./check`.
2. **`./check` is a POSIX shell script.** `sandbox.wrapper_script`
   (sandbox.py:732-881) writes a `#!/bin/sh` script. It uses `mktemp`,
   `env -i` (on Windows that drops `SYSTEMROOT`, which Windows programs need),
   `flock`, the coreutils `timeout` or perl, and POSIX paths. It needs a
   Python launcher instead: `check.py` run by the bundled Python. The agent's
   allow rule `Bash(./check)` (`CHECK_ALLOW`, claude_cli.py:329) changes with
   it.
3. **Stopping a turn.** Fixed in phase 1 (section 1).
4. **No design sandbox.** `sandbox.isolation()` (sandbox.py:209) knows
   bubblewrap, Seatbelt and unshare only. Windows gets no isolation, and the
   app says so to the user. Shipping without a sandbox is an owner decision
   (SECURITY.md, "How the agent runs code").

## 3. What works less well

- **The Terminal dock.** `terminal.py` imports `pty` (terminal.py:36) and
  reads the pty with `select`. Neither works on Windows (ConPTY through
  pywinpty would be needed). The dock is imported lazily (commands.py:182),
  so Windows should hide it.
- **Child processes outliving the app.** `PR_SET_PDEATHSIG` is Linux only
  (claude_cli.py:464-500). The macOS guard is a `/bin/sh` process
  (claude_cli.py:505 onwards). Windows needs a Job Object with
  `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, or the agent keeps running when the
  app crashes.
- **CPU limits.** `agent_kit/check.py` sets `RLIMIT_CPU` through `resource`
  (check.py:564-603), inside try/except. Windows has no `resource`, so only
  the outer timeout stops a runaway build.
- **The old backend.** `backend.py` reads `/proc/net/tcp` and calls
  `os.getuid` (backend.py:27, 212). It is the old opencode path, which is
  off.
- **Finding Claude Code.** `DEFAULT_BIN` is `~/.local/bin/claude` and the
  known places are POSIX paths (claude_cli.py:63-81). `shutil.which("claude")`
  still finds `claude.exe` on `PATH`. Anthropic's Windows install command is
  `irm https://claude.ai/install.ps1 | iex` (the address answered with a
  redirect to Anthropic's `bootstrap.ps1` when it was checked).
- **No AppRun.** The environment snapshot, the profile move and the
  one-window rule live in AppRun on Linux. Windows needs its own launcher, or
  a shortcut that starts FreeCAD.exe with arguments. `branding.xml` goes into
  the Windows tree's `bin` folder.

## 4. Packaging plan (phase 2)

- `branding/build_windows.sh`, run on Linux: unpack the FreeCAD 1.1.3
  Windows 7z (418 MB) with `bsdtar`, add the branding, the addon and the
  brand files, then run `verify_tree.py`.
- An NSIS installer for one user (`makensis` from `apt install nsis`, zlib
  licence), into `%LOCALAPPDATA%\Programs\Prompt2Product`, with a Start menu
  entry and an uninstaller.
- A `windows-latest` CI smoke test: `FreeCADCmd.exe` imports the addon and
  prints a marker line.

## 5. Signing

An unsigned installer gets SmartScreen's "Windows protected your PC"
warning. The options are Azure Trusted Signing (a monthly fee) or an OV code
signing certificate (a yearly fee). This is an owner decision.

## 6. Not decided

The design sandbox on Windows: an AppContainer, or a Job Object design with
a restricted token. Until it is decided, a Windows build would run agent
scripts without isolation.

## 7. Measurement

The CI job `windows-measure` (in `.github/workflows/ci.yml`) runs on
`windows-latest` with Python 3.11 and PySide6-Essentials 6.8.3:

```
cd addon\AcadAgent\tests
python -m unittest -v test_claude_cli test_engine test_windows_phase1_r1467
```

It is for measuring only: it never fails the run (`continue-on-error`), and
it keeps its output as the artifact `windows-measure-log`.

The job was added in round R1489 and has not run yet: CI runs after a push,
and this round made none. So nothing has been measured on Windows. After its
first run, write here the date, the commit, how many tests ran, which ones
failed and why, and which of the problems in sections 2 and 3 it confirmed.
