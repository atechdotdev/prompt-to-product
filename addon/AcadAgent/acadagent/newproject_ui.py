"""newproject_ui - the New project sheet (R1710, plan step 4.1).

Every way of starting a new product opens this sheet first: Home's prompt
and its Start button, Home's "New empty project" and "New project" card,
the sidebar's project menu, the chat's welcome card and the tour's last
page (all through shell.open_new_project). Nothing is sent to the agent
until the person presses the sheet's one primary button.

    1 What are you making?   the prompt (prefilled), and files to look at
    2 What should come out?  a working product, or just the shape
    3 Look                   style_ui's chips and colour sets (embedded)
    4 Size                   the agent decides, three sizes, or my own
    5 Parts and printer      the Atech modules (working product only),
                             the printer and the material
    6 Before it builds       ask me first, or just build it
    footer                   the AI engine's state, Cancel, Start designing

The form is agent_kit/p2p_setup.py. It is saved in the chat workspace as
setup.json (the project file carries it: projects_store.CARRIED), where the
agent's brief reads it (p2p_brief.apply_setup) and hw_mode reads the
project's own mode (install() sets hw_mode's project source).

Esc and Cancel keep what was typed for the next time the sheet opens. A
failure anywhere here never stops a project from starting: shell falls
back to starting it as before.

Colours and sizes: tokens and scale placeholders only (the UI lint).
"""
import copy
import os
import sys
import weakref

from PySide6 import QtCore, QtGui, QtWidgets

from . import style

KIT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_kit")

#: Every word the sheet puts on screen.
TEXT = {
    "title": "New project",
    "sub": "Say what to make. Everything else has a default, so you can "
           "start right away.",
    "what": "What are you making?",
    "what_hint": "For example: a desk buddy with a button that plays a "
                 "sound, and a light that glows red when the room is hot",
    "attach": "Add pictures or files…",
    "attach_tip": "Pictures and 3D files the agent should look at: PNG, "
                  "JPG, STEP, STL, 3MF, OBJ or GLB",
    "attach_title": "Add pictures or files",
    "attach_filter": "Pictures and 3D files (%s)",
    "attach_line": "Pictures or 3D files the agent should look at.",
    "attach_full": "That is as many files as one message can take (%d).",
    "remove": "Remove %s",
    "out": "What should come out?",
    "product": "A working product",
    "product_line": "The shape with the Atech board, modules, wiring and "
                    "firmware.",
    "cad": "Just the shape",
    "cad_line": "A 3D model to print. No electronics.",
    "look": "Look",
    "colours": "Colours",
    "agent_colours": "The agent picks a look and colours that suit the product.",
    "front": "Text on the front (optional)",
    "front_hint": "Up to 24 letters",
    "font_line": "This look's lettering cannot draw %s, so it was left out.",
    "size": "Size",
    "size_auto": "Let the agent decide",
    "size_pocket": "Fits in a pocket",
    "size_hand": "Fits in a hand",
    "size_desk": "Sits on a desk",
    "size_custom": "My own size",
    "size_auto_line": "The agent picks a size that suits the product.",
    "size_class_line": "Up to %s mm.",
    "size_custom_line": "The largest it may be. Leave a box at \"any\" when "
                        "that side does not matter.",
    "width": "Width", "depth": "Depth", "height": "Height", "any": "any",
    "parts": "Parts and printing",
    "parts_cad": "Printing",
    "modules": "Atech modules",
    "mod_auto": "Let the agent choose",
    "mod_pick": "I'll pick them",
    "mod_auto_line": "The agent picks the modules the product needs.",
    "mod_pick_line": "How many of each. The USB-C module for power is "
                     "always added.",
    "printer": "Printer",
    "any_printer": "Any printer",
    "material": "Material",
    "material_line": "PLA prints easily. PETG is tougher and takes heat and sun.",
    "before": "Before it builds",
    "ask": "Ask me first",
    "ask_line": "The agent asks a few questions and shows you directions "
                "to pick from.",
    "build": "Just build it",
    "build_line": "The agent starts on the design straight away.",
    "cancel": "Cancel",
    "start": "Start designing",
    "start_empty": "Create empty project",
    "start_tip": "Makes the project, and the agent starts on it (%s).",
    "empty_tip": "Makes an empty project. Nothing is sent to the agent.",
    "setup": "Set up the AI engine…",
    "setup_tip": "The AI engine is needed before the agent can design.",
    "signin": "Sign in to the AI engine…",
    "engine_ready": "The AI engine is ready.",
    "engine_checking": "Checking the AI engine…",
    "engine_missing": "The AI engine is not installed yet.",
    "engine_signin": "You are not signed in to the AI engine.",
    "engine_unknown": "Could not check the AI engine. You can still start.",
}

#: The engine states the footer shows.
READY, CHECKING, MISSING, SIGNIN, UNKNOWN = (
    "ready", "checking", "missing", "signin", "unknown")
ENGINE_WORDS = {READY: "engine_ready", CHECKING: "engine_checking",
                MISSING: "engine_missing", SIGNIN: "engine_signin",
                UNKNOWN: "engine_unknown"}
ENGINE_ROLE = {READY: "ok", CHECKING: "secondary", MISSING: "fail",
               SIGNIN: "warn", UNKNOWN: "secondary"}
#: setup_ui's dot per engine state.
ENGINE_DOT = {READY: "pass", CHECKING: None, MISSING: "missing",
              SIGNIN: "unknown", UNKNOWN: None}

SIZE_TEXT = (("auto", "size_auto"), ("pocket", "size_pocket"),
             ("hand", "size_hand"), ("desk", "size_desk"),
             ("custom", "size_custom"))

#: The width and height the sheet asks for (fit_to_screen clamps them).
WIDTH, HEIGHT = 760, 860

