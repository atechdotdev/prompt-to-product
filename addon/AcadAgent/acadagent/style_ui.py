"""style_ui - the Style UI (R1407; SPEC-style (h), INTEGRATION INT-C1, INT-C3).

What the person sees of a style (agent_kit/atech_style.py holds the data):

    StyleChips        HomeStyleChips    Home, slot home.style: "Style:" + chips
    StyleBar          ComposerStyleBar  above the composer, slot composer.style
    StyleSheetDialog  StyleSheetDialog  the sheet (Change..., More styles...)
    PresetTile        StyleTile_<id>    one preset, painted from its palette
    PaletteRow        StylePaletteRow   the 3 palettes of a preset + Custom
    TastePicker       StyleTastePicker  Settings slot settings.style, and the
                                        setup assistant (PKG-5, INT-C3)

At import this module only registers its factories with ui_slots: no timer,
no thread, no file read. The bar's once-a-second check is made by its
factory.

The frozen functions of INT-C3 (STYLE-5 and PKG-5 use them):

    UNSET, take_home_choice(), on_project_started(panel, choice, doc=None)
    open_sheet(parent, current, on_done)  on_done(new_style_or_None, how)
    classify_change(old, new) -> "same" | "palette" | "form" | "clear"
    set_style(panel, d, how) -> bool
    apply_style_colours(panel, d, then=None) -> bool   (no agent turn)
    restyle_turn(panel, old, new) -> None              (one agent turn)

They take the AgentPanel; panel.py itself has no style code (INT B2).
A style change in the middle of a design ladder also rewrites the style
part of the ladder's level checkpoints, so a later level rollback keeps the
person's style (STYLE-1 review gap).

Colours: tokens only (style.tokens()); the tiles and swatches paint the
palette values atech_style hands out at run time.
"""
import copy
import importlib
import os
import shutil
import sys
import tempfile
import time
import weakref

from PySide6 import QtCore, QtGui, QtWidgets

from . import style as _style
from . import ui_slots

KIT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_kit")
SCRIPT = "model.py"
INTENT = "intent.json"
STYLE_FILE = "style.json"
#: The longest side of a mood picture as it is kept (px).
MOOD_MAX_PX = 1600
#: Mood files larger than this are refused before they are read (bytes).
MOOD_MAX_BYTES = 40 * 1024 * 1024
MOOD_SLOTS = 3
#: The key a picked style carries while its pictures wait in a scratch
#: folder (normalize keeps unknown keys; save drops them).
STAGED = "_staged"
STAGING_PREFIX = "atech_style_"

#: Every word this module puts on screen. The turn text is the only place
#: "Restyle" appears (R1407 checks it).
TEXT = {
    "style": "Style:",
    "agent": "Agent's choice",
    "agent_tip": "The agent picks a look that suits the product.",
    "taste": "My taste: %s",
    "surprise": "Surprise me",
    "surprise_tip": "Pick one of the looks at random.",
    "surprise_pick": "Surprise: %s",
    "more": "More styles…",
    "change": "Change…",
    "change_tip": "Pick another style for this chat",
    "bar_tip": "The style of this chat",
    "sheet_title": "Choose a style",
    "pick": "Pick a look",
    "colours": "Colours",
    "custom": "Custom",
    "custom_tip": "Pick your own colour for one part",
    "yours": "Make it yours",
    "text": "Text on the front (up to 24 letters)",
    "for": "Who is it for? (optional)",
    "motif": "A small symbol (optional)",
    "privacy": ("The style you pick, the text you ask for on the front, who it "
                "is for, your own words about it and any mood pictures you add "
                "are sent to the AI engine with your request, like the rest of "
                "the chat."),
    "font_line": "This style's lettering cannot draw %s, so it was left out.",
    "mood": "Mood pictures (up to 3)",
    "mood_help": "Pictures for the feel: colours, materials, mood. They are not copied.",
    "mood_drop": "Drop pictures here, or click to add them.",
    "mood_some": "%d of 3 added. Drop or click to add more.",
    "mood_full": "3 of 3 added.",
    "mood_clear": "Remove pictures",
    "mood_bad": "Could not use %s: it is not a picture this app can read.",
    "mood_big": "Could not use %s: it is larger than 40 MB.",
    "mood_pick": "Add mood pictures",
    "words": "Or say it in words",
    "words_hint": "For example: cute and pastel, or tough like a tool",
    "find": "Find a style",
    "no_words": "No style matches those words. Try words like cute, retro, tough or calm.",
    "found": "Found: %s",
    "make_taste": "Make this my taste",
    "cancel": "Cancel",
    "busy": "Wait for the agent to finish.",
    "use_new": "Use this for new projects",
    "caption": "Changes here apply right away.",
    "palette_action": "Choose a style…",
    "colours_title": "New colours",
    "colours_body": ("Rebuilding with the new colours. The agent is not asked. "
                     "Undo puts the old ones back."),
    "own_colours": "Some parts keep their own colours: %s.",
    "saved_first": "Style saved. It is used for your first request.",
    "drawing_pick": "Choose your drawing",
    "restyle_turn": ("Restyle: %s → %s. Keep the board, the modules, the "
                     "cables, every opening, the fasteners, the split and the "
                     "size. Change the edges, the surfaces, the details and the "
                     "colours to the new style direction."),
}

#: The sheet's action button: classify_change -> (no build yet, with a build).
ACTION_LABELS = {
    "same": ("Done", "Done"),
    "palette": ("Use this style", "Use these colours (free)"),
    "clear": ("Use Agent's choice", "Use Agent's choice (free)"),
    "form": ("Use this style", "Use this style (one more agent reply)"),
}

#: The motif combo box: (label, atech_style.MOTIFS value).
MOTIF_CHOICES = (("None", ""), ("Star", "star"), ("Heart", "heart"),
                 ("Bolt", "bolt"), ("Leaf", "leaf"), ("Moon", "moon"),
                 ("Drop", "drop"), ("Flower", "flower"),
                 ("My drawing…", "drawing"))

#: Home's preset chips when the taste has no recent looks.
HOME_DEFAULTS = ("bubbly", "retro", "workshop", "nordic")

#: set_style: what each kind of change does. "colours" rebuilds the same
#: script with the new style (free); "turn" asks the agent (one turn).
ROUTES = {"palette": "colours", "clear": "colours", "form": "turn"}

#: Keys of a style that make a change a "form" change (anything the script
#: would have to draw differently). The palette, the label and the
#: bookkeeping keys are not.
_NOT_FORM = ("v", "set_by", "label", "palette", "seed", "updated")

STYLE_UI_QSS = """
QDialog#StyleSheetDialog {{ background: {panel}; }}
QScrollArea#StyleSheetBody {{ background: transparent; border: none; }}
QWidget#StyleSheetInner {{ background: transparent; }}
QFrame#StyleMoodDrop {{
    background: {sunken}; border: 1px dashed {line_strong}; border-radius: {r_lg}px;
}}
QFrame#StyleMoodDrop[hover="true"] {{ border: 1px dashed {accent}; }}
QFrame#ComposerStyleBar {{ background: transparent; border: none; }}
"""


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent style_ui] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def _S():
    """agent_kit/atech_style (imported on first use)."""
    if KIT_DIR not in sys.path:
        sys.path.append(KIT_DIR)
    import atech_style
    return atech_style


def _qss():
    return _style.qss(STYLE_UI_QSS, components=True, reset=False)


def _label(d):
    if d is None:
        return TEXT["agent"]
    s = _S().normalize(d)
    return (s or {}).get("label") or TEXT["custom"]


def _short_name(d):
    """"Art deco · Ivory" (label and palette name)."""
    s = _S().normalize(d) if isinstance(d, dict) else None
    if not s:
        return TEXT["agent"]
    return " · ".join(p for p in (s.get("label"),
                                       (s.get("palette") or {}).get("name")) if p)


def _qcolor(value):
    return QtGui.QColor(value)


def _tok(name):
    return QtGui.QColor(_style.tokens()[name])


def _is_busy(panel):
    if panel is None:
        return False
    return bool(getattr(panel, "_busy", False)) or \
        getattr(panel, "_pending", None) is not None


def _chat_state(panel):
    """The ChatState the person is looking at: the shown chat's state,
    else the turn's (_cur) when no chat is shown yet; None when that chat
    has no state (no project open, nothing said yet)."""
    if panel is None:
        return None
    key = getattr(panel, "_shown_key", None)
    docs = getattr(panel, "_docs", None)
    if key is not None and isinstance(docs, dict):
        return docs.get(key)
    return getattr(panel, "_cur", None)


def _fc_home():
    try:
        import FreeCAD
        home = FreeCAD.getHomePath()
        if home:
            return home
    except Exception:                                  # noqa: BLE001
        pass
    return sys.prefix


_RAW = {}


def _raw_font(key):
    """A QRawFont of style font `key` (the file the kit's text uses), or
    None when no file is found."""
    try:
        path = _S().font_file(key or "sans", _fc_home())
    except Exception:                                  # noqa: BLE001
        path = None
    if not path:
        return None
    if path not in _RAW:
        raw = QtGui.QRawFont(path, 16)
        _RAW[path] = raw if raw.isValid() else None
    return _RAW[path]


