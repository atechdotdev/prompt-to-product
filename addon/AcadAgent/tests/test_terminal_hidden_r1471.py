"""R1471: hidden typing in the terminal widget, its `output` signal and
set_stop_label (SPEC-packaging C10, 7.6).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest -v test_terminal_hidden_r1471

Typing is hidden exactly while a session runs and its program reads with
echo off (ECHO off, ICANON on). The end of a session resets it, because the
pty keeps ECHO off after a child that never turned it back on.
Sabotage: with _update_echo made a no-op the first case's check fails; with
the reset taken out of _on_end the second case's check fails.
"""
import os
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from acadagent import terminal  # noqa: E402

NORMAL = QtWidgets.QLineEdit.Normal
PASSWORD = QtWidgets.QLineEdit.Password

RESTORES = "stty -echo; read x; stty echo; echo got:$x; sleep 1"
NEVER_RESTORES = "stty -echo; read x; echo got:$x"


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    APP.processEvents()
    return bool(cond())


class _NoResetOnEnd(terminal.TerminalWidget):
    """Sabotage: _on_end without the reset (the old _on_end)."""

    def _on_end(self, code):
        self._append("\n[session ended, exit %s]\n" % code)
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
        self._pid = self._fd = self._reader = None
        self.ended.emit(-1 if code is None else int(code))


class Base(unittest.TestCase):
    def setUp(self):
        self.widgets = []

    def tearDown(self):
        for w in self.widgets:
            try:
                w.close_session()
            except RuntimeError:
                pass
            w.deleteLater()
        APP.processEvents()

    def make(self, script, cls=terminal.TerminalWidget):
        w = cls(command=["sh", "-c", script])
        self.widgets.append(w)
        out = []
        ended = []
        w.output.connect(out.append)
        # What the widget says at the moment it reports the end (a timer
        # tick later could hide a missing reset).
        w.ended.connect(lambda code: ended.append(
            (code, w.typing_hidden, w.inp.echoMode(), w.inp.placeholderText())))
        self.assertTrue(w.start())
        return w, out, ended

    # The checks, as functions, so the sabotage cases run the very same ones.
    def check_hidden_then_shown(self, w, out):
        if not wait_for(lambda: w.typing_hidden, 2.0):
            raise AssertionError("typing_hidden did not become True within 2 s")
        self.assertEqual(w.inp.echoMode(), PASSWORD)
        self.assertEqual(w.inp.placeholderText(), terminal.PLACEHOLDER_HIDDEN)
        w.write("abc\n")
        self.assertTrue(wait_for(lambda: "got:abc" in "".join(out), 3.0), out)
        # the next 300 ms poll sees `stty echo` (the child still runs)
        if not wait_for(lambda: not w.typing_hidden, 1.0):
            raise AssertionError("typing_hidden stayed True after stty echo")
        self.assertEqual(w.inp.echoMode(), NORMAL)

    def check_reset_after_end(self, w, out, ended):
        if not wait_for(lambda: w.typing_hidden, 2.0):
            raise AssertionError("typing_hidden did not become True within 2 s")
        w.write("abc\n")
        self.assertTrue(wait_for(lambda: bool(ended), 5.0), "no ended")
        self.assertIn("got:abc", "".join(out))
        _code, hidden, mode, placeholder = ended[0]
        if hidden:
            raise AssertionError("typing_hidden is still True at ended")
        self.assertEqual(mode, NORMAL)
        self.assertEqual(placeholder, "Run a command…")
        self.assertFalse(w.typing_hidden)
        self.assertFalse(w._echo_timer.isActive())