NEWPROJECT_QSS = """
QDialog#NewProjectSheet {{ background: {panel}; }}
QFrame#NpHead {{ background: {panel}; border: none; border-bottom: 1px solid {line}; }}
QFrame#NpFoot {{ background: {panel}; border: none; border-top: 1px solid {line}; }}
QScrollArea#NpBody {{ background: {panel}; border: none; }}
QWidget#NpInner {{ background: {panel}; }}
QLabel#NpSectionTitle {{
    color: {text}; font-family: {UI}; font-size: {fs_lead}px; font-weight: {fw_semibold};
}}
QLabel#NpFieldLabel {{
    color: {text}; font-family: {UI}; font-size: {fs_body}px; font-weight: {fw_medium};
}}
QFrame#NpChoice {{
    background: {panel}; border: 1px solid {line}; border-radius: {r_lg}px;
}}
QFrame#NpChoice:hover {{ border-color: {line_strong}; }}
QFrame#NpChoice[checked="true"] {{ background: {card}; border: 2px solid {text}; }}
QWidget[atech="true"] QRadioButton[choiceCard="true"] {{
    color: {text}; font-family: {UI}; font-size: {fs_body}px; font-weight: {fw_semibold};
}}
QFrame#NpRefChip {{
    background: {sunken}; border: 1px solid {line}; border-radius: {r_md}px;
}}
QWidget#NpModuleGrid {{ background: transparent; }}
QLabel#NpModuleName {{ color: {text}; font-family: {UI}; font-size: {fs_body}px; }}
QLabel#NpModuleName[picked="true"] {{ font-weight: {fw_semibold}; }}
"""

_OPEN = []           # the open sheet (one at a time)
#: What a cancelled sheet held, for the next time it opens.
_DRAFT = {"form": None}
#: settings keys: the printer and material the person last started with
LAST_PRINTER = "newproject_printer"
LAST_MATERIAL = "newproject_material"


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent newproject] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def P():
    """agent_kit/p2p_setup (imported on first use)."""
    if KIT_DIR not in sys.path:
        sys.path.append(KIT_DIR)
    import p2p_setup
    return p2p_setup


def _qss():
    return style.qss(NEWPROJECT_QSS, components=True, reset=False)


def _key_text(key):
    try:
        from . import shell
        return shell.key_text(key)
    except Exception:                                  # noqa: BLE001
        return QtGui.QKeySequence(key).toString(QtGui.QKeySequence.NativeText) or key


def _repolish(w):
    st = w.style()
    st.unpolish(w)
    st.polish(w)
    w.update()


def _label(text, role="body", name=None, wrap=True, parent=None):
    lab = QtWidgets.QLabel(text, parent)
    lab.setProperty("textRole", role)
    lab.setWordWrap(wrap)
    if name:
        lab.setObjectName(name)
    return lab


# ------------------------------------------------------------ the engine
def engine_state(checks):
    """READY, MISSING, SIGNIN or UNKNOWN from setup_check results (the
    "engine" and "signin" checks); UNKNOWN for none."""
    try:
        from .setup_check import MISSING as C_MISSING, PASS as C_PASS
        by = {c.id: c.state for c in (checks or ())}
    except Exception:                                  # noqa: BLE001
        return UNKNOWN
    eng, sign = by.get("engine"), by.get("signin")
    if eng == C_MISSING:
        return MISSING
    if sign == C_MISSING:
        return SIGNIN
    if eng == C_PASS and sign == C_PASS:
        return READY
    return UNKNOWN


def cached_engine_state():
    """The state from the app's start-up check (setup_chips), or None."""
    try:
        from . import setup_chips
        checks = setup_chips._LAST_CHECKS
    except Exception:                                  # noqa: BLE001
        return None
    if not checks:
        return None
    st = engine_state(checks)
    return None if st == UNKNOWN else st


