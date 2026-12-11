"""ui_screen - windows that fit the screen, and the application palette.

R1540-R1541 (SPEC-ui B.4, C.3; contracts INT-C2 / C3). style.py re-exports
the four public functions (fit_to_screen, atech_theme_active, apply_palette,
restore_palette), so callers write style.fit_to_screen(...) and never import
this module themselves.

fit_to_screen: every window this addon opens was sized for a large screen
(the Make it window asked for 940 x 860, the Electrical suite 1180 x 800).
On a 1280 x 720 laptop they ran off the bottom. This clamps the asked size
to the screen the window is on.

apply_palette: FreeCAD's Atech style sheets colour the widgets they name.
Text drawn without a sheet rule (form labels, check boxes, message boxes,
rich-text links) takes Qt's palette, which stayed light: black text on the
dark theme's near-black background (hex 111111), MEASURED 1.11:1. The
palette set here follows the token table of the mode, so that text is
readable in both themes. It is
only set while FreeCAD paints an Atech theme (atech_theme_active); a user on
FreeCAD Classic or a theme of their own keeps the palette they had.
"""
from PySide6 import QtCore, QtGui, QtWidgets

#: The palette before the first apply_palette() of this process, and the
#: one apply_palette() set last (restore_palette puts the first one back
#: only while the second is still the application's palette).
_SAVED = {"palette": None, "applied": None}


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent ui_screen] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


# ------------------------------------------------------------ fit to screen
def _available(w):
    """The available geometry of the screen `w` is on (else the primary
    screen), or None when there is no screen."""
    scr = None
    try:
        scr = w.screen()
    except Exception:                                  # noqa: BLE001
        scr = None
    if scr is None:
        try:
            scr = QtGui.QGuiApplication.primaryScreen()
        except Exception:                              # noqa: BLE001
            scr = None
    if scr is None:
        return None
    try:
        return scr.availableGeometry()
    except Exception:                                  # noqa: BLE001
        return None


def _current_size(w):
    """The size the window has now, or will get at its first show."""
    if w.isVisible() or w.testAttribute(QtCore.Qt.WA_Resized):
        return w.width(), w.height()
    hint = w.sizeHint().expandedTo(w.minimumSizeHint())
    if hint.isValid() and hint.width() > 0 and hint.height() > 0:
        return hint.width(), hint.height()
    return w.width(), w.height()


def fit_to_screen(w, width=None, height=None, margin=40, avail=None):
    """(INT-C2) Resize top-level `w` to (width, height) clamped to the
    available geometry of its screen (w.screen(), else the primary screen)
    minus `margin` on each side. width or height None: keep the widget's
    current size on that axis (w.width()/w.height(), or sizeHint() before
    the first show) and only clamp it. Also caps w.setMaximumSize to that
    box when the minimum size hint is larger (the content must scroll).
    `avail`: a QRect to use instead (tests). Returns the (w, h) applied.
    Never raises: without a screen it applies the asked size unchanged."""
    try:
        cur_w, cur_h = _current_size(w)
        want_w = int(width) if width is not None else cur_w
        want_h = int(height) if height is not None else cur_h
        box = avail if avail is not None else _available(w)
        if box is None or box.width() <= 0 or box.height() <= 0:
            w.resize(max(1, want_w), max(1, want_h))
            return w.width(), w.height()
        m = max(0, int(margin or 0))
        max_w = max(1, box.width() - 2 * m)
        max_h = max(1, box.height() - 2 * m)
        mins = w.minimumSizeHint()
        if mins.width() > max_w or mins.height() > max_h:
            # The content cannot shrink to the screen: cap the window so
            # it never grows past it; the content has to scroll.
            w.setMaximumSize(max_w, max_h)
            _log("%s: content needs %dx%d, the screen leaves %dx%d"
                 % (w.objectName() or type(w).__name__, mins.width(),
                    mins.height(), max_w, max_h))
        w.resize(max(1, min(want_w, max_w)), max(1, min(want_h, max_h)))
        return w.width(), w.height()
    except Exception as exc:                           # noqa: BLE001
        _log("fit_to_screen: %r" % (exc,))
        try:
            return w.width(), w.height()
        except Exception:                              # noqa: BLE001
            return 0, 0


# ------------------------------------------------------------------ palette
def atech_theme_active():
    """True when FreeCAD paints an Atech theme: the MainWindow StyleSheet
    starts with "Atech" (AtechLight.qss / AtechDark.qss), or the Theme name
    is one of FC_THEMES["light"] + FC_THEMES["dark"] (case-insensitive).
    False for Classic, a custom theme or no FreeCAD (tests patch
    style._theme_name)."""
    from . import style
    try:
        theme, sheet = style._theme_name()
    except Exception:                                  # noqa: BLE001
        return False
    theme = (theme or "").strip().lower()
    sheet = (sheet or "").strip().lower()
    if sheet.startswith("atech"):
        return True
    names = {n.lower() for n in style.FC_THEMES["light"] + style.FC_THEMES["dark"]}
    return bool(theme) and theme in names


