"""setup_chips - the setup and update chips on Home, the setup rows in
Settings, and every place "Set up Prompt2Product" is offered (R1472).

This module is a ui_slots provider (ui_slots.PROVIDERS). Importing it only
registers (SPEC-packaging C8, INTEGRATION INT-C1):

    home.setup              HomeChips (#SuHomeChips)
    settings.setup          the Setup, Applications menu, Setup report and
                            Optional extras rows (#SuSettingsSetup)
    settings.updates        "Tell me when a new version is out" (#SuSettingsUpdatesRow)
    notice.engine_install   "Install Claude Code" (the label follows the engine)
    notice.signin           "Sign in here"
    menu.settings           "Set up Prompt2Product…", "Add to applications menu"
    palette                 "Set up Prompt2Product…"

Nothing else happens at import: no thread, no timer, no network, no file
write, no check. The setup window (setup_ui) is imported only inside the
callbacks. The start-up work (the first check, the update check 20 s
later) begins in start(), which the shell calls once the window is up.

Settings are written only on the GUI thread (settings.update is not
thread-safe). The workers here RETURN their results; the slots that get
them write.
"""
import os
import time
import weakref

from PySide6 import QtCore, QtGui, QtWidgets

from . import style, ui_slots

TITLE = "Set up Prompt2Product"
MENU_LABEL = TITLE + "…"
CAPTION = "Changes here apply right away."
#: The chip that showed a result hides this long after its last message.
CHIP_HIDE_MS = 8000
#: The first check runs this long after start(); the update check later.
FIRST_CHECK_MS = 1500
UPDATE_CHECK_MS = 20000
#: At most this many chips show at once, in CHIP_ORDER priority.
MAX_CHIPS = 2
CHIP_ORDER = ("setup", "menu", "update", "ask")
CHIP_NAMES = {"setup": "SuChipSetup", "menu": "SuChipMenu",
              "update": "SuChipUpdate", "ask": "SuChipAskUpdates"}

#: The setup window and the chips share this one sheet (tokens and scale
#: placeholders only: UI lint baseline 0, INT-C9).
SETUP_QSS = """
#Setup {{ background: {base}; }}
#SuRail {{ background: {panel}; border: none; border-right: 1px solid {line}; }}
#SuBrand {{ color: {text}; font-family: {UI}; font-size: {fs_lead}px; font-weight: {fw_bold}; }}
#SuRailSub {{ color: {text_2}; font-family: {UI}; font-size: {fs_small}px; }}
#SuRailLine {{ background: {line}; border: none; }}
QPushButton#SuStep {{ text-align: left; }}
#SuMain {{ background: {base}; }}
#SuPageBody {{ background: {base}; }}
#SuFoot {{ background: {panel}; border: none; border-top: 1px solid {line}; }}
QFrame#SuStatus {{ background: {card}; border: 1px solid {line}; border-radius: {r_lg}px; }}
QFrame#SuStatus[state="pass"] {{ border-color: {ok}; }}
QFrame#SuStatus[state="missing"] {{ border-color: {fail}; }}
QFrame#SuStatus[state="unknown"] {{ border-color: {warn}; }}
QFrame#SuCmd {{ background: {sunken}; border: 1px solid {line}; border-radius: {r_md}px; }}
QLabel#SuCode {{ color: {text}; background: transparent; font-family: {MONO}; font-size: {fs_small}px; }}
QFrame#SuTerm {{ background: {panel}; border: 1px solid {line}; border-radius: {r_md}px; }}
QFrame#SuEngineCardBox {{ background: {card}; border: 1px solid {line}; border-radius: {r_lg}px; }}
QFrame[suChip="true"] {{ background: {card}; border: 1px solid {line}; border-radius: {r_xl}px; }}
"""


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent setup] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def _alive(obj):
    if obj is None:
        return False
    try:
        import shiboken6
        return shiboken6.isValid(obj)
    except Exception:                                  # noqa: BLE001
        return True


def offscreen(env=None):
    """True on Qt's offscreen platform (tests, the eval harness)."""
    env = os.environ if env is None else env
    return (env.get("QT_QPA_PLATFORM") or "").startswith("offscreen")