# ------------------------------------------------------------ the widgets
class ChoiceCard(QtWidgets.QFrame):
    """A large choice: a radio button (the title, which a screen reader
    reads) and one line under it saying what you get. A click anywhere on
    the card picks it."""

    def __init__(self, title, line, name, group, parent=None):
        super().__init__(parent)
        self.setObjectName("NpChoice")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setAttribute(QtCore.Qt.WA_Hover, True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setProperty("checked", "false")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(4)
        self.radio = QtWidgets.QRadioButton(title, self)
        self.radio.setObjectName("NpChoice_%s" % name)
        self.radio.setProperty("choiceCard", "true")
        self.radio.setProperty("choiceName", name)
        self.radio.setAccessibleName(title)
        self.radio.setAccessibleDescription(line)
        group.addButton(self.radio)
        lay.addWidget(self.radio)
        self.line = _label(line, "secondary", "NpChoiceLine", parent=self)
        ind = self.radio.style().pixelMetric(
            QtWidgets.QStyle.PM_ExclusiveIndicatorWidth, None, self.radio)
        gap = self.radio.style().pixelMetric(
            QtWidgets.QStyle.PM_RadioButtonLabelSpacing, None, self.radio)
        self.line.setContentsMargins(max(0, ind) + max(4, gap), 0, 0, 0)
        lay.addWidget(self.line)
        lay.addStretch(1)
        self.radio.toggled.connect(self._sync)

    def _sync(self, on):
        self.setProperty("checked", "true" if on else "false")
        _repolish(self)

    def mouseReleaseEvent(self, ev):                   # noqa: N802
        if ev.button() == QtCore.Qt.LeftButton and \
                self.rect().contains(ev.position().toPoint()):
            self.radio.setChecked(True)
            self.radio.setFocus(QtCore.Qt.MouseFocusReason)
            ev.accept()
            return
        super().mouseReleaseEvent(ev)


class _Flow(QtWidgets.QLayout):
    """Widgets in rows that wrap to the width (shell.FlowRow without the
    shell import)."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self._gap = spacing

    def addItem(self, item):                           # noqa: N802
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):                               # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):                               # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):                     # noqa: N802
        return QtCore.Qt.Orientations(0)

    def hasHeightForWidth(self):                       # noqa: N802
        return True

    def heightForWidth(self, w):                       # noqa: N802
        return self._place(QtCore.QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):                       # noqa: N802
        super().setGeometry(rect)
        self._place(rect, False)

    def sizeHint(self):                                # noqa: N802
        return self.minimumSize()

    def minimumSize(self):                             # noqa: N802
        s = QtCore.QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _place(self, rect, test):
        x, y, row = rect.x(), rect.y(), 0
        for it in self._items:
            w = it.widget()
            if w is not None and w.isHidden():
                continue
            hint = it.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x = rect.x()
                y += row + self._gap
                row = 0
            if not test:
                it.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
            x += hint.width() + self._gap
            row = max(row, hint.height())
        return y + row - rect.y()


class _FlowBox(QtWidgets.QWidget):
    """A widget whose children wrap in rows (its height follows its width)."""

    def __init__(self, parent=None, spacing=8, name=None):
        super().__init__(parent)
        if name:
            self.setObjectName(name)
        sp = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                   QtWidgets.QSizePolicy.Maximum)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self.flow = _Flow(self, spacing)

    def add(self, w):
        self.flow.addWidget(w)
        return w


# ------------------------------------------------------------- the sheet
class NewProjectSheet(QtWidgets.QDialog):
    """The New project sheet. `text`: the prompt to prefill; `form`: a
    p2p_setup form to start from (a draft); `engine`: the engine state to
    show (None: measure it); `on_start(message, form)`: what the primary
    button does once the engine is ready (default: shell.start_project).

    started(result) after the primary button started the project;
    cancelled(prompt) after Esc, Cancel or the close box (the draft is kept).
    """

    started = QtCore.Signal(object)
    cancelled = QtCore.Signal(str)

    #: Tests and the screenshot harness set False: no engine check runs.
    RUN_CHECK = True

    def __init__(self, parent=None, text="", form=None, engine=None,
                 on_start=None):
        super().__init__(parent)
        self.setObjectName("NewProjectSheet")
        self.setWindowTitle(TEXT["title"])
        self.setAccessibleName(TEXT["title"])
        self.setProperty("atech", "true")
        self.setModal(True)
        self._on_start = on_start
        self._engine = None
        self._worker = None
        self._done = False
        self._refs = []
        self._syncing = False
        self.setStyleSheet(_qss())

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # -- head
        head = QtWidgets.QFrame(self)
        head.setObjectName("NpHead")
        hl = QtWidgets.QVBoxLayout(head)
        hl.setContentsMargins(24, 20, 24, 16)
        hl.setSpacing(4)
        self.title = _label(TEXT["title"], "title", "NpTitle", parent=head)
        hl.addWidget(self.title)
        self.sub = _label(TEXT["sub"], "secondary", "NpSub", parent=head)
        hl.addWidget(self.sub)
        root.addWidget(head)

        # -- body
        self.body = QtWidgets.QScrollArea(self)
        self.body.setObjectName("NpBody")
        self.body.setWidgetResizable(True)
        self.body.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.body.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        inner.setObjectName("NpInner")
        inner.setProperty("atech", "true")
        self.inner = inner
        self.body.setWidget(inner)
        root.addWidget(self.body, 1)
        lay = QtWidgets.QVBoxLayout(inner)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(24)
        self._lay = lay
        self.sections = {}

        self._build_what(lay)
        self._build_out(lay)
        self._build_look(lay)
        self._build_size(lay)
        self._build_parts(lay)
        self._build_before(lay)
        lay.addStretch(1)

        # -- foot
        foot = QtWidgets.QFrame(self)
        foot.setObjectName("NpFoot")
        fl = QtWidgets.QHBoxLayout(foot)
        fl.setContentsMargins(24, 12, 24, 12)
        fl.setSpacing(8)
        self.engine_dot = QtWidgets.QLabel(foot)
        self.engine_dot.setObjectName("NpEngineDot")
        self.engine_dot.setFixedSize(12, 12)
        fl.addWidget(self.engine_dot, 0, QtCore.Qt.AlignVCenter)
        self.engine_line = _label("", "secondary", "NpEngineLine", parent=foot)
        self.engine_line.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                       QtWidgets.QSizePolicy.Preferred)
        fl.addWidget(self.engine_line, 1)
        self.cancel_btn = style.button(TEXT["cancel"], "secondary", "md",
                                       name="NpCancel", parent=foot,
                                       on_click=self.reject)
        self.go = style.button(TEXT["start"], "primary", "md", name="NpStart",
                               parent=foot, on_click=self.primary)
        for b in (self.cancel_btn, self.go):
            b.setAutoDefault(False)
            b.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            fl.addWidget(b, 0, QtCore.Qt.AlignVCenter)
        root.addWidget(foot)

        for b in self.findChildren(QtWidgets.QPushButton):
            b.setAutoDefault(False)
            b.setDefault(False)

        self.load(form if form is not None else self._defaults(), text)
        self.set_engine(engine if engine is not None else
                        (cached_engine_state() or CHECKING))
        if engine is None and self.RUN_CHECK:
            self.recheck()
        try:
            from . import setup_ui
            setup_ui.EVENTS.changed.connect(self._engine_changed)
        except Exception as exc:                       # noqa: BLE001
            _log("setup events: %r" % (exc,))
        try:
            style.fit_to_screen(self, WIDTH, HEIGHT)
        except Exception as exc:                       # noqa: BLE001
            _log("sheet size: %r" % (exc,))
        self.prompt.setFocus(QtCore.Qt.OtherFocusReason)

    # ------------------------------------------------------------ builders
    def _section(self, lay, key, title):
        box = QtWidgets.QWidget(self.inner)
        box.setObjectName("NpSection_%s" % key)
        v = QtWidgets.QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        head = QtWidgets.QLabel(title, box)
        head.setObjectName("NpSectionTitle")
        head.setAccessibleName(title)
        v.addWidget(head)
        box.head = head
        lay.addWidget(box)
        self.sections[key] = box
        return v

    def _field(self, text, parent):
        lab = QtWidgets.QLabel(text, parent)
        lab.setObjectName("NpFieldLabel")
        return lab

    def _radios(self, parent, items, name):
        """A row of real radio buttons that wraps; returns (box, group,
        {key: radio})."""
        box = _FlowBox(parent, 16, name)
        group = QtWidgets.QButtonGroup(box)
        group.setExclusive(True)
        out = {}
        for key, text in items:
            r = QtWidgets.QRadioButton(text, box)
            r.setObjectName("%s_%s" % (name, key))
            r.setProperty("choice", key)
            r.setAccessibleName(text)
            group.addButton(r)
            box.add(r)
            out[key] = r
        return box, group, out

    def _build_what(self, lay):
        v = self._section(lay, "what", TEXT["what"])
        self.prompt = QtWidgets.QPlainTextEdit(self.inner)
        self.prompt.setObjectName("NpPrompt")
        self.prompt.setPlaceholderText(TEXT["what_hint"])
        self.prompt.setAccessibleName(TEXT["what"])
        self.prompt.setTabChangesFocus(True)
        fm = self.prompt.fontMetrics()
        self.prompt.setFixedHeight(fm.lineSpacing() * 4 + 20)
        self.prompt.installEventFilter(self)
        self.prompt.textChanged.connect(self._sync_go)
        self.sections["what"].head.setBuddy(self.prompt)
        v.addWidget(self.prompt)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        self.attach_btn = style.button(TEXT["attach"], "secondary", "sm",
                                       icon="file-plus", name="NpAttach",
                                       tip=TEXT["attach_tip"], parent=self.inner,
                                       on_click=self.pick_files)
        self.attach_btn.setAccessibleName(TEXT["attach"])
        self.attach_btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed,
                                      QtWidgets.QSizePolicy.Fixed)
        row.addWidget(self.attach_btn, 0, QtCore.Qt.AlignVCenter)
        self.attach_line = _label(TEXT["attach_line"], "caption", "NpAttachLine",
                                  parent=self.inner)
        row.addWidget(self.attach_line, 1, QtCore.Qt.AlignVCenter)
        v.addLayout(row)
        self.refs_box = _FlowBox(self.inner, 8, "NpRefs")
        self.refs_box.hide()
        v.addWidget(self.refs_box)

    def _build_out(self, lay):
        v = self._section(lay, "out", TEXT["out"])
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        self.mode_group = QtWidgets.QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.card_product = ChoiceCard(TEXT["product"], TEXT["product_line"],
                                       "product", self.mode_group, self.inner)
        self.card_cad = ChoiceCard(TEXT["cad"], TEXT["cad_line"], "cad",
                                   self.mode_group, self.inner)
        self.card_product.radio.setObjectName("NpModeProduct")
        self.card_cad.radio.setObjectName("NpModeCad")
        for c in (self.card_product, self.card_cad):
            row.addWidget(c, 1)
        v.addLayout(row)
        self.mode_group.buttonToggled.connect(self._mode_changed)

    def _build_look(self, lay):
        v = self._section(lay, "look", TEXT["look"])
        self.chips = None
        self.palettes = None
        self.colours_label = None
        try:
            from . import style_ui
            self._style_ui = style_ui
            self.chips = style_ui.StyleChips(self.inner, all_looks=True)
            self.chips.setObjectName("NpStyleChips")
            self.chips.choiceChanged.connect(self._look_changed)
            v.addWidget(self.chips)
            self.look_line = _label(TEXT["agent_colours"], "secondary",
                                    "NpLookLine", parent=self.inner)
            v.addWidget(self.look_line)
            self.colours_box = QtWidgets.QWidget(self.inner)
            cl = QtWidgets.QVBoxLayout(self.colours_box)
            cl.setContentsMargins(0, 4, 0, 0)
            cl.setSpacing(8)
            self.colours_label = self._field(TEXT["colours"], self.colours_box)
            cl.addWidget(self.colours_label)
            self.palettes = style_ui.PaletteRow(self.colours_box)
            self.palettes.paletteChanged.connect(self._palette_picked)
            cl.addWidget(self.palettes)
            frow = QtWidgets.QHBoxLayout()
            frow.setSpacing(12)
            flab = self._field(TEXT["front"], self.colours_box)
            frow.addWidget(flab)
            self.front = QtWidgets.QLineEdit(self.colours_box)
            self.front.setObjectName("NpFrontText")
            self.front.setMaxLength(24)
            self.front.setPlaceholderText(TEXT["front_hint"])
            self.front.setAccessibleName(TEXT["front"])
            self.front.setMaximumWidth(260)
            self.front.textEdited.connect(self._front_edited)
            flab.setBuddy(self.front)
            frow.addWidget(self.front, 1)
            frow.addStretch(0)
            cl.addLayout(frow)
            self.font_line = _label("", "secondary", "NpFontLine",
                                    parent=self.colours_box)
            self.font_line.hide()
            cl.addWidget(self.font_line)
            v.addWidget(self.colours_box)
        except Exception as exc:                       # noqa: BLE001
            _log("look: %r" % (exc,))
            self.sections["look"].hide()

    def _build_size(self, lay):
        v = self._section(lay, "size", TEXT["size"])
        items = [(k, TEXT[t]) for k, t in SIZE_TEXT]
        box, self.size_group, self.size_radios = self._radios(self.inner, items, "NpSize")
        v.addWidget(box)
        self.size_line = _label("", "secondary", "NpSizeLine", parent=self.inner)
        v.addWidget(self.size_line)
        self.custom_box = QtWidgets.QWidget(self.inner)
        self.custom_box.setObjectName("NpCustomSize")
        cl = QtWidgets.QHBoxLayout(self.custom_box)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        self.size_spins = []
        for i, key in enumerate(("width", "depth", "height")):
            if i:
                x = QtWidgets.QLabel("×", self.custom_box)
                x.setProperty("textRole", "secondary")
                cl.addWidget(x)
            lab = self._field(TEXT[key], self.custom_box)
            cl.addWidget(lab)
            sp = QtWidgets.QSpinBox(self.custom_box)
            sp.setObjectName("NpSize_%s" % key)
            sp.setRange(0, 2000)
            sp.setSingleStep(10)
            sp.setSpecialValueText(TEXT["any"])
            sp.setSuffix(" mm")
            sp.setAccessibleName("%s in mm" % TEXT[key])
            sp.setMinimumWidth(96)
            sp.valueChanged.connect(self._sync_go)
            lab.setBuddy(sp)
            cl.addWidget(sp)
            self.size_spins.append(sp)
        cl.addStretch(1)
        v.addWidget(self.custom_box)
        self.size_group.buttonToggled.connect(self._size_changed)

    def _build_parts(self, lay):
        v = self._section(lay, "parts", TEXT["parts"])
        self.modules_box = QtWidgets.QWidget(self.inner)
        ml = QtWidgets.QVBoxLayout(self.modules_box)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(8)
        ml.addWidget(self._field(TEXT["modules"], self.modules_box))
        box, self.mod_group, self.mod_radios = self._radios(
            self.modules_box, [("auto", TEXT["mod_auto"]), ("pick", TEXT["mod_pick"])],
            "NpModules")
        ml.addWidget(box)
        self.mod_line = _label("", "secondary", "NpModulesLine", parent=self.modules_box)
        ml.addWidget(self.mod_line)
        self.mod_grid = QtWidgets.QWidget(self.modules_box)
        self.mod_grid.setObjectName("NpModuleGrid")
        g = QtWidgets.QGridLayout(self.mod_grid)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(4)
        self.mod_spins = {}
        cat = []
        try:
            cat = P().catalog()
        except Exception as exc:                       # noqa: BLE001
            _log("module list: %r" % (exc,))
        half = (len(cat) + 1) // 2
        for i, (key, name) in enumerate(cat):
            col = 0 if i < half else 3
            r = i if i < half else i - half
            lab = QtWidgets.QLabel(name, self.mod_grid)
            lab.setObjectName("NpModuleName")
            lab.setProperty("picked", "false")
            sp = QtWidgets.QSpinBox(self.mod_grid)
            sp.setObjectName("NpModule_%s" % key)
            sp.setRange(0, P().MAX_COUNT)
            sp.setAccessibleName("%s, how many" % name)
            sp.setFixedWidth(72)
            sp.valueChanged.connect(self._sync_go)
            sp.valueChanged.connect(lambda n, lab=lab: self._picked(lab, n))
            lab.setBuddy(sp)
            g.addWidget(lab, r, col)
            g.addWidget(sp, r, col + 1)
            self.mod_spins[key] = sp
        g.setColumnStretch(0, 1)
        g.setColumnMinimumWidth(2, 16)
        g.setColumnStretch(3, 1)
        ml.addWidget(self.mod_grid)
        self.problem_line = _label("", "warn", "NpProblems", parent=self.modules_box)
        self.problem_line.hide()
        ml.addWidget(self.problem_line)
        ml.addSpacing(8)
        v.addWidget(self.modules_box)
        self.mod_group.buttonToggled.connect(self._modules_changed)

        form = QtWidgets.QGridLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        plab = self._field(TEXT["printer"], self.inner)
        self.printer = QtWidgets.QComboBox(self.inner)
        self.printer.setObjectName("NpPrinter")
        self.printer.setAccessibleName(TEXT["printer"])
        self.printer.addItem(TEXT["any_printer"], "any")
        try:
            for key, name, bed in P().printers():
                self.printer.addItem("%s (%s mm)" % (name, " x ".join(
                    "%g" % b for b in bed)), key)
        except Exception as exc:                       # noqa: BLE001
            _log("printers: %r" % (exc,))
        self.printer.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        plab.setBuddy(self.printer)
        form.addWidget(plab, 0, 0)
        form.addWidget(self.printer, 0, 1, QtCore.Qt.AlignLeft)
        mlab = self._field(TEXT["material"], self.inner)
        mbox, self.mat_group, self.mat_radios = self._radios(
            self.inner, [("PLA", "PLA"), ("PETG", "PETG")], "NpMaterial")
        form.addWidget(mlab, 1, 0)
        form.addWidget(mbox, 1, 1)
        self.mat_line = _label(TEXT["material_line"], "secondary", "NpMaterialLine",
                               parent=self.inner)
        form.addWidget(self.mat_line, 2, 1)
        form.setColumnStretch(1, 1)
        v.addLayout(form)

    def _build_before(self, lay):
        v = self._section(lay, "before", TEXT["before"])
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        self.ask_group = QtWidgets.QButtonGroup(self)
        self.ask_group.setExclusive(True)
        self.card_ask = ChoiceCard(TEXT["ask"], TEXT["ask_line"], "ask",
                                   self.ask_group, self.inner)
        self.card_build = ChoiceCard(TEXT["build"], TEXT["build_line"], "build",
                                     self.ask_group, self.inner)
        self.card_ask.radio.setObjectName("NpAskFirst")
        self.card_build.radio.setObjectName("NpJustBuild")
        row.addWidget(self.card_ask, 1)
        row.addWidget(self.card_build, 1)
        v.addLayout(row)

    # ------------------------------------------------------------- the form
    def _defaults(self):
        d = P().default()
        try:
            from . import settings
            cfg = settings.load() or {}
            d["printer"] = cfg.get(LAST_PRINTER) or d["printer"]
            d["material"] = cfg.get(LAST_MATERIAL) or d["material"]
        except Exception as exc:                       # noqa: BLE001
            _log("last choices: %r" % (exc,))
        return P().clean(d)

    def load(self, form, text=None):
        """Put a p2p_setup form into the widgets; `text` (when given) is the
        prompt instead of the form's."""
        d = P().clean(form)
        if text is not None and str(text).strip():
            d["prompt"] = str(text).strip()
        self._syncing = True
        try:
            self.prompt.setPlainText(d["prompt"])
            cur = self.prompt.textCursor()
            cur.movePosition(QtGui.QTextCursor.End)
            self.prompt.setTextCursor(cur)
            self._refs = list(d["references"])
            self._show_refs()
            (self.card_cad if d["mode"] == "cad" else self.card_product).radio.setChecked(True)
            kind = d["size"]["kind"]
            self.size_radios.get(kind, self.size_radios["auto"]).setChecked(True)
            for sp, val in zip(self.size_spins, d["size"]["mm"]):
                sp.setValue(int(val or 0))
            if kind == "custom" and not any(d["size"]["mm"]):
                self.size_radios["auto"].setChecked(True)
            mods = d["modules"]
            for key, sp in self.mod_spins.items():
                sp.setValue(0)
            if mods == "auto":
                self.mod_radios["auto"].setChecked(True)
            else:
                for m in mods:
                    sp = self.mod_spins.get(m["module"])
                    if sp is not None:
                        sp.setValue(m["count"])
                self.mod_radios["pick"].setChecked(True)
            i = self.printer.findData(d["printer"])
            self.printer.setCurrentIndex(max(0, i))
            self.mat_radios.get(d["material"], self.mat_radios["PLA"]).setChecked(True)
            (self.card_ask if d["ask_first"] else self.card_build).radio.setChecked(True)
        finally:
            self._syncing = False
        self._mode_changed()
        self._size_changed()
        self._modules_changed()
        self._look_changed()
        self._sync_go()

    def mode(self):
        return "cad" if self.card_cad.radio.isChecked() else "product"

    def value(self):
        """The form the sheet holds now (p2p_setup.clean'ed)."""
        kind = "auto"
        for k, r in self.size_radios.items():
            if r.isChecked():
                kind = k
        mods = "auto"
        if self.mod_radios["pick"].isChecked():
            mods = [{"module": k, "count": sp.value()}
                    for k, sp in self.mod_spins.items() if sp.value()]
        return P().clean({
            "v": 1, "prompt": self.prompt.toPlainText(), "mode": self.mode(),
            "size": {"kind": kind, "mm": [sp.value() for sp in self.size_spins]},
            "modules": mods, "printer": self.printer.currentData() or "any",
            "material": "PETG" if self.mat_radios["PETG"].isChecked() else "PLA",
            "ask_first": self.card_ask.radio.isChecked(),
            "references": list(self._refs), "from_sheet": True})

    def message(self):
        """What the agent gets: the prompt, then the reference files (quoted
        paths, which references.find_paths reads and brings in)."""
        text = self.prompt.toPlainText().strip()
        refs = [p for p in self._refs if os.path.isfile(p)]
        if not text or not refs:
            return text
        return "%s\n\nReference files: %s" % (
            text, ", ".join('"%s"' % p for p in refs))

    def problems(self):
        try:
            return P().problems(self.value())
        except Exception as exc:                       # noqa: BLE001
            _log("problems: %r" % (exc,))
            return []

    # ------------------------------------------------------------- reactions
    @staticmethod
    def _picked(lab, n):
        on = "true" if n else "false"
        if lab.property("picked") != on:
            lab.setProperty("picked", on)
            _repolish(lab)

    def _mode_changed(self, *_a):
        product = self.mode() == "product"
        self.modules_box.setVisible(product)
        self.sections["parts"].head.setText(TEXT["parts"] if product else TEXT["parts_cad"])
        self._sync_go()

    def _size_changed(self, *_a):
        P_ = P()
        kind = "auto"
        for k, r in self.size_radios.items():
            if r.isChecked():
                kind = k
        self.custom_box.setVisible(kind == "custom")
        if kind == "auto":
            self.size_line.setText(TEXT["size_auto_line"])
        elif kind == "custom":
            self.size_line.setText(TEXT["size_custom_line"])
            if not any(sp.value() for sp in self.size_spins) and not self._syncing:
                self.size_spins[0].setFocus(QtCore.Qt.OtherFocusReason)
        else:
            self.size_line.setText(TEXT["size_class_line"] % " x ".join(
                "%d" % v for v in P_.SIZE_CLASSES[kind][1]))
        self._sync_go()

    def _modules_changed(self, *_a):
        pick = self.mod_radios["pick"].isChecked()
        self.mod_grid.setVisible(pick)
        self.mod_line.setText(TEXT["mod_pick_line"] if pick else TEXT["mod_auto_line"])
        self._sync_go()

    def _look_changed(self):
        if self.chips is None:
            return
        try:
            choice = self._style_ui.home_choice()
            self.chips.show_choice(choice)
            d = self._current_style()
            self.palettes.set_style(d)
            self.colours_box.setVisible(d is not None)
            self.look_line.setText(self._look_words(d))
            per = (d or {}).get("personal") or {}
            if self.front.text() != per.get("text", ""):
                self.front.setText(per.get("text", ""))
            self._check_font()
        except Exception as exc:                       # noqa: BLE001
            _log("look changed: %r" % (exc,))

    def _look_words(self, d):
        """One line about the held look: what it is, or what Agent's
        choice means."""
        if d is None:
            return TEXT["agent_colours"]
        try:
            pre = self._style_ui._S().PRESETS.get(d.get("preset")) or {}
            if pre.get("blurb"):
                return pre["blurb"].rstrip(".") + "."
        except Exception:                              # noqa: BLE001
            pass
        return self._style_ui._short_name(d)

    def _current_style(self):
        """The style Start would use: the held pick, else the taste."""
        U = self._style_ui
        c = U.home_choice()
        if c is U.UNSET:
            return U._S().taste_default()
        return c if isinstance(c, dict) else None

    def _palette_picked(self, pal):
        U = self._style_ui
        d = self._current_style()
        if d is None:
            return
        S = U._S()
        nd = copy.deepcopy(d)
        nd["palette"] = dict(pal)
        U.set_home_choice(S.normalize(nd) or nd)

    def _front_edited(self, value):
        U = self._style_ui
        d = self._current_style()
        if d is None:
            return
        nd = copy.deepcopy(d)
        nd.setdefault("personal", {})["text"] = str(value)
        U.set_home_choice(nd)

    def _check_font(self):
        """The letters this look's lettering cannot draw are left out, and
        the sheet says so (as the style sheet does)."""
        d = self._current_style()
        if d is None:
            self.font_line.hide()
            return
        kept, dropped = self._style_ui.text_for_font(self.front.text(), d.get("font"))
        missing = [c for c in dropped if not c.isspace()]
        if kept != self.front.text():
            pos = self.front.cursorPosition()
            self.front.setText(kept)
            self.front.setCursorPosition(min(pos, len(kept)))
        if missing:
            self.font_line.setText(TEXT["font_line"] % " ".join(missing))
            self.font_line.show()
        else:
            self.font_line.hide()

    def _sync_go(self, *_a):
        if self._syncing:
            return
        probs = self.problems()
        self.problem_line.setText(" ".join(probs))
        self.problem_line.setVisible(bool(probs) and self.mode() == "product")
        state = self._engine
        empty = not self.prompt.toPlainText().strip()
        if state in (MISSING, SIGNIN):
            self.go.setText(TEXT["setup"] if state == MISSING else TEXT["signin"])
            self.go.setToolTip(TEXT["setup_tip"])
            self.go.setEnabled(True)
        else:
            self.go.setText(TEXT["start_empty"] if empty else TEXT["start"])
            self.go.setToolTip(TEXT["empty_tip"] if empty else
                               TEXT["start_tip"] % _key_text("Ctrl+Return"))
            self.go.setEnabled(not probs)
        self.go.setAccessibleName(self.go.text())

    # ---------------------------------------------------------- references
    def pick_files(self):
        try:
            from . import references as R
            exts = " ".join("*%s" % e for e in R.ALL_EXT)
            limit = R.MAX_FILES
        except Exception as exc:                       # noqa: BLE001
            _log("references: %r" % (exc,))
            return []
        paths, _f = QtWidgets.QFileDialog.getOpenFileNames(
            self, TEXT["attach_title"], os.path.expanduser("~"),
            TEXT["attach_filter"] % exts)
        return self.add_files(paths, limit)

    def add_files(self, paths, limit=8):
        """Add files to look at (a picture, a STEP, ...); those the app
        cannot bring in are left out. Returns the files added."""
        try:
            from . import references as R
            ok_ext = tuple(R.ALL_EXT)
            limit = R.MAX_FILES
        except Exception:                              # noqa: BLE001
            ok_ext = (".png", ".jpg", ".jpeg")
        added = []
        for p in paths or ():
            p = os.path.abspath(p)
            if not os.path.isfile(p) or not p.lower().endswith(ok_ext):
                continue
            if p in self._refs:
                continue
            if len(self._refs) >= limit:
                self.attach_line.setText(TEXT["attach_full"] % limit)
                break
            self._refs.append(p)
            added.append(p)
        self._show_refs()
        return added

    def remove_file(self, path):
        if path in self._refs:
            self._refs.remove(path)
            self.attach_line.setText(TEXT["attach_line"])
        self._show_refs()

    def _show_refs(self):
        box = self.refs_box
        while box.flow.count():
            it = box.flow.takeAt(0)
            w = it.widget() if it is not None else None
            if w is not None:
                w.hide()
                w.deleteLater()
        for p in self._refs:
            name = os.path.basename(p)
            chip = QtWidgets.QFrame(box)
            chip.setObjectName("NpRefChip")
            chip.setAttribute(QtCore.Qt.WA_StyledBackground, True)
            cl = QtWidgets.QHBoxLayout(chip)
            cl.setContentsMargins(8, 2, 2, 2)
            cl.setSpacing(4)
            lab = QtWidgets.QLabel(name, chip)
            lab.setProperty("textRole", "body")
            lab.setToolTip(p)
            cl.addWidget(lab)
            x = style.button("", "quiet", "sm", icon="x", tip=TEXT["remove"] % name,
                             name="NpRefRemove", parent=chip,
                             on_click=lambda pp=p: self.remove_file(pp))
            x.setAutoDefault(False)
            cl.addWidget(x)
            chip.path = p
            box.add(chip)
            chip.show()
        box.setVisible(bool(self._refs))
        box.flow.invalidate()
        box.updateGeometry()

    def refs(self):
        return list(self._refs)

    # ---------------------------------------------------------------- engine
    def set_engine(self, state):
        """Show the AI engine's state in words (READY, CHECKING, MISSING,
        SIGNIN, UNKNOWN); MISSING and SIGNIN make the primary button lead
        to the setup assistant."""
        if state not in ENGINE_WORDS:
            state = UNKNOWN
        self._engine = state
        self.engine_line.setText(TEXT[ENGINE_WORDS[state]])
        self.engine_line.setProperty("textRole", ENGINE_ROLE[state])
        _repolish(self.engine_line)
        dot = ENGINE_DOT.get(state)
        try:
            from . import setup_ui
            self.engine_dot.setPixmap(setup_ui.dot_icon(dot).pixmap(10, 10))
        except Exception:                              # noqa: BLE001
            self.engine_dot.clear()
        self._sync_go()

    def engine(self):
        return self._engine

    def recheck(self):
        """Measure the engine and the sign-in again, off the GUI thread."""
        try:
            from . import setup_ui
            if self._worker is not None and self._worker.isRunning():
                return
            if self._engine not in (READY,):
                self.set_engine(CHECKING if self._engine in (None, CHECKING, UNKNOWN)
                                else self._engine)
            w = setup_ui.CheckWorker(("engine", "signin"))
            ref = weakref.ref(self)

            def done(checks, ref=ref):
                me = ref()
                if me is not None:
                    try:
                        me.set_engine(engine_state(checks))
                    except RuntimeError:
                        pass
            w.done.connect(done)
            self._worker = w
            w.start()
        except Exception as exc:                       # noqa: BLE001
            _log("engine check: %r" % (exc,))
            self.set_engine(UNKNOWN)

    def _engine_changed(self, *_a):
        try:
            if self.isVisible():
                self.recheck()
        except RuntimeError:
            pass

    def open_engine_setup(self):
        try:
            from . import setup_ui
            return setup_ui.open_setup("engine" if self._engine == MISSING
                                       else "signin", parent=self)
        except Exception as exc:                       # noqa: BLE001
            _log("setup: %r" % (exc,))
            return None

    # ------------------------------------------------------------- actions
    def primary(self):
        """The one primary button: the setup assistant while the AI engine
        is not ready, else start the project."""
        if self._engine in (MISSING, SIGNIN):
            return self.open_engine_setup()
        return self.start()

    def start(self):
        """Start the project: what start_from_prompt did, with this form.
        Returns what on_start returned (the document), or None."""
        if self._done or self.problems():
            return None
        form = self.value()
        msg = self.message()
        self._done = True
        _DRAFT["form"] = None
        try:
            from . import settings
            settings.update(**{LAST_PRINTER: form["printer"],
                               LAST_MATERIAL: form["material"]})
        except Exception as exc:                       # noqa: BLE001
            _log("remember printer: %r" % (exc,))
        self.accept()
        fn = self._on_start
        if fn is None:
            from . import shell
            fn = shell.start_project
        result = None
        try:
            result = fn(msg, form)
        except Exception as exc:                       # noqa: BLE001
            _log("start: %r" % (exc,))
        self.started.emit(result)
        return result

    def reject(self):
        """Esc, Cancel, the close box: closed, and what was typed and
        chosen is kept for the next time the sheet opens."""
        if not self._done:
            try:
                _DRAFT["form"] = self.value()
            except Exception as exc:                   # noqa: BLE001
                _log("draft: %r" % (exc,))
            self._done = True
            self.cancelled.emit(self.prompt.toPlainText().strip())
        super().reject()

    def keyPressEvent(self, ev):                       # noqa: N802
        """Enter never starts by accident: Ctrl+Enter (Cmd+Return on a Mac)
        presses the primary button; a plain Enter does nothing here."""
        if ev.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            if ev.modifiers() & QtCore.Qt.ControlModifier:
                if self.go.isEnabled():
                    self.primary()
                ev.accept()
                return
            w = self.focusWidget()
            if isinstance(w, QtWidgets.QAbstractButton) and w.isEnabled():
                w.click()
            ev.accept()
            return
        super().keyPressEvent(ev)

    def eventFilter(self, obj, ev):                    # noqa: N802
        if obj is self.prompt and ev.type() == QtCore.QEvent.KeyPress and \
                ev.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) and \
                ev.modifiers() & QtCore.Qt.ControlModifier:
            if self.go.isEnabled():
                self.primary()
            return True
        return super().eventFilter(obj, ev)

    def restyle(self):
        self.setStyleSheet(_qss())
        for b in self.findChildren(QtWidgets.QAbstractButton):
            if b.property("atechIcon"):
                style.restyle_button(b)
        if self.chips is not None:
            self.chips.restyle()
        self.set_engine(self._engine)