def text_for_font(text, font_key):
    """(kept, dropped): the letters of `text` the style's font can draw and
    the atech_style rules allow, and the ones left out (in order, once)."""
    extra = " .-&'!?"
    raw = _raw_font(font_key)
    kept, dropped = [], []
    for ch in str(text or ""):
        ok = ch.isalpha() or ch.isdigit() or ch in extra
        if ok and ch != " " and raw is not None and not raw.supportsCharacter(ch):
            ok = False
        if ok:
            kept.append(ch)
        elif ch not in dropped:
            dropped.append(ch)
    return "".join(kept)[:24], dropped


# ------------------------------------------------------------ the change
def _file_form(d):
    """The saved form of a style (no time stamp), None for None."""
    if d is None:
        return None
    out = _S().to_file(d)
    if out is None:
        return None
    out.pop("updated", None)
    return out


def _has_staged_files(d):
    src = d.get(STAGED) if isinstance(d, dict) else None
    if not src or not os.path.isdir(src):
        return False
    names = list(d.get("mood") or ())
    dr = (d.get("personal") or {}).get("drawing")
    if dr:
        names.append(dr)
    return any(os.path.isfile(os.path.join(src, n)) for n in names)


def classify_change(old, new):
    """INT-C3. "same", "palette" (only the palette's colours differ),
    "clear" (a style to Agent's choice) or "form" (anything the script must
    draw differently: preset, edges, surface, text, motif, mood, words,
    note ...). Never raises ("form" on doubt)."""
    try:
        S = _S()
        if new is None:
            return "same" if old is None else "clear"
        if old is None:
            return "form"
        a, b = _file_form(old), _file_form(new)
        if a is None or b is None:
            return "form"
        if _has_staged_files(new):
            return "form"
        for k in S.SAVED_KEYS:
            if k in _NOT_FORM:
                continue
            if a.get(k) != b.get(k):
                return "form"
        pa, pb = a.get("palette") or {}, b.get("palette") or {}
        if any(pa.get(r) != pb.get(r) for r in S.ROLES):
            return "palette"
        return "same"
    except Exception as exc:                           # noqa: BLE001
        _log("classify_change: %r" % (exc,))
        return "form"


def _bring_files(ws, d):
    """Copy the mood pictures and the drawing a picked style keeps in its
    scratch folder into the chat folder (style.json names them)."""
    if not isinstance(d, dict):
        return
    src = d.get(STAGED)
    if not src or not os.path.isdir(src) or not os.path.isdir(ws):
        return
    try:
        if os.path.samefile(src, ws):
            return
    except OSError:
        return
    names = list(d.get("mood") or ())
    dr = (d.get("personal") or {}).get("drawing")
    if dr:
        names.append(dr)
    for n in names:
        a, b = os.path.join(src, n), os.path.join(ws, n)
        if not os.path.isfile(a) or os.path.islink(a):
            continue
        try:
            if os.path.lexists(b):
                os.unlink(b)
            shutil.copyfile(a, b)
        except OSError as exc:
            _log("copy %s: %r" % (n, exc))


def _drop_staging(d):
    """Remove the scratch folder of a picked style once its files are in
    the chat folder (only a folder this module made)."""
    src = d.get(STAGED) if isinstance(d, dict) else None
    if src and os.path.basename(src).startswith(STAGING_PREFIX) and os.path.isdir(src):
        shutil.rmtree(src, ignore_errors=True)


def _clean(d):
    """`d` without the scratch-folder key."""
    if not isinstance(d, dict):
        return d
    out = dict(d)
    out.pop(STAGED, None)
    return out


def keep_style_in_ladder(panel, ws):
    """A style change while a design ladder runs: every level checkpoint at
    or below the running level gets the current style.json as its style
    part (panel.save_level_checkpoint when the checkpoint holds today's
    model.py, else only the style file). Without this a later level that
    fails rolls back to a checkpoint holding the OLD style, undoing (or
    deleting) the person's choice. Returns the number of checkpoints
    rewritten; 0 when no ladder runs."""
    try:
        from . import panel as P
        level_of = getattr(panel, "_ladder_level", None) or P.AgentPanel._ladder_level
        lvl = level_of(ws)
        if lvl is None:
            return 0
        model = P._read_regular(os.path.join(ws, SCRIPT))
        style_data = P._read_regular(os.path.join(ws, STYLE_FILE))
        n_done = 0
        for n in range(int(lvl), 0, -1):
            ck = P._read_regular(os.path.join(ws, P.LEVEL_CKPT_MODEL % n))
            if ck is None:
                continue
            if model is not None and ck == model:
                if P.save_level_checkpoint(ws, n):
                    n_done += 1
                continue
            P._write_file(os.path.join(ws, P.LEVEL_CKPT_STYLE % n),
                          style_data if style_data is not None else b"", 0o444)
            n_done += 1
        return n_done
    except Exception as exc:                           # noqa: BLE001
        _log("ladder checkpoint: %r" % (exc,))
        return 0


def _write_style(panel, state, d):
    """Save `d` as the chat's style.json (None: remove it), after the
    chat's build 0 was kept with the OLD style. True when written."""
    S = _S()
    ws = state.ws
    if os.path.isfile(os.path.join(ws, SCRIPT)):
        keep = getattr(panel, "_keep_base", None)
        if callable(keep):
            try:
                keep(state)
            except Exception as exc:                   # noqa: BLE001
                _log("keep base: %r" % (exc,))
    if d is None:
        ok = S.clear(ws)
    else:
        _bring_files(ws, d)
        ok = S.save(ws, _clean(d)) is not None
        if ok:
            S.remember(_clean(d))
            _drop_staging(d)
    if ok:
        keep_style_in_ladder(panel, ws)
    return ok


def _hint(panel, text):
    fn = getattr(panel, "_flash_hint", None)
    if callable(fn):
        try:
            fn(text)
        except Exception:                              # noqa: BLE001
            pass


def set_style(panel, d, how):
    """INT-C3: save (or clear) the chat's style.json, then by `how`:
    "palette" and "clear" rebuild with the new colours (free,
    apply_style_colours); "form" asks the agent for one turn
    (restyle_turn); "same" does nothing. Before the chat's first build the
    style is only saved. Refused (False) while the agent works."""
    if how == "same":
        _drop_staging(d)
        return True
    if _is_busy(panel):
        _hint(panel, TEXT["busy"])
        _drop_staging(d)        # R1411: a refused pick keeps no scratch folder
        return False
    state = _chat_state(panel)
    if state is None or not getattr(state, "ws", None):
        _drop_staging(d)
        return False
    old = _S().load(state.ws)
    if not _write_style(panel, state, d):
        _drop_staging(d)
        return False
    if not os.path.isfile(os.path.join(state.ws, SCRIPT)):
        _hint(panel, TEXT["saved_first"])
        return True
    route = ROUTES.get(how)
    if route == "colours":
        apply_style_colours(panel, d)
    elif route == "turn":
        restyle_turn(panel, old, _clean(d))
    return True


def _off_palette_line(ws, since):
    """"Some parts keep their own colours: Back, Lid." from the sandbox
    build's result.json (newer than `since`); "" when every part wears the
    palette or there is no result (in-process builds write none)."""
    try:
        import json
        path = os.path.join(ws, ".atech_sandbox", "result.json")
        if not os.path.isfile(path) or os.path.getmtime(path) < since - 1:
            return ""
        with open(path, encoding="utf-8") as fh:
            res = json.load(fh)
        if not isinstance(res, dict) or not res.get("part_colours"):
            return ""
        f = _S().facts(res, ws)
        off = ((f or {}).get("palette") or {}).get("off") or []
        names = []
        for p in off:
            n = p.get("label") or ""
            if n and n not in names:
                names.append(n)
        return TEXT["own_colours"] % ", ".join(names[:6]) if names else ""
    except Exception as exc:                           # noqa: BLE001
        _log("off-palette line: %r" % (exc,))
        return ""