def forced(env=None):
    """ATECH_SETUP=1: open and show everything even offscreen (tests)."""
    env = os.environ if env is None else env
    return (env.get("ATECH_SETUP") or "").strip() == "1"


# ------------------------------------------------------------ setup state
def setup_state(cfg=None):
    """The `setup` settings key, cleaned: {"v": 1, "finished": bool,
    "skipped": [str], "chip_dismissed": bool}. A PASS is never stored."""
    if cfg is None:
        from . import settings
        cfg = settings.load()
    raw = cfg.get("setup") if isinstance(cfg, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    skipped = raw.get("skipped")
    skipped = [s for s in skipped if isinstance(s, str)] if isinstance(skipped, list) else []
    return {"v": 1, "finished": raw.get("finished") is True,
            "skipped": skipped, "chip_dismissed": raw.get("chip_dismissed") is True}


def write_setup(**changes):
    """Merge `changes` into the `setup` key. GUI thread only."""
    from . import settings
    st = setup_state()
    st.update(changes)
    return settings.update(setup=st)


def _window(source):
    """The window a callback's `source` widget is in (or None)."""
    try:
        if source is not None and _alive(source):
            return source.window()
    except Exception:                                  # noqa: BLE001
        pass
    return None


def _open_url(url):
    if not url:
        return False
    return QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))


def _copy(text):
    cb = QtWidgets.QApplication.clipboard()
    if cb is not None:
        cb.setText(text)


def _version():
    try:
        from . import __version__
        return str(__version__)
    except Exception:                                  # noqa: BLE001
        return ""


# ---------------------------------------------------------------- workers
_WORKERS = set()     # running workers, held until finished (no Qt parent: R20)


def _keep(worker):
    _WORKERS.add(worker)
    worker.finished.connect(lambda w=worker: _WORKERS.discard(w))
    return worker


class UpdateWorker(QtCore.QThread):
    """Runs updates.fetch_outcome() (the request) and emits the Outcome.
    Writes nothing: the slot that gets `done` writes outcome.writes."""

    done = QtCore.Signal(object)

    def __init__(self, now=None, env=None, current=None, fetch=None):
        super().__init__()
        self._now = time.time() if now is None else now
        self._env = env
        self._current = current
        self._fetch = fetch
        self.result = None

    def run(self):
        from . import updates
        try:
            kw = {"fetch": self._fetch} if self._fetch is not None else {}
            out = updates.fetch_outcome(self._now, self._env, self._current, **kw)
        except Exception as exc:                       # noqa: BLE001
            out = updates.Outcome("error", None, "failed (%s)" % (exc,), {})
        self.result = out
        self.done.emit(out)


class IntegrateWorker(QtCore.QThread):
    """Runs integrate.integrate() (the applications-menu entry). `progress`
    gives (done bytes, total bytes); `done` the integrate.Result. Writes no
    setting."""

    progress = QtCore.Signal("qint64", "qint64")
    done = QtCore.Signal(object)

    def __init__(self, appimage=None, env=None, mode="auto"):
        super().__init__()
        self._appimage = appimage
        self._env = env
        self._mode = mode
        self._last = -1
        self.result = None

    def _progress(self, done, total):
        pct = int(done * 100 / total) if total else 100
        if pct != self._last:
            self._last = pct
            self.progress.emit(int(done), int(total))

    def run(self):
        from . import integrate
        try:
            res = integrate.integrate(appimage=self._appimage, env=self._env,
                                      progress=self._progress, mode=self._mode)
        except Exception as exc:                       # noqa: BLE001
            res = integrate.Result(False, "", "", "", "", "It did not work: %s" % (exc,))
        self.result = res
        self.done.emit(res)


