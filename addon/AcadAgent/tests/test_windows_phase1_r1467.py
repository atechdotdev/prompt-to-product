"""R1467: Windows, phase 1 - stopping a child and finding FreeCADCmd.exe.

Windows has no os.killpg and its FreeCAD ships FreeCADCmd.exe. Both are
simulated here: os.killpg is taken away for the length of a test, and
sys.platform is patched to "win32". docs/WINDOWS_PORT.md says what is
still missing for a real Windows build.

Plain Python with the built interpreter; no Qt window.
"""
import builtins
import contextlib
import os
import signal
import sys
import tempfile
import shutil
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import proc_util, sandbox  # noqa: E402


@contextlib.contextmanager
def no_killpg():
    """os without killpg, as on Windows."""
    saved = getattr(os, "killpg", None)
    if saved is not None:
        delattr(os, "killpg")
    try:
        yield
    finally:
        if saved is not None:
            os.killpg = saved


class FakeProc:
    def __init__(self, done=False):
        self.pid = 987654321
        self.done = done
        self.calls = []

    def poll(self):
        return 0 if self.done else None

    def terminate(self):
        self.calls.append("terminate")

    def kill(self):
        self.calls.append("kill")

    def send_signal(self, sig):
        self.calls.append(("send_signal", sig))


class SignalGroup(unittest.TestCase):
    def test_without_killpg(self):
        with no_killpg():
            self.assertFalse(hasattr(os, "killpg"))
            p = FakeProc()
            proc_util.signal_group(p, signal.SIGTERM)
            proc_util.signal_group(p, 15)
            proc_util.signal_group(p, 9)
            self.assertEqual(p.calls, ["terminate", "terminate", "kill"])
        self.assertTrue(hasattr(os, "killpg"), "os.killpg is back after the test")

    def test_killpg_oserror_falls_back(self):
        p = FakeProc()
        with mock.patch.object(os, "killpg", side_effect=OSError("no group")):
            proc_util.signal_group(p, 15)
        self.assertEqual(p.calls, [("send_signal", 15)])

    def test_group_gone_is_quiet(self):
        p = FakeProc()
        with mock.patch.object(os, "killpg", side_effect=ProcessLookupError()):
            proc_util.signal_group(p, 15)
        self.assertEqual(p.calls, [])

    def test_killpg_used_on_posix(self):
        p = FakeProc()
        with mock.patch.object(os, "killpg") as kp:
            proc_util.signal_group(p, 9)
        kp.assert_called_once_with(p.pid, 9)
        self.assertEqual(p.calls, [])

    def test_finished_process_left_alone(self):
        p = FakeProc(done=True)
        with mock.patch.object(os, "killpg") as kp:
            proc_util.signal_group(p, 15)
        kp.assert_not_called()
        with no_killpg():
            proc_util.signal_group(p, 9)
        self.assertEqual(p.calls, [])
        proc_util.signal_group(None, 15)                  # nothing to stop

    def test_never_raises(self):
        class Broken(FakeProc):
            def terminate(self):
                raise OSError("denied")

            def send_signal(self, sig):
                raise OSError("denied")

        with no_killpg():
            proc_util.signal_group(Broken(), 15)
        with mock.patch.object(os, "killpg", side_effect=OSError("x")):
            proc_util.signal_group(Broken(), 15)

    def test_claude_run_signal_group_without_killpg(self):
        """Before R1467 ClaudeRun._signal_group called os.killpg directly
        and raised AttributeError where it does not exist (Windows)."""
        from acadagent import claude_cli
        run = claude_cli.ClaudeRun.__new__(claude_cli.ClaudeRun)
        run._proc = FakeProc()
        with no_killpg():
            run._signal_group(15)
            run._signal_group(9)
        self.assertEqual(run._proc.calls, ["terminate", "kill"])

    def test_sabotage_the_old_body_raises_without_killpg(self):
        """The old body, kept here: it must fail the way the test says."""
        def old_signal_group(proc, sig):
            if proc is None or proc.poll() is not None:
                return
            try:
                os.killpg(proc.pid, sig)
            except (ProcessLookupError, PermissionError):
                pass

        with no_killpg():
            with self.assertRaises(AttributeError):
                old_signal_group(FakeProc(), 15)

    def test_call_sites_use_proc_util(self):
        """check_broker._kill and promo_video's cancel stop a child through
        proc_util too: without os.killpg they do not raise."""
        from acadagent import check_broker, promo_video
        b = check_broker.Broker.__new__(check_broker.Broker)
        p = FakeProc()
        p.wait = lambda timeout=None: 0
        b._proc = p
        with no_killpg():
            b._kill()
        self.assertEqual(p.calls, ["terminate"])
        job = promo_video.VideoJob.__new__(promo_video.VideoJob)
        job.proc = FakeProc()
        with no_killpg():
            job.cancel()
        self.assertEqual(job.proc.calls, ["terminate"])
        with open(os.path.join(os.path.dirname(HERE), "acadagent", "claude_cli.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        body = src.split("    def _signal_group(self, sig):", 1)[1].split("\n    def ", 1)[0]
        self.assertNotIn("os.killpg(", body)
        self.assertIn("signal_group(self._proc, sig)", body)


class FindFreecadcmd(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="p2p-win-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.exe = os.path.join(self.bin, "FreeCADCmd.exe")
        with open(self.exe, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(self.exe, 0o755)
        open(os.path.join(self.bin, "python.exe"), "w").close()

    @contextlib.contextmanager
    def windows(self):
        real_import = builtins.__import__

        def blocked(name, *a, **k):
            if name == "FreeCAD" or name.startswith("FreeCAD."):
                raise ImportError("blocked by the test")
            return real_import(name, *a, **k)

        env = {k: v for k, v in os.environ.items() if k != "ATECH_FREECADCMD"}
        env["PATH"] = os.path.join(self.tmp, "empty")
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(sys, "executable", os.path.join(self.bin, "python.exe")), \
                mock.patch.object(sandbox, "HERE", os.path.join(self.tmp, "a", "b", "c")), \
                mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(builtins, "__import__", blocked):
            yield

    def test_windows_name_found(self):
        with self.windows():
            self.assertEqual(sandbox.freecadcmd_names()[0], "FreeCADCmd.exe")
            got = sandbox.find_freecadcmd()
        self.assertEqual(got, self.exe)

    def test_sabotage_posix_names_find_nothing(self):
        with self.windows(), \
                mock.patch.object(sandbox, "FREECADCMD_NAMES_WINDOWS", ("freecadcmd",)):
            got = sandbox.find_freecadcmd()
        self.assertIsNone(got)

    def test_posix_unchanged(self):
        self.assertEqual(sandbox.FREECADCMD_NAMES_POSIX, ("freecadcmd",))
        if sys.platform != "win32":
            self.assertEqual(sandbox.freecadcmd_names(), ("freecadcmd",))
        fc = os.path.join(self.bin, "freecadcmd")
        with open(fc, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(fc, 0o755)
        with mock.patch.dict(os.environ, {"ATECH_FREECADCMD": fc}):
            self.assertEqual(sandbox.find_freecadcmd(), fc)


if __name__ == "__main__":
    unittest.main()