# ------------------------------------------------------------ open it
def current():
    """The open sheet, or None."""
    for d in list(_OPEN):
        try:
            if d.isVisible():
                return d
        except RuntimeError:
            pass
        _OPEN.remove(d)
    return None


def _draft_for(text):
    """The draft to start from: the cancelled sheet's, when the new text
    is empty or the same prompt; else None (the defaults)."""
    d = _DRAFT["form"]
    if not d:
        return None
    t = (text or "").strip()
    if not t or t == (d.get("prompt") or "").strip():
        return d
    return None


def open_sheet(parent=None, text="", on_start=None, engine=None,
               on_started=None, on_cancelled=None):
    """Open the New project sheet (one at a time: a second call brings the
    open one forward and puts `text` in it). Returns the sheet."""
    d = current()
    if d is not None:
        if (text or "").strip():
            d.prompt.setPlainText(text.strip())
        d.raise_()
        d.activateWindow()
        return d
    if parent is None:
        try:
            import FreeCADGui
            parent = FreeCADGui.getMainWindow()
        except Exception:                              # noqa: BLE001
            parent = None
    d = NewProjectSheet(parent, text=text, form=_draft_for(text), engine=engine,
                        on_start=on_start)
    d.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    d.setWindowModality(QtCore.Qt.WindowModal)
    if on_started is not None:
        d.started.connect(on_started)
    if on_cancelled is not None:
        d.cancelled.connect(on_cancelled)
    _OPEN.append(d)
    d.destroyed.connect(lambda *_a, x=d: x in _OPEN and _OPEN.remove(x))
    d.open()
    return d


