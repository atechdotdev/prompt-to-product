"""command_palette - find any command by typing (Ctrl+K, R1580, UI spec I).

One small window over the main window: a line to type in and the list of
what Prompt2Product can do, best match first. Enter runs the top (or the
picked) row and closes; Esc closes.

The rows come from the lists the app already has, so the palette cannot
drift from the menus:

    shell.TOOL_COMMANDS     section "Tools"             run_command_action
    shell.EXPORT_COMMANDS   section "Export and share"  run_command_action
    shell.SHORTCUTS         section "Go to"             _shortcut_fn
    shell.settings_entries  section "Settings"          the gear menu's own
    shell._TOOLS            section "View"              click_tool
    ui_slots "palette"      section "More"              callback(dialog)

rank(query, entries) scores a row 4 when its label starts with the query,
3 when a word of it does, 2 for a substring, 1 when the query's letters
appear in order; 0 drops it. Ties keep the table order.
"""
import collections
import re
import traceback

from PySide6 import QtCore, QtGui, QtWidgets

from . import style

#: One row: what it says, its section, the key text ("" for none), what it
#: does, and (for TOOL_COMMANDS / EXPORT_COMMANDS) the command's key.
Entry = collections.namedtuple("Entry", "label section key run cmd",
                               defaults=(None,))

SECTIONS = ("Tools", "Export and share", "Go to", "Settings", "View", "More")
PLACEHOLDER = "Type a command…"
FOOTER = "Enter to run · Esc to close"
WIDTH, MAX_HEIGHT = 560, 420
#: The palette's own row in SHORTCUTS: not listed in itself.
SELF_ID = "palette"
#: TOOL_COMMANDS / EXPORT_COMMANDS key -> the SHORTCUTS row that does the
#: same thing: the command row shows that key, and the shortcut is not
#: listed again under "Go to". (Not by name: the command "sheet" is the
#: review sheet, the shortcut "sheet" is the shortcut sheet.)
SHORTCUT_OF = {"measure": "measure", "section": "section", "dims": "dims",
               "part": "part", "explode": "explode"}
#: View-bar tools not listed under "View": they are command rows under
#: another name (the bar's Export button, key "files", is the command
#: "Export for print", R940).
VIEW_SKIP = ("files",)

QSS = """
#CommandPalette {{ background: {panel}; border: 1px solid {line_strong};
    border-radius: {r_xl}px; }}
#PaletteList {{ background: transparent; border: none; color: {text};
    font-family: {UI}; font-size: {fs_body}px; outline: 0; }}
#PaletteList::item {{ border-radius: {r_md}px; padding: {sp_4}px {sp_8}px; }}
#PaletteList::item:selected {{ background: {hover}; color: {text}; }}
"""


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent palette] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def _plain(label):
    """A menu label as a palette row: no trailing "…" and no key hint such
    as " (E)" (the key has its own column)."""
    text = str(label).rstrip().rstrip("…").rstrip(".").rstrip()
    return re.sub(r"\s*\([^()]{1,3}\)$", "", text)


# ------------------------------------------------------------------ entries
def entries(shell=None, slots=None):
    """Every row, in section order. `shell` / `slots` stand in for the
    modules in tests. Never raises: a source that fails is logged and
    left out."""
    if shell is None:
        from . import shell
    if slots is None:
        from . import ui_slots as slots
    out = []
    seen = set()

    def add(e):
        out.append(e)
        seen.add(e.label.lower())

    keys = {}
    try:
        keys = {sid: key for sid, key, _t, _s in shell.SHORTCUTS}
    except Exception as exc:                           # noqa: BLE001
        _log("SHORTCUTS: %r" % (exc,))

    def key_text(sid):
        k = keys.get(sid)
        if not k:
            return ""
        try:
            return shell.key_text(k)
        except Exception:                              # noqa: BLE001
            return k

    commands = set()
    for table, section in (("TOOL_COMMANDS", "Tools"),
                           ("EXPORT_COMMANDS", "Export and share")):
        try:
            rows = list(getattr(shell, table))
        except Exception as exc:                       # noqa: BLE001
            _log("%s: %r" % (table, exc))
            continue
        for _cid, label, _tip, key in rows:
            commands.add(key)
            add(Entry(_plain(label), section, key_text(SHORTCUT_OF.get(key)),
                      (lambda k=key: shell.run_command_action(k)), key))

    try:
        for sid, key, text, _sec in shell.SHORTCUTS:
            if sid == SELF_ID or (sid in SHORTCUT_OF.values() and
                                  sid in commands):
                continue                # Measure, Dimensions...: listed above
            add(Entry(_plain(text), "Go to", key_text(sid),
                      (lambda s=sid: shell._shortcut_fn(s)())))
    except Exception as exc:                           # noqa: BLE001
        _log("Go to: %r" % (exc,))

    try:
        for label, run in shell.settings_entries():
            add(Entry(_plain(label), "Settings", "", run))
    except Exception as exc:                           # noqa: BLE001
        _log("Settings: %r" % (exc,))

    try:
        for key, info in sorted(getattr(shell, "_TOOLS", {}).items()):
            label = (info or {}).get("label")
            if not label or key in commands or key in keys or \
                    key in VIEW_SKIP or _plain(label).lower() in seen:
                continue                # already a row, under another name
            add(Entry(_plain(label), "View", key_text(key),
                      (lambda k=key: shell.click_tool(k) or shell.run_tool(k))))
    except Exception as exc:                           # noqa: BLE001
        _log("View: %r" % (exc,))

    try:
        for label, callback in slots.actions("palette"):
            if _plain(label).lower() in seen:
                continue                # already there from menu.settings
            add(Entry(_plain(label), "More", "",
                      (lambda cb=callback: cb(_DIALOG.get("dlg")))))
    except Exception as exc:                           # noqa: BLE001
        _log("More: %r" % (exc,))
    return out


