"""ui_slots - the one place other parts of the app add UI to the shared
surfaces (R1543, SPEC-ui F.4 = INTEGRATION INT-C1).

Home, the chat composer, the Settings dialog, the engine notices, the gear
menu and the command palette each reserve a named slot. Another module
registers a widget factory or an action for a slot; the surface calls
fill() (widgets) or actions() (actions) when it is built. Nobody else edits
those surfaces to add a row.

    WIDGET_SLOTS  factory(container) -> QWidget | None
    ACTION_SLOTS  (label, callback(source)), label a str or a callable

Rules (INT-C1):
- Providers (PROVIDERS) are imported once, by the first fill() or
  actions(). A provider import registers and does nothing else: no thread,
  no timer, no network, no file write.
- On Qt's offscreen platform (the tests) providers are NOT imported unless
  ATECH_UI_PROVIDERS=1, so every surface looks exactly as its owner draws it
  with no registrations. Registering directly still works.
  ATECH_UI_PROVIDERS=0 turns the import off everywhere.
- A container may carry container.panel (composer.style), container.home
  (home.*) or container.dialog (settings.*); factories may read them.
- A container is visible while at least one of its slot widgets is visible
  to it. A slot widget that hides or shows itself updates its container.
- A factory, label, `when` or provider that raises is logged and skipped;
  fill() and actions() never raise.
"""
import importlib
import os
import weakref

from PySide6 import QtCore, QtWidgets

WIDGET_SLOTS = ("home.style", "home.setup", "composer.style",
                "settings.setup", "settings.agent", "settings.style",
                "settings.updates")
ACTION_SLOTS = ("notice.engine_install", "notice.signin", "menu.settings",
                "palette")
PROVIDERS = ("acadagent.style_ui", "acadagent.setup_chips")   # not setup_ui, not updates

#: slot -> {key: (order, factory)}
_WIDGETS = {s: {} for s in WIDGET_SLOTS}
#: slot -> {key: (order, label, callback, when)}
_ACTIONS = {s: {} for s in ACTION_SLOTS}
#: slot -> [weak reference to a container fill() filled]
_CONTAINERS = {s: [] for s in WIDGET_SLOTS}
#: provider module names already tried (imported or failed)
_TRIED = set()
#: the attribute fill() keeps its own widgets in, on the container
_MINE = "_ui_slot_widgets"
#: how fill() places a widget in a home.* container (R1590)
HOME_ALIGN = QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent ui_slots] %s\n" % msg)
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


# ------------------------------------------------------------ registration
def register(slot, key, factory, order=100):
    """factory(container: QWidget) -> QWidget | None. Same (slot, key)
    again replaces. Unknown slot: ValueError."""
    if slot not in _WIDGETS:
        raise ValueError("unknown widget slot %r (one of %s)"
                         % (slot, ", ".join(WIDGET_SLOTS)))
    if not callable(factory):
        raise ValueError("factory for %s/%s is not callable" % (slot, key))
    _WIDGETS[slot][key] = (order, factory)


def register_action(slot, key, label, callback, order=100, when=None):
    """An action for an ACTION_SLOTS slot.
    label: str, or a callable() -> str (resolved each time actions() runs).
    callback(source): source is the Notice for notice.*, the menu's parent
    window for menu.settings, the palette dialog for palette (or None).
    when: callable() -> bool; False hides the action. Unknown slot:
    ValueError."""
    if slot not in _ACTIONS:
        raise ValueError("unknown action slot %r (one of %s)"
                         % (slot, ", ".join(ACTION_SLOTS)))
    if not callable(callback):
        raise ValueError("callback for %s/%s is not callable" % (slot, key))
    _ACTIONS[slot][key] = (order, label, callback, when)


def unregister(slot, key):
    """Forget (slot, key); unknown names are ignored."""
    _WIDGETS.get(slot, {}).pop(key, None)
    _ACTIONS.get(slot, {}).pop(key, None)


# --------------------------------------------------------------- providers
def providers_enabled():
    """Import the providers? Not on the offscreen platform (the tests)
    unless ATECH_UI_PROVIDERS=1; never with ATECH_UI_PROVIDERS=0."""
    flag = os.environ.get("ATECH_UI_PROVIDERS", "").strip()
    if flag == "1":
        return True
    if flag == "0":
        return False
    return not os.environ.get("QT_QPA_PLATFORM", "").startswith("offscreen")


def _import_providers():
    if not providers_enabled():
        return
    for name in PROVIDERS:
        if name in _TRIED:
            continue
        _TRIED.add(name)
        try:
            importlib.import_module(name)
        except ImportError as exc:
            # Not shipped (yet): fine. A provider that is there but cannot
            # import one of ITS modules is a bug worth a log line.
            if getattr(exc, "name", None) not in (name, name.rsplit(".", 1)[-1]):
                _log("provider %s: %r" % (name, exc))
        except Exception as exc:                       # noqa: BLE001
            _log("provider %s failed at import: %r" % (name, exc))


