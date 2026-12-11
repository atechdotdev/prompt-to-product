"""Screenshot surfaces of the setup window, the Home setup chips and the
setup rows in Settings (SPEC-packaging 7.9, INT-C10).

Every page is built from fixed, made-up check results (run_checks=False),
so the pictures do not depend on what this computer has installed and no
check, installer or request runs. The "Your style" page is drawn only when
acadagent.style_ui (STYLE-4) is there.
"""

ENGINE_MISSING = "Claude Code is not installed, or the app cannot find it."


def _checks(**states):
    """Made-up checks: id=(state, detail, fix_command)."""
    from acadagent import claude_cli, setup_check as sc
    base = {
        "engine": ("PASS", "Claude Code 2.1.332, at ~/.local/bin/claude.", ""),
        "engine:claude": ("PASS", "Claude Code 2.1.332, at ~/.local/bin/claude.", ""),
        "engine:codex": ("MISSING", "Codex is not installed, or the app cannot find it.", ""),
        "engine:cursor": ("MISSING", "Cursor is not installed, or the app cannot find it.", ""),
        "signin": ("PASS", "Signed in (claude.ai).", ""),
        "freecadcmd": ("PASS", "FreeCAD's command-line program, at <image>/usr/bin/freecadcmd.", ""),
        "sandbox": ("PASS", "Bubblewrap works. Design scripts are isolated.", ""),
        "sdk": ("MISSING", "Not installed. You need it only for the board's firmware.",
                "uv tool install atech-sdk"),
        "serial": ("PASS", "You can use the board over USB.", ""),
        "desktop_entry": ("MISSING", "Prompt2Product is not in your applications menu yet.", ""),
    }
    base.update(states)
    out = []
    for cid, (state, detail, fix) in base.items():
        runnable = (cid in ("engine", "engine:claude") and state == "MISSING") or \
                   (cid == "signin" and state == "MISSING")
        url = claude_cli.INSTALL_URL if cid.startswith("engine") else ""
        out.append(sc._check(cid, state, detail, fix, url, runnable))
    return out


def _dialog(ctx, step, checks):
    from acadagent import setup_ui
    d = setup_ui.SetupDialog(step, ctx.mw, checks=checks, run_checks=False)
    d.go(step)
    return d


def engine_page(ctx):
    from acadagent import claude_cli
    return _dialog(ctx, "engine", _checks(**{
        "engine": ("MISSING", ENGINE_MISSING, claude_cli.INSTALL_COMMAND),
        "engine:claude": ("MISSING", ENGINE_MISSING, claude_cli.INSTALL_COMMAND),
        "signin": ("SKIPPED", "Install the AI engine first.", "")}))


def signin_page(ctx):
    return _dialog(ctx, "signin", _checks(signin=("MISSING", "Not signed in.",
                                                  "claude auth login")))


def sandbox_page(ctx):
    return _dialog(ctx, "sandbox", _checks(sandbox=(
        "MISSING", "Bubblewrap is not installed. A design script can still read your "
        "files by their full path.", "sudo apt install bubblewrap")))


def style_page(ctx):
    from acadagent import setup_ui
    if setup_ui.style_picker_class() is None:
        return None
    return _dialog(ctx, "style", _checks())


def updates_page(ctx):
    return _dialog(ctx, "updates", _checks())


def done_page(ctx):
    return _dialog(ctx, "done", _checks(signin=("MISSING", "Not signed in.",
                                                "claude auth login")))


def done_ready_page(ctx):
    return _dialog(ctx, "done", _checks())


def tools_page(ctx):
    return _dialog(ctx, "tools", _checks())


def _frame(ctx, child_fn, width=760):
    from PySide6 import QtWidgets
    from acadagent import style
    box = QtWidgets.QWidget(ctx.mw, _window_flag())
    box.setObjectName("SuShotFrame")
    box.setProperty("atech", "true")
    lay = QtWidgets.QVBoxLayout(box)
    lay.setContentsMargins(24, 24, 24, 24)
    box.setStyleSheet(style.qss("#SuShotFrame {{ background: {base}; }}", components=True))
    child = child_fn(box)
    lay.addWidget(child)
    lay.addStretch(1)
    box.resize(width, max(160, box.sizeHint().height()))
    return box


def _window_flag():
    from PySide6 import QtCore
    return QtCore.Qt.Window


def _chips(box, keys):
    from acadagent import setup_check as sc, setup_chips
    c = setup_chips.HomeChips(box)
    c._checks = [sc._check("engine", "MISSING", "x"), sc._check("signin", "SKIPPED", "x"),
                 sc._check("freecadcmd", "PASS", "x")]
    cfg = {}
    c._want_setup(cfg)
    c.menu_text.setText("Add Prompt2Product to your applications menu")
    c.update_text.setText("Version 0.2.0 is out")
    c.chips["update"].setToolTip("You have 0.1.3.")
    c._apply(keys)
    return c


def chips_setup_menu(ctx):
    return _frame(ctx, lambda box: _chips(box, ["setup", "menu"]))


def chips_update_ask(ctx):
    return _frame(ctx, lambda box: _chips(box, ["update", "ask"]))


def settings_setup_rows(ctx):
    from acadagent import settings, setup_chips

    def make(box):
        box.setStyleSheet(box.styleSheet() + settings._sheet())
        return setup_chips.settings_setup_rows(box)
    return _frame(ctx, make, 640)


def settings_updates_row(ctx):
    from acadagent import settings, setup_chips

    def make(box):
        box.setStyleSheet(box.styleSheet() + settings._sheet())
        return setup_chips.settings_updates_row(box)
    return _frame(ctx, make, 640)


SURFACES = [
    ("setup_engine", engine_page),
    ("setup_signin", signin_page),
    ("setup_sandbox", sandbox_page),
    ("setup_style", style_page),
    ("setup_updates", updates_page),
    ("setup_done", done_page),
    ("setup_done_ready", done_ready_page),
    ("setup_tools", tools_page),
    ("setup_chips_setup_menu", chips_setup_menu),
    ("setup_chips_update_ask", chips_update_ask),
    ("setup_settings_setup", settings_setup_rows),
    ("setup_settings_updates", settings_updates_row),
]