def apply_style_colours(panel, d, then=None):
    """INT-C3: the new colours without an agent turn. Saves `d` when the
    chat's style.json differs, then rebuilds today's model.py as a new
    build (one undo step; the old style.json stays with the old build).
    Like the end of panel.apply_dimensions, but with no "nothing to
    rebuild" check: model.py is the same, the colours are not.
    `then(ok)` once the build is in. False when refused (a build or a turn
    is running), when there is no chat, or when there is no model.py yet
    (the style is then saved for the first request)."""
    if _is_busy(panel):
        _hint(panel, TEXT["busy"])
        return False
    state = _chat_state(panel)
    if state is None or not getattr(state, "ws", None):
        return False
    from . import build
    S = _S()
    ws = state.ws
    if _file_form(S.load(ws)) != _file_form(d) or _has_staged_files(d):
        if not _write_style(panel, state, d):
            return False
    else:
        # the caller saved style.json itself (the look gate may): the
        # ladder's checkpoints still get it
        keep_style_in_ladder(panel, ws)
    refresh_brief(ws)
    if not os.path.isfile(os.path.join(ws, build.SCRIPT)):
        _hint(panel, TEXT["saved_first"])
        return False
    panel._keep_base(state)
    panel._clear_empty()
    panel._has_messages = True
    panel.show_notice(TEXT["colours_title"], TEXT["colours_body"])
    panel._cur = state
    panel._build_card = None
    panel._build_sig = None
    panel._turn_failed = False
    panel._progress_note = ""
    panel._applied = build.snapshot(ws)
    files = [build.SCRIPT] + ([build.INTENT] if os.path.isfile(
        os.path.join(ws, build.INTENT)) else [])
    t0 = time.time()

    def done(fix):
        try:
            panel._remember(state)
        except Exception as exc:                       # noqa: BLE001
            _log("remember: %r" % (exc,))
        if not fix:
            line = _off_palette_line(ws, t0)
            card = getattr(panel, "_build_card", None)
            if line and card is not None and hasattr(card, "append"):
                try:
                    card.append(line)
                except Exception as exc:               # noqa: BLE001
                    _log("own colours line: %r" % (exc,))
        if then is not None:
            then(not fix)
    panel._run_build(files, preview=False, send_fix=False, then=done)
    return True


def refresh_brief(ws):
    """R1411: the brief's character row (palette, words, owner's text)
    follows style.json after a style change that has no user turn (a free
    recolour, a look-check palette change), so ./check's BRIEF line and the
    product pack judge the new colours. Only an existing brief changes, and
    only when its character differs. Returns the brief written, or None."""
    try:
        from . import p2p_ws
        B = p2p_ws.kit("p2p_brief")
        old = B.load(ws) if ws else None
        if old is None:
            return None
        if B.character(ws) == (old.get("character") or B.character(None)):
            return None
        nb = B.update(old, "", ws=ws)
        if not nb.get("changes"):
            return None
        p2p_ws.write(ws, nb, B)
        return nb
    except Exception as exc:                           # noqa: BLE001
        _log("brief not refreshed: %r" % (exc,))
        return None


def restyle_turn(panel, old, new):
    """INT-C3: one visible user turn that changes the style's form. A user
    turn ends a running design ladder (build.start_levels), so a finished
    build gets exactly this one turn."""
    text = TEXT["restyle_turn"] % (_label(old), _label(new))
    try:
        panel.ask(text)
    except Exception as exc:                           # noqa: BLE001
        _log("restyle turn: %r" % (exc,))


# ------------------------------------------------------------- Home choice
class _Unset(object):
    def __repr__(self):
        return "UNSET"


#: INT-C3: Home's style chips were not touched (the taste default applies).
UNSET = _Unset()
_HOME = {"choice": UNSET}
_CHIPS = weakref.WeakSet()


def home_choice():
    """What the Home chips hold now, without taking it."""
    return _HOME["choice"]


def set_home_choice(choice):
    old = _HOME["choice"]
    _HOME["choice"] = choice
    if isinstance(old, dict) and old is not choice and old.get(STAGED) and (
            not isinstance(choice, dict) or choice.get(STAGED) != old.get(STAGED)):
        _drop_staging(old)      # R1411: a pick replaced before use keeps no scratch folder
    for w in list(_CHIPS):      # R1710: every chip row (Home's, the New project sheet's)
        try:
            w.choiceChanged.emit()
        except RuntimeError:
            pass


def take_home_choice():
    """INT-C3: UNSET | None (Agent's choice) | a style dict, and Home's
    chips start over (the choice is used once, for one new project)."""
    c = _HOME["choice"]
    _HOME["choice"] = UNSET
    for w in list(_CHIPS):
        try:
            w.reset()
        except RuntimeError:
            pass
    return c


def _taste_changed():
    """The taste file changed (the setup window's style step, Settings >
    Design style): Home's untouched chips show the new start chip, so the
    chip shown is the style Start applies. An explicit Home pick stands:
    it is what Start applies, and its chip is already checked."""
    if _HOME["choice"] is not UNSET:
        return
    for w in list(_CHIPS):
        try:
            w.reset()
        except RuntimeError:
            pass


def on_project_started(panel, choice, doc=None):
    """INT-C3: a new project from Home. UNSET: the taste default, when
    one is set, saved with set_by "taste"; None: Agent's choice, no
    style.json even with a taste; a dict: saved as it is. The folder is the
    chat's (panel._state_for(doc).ws: made now, used by the first turn)."""
    try:
        S = _S()
        state_for = getattr(panel, "_state_for", None)
        if not callable(state_for) or choice is None:
            return None
        if choice is UNSET:
            d = S.taste_default()
            if d is None:
                return None
            d = dict(d, set_by="taste")
        elif isinstance(choice, dict):
            d = choice
        else:
            return None
        if doc is None:
            active = getattr(panel, "_active_document", None)
            doc = active() if callable(active) else None
        state = state_for(doc)
        ws = getattr(state, "ws", None)
        if not ws:
            return None
        _bring_files(ws, d)
        if S.save(ws, _clean(d)) is not None:
            S.remember(_clean(d))
            _drop_staging(d)
    except Exception as exc:                           # noqa: BLE001
        _log("project style: %r" % (exc,))
    finally:
        if isinstance(choice, dict):
            _drop_staging(choice)   # R1411: used or not, the scratch folder goes
    return None


# -------------------------------------------------------------- painting
def _edge_path(rect, s):
    """The body outline in the style's edge language."""
    path = QtGui.QPainterPath()
    edges = s.get("edges")
    if edges == "chamfer":
        c = 10.0
        x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
        path.addPolygon(QtGui.QPolygonF([
            QtCore.QPointF(x0 + c, y0), QtCore.QPointF(x1 - c, y0),
            QtCore.QPointF(x1, y0 + c), QtCore.QPointF(x1, y1 - c),
            QtCore.QPointF(x1 - c, y1), QtCore.QPointF(x0 + c, y1),
            QtCore.QPointF(x0, y1 - c), QtCore.QPointF(x0, y0 + c)]))
        path.closeSubpath()
    elif edges == "facet":
        x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
        path.addPolygon(QtGui.QPolygonF([
            QtCore.QPointF(x0 + 14, y0), QtCore.QPointF(x1 - 6, y0 + 4),
            QtCore.QPointF(x1, y0 + rect.height() * 0.55),
            QtCore.QPointF(x1 - 18, y1), QtCore.QPointF(x0, y1 - 8)]))
        path.closeSubpath()
    elif edges == "sharp":
        path.addRect(rect)
    else:
        ratio = float(s.get("radius_ratio") or 0.0)
        r = max(3.0, min(rect.height() / 2.0, ratio * rect.height() * 1.25))
        path.addRoundedRect(rect, r, r)
    return path


class PresetTile(QtWidgets.QAbstractButton):
    """One preset as a 132 x 96 picture: the body in the palette's body
    colour, a band or split line in its second colour, three accent dots,
    the edge language (round, chamfered or faceted) and the name."""
    W, H = 132, 96
    #: the body rectangle; its centre pixel is the palette's body colour
    BODY = QtCore.QRectF(18, 10, 96, 54)

    def __init__(self, pid, parent=None, palette=0):
        super().__init__(parent)
        S = _S()
        self.pid = pid
        self.setObjectName("StyleTile_%s" % pid)
        self.setCheckable(True)
        self.setFixedSize(self.W, self.H)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        pre = S.PRESETS[pid]
        self.setText(pre["label"])
        self.setAccessibleName(pre["label"])
        self.setToolTip(pre["blurb"])
        self._style_d = None
        self.set_style(S.from_preset(pid, palette))

    def set_style(self, d):
        self._style_d = _S().normalize(d)
        self.update()

    def style_dict(self):
        return copy.deepcopy(self._style_d)

    def sizeHint(self):                                # noqa: N802
        return QtCore.QSize(self.W, self.H)

    def paintEvent(self, _ev):                         # noqa: N802
        S = _S()
        p = QtGui.QPainter(self)
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            t = _style.tokens()
            on = self.isChecked()
            frame = QtCore.QRectF(0.5, 0.5, self.W - 1.0, self.H - 1.0)
            bg = t["hover"] if (on or self.underMouse()) else t["panel"]
            edge = t["accent"] if self.hasFocus() else (t["text"] if on else t["line"])
            p.setPen(QtGui.QPen(_qcolor(edge), 2.0 if (on or self.hasFocus()) else 1.0))
            p.setBrush(_qcolor(bg))
            rr = float(_style.RADIUS["lg"])
            p.drawRoundedRect(frame.adjusted(0.5, 0.5, -0.5, -0.5), rr, rr)
            s = self._style_d or {}
            hexes = S.palette_hex(s)
            body = self.BODY
            path = _edge_path(body, s)
            p.setPen(QtGui.QPen(_qcolor(t["line_strong"]), 1.0))
            p.setBrush(_qcolor(hexes["body"]))
            p.drawPath(path)
            p.save()
            p.setClipPath(path)
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(_qcolor(hexes["second"]))
            if s.get("split") == "band" or float(s.get("band_mm") or 0) > 0:
                p.drawRect(QtCore.QRectF(body.left(), body.top() + 37, body.width(), 9))
            elif s.get("split") != "hidden":
                p.drawRect(QtCore.QRectF(body.left(), body.top() + 40, body.width(), 3))
            p.restore()
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(_qcolor(hexes["accent"]))
            for i in range(3):
                p.drawEllipse(QtCore.QPointF(body.right() - 14 - i * 10, body.top() + 9),
                              3.5, 3.5)
            f = QtGui.QFont(self.font())
            f.setPixelSize(_style.TYPE["small"])
            f.setWeight(QtGui.QFont.DemiBold if on else QtGui.QFont.Medium)
            p.setFont(f)
            p.setPen(_qcolor(t["text"]))
            box = QtCore.QRectF(6, body.bottom() + 4, self.W - 12, self.H - body.bottom() - 8)
            txt = QtGui.QFontMetrics(f).elidedText(self.text(), QtCore.Qt.ElideRight,
                                                   int(box.width()))
            p.drawText(box, QtCore.Qt.AlignHCenter | QtCore.Qt.AlignVCenter, txt)
        finally:
            p.end()

    def enterEvent(self, ev):                          # noqa: N802
        self.update()
        super().enterEvent(ev)

    def leaveEvent(self, ev):                          # noqa: N802
        self.update()
        super().leaveEvent(ev)