# ------------------------------------------------------------------ widgets
class _Watch(QtCore.QObject):
    """Re-applies the visibility rule when a slot widget shows or hides
    itself (ShowToParent / HideToParent: sent even while the window is
    not on screen, and not when only an ancestor hides)."""

    def __init__(self, container):
        super().__init__(container)
        self._c = weakref.ref(container)

    def eventFilter(self, obj, ev):                    # noqa: N802
        if ev.type() in (QtCore.QEvent.ShowToParent, QtCore.QEvent.HideToParent):
            c = self._c()
            if _alive(c):
                _apply_visibility(c)
        return False


def _apply_visibility(container):
    """Visible when at least one slot widget is visible to the container."""
    mine = [w for w in getattr(container, _MINE, ()) if _alive(w)]
    want = any(w.isVisibleTo(container) for w in mine)
    if container.isHidden() == want:
        container.setVisible(want)
    return want


def _remember(slot, container):
    refs = _CONTAINERS[slot]
    refs[:] = [r for r in refs if _alive(r())]
    if not any(r() is container for r in refs):
        refs.append(weakref.ref(container))


def _clear(container, layout):
    for w in getattr(container, _MINE, ()):
        if not _alive(w):
            continue
        try:
            layout.removeWidget(w)
            w.hide()
            w.setParent(None)
            w.deleteLater()
        except Exception as exc:                       # noqa: BLE001
            _log("could not remove a slot widget: %r" % (exc,))
    setattr(container, _MINE, [])


def fill(slot, container):
    """Import PROVIDERS once (ImportError ignored, other errors logged),
    remove the widgets this function put in `container` before, call each
    factory in (order, key) order with `container` as parent, add the
    results to container.layout() (one is created if missing), install an
    event filter on each result, and set the container's visibility by the
    rule above. Remembers the container (weakly) for refresh(). Returns
    the widgets. Never raises."""
    try:
        if slot not in _WIDGETS:
            _log("fill: unknown slot %r" % (slot,))
            return []
        if not _alive(container):
            return []
        _import_providers()
        layout = container.layout()
        if layout is None:
            layout = QtWidgets.QVBoxLayout(container)
            layout.setContentsMargins(0, 0, 0, 0)
        _clear(container, layout)
        watch = getattr(container, "_ui_slot_watch", None)
        if watch is None or not _alive(watch):
            watch = _Watch(container)
            container._ui_slot_watch = watch
        made = []
        entries = sorted(_WIDGETS[slot].items(), key=lambda kv: (kv[1][0], str(kv[0])))
        for key, (_order, factory) in entries:
            try:
                w = factory(container)
            except Exception as exc:                   # noqa: BLE001
                _log("%s/%s factory failed: %r" % (slot, key, exc))
                continue
            if w is None:
                continue
            if not isinstance(w, QtWidgets.QWidget):
                _log("%s/%s factory returned %r, not a QWidget"
                     % (slot, key, type(w).__name__))
                continue
            if slot.startswith("home.") and \
                    isinstance(w, QtWidgets.QAbstractButton):
                # R1590: on Home a bare button keeps its own width at the
                # left instead of filling the row. A row of chips (a
                # wrapping container) still gets the whole width: aligned,
                # it would shrink to one chip's width (MEASURED).
                layout.addWidget(w, 0, HOME_ALIGN)
            else:
                layout.addWidget(w)
            w.installEventFilter(watch)
            made.append(w)
        setattr(container, _MINE, made)
        _apply_visibility(container)
        _remember(slot, container)
        return made
    except Exception as exc:                           # noqa: BLE001
        _log("fill %s: %r" % (slot, exc))
        return []


def containers(slot):
    """The live containers fill() filled for `slot`."""
    refs = _CONTAINERS.get(slot, [])
    refs[:] = [r for r in refs if _alive(r())]
    return [r() for r in refs]


def refresh(slot):
    """fill() again every live container of `slot`."""
    for c in containers(slot):
        fill(slot, c)


def widgets(slot=None):
    """The live slot widgets fill() made (of one slot, or of all)."""
    out = []
    for s in ([slot] if slot else WIDGET_SLOTS):
        for c in containers(s):
            out += [w for w in getattr(c, _MINE, ()) if _alive(w)]
    return out


def restyle():
    """Call restyle() on every slot widget that has one."""
    for w in widgets():
        fn = getattr(w, "restyle", None)
        if callable(fn):
            try:
                fn()
            except Exception as exc:                   # noqa: BLE001
                _log("restyle %s: %r" % (type(w).__name__, exc))


# ------------------------------------------------------------------ actions
def actions(slot):
    """[(label, callback)] in (order, key) order: labels resolved, `when`
    honoured (a `when` or label that raises hides that action and is
    logged). The caller calls callback(source)."""
    if slot not in _ACTIONS:
        _log("actions: unknown slot %r" % (slot,))
        return []
    try:
        _import_providers()
    except Exception as exc:                           # noqa: BLE001
        _log("providers: %r" % (exc,))
    out = []
    entries = sorted(_ACTIONS[slot].items(), key=lambda kv: (kv[1][0], str(kv[0])))
    for key, (_order, label, callback, when) in entries:
        try:
            if when is not None and not when():
                continue
            text = label() if callable(label) else label
            if not isinstance(text, str) or not text:
                _log("%s/%s: label %r is not a text" % (slot, key, text))
                continue
        except Exception as exc:                       # noqa: BLE001
            _log("%s/%s hidden: %r" % (slot, key, exc))
            continue
        out.append((text, callback))
    return out