#: (palette role, token) for every colour group, then the Disabled group.
ROLES = (
    ("Window", "base"),
    ("WindowText", "text"),
    ("Base", "input_bg"),
    ("AlternateBase", "sunken"),
    ("Text", "text"),
    ("Button", "panel"),
    ("ButtonText", "text"),
    ("ToolTipBase", "panel"),
    ("ToolTipText", "text"),
    ("PlaceholderText", "dim"),
    ("Highlight", "line_strong"),
    ("HighlightedText", "text"),
    ("Link", "accent"),
    ("LinkVisited", "accent"),
)
DISABLED_ROLES = (("WindowText", "dim"), ("Text", "dim"), ("ButtonText", "dim"))


def build_palette(m=None, base=None):
    """The QPalette of mode `m` (style.mode() when None), on top of `base`
    (the application's palette when None)."""
    from . import style
    t = style.tokens(m)
    if base is None:
        app = QtGui.QGuiApplication.instance()
        base = app.palette() if app is not None else QtGui.QPalette()
    pal = QtGui.QPalette(base)
    for role, key in ROLES:
        pal.setColor(getattr(QtGui.QPalette, role), QtGui.QColor(t[key]))
    for role, key in DISABLED_ROLES:
        pal.setColor(QtGui.QPalette.Disabled, getattr(QtGui.QPalette, role),
                     QtGui.QColor(t[key]))
    return pal


def apply_palette(m=None, app=None, force=False):
    """Set QApplication's palette from the tokens of mode `m` (see C.3).
    Unless force=True, does nothing and returns None when
    atech_theme_active() is False; if an Atech palette was set earlier in
    this process, it then puts back the palette saved before the first
    apply (restore_palette()). Returns the QPalette set, or None (no app,
    or not an Atech theme)."""
    try:
        app = app or QtWidgets.QApplication.instance()
        if app is None:
            return None
        if not force and not atech_theme_active():
            restore_palette(app)
            return None
        if _SAVED["palette"] is None:
            _SAVED["palette"] = QtGui.QPalette(app.palette())
        pal = build_palette(m, _SAVED["palette"])
        app.setPalette(pal)
        _SAVED["applied"] = QtGui.QPalette(app.palette())
        _watch(app)
        return pal
    except Exception as exc:                           # noqa: BLE001
        _log("apply_palette: %r" % (exc,))
        return None


#: The watch that puts our palette back after FreeCAD replaced it.
_KEEP = {"connected": False, "pending": False, "times": []}
#: At most this many put-backs within KEEP_WINDOW seconds (never a fight).
KEEP_MAX, KEEP_WINDOW = 5, 5.0


def _watch(app):
    """MEASURED in the app (FreeCAD 1.1.3, a grab_ui surface probe):
    FreeCAD sets an application palette of its own when it reloads its
    style sheet (at once) and after a theme switch (again a moment later).
    Its palette has Qt's pure blue links (2.03:1 on the dark panel),
    and the apply_palette() calls of apply_theme_choice and shell.restyle
    had already run. So, while an Atech theme is on, ours is put back right
    after such a change (_reassert)."""
    if _KEEP["connected"]:
        return
    sig = getattr(app, "paletteChanged", None)
    if sig is None:
        return
    try:
        sig.connect(_palette_changed)
        _KEEP["connected"] = True
    except Exception as exc:                           # noqa: BLE001
        _log("palette watch: %r" % (exc,))


def _palette_changed(*_args):
    if _KEEP["pending"] or _SAVED["applied"] is None:
        return
    _KEEP["pending"] = True
    QtCore.QTimer.singleShot(0, _reassert)


def _reassert():
    """Put our palette back when somebody replaced it while an Atech
    theme is on. Off an Atech theme it is left alone (apply_palette then
    restores or keeps the user's)."""
    import time
    _KEEP["pending"] = False
    try:
        app = QtWidgets.QApplication.instance()
        applied = _SAVED["applied"]
        if app is None or applied is None or app.palette() == applied:
            return
        if not atech_theme_active():
            return
        now = time.monotonic()
        recent = [t for t in _KEEP["times"] if now - t < KEEP_WINDOW]
        if len(recent) >= KEEP_MAX:
            _KEEP["times"] = recent
            _log("the application palette keeps being replaced; left as it is")
            return
        _KEEP["times"] = recent + [now]
        apply_palette(None, app)
    except Exception as exc:                           # noqa: BLE001
        _log("palette put back: %r" % (exc,))


def restore_palette(app=None):
    """Put back the application palette saved by the first apply_palette()
    call. No-op when nothing was saved. Returns True when it restored.

    When the application's palette is no longer the one apply_palette()
    set (FreeCAD or the user changed it since), it is left alone and the
    saved state is dropped: putting an old palette over a newer one would
    undo somebody else's change."""
    try:
        app = app or QtWidgets.QApplication.instance()
        saved, applied = _SAVED["palette"], _SAVED["applied"]
        if app is None or saved is None:
            return False
        _SAVED["palette"] = _SAVED["applied"] = None
        if applied is not None and app.palette() != applied:
            return False
        app.setPalette(saved)
        return True
    except Exception as exc:                           # noqa: BLE001
        _log("restore_palette: %r" % (exc,))
        return False
