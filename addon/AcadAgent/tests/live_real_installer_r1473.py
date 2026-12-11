"""R1473: the measurement gate for "Install it for me" (SPEC-packaging 7.5).

Runs the REAL Claude Code installer (claude_cli.INSTALL_COMMAND, from
claude.ai) in the app's own terminal widget, offscreen, and measures what
happens. It downloads and installs a program, so it is SKIPPED unless
ATECH_LIVE_INSTALL=1, and it is meant to run once in a throwaway container
whose HOME is thrown away afterwards (never on a real HOME):

    docker run --rm -e HOME=/tmp/h -e QT_QPA_PLATFORM=offscreen \\
      -e ATECH_LIVE_INSTALL=1 -v "$TREE:/app:ro" -v "$R:/src:ro" \\
      mcr.microsoft.com/playwright:v1.64.1-noble \\
      sh -c 'mkdir -p /tmp/h && cd /src/addon/AcadAgent/tests && \\
             /app/usr/bin/python -m unittest -v live_real_installer_r1473'

($TREE: the built squashfs-root; $R: the repository.)

It records the exit code of `ended`, the seconds to `ended`, the longest
gap between two output chunks, the last 400 characters of output, and
whether claude_cli.find_claude() then finds a program whose --version
answers. One line starting with LIVE_INSTALL_RESULT carries them as JSON
(freecadcmd and containers swallow exit codes, so the marker line is the
result). PASS = ended(0) within 300 s AND the program is found and
answers. Only a measured PASS may switch setup_ui.INSTALL_MODE to
"embedded".
"""
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

LIVE = os.environ.get("ATECH_LIVE_INSTALL") == "1"
LIMIT_S = 300


@unittest.skipUnless(LIVE, "runs the real installer: set ATECH_LIVE_INSTALL=1 "
                           "(in a throwaway container only)")
class LiveInstaller(unittest.TestCase):
    def test_real_installer_in_the_pty(self):
        from PySide6 import QtWidgets
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from acadagent import claude_cli, setup_ui, terminal

        home = os.environ.get("HOME") or ""
        self.assertTrue(home and os.path.isdir(home), "HOME must exist")
        argv = list(setup_ui.INSTALL_ARGV["claude"])
        self.assertEqual(argv, ["/bin/bash", "-c", claude_cli.INSTALL_COMMAND])
        term = terminal.TerminalWidget(cwd=home, command=argv)
        chunks = []
        times = []
        ended = []
        term.output.connect(lambda t: (chunks.append(t), times.append(time.monotonic())))
        term.ended.connect(ended.append)
        t0 = time.monotonic()
        self.assertTrue(term.start())
        while not ended and time.monotonic() - t0 < LIMIT_S:
            app.processEvents()
            time.sleep(0.02)
        secs = time.monotonic() - t0
        if not ended:
            term.close_session()
        marks = [t0] + times + ([t0 + secs] if ended else [time.monotonic()])
        gap = max((b - a for a, b in zip(marks, marks[1:])), default=secs)
        claude_cli._VERSIONS.clear()
        exe = claude_cli.find_claude()
        version = ""
        if exe:
            try:
                out = subprocess.run([exe, "--version"], capture_output=True, text=True,
                                     timeout=30, stdin=subprocess.DEVNULL)
                version = (out.stdout or "").strip()
            except Exception as exc:                   # noqa: BLE001
                version = "error: %r" % (exc,)
        text = "".join(chunks)
        result = {
            "exit": ended[0] if ended else None,
            "seconds": round(secs, 1),
            "longest_gap_s": round(gap, 1),
            "found": bool(exe),
            "exe": (exe or "").replace(home, "~"),
            "version": version,
            "tail": text[-400:].replace(home, "~"),
            "pass": bool(ended and ended[0] == 0 and secs <= LIMIT_S and exe
                         and version and not version.startswith("error")),
        }
        print("LIVE_INSTALL_RESULT " + json.dumps(result), flush=True)
        self.assertTrue(result["pass"], result)


if __name__ == "__main__":
    unittest.main()