# --------------------------------------------------- the project's setup
def _panel():
    try:
        from . import shell
        return shell.chat_panel()
    except Exception:                                  # noqa: BLE001
        return None


def on_project_started(panel, form, doc=None):
    """The sheet's form goes with the new project: setup.json in its chat
    workspace (made now, used by the first turn), then the file is saved so
    the project carries it. None form: nothing (a project not started from
    the sheet)."""
    if form is None:
        return None
    try:
        state_for = getattr(panel, "_state_for", None)
        if not callable(state_for):
            return None
        if doc is None:
            active = getattr(panel, "_active_document", None)
            doc = active() if callable(active) else None
        ws = getattr(state_for(doc), "ws", None)
        if not ws:
            return None
        path = P().save(form, ws)
        _CACHE.clear()
        if path and doc is not None:
            try:
                from . import projects_store
                projects_store.request_save(doc)
            except Exception as exc:                   # noqa: BLE001
                _log("save with setup: %r" % (exc,))
        return path
    except Exception as exc:                           # noqa: BLE001
        _log("project setup: %r" % (exc,))
        return None


#: (file path, mtime) -> the setup read from a project file
_CACHE = {}


def _ws_of(doc, panel=None):
    """The chat workspace of an open document, when its chat exists."""
    panel = panel if panel is not None else _panel()
    docs = getattr(panel, "_docs", None)
    if not isinstance(docs, dict) or doc is None:
        return None
    try:
        from . import projects_store
        state = docs.get(projects_store.doc_id(doc))
    except Exception:                                  # noqa: BLE001
        state = None
    ws = getattr(state, "ws", None)
    return ws if ws and os.path.isdir(ws) else None