def _dots_pixmap(d, size=12, n=4):
    """A small strip of the style's palette dots (for a chip's icon)."""
    S = _S()
    hexes = S.palette_hex(d)
    roles = ("body", "second", "accent", "trim")[:n]
    w = n * size - (n - 1) * 2
    pm = QtGui.QPixmap(w, size)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    try:
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(_tok("line_strong"), 1.0))
        for i, role in enumerate(roles):
            p.setBrush(_qcolor(hexes[role]))
            p.drawEllipse(QtCore.QRectF(i * (size - 2) + 0.5, 0.5, size - 1.0, size - 1.0))
    finally:
        p.end()
    return pm


class _Swatches(QtWidgets.QWidget):
    """Five 14 px squares: body, second, accent, trim, lens."""
    PX = 14
    GAP = 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StyleSwatches")
        n = len(_S().ROLES)
        self.setFixedSize(n * self.PX + (n - 1) * self.GAP, self.PX)
        self._hexes = None

    def set_style(self, d):
        self._hexes = _S().palette_hex(d) if d is not None else None
        self.setVisible(d is not None)
        self.update()

    def paintEvent(self, _ev):                         # noqa: N802
        if not self._hexes:
            return
        p = QtGui.QPainter(self)
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            p.setPen(QtGui.QPen(_tok("line_strong"), 1.0))
            r = float(_style.RADIUS["xs"])
            for i, role in enumerate(_S().ROLES):
                p.setBrush(_qcolor(self._hexes[role]))
                p.drawRoundedRect(QtCore.QRectF(i * (self.PX + self.GAP) + 0.5, 0.5,
                                                self.PX - 1.0, self.PX - 1.0), r, r)
        finally:
            p.end()


class _PaletteSwatch(QtWidgets.QAbstractButton):
    """One palette: four colour dots and its name."""
    W, H = 128, 32

    def __init__(self, pal, parent=None):
        super().__init__(parent)
        self.pal = dict(pal)
        self.setCheckable(True)
        self.setFixedSize(self.W, self.H)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setText(str(pal.get("name") or ""))
        self.setAccessibleName(self.text())
        self.setObjectName("StylePalette_%s" % "".join(
            c for c in self.text() if c.isalnum()))

    def paintEvent(self, _ev):                         # noqa: N802
        S = _S()
        p = QtGui.QPainter(self)
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            t = _style.tokens()
            on = self.isChecked()
            p.setPen(QtGui.QPen(_qcolor(t["text"] if on else t["line"]),
                                2.0 if on else 1.0))
            p.setBrush(_qcolor(t["hover"] if on else t["panel"]))
            rr = float(_style.PILL["md"])
            p.drawRoundedRect(QtCore.QRectF(1, 1, self.W - 2.0, self.H - 2.0), rr, rr)
            hexes = S.palette_hex({"v": 1, "preset": "custom", "palette": self.pal})
            p.setPen(QtGui.QPen(_qcolor(t["line_strong"]), 1.0))
            for i, role in enumerate(("body", "second", "accent", "trim")):
                p.setBrush(_qcolor(hexes[role]))
                p.drawEllipse(QtCore.QPointF(14 + i * 11, self.H / 2.0), 5, 5)
            f = QtGui.QFont(self.font())
            f.setPixelSize(_style.TYPE["small"])
            p.setFont(f)
            p.setPen(_qcolor(t["text"]))
            p.drawText(QtCore.QRectF(58, 0, self.W - 64, self.H),
                       QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, self.text())
        finally:
            p.end()


