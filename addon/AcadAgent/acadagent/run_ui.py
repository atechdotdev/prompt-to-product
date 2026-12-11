"""run_ui - the run header: where a product's design stands (R1733).

A strip between the chat's head and its messages, shown for a product that
has a plan:

    Plan  >  Form  >  Build  >  Finish          12 min
    [ ] Pause after this step

when the run stopped before its end (Stop, or the app was closed):

    Plan  >  Form  >  Build  >  Finish
    Stopped in Build.                           [ Go on ]

and, when the last step is done:

    Plan  >  Form  >  Build  >  Finish          Done in 27 min
    Next: print it and put it together.         [ Make it... ]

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
#: R1744: a run that stopped before its end
STOPPED = "Stopped in %s."
STEP_BUILT = "%s is built. %s is next."
GO_ON = "Go on"
GO_ON_TIP = "Take the design up again where it stopped"
#: R1738: the finished run's next step, always in reach
NEXT = "Next: print it and put it together."
MAKE = "Make it\u2026"
MAKE_TIP = ("From the design to the product in hand: the parts to print, "
            "the assembly steps, the wiring and the firmware")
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
    make_it = QtCore.Signal()
    go_on = QtCore.Signal()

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
        # R1738: the finished run's next step
        self.next_row = QtWidgets.QWidget()
        nrow = QtWidgets.QHBoxLayout(self.next_row)
        nrow.setContentsMargins(0, 2, 0, 0)
        nrow.setSpacing(8)
        self.next = QtWidgets.QLabel(NEXT)
        self.next.setObjectName("RunTime")
        self.next.setWordWrap(True)
        nrow.addWidget(self.next, 1)
        self.make = style.button(MAKE, "primary", "sm", tip=MAKE_TIP, name="RunMake")
        self.make.setAccessibleName("Make it")
        self.make.clicked.connect(self.make_it.emit)
        nrow.addWidget(self.make, 0, QtCore.Qt.AlignVCenter)
        self.next_row.hide()
        lay.addWidget(self.next_row)
        # R1744: a stopped run
        self.stop_row = QtWidgets.QWidget()
        srow = QtWidgets.QHBoxLayout(self.stop_row)
        srow.setContentsMargins(0, 2, 0, 0)
        srow.setSpacing(8)
        self.stopped = QtWidgets.QLabel("")
        self.stopped.setObjectName("RunTime")
        self.stopped.setWordWrap(True)
        srow.addWidget(self.stopped, 1)
        self.resume = style.button(GO_ON, "secondary", "sm", tip=GO_ON_TIP,
                                   name="RunGoOn")
        self.resume.clicked.connect(self.go_on.emit)
        srow.addWidget(self.resume, 0, QtCore.Qt.AlignVCenter)
        self.stop_row.hide()
        lay.addWidget(self.stop_row)
        self.pause = QtWidgets.QCheckBox(PAUSE)
        self.pause.setObjectName("RunPause")
        self.pause.setToolTip(PAUSE_TIP)
        self.pause.setCursor(QtCore.Qt.PointingHandCursor)
        self.pause.toggled.connect(self.pause_changed.emit)
        lay.addWidget(self.pause)
        self._names = names
        self.hide()

    def pause_wanted(self):
        # the tick counts whether or not the switch is on screen: it is
        # only shown while a step is in work, and it is asked for when
        # that step has ended
        return self.pause.isChecked()

    def clear_pause(self):
        self.pause.blockSignals(True)
        self.pause.setChecked(False)
        self.pause.blockSignals(False)

    def refresh(self, state, elapsed_s=None, busy=False, makeable=True,
                stopped=None):
        """Draw `state` (p2p_flow.run_state). elapsed_s: the run's seconds
        so far, or None when it is not known. makeable: False when the
        finished design is not the one on screen (no Make it then).
        stopped: None, or "work" (the step in work was interrupted) or
        "built" (it is built and the next was never started): the run can
        be taken up again with Go on."""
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
        # ... and only then is there something to pause: not while the
        # look check or a notice waits, not for a run that stands still
        can_pause = not done and not waiting and cur is not None \
            and cur >= 1 and not last
        self.pause.setVisible(can_pause and bool(busy))
        if not can_pause and self.pause.isChecked():
            self.clear_pause()
        self.next_row.setVisible(done and not busy and bool(makeable))
        can = bool(stopped) and not busy and not done and not waiting \
            and cur is not None and cur >= 1
        if can:
            name = self._names[cur]
            if stopped == "built" and cur + 1 < len(self._names):
                self.stopped.setText(STEP_BUILT % (name, self._names[cur + 1]))
            else:
                self.stopped.setText(STOPPED % name)
        self.stop_row.setVisible(can)
        if can:
            self.pause.hide()
        self.show()
