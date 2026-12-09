"""Screenshot surfaces of the New project sheet (R1710).

    newproject_empty       opened from "New empty project": nothing typed
    newproject_product     a prompt, a working product, a look and colours
    newproject_cad         "Just the shape": no modules, the printer only,
                           scrolled to the end ("Before it builds")
    newproject_engine      the AI engine is not installed: the primary
                           button leads to the setup assistant
    newproject_size        "My own size", scrolled to it
    newproject_modules     "I'll pick them" with modules, scrolled to them

The engine state is given (no check runs) and the start does nothing, so
no project is made and nothing is sent. The look picked for the product
picture is put back afterwards; nothing is written into the profile.
"""

PROMPT = ("A desk buddy with a button that plays a short tune, and a light "
          "that glows red when the room gets too warm")


def _sheet(ctx, text="", engine="ready", **form):
    from acadagent import newproject_ui as N
    N.NewProjectSheet.RUN_CHECK = False
    d = N.NewProjectSheet(ctx.mw, text=text, form=None, engine=engine,
                          on_start=lambda _m, _f: None)
    if form:
        cur = d.value()
        cur.update(form)
        d.load(cur)
    return d


def _show_at(ctx, d, widget):
    """Scroll the body to `widget` once the harness has shown the sheet
    (a sheet shown here, before the harness knows it, reads as a dialog
    that opened on its own)."""
    from PySide6 import QtCore

    def scroll():
        try:
            d.body.ensureWidgetVisible(widget, 0, 24)
        except RuntimeError:
            pass
    QtCore.QTimer.singleShot(150, scroll)
    return d


def _with_look(fn):
    """Run fn with the Retro look (Walnut, text "LEO") held for the next
    project, then put back what was held."""
    from acadagent import style_ui
    old = style_ui.home_choice()
    s = style_ui._S()
    d = s.with_palette(s.from_preset("retro"), "Walnut")
    d["personal"]["text"] = "LEO"
    style_ui._HOME["choice"] = d
    try:
        return fn()
    finally:
        style_ui._HOME["choice"] = old


def empty(ctx):
    return _sheet(ctx)


def product(ctx):
    def build():
        d = _sheet(ctx, PROMPT)
        return _show_at(ctx, d, d.sections["look"])
    return _with_look(build)


def cad(ctx):
    d = _sheet(ctx, "A phone stand with a cable slot, angled for video calls",
               mode="cad", printer="a1mini")
    return _show_at(ctx, d, d.sections["before"])


def engine(ctx):
    return _sheet(ctx, PROMPT, engine="missing")


def size(ctx):
    d = _sheet(ctx, PROMPT, size={"kind": "custom", "mm": [150, 0, 80]})
    return _show_at(ctx, d, d.custom_box)


def modules(ctx):
    d = _sheet(ctx, PROMPT, modules=[{"module": "button", "count": 2},
                                     {"module": "light", "count": 1},
                                     {"module": "speaker", "count": 1},
                                     {"module": "temp_humidity", "count": 1}],
               printer="p1s", material="PETG")
    return _show_at(ctx, d, d.mod_grid)


SURFACES = [
    ("newproject_empty", empty),
    ("newproject_product", product),
    ("newproject_cad", cad),
    ("newproject_engine", engine),
    ("newproject_size", size),
    ("newproject_modules", modules),
]