class PaletteRow(QtWidgets.QWidget):
    """The three palettes of the picked preset and "Custom" (one colour
    dialog per part). paletteChanged(palette dict) when one is picked."""
    paletteChanged = QtCore.Signal(object)
    ROLE_NAMES = (("body", "Body colour"), ("second", "Second colour"),
                  ("accent", "Accent colour"), ("trim", "Trim colour"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StylePaletteRow")
        self._lay = QtWidgets.QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(8)
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)
        self._swatches = []
        self.custom = _style.button(TEXT["custom"], variant="secondary", size="sm",
                                    tip=TEXT["custom_tip"], name="StylePaletteCustom")
        menu = QtWidgets.QMenu(self.custom)
        for role, name in self.ROLE_NAMES:
            menu.addAction(name, lambda r=role: self.pick_custom(r))
        self.custom.setMenu(menu)
        self._cur = None
        self._lay.addStretch(1)
        self._lay.addWidget(self.custom)

    def set_style(self, d):
        """Show the palettes of `d`'s preset with `d`'s palette checked
        (no palettes for Agent's choice)."""
        S = _S()
        for w in self._swatches:
            self._group.removeButton(w)
            self._lay.removeWidget(w)
            w.deleteLater()
        self._swatches = []
        s = S.normalize(d) if d is not None else None
        self._cur = s
        self.custom.setEnabled(s is not None)
        if s is None:
            return
        pid = s.get("preset")
        pals = S.PRESETS[pid]["palettes"] if pid in S.PRESETS else S.CUSTOM_BASE["palettes"]
        now = s.get("palette") or {}
        for i, pal in enumerate(pals):
            sw = _PaletteSwatch(pal, self)
            sw.setChecked(all(pal.get(r) == now.get(r) for r in S.ROLES))
            sw.clicked.connect(lambda _c=False, pp=dict(pal): self.paletteChanged.emit(pp))
            self._group.addButton(sw)
            self._lay.insertWidget(i, sw)
            self._swatches.append(sw)

    def swatches(self):
        return list(self._swatches)

    def pick_custom(self, role, colour=None):
        """One part's own colour; `colour` (a QColor or "#rrggbb") skips the
        dialog (tests). Emits a palette named Custom."""
        S = _S()
        if self._cur is None:
            return None
        hexes = S.palette_hex(self._cur)
        if colour is None:
            colour = QtWidgets.QColorDialog.getColor(
                _qcolor(hexes.get(role)), self, dict(self.ROLE_NAMES).get(role, ""))
            if not colour.isValid():
                return None
        c = _qcolor(colour) if not isinstance(colour, QtGui.QColor) else colour
        pal = dict(self._cur.get("palette") or {})
        pal[role] = c.name().upper()
        pal["name"] = TEXT["custom"]
        self.paletteChanged.emit(pal)
        return pal


# ------------------------------------------------------------- flow layout
class _Flow(QtWidgets.QLayout):
    """Left to right, wrapping (the Home chips)."""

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
        """Lines of items, each item centred on its line's height."""
        lines, cur, x = [], [], rect.x()
        for it in self._items:
            if it.widget() is not None and it.widget().isHidden():
                continue
            hint = it.sizeHint()
            if cur and x + hint.width() > rect.right() + 1:
                lines.append(cur)
                cur, x = [], rect.x()
            cur.append((it, hint, x))
            x += hint.width() + self._gap
        if cur:
            lines.append(cur)
        y = rect.y()
        for i, line in enumerate(lines):
            h = max(hint.height() for _it, hint, _x in line)
            if not test:
                for it, hint, lx in line:
                    it.setGeometry(QtCore.QRect(
                        QtCore.QPoint(lx, y + (h - hint.height()) // 2), hint))
            y += h + (self._gap if i < len(lines) - 1 else 0)
        return y - rect.y()


# ------------------------------------------------------------------- Home
class StyleChips(QtWidgets.QWidget):
    """Home's style row: "Style:" and chips. Exactly one is checked; at
    start "My taste" when a taste is set, else "Agent's choice". The pick
    waits in take_home_choice() for the next project.

    R1710: the New project sheet embeds the same row with all_looks=True
    (every look, no "Style:" label: the sheet's heading says it) and
    show_choice() puts the held pick on its chips; choiceChanged is
    emitted whenever the Home choice changes, from any row."""

    choiceChanged = QtCore.Signal()

    def __init__(self, parent=None, home=None, all_looks=False):
        super().__init__(parent)
        self.setObjectName("HomeStyleChips")
        self.home = home
        self.all_looks = bool(all_looks)
        self.setStyleSheet(_qss())
        # R1411: the chips wrap to the slot's width and are as tall as
        # their rows, never stretched taller by the Home column
        sp = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                   QtWidgets.QSizePolicy.Maximum)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self._flow = _Flow(self, 6)
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)
        self._chips = {}
        self._dialog = None
        _CHIPS.add(self)
        self.reset()

    def restyle(self):
        self.setStyleSheet(_qss())
        for b in self._chips.values():
            _style.restyle_button(b)

    def chips(self):
        """{key: chip}: "agent", "taste", "preset_<id>", "surprise", "picked",
        "more"."""
        return dict(self._chips)

    def checked_key(self):
        for k, b in self._chips.items():
            if b.isCheckable() and b.isChecked() and not b.isHidden():
                return k
        return None

    def _chip(self, key, text, checkable=True, on_click=None):
        b = _style.button(text, variant="chip", checkable=checkable,
                          name="StyleChip_%s" % key, on_click=on_click)
        if checkable:
            self._group.addButton(b)
        self._flow.addWidget(b)
        self._chips[key] = b
        return b

    def _presets(self):
        S = _S()
        out = []
        if self.all_looks:
            recent = {r.get("preset"): r for r in (S.load_taste().get("recent") or [])}
            return [(pid, recent.get(pid)) for pid in S.PRESET_IDS]
        for r in (S.load_taste().get("recent") or []):
            pid = r.get("preset")
            if pid in S.PRESETS and pid not in [o[0] for o in out]:
                out.append((pid, r))
            if len(out) == 4:
                break
        for pid in HOME_DEFAULTS:
            if len(out) == 4:
                break
            if pid not in [o[0] for o in out]:
                out.append((pid, None))
        return out

    def reset(self):
        """Build the chips again (the recent looks change) and check the
        start chip: My taste when a taste is set, else Agent's choice."""
        S = _S()
        for b in list(self._chips.values()):
            self._group.removeButton(b)
            self._flow.removeWidget(b)
            b.hide()
            b.deleteLater()
        self._chips = {}
        while self._flow.count():
            it = self._flow.takeAt(0)
            w = it.widget() if it is not None else None
            if w is not None:
                w.hide()
                w.deleteLater()
        if not self.all_looks:
            lab = QtWidgets.QLabel(TEXT["style"], self)
            lab.setProperty("textRole", "secondary")
            self._flow.addWidget(lab)
        self._chip("agent", TEXT["agent"], on_click=lambda: set_home_choice(None)) \
            .setToolTip(TEXT["agent_tip"])
        taste = S.taste_default()
        if taste is not None:
            t = dict(taste, set_by="taste")
            self._chip("taste", TEXT["taste"] % _label(taste),
                       on_click=lambda: set_home_choice(copy.deepcopy(t)))
        for pid, recent in self._presets():
            d = S.from_preset(pid, (recent or {}).get("palette") or 0) or S.from_preset(pid)
            txt = (recent or {}).get("personal_text") or ""
            if txt:
                d["personal"]["text"] = txt
            self._chip("preset_" + pid, S.PRESETS[pid]["label"],
                       on_click=lambda dd=d: set_home_choice(copy.deepcopy(dd)))
        self._chip("surprise", TEXT["surprise"], on_click=self._surprise) \
            .setToolTip(TEXT["surprise_tip"])
        picked = self._chip("picked", "")
        picked.hide()
        self._chip("more", TEXT["more"], checkable=False, on_click=self._more)
        start = self._chips.get("taste") or self._chips["agent"]
        start.setChecked(True)
        self._flow.invalidate()
        self.updateGeometry()

    def show_choice(self, choice):
        """R1710: check the chip that holds `choice` (UNSET: the start chip;
        None: Agent's choice; a dict: its look's chip, the Surprise chip
        for a surprise, else the picked chip). Nothing is stored."""
        try:
            if choice is UNSET:
                (self._chips.get("taste") or self._chips["agent"]).setChecked(True)
                return
            if choice is None:
                self._chips["agent"].setChecked(True)
                return
            if not isinstance(choice, dict):
                return
            if choice.get("set_by") == "surprise":
                b = self._chips["surprise"]
                b.setText(TEXT["surprise_pick"] % _short_name(choice))
                b.setAccessibleName(b.text())
                b.setChecked(True)
                return
            chip = self._chips.get("preset_%s" % choice.get("preset"))
            if chip is not None:
                chip.setChecked(True)
                return
            b = self._chips["picked"]
            b.setText(_short_name(choice))
            b.setIcon(QtGui.QIcon(_dots_pixmap(choice)))
            b.setIconSize(QtCore.QSize(_dots_pixmap(choice).width(), 12))
            b.setAccessibleName(b.text())
            b.show()
            b.setChecked(True)
            self._flow.invalidate()
        except (KeyError, RuntimeError) as exc:
            _log("show choice: %r" % (exc,))

    def _surprise(self):
        d = _S().surprise()
        set_home_choice(d)
        b = self._chips["surprise"]
        b.setText(TEXT["surprise_pick"] % _short_name(d))
        b.setIcon(QtGui.QIcon(_dots_pixmap(d)))
        b.setIconSize(QtCore.QSize(_dots_pixmap(d).width(), 12))
        b.setAccessibleName(b.text())
        b.setChecked(True)

    def _current(self):
        c = home_choice()
        if c is UNSET:
            return _S().taste_default()
        return c

    def _more(self):
        self._dialog = open_sheet(self.window(), self._current(), self.from_sheet)

    def from_sheet(self, d, how=None):
        """The sheet's pick becomes the Home choice."""
        set_home_choice(d)
        if d is None:
            self._chips["agent"].setChecked(True)
            return
        b = self._chips["picked"]
        b.setText(_short_name(d))
        b.setIcon(QtGui.QIcon(_dots_pixmap(d)))
        b.setIconSize(QtCore.QSize(_dots_pixmap(d).width(), 12))
        b.setAccessibleName(b.text())
        b.show()
        b.setChecked(True)
        self._flow.invalidate()


# --------------------------------------------------------------- composer
class StyleBar(QtWidgets.QFrame):
    """Above the composer: the chat's colours, its style in words (or
    Agent's choice) and Change.... Hidden while no chat is open. It looks
    at style.json once a second (start_watch: made by the factory)."""
    POLL_MS = 1000

    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.setObjectName("ComposerStyleBar")
        self.panel = panel
        self.setStyleSheet(_qss())
        # R1411: one line the composer's width, its own height only
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(8)
        # final review (style-words-unexplained): the bar says what it is
        self.label = QtWidgets.QLabel(TEXT["style"], self)
        self.label.setObjectName("StyleBarLabel")
        self.label.setProperty("textRole", "secondary")
        self.swatches = _Swatches(self)
        self.summary = QtWidgets.QLabel(TEXT["agent"], self)
        self.summary.setObjectName("StyleBarSummary")
        self.summary.setProperty("textRole", "secondary")
        self.summary.setToolTip(TEXT["bar_tip"])
        self.summary.setMinimumWidth(40)
        self.summary.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                                   QtWidgets.QSizePolicy.Preferred)
        self.change = _style.button(TEXT["change"], variant="quiet", size="sm",
                                    tip=TEXT["change_tip"], name="StyleBarChange",
                                    on_click=self.open_sheet)
        lay.addWidget(self.label)
        lay.addWidget(self.swatches)
        lay.addWidget(self.summary, 1)
        lay.addWidget(self.change)
        self._sig = None
        self._timer = None
        self._dialog = None
        self.refresh()

    def restyle(self):
        self.setStyleSheet(_qss())
        _style.restyle_button(self.change)
        self.swatches.update()

    def start_watch(self):
        if self._timer is None:
            self._timer = QtCore.QTimer(self)
            self._timer.setInterval(self.POLL_MS)
            self._timer.timeout.connect(self.refresh)
        self._timer.start()
        return self._timer

    def state(self):
        return _chat_state(self.panel)

    def refresh(self):
        """Hide without a chat; else show the style when style.json (or the
        chat) changed since the last look. Never raises."""
        try:
            st = self.state()
            ws = getattr(st, "ws", None)
            if not ws:
                self._sig = None
                if not self.isHidden():
                    self.hide()
                return
            path = os.path.join(ws, STYLE_FILE)
            try:
                mt = os.stat(path).st_mtime_ns
            except OSError:
                mt = None
            sig = (ws, mt)
            if sig != self._sig:
                self._sig = sig
                d = _S().load(ws)
                self.swatches.set_style(d)
                text = _S().summary(d) if d is not None else TEXT["agent"]
                self.summary.setText(text or TEXT["agent"])
                self.summary.setToolTip("%s: %s" % (TEXT["bar_tip"], text or TEXT["agent"]))
            if self.isHidden():
                self.show()
        except Exception as exc:                       # noqa: BLE001
            _log("style bar: %r" % (exc,))

    def open_sheet(self):
        st = self.state()
        if st is None:
            return None
        panel = self.panel

        def done(d, how):
            set_style(panel, d, how)
            self._sig = None
            self.refresh()
        self._dialog = open_sheet(self.window(), _S().load(st.ws), done,
                                  panel=panel, ws=st.ws)
        return self._dialog


# ------------------------------------------------------------------ sheet
class _MoodDrop(QtWidgets.QFrame):
    """Drop up to three pictures here (or click to choose them)."""
    changed = QtCore.Signal()

    def __init__(self, sheet, parent=None):
        super().__init__(parent)
        self.setObjectName("StyleMoodDrop")
        self.sheet = sheet
        self.setAcceptDrops(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setMinimumHeight(64)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)
        self.thumbs = QtWidgets.QHBoxLayout()
        self.thumbs.setSpacing(6)
        lay.addLayout(self.thumbs)
        self.label = QtWidgets.QLabel(TEXT["mood_drop"], self)
        self.label.setProperty("textRole", "secondary")
        self.label.setWordWrap(True)
        lay.addWidget(self.label, 1)
        self.clear_btn = _style.button(TEXT["mood_clear"], variant="quiet", size="sm",
                                       name="StyleMoodClear", on_click=self.clear)
        lay.addWidget(self.clear_btn)
        self.problem = ""
        self.sync()

    def sync(self):
        while self.thumbs.count():
            it = self.thumbs.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        names = self.sheet.mood_names()
        for n in names:
            path = self.sheet.mood_path(n)
            lab = QtWidgets.QLabel(self)
            pm = QtGui.QPixmap(path) if path else QtGui.QPixmap()
            if not pm.isNull():
                lab.setPixmap(pm.scaled(40, 40, QtCore.Qt.KeepAspectRatio,
                                        QtCore.Qt.SmoothTransformation))
            lab.setToolTip(n)
            self.thumbs.addWidget(lab)
        k = len(names)
        text = TEXT["mood_drop"] if k == 0 else (
            TEXT["mood_full"] if k >= MOOD_SLOTS else TEXT["mood_some"] % k)
        self.label.setText(text + (" " + self.problem if self.problem else ""))
        self.clear_btn.setVisible(k > 0)

    def clear(self):
        self.sheet.set_mood([])
        self.problem = ""
        self.sync()
        self.changed.emit()

    def add_files(self, paths):
        """Keep the pictures (each at most MOOD_MAX_PX on its longest side,
        as JPEG) in the sheet's scratch folder. Returns the names added."""
        added, problems = [], []
        for path in paths:
            if len(self.sheet.mood_names()) >= MOOD_SLOTS:
                break
            n = self.sheet.add_mood(path, problems)
            if n:
                added.append(n)
        self.problem = " ".join(problems)
        self.sync()
        if added:
            self.changed.emit()
        return added

    def _urls(self, mime):
        out = []
        if mime is not None and mime.hasUrls():
            for u in mime.urls():
                if u.isLocalFile():
                    out.append(u.toLocalFile())
        return out

    def dragEnterEvent(self, ev):                      # noqa: N802
        if self._urls(ev.mimeData()):
            self.setProperty("hover", "true")
            self.style().unpolish(self)
            self.style().polish(self)
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragLeaveEvent(self, ev):                      # noqa: N802
        self.setProperty("hover", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(ev)

    def dropEvent(self, ev):                           # noqa: N802
        self.setProperty("hover", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        paths = self._urls(ev.mimeData())
        if paths:
            ev.acceptProposedAction()
            self.add_files(paths)

    def mousePressEvent(self, ev):                     # noqa: N802
        if ev.button() == QtCore.Qt.LeftButton:
            paths, _f = QtWidgets.QFileDialog.getOpenFileNames(
                self, TEXT["mood_pick"], os.path.expanduser("~"),
                "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)")
            if paths:
                self.add_files(paths)
        super().mousePressEvent(ev)


def save_picture(src, dst, max_px=MOOD_MAX_PX):
    """Read picture `src` and write it to `dst` as a JPEG whose longest
    side is at most `max_px` (transparent parts on white). True when
    written."""
    reader = QtGui.QImageReader(src)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > max_px:
        reader.setScaledSize(size.scaled(max_px, max_px, QtCore.Qt.KeepAspectRatio))
    img = reader.read()
    if img.isNull():
        return False
    if max(img.width(), img.height()) > max_px:
        img = img.scaled(max_px, max_px, QtCore.Qt.KeepAspectRatio,
                         QtCore.Qt.SmoothTransformation)
    flat = QtGui.QImage(img.size(), QtGui.QImage.Format_RGB32)
    flat.fill(QtCore.Qt.white)
    p = QtGui.QPainter(flat)
    p.drawImage(0, 0, img)
    p.end()
    return flat.save(dst, "JPG", 88)


class StyleSheetDialog(QtWidgets.QDialog):
    """The style sheet: pick a look, its colours, the owner's text, mood
    pictures, or say it in words. The action button says what the change
    costs (classify_change and whether the chat has a build) and waits
    while the agent works."""
    BUSY_MS = 500

    def __init__(self, parent=None, current=None, panel=None, ws=None):
        super().__init__(parent)
        S = _S()
        self.setObjectName("StyleSheetDialog")
        self.setWindowTitle(TEXT["sheet_title"])
        self.setProperty("atech", "true")
        self.setModal(True)
        self.panel = panel
        self.ws = ws
        self._current = S.normalize(current) if isinstance(current, dict) else None
        if self._current is not None and self._current.get("fallback"):
            self._current = None
        self._d = copy.deepcopy(self._current)
        self._staging = None
        self._syncing = False
        self.setStyleSheet(_qss())

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(10)
        title = QtWidgets.QLabel(TEXT["sheet_title"], self)
        title.setProperty("textRole", "title")
        root.addWidget(title)
        self.body = QtWidgets.QScrollArea(self)
        self.body.setObjectName("StyleSheetBody")
        self.body.setWidgetResizable(True)
        self.body.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.body.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        inner = QtWidgets.QWidget()
        inner.setObjectName("StyleSheetInner")
        inner.setProperty("atech", "true")
        self.body.setWidget(inner)
        root.addWidget(self.body, 1)
        lay = QtWidgets.QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(8)

        # 1. Pick a look
        lay.addWidget(self._section(TEXT["pick"]))
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)
        self.tiles = {}
        for i, pid in enumerate(S.PRESET_IDS):
            tile = PresetTile(pid, inner)
            tile.clicked.connect(lambda _c=False, p=pid: self.pick_preset(p))
            self._group.addButton(tile)
            grid.addWidget(tile, i // 4, i % 4)
            self.tiles[pid] = tile
        grid.setColumnStretch(4, 1)
        lay.addLayout(grid)
        self.agent = _style.button(TEXT["agent"], variant="chip", checkable=True,
                                   tip=TEXT["agent_tip"],
                                   name="StyleSheetAgent", parent=inner,
                                   on_click=lambda: self.pick(None))
        self._group.addButton(self.agent)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.agent)
        row.addStretch(1)
        lay.addLayout(row)

        # 2. Colours
        lay.addWidget(self._section(TEXT["colours"]))
        self.palettes = PaletteRow(inner)
        self.palettes.paletteChanged.connect(self.pick_palette)
        lay.addWidget(self.palettes)

        # 3. Make it yours
        lay.addWidget(self._section(TEXT["yours"]))
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)
        self.text = QtWidgets.QLineEdit(inner)
        self.text.setObjectName("StyleText")
        self.text.setMaxLength(24)
        self.text.setAccessibleName(TEXT["text"])
        self.text.textChanged.connect(self._on_text)
        self.who = QtWidgets.QLineEdit(inner)
        self.who.setObjectName("StyleFor")
        self.who.setMaxLength(40)
        self.who.setAccessibleName(TEXT["for"])
        self.who.textChanged.connect(self._on_for)
        self.motif = QtWidgets.QComboBox(inner)
        self.motif.setObjectName("StyleMotif")
        self.motif.setAccessibleName(TEXT["motif"])
        for lab, _val in MOTIF_CHOICES:
            self.motif.addItem(lab)
        self.motif.activated.connect(self._on_motif)
        form.addRow(self._field(TEXT["text"]), self.text)
        form.addRow(self._field(TEXT["for"]), self.who)
        form.addRow(self._field(TEXT["motif"]), self.motif)
        lay.addLayout(form)
        self.font_line = QtWidgets.QLabel("", inner)
        self.font_line.setObjectName("StyleFontLine")
        self.font_line.setProperty("textRole", "warn")
        self.font_line.setWordWrap(True)
        self.font_line.hide()
        lay.addWidget(self.font_line)
        self.privacy = QtWidgets.QLabel(TEXT["privacy"], inner)
        self.privacy.setObjectName("StylePrivacy")
        self.privacy.setProperty("textRole", "caption")
        self.privacy.setWordWrap(True)
        lay.addWidget(self.privacy)

        # 4. Mood pictures
        lay.addWidget(self._section(TEXT["mood"]))
        self.mood = _MoodDrop(self, inner)
        self.mood.changed.connect(self._sync_action)
        lay.addWidget(self.mood)
        mh = QtWidgets.QLabel(TEXT["mood_help"], inner)
        mh.setProperty("textRole", "caption")
        mh.setWordWrap(True)
        lay.addWidget(mh)

        # 5. Or say it in words
        lay.addWidget(self._section(TEXT["words"]))
        wrow = QtWidgets.QHBoxLayout()
        self.words = QtWidgets.QLineEdit(inner)
        self.words.setObjectName("StyleWords")
        self.words.setPlaceholderText(TEXT["words_hint"])
        self.words.setAccessibleName(TEXT["words"])
        self.words.returnPressed.connect(self.find_words)
        self.find_btn = _style.button(TEXT["find"], variant="secondary", size="sm",
                                  name="StyleFind", parent=inner,
                                  on_click=self.find_words)
        wrow.addWidget(self.words, 1)
        wrow.addWidget(self.find_btn)
        lay.addLayout(wrow)
        self.words_line = QtWidgets.QLabel("", inner)
        self.words_line.setObjectName("StyleWordsLine")
        self.words_line.setProperty("textRole", "secondary")
        self.words_line.setWordWrap(True)
        self.words_line.hide()
        lay.addWidget(self.words_line)
        lay.addStretch(1)

        # 6. footer (outside the scroll area: it never scrolls away)
        self.make_taste = QtWidgets.QCheckBox(TEXT["make_taste"], self)
        self.make_taste.setObjectName("StyleMakeTaste")
        root.addWidget(self.make_taste)
        foot = QtWidgets.QHBoxLayout()
        self.busy_line = QtWidgets.QLabel(TEXT["busy"], self)
        self.busy_line.setObjectName("StyleBusyHint")
        self.busy_line.setProperty("textRole", "secondary")
        self.busy_line.hide()
        foot.addWidget(self.busy_line)
        foot.addStretch(1)
        self.cancel = _style.button(TEXT["cancel"], variant="secondary", name="StyleCancel",
                                    parent=self, on_click=self.reject)
        self.action = _style.button(ACTION_LABELS["same"][0], variant="primary",
                                    name="StyleAction", parent=self, on_click=self.accept)
        self.action.setDefault(True)
        foot.addWidget(self.cancel)
        foot.addWidget(self.action)
        root.addLayout(foot)

        self._sync_widgets()
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(self.BUSY_MS)
        self._timer.timeout.connect(self._sync_action)
        self._timer.start()
        # a closed sheet stops looking at the agent
        self.finished.connect(lambda _r: self._timer.stop())
        try:
            _style.fit_to_screen(self, 760, 680)
        except Exception as exc:                       # noqa: BLE001
            _log("sheet size: %r" % (exc,))

    # -- small builders
    def _section(self, text):
        lab = QtWidgets.QLabel(text)
        lab.setProperty("textRole", "section")
        return lab

    def _field(self, text):
        lab = QtWidgets.QLabel(text)
        lab.setProperty("textRole", "body")
        lab.setWordWrap(True)
        return lab

    def restyle(self):
        self.setStyleSheet(_qss())
        for t in self.tiles.values():
            t.update()

    # -- state
    def picked(self):
        """The style the sheet holds now (None: Agent's choice). Carries
        STAGED while new pictures wait in the scratch folder."""
        if self._d is None:
            return None
        d = copy.deepcopy(self._d)
        if self._staging and _has_staged_files(dict(d, **{STAGED: self._staging})):
            d[STAGED] = self._staging
        return d

    def has_build(self):
        return bool(self.ws) and os.path.isfile(os.path.join(self.ws, SCRIPT))

    def change(self):
        return classify_change(self._current, self.picked())

    def action_label(self):
        return ACTION_LABELS[self.change()][1 if self.has_build() else 0]

    def _sync_action(self):
        try:
            self.action.setText(self.action_label())
            self.action.setAccessibleName(self.action.text())
            busy = _is_busy(self.panel)
            self.action.setEnabled(not busy)
            self.busy_line.setVisible(busy)
        except RuntimeError:
            pass

    def _sync_widgets(self):
        """Put the held style into every control."""
        self._syncing = True
        try:
            d = self._d
            pid = (d or {}).get("preset")
            for p, tile in self.tiles.items():
                if d is not None and p == pid:
                    tile.set_style(d)
                    tile.setChecked(True)
            if d is None:
                self.agent.setChecked(True)
            elif pid not in self.tiles:
                self._group.setExclusive(False)
                for b in self._group.buttons():
                    b.setChecked(False)
                self._group.setExclusive(True)
            self.palettes.set_style(d)
            per = (d or {}).get("personal") or {}
            for w in (self.text, self.who, self.motif):
                w.setEnabled(d is not None)
            if self.text.text() != per.get("text", ""):
                self.text.setText(per.get("text", ""))
            if self.who.text() != per.get("for", ""):
                self.who.setText(per.get("for", ""))
            vals = [v for _l, v in MOTIF_CHOICES]
            m = per.get("motif") or ""
            self.motif.setCurrentIndex(vals.index(m) if m in vals else 0)
            self.mood.setEnabled(d is not None)
            self.mood.sync()
        finally:
            self._syncing = False
        self._check_font()
        self._sync_action()

    def _keep_personal(self, new):
        """`new` with the owner's text, motif, mood and note of the held
        style (they survive a change of look)."""
        old = self._d or {}
        for k in ("personal", "mood", "note"):
            if k in old:
                new[k] = copy.deepcopy(old[k])
        return new

    def pick(self, d):
        """Hold style `d` (None: Agent's choice)."""
        self._d = _S().normalize(d) if d is not None else None
        self._sync_widgets()

    def pick_preset(self, pid, palette=0):
        S = _S()
        new = S.from_preset(pid, palette)
        if new is None:
            return
        cur = self._d or {}
        if cur.get("preset") == pid:
            new = S.with_palette(new, cur.get("palette") or 0)
        new = self._keep_personal(new)
        new["set_by"] = "user"
        self.pick(new)

    def pick_palette(self, pal):
        if self._d is None:
            return
        S = _S()
        new = S.with_palette(self._d, dict(pal))
        new["set_by"] = self._d.get("set_by", "user")
        self._d = new
        self._sync_widgets()

    def _on_text(self, value):
        if self._syncing or self._d is None:
            return
        self._check_font(value)

    def _check_font(self, value=None):
        """Leave out the letters the style's lettering cannot draw (the
        kit's text would be blank there) and say so."""
        if self._d is None:
            self.font_line.hide()
            return
        value = self.text.text() if value is None else value
        kept, dropped = text_for_font(value, self._d.get("font"))
        missing = [c for c in dropped if not c.isspace()]
        if kept != value:
            self._syncing = True
            try:
                pos = self.text.cursorPosition()
                self.text.setText(kept)
                self.text.setCursorPosition(min(pos, len(kept)))
            finally:
                self._syncing = False
        if missing:
            self.font_line.setText(TEXT["font_line"] % " ".join(missing))
            self.font_line.show()
        elif value == kept:
            self.font_line.hide()
        self._d.setdefault("personal", {})["text"] = kept
        self._sync_action()

    def _on_for(self, value):
        if self._syncing or self._d is None:
            return
        self._d.setdefault("personal", {})["for"] = str(value)
        self._sync_action()

    def _on_motif(self, index):
        if self._d is None:
            return
        val = MOTIF_CHOICES[index][1]
        per = self._d.setdefault("personal", {})
        if val == "drawing":
            path, _f = QtWidgets.QFileDialog.getOpenFileName(
                self, TEXT["drawing_pick"], os.path.expanduser("~"), "PNG (*.png)")
            if not path or not self.set_drawing(path):
                self.motif.setCurrentIndex(0)
                per["motif"] = ""
                self._sync_action()
                return
        per["motif"] = val
        self._sync_action()

    def set_drawing(self, path):
        """Use the PNG at `path` as the motif ("My drawing")."""
        try:
            name = _S().DRAWING_FILE        # the one name the kit traces
            dst = os.path.join(self.staging(), name)
            img = QtGui.QImage(path)
            if img.isNull() or not img.save(dst, "PNG"):
                return False
        except OSError:
            return False
        per = self._d.setdefault("personal", {})
        per["drawing"] = name
        per["motif"] = "drawing"
        return True

    # -- mood pictures
    def staging(self):
        if self._staging is None or not os.path.isdir(self._staging):
            self._staging = tempfile.mkdtemp(prefix=STAGING_PREFIX)
        return self._staging

    def mood_names(self):
        return list((self._d or {}).get("mood") or ())

    def mood_path(self, name):
        for folder in (self._staging, self.ws):
            if folder:
                p = os.path.join(folder, name)
                if os.path.isfile(p):
                    return p
        return None

    def set_mood(self, names):
        if self._d is not None:
            self._d["mood"] = list(names)
        self._sync_action()

    def add_mood(self, path, problems=None):
        """Keep one more mood picture; its name, or None."""
        problems = problems if problems is not None else []
        if self._d is None:
            return None
        names = self.mood_names()
        free = [n for n in ("mood_%d.jpg" % i for i in range(1, MOOD_SLOTS + 1))
                if n not in names]
        if not free:
            return None
        base = os.path.basename(path)
        try:
            if os.path.getsize(path) > MOOD_MAX_BYTES:
                problems.append(TEXT["mood_big"] % base)
                return None
        except OSError:
            problems.append(TEXT["mood_bad"] % base)
            return None
        dst = os.path.join(self.staging(), free[0])
        if not save_picture(path, dst):
            problems.append(TEXT["mood_bad"] % base)
            return None
        self._d["mood"] = names + [free[0]]
        self._sync_action()
        return free[0]

    # -- words
    def find_words(self):
        found = _S().from_words(self.words.text())
        if found is None:
            self.words_line.setText(TEXT["no_words"])
            self.words_line.show()
            return None
        found = self._keep_personal(found)
        self.pick(found)
        self.words_line.setText(TEXT["found"] % _short_name(found))
        self.words_line.show()
        return found

    # -- the end
    def apply_taste(self):
        """"Make this my taste": the picked style becomes the taste
        default (Agent's choice turns the default off)."""
        if not self.make_taste.isChecked():
            return False
        S = _S()
        d = self.picked()
        t = S.load_taste()
        t = {"v": 1, "use_default": d is not None,
             "default": _clean(d), "recent": t.get("recent") or []}
        ok = S.save_taste(t)
        if ok and d is not None:
            S.remember(_clean(d))
        return ok

    def accept(self):
        if _is_busy(self.panel):
            self._sync_action()
            return
        super().accept()

    def reject(self):
        """Cancel: the new pictures are not kept."""
        if self._staging:
            shutil.rmtree(self._staging, ignore_errors=True)
            self._staging = None
        super().reject()


_OPEN = []


def open_sheet(parent, current, on_done, panel=None, ws=None):
    """INT-C3: show the StyleSheetDialog (window-modal, returns at once).
    On the action button: on_done(new_style_or_None, how) with how =
    classify_change(current, new); Cancel calls nothing. `panel` and `ws`
    (optional) tell the sheet whether the chat has a build and when the
    agent is busy. Returns the dialog."""
    dlg = StyleSheetDialog(parent, current, panel=panel, ws=ws)
    if parent is None:
        _OPEN.append(dlg)

    def accepted():
        d = dlg.picked()
        how = classify_change(dlg._current, d)
        try:
            dlg.apply_taste()
        except Exception as exc:                       # noqa: BLE001
            _log("taste: %r" % (exc,))
        try:
            on_done(d, how)
        except Exception as exc:                       # noqa: BLE001
            _log("sheet done: %r" % (exc,))

    def finished(_r):
        if dlg in _OPEN:
            _OPEN.remove(dlg)
        # a parented sheet would otherwise live (hidden) as long as its
        # window: one more dead dialog per Change... click
        dlg.deleteLater()
    dlg.accepted.connect(accepted)
    dlg.finished.connect(finished)
    dlg.open()
    return dlg


# ---------------------------------------------------------------- taste
class TastePicker(QtWidgets.QWidget):
    """INT-C3: the per-user taste (8 looks, Agent's choice and "Use this for
    new projects"). changed(style dict or None) on a pick. commit() writes
    the taste file; autocommit=True commits each change (Settings)."""
    changed = QtCore.Signal(object)
    COLUMNS = 3

    def __init__(self, parent=None, autocommit=False):
        super().__init__(parent)
        S = _S()
        self.setObjectName("StyleTastePicker")
        self.autocommit = bool(autocommit)
        t = S.load_taste()
        default = S.normalize(t.get("default")) if t.get("default") else None
        if default is not None and default.get("fallback"):
            default = None
        self._picked = default
        self._touched = default is not None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)
        self.tiles = {}
        for i, pid in enumerate(S.PRESET_IDS):
            tile = PresetTile(pid, self)
            if default is not None and default.get("preset") == pid:
                tile.set_style(default)
                tile.setChecked(True)
            tile.clicked.connect(lambda _c=False, p=pid: self.pick_preset(p))
            self._group.addButton(tile)
            grid.addWidget(tile, i // self.COLUMNS, i % self.COLUMNS)
            self.tiles[pid] = tile
        grid.setColumnStretch(self.COLUMNS, 1)
        lay.addLayout(grid)
        self.agent = _style.button(TEXT["agent"], variant="chip", checkable=True,
                                   tip=TEXT["agent_tip"],
                                   name="StyleTasteAgent", parent=self,
                                   on_click=lambda: self.pick(None))
        self._group.addButton(self.agent)
        if default is None:
            self.agent.setChecked(True)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.agent)
        row.addStretch(1)
        lay.addLayout(row)
        self.use = QtWidgets.QCheckBox(TEXT["use_new"], self)
        self.use.setObjectName("StyleTasteUse")
        self.use.setChecked(bool(t.get("use_default")) and default is not None)
        self.use.toggled.connect(self._on_use)
        lay.addWidget(self.use)

    def restyle(self):
        for t in self.tiles.values():
            t.update()
        _style.restyle_button(self.agent)

    def picked(self):
        return copy.deepcopy(self._picked)

    def pick_preset(self, pid):
        S = _S()
        d = S.from_preset(pid)
        if self._picked is not None and self._picked.get("preset") == pid:
            d = self._picked
        self.pick(d)

    def pick(self, d):
        """Hold style `d` (None: Agent's choice), emit changed, commit when
        autocommit."""
        self._picked = _S().normalize(d) if d is not None else None
        if self._picked is None:
            self.agent.setChecked(True)
        else:
            tile = self.tiles.get(self._picked.get("preset"))
            if tile is not None:
                tile.set_style(self._picked)
                tile.setChecked(True)
            if not self._touched:
                self._touched = True
                self.use.blockSignals(True)
                self.use.setChecked(True)
                self.use.blockSignals(False)
        self.changed.emit(self.picked())
        if self.autocommit:
            self.commit()

    def _on_use(self, _on):
        self._touched = True
        if self.autocommit:
            self.commit()

    def commit(self):
        """Write the taste file (save_taste + remember). True on success."""
        try:
            S = _S()
            t = S.load_taste()
            d = self._picked
            t["default"] = d
            t["use_default"] = bool(d is not None and self.use.isChecked())
            ok = bool(S.save_taste(t))
            if ok and d is not None:
                S.remember(d)
            if ok:
                _taste_changed()
            return ok
        except Exception as exc:                       # noqa: BLE001
            _log("taste commit: %r" % (exc,))
            return False


