"""setup_ui - the "Set up Prompt2Product" window (R1470).

One step per thing the app needs, in this order: the AI engine, the
sign-in, the design sandbox, your style, updates, and a summary. "Optional
extras" (the SDK, USB access, the applications menu) opens only from the
summary and from Settings, so a beginner never meets them first.

    open_setup()            one window at a time, at the first failing step
    open_setup("signin")    at that step
    should_show_setup(cfg, env, checks)   the start-up decision (7.1)

RULES (SPEC-packaging 7)
    Nothing is installed and no sign-in starts without a click; the page
    shows the exact command first. The app never runs sudo or pkexec: an
    admin command is shown and copied, and runs in the person's own
    terminal. Success is judged by measuring again (setup_check), never by
    a program's output. Checks run on CheckWorker threads; settings are
    written only on the GUI thread. EVENTS.changed tells the chat that the
    engine, the sign-in or the sandbox changed, so it stops saying "not
    installed" after setup worked.

The Claude Code installer: INSTALL_MODE says how "Install" runs it.
"embedded" runs it in the window's own terminal (set because the
measurement gate, tests/live_real_installer_r1473.py, passed in a throwaway
container); "external" opens the person's own terminal with the command.
"""
import importlib
import os
import re
import shutil
import sys
import time

from PySide6 import QtCore, QtGui, QtWidgets

from . import claude_cli, setup_chips, setup_check, style
from .setup_check import MISSING, PASS, SKIPPED, UNKNOWN

TITLE = setup_chips.TITLE
#: How "Install Claude Code" runs the official installer. Tests replace it.
INSTALL_ARGV = {"claude": ["/bin/bash", "-c", claude_cli.INSTALL_COMMAND]}
#: "embedded": the window's own terminal; "external": the person's own one.
#: MEASURED 2026-11-29 by live_real_installer_r1473 (ATECH_LIVE_INSTALL=1, in
#: a throwaway Ubuntu 24.04 container, HOME=/tmp/h): the real installer
#: ended with exit 0 after 14.2 s in the app's TERM=dumb pty, longest gap
#: between two outputs 12.5 s, and find_claude() then found
#: ~/.local/bin/claude answering "2.1.332 (Claude Code)". So "embedded".
INSTALL_MODE = "embedded"
#: Silence watchdogs (s): a hint, nothing is stopped. Install: max(45,
#: measured longest gap 12.5 + 15), at most 120.
INSTALL_QUIET_S = 45
SIGNIN_QUIET_S = 120
#: Re-check while the sign-in runs, or while an outside terminal installs.
POLL_MS = 3000
EXTERNAL_POLL_S = 600
#: At most one re-check per this many seconds on window activation.
ACTIVATE_GAP_S = 3.0
#: Stop: Ctrl-C first, then the session is closed this long after.
STOP_GRACE_MS = 3000
#: How long a Copy button says "Copied".
COPIED_MS = 2000
#: R1480: what a page says when no terminal program could be opened.
NO_TERMINAL = ("No terminal program was found. Open a terminal yourself, paste "
               "the command, and press Enter.")
URL_RE = re.compile(r"https://[^\s\"'<>]+")

#: The automatic sequence (7.3); "tools" opens only on request.
AUTO_STEPS = ("engine", "signin", "sandbox", "style", "updates", "done")
# "AI engine sign-in", not "Sign in": the main window's "Sign in" is the
# Atech account, a different thing (final review: two-sign-ins).
STEP_NAMES = {"engine": "AI engine", "signin": "AI engine sign-in",
              "sandbox": "Design sandbox", "style": "Your style",
              "updates": "Updates", "done": "Summary",
              "tools": "Optional extras"}
#: Skip remembers these (setup.skipped); the other steps just move on.
SKIPPABLE = ("engine", "signin", "sandbox")
#: The checks whose change EVENTS.changed reports.
WATCHED = ("engine", "signin", "sandbox")
TOOLS = ("sdk", "serial", "desktop_entry")
#: The rail dot's token per state.
DOT_TOKEN = {"pass": "ok", "missing": "fail", "unknown": "warn",
             "skipped": "muted"}
STATE_WORDS = {PASS: "Ready", MISSING: "Missing", SKIPPED: "Skipped",
               UNKNOWN: "Could not tell"}
#: R1480: what a status row says, one plain sentence per check and state
#: (not "Signed in: Missing"). A check not named here uses its noun.
STATUS_TEXT = {
    "signin": {PASS: "Signed in.", MISSING: "Not signed in.",
               SKIPPED: "Sign in after the AI engine is installed.",
               UNKNOWN: "The app could not tell if you are signed in."},
}
STATUS_NOUN = {"engine": "The AI engine", "freecadcmd": "FreeCAD",
               "sandbox": "The design sandbox", "fuse": "AppImage support",
               "desktop_entry": "The applications menu entry",
               "sdk": "The Atech SDK", "serial": "USB board access"}
STATE_ROLE = {PASS: "ok", MISSING: "fail", UNKNOWN: "warn",
              SKIPPED: "secondary", None: "secondary"}

_LIVE = set()        # running CheckWorkers, held until finished (R20)
_OPEN = []           # the open SetupDialog (one at a time)


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent setup] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


class _Events(QtCore.QObject):
    #: a check id ("engine", "signin", "sandbox") whose state changed, or "done"
    changed = QtCore.Signal(str)


EVENTS = _Events()


def _refuse_admin(argv):
    """ValueError when a command would run sudo or pkexec (never)."""
    from . import ext_terminal
    ext_terminal._check(argv)


def _home():
    return os.environ.get("HOME") or os.path.expanduser("~")


def _has_downloader():
    """The Claude Code installer is fetched with curl (or wget)."""
    return bool(shutil.which("curl") or shutil.which("wget"))


def status_text(c):
    """The status row's sentence for check `c` (R1480)."""
    words = STATUS_TEXT.get(c.id)
    if words and c.state in words:
        return words[c.state]
    noun = STATUS_NOUN.get(c.id) or c.title
    low = noun[0].lower() + noun[1:] if noun.startswith("The ") else noun
    return {PASS: "%s is ready." % noun,
            MISSING: "%s is not ready." % noun,
            SKIPPED: "%s was skipped." % noun,
            UNKNOWN: "The app could not check %s." % low}.get(
                c.state, "%s: %s" % (c.title, STATE_WORDS.get(c.state, c.state)))


def state_key(state):
    return {PASS: "pass", MISSING: "missing", SKIPPED: "skipped",
            UNKNOWN: "unknown"}.get(state, "")


# -------------------------------------------------------------- decisions
def should_show_setup(cfg, env, checks):
    """Open the window by itself at start-up? ATECH_SETUP=1 yes; =0 or
    offscreen no; never again once setup was finished (a later problem is
    shown by the Home chip and the chat); else yes when a required check
    is MISSING and the person did not skip that step. UNKNOWN never opens
    it."""
    env = os.environ if env is None else env
    flag = (env.get("ATECH_SETUP") or "").strip()
    if flag == "1":
        return True
    if flag == "0" or setup_chips.offscreen(env):
        return False
    st = setup_chips.setup_state(cfg or {})
    if st["finished"]:
        return False
    skipped = set(st["skipped"])
    return any(c.required and c.state == MISSING and c.id not in skipped
               for c in checks or ())


