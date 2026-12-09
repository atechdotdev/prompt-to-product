"""Screenshot surfaces of the plan card (R1732).

    plan_card        the card as it appears after the plan turn: the plan,
                     the questions with their choices, three directions
    plan_card_built  the same card after "Build it"

The proposal is the one a real plan turn gave for "I want a car" on
2026-12-09 (shortened). The stand-in chat is a namespace; nothing is
written into the person's profile or the repository.
"""
import types

PROPOSAL = {
    "found": True, "errors": [], "changes": [],
    "problems": [{"level": "warning", "text": "Rubber O-ring tyres only rests "
                  "in place: it falls off when the product is turned over.",
                  "fix": ""}],
    "plan": {
        "name": "Desk Racer", "mode": "product", "size_mm": [190.0, 115.0, 75.0],
        "summary": "A small two-motor robot car that drives itself, shines its "
                   "headlights and turns away from anything in its path.",
        "modules": [
            {"id": "motor_left", "module": "dc_motor", "ports": [3], "link": "cable",
             "does": "drives the left rear wheel", "part": "chassis"},
            {"id": "motor_right", "module": "dc_motor", "ports": [2], "link": "cable",
             "does": "drives the right rear wheel", "part": "chassis"},
            {"id": "eyes", "module": "distance_sensor", "ports": [5], "link": "cable",
             "does": "sees what is ahead", "part": "body"},
            {"id": "headlights", "module": "light", "ports": [4], "link": "cable",
             "does": "lights the way", "part": "body"},
            {"id": "start_button", "module": "button", "ports": [1], "link": "cable",
             "does": "starts and stops it", "part": "body"},
            {"id": "power", "module": "usbc", "ports": [8], "link": "board",
             "does": "", "part": "chassis"}],
        "parts": [
            {"id": "drive", "name": "Drive train", "kind": "assembly", "parent": None,
             "count": 1, "does": ""},
            {"id": "chassis", "name": "Chassis", "kind": "printed", "parent": "drive",
             "count": 1, "does": ""},
            {"id": "rear_wheel", "name": "Rear wheel", "kind": "printed",
             "parent": "drive", "count": 2, "does": ""},
            {"id": "front_wheel", "name": "Front wheel", "kind": "printed",
             "parent": "drive", "count": 2, "does": ""},
            {"id": "body", "name": "Body shell", "kind": "printed", "parent": None,
             "count": 1, "does": ""},
            {"id": "axle", "name": "Front axle rod", "kind": "bought", "parent": None,
             "count": 1, "does": ""},
            {"id": "screws", "name": "M3 screw set", "kind": "bought", "parent": None,
             "count": 1, "does": ""}],
        "joints": [], "assembly": [], "behaviours": []},
    "questions": [
        {"id": "where", "ask": "Where will it drive?", "default": "On the floor",
         "options": ["On a desk or table", "On the floor", "Outside on paths"]},
        {"id": "who", "ask": "Who is it for?", "default": "Me, as a gadget",
         "options": ["A child", "Me, as a gadget", "A classroom"]}],
    "directions": [
        {"id": "a", "name": "Low sports car",
         "idea": "A sleek, wedge-shaped racer that hugs the ground.",
         "silhouette": "A long low wedge rising to a small cockpit bubble.",
         "proportions": "190 : 115 : 60", "details": []},
        {"id": "b", "name": "Chunky off-roader",
         "idea": "A tough little boxy truck with big wheels and high clearance.",
         "silhouette": "A tall square box on oversized wheels.",
         "proportions": "170 : 120 : 85", "details": []},
        {"id": "c", "name": "Round bubble car",
         "idea": "A friendly, soft, rounded little car with a face.",
         "silhouette": "A smooth dome like a half-egg, wheels peeking out below.",
         "proportions": "160 : 115 : 80", "details": []}],
}


def _host(ctx, card, width=356):
    """The card on the chat's own background at the sidebar's width."""
    from PySide6 import QtCore, QtWidgets
    from acadagent import style
    box = QtWidgets.QWidget(ctx.mw, QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint)
    box.setObjectName("ShotsPlan")
    try:
        from acadagent import panel as panel_mod
        sheet = getattr(panel_mod, "PANEL_QSS", None)
    except Exception:                                  # noqa: BLE001
        sheet = None
    box.setStyleSheet(style.qss(
        (sheet or "") + "\nQWidget#ShotsPlan {{ background: {panel}; }}",
        reset=False, components=True))
    lay = QtWidgets.QVBoxLayout(box)
    lay.setContentsMargins(12, 12, 12, 12)
    lay.addWidget(card)
    box.resize(width + 24, card.sizeHint().height() + 24)
    box.adjustSize()
    box.resize(width + 24, max(box.height(), card.heightForWidth(width) + 24
                               if card.hasHeightForWidth() else box.height()))
    box._keep = card
    return box


def _panel():
    state = types.SimpleNamespace(ws="", key="shots")
    return types.SimpleNamespace(
        _cur=state, _docs={}, _shown_key=None, _busy=False, _plan_cards=[],
        _build_from_plan=lambda *a: True, _plan_again=lambda *a: True), state


def build_plan_card(ctx):
    from acadagent import plan_ui
    panel, state = _panel()
    card = plan_ui.PlanCard(panel, state, PROPOSAL, request="I want a car")
    return _host(ctx, card)


def build_plan_card_built(ctx):
    from acadagent import plan_ui
    panel, state = _panel()
    card = plan_ui.PlanCard(panel, state, PROPOSAL, request="I want a car")
    card.on_build()
    return _host(ctx, card)


def _run_header(ctx, state, **kw):
    from acadagent import run_ui
    head = run_ui.RunHeader(pad=2)
    head.refresh(state, **kw)
    return _host(ctx, head)


def build_run_header_work(ctx):
    return _run_header(ctx, {"show": True, "current": 2, "done": False,
                             "waiting": False}, elapsed_s=12 * 60, busy=True)


def build_run_header_done(ctx):
    return _run_header(ctx, {"show": True, "current": None, "done": True,
                             "waiting": False}, elapsed_s=27 * 60)


def build_run_header_stopped(ctx):
    return _run_header(ctx, {"show": True, "current": 2, "done": False,
                             "waiting": False}, stopped="work")


SURFACES = [
    ("plan_card", build_plan_card),
    ("plan_card_built", build_plan_card_built),
    ("run_header_work", build_run_header_work),
    ("run_header_done", build_run_header_done),
    ("run_header_stopped", build_run_header_stopped),
]
