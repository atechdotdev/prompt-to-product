"""run_ui - the run header: where a product's design stands (R1733).

A strip between the chat's head and its messages, shown for a product that
has a plan:

    Plan  >  Form  >  Build  >  Finish          12 min
    [ ] Pause after this step

The step in work is marked, the finished ones are ticked, and the time is
the whole run's so far ("Done in 27 min" at the end). "Pause after this
step" holds the next step until the person says go on: the place to look,
measure, or say something before more is built on top.

The state is p2p_flow.run_state (read from the chat folder: no state of
its own to go stale); the chat panel calls refresh() when something
happened and once a second while the agent works.
"""
import os
import sys

from PySide6 import QtCore, QtWidgets

from . import style

PAUSE = "Pause after this step"
PAUSE_TIP = ("When this step has built, wait for you before the next one "
             "starts")
WAITING = "Your turn: check the plan and press Build it"
DONE = "Done in %s"
DONE_PLAIN = "Done"
TICK = "✓ "

HEADER_QSS = """
QFrame#RunHeader {{ background: {panel}; border: none; }}
QLabel#RunStep {{ color: {text_2}; font-size: {fs_small}px; }}
QLabel#RunStep[runState="now"] {{ color: {text}; font-weight: {fw_semibold}; }}
QLabel#RunStep[runState="done"] {{ color: {ok}; }}
QLabel#RunSep {{ color: {muted}; font-size: {fs_small}px; }}
QLabel#RunTime {{ color: {text_2}; font-size: {fs_small}px; }}
"""


def _kit(name):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_kit")
    if d not in sys.path:
        sys.path.append(d)
    return __import__(name)


class RunHeader(QtWidgets.QFrame):
    """The run header of the chat on screen."""

    pause_changed = QtCore.Signal(bool)

    def __init__(self, parent=None, pad=14):
        super().__init__(parent)
        self.setObjectName("RunHeader")
        self.setStyleSheet(style.qss(HEADER_QSS, reset=False))
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(pad, 2, pad, 6)
        lay.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.steps = []
        names = list(_kit("p2p_flow").STEPS)
        for i, name in enumerate(names):
            if i:
                sep = QtWidgets.QLabel("›")
                sep.setObjectName("RunSep")
                row.addWidget(sep)
            lab = QtWidgets.QLabel(name)
            lab.setObjectName("RunStep")
            lab.setProperty("runState", "todo")
            row.addWidget(lab)
            self.steps.append(lab)
        row.addStretch(1)
        self.time = QtWidgets.QLabel("")
        self.time.setObjectName("RunTime")
        row.addWidget(self.time)
        lay.addLayout(row)
        self.note = QtWidgets.QLabel("")
        self.note.setObjectName("RunTime")
        self.note.setWordWrap(True)
        self.note.hide()
        lay.addWidget(self.note)
        self.pause = QtWidgets.QCheckBox(PAUSE)
        self.pause.setObjectName("RunPause")
        self.pause.setToolTip(PAUSE_TIP)
        self.pause.setCursor(QtCore.Qt.PointingHandCursor)
        self.pause.toggled.connect(self.pause_changed.emit)
        lay.addWidget(self.pause)
        self._names = names
        self.hide()

    def pause_wanted(self):
        return self.isVisible() and self.pause.isChecked()

    def clear_pause(self):
        self.pause.blockSignals(True)
        self.pause.setChecked(False)
        self.pause.blockSignals(False)

    def refresh(self, state, elapsed_s=None, busy=False):
        """Draw `state` (p2p_flow.run_state). elapsed_s: the run's seconds
        so far, or None when it is not known."""
        if not state or not state.get("show"):
            self.hide()
            return
        cur, done = state.get("current"), bool(state.get("done"))
        said = []
        for i, lab in enumerate(self.steps):
            if done or (cur is not None and i < cur):
                how, text = "done", TICK + self._names[i]
            elif cur is not None and i == cur:
                how, text = "now", self._names[i]
            else:
                how, text = "todo", self._names[i]
            if lab.property("runState") != how or lab.text() != text:
                lab.setText(text)
                lab.setProperty("runState", how)
                lab.style().unpolish(lab)
                lab.style().polish(lab)
            said.append("%s %s" % (self._names[i], {"done": "done", "now": "in work",
                                                    "todo": "to come"}[how]))
        self.setAccessibleName("Design steps")
        self.setAccessibleDescription(", ".join(said))
        flow = _kit("p2p_flow")
        words = flow.minutes(elapsed_s) if elapsed_s is not None else ""
        if done:
            self.time.setText(DONE % words if words else DONE_PLAIN)
        else:
            self.time.setText(words if (busy or elapsed_s) else "")
        waiting = bool(state.get("waiting")) and not busy
        self.note.setText(WAITING if waiting else "")
        self.note.setVisible(waiting)
        # pausing makes sense while a step is in work and another follows
        last = cur is not None and cur >= len(self.steps) - 1
        self.pause.setVisible(not done and not waiting and cur is not None
                              and cur >= 1 and not last)
        self.show()