def project_setup(doc, panel=None):
    """The setup of an open project: its chat workspace's setup.json, else
    the copy in its saved file; None for a project without one."""
    if doc is None:
        return None
    ws = _ws_of(doc, panel)
    if ws:
        s = P().load(ws)
        if s is not None:
            return s
    try:
        path = getattr(doc, "FileName", "") or ""
        if not path or not os.path.isfile(path):
            return None
        key = (path, os.path.getmtime(path))
        if key not in _CACHE:
            from . import projects_store
            raw = projects_store.read_carried(path, "setup.json")
            if len(_CACHE) > 32:
                _CACHE.clear()
            _CACHE[key] = P().loads(raw) if raw else None
        return copy.deepcopy(_CACHE[key])
    except Exception as exc:                           # noqa: BLE001
        _log("project setup of %s: %r" % (getattr(doc, "Name", "?"), exc))
        return None


def _active_doc():
    try:
        import FreeCAD
        return FreeCAD.ActiveDocument
    except Exception:                                  # noqa: BLE001
        return None


def project_mode():
    """hw_mode's project source: the active project's own mode
    ("electronics" / "cad_only"), or None (no project, or one made before
    R1710: it follows the setting as before)."""
    s = project_setup(_active_doc())
    return P().hw_mode(s) if s else None