class _Hub(QtCore.QObject):
    """Lives on the GUI thread: worker results arrive here (queued), so
    every settings write happens on the GUI thread."""

    def __init__(self):
        super().__init__()
        self.mw = None
        self.on_not_needed = None
        self.events_connected = False

    @QtCore.Slot(object)
    def first_checks(self, checks):
        _on_first_checks(checks)

    @QtCore.Slot(object)
    def checks(self, checks):
        global _LAST_CHECKS
        _LAST_CHECKS = list(checks)
        refresh_chips(checks=_LAST_CHECKS)

    @QtCore.Slot(object)
    def update_done(self, outcome):
        _on_update_done(outcome)

    @QtCore.Slot(str)
    def setup_changed(self, _cid):
        recheck_required()


_HUB = None
#: The last required checks (engine, signin, freecadcmd) start-up measured.
_LAST_CHECKS = None
_CHIPS = []          # weak references to live HomeChips


def _hub():
    global _HUB
    if _HUB is None or not _alive(_HUB):
        _HUB = _Hub()
    return _HUB


def live_chips():
    out = []
    for ref in list(_CHIPS):
        w = ref()
        if _alive(w):
            out.append(w)
        else:
            _CHIPS.remove(ref)
    return out


def refresh_chips(checks=None, latest=None):
    for w in live_chips():
        try:
            w.refresh(checks=checks, latest=latest)
        except Exception as exc:                       # noqa: BLE001
            _log("chips refresh: %r" % (exc,))


def recheck_required():
    """Measure the required checks again (a worker) and refresh the chips."""
    from . import setup_check, setup_ui
    w = setup_ui.CheckWorker(setup_check.REQUIRED)
    w.done.connect(_hub().checks)
    w.start()
    return w


# ------------------------------------------------------------ update check
def start_update_check(now=None, env=None):
    """The update check of SPEC-packaging 8.1, from the GUI thread:
    updates.begin(); when a fetch is due, write begin_writes FIRST, then
    run the request on an UpdateWorker. Returns the worker, or the Outcome
    begin() gave (off, not due, unknown version)."""
    from . import settings, updates
    now = time.time() if now is None else now
    try:
        out = updates.begin(now=now, env=env)
    except Exception as exc:                           # noqa: BLE001
        _log("update check: %r" % (exc,))
        return None
    if out is not None:
        return out
    settings.update(**updates.begin_writes(now))
    w = _keep(UpdateWorker(now, env))
    w.done.connect(_hub().update_done)
    w.start()
    return w


def _on_update_done(outcome):
    from . import settings
    try:
        if outcome.writes:
            settings.update(**outcome.writes)
        if outcome.state == "newer":
            refresh_chips(latest=outcome.latest)
        elif outcome.state == "error":
            _log("update check: %s" % (outcome.detail,))
    except Exception as exc:                           # noqa: BLE001
        _log("update result: %r" % (exc,))


# ----------------------------------------------------------- integration
def integrate_label():
    from . import integrate
    kind = integrate.offer_kind(ignore_declined=True)
    if kind == "replace":
        return "Use this version in the applications menu"
    return "Add to applications menu"


def _integrate_when():
    from . import integrate
    return integrate.should_offer(ignore_declined=True)


def run_integrate(source=None):
    """Add the app to the applications menu. With a Home chip on screen it
    shows the progress there; else a message box tells the result."""
    chips = [c for c in live_chips() if c.isVisible()]
    if chips:
        chips[0].start_integrate()
        return None
    parent = _window(source)
    w = _keep(IntegrateWorker())

    box = {}

    class _Done(QtCore.QObject):
        @QtCore.Slot(object)
        def done(self, res):
            QtWidgets.QMessageBox.information(parent, "Applications menu", res.message)
            box.pop("r", None)
    recv = _Done(parent)
    box["r"] = recv
    w.done.connect(recv.done)
    w.start()
    return w


# --------------------------------------------------------------- the chips
def _dot_button(name, tip, parent):
    return style.button("", variant="quiet", size="sm", icon="x", parent=parent,
                        tip=tip, name=name)