class TestHiddenTyping(Base):
    # 1
    def test_1_hidden_while_reading_then_shown(self):
        w, out, _ended = self.make(RESTORES)
        self.assertFalse(w.typing_hidden)
        self.check_hidden_then_shown(w, out)

    # 2
    def test_2_reset_when_the_child_ends(self):
        w, out, ended = self.make(NEVER_RESTORES)
        self.check_reset_after_end(w, out, ended)

    def test_2b_reset_on_close_session(self):
        w, _out, _ended = self.make("stty -echo; sleep 5")
        self.assertTrue(wait_for(lambda: w.typing_hidden, 2.0))
        w.close_session()
        self.assertFalse(w.typing_hidden)
        self.assertEqual(w.inp.echoMode(), NORMAL)
        self.assertFalse(w._echo_timer.isActive())

    # 3
    def test_3_interactive_bash_stays_shown(self):
        w = terminal.TerminalWidget(command=["bash", "--norc", "-i"])
        self.widgets.append(w)
        out = []
        w.output.connect(out.append)
        self.assertTrue(w.start())
        wait_for(lambda: bool(out), 3.0)
        end = time.monotonic() + 1.0
        while time.monotonic() < end:
            APP.processEvents()
            self.assertFalse(w.typing_hidden, "readline's prompt read as hidden")
            time.sleep(0.05)
        self.assertEqual(w.inp.echoMode(), NORMAL)

    def test_3b_flag_rule(self):
        import termios
        self.assertTrue(terminal.echo_hidden(termios.ICANON))            # stty -echo; read
        self.assertFalse(terminal.echo_hidden(0))                         # readline prompt
        self.assertFalse(terminal.echo_hidden(termios.ECHO | termios.ICANON))  # cat

    def test_timer_runs_only_with_a_session(self):
        w = terminal.TerminalWidget(command=["sh", "-c", "sleep 0.3"])
        self.widgets.append(w)
        self.assertFalse(w._echo_timer.isActive())
        ended = []
        w.ended.connect(ended.append)
        w.start()
        self.assertTrue(w._echo_timer.isActive())
        self.assertTrue(wait_for(lambda: bool(ended), 5.0))
        self.assertFalse(w._echo_timer.isActive())

    # 4 (sabotage)
    def test_4a_sabotage_no_echo_reading_is_caught(self):
        with mock.patch.object(terminal.TerminalWidget, "_update_echo",
                               lambda self: None):
            w, out, _ended = self.make(RESTORES)
            with self.assertRaises(AssertionError):
                self.check_hidden_then_shown(w, out)

    def test_4b_sabotage_no_reset_on_end_is_caught(self):
        w, out, ended = self.make(NEVER_RESTORES, cls=_NoResetOnEnd)
        with self.assertRaises(AssertionError):
            self.check_reset_after_end(w, out, ended)


class TestOutputAndStopLabel(Base):
    # 5
    def test_5_output_is_stripped_text(self):
        w, out, ended = self.make(r"printf '\033[31mred\033[0m plain\n'")
        self.assertTrue(wait_for(lambda: bool(ended), 5.0))
        text = "".join(out)
        self.assertIn("red plain", text)
        self.assertNotIn("\x1b", text)
        self.assertIn("red plain", w.out.toPlainText())

    def test_5c_installer_output_keeps_its_spaces(self):
        # R1473 MEASURED: the real Claude Code installer separates words with
        # cursor-forward and ends with private-mode and save/restore codes.
        raw = ("Next:\x1b[1CRun\x1b[1Cclaude\x1b[1C--help\x1b[3Cto\x0f\x1b[>4m"
               "\x1b[<u\x1b7\x1b8\r\n\x1b]8;;https://x.test/a\x07link\x1b]8;;\x07")
        self.assertEqual(terminal.strip_ansi(raw),
                         "Next: Run claude --help   to\r\nlink")

    def test_5b_set_stop_label(self):
        w = terminal.TerminalWidget(command=["true"])
        self.widgets.append(w)
        self.assertEqual(w.btn_int.text(), "Ctrl-C")
        w.set_stop_label("Stop")
        self.assertEqual(w.btn_int.text(), "Stop")
        self.assertEqual(w.btn_int.objectName(), "TermBtn")
        self.assertIs(w.findChild(QtWidgets.QPushButton, "TermBtn"), w.btn_int)


if __name__ == "__main__":
    unittest.main()