def set_project_mode(hw, doc=None):
    """The sidebar switch on a project: `hw` ("electronics" / "cad_only")
    becomes the project's own mode (its setup.json; a project made before
    R1710 gets one holding only the mode). True when stored; False when
    there is no project or chat to store it in (the caller then stores the
    setting, as before)."""
    doc = doc if doc is not None else _active_doc()
    panel = _panel()
    if doc is None or panel is None or not callable(getattr(panel, "_state_for", None)):
        return False
    try:
        P_ = P()
        ws = getattr(panel._state_for(doc), "ws", None)
        if not ws:
            return False
        s = P_.load(ws) or project_setup(doc, panel) or dict(P_.default(), from_sheet=False)
        s["mode"] = P_.PRODUCT if hw == P_.HW_MODE[P_.PRODUCT] else P_.CAD
        if P_.save(s, ws) is None:
            return False
        _CACHE.clear()
        try:
            from . import projects_store
            projects_store._mark_modified(doc)
        except Exception:                              # noqa: BLE001
            pass
        return True
    except Exception as exc:                           # noqa: BLE001
        _log("project mode: %r" % (exc,))
        return False


def install():
    """hw_mode reads the active project's own mode from here."""
    try:
        from . import hw_mode
        hw_mode.set_project_source(project_mode)
    except Exception as exc:                           # noqa: BLE001
        _log("install: %r" % (exc,))


def uninstall():
    try:
        from . import hw_mode
        hw_mode.set_project_source(None)
    except Exception:                                  # noqa: BLE001
        pass
    for d in list(_OPEN):
        try:
            d.close()
        except RuntimeError:
            pass
    _OPEN[:] = []