class HomeChips(QtWidgets.QWidget):
    """The quiet chips above the Home title (#SuHomeChips): finish setup,
    the applications menu, a new version, and the update question. At
    most MAX_CHIPS show, in CHIP_ORDER priority. Only the chip, secondary
    and quiet button variants: "Start" stays the one primary on Home."""

    def __init__(self, parent=None, home=None):
        super().__init__(parent)
        self.setObjectName("SuHomeChips")
        self.home = home
        self._checks = list(_LAST_CHECKS) if _LAST_CHECKS is not None else None
        self._latest = None
        self._menu_state = None        # None | "busy" | "message"
        self._menu_src = None
        self._menu_kind = None
        self._worker = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.chips = {}
        self._build_setup(lay)
        self._build_menu(lay)
        self._build_update(lay)
        self._build_ask(lay)
        self._hide_timer = QtCore.QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._menu_message_over)
        self.restyle()
        _CHIPS.append(weakref.ref(self))
        self.refresh()

    # ------------------------------------------------------------ build
    def _chip(self, key, lay):
        f = QtWidgets.QFrame(self)
        f.setObjectName(CHIP_NAMES[key])
        f.setProperty("suChip", "true")
        row = QtWidgets.QHBoxLayout(f)
        row.setContentsMargins(12, 4, 4, 4)
        row.setSpacing(6)
        f.hide()
        lay.addWidget(f, 0, QtCore.Qt.AlignHCenter)
        self.chips[key] = f
        return f, row

    def _text(self, f, row):
        lab = QtWidgets.QLabel(f)
        lab.setObjectName("SuChipText")
        lab.setProperty("textRole", "body")
        lab.setWordWrap(True)
        lab.setMaximumWidth(520)
        row.addWidget(lab, 1)
        return lab

    def _build_setup(self, lay):
        f, row = self._chip("setup", lay)
        row.setContentsMargins(4, 4, 4, 4)
        self.setup_open = style.button("Finish setup", variant="chip", parent=f,
                                       name="SuChipOpen", on_click=self._open_setup)
        row.addWidget(self.setup_open)
        self.setup_close = _dot_button("SuChipClose", "Hide", f)
        self.setup_close.clicked.connect(self._dismiss_setup)
        row.addWidget(self.setup_close)

    def _build_menu(self, lay):
        f, row = self._chip("menu", lay)
        self.menu_text = self._text(f, row)
        self.menu_add = style.button("Add", variant="secondary", size="sm", parent=f,
                                     name="SuChipAdd", on_click=self.start_integrate)
        self.menu_not_now = style.button("Not now", variant="quiet", size="sm", parent=f,
                                         name="SuChipNotNow", on_click=self._menu_not_now)
        self.menu_delete = style.button("Delete the downloaded copy", variant="secondary",
                                        size="sm", parent=f, name="SuChipDeleteDownload",
                                        on_click=self._delete_download)
        self.menu_delete.hide()
        for b in (self.menu_add, self.menu_not_now, self.menu_delete):
            row.addWidget(b)

    def _build_update(self, lay):
        f, row = self._chip("update", lay)
        self.update_text = self._text(f, row)
        self.update_download = style.button("Download", variant="secondary", size="sm",
                                            parent=f, name="SuChipDownload",
                                            on_click=self._download)
        self.update_notes = style.button("What's new", variant="quiet", size="sm",
                                         parent=f, name="SuChipNotes",
                                         on_click=self._notes)
        self.update_close = _dot_button("SuChipClose", "Hide", f)
        self.update_close.clicked.connect(self._dismiss_update)
        for b in (self.update_download, self.update_notes, self.update_close):
            row.addWidget(b)

    def _build_ask(self, lay):
        f, row = self._chip("ask", lay)
        self.ask_text = self._text(f, row)
        self.ask_text.setText("Tell me when a new version is out?")
        self.ask_yes = style.button("Yes", variant="secondary", size="sm", parent=f,
                                    name="SuChipYes", on_click=self._ask_yes)
        self.ask_no = style.button("No thanks", variant="quiet", size="sm", parent=f,
                                   name="SuChipNo", on_click=self._ask_no)
        row.addWidget(self.ask_yes)
        row.addWidget(self.ask_no)

    def restyle(self):
        sheet = style.qss(SETUP_QSS, components=True)
        if sheet != self.styleSheet():
            self.setStyleSheet(sheet)
        for b in self.findChildren(QtWidgets.QAbstractButton):
            if b.property("atechIcon"):
                style.restyle_button(b)

    # ------------------------------------------------------------ state
    def refresh(self, checks=None, latest=None):
        """Show the chips that apply now. `checks`: setup_check results
        (the required ones decide "Finish setup" and the update question);
        `latest`: an updates.Latest just fetched (else the cached answer).
        Reads settings; starts nothing."""
        from . import settings
        if checks is not None:
            self._checks = list(checks)
        if latest is not None:
            self._latest = latest
        try:
            cfg = settings.load()
        except Exception:                              # noqa: BLE001
            cfg = {}
        want = []
        if self._want_setup(cfg):
            want.append("setup")
        if self._want_menu(cfg):
            want.append("menu")
        if self._want_update(cfg):
            want.append("update")
        if self._want_ask(cfg):
            want.append("ask")
        self._apply(want)
        return want

    def _apply(self, want):
        shown = [k for k in CHIP_ORDER if k in want][:MAX_CHIPS]
        for key, f in self.chips.items():
            vis = key in shown
            if f.isHidden() == vis:
                f.setVisible(vis)
        if self.isHidden() == bool(shown):
            self.setVisible(bool(shown))
        return shown

    def shown(self):
        return [k for k in CHIP_ORDER if not self.chips[k].isHidden()]

    def _failing(self):
        if self._checks is None:
            return None
        return [c for c in self._checks if c.required and c.state != "PASS"]

    def _want_setup(self, cfg):
        failing = self._failing()
        if not failing or setup_state(cfg)["chip_dismissed"]:
            return False
        n = len(failing)
        self.setup_open.setText("Finish setup (%d left)" % n)
        self.setup_open.setAccessibleName(self.setup_open.text())
        return True

    def _want_menu(self, cfg):
        if self._menu_state is not None:
            return True
        from . import integrate
        try:
            kind = integrate.offer_kind(cfg=cfg)
        except Exception as exc:                       # noqa: BLE001
            _log("menu offer: %r" % (exc,))
            kind = None
        self._menu_kind = kind
        if kind is None:
            return False
        current = _version()
        if kind == "replace":
            have = integrate.installed_version()
            if have:
                text = ("Your applications menu starts version %s. Use this "
                        "version (%s) instead?" % (have, current))
            else:
                text = ("Your applications menu starts an older copy. Use "
                        "this version (%s) instead?" % current)
            add = "Use this version"
        else:
            text = "Add Prompt2Product to your applications menu"
            add = "Add"
        self.menu_text.setText(text)
        self.menu_add.setText(add)
        self.menu_add.show()
        self.menu_not_now.show()
        self.menu_delete.hide()
        return True

    def _want_update(self, cfg):
        from . import updates
        lat = None
        try:
            lat = updates.pending_notice(cfg)
        except Exception as exc:                       # noqa: BLE001
            _log("update notice: %r" % (exc,))
        if lat is None and self._latest is not None:
            cand = self._latest
            if cand.version != cfg.get("update_dismissed", "") and \
                    updates.newer(cand.version, _version()):
                lat = cand
        self._shown_latest = lat
        if lat is None:
            return False
        self.update_text.setText("Version %s is out" % lat.version)
        self.chips["update"].setToolTip("You have %s." % _version())
        self.update_notes.setVisible(bool(lat.notes_url))
        return True

    def _want_ask(self, cfg):
        if cfg.get("update_check") is not None:
            return False
        if offscreen() and not forced():
            return False
        if self._checks is None:
            return False
        req = [c for c in self._checks if c.required]
        return bool(req) and all(c.state == "PASS" for c in req)

    # ---------------------------------------------------------- actions
    def _parent_window(self):
        home = self.home
        if home is not None and _alive(home):
            return home.window()
        return self.window()

    def _open_setup(self):
        from . import setup_ui
        setup_ui.open_setup(None, self._parent_window())

    def _dismiss_setup(self):
        write_setup(chip_dismissed=True)
        self.refresh()

    def _menu_not_now(self):
        from . import integrate, settings
        if self._menu_state is not None:
            self._menu_state = None
            self.refresh()
            return
        kind = self._menu_kind or "add"
        settings.update(**integrate.decline(kind, _version() if kind == "replace" else None))
        self.refresh()

    def start_integrate(self):
        """Run the IntegrateWorker; the menu chip shows how it goes."""
        from . import integrate
        if self._worker is not None:
            return self._worker
        self._menu_src = integrate.running_appimage()
        self._menu_state = "busy"
        self._hide_timer.stop()
        self.menu_text.setText("Adding… 0%")
        for b in (self.menu_add, self.menu_not_now, self.menu_delete):
            b.hide()
        self.refresh()
        w = _keep(IntegrateWorker(self._menu_src))
        w.progress.connect(self._on_progress)
        w.done.connect(self._on_integrated)
        self._worker = w
        w.start()
        return w

    @QtCore.Slot("qint64", "qint64")
    def _on_progress(self, done, total):
        pct = int(done * 100 / total) if total else 100
        self.menu_text.setText("Adding… %d%%" % pct)

    @QtCore.Slot(object)
    def _on_integrated(self, res):
        self._worker = None
        self._menu_state = "message"
        if res.ok:
            src = self._menu_src
            if src and not os.path.exists(src):
                self.menu_text.setText(
                    "Added. The app now lives in your applications menu, so "
                    "the file you downloaded was moved there.")
            else:
                self.menu_text.setText("Added to your applications menu.")
                self.menu_delete.setVisible(bool(src) and os.path.isfile(src))
            self.menu_add.hide()
            self.menu_not_now.hide()
        else:
            self.menu_text.setText(res.message)
            self.menu_add.setText("Try again")
            self.menu_add.show()
            self.menu_not_now.show()
        self._hide_timer.start(CHIP_HIDE_MS)
        self.refresh()

    def _delete_download(self):
        from . import integrate
        ok = integrate.remove_download(self._menu_src)
        self.menu_text.setText("Deleted." if ok else "The file could not be deleted.")
        self.menu_delete.hide()
        self._hide_timer.start(CHIP_HIDE_MS)

    def _menu_message_over(self):
        if self._worker is not None:
            return
        self._menu_state = None
        self.refresh()

    def _download(self):
        lat = getattr(self, "_shown_latest", None)
        if lat is not None:
            _open_url(lat.asset_url or lat.page_url)

    def _notes(self):
        lat = getattr(self, "_shown_latest", None)
        if lat is not None and lat.notes_url:
            _open_url(lat.notes_url)

    def _dismiss_update(self):
        from . import settings, updates
        lat = getattr(self, "_shown_latest", None)
        if lat is not None:
            settings.update(**updates.dismiss(lat.version))
        self._latest = None
        self.refresh()

    def _ask_yes(self):
        from . import settings
        settings.update(update_check=True)
        self.refresh()
        start_update_check()

    def _ask_no(self):
        from . import settings
        settings.update(update_check=False)
        self.refresh()