def first_failing(checks, steps=AUTO_STEPS):
    """The first step of `steps` whose check is MISSING (or SKIPPED, which
    follows a missing engine), else "done"."""
    by = {c.id: c for c in checks or ()}
    for sid in steps:
        c = by.get(sid)
        if c is not None and c.state in (MISSING, SKIPPED):
            return sid
    return "done"


def login_argv(engine, exe, console=False):
    """[exe] + the engine's sign-in arguments (+ ["--console"]: pay per
    use with an Anthropic Console account, Claude Code only)."""
    from . import engine as eng
    mod = eng.cli(engine)
    argv = [exe] + list(mod.login_args(exe))
    if console:
        argv.append("--console")
    return argv


def style_picker_class():
    """STYLE-4's TastePicker (INT-C3), or None: any problem importing it
    hides the "Your style" step (logged, never an error)."""
    try:
        mod = importlib.import_module("acadagent.style_ui")
    except Exception as exc:                           # noqa: BLE001
        _log("style step hidden: %r" % (exc,))
        return None
    cls = getattr(mod, "TastePicker", None)
    return cls if isinstance(cls, type) else None


# ---------------------------------------------------------------- workers
class CheckWorker(QtCore.QThread):
    """setup_check.run_checks(ids, engine=engine, deep=True) off the GUI
    thread; `done` carries the list of Check. `choices` adds
    engine_choices() (one check per CLI engine). An exception becomes one
    UNKNOWN check per id. Writes nothing."""

    done = QtCore.Signal(object)

    def __init__(self, ids=None, engine=None, choices=False):
        super().__init__()
        self.ids = tuple(ids) if ids else None
        self.engine = engine
        self.choices = bool(choices)
        self.tag = None
        self.result = None
        _LIVE.add(self)
        self.finished.connect(lambda w=self: _LIVE.discard(w))

    def run(self):
        try:
            out = setup_check.run_checks(self.ids, engine=self.engine, deep=True)
        except Exception as exc:                       # noqa: BLE001
            out = [setup_check._broken(i, exc)
                   for i in (self.ids or setup_check.ORDER)]
        if self.choices:
            try:
                out = list(out) + setup_check.engine_choices(deep=True)
            except Exception as exc:                   # noqa: BLE001
                _log("engine choices: %r" % (exc,))
        self.result = out
        self.done.emit(out)


def shutdown(timeout_ms=20000):
    """Stop any running setup job and wait for every CheckWorker. True when
    nothing is left running."""
    for d in list(_OPEN):
        try:
            d._closed = True        # no re-check after the stop: the app is quitting
            d.stop_job(now=True)
        except RuntimeError:
            pass
    end = time.monotonic() + timeout_ms / 1000.0
    for w in list(_LIVE):
        left = max(0, int((end - time.monotonic()) * 1000))
        try:
            w.wait(left)
        except RuntimeError:
            pass
    return not any(w.isRunning() for w in list(_LIVE))


# --------------------------------------------------------- building blocks
def dot_icon(state, size=10):
    """A round dot in the state's token colour (QPainter: style.PATHS has
    no dot)."""
    t = style.tokens()
    dpr = 2.0
    pm = QtGui.QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    try:
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        token = DOT_TOKEN.get(state)
        if token:
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(QtGui.QColor(t[token]))
            p.drawEllipse(QtCore.QRectF(1, 1, size - 2, size - 2))
        else:
            pen = QtGui.QPen(QtGui.QColor(t["line_strong"]))
            pen.setWidthF(1.5)
            p.setPen(pen)
            p.setBrush(QtCore.Qt.NoBrush)
            p.drawEllipse(QtCore.QRectF(1.5, 1.5, size - 3, size - 3))
    finally:
        p.end()
    return QtGui.QIcon(pm)


def label(text="", role="body", name="SuLine", parent=None, wrap=True):
    lab = QtWidgets.QLabel(text, parent)
    lab.setObjectName(name)
    lab.setProperty("textRole", role)
    lab.setWordWrap(wrap)
    return lab


def link(text, name, url=None, parent=None, on_click=None):
    """A quiet text button that opens `url` (or runs on_click)."""
    if on_click is None:
        on_click = lambda: setup_chips._open_url(url)  # noqa: E731
    return style.button(text, variant="quiet", size="sm", parent=parent, name=name,
                        on_click=on_click)


class StatusRow(QtWidgets.QFrame):
    """#SuStatus: a dot, a state line (#SuStatusText) and the detail
    (#SuStatusDetail, selectable)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SuStatus")
        self.setProperty("state", "")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(10)
        self.dot = QtWidgets.QLabel(self)
        self.dot.setObjectName("SuStatusDot")
        self.dot.setFixedSize(12, 12)
        row.addWidget(self.dot, 0, QtCore.Qt.AlignTop)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(2)
        self.text = label("", "body", "SuStatusText", self)
        self.detail = label("", "secondary", "SuStatusDetail", self)
        self.detail.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        col.addWidget(self.text)
        col.addWidget(self.detail)
        row.addLayout(col, 1)
        self.state = None
        self.set(None, "Checking…")

    def set(self, state, text, detail=""):
        detail = shown_detail(detail)
        if (detail or "").strip() == (text or "").strip():
            detail = ""                 # R1480: "Not signed in." once, not twice
        self.state = state
        key = state_key(state)
        self.setProperty("state", key)
        self.text.setText(text)
        self.text.setProperty("textRole", STATE_ROLE.get(state, "secondary"))
        self.detail.setText(detail or "")
        self.detail.setVisible(bool(detail))
        self.dot.setPixmap(dot_icon(key).pixmap(10, 10))
        for w in (self, self.text):
            w.style().unpolish(w)
            w.style().polish(w)

    def set_check(self, c, text=None):
        if c is None:
            self.set(None, text or "Checking…")
        else:
            self.set(c.state, text or status_text(c), c.detail)


#: a path inside the mounted app, as setup_check.tilde writes it for the
#: paste-able report ("<image>/usr/bin/freecadcmd")
_IN_IMAGE = re.compile(r"(\bat )?<image>\S*?(?=[.,;:]?(?:\s|$))")


def shown_detail(detail):
    """A check's detail as the window shows it: a path inside the app
    (<image>/..., a stand-in meant for the report, and a folder that
    changes on every start anyway) reads "inside the app"."""
    return _IN_IMAGE.sub("inside the app", detail or "")


class CommandBox(QtWidgets.QFrame):
    """#SuCmd: the exact command (#SuCode, selectable) and #SuCopy."""

    def __init__(self, command="", parent=None):
        super().__init__(parent)
        self.setObjectName("SuCmd")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(12, 6, 6, 6)
        row.setSpacing(8)
        self.code = QtWidgets.QLabel(command, self)
        self.code.setObjectName("SuCode")
        self.code.setProperty("codeText", "true")
        self.code.setWordWrap(True)
        self.code.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        row.addWidget(self.code, 1)
        self.copy = style.button("Copy", variant="secondary", size="sm", parent=self,
                                 name="SuCopy", on_click=self._copy)
        row.addWidget(self.copy, 0, QtCore.Qt.AlignTop)

    def set_command(self, text):
        self.code.setText(text or "")
        self.setVisible(bool(text))

    def _copy(self):
        setup_chips._copy(self.code.text())
        self.copy.setText("Copied")
        QtCore.QTimer.singleShot(COPIED_MS, self._copied)

    def _copied(self):
        if setup_chips._alive(self):
            self.copy.setText("Copy")