# ------------------------------------------------------------------ ranking
def score(query, label):
    """4 label starts with the query, 3 a word starts with it, 2 a
    substring, 1 the letters in order, 0 no match. Case-insensitive."""
    q = " ".join(str(query).lower().split())
    if not q:
        return 4
    text = str(label).lower()
    if text.startswith(q):
        return 4
    words = text.replace("/", " ").replace("(", " ").replace("-", " ").split()
    if any(w.startswith(q) for w in words):
        return 3
    if q in text:
        return 2
    it = iter(text)
    if all(ch in it for ch in q.replace(" ", "")):
        return 1
    return 0


def rank(query, rows=None):
    """The rows that match `query`, best first; ties keep the table order.
    An empty query lists every row in section order."""
    rows = entries() if rows is None else list(rows)
    scored = [(score(query, e.label), i, e) for i, e in enumerate(rows)]
    return [e for s, i, e in sorted((x for x in scored if x[0] > 0),
                                    key=lambda x: (-x[0], x[1]))]


# ------------------------------------------------------------------- dialog
_DIALOG = {}


class PaletteDialog(QtWidgets.QDialog):
    """The palette window: objectName CommandPalette, a PaletteInput line,
    a PaletteList list and a caption footer."""

    def __init__(self, parent=None, rows=None):
        super().__init__(parent)
        self.setObjectName("CommandPalette")
        self.setWindowTitle("Find a command")
        self.setAccessibleName("Find a command")
        self.setWindowFlags(QtCore.Qt.Popup | QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self._all = list(entries() if rows is None else rows)
        self.shown = []
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(8)
        box = QtWidgets.QWidget()
        box.setProperty("atech", "true")
        bl = QtWidgets.QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        self.input = QtWidgets.QLineEdit()
        self.input.setObjectName("PaletteInput")
        self.input.setPlaceholderText(PLACEHOLDER)
        self.input.setAccessibleName("Command")
        self.input.setClearButtonEnabled(True)
        self.input.installEventFilter(self)
        bl.addWidget(self.input)
        lay.addWidget(box)
        self.model = QtGui.QStandardItemModel(self)
        self.list = QtWidgets.QListView()
        self.list.setObjectName("PaletteList")
        self.list.setModel(self.model)
        self.list.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(QtCore.Qt.ElideRight)
        self.list.activated.connect(lambda _i: self.run_current())
        self.list.clicked.connect(lambda _i: self.run_current())
        lay.addWidget(self.list, 1)
        foot = QtWidgets.QLabel(FOOTER)
        foot.setObjectName("PaletteFooter")
        foot.setProperty("textRole", "caption")
        lay.addWidget(foot)
        self.input.textChanged.connect(self.refilter)
        self.restyle()
        self.refilter("")
        self.resize(WIDTH, MAX_HEIGHT)

    def restyle(self):
        self.setStyleSheet(style.qss(QSS, components=True))

    def refilter(self, text=None):
        q = self.input.text() if text is None else text
        self.shown = rank(q, self._all)
        self.model.clear()
        for e in self.shown:
            label = e.label + ("   %s" % e.key if e.key else "")
            it = QtGui.QStandardItem(label)
            it.setToolTip("%s: %s" % (e.section, e.label))
            it.setData(e.section, QtCore.Qt.UserRole + 1)
            self.model.appendRow(it)
        if self.shown:
            self.list.setCurrentIndex(self.model.index(0, 0))

    def current(self):
        i = self.list.currentIndex().row()
        return self.shown[i] if 0 <= i < len(self.shown) else None

    def step(self, by):
        n = len(self.shown)
        if not n:
            return
        i = self.list.currentIndex().row()
        i = min(max(i + by, 0), n - 1)
        self.list.setCurrentIndex(self.model.index(i, 0))

    def run_current(self):
        """Run the selected row and close. A run that raises is logged,
        never shown as a traceback; the palette closes either way."""
        e = self.current()
        self.accept()
        if e is None:
            return None
        try:
            return e.run()
        except Exception:                              # noqa: BLE001
            _log("%s failed:\n%s" % (e.label, traceback.format_exc()))
            return None

    def eventFilter(self, obj, ev):                    # noqa: N802
        if obj is self.input and ev.type() == QtCore.QEvent.KeyPress:
            k = ev.key()
            if k == QtCore.Qt.Key_Down:
                self.step(1)
                return True
            if k == QtCore.Qt.Key_Up:
                self.step(-1)
                return True
            if k in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                self.run_current()
                return True
            if k == QtCore.Qt.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(obj, ev)

    def place(self, avail=None):
        """560 px wide, at most 420 high, fitted to the screen and centred
        on the parent window (or the screen)."""
        style.fit_to_screen(self, WIDTH, MAX_HEIGHT, avail=avail)
        host = self.parentWidget()
        if host is not None and host.isVisible():
            c = host.frameGeometry().center()
        else:
            scr = QtGui.QGuiApplication.primaryScreen()
            c = scr.availableGeometry().center() if scr else QtCore.QPoint(0, 0)
        g = self.frameGeometry()
        g.moveCenter(c)
        top = g.top() if host is None else min(
            g.top(), host.frameGeometry().top() + 80)
        self.move(g.left(), max(top, 0))


def open_palette(parent=None, rows=None):
    """Show the palette over `parent` (the main window). Returns it."""
    old = _DIALOG.get("dlg")
    try:
        if old is not None:
            old.close()
    except RuntimeError:
        pass
    dlg = PaletteDialog(parent, rows=rows)
    _DIALOG["dlg"] = dlg
    dlg.place()
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    dlg.input.setFocus(QtCore.Qt.PopupFocusReason)
    return dlg