# ---------------------------------------------------------- Settings rows
def _row(parent, grid, r, name, help_text, button):
    lab = QtWidgets.QLabel(name, parent)
    lab.setProperty("textRole", "body")
    sub = QtWidgets.QLabel(help_text, parent)
    sub.setProperty("textRole", "secondary")
    sub.setWordWrap(True)
    box = QtWidgets.QVBoxLayout()
    box.setSpacing(2)
    box.addWidget(lab)
    if help_text:
        box.addWidget(sub)
    else:
        sub.hide()
    grid.addLayout(box, r, 0)
    grid.addWidget(button, r, 1, QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
    return lab, sub


def _caption(parent):
    cap = QtWidgets.QLabel(CAPTION, parent)
    cap.setObjectName("SuCaption")
    cap.setProperty("textRole", "caption")
    return cap


class _SetupRows(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SuSettingsSetup")
        self._worker = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)
        self.open_btn = style.button(MENU_LABEL, variant="secondary", size="sm",
                                     parent=self, name="SuOpenSetup",
                                     on_click=lambda: _open_step(None, self))
        _row(self, grid, 0, "Setup", "Check that everything the app needs is ready.",
             self.open_btn)
        self.integrate_btn = style.button(integrate_label(), variant="secondary",
                                          size="sm", parent=self,
                                          name="SuSettingsIntegrate",
                                          on_click=lambda: run_integrate(self))
        self.integrate_labels = _row(self, grid, 1, "Applications menu", "",
                                     self.integrate_btn)
        self.report_btn = style.button("Copy setup report", variant="secondary",
                                       size="sm", parent=self, name="SuSettingsReport",
                                       on_click=self._report)
        self.report_labels = _row(self, grid, 2, "Setup report",
                                  "What the app found on this computer, to paste "
                                  "into a support message.", self.report_btn)
        self.extras_btn = style.button("Optional extras…", variant="secondary",
                                       size="sm", parent=self, name="SuSettingsExtras",
                                       on_click=lambda: _open_step("tools", self))
        _row(self, grid, 3, "Optional extras", "Tools you need only for some projects.",
             self.extras_btn)
        lay.addLayout(grid)
        # No "Changes here apply right away." here: these rows are buttons,
        # and the caption sat on top of the engine form, which Save writes
        # (final review: settings-apply-caption).
        self._sync_integrate()

    def _sync_integrate(self):
        try:
            show = _integrate_when()
        except Exception:                              # noqa: BLE001
            show = False
        if show:
            self.integrate_btn.setText(
                "Use this version in the menu" if "Use" in integrate_label()
                else "Add to applications menu")
        for w in (self.integrate_btn,) + tuple(self.integrate_labels):
            w.setVisible(show and w is not self.integrate_labels[1])

    def _report(self):
        from . import setup_ui
        if self._worker is not None:
            return
        self.report_btn.setEnabled(False)
        self.report_btn.setText("Checking…")
        w = setup_ui.CheckWorker()
        w.done.connect(self._reported)
        self._worker = w
        w.start()

    @QtCore.Slot(object)
    def _reported(self, checks):
        from . import setup_check
        self._worker = None
        _copy(setup_check.report_text(checks))
        self.report_btn.setEnabled(True)
        self.report_btn.setText("Copied")
        QtCore.QTimer.singleShot(2500, self._report_label)

    def _report_label(self):
        if _alive(self):
            self.report_btn.setText("Copy setup report")

    def restyle(self):
        pass


class _UpdatesRow(QtWidgets.QWidget):
    def __init__(self, parent=None):
        from . import settings
        super().__init__(parent)
        self.setObjectName("SuSettingsUpdatesRow")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.box = QtWidgets.QCheckBox("Tell me when a new version is out", self)
        self.box.setObjectName("SuSettingsUpdates")
        try:
            on = settings.load().get("update_check") is True
        except Exception:                              # noqa: BLE001
            on = False
        self.box.setChecked(on)
        self.box.toggled.connect(self._toggled)
        lay.addWidget(self.box)
        hlp = QtWidgets.QLabel("Asks github.com once a day which version is newest. "
                               "It sends only the app's version.", self)
        hlp.setProperty("textRole", "secondary")
        hlp.setWordWrap(True)
        lay.addWidget(hlp)
        lay.addWidget(_caption(self))

    def _toggled(self, on):
        from . import settings
        settings.update(update_check=bool(on))

    def restyle(self):
        pass


def home_factory(container):
    """home.setup: the Home chips. container.home is the HomeView."""
    return HomeChips(container, home=getattr(container, "home", None))


def settings_setup_rows(container):
    """settings.setup (#SuSettingsSetup), top of the "AI engine" page."""
    return _SetupRows(container)


def settings_updates_row(container):
    """settings.updates (#SuSettingsUpdatesRow), on the "About" page."""
    return _UpdatesRow(container)


# ----------------------------------------------------- actions (callbacks)
def _open_step(step, source=None):
    from . import setup_ui
    return setup_ui.open_setup(step, _window(source))


def install_label():
    """The engine notice's install action: "Install Claude Code", "How to
    install Codex", ... Starts no process."""
    from . import engine, setup_check
    return setup_check.INSTALL_ACTIONS[engine.current()].label


def install_when():
    from . import engine, setup_check
    return engine.current() in setup_check.INSTALL_ACTIONS


def _register():
    ui_slots.register("home.setup", "setup", home_factory)
    ui_slots.register("settings.setup", "setup", settings_setup_rows)
    ui_slots.register("settings.updates", "updates", settings_updates_row)
    ui_slots.register_action("notice.engine_install", "setup", install_label,
                             lambda source=None: _open_step("engine", source),
                             when=install_when)
    ui_slots.register_action("notice.signin", "setup", "Sign in here",
                             lambda source=None: _open_step("signin", source))
    ui_slots.register_action("menu.settings", "setup", MENU_LABEL,
                             lambda source=None: _open_step(None, source))
    ui_slots.register_action("menu.settings", "integrate", integrate_label,
                             run_integrate, order=110, when=_integrate_when)
    ui_slots.register_action("palette", "setup", MENU_LABEL,
                             lambda source=None: _open_step(None, source))


_register()


# -------------------------------------------------------------- start-up
def start(mw, on_setup_not_needed=None):
    """At start-up, once the window is up (the shell's first-run hook):
    connect setup_ui.EVENTS.changed to the chips, run the first check
    1.5 s later (it opens the setup window, or calls on_setup_not_needed,
    which runs the tour logic), and the update check 20 s later (it makes
    a request only when the user said yes). The chips first show the
    cached update answer, with no request."""
    hub = _hub()
    hub.mw = mw
    hub.on_not_needed = on_setup_not_needed
    try:
        from . import setup_ui
        if not hub.events_connected:
            setup_ui.EVENTS.changed.connect(hub.setup_changed)
            hub.events_connected = True
    except Exception as exc:                           # noqa: BLE001
        _log("setup events: %r" % (exc,))
    refresh_chips()
    QtCore.QTimer.singleShot(FIRST_CHECK_MS, _first_check)
    QtCore.QTimer.singleShot(UPDATE_CHECK_MS, _update_tick)


def _first_check():
    try:
        from . import setup_ui
        w = setup_ui.CheckWorker(("engine", "signin", "freecadcmd"))
        w.done.connect(_hub().first_checks)
        w.start()
    except Exception as exc:                           # noqa: BLE001
        _log("first check: %r" % (exc,))
        _not_needed()


def _not_needed():
    fn = _hub().on_not_needed
    if fn is not None:
        try:
            fn()
        except Exception as exc:                       # noqa: BLE001
            _log("tour: %r" % (exc,))


def _on_first_checks(checks):
    global _LAST_CHECKS
    from . import settings, setup_ui
    _LAST_CHECKS = list(checks)
    refresh_chips(checks=_LAST_CHECKS)
    try:
        show = setup_ui.should_show_setup(settings.load(), os.environ, _LAST_CHECKS)
    except Exception as exc:                           # noqa: BLE001
        _log("setup decision: %r" % (exc,))
        show = False
    if show:
        setup_ui.open_setup(setup_ui.first_failing(_LAST_CHECKS), _hub().mw)
    else:
        _not_needed()


def _update_tick():
    try:
        start_update_check()
    except Exception as exc:                           # noqa: BLE001
        _log("update tick: %r" % (exc,))


def shutdown(timeout_ms=20000):
    """Wait for the update and integrate workers and setup_ui's checks.
    True when none is left running."""
    end = time.monotonic() + timeout_ms / 1000.0
    for w in list(_WORKERS):
        left = max(0, int((end - time.monotonic()) * 1000))
        try:
            w.wait(left)
        except RuntimeError:
            pass
    ok = not any(w.isRunning() for w in list(_WORKERS) if _alive(w))
    import sys
    mod = sys.modules.get(__package__ + ".setup_ui") if __package__ else None
    if mod is not None:
        left = max(0, int((end - time.monotonic()) * 1000))
        ok = mod.shutdown(left) and ok
    return ok
