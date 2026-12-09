"""plan_ui - the plan card: what the agent proposes, before anything is
built (R1732).

A person who asks for a product used to learn what the agent had decided
when it was built, half an hour later. Now the first thing in the chat,
after about half a minute, is this card:

    what the product will have    the Atech modules, each with its job
    the parts to print            the plan's parts, groups indented
    a few questions               each with choices, one already picked
    three directions              different shapes to choose between, or
                                  "Surprise me"
    Build it                      the ONE main button
    Change the plan...            a line to the agent, which plans again

Nothing is built until "Build it" (or, for a project started with "Just
build it", at once, with the defaults). The data is p2p_flow's proposal;
the words a person reads are all in this file.

Qt only here; the logic (what a proposal is, the first build message) is
agent_kit/p2p_flow.py and is tested without Qt.
"""
import os
import sys

from PySide6 import QtCore, QtWidgets

from . import style

KIND = "plan"
TITLE = "Here is the plan"
TITLE_DONE = "The plan"
HAVE = "What it will have"
PARTS = "Parts to print"
BOUGHT = "To buy"
QUESTIONS = "A few questions"
DIRECTIONS = "Pick a direction"
SURPRISE = "Surprise me"
SURPRISE_TIP = "Let the app pick one of the directions"
NOTE_HINT = "Anything else it should know? (optional)"
BTN_BUILD = "Build it"
BTN_BUILD_TIP = "Start designing this plan in the direction you picked"
BTN_CHANGE = "Change the plan…"
BTN_CHANGE_TIP = "Tell the agent what to plan differently"
BTN_SEND = "Plan again"
CHANGE_HINT = "What should be different? For example: no screen, add a speaker"
BUILDING = "Building: %s"
BUILDING_PLAIN = "Building this plan."
REPLANNING = "Planning again."
SUPERSEDED = "A newer plan replaced this one."
BY_CABLE = "on a cable"
ON_BOARD = "on the board"
WARN_HEAD = "Worth knowing"
MAX_WARNINGS = 2


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("Atech plan: %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        sys.stderr.write("Atech plan: %s\n" % msg)


def _kit(name):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_kit")
    if d not in sys.path:
        sys.path.append(d)
    return __import__(name)


def module_name(key):
    """The plain name of a module ("dc_motor" -> "Motor")."""
    try:
        name = _kit("p2p_setup").module_name(key)
    except Exception:                                  # noqa: BLE001
        name = ""
    name = name or str(key).replace("_", " ").capitalize()
    return name.split(" (")[0]


def module_lines(plan):
    """One line per module, as a person reads it: "Motor: drives the left
    wheel" with where it connects as the small print."""
    out = []
    for m in (plan or {}).get("modules") or []:
        if m.get("module") == "usbc":
            head, does = "USB-C power", "power in, and where the code is loaded"
        else:
            head, does = module_name(m.get("module")), m.get("does") or ""
        small = "port %s, %s" % ("+".join(str(p) for p in m.get("ports") or []) or "?",
                                 BY_CABLE if m.get("link") == "cable" else ON_BOARD)
        out.append((head, does, small))
    return out


def part_lines(plan, kind="printed"):
    """The parts of one kind, groups first and their parts indented:
    [(depth, text)]."""
    parts = (plan or {}).get("parts") or []
    kids = {}
    for p in parts:
        kids.setdefault(p.get("parent"), []).append(p)
    out = []

    def has(p):
        return p.get("kind") == kind or any(has(c) for c in kids.get(p["id"], []))

    def walk(parent, depth):
        for p in kids.get(parent, []):
            if not has(p):
                continue
            if p.get("kind") == "assembly":
                out.append((depth, p["name"]))
                walk(p["id"], depth + 1)
            elif p.get("kind") == kind:
                out.append((depth, p["name"] + (
                    " × %d" % p["count"] if p.get("count", 1) > 1 else "")))
    walk(None, 0)
    return out


class PlanCard(QtWidgets.QFrame):
    """The plan card of one chat."""

    def __init__(self, panel, state, proposal, request="", choice=None,
                 parent=None):
        super().__init__(parent)
        self.setObjectName("PlanCard")
        self.setProperty("card", "true")
        self.panel = panel
        self.state = state
        self.proposal = proposal or {}
        self.request = request or ""
        self.plan = self.proposal.get("plan") or {}
        self.questions = list(self.proposal.get("questions") or [])
        self.directions = list(self.proposal.get("directions") or [])
        self.answers = {q["id"]: q["default"] for q in self.questions}
        self.direction_id = self.directions[0]["id"] if self.directions else None
        self.done = ""                  # "" | "build" | "replan" | "superseded"
        self._chips = {}                # question id -> {option: button}
        self._radios = {}               # direction id -> radio button

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        self.title = self._label(TITLE, "title", "PlanTitle")
        lay.addWidget(self.title)
        name = self.plan.get("name") or ""
        summary = self.plan.get("summary") or ""
        if name or summary:
            self.summary = self._label(
                "%s%s" % ("%s. " % name.rstrip(".") if name else "", summary),
                "body", "PlanSummary")
            lay.addWidget(self.summary)
        size = self.plan.get("size_mm")
        if size:
            lay.addWidget(self._label("About %s mm." % " × ".join(
                "%g" % v for v in size), "secondary", "PlanSize"))

        mods = module_lines(self.plan)
        if mods:
            lay.addWidget(self._label(HAVE, "section", "PlanHaveHead"))
            for head, does, small in mods:
                row = self._label("<b>%s</b>%s" % (
                    _esc(head), ": " + _esc(does) if does else ""), "body")
                row.setTextFormat(QtCore.Qt.RichText)
                row.setToolTip(small)
                row.setAccessibleDescription(small)
                lay.addWidget(row)
        printed = part_lines(self.plan, "printed")
        if printed:
            lay.addWidget(self._label(PARTS, "section", "PlanPartsHead"))
            lay.addWidget(self._tree(printed, "PlanParts"))
        bought = part_lines(self.plan, "bought")
        if bought:
            lay.addWidget(self._label(BOUGHT, "section", "PlanBoughtHead"))
            lay.addWidget(self._tree(bought, "PlanBought"))
        warns = [p["text"] for p in self.proposal.get("problems") or []
                 if p.get("level") != "error"][:MAX_WARNINGS]
        if warns:
            lay.addWidget(self._label(WARN_HEAD, "section", "PlanWarnHead"))
            for w in warns:
                lay.addWidget(self._label(w, "secondary"))

        self.body = QtWidgets.QWidget()
        self.body.setObjectName("PlanChoices")
        self.body.setProperty("atech", "true")
        bl = QtWidgets.QVBoxLayout(self.body)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(8)
        if self.questions:
            bl.addWidget(self._label(QUESTIONS, "section", "PlanQuestionsHead"))
            for q in self.questions:
                bl.addWidget(self._label(q["ask"], "body"))
                bl.addWidget(self._options(q))
        if self.directions:
            bl.addWidget(self._label(DIRECTIONS, "section", "PlanDirectionsHead"))
            self._group = QtWidgets.QButtonGroup(self)
            for d in self.directions:
                bl.addWidget(self._direction(d))
            self.surprise = QtWidgets.QRadioButton(SURPRISE)
            self.surprise.setObjectName("PlanSurprise")
            self.surprise.setToolTip(SURPRISE_TIP)
            self.surprise.setCursor(QtCore.Qt.PointingHandCursor)
            self._group.addButton(self.surprise)
            self.surprise.toggled.connect(
                lambda on: on and self._pick(None))
            bl.addWidget(self.surprise)
        self.note = QtWidgets.QLineEdit()
        self.note.setObjectName("PlanNote")
        self.note.setPlaceholderText(NOTE_HINT)
        self.note.setAccessibleName(NOTE_HINT)
        self.note.returnPressed.connect(lambda: self.on_build())
        bl.addWidget(self.note)
        lay.addWidget(self.body)

        self.status = self._label("", "secondary", "PlanStatus")
        self.status.hide()
        lay.addWidget(self.status)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.build_btn = style.button(BTN_BUILD, "primary", "md", name="PlanBuild",
                                      tip=BTN_BUILD_TIP,
                                      on_click=lambda: self.on_build())
        self.change_btn = style.button(BTN_CHANGE, "quiet", "md", name="PlanChange",
                                       tip=BTN_CHANGE_TIP,
                                       on_click=lambda: self.on_change())
        row.addWidget(self.build_btn)
        row.addWidget(self.change_btn)
        row.addStretch(1)
        self.buttons = [self.build_btn, self.change_btn]
        lay.addLayout(row)

        self.change_box = QtWidgets.QWidget()
        self.change_box.setObjectName("PlanChangeBox")
        self.change_box.setProperty("atech", "true")
        cl = QtWidgets.QHBoxLayout(self.change_box)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        self.change_words = QtWidgets.QLineEdit()
        self.change_words.setObjectName("PlanChangeWords")
        self.change_words.setPlaceholderText(CHANGE_HINT)
        self.change_words.setAccessibleName(CHANGE_HINT)
        self.change_words.returnPressed.connect(lambda: self.on_replan())
        self.send_btn = style.button(BTN_SEND, "secondary", "md", name="PlanAgain",
                                     on_click=lambda: self.on_replan())
        cl.addWidget(self.change_words, 1)
        cl.addWidget(self.send_btn)
        self.change_box.hide()
        lay.addWidget(self.change_box)

        if choice:
            self._finish(choice.get("how") or "build", choice.get("line") or "")

    # ---- pieces
    def _label(self, text, role, name=None):
        lab = QtWidgets.QLabel(text)
        if name:
            lab.setObjectName(name)
        lab.setProperty("textRole", role)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        return lab

    def _tree(self, rows, name):
        text = "\n".join("%s%s" % ("    " * depth + "• ", t) for depth, t in rows)
        lab = self._label(text, "body", name)
        return lab

    def _options(self, q):
        box = QtWidgets.QWidget()
        box.setProperty("atech", "true")
        box.setObjectName("PlanOptions_%s" % q["id"])
        flow = _FlowLayout(box, spacing=6)
        group = QtWidgets.QButtonGroup(box)
        group.setExclusive(True)
        self._chips[q["id"]] = {}
        for opt in q["options"]:
            b = style.button(opt, "chip", checkable=True,
                             name="PlanOpt_%s_%d" % (q["id"], len(self._chips[q["id"]])))
            b.setChecked(opt == q["default"])
            b.toggled.connect(lambda on, qid=q["id"], o=opt: on and self._answer(qid, o))
            group.addButton(b)
            flow.addWidget(b)
            self._chips[q["id"]][opt] = b
        return box

    def _direction(self, d):
        box = QtWidgets.QFrame()
        box.setObjectName("PlanDirection")
        box.setProperty("atech", "true")
        v = QtWidgets.QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        radio = QtWidgets.QRadioButton(d["name"])
        radio.setObjectName("PlanDir_%s" % d["id"])
        radio.setCursor(QtCore.Qt.PointingHandCursor)
        radio.setChecked(d["id"] == self.direction_id)
        radio.toggled.connect(lambda on, did=d["id"]: on and self._pick(did))
        self._group.addButton(radio)
        self._radios[d["id"]] = radio
        v.addWidget(radio)
        words = [w for w in (d.get("idea"), d.get("silhouette")) if w]
        if words:
            lab = self._label(" ".join(words), "secondary")
            lab.setContentsMargins(24, 0, 0, 0)
            v.addWidget(lab)
            radio.setAccessibleDescription(" ".join(words))
        return box

    # ---- what the person does
    def _answer(self, qid, option):
        self.answers[qid] = option

    def _pick(self, direction_id):
        self.direction_id = direction_id

    def chosen(self):
        """(answers, direction or None, number or None): what "Build it"
        sends. Surprise me picks by a number that is kept, so the same
        pick can be made again."""
        answers = dict(self.answers)
        note = self.note.text().strip()
        if note:
            answers["_note"] = note
        flow = _kit("p2p_flow")
        if self.direction_id is None and self.directions:
            import random
            number = random.SystemRandom().randrange(len(self.directions))
            return answers, flow.pick_direction(self.directions, number), number
        d = next((x for x in self.directions if x["id"] == self.direction_id), None)
        return answers, d, None

    def on_build(self):
        if self.done:
            return
        answers, direction, number = self.chosen()
        fn = getattr(self.panel, "_build_from_plan", None)
        if not callable(fn):
            return
        line = BUILDING % direction["name"] if direction else BUILDING_PLAIN
        if fn(self.state, self.proposal, answers, direction, number, self.request):
            self._finish("build", line)

    def on_change(self):
        if self.done:
            return
        self.change_box.setVisible(not self.change_box.isVisible())
        if self.change_box.isVisible():
            self.change_words.setFocus()

    def on_replan(self):
        if self.done:
            return
        words = self.change_words.text().strip()
        if not words:
            self.change_words.setFocus()
            return
        fn = getattr(self.panel, "_plan_again", None)
        if callable(fn) and fn(self.state, self.request, words):
            self._finish("replan", REPLANNING)

    def supersede(self):
        if not self.done:
            self._finish("superseded", SUPERSEDED)

    def _finish(self, how, line):
        self.done = how
        self.title.setText(TITLE_DONE)
        self.body.hide()
        self.change_box.hide()
        for b in self.buttons:
            b.hide()
        self.status.setText(line)
        self.status.setVisible(bool(line))

    def to_entry(self):
        return {"kind": KIND, "how": self.done, "line": self.status.text(),
                "request": self.request[:2000]}


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


class _FlowLayout(QtWidgets.QLayout):
    """Chips in rows that wrap at the card's width."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self._items = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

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

    def heightForWidth(self, width):                   # noqa: N802
        return self._place(QtCore.QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):                       # noqa: N802
        super().setGeometry(rect)
        self._place(rect, True)

    def sizeHint(self):                                # noqa: N802
        return self.minimumSize()

    def minimumSize(self):                             # noqa: N802
        size = QtCore.QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _place(self, rect, move):
        x, y, row_h = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, row_h = rect.x(), y + row_h + self._gap, 0
            if move:
                it.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
            x += hint.width() + self._gap
            row_h = max(row_h, hint.height())
        return y + row_h - rect.y()


# -------------------------------------------------------------- the chat
def show(panel, state, proposal, request=""):
    """Put the plan card into the chat. Returns it, or None (the caller
    then builds without asking)."""
    try:
        for old in getattr(panel, "_plan_cards", []):
            try:
                old.supersede()
            except RuntimeError:
                pass
        card = PlanCard(panel, state, proposal, request=request)
        panel._add(card)
        cards = [c for c in getattr(panel, "_plan_cards", []) if c is not card]
        panel._plan_cards = cards[-4:] + [card]
        return card
    except Exception as exc:                           # noqa: BLE001
        _log("plan card not shown: %r" % (exc,))
        return None


def from_entry(panel, entry):
    """A kept card drawn again (the chat opened again): the plan as it is
    in the chat folder. One that was not answered is live again when its
    chat is the one on screen."""
    state = None
    try:
        state = panel._docs.get(panel._shown_key)
    except Exception:                                  # noqa: BLE001
        state = getattr(panel, "_cur", None)
    proposal = {}
    try:
        ws = getattr(state, "ws", None)
        if ws:
            proposal = _kit("p2p_flow").read_proposal(ws)
    except Exception as exc:                           # noqa: BLE001
        _log("plan card restore: %r" % (exc,))
    how = entry.get("how") if isinstance(entry.get("how"), str) else ""
    line = entry.get("line") if isinstance(entry.get("line"), str) else ""
    request = entry.get("request") if isinstance(entry.get("request"), str) else ""
    choice = {"how": how, "line": line} if how else None
    if not how and not proposal.get("found"):
        choice = {"how": "superseded", "line": SUPERSEDED}
    card = PlanCard(panel, state, proposal, request=request, choice=choice)
    if not how and proposal.get("found"):
        panel._plan_cards = list(getattr(panel, "_plan_cards", []))[-4:] + [card]
    return card


def _register():
    try:
        from . import panel as panel_mod
        panel_mod.register_entry_kind(KIND, from_entry)
    except Exception as exc:                           # noqa: BLE001
        _log("entry kind not registered: %r" % (exc,))


_register()
