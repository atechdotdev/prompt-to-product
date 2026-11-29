"""Small process helpers that also work where os.killpg does not exist.

R1467 (Windows, phase 1). Every child the app stops was started with
start_new_session=True, so its pid is also its process group id, and on
Linux and macOS a signal to the group reaches the child's own children
too. Windows has no process groups in that sense and no os.killpg: there
the child itself is stopped with Popen.terminate() or Popen.kill().

Plain Python, no Qt.
"""
import os
import signal

#: The signal numbers that mean "stop now, no clean-up" (SIGKILL is 9 on
#: Linux and macOS; Windows has no SIGKILL constant at all).
_KILL = {9, getattr(signal, "SIGKILL", 9)}


def signal_group(proc, sig):
    """Signal the process group of `proc` (started with start_new_session=True). Without os.killpg
    (Windows): proc.terminate() for SIGTERM-like signals, proc.kill() for SIGKILL. Falls back to
    proc.send_signal(sig) on OSError. Never raises; a finished process is left alone."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
    except Exception:                                   # noqa: BLE001
        return
    sig = int(sig)
    killpg = getattr(os, "killpg", None)
    if killpg is None:
        try:
            if sig in _KILL:
                proc.kill()
            else:
                proc.terminate()
        except Exception:                               # noqa: BLE001
            pass
        return
    try:
        killpg(proc.pid, sig)            # pid == pgid: start_new_session
    except (ProcessLookupError, PermissionError):
        # The group is gone, or it is not ours to signal: nothing to do.
        pass
    except OSError:
        try:
            proc.send_signal(sig)
        except Exception:                               # noqa: BLE001
            pass
    except Exception:                                   # noqa: BLE001
        pass