# ---------------------------------------------------------- registrations
def _chips_factory(container):
    return StyleChips(container, home=getattr(container, "home", None))


def _bar_factory(container):
    panel = getattr(container, "panel", None)
    if panel is None:
        return None
    bar = StyleBar(panel, container)
    bar.start_watch()
    return bar


class _TasteRow(QtWidgets.QWidget):
    """Settings' row: the TastePicker (autocommit) and the caption."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StyleTasteRow")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.picker = TastePicker(self, autocommit=True)
        lay.addWidget(self.picker)
        cap = QtWidgets.QLabel(TEXT["caption"], self)
        cap.setObjectName("StyleTasteCaption")
        cap.setProperty("textRole", "caption")
        lay.addWidget(cap)

    def restyle(self):
        self.picker.restyle()


def _taste_factory(container):
    return _TasteRow(container)


def _lookgate_factory(container):
    """STYLE-5's "Look check" row (look_gate.settings_row), imported only
    now; None when that module or function is not there."""
    try:
        mod = importlib.import_module((__package__ or "acadagent") + ".look_gate")
        row = mod.settings_row
    except (ImportError, AttributeError):
        return None
    return row(container)


def _palette_target():
    try:
        from . import shell
        panel = shell.chat_panel()
    except Exception:                                  # noqa: BLE001
        return None, None
    st = _chat_state(panel)
    return (panel, st) if st is not None else (None, None)


def _open_from_palette(source=None):
    panel, st = _palette_target()
    if st is None:
        return None
    # the chat's window, not the palette: the palette closes after the
    # pick, and a sheet parented to it would go with it
    if isinstance(panel, QtWidgets.QWidget):
        parent = panel.window()
    else:
        parent = source if isinstance(source, QtWidgets.QWidget) else None

    def done(d, how):
        set_style(panel, d, how)
    return open_sheet(parent, _S().load(st.ws), done, panel=panel, ws=st.ws)


def _register():
    ui_slots.register("home.style", "style", _chips_factory)
    ui_slots.register("composer.style", "style", _bar_factory)
    ui_slots.register("settings.style", "taste", _taste_factory)
    ui_slots.register("settings.agent", "lookgate", _lookgate_factory)
    ui_slots.register_action("palette", "style", TEXT["palette_action"],
                             _open_from_palette,
                             when=lambda: _palette_target()[1] is not None)


_register()