class TermPane(QtWidgets.QFrame):
    """#SuTerm: hidden until a job starts; then "Output", the job's
    terminal.TerminalWidget, and the quiet hint #SuQuiet."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SuTerm")
        self.lay = QtWidgets.QVBoxLayout(self)
        self.lay.setContentsMargins(10, 8, 10, 10)
        self.lay.setSpacing(6)
        self.lay.addWidget(label("Output", "section", "SuTermTitle", self, wrap=False))
        self.quiet = label("", "warn", "SuQuiet", self)
        self.quiet.hide()
        self.lay.addWidget(self.quiet)
        self.term = None
        self.hide()

    def attach(self, term):
        if self.term is not None and setup_chips._alive(self.term):
            self.lay.removeWidget(self.term)
            self.term.deleteLater()
        self.term = term
        term.setParent(self)
        term.setMinimumHeight(160)
        self.lay.insertWidget(1, term, 1)
        self.quiet.hide()
        self.show()


class SetupPage(QtWidgets.QWidget):
    """One step: a title (#SuTitle), a line (#SuLine) and the step's own
    blocks, inside a scroll area so the window fits 1280x720."""

    def __init__(self, dlg, sid, title, line):
        super().__init__()
        self.dlg = dlg
        self.sid = sid
        self.setObjectName("SuPage_" + sid)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QtWidgets.QScrollArea(self)
        self.scroll.setObjectName("SuScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        body = QtWidgets.QWidget()
        body.setObjectName("SuPageBody")
        self.lay = QtWidgets.QVBoxLayout(body)
        self.lay.setContentsMargins(32, 28, 32, 24)
        self.lay.setSpacing(12)
        self.title = label(title, "title", "SuTitle", body, wrap=True)
        self.line = label(line, "body", "SuLine", body)
        self.lay.addWidget(self.title)
        self.lay.addWidget(self.line)
        self.scroll.setWidget(body)
        outer.addWidget(self.scroll)
        self.body = body

    def add(self, w):
        self.lay.addWidget(w)
        return w

    def actions(self):
        box = QtWidgets.QWidget(self.body)
        box.setObjectName("SuActions")
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addStretch(1)
        box.row = row
        return box

    def add_button(self, box, text, name, variant="secondary", on_click=None):
        b = style.button(text, variant=variant, parent=box, name=name, on_click=on_click)
        box.row.insertWidget(box.row.count() - 1, b)
        return b

    def finish(self):
        self.lay.addStretch(1)

    # hooks
    def refresh(self):
        pass

    def on_next(self):
        """Called before moving on from this page. False stays."""
        return True

    def on_skip(self):
        pass

    def next_label(self):
        return "Next"

    def set_busy(self, busy):
        for box in self.findChildren(QtWidgets.QWidget, "SuActions"):
            box.setEnabled(not busy)


# ------------------------------------------------------------------ pages
class EnginePage(SetupPage):
    def __init__(self, dlg):
        super().__init__(dlg, "engine", "Choose the AI engine",
                         "The chat runs on an AI engine that you install on this "
                         "computer. Claude Code is the one we test most. Nothing is "
                         "installed without your click.")
        from . import engine as eng
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(True)
        self.cards = {}
        self.card_state = {}
        current = eng.current()
        self.start_engine = current if current in eng.CLI_ENGINES else eng.CLAUDE
        # R1480: a developer engine (ATECH_DEV_ENGINES=1) has no card here.
        # Then no card starts checked, and Next keeps that engine unless
        # the person picks a card.
        self.dev_engine = None if current in eng.CLI_ENGINES else current
        self.user_picked = False
        for name, title, _desc in eng.ENGINES:
            if name not in eng.CLI_ENGINES:
                continue
            box = QtWidgets.QFrame(self.body)
            box.setObjectName("SuEngineCardBox")
            col = QtWidgets.QVBoxLayout(box)
            col.setContentsMargins(12, 10, 12, 10)
            col.setSpacing(4)
            top = QtWidgets.QHBoxLayout()
            rb = QtWidgets.QRadioButton(title, box)
            rb.setObjectName("SuEngineCard_" + name)
            top.addWidget(rb, 1)
            st = label("Checking…", "secondary", "SuEngineState", box, wrap=False)
            top.addWidget(st)
            col.addLayout(top)
            if name == eng.CLAUDE:
                col.addWidget(label(
                    "Claude Code needs a paid Claude plan, such as Pro or Max, or "
                    "an Anthropic Console account that pays per use.",
                    "secondary", "SuPlanNote", box))
                plans = QtWidgets.QHBoxLayout()
                plans.addWidget(link("Which plans include it", "SuPlans",
                                     claude_cli.INSTALL_URL, box))
                plans.addStretch(1)
                col.addLayout(plans)
            self.group.addButton(rb)
            rb.toggled.connect(lambda on, n=name: on and self._picked(n))
            self.cards[name] = rb
            self.card_state[name] = st
            self.add(box)
            if name == self.start_engine and self.dev_engine is None:
                rb.setChecked(True)
        self.dev_note = self.add(label("", "secondary", "SuDevEngine", self.body))
        if self.dev_engine is not None:
            title = dict((e[0], e[1]) for e in eng.ENGINES).get(self.dev_engine,
                                                                 self.dev_engine)
            self.dev_note.setText("You use the developer engine %s. Pick an engine "
                                  "here only if you want to change it." % title)
        self.dev_note.setVisible(self.dev_engine is not None)
        self.status = self.add(StatusRow(self.body))
        self.curl_status = self.add(StatusRow(self.body))
        self.curl_status.setObjectName("SuCurl")
        self.curl_cmd = self.add(CommandBox("", self.body))
        self.cmd = self.add(CommandBox("", self.body))
        self.note = self.add(label("", "secondary", "SuInstallNote", self.body))
        self.how = self.add(label("", "body", "SuInstallHow", self.body))
        box = self.add(self.actions())
        self.btn_install = self.add_button(box, self.install_text(), "SuInstall", "secondary",
                                       self.install)
        self.btn_url = self.add_button(box, "Open the setup page", "SuOpenUrl", "quiet",
                                   self._open_url)
        self.btn_recheck = self.add_button(box, "Check again", "SuRecheck", "secondary",
                                       lambda: self.dlg.recheck())
        box2 = self.add(self.actions())
        self.btn_choose = self.add_button(box2, "It is installed somewhere else…",
                                      "SuChoose", "quiet", self.choose)
        self.btn_clear = self.add_button(box2, "Forget that path", "SuClearPath", "quiet",
                                     self.clear_path)
        self.term = self.add(TermPane(self.body))
        self.installed_now = False
        self.external_failed = False
        self.finish()

    @staticmethod
    def install_text():
        return ("Install it for me" if INSTALL_MODE == "embedded"
                else "Install in a terminal window")

    def _picked(self, name):
        if hasattr(self, "dev_note"):           # not while the page is built
            self.user_picked = True
            self.dev_note.hide()
        self.refresh()

    def chosen(self):
        for name, rb in self.cards.items():
            if rb.isChecked():
                return name
        return self.start_engine

    def check_for(self, name):
        """The newest engine check for `name`: the "engine" check when it is
        the selected engine (every re-check measures it), else the
        engine_choices() one."""
        from . import engine as eng
        c = self.dlg.check("engine") if name == eng.current() else None
        if c is None:
            c = self.dlg.check("engine:" + name)
        if c is not None:
            c = c._replace(id="engine")
        return c

    def command(self, name):
        argv = INSTALL_ARGV.get(name)
        if argv and len(argv) >= 3 and argv[1] == "-c":
            return argv[2]
        act = setup_check.INSTALL_ACTIONS.get(name)
        return act.command if act else ""

    def refresh(self):
        from . import engine as eng
        if not hasattr(self, "term"):
            return                      # a card toggled while the page is built
        for name, st in self.card_state.items():
            c = self.check_for(name)
            if c is None:
                st.setText("Checking…")
            elif c.state == PASS:
                st.setText("Found: %s" % setup_check.short_version(
                    c.detail.split(",", 1)[0]))
            elif c.state == MISSING:
                st.setText("Not installed")
            else:
                st.setText("Could not tell")
        name = self.chosen()
        mod = eng.cli(name)
        c = self.check_for(name)
        if c is not None and c.state == PASS and self.installed_now and name == eng.CLAUDE:
            self.status.set(PASS, "Claude Code %s is installed." % setup_check.short_version(
                c.detail.split(",", 1)[0]), c.detail)
        elif c is not None:
            self.status.set_check(c)
        else:
            self.status.set(None, "Checking…")
        missing = c is not None and c.state == MISSING
        act = setup_check.INSTALL_ACTIONS.get(name)
        runnable = bool(act and act.runnable and name in INSTALL_ARGV)
        need_curl = missing and runnable and not _has_downloader()
        self.curl_status.setVisible(need_curl)
        if need_curl:
            from . import distro
            self.curl_status.set(MISSING, "The installer needs curl.")
            self.curl_cmd.set_command(distro.install_command("curl"))
        else:
            self.curl_cmd.set_command("")
        self.cmd.set_command(self.command(name) if missing else "")
        self.note.setText(act.note if (missing and act) else "")
        self.note.setVisible(bool(missing and act))
        show_install = missing and runnable and not need_curl and not self.external_failed
        self.btn_install.setText(self.install_text())
        self.btn_install.setVisible(show_install)
        if self.external_failed and missing:
            self.how.setText("Open a terminal yourself, paste the command, and press Enter.")
        elif show_install and INSTALL_MODE != "embedded":
            self.how.setText("A terminal window opens and runs the command above. Come "
                             "back here when it says it is done.")
        elif missing and not runnable:
            self.how.setText("Run the command in a terminal, then press Check again.")
        else:
            self.how.setText("")
        self.how.setVisible(bool(self.how.text()))
        self.btn_url.setVisible(missing)
        self.btn_recheck.setVisible(c is None or c.state != PASS)
        self.btn_choose.setVisible(c is not None and c.state != PASS)
        self.btn_clear.setVisible(bool(mod.configured_path()) and missing)

    def next_label(self):
        c = self.check_for(self.chosen())
        if self.installed_now and c is not None and c.state == PASS and \
                "signin" in self.dlg.shown_steps():
            return "Next: sign in"
        return "Next"

    def on_next(self):
        from . import engine as eng
        if self.dev_engine is not None and not self.user_picked:
            return True                 # R1480: keep the developer engine
        name = self.chosen()
        if name != eng.current():
            eng.select(name)
            self.dlg.recheck()
        return True

    def install(self):
        name = self.chosen()
        argv = list(INSTALL_ARGV[name])
        if INSTALL_MODE == "embedded":
            self.dlg.start_job("install", argv, self, INSTALL_QUIET_S)
            return
        from . import ext_terminal
        cmd = self.command(name)
        ext = ["/bin/bash", "-c",
               cmd + "; echo; echo 'Done. You can close this window.'; read -r _"]
        _refuse_admin(ext)
        ok = False
        try:
            ok = ext_terminal.open_external(ext)
        except Exception as exc:                       # noqa: BLE001
            _log("open terminal: %r" % (exc,))
        if ok:
            self.installed_now = True
            self.status.set(None, "Installing in a terminal window…",
                            "This page checks again every few seconds.")
            self.dlg.start_external_poll()
        else:
            self.external_failed = True
            self.refresh()

    def after_job(self, kind, code):
        if kind != "install":
            return
        self.installed_now = True

    def after_check(self, after):
        if not after or after[0] != "install":
            return
        c = self.check_for(self.chosen())
        code = after[1]
        if c is None or c.state == PASS:
            return
        if code not in (None, 0):
            self.status.set(MISSING, "The installer stopped with exit code %s. The "
                            "output above says why." % code, c.detail)
        else:
            self.status.set(MISSING, "The installer finished, but the app cannot find "
                            "Claude Code. Choose the program, or open a new terminal "
                            "and run claude --version.", c.detail)

    def _open_url(self):
        act = setup_check.INSTALL_ACTIONS.get(self.chosen())
        if act:
            setup_chips._open_url(act.url)

    def choose(self):
        from . import engine as eng, settings
        mod = eng.cli(self.chosen())
        path, _f = QtWidgets.QFileDialog.getOpenFileName(
            self, "Choose the %s program" % mod.PRODUCT, _home())
        if path:
            settings.update(**{mod.PATH_KEY: path})
            self.dlg.recheck()

    def clear_path(self):
        from . import engine as eng, settings
        mod = eng.cli(self.chosen())
        settings.update(**{mod.PATH_KEY: ""})
        self.dlg.recheck()


class SigninPage(SetupPage):
    #: The page names the engine being signed in to, never the app: the
    #: app itself needs no sign-in (final review: two-sign-ins).
    TITLE = "Sign in to %s"
    LINE = "%s needs you to sign in once. Your browser opens the sign-in page."

    def __init__(self, dlg):
        product = self._product()
        super().__init__(dlg, "signin", self.TITLE % product, self.LINE % product)
        self.status = self.add(StatusRow(self.body))
        self.hint = self.add(label("", "body", "SuSigninHint", self.body))
        box = self.add(self.actions())
        self.btn_signin = self.add_button(box, "Sign in", "SuSignIn", "primary", self.sign_in)
        self.btn_terminal = self.add_button(box, "Open a terminal", "SuOpenTerminal",
                                        "secondary", self.open_terminal)
        self.btn_recheck = self.add_button(box, "Check again", "SuRecheck", "secondary",
                                       lambda: self.dlg.recheck())
        # While the sign-in runs (the actions row is disabled then): the
        # sign-in page and the code the browser shows.
        live = self.add(self.actions())
        live.setObjectName("SuSigninLive")
        self.btn_open = self.add_button(live, "Open the sign-in page", "SuOpenSignin",
                                    "secondary", self.open_signin)
        self.live_row = live
        live.hide()
        code = QtWidgets.QWidget(self.body)
        code.setObjectName("SuCodeRow")
        code.setProperty("atech", "true")
        crow = QtWidgets.QHBoxLayout(code)
        crow.setContentsMargins(0, 0, 0, 0)
        crow.setSpacing(8)
        self.code_input = QtWidgets.QLineEdit(code)
        self.code_input.setObjectName("SuCodeInput")
        self.code_input.setPlaceholderText("Paste the code from the browser here")
        self.code_input.returnPressed.connect(self.send_code)
        crow.addWidget(self.code_input, 1)
        self.btn_send = style.button("Send", variant="secondary", parent=code,
                                     name="SuSendCode", on_click=self.send_code)
        crow.addWidget(self.btn_send)
        self.code_row = self.add(code)
        code.hide()
        row = QtWidgets.QHBoxLayout()
        self.btn_console = link("Pay per use with an Anthropic Console account instead",
                                "SuConsole", parent=self.body,
                                on_click=lambda: self.sign_in(console=True))
        row.addWidget(self.btn_console)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.term = self.add(TermPane(self.body))
        self.url = ""
        self._buf = ""
        self.no_terminal = ""
        self.finish()

    def _engine(self):
        from . import engine as eng
        return eng.current()

    def _product(self):
        """The engine's own name ("Claude Code", "Codex", ...)."""
        try:
            from . import engine as eng
            return eng.cli(self._engine()).PRODUCT
        except Exception:                              # noqa: BLE001
            return claude_cli.PRODUCT                  # the default engine

    def refresh(self):
        from . import engine as eng
        name = self._engine()
        product = self._product()
        self.title.setText(self.TITLE % product)
        self.line.setText(self.LINE % product)
        c = self.dlg.check("signin")
        busy = self.dlg.job_kind() == "signin"
        self.status.set_check(c)
        hint = ""
        sign_in = terminal = console = False
        term_text = "Open a terminal"
        if c is None:
            pass
        elif c.state == PASS:
            self.status.set(PASS, "Signed in.", c.detail)
        elif c.state == SKIPPED:
            self.status.set(SKIPPED, "Install the AI engine first.")
        else:
            claude = name == eng.CLAUDE
            runnable = c.runnable or (claude and self._login_cached())
            if claude and runnable:
                sign_in = console = True
            elif claude:
                hint = "This Claude Code is older. Open a terminal, run claude, then type /login."
                terminal = True
            else:
                terminal = True
                term_text = "Open a terminal and sign in"
            if c.state == UNKNOWN:
                hint = ("The app could not tell if you are signed in. You can go on. "
                        "The chat tells you if it is a problem.")
            elif self.dlg.last_after == ("signin",) and c.state == MISSING:
                self.status.set(MISSING, "Not signed in yet. Try again.", c.detail)
            if terminal and self.no_terminal:
                hint = self.no_terminal
                terminal = False
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        self.btn_signin.setVisible(sign_in and not busy)
        self.btn_console.setVisible(console and not busy)
        self.btn_terminal.setText(term_text)
        self.btn_terminal.setVisible(terminal)
        self.btn_recheck.setVisible(c is None or c.state != PASS)
        live = busy and bool(self.url)
        self.live_row.setVisible(live)
        self.code_row.setVisible(live)

    def _login_cached(self):
        exe = claude_cli.find_claude()
        return bool(exe and claude_cli._LOGIN.get(exe))

    def _exe(self):
        from . import engine as eng
        return eng.cli(self._engine()).find()

    def sign_in(self, console=False):
        exe = self._exe()
        if not exe:
            self.dlg.recheck()
            return
        self.url = ""
        self._buf = ""
        argv = login_argv(self._engine(), exe, console=console)
        self.dlg.start_job("signin", argv, self, SIGNIN_QUIET_S)
        self.refresh()

    def on_output(self, text):
        if self.url:
            return
        self._buf = (self._buf + text)[-4000:]
        for m in URL_RE.finditer(self._buf):
            if m.end() < len(self._buf):      # the whole address has arrived
                self.url = m.group(0)
                self.refresh()
                self.code_input.setFocus()
                break

    def open_signin(self):
        if self.url:
            setup_chips._open_url(self.url)

    def send_code(self):
        code = self.code_input.text().strip()
        if not code:
            return
        self.code_input.clear()
        self.dlg.job_write(code + "\n")

    def open_terminal(self):
        from . import engine as eng, ext_terminal
        name = self._engine()
        exe = self._exe()
        if not exe:
            return
        cmd = [exe] if name == eng.CLAUDE else [exe] + list(eng.cli(name).login_args(exe))
        ok = False
        try:
            ok = ext_terminal.open_external(cmd)
        except Exception as exc:                       # noqa: BLE001
            _log("open terminal: %r" % (exc,))
        if not ok:
            # R1480: say so, and what to type, instead of doing nothing
            shown = " ".join([os.path.basename(exe)] + cmd[1:])
            self.no_terminal = ("No terminal program was found. Open a terminal "
                                "yourself and run %s." % shown)
            if name == eng.CLAUDE:
                self.no_terminal += " Then type /login."
            self.refresh()
            return
        self.no_terminal = ""
        self.dlg.start_external_poll()

    def after_job(self, kind, code):
        if kind == "signin":
            self.url = ""


class SandboxPage(SetupPage):
    def __init__(self, dlg):
        super().__init__(dlg, "sandbox", "Design sandbox",
                         "Design scripts run in a sandbox, so they cannot read your "
                         "files or use the network.")
        self.status = self.add(StatusRow(self.body))
        self.cmd = self.add(CommandBox("", self.body))
        self.hint = self.add(label("", "body", "SuSandboxHint", self.body))
        box = self.add(self.actions())
        self.btn_why = self.add_button(box, "Why is it blocked?", "SuWhy", "quiet", self.why)
        self.btn_terminal = self.add_button(box, "Open a terminal", "SuOpenTerminal",
                                        "secondary", self.open_terminal)
        self.btn_recheck = self.add_button(box, "Check again", "SuRecheck", "secondary",
                                       lambda: self.dlg.recheck())
        self.no_terminal = False
        self.finish()

    def refresh(self):
        c = self.dlg.check("sandbox")
        self.status.set_check(c)
        missing = c is not None and c.state == MISSING
        blocked = missing and not c.fix_command and "blocked" in c.detail
        self.cmd.set_command(c.fix_command if missing else "")
        if missing and c.fix_command and self.no_terminal:
            hint = NO_TERMINAL + " It asks for your password there. Then press Check again."
        elif missing and c.fix_command:
            hint = ("Run it in a terminal. It asks for your password there. Then press "
                    "Check again.")
        elif missing and not blocked and sys.platform.startswith("linux"):
            hint = ("Install the bubblewrap package with your system's software tool, "
                    "then press Check again.")
        else:
            hint = ""
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        self.btn_why.setVisible(blocked and bool(c.fix_url))
        self.btn_terminal.setVisible(missing and bool(c.fix_command) and not self.no_terminal)
        self.btn_recheck.setVisible(c is None or c.state != PASS)

    def why(self):
        c = self.dlg.check("sandbox")
        if c is not None:
            setup_chips._open_url(c.fix_url)

    def open_terminal(self):
        from . import ext_terminal
        ok = False
        try:
            ok = ext_terminal.open_external(None)
        except Exception as exc:                       # noqa: BLE001
            _log("open terminal: %r" % (exc,))
        # R1480: no terminal program: say so (the command stays to copy)
        self.no_terminal = not ok
        self.refresh()


class StylePage(SetupPage):
    def __init__(self, dlg, picker_cls):
        super().__init__(dlg, "style", "Your style",
                         "Pick the look new projects start from. You can change it for "
                         "each project.")
        self.picker = picker_cls(self.body, autocommit=False)
        self.add(self.picker)
        self.status = self.add(StatusRow(self.body))
        self.status.hide()
        self.finish()

    def on_next(self):
        ok = False
        try:
            ok = bool(self.picker.commit())
        except Exception as exc:                       # noqa: BLE001
            _log("style commit: %r" % (exc,))
        if not ok:
            self.status.set(MISSING, "Could not save your style. You can set it later "
                            "in Settings.")
            self.status.show()
        return True


class UpdatesPage(SetupPage):
    def __init__(self, dlg):
        super().__init__(dlg, "updates", "Updates",
                         "Prompt2Product can ask github.com once a day which version "
                         "is newest. It sends only the app's version. This stays off "
                         "unless you tick the box. You can change it later in Settings.")
        from . import settings
        self.box = QtWidgets.QCheckBox("Tell me when a new version is out", self.body)
        self.box.setObjectName("SuUpdates")
        try:
            stored = settings.load().get("update_check")
        except Exception:                              # noqa: BLE001
            stored = None
        # Off until the person says yes: an unanswered choice starts
        # unticked (final review: the box started ticked, so Next alone
        # turned the daily request on).
        self.box.setChecked(stored is True)
        self.add(self.box)
        self.finish()

    def on_next(self):
        from . import settings
        settings.update(update_check=self.box.isChecked())
        return True


class DonePage(SetupPage):
    def __init__(self, dlg):
        super().__init__(dlg, "done", "Almost ready", "")
        self.line.hide()
        self.rows_box = QtWidgets.QWidget(self.body)
        self.rows = QtWidgets.QVBoxLayout(self.rows_box)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(8)
        self.add(self.rows_box)
        self._rows = {}
        box = self.add(self.actions())
        self.btn_report = self.add_button(box, "Copy setup report", "SuCopyReport",
                                      "secondary", self.copy_report)
        self.btn_extras = self.add_button(box, "Optional extras…", "SuExtras", "secondary",
                                      lambda: self.dlg.go("tools"))
        self.btn_tour = self.add_button(box, "Take the tour", "SuTour", "secondary", self.tour)
        self._worker = None
        self.finish()

    def refresh(self):
        checks = [c for c in self.dlg.checks() if ":" not in c.id
                  and c.id not in TOOLS]
        req = [c for c in checks if c.required]
        ready = bool(req) and all(c.state == PASS for c in req)
        self.title.setText("You are ready" if ready else "Almost ready")
        self.line.setText("Type what you want to make on Home." if ready else "")
        self.line.setVisible(ready)
        for c in checks:
            row = self._rows.get(c.id)
            if row is None:
                row = StatusRow(self.rows_box)
                self.rows.addWidget(row)
                self._rows[c.id] = row
            row.set_check(c)

    def copy_report(self):
        if self._worker is not None:
            return
        self.btn_report.setEnabled(False)
        self.btn_report.setText("Checking…")
        w = CheckWorker()
        w.done.connect(self._reported)
        self._worker = w
        w.start()

    @QtCore.Slot(object)
    def _reported(self, checks):
        self._worker = None
        setup_chips._copy(setup_check.report_text(checks))
        self.btn_report.setEnabled(True)
        self.btn_report.setText("Copied")
        QtCore.QTimer.singleShot(COPIED_MS, self._copied)

    def _copied(self):
        """R1480: the button says Copy setup report again after a moment."""
        if setup_chips._alive(self) and self._worker is None:
            self.btn_report.setText("Copy setup report")

    def tour(self):
        from . import onboarding
        onboarding.open_guide(0, self.dlg.parent() or self.dlg)

    def next_label(self):
        return "Done"


class ToolsPage(SetupPage):
    def __init__(self, dlg):
        super().__init__(dlg, "tools", "Optional extras",
                         "You need these only for some projects. You can skip them.")
        self.blocks = {}
        for cid in TOOLS:
            st = self.add(StatusRow(self.body))
            cmd = self.add(CommandBox("", self.body))
            cmd.hide()
            self.blocks[cid] = (st, cmd)
        box = self.add(self.actions())
        self.btn_integrate = self.add_button(box, "Add to applications menu", "SuIntegrate",
                                         "secondary", self.integrate)
        self.btn_integrate.hide()
        self._worker = None
        self.finish()

    def refresh(self):
        for cid, (st, cmd) in self.blocks.items():
            c = self.dlg.check(cid)
            present = c is not None or not self.dlg.has_results()
            st.setVisible(present)
            if c is None:
                st.set(None, "Checking…")
                cmd.set_command("")
                continue
            if self._worker is None or cid != "desktop_entry":
                st.set_check(c)
            cmd.set_command(c.fix_command if c.state == MISSING else "")
        de = self.dlg.check("desktop_entry")
        self.btn_integrate.setVisible(de is not None and de.state == MISSING
                                      and self._worker is None)

    def next_label(self):
        return "Back to the summary"

    def integrate(self):
        if self._worker is not None:
            return
        w = setup_chips._keep(setup_chips.IntegrateWorker())
        w.progress.connect(self._progress)
        w.done.connect(self._done)
        self._worker = w
        self.btn_integrate.hide()
        self.blocks["desktop_entry"][0].set(None, "Adding… 0%")
        w.start()

    @QtCore.Slot("qint64", "qint64")
    def _progress(self, done, total):
        pct = int(done * 100 / total) if total else 100
        self.blocks["desktop_entry"][0].set(None, "Adding… %d%%" % pct)

    @QtCore.Slot(object)
    def _done(self, res):
        self._worker = None
        self.blocks["desktop_entry"][0].set(PASS if res.ok else MISSING, res.message)
        self.dlg.recheck(("desktop_entry",))


# ------------------------------------------------------------------ dialog
class SetupDialog(QtWidgets.QDialog):
    """The "Set up Prompt2Product" window (#Setup). `checks`: results to
    start from (start-up passes its own); `run_checks=False` measures
    nothing by itself (the screenshot harness)."""

    def __init__(self, step=None, parent=None, checks=None, run_checks=True):
        super().__init__(parent)
        self.setObjectName("Setup")
        self.setWindowTitle(TITLE)
        self.setProperty("atech", "true")
        self._checks = {}
        self._state_seen = {}
        self._gen = {}
        self._after = {}
        self.last_after = None
        self._job = None
        self._closed = False
        self._user_moved = step is not None
        self._last_activate = 0.0
        self._ext_deadline = 0.0
        self._results = False
        self._run_checks = run_checks
        self._poll = QtCore.QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self._on_poll)
        self._quiet = QtCore.QTimer(self)
        self._quiet.setInterval(1000)
        self._quiet.timeout.connect(self._on_quiet_tick)
        self._build()
        style.fit_to_screen(self, 880, 620)
        if checks:
            self._take(list(checks))
        self.go(step or (first_failing(checks, self.shown_steps()) if checks else "engine"))
        self._user_moved = step is not None
        if run_checks:
            self.recheck()

    # ------------------------------------------------------------ build
    def _build(self):
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        rail = QtWidgets.QFrame(self)
        rail.setObjectName("SuRail")
        rail.setFixedWidth(220)
        rl = QtWidgets.QVBoxLayout(rail)
        rl.setContentsMargins(16, 20, 12, 16)
        rl.setSpacing(4)
        rl.addWidget(label(style.PRODUCT, "title", "SuBrand", rail, wrap=False))
        rl.addWidget(label("Setup", "secondary", "SuRailSub", rail, wrap=False))
        rl.addSpacing(12)
        self.rail_group = QtWidgets.QButtonGroup(self)
        self.rail_group.setExclusive(True)
        self.rail_buttons = {}
        main = QtWidgets.QWidget(self)
        main.setObjectName("SuMain")
        ml = QtWidgets.QVBoxLayout(main)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        self.pages = QtWidgets.QStackedWidget(main)
        self.pages.setObjectName("SuPages")
        ml.addWidget(self.pages, 1)
        self.page = {}
        picker = style_picker_class()
        makers = (("engine", EnginePage), ("signin", SigninPage),
                  ("sandbox", SandboxPage), ("style", None),
                  ("updates", UpdatesPage), ("done", DonePage), ("tools", ToolsPage))
        for sid, cls in makers:
            try:
                if sid == "style":
                    if picker is None:
                        continue
                    pg = StylePage(self, picker)
                else:
                    pg = cls(self)
            except Exception as exc:                   # noqa: BLE001
                if sid not in ("style",):
                    raise
                _log("style step hidden: %r" % (exc,))
                continue
            self.page[sid] = pg
            self.pages.addWidget(pg)
        for sid in self.shown_steps():
            rl.addWidget(self._rail_button(sid, rail))
        self.rail_line = QtWidgets.QFrame(rail)
        self.rail_line.setObjectName("SuRailLine")
        self.rail_line.setFixedHeight(1)
        self.rail_line.hide()
        rl.addSpacing(6)
        rl.addWidget(self.rail_line)
        tools_btn = self._rail_button("tools", rail)
        tools_btn.hide()
        rl.addWidget(tools_btn)
        rl.addStretch(1)
        row.addWidget(rail)
        foot = QtWidgets.QFrame(main)
        foot.setObjectName("SuFoot")
        fl = QtWidgets.QHBoxLayout(foot)
        fl.setContentsMargins(20, 10, 20, 10)
        fl.setSpacing(8)
        self.btn_skip = style.button("Skip this step", variant="quiet", parent=foot,
                                     name="SuSkip", on_click=self.skip)
        fl.addWidget(self.btn_skip)
        fl.addStretch(1)
        self.count = label("", "secondary", "SuCount", foot, wrap=False)
        fl.addWidget(self.count)
        fl.addStretch(1)
        self.btn_back = style.button("Back", variant="secondary", parent=foot,
                                     name="SuBack", on_click=self.back)
        fl.addWidget(self.btn_back)
        self.btn_next = style.button("Next", variant="primary", parent=foot,
                                     name="SuNext", on_click=self.next)
        fl.addWidget(self.btn_next)
        ml.addWidget(foot)
        row.addWidget(main, 1)
        self.setMinimumSize(720, 520)
        self.restyle()

    def _rail_button(self, sid, parent):
        b = style.button(STEP_NAMES[sid], variant="quiet", parent=parent, name="SuStep",
                         checkable=True)
        b.setProperty("step", sid)
        b.setProperty("state", "")
        b.setIcon(dot_icon(""))
        b.setIconSize(QtCore.QSize(10, 10))
        b.clicked.connect(lambda _c=False, s=sid: self._rail_go(s))
        self.rail_group.addButton(b)
        self.rail_buttons[sid] = b
        return b

    def restyle(self):
        if getattr(self, "_restyling", False):
            return
        self._restyling = True
        try:
            sheet = style.qss(setup_chips.SETUP_QSS, components=True)
            if sheet != self.styleSheet():
                self.setStyleSheet(sheet)
            for b in self.rail_buttons.values():
                b.setIcon(dot_icon(b.property("state") or ""))
        finally:
            self._restyling = False

    def changeEvent(self, ev):                         # noqa: N802
        super().changeEvent(ev)
        if ev.type() in (QtCore.QEvent.StyleChange, QtCore.QEvent.PaletteChange):
            self.restyle()

    # ------------------------------------------------------------ steps
    def shown_steps(self):
        """The automatic sequence as this computer shows it."""
        out = []
        for sid in AUTO_STEPS:
            if sid not in self.page:
                continue
            if sid == "sandbox":
                if sys.platform == "darwin":
                    c = self._checks.get("sandbox")
                    if c is not None and c.state == PASS:
                        continue
                elif not sys.platform.startswith("linux"):
                    continue
            out.append(sid)
        return out

    def current(self):
        w = self.pages.currentWidget()
        return w.sid if w is not None else None

    def go(self, step):
        if step not in self.page:
            step = "done"
        tools = step == "tools"
        self.rail_line.setVisible(tools)
        self.rail_buttons["tools"].setVisible(tools)
        for sid, b in self.rail_buttons.items():
            if sid != "tools" and sid not in self.shown_steps():
                b.hide()
        pg = self.page[step]
        self.pages.setCurrentWidget(pg)
        b = self.rail_buttons.get(step)
        if b is not None:
            b.setChecked(True)
        pg.refresh()
        self._sync_foot()
        return pg

    def _rail_go(self, sid):
        self._user_moved = True
        self.go(sid)

    def _sync_foot(self):
        sid = self.current()
        shown = self.shown_steps()
        if sid in shown:
            i = shown.index(sid)
            self.count.setText("Step %d of %d" % (i + 1, len(shown)))
            self.count.show()
            self.btn_back.setEnabled(i > 0)
        else:
            self.count.hide()
            self.btn_back.setEnabled(True)
        self.btn_skip.setVisible(sid not in ("done", "tools"))
        self.btn_next.setText(self.page[sid].next_label())
        busy = self._job is not None
        self.btn_next.setEnabled(not busy)
        self.btn_skip.setEnabled(not busy)

    def _neighbour(self, delta):
        shown = self.shown_steps()
        sid = self.current()
        if sid == "tools":
            return "done"
        if sid not in shown:
            return shown[0]
        i = max(0, min(len(shown) - 1, shown.index(sid) + delta))
        return shown[i]

    def next(self):
        sid = self.current()
        pg = self.page[sid]
        if not pg.on_next():
            return
        self._user_moved = True
        if sid == "done":
            self.finish_setup()
            return
        self.go(self._neighbour(+1))

    def back(self):
        self._user_moved = True
        self.go(self._neighbour(-1))

    def skip(self):
        sid = self.current()
        if sid in SKIPPABLE:
            st = setup_chips.setup_state()
            if sid not in st["skipped"]:
                setup_chips.write_setup(skipped=st["skipped"] + [sid])
        self.page[sid].on_skip()
        self._user_moved = True
        self.go(self._neighbour(+1))

    def finish_setup(self):
        setup_chips.write_setup(finished=True)
        EVENTS.changed.emit("done")
        self.close()

    # ----------------------------------------------------------- checks
    def check(self, cid):
        return self._checks.get(cid)

    def checks(self):
        order = list(setup_check.ORDER)
        return sorted(self._checks.values(),
                      key=lambda c: order.index(c.id) if c.id in order else len(order))

    def has_results(self):
        return self._results

    def recheck(self, ids=None, after=None):
        """Measure again on a CheckWorker (all checks when `ids` is None).
        The engine choices come too whenever "engine" is measured: the card
        the person installs may not be the selected engine yet. `after` is
        passed to the pages with the result."""
        if self._closed or not self._run_checks:
            return None
        key = tuple(ids) if ids else None
        gen = self._gen.get(key, 0) + 1
        self._gen[key] = gen
        w = CheckWorker(ids, choices=key is None or "engine" in key)
        w.tag = (key, gen)
        self._after[(key, gen)] = after
        w.done.connect(self._on_checks)
        w.start()
        return w

    @QtCore.Slot(object)
    def _on_checks(self, checks):
        if self._closed:
            return
        w = self.sender()
        tag = getattr(w, "tag", None)
        after = None
        if tag is not None:
            key, gen = tag
            after = self._after.pop(tag, None)
            if gen < self._gen.get(key, 0):
                return                       # an older answer for the same ids
        self._take(checks)
        self.last_after = after
        for pg in self.page.values():
            fn = getattr(pg, "after_check", None)
            if fn is not None:
                fn(after)
        self._after_poll()

    def _take(self, checks):
        """Store results, report watched changes, refresh the visible page."""
        self._results = True
        changed = []
        for c in checks:
            self._checks[c.id] = c
            if c.id in WATCHED:
                before = self._state_seen.get(c.id)
                if before is not None and before != c.state:
                    changed.append(c.id)
                    if c.id == "sandbox" and c.state == PASS:
                        try:
                            from . import sandbox
                            sandbox.reset_isolation()
                        except Exception as exc:       # noqa: BLE001
                            _log("sandbox reset: %r" % (exc,))
                self._state_seen[c.id] = c.state
        self._sync_rail()
        if not self._user_moved and self.current() == "engine":
            self.go(first_failing(list(self._checks.values()), self.shown_steps()))
        else:
            cur = self.pages.currentWidget()
            if cur is not None:
                cur.refresh()
            self._sync_foot()
        for cid in changed:
            EVENTS.changed.emit(cid)

    def _sync_rail(self):
        skipped = set(setup_chips.setup_state()["skipped"])
        shown = self.shown_steps()
        for sid, b in self.rail_buttons.items():
            c = self._checks.get(sid)
            st = state_key(c.state) if c is not None else ""
            if sid in skipped and st != "pass":
                st = "skipped"
            if b.property("state") != st:
                b.setProperty("state", st)
                b.setIcon(dot_icon(st))
            if sid != "tools":
                b.setVisible(sid in shown)

    # ------------------------------------------------------------- jobs
    def job_kind(self):
        return self._job["kind"] if self._job else None

    def start_job(self, kind, argv, page, quiet_s):
        """Run `argv` in the page's terminal pane (one job at a time)."""
        from . import terminal
        if self._job is not None:
            return None
        _refuse_admin(argv)
        term = terminal.TerminalWidget(cwd=_home(), command=list(argv))
        term.set_stop_label("Stop")
        page.term.attach(term)
        term.output.connect(self._on_job_output)
        term.ended.connect(self._on_job_ended)
        term.btn_int.clicked.connect(self._stop_soon)
        self._job = {"kind": kind, "term": term, "page": page,
                     "last": time.monotonic(), "quiet": quiet_s}
        page.set_busy(True)
        self._sync_foot()
        if not term.start():
            self._job_over(None)
            return None
        self._quiet.start()
        if kind == "signin":
            self._poll.start()
        return term

    def job_write(self, text):
        if self._job is not None:
            return self._job["term"].write(text)
        return False

    @QtCore.Slot(str)
    def _on_job_output(self, text):
        job = self._job
        if job is None:
            return
        job["last"] = time.monotonic()
        job["page"].term.quiet.hide()
        fn = getattr(job["page"], "on_output", None)
        if fn is not None:
            fn(text)

    @QtCore.Slot(int)
    def _on_job_ended(self, code):
        self._job_over(code)

    def _job_over(self, code):
        job, self._job = self._job, None
        self._quiet.stop()
        if job is None:
            return
        page = job["page"]
        page.set_busy(False)
        fn = getattr(page, "after_job", None)
        if fn is not None:
            fn(job["kind"], code)
        if job["kind"] != "signin" and self._ext_deadline <= time.monotonic():
            self._poll.stop()
        ids = ("engine", "signin") if job["kind"] == "install" else ("signin",)
        self.recheck(ids, after=(job["kind"], code) if job["kind"] == "install"
                     else ("signin",))
        page.refresh()
        self._sync_foot()

    def _stop_soon(self):
        """Stop: Ctrl-C was typed; close the session 3 s later if it still runs."""
        QtCore.QTimer.singleShot(STOP_GRACE_MS, self._stop_now_if_running)

    def _stop_now_if_running(self):
        if self._job is not None and not self._closed:
            self.stop_job(now=True)

    def stop_job(self, now=False):
        job = self._job
        if job is None:
            return
        term = job["term"]
        if not now:
            term.interrupt()
            self._stop_soon()
            return
        try:
            term.close_session()
        except RuntimeError:
            pass
        self._job_over(None)

    def _on_quiet_tick(self):
        job = self._job
        if job is None:
            return
        gap = time.monotonic() - job["last"]
        if gap >= job["quiet"]:
            q = job["page"].term.quiet
            q.setText("No output for %d seconds. You can stop it and run the same "
                      "command in your own terminal." % int(gap))
            q.show()

    def start_external_poll(self):
        """Re-check every 3 s (and on focus) for up to 10 minutes while the
        person installs or signs in in their own terminal."""
        self._ext_deadline = time.monotonic() + EXTERNAL_POLL_S
        self._poll.start()

    def _on_poll(self):
        if self._closed:
            return
        if self._job is not None and self._job["kind"] == "signin":
            self.recheck(("signin",), after=("signin-poll",))
        elif self._ext_deadline > time.monotonic():
            self.recheck(("engine", "signin", "sandbox"))
        else:
            self._poll.stop()

    def _after_poll(self):
        """Stop polling once what it waited for passes."""
        if self._ext_deadline > time.monotonic():
            pg = self.page.get("engine")
            # the card being installed, which may not be the selected engine yet
            eng = pg.check_for(pg.chosen()) if pg is not None else self._checks.get("engine")
            sign = self._checks.get("signin")
            if eng is not None and eng.state == PASS and (
                    self.current() != "signin" or (sign is not None and sign.state == PASS)):
                self._ext_deadline = 0.0
                if self._job is None:
                    self._poll.stop()
        if self._job is not None and self._job["kind"] == "signin":
            sign = self._checks.get("signin")
            if sign is not None and sign.state == PASS:
                self._poll.stop()

    # ----------------------------------------------------------- window
    def event(self, ev):                               # noqa: D401
        if ev.type() == QtCore.QEvent.WindowActivate and getattr(self, "_results", False):
            now = time.monotonic()
            if now - self._last_activate >= ACTIVATE_GAP_S:
                self._last_activate = now
                self.recheck()
        return super().event(ev)

    def closeEvent(self, ev):                          # noqa: N802
        if self._job is not None:
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle(TITLE)
            box.setText("A setup step is still running. Stop it and close?")
            stop = box.addButton("Stop and close", QtWidgets.QMessageBox.AcceptRole)
            box.addButton("Keep it open", QtWidgets.QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is not stop:
                ev.ignore()
                return
            self._closed = True     # no re-check after the stop
            self.stop_job(now=True)
        self._closed = True
        self._poll.stop()
        self._quiet.stop()
        super().closeEvent(ev)


def open_setup(step=None, parent=None, checks=None):
    """Show the setup window at `step` (None: the first failing step, or
    the summary). One at a time: a second call raises the open one and
    goes to `step`."""
    for d in list(_OPEN):
        try:
            if d.isVisible():
                if step is not None:
                    d.go(step)
                d.raise_()
                d.activateWindow()
                return d
        except RuntimeError:
            pass
        _OPEN.remove(d)
    if parent is None:
        try:
            import FreeCADGui
            parent = FreeCADGui.getMainWindow()
        except Exception:                              # noqa: BLE001
            parent = None
    d = SetupDialog(step, parent, checks=checks)
    d.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    d.destroyed.connect(lambda *_a, x=d: x in _OPEN and _OPEN.remove(x))
    _OPEN.append(d)
    d.show()
    return d
