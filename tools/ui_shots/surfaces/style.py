"""Screenshot surfaces of the Style UI (R1407, INT-C10).

    style_sheet          the StyleSheetDialog (retro, Walnut, "LEO")
    composer_style_bar   the bar above the composer (the real one when the
                         chat shows it, else one on a stand-in chat)
    home_style_chips     Home's style chips (the real ones when Home shows
                         them, else a free-standing row)

The stand-in chat folder is a new temp folder; nothing is written into the
person's profile or the repository.
"""
import tempfile


def _retro():
    """retro, Walnut, the owner's text "LEO" (as tests/style_fixtures)."""
    from acadagent import style_ui
    s = style_ui._S()
    d = s.with_palette(s.from_preset("retro"), "Walnut")
    d["personal"]["text"] = "LEO"
    return d


def _shown(slot):
    from acadagent import ui_slots
    for w in ui_slots.widgets(slot):
        try:
            if w.isVisible():
                return w
        except RuntimeError:
            continue
    return None


def _stand_in_chat():
    """A namespace with the few ChatState/panel names the bar reads."""
    import types
    from acadagent import style_ui
    ws = tempfile.mkdtemp(prefix="ui_shots_style_")
    style_ui._S().save(ws, _retro())
    state = types.SimpleNamespace(ws=ws, key="shots")
    return types.SimpleNamespace(_cur=state, _docs={}, _shown_key=None,
                                 _busy=False, _pending=None), ws


def build_style_sheet(ctx):
    from acadagent import style_ui
    dlg = style_ui.StyleSheetDialog(ctx.mw, _retro())
    return dlg


def build_composer_bar(ctx):
    w = _shown("composer.style")
    if w is not None:
        return w
    from PySide6 import QtWidgets
    from acadagent import style, style_ui
    panel, _ws = _stand_in_chat()
    box = QtWidgets.QWidget(ctx.mw, _tool_flag())
    box.setObjectName("ShotsComposerStyle")
    box.setStyleSheet(style.qss("QWidget#ShotsComposerStyle {{ background: {panel}; }}",
                                reset=False))
    lay = QtWidgets.QVBoxLayout(box)
    lay.setContentsMargins(12, 8, 12, 8)
    bar = style_ui.StyleBar(panel, box)
    lay.addWidget(bar)
    box.resize(420, bar.sizeHint().height() + 16)
    box._keep = panel
    return box


def build_home_chips(ctx):
    w = _shown("home.style")
    if w is not None:
        return w
    from PySide6 import QtWidgets
    from acadagent import style, style_ui
    box = QtWidgets.QWidget(ctx.mw, _tool_flag())
    box.setObjectName("ShotsHomeStyle")
    box.setStyleSheet(style.qss("QWidget#ShotsHomeStyle {{ background: {base}; }}",
                                reset=False))
    lay = QtWidgets.QVBoxLayout(box)
    lay.setContentsMargins(16, 12, 16, 12)
    chips = style_ui.StyleChips(box)
    lay.addWidget(chips)
    box.resize(640, 96)
    return box


def _tool_flag():
    from PySide6 import QtCore
    return QtCore.Qt.Tool


SURFACES = [("style_sheet", build_style_sheet),
            ("composer_style_bar", build_composer_bar),
            ("home_style_chips", build_home_chips)]
