"""Screenshot surfaces of the look check (R1408, look_gate.py; INT-C10).

The card after design level 1 in its three looks (counting down, paused,
answered) and its Settings row. The card is drawn on a frame with the chat
panel's own sheet, so it looks as it does in the chat. Nothing is sent:
the card is bound to a stand-in chat with no folder, and its countdown is
never started.
"""
import types

WIDTH = 380


def _frame(card_or_row):
    from PySide6 import QtWidgets
    from acadagent import panel, style
    f = QtWidgets.QFrame()
    f.setObjectName("AgentPanel")
    f.setStyleSheet(style.qss(panel.PANEL_QSS, components=True))
    lay = QtWidgets.QVBoxLayout(f)
    lay.setContentsMargins(12, 12, 12, 12)
    lay.addWidget(card_or_row)
    f.setFixedWidth(WIDTH)
    f.adjustSize()
    return f


def _card(ctx, how):
    from acadagent import look_gate
    state = types.SimpleNamespace(ws=None, key="shot", look_gate_redo=0)
    card = look_gate.LookGateCard(ctx.panel, state, image="")
    if how == "paused":
        card.pause()
    elif how == "answered":
        card._answered("go", look_gate.DONE_LINES["go"])
    return _frame(card)


def build_card(ctx):
    return _card(ctx, "showing")


def build_paused(ctx):
    return _card(ctx, "paused")


def build_answered(ctx):
    return _card(ctx, "answered")


def build_settings_row(ctx):
    from acadagent import look_gate
    return _frame(look_gate.settings_row(None))


SURFACES = [
    ("look_gate_card", build_card),
    ("look_gate_paused", build_paused),
    ("look_gate_answered", build_answered),
    ("look_gate_settings", build_settings_row),
]
