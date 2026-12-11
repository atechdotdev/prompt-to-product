#!/usr/bin/env python3
"""grab_ui.py - screenshot every Prompt2Product surface, headless, Linux.

Runs the REAL app (the built AppImage tree's usr/bin/freecad, FreeCAD 1.1.3 +
the AcadAgent workbench) on Qt's *offscreen* platform with an ISOLATED
profile (HOME / FREECAD_USER_HOME in the output folder), so nothing touches
the user's display, profile or projects. Pixels come only from
QWidget.grab() of the app's own widgets.

    python3 grab_ui.py OUT_DIR [--sizes 1440x900,1280x720] [--themes light,dark]
                               [--only home,chat,...] [--addon built|worktree|PATH]
                               [--repo REPO] [--app SQUASHFS_ROOT] [--timeout 300]

  OUT_DIR        where the PNGs go: <surface>__<theme>_<W>x<H>.png, plus
                 manifest_<theme>_<W>x<H>.json (every grab: widget size,
                 sizeHint, whether it fits the screen, the text boxes in it,
                 errors) and the FreeCAD log / stdout per run.
  --repo         the checkout whose code is shot. Default: the repository
                 this file is in (two folders up).
  --app          the built tree (squashfs-root). Default: $ATECH_APP_TREE,
                 else <repo>/dist/build/squashfs-root. It is only READ.
  --addon        which AcadAgent code the app runs:
                   worktree (default)  the repo's addon/AcadAgent/acadagent +
                                       InitGui.py/Init.py, and brand/assets/
                                       Atech{Light,Dark}.qss, over the built
                                       tree (a symlink overlay in OUT_DIR/_app).
                                       Use this for "after" shots of changes.
                   built               the addon as built into the AppImage.
                   PATH                another AcadAgent folder.
  --only         comma list of surface groups (see GROUPS below).
                 "surfaces" runs every plug-in in surfaces/; "surfaces:NAME"
                 only surfaces/NAME.py.

Plug-ins (INT-C10): every surfaces/<area>.py exports
SURFACES = [(name, build_fn), ...]. build_fn(ctx) gets ctx.mw (the main
window), ctx.shell (the shell module), ctx.panel (the chat panel), ctx.doc
(the open document or None) and ctx.pump(ms), and returns a QWidget to grab
(a dialog, or a child) or None. Each is grabbed as
surface_<name>__<theme>_<W>x<H>.png; an error goes to the manifest's
"errors" and the run goes on. See surfaces/README.md.

The app is started with ATECH_UI_PROVIDERS=1, so the widgets other parts of
the app register through acadagent/ui_slots.py are drawn too.

Manifest numbers per run: "fonts" (the UI and mono family style.qss hands
out), "sidebar_head_height" (where the sidebar's page stack starts),
"viewbar_controls" (visible buttons and combo boxes in the view bar) and
"viewbar_ask_text" (the view bar's main action label). Each is null when
the app does not have the widget it is read from. ui_numbers.py turns the
manifests into the N1-N7 verdicts.

Known limits (MEASURED 2026-11-29):
  * the 3D view is a QOpenGLWidget; the offscreen platform has no OpenGL
    ("QOpenGLWidget is not supported on this platform"), so the 3D area is
    blank in every grab. docs/screenshots/*.png show it in context.
  * fonts: whatever fontconfig resolves for the family style.py asks for.
  * native menus/popups are grabbed as widgets (no drop shadows).

Example ("before" and "after" with the same script):
    python3 grab_ui.py OUT/before --repo "$PWD" --app "$APP"
    python3 grab_ui.py OUT/after --repo "$PWD" --app "$APP" --only home,chat,dialogs
"""
import json
import os
import sys
import time

INNER = os.environ.get("GRAB_UI_INNER") == "1"
try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:          # FreeCAD runs the macro without __file__
    HERE = os.environ.get("GRAB_UI_HERE", "")
#: The repository this file is in (tools/ui_shots/ -> two folders up).
DEFAULT_REPO = os.path.dirname(os.path.dirname(HERE)) if HERE else ""

GROUPS = ("home", "chat", "conversation", "modules", "dialogs", "guide",
          "settings", "menus", "electrical", "viewbar", "surfaces")
SURFACES_DIR = os.path.join(HERE, "surfaces") if HERE else ""


def load_surfaces(folder, only=None, errors=None):
    """[(area, name, build_fn)] from every folder/<area>.py (name order,
    files starting with "_" skipped), each exporting
    SURFACES = [(name, build_fn), ...]. `only`: a set of area names to
    keep (None: all). A plug-in that fails to import, or whose SURFACES is
    not a list of (name, callable) pairs, is skipped and recorded in
    `errors` (a list of {"step", "error", "tb"}); the others still load.
    Pure Python: no Qt is imported here."""
    import importlib.util
    import traceback
    errors = errors if errors is not None else []
    out = []
    try:
        files = sorted(f for f in os.listdir(folder)
                       if f.endswith(".py") and not f.startswith("_"))
    except OSError as exc:
        errors.append({"step": "surfaces", "error": repr(exc), "tb": ""})
        return out
    for f in files:
        area = f[:-3]
        if only and area not in only:
            continue
        try:
            spec = importlib.util.spec_from_file_location(
                "ui_shots_surface_%s" % area, os.path.join(folder, f))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            found = []
            for item in list(getattr(mod, "SURFACES")):
                name, build = item
                if not callable(build):
                    raise TypeError("surface %r: build_fn is not callable" % (name,))
                found.append((area, str(name), build))
        except Exception as exc:                       # noqa: BLE001
            errors.append({"step": "surfaces:%s" % area, "error": repr(exc),
                           "tb": traceback.format_exc()[-1500:]})
            continue
        out += found
    return out

FAKE_CLAUDE = """#!/bin/sh
# grab_ui.py stand-in: answers the mount-time probe so the chat shows its
# connected state. Never runs a turn.
case "$1" in
  --version) echo "2.1.300 (Claude Code)" ;;
  auth) echo '{"loggedIn": true, "authMethod": "claude.ai"}' ;;
  --help|-h) echo "Usage: claude [options] --print --output-format --model --permission-mode --resume --session-id --max-budget-usd --add-dir --append-system-prompt --allowedTools --disallowedTools --verbose --include-partial-messages --effort" ;;
  *) exit 1 ;;
esac
"""


# =========================================================== launcher side
def _overlay(app, repo, addon, dst):
    """A symlink copy of app/usr with AcadAgent (and the Atech style sheets)
    replaced by the source tree's. Only real dirs on the override paths; the
    freecad binary is COPIED so /proc/self/exe (FreeCAD's home detection)
    lands in the overlay."""
    import shutil
    usr = os.path.join(app, "usr")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    out = os.path.join(dst, "usr")
    os.makedirs(out)
    overrides = {
        "Mod/AcadAgent/acadagent": os.path.join(addon, "acadagent"),
        "Mod/AcadAgent/InitGui.py": os.path.join(addon, "InitGui.py"),
        "Mod/AcadAgent/Init.py": os.path.join(addon, "Init.py"),
    }
    for m in ("light", "dark"):
        name = "Atech%s.qss" % m.capitalize()
        src = os.path.join(repo, "brand", "assets", name)
        if os.path.isfile(src):
            overrides["share/Gui/Stylesheets/" + name] = src
    real_dirs = set()
    for rel in overrides:
        parts = rel.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            real_dirs.add("/".join(parts[:i]))

    def fill(rel):
        src_dir = os.path.join(usr, rel) if rel else usr
        for name in os.listdir(src_dir):
            r = (rel + "/" + name) if rel else name
            target = os.path.join(out, r)
            if r in overrides:
                os.symlink(overrides[r], target)
            elif r in real_dirs:
                os.makedirs(target, exist_ok=True)
                fill(r)
            elif r == "bin":
                os.makedirs(target, exist_ok=True)
                for b in os.listdir(os.path.join(usr, "bin")):
                    s = os.path.join(usr, "bin", b)
                    if b in ("freecad", "freecadcmd"):
                        shutil.copy2(s, os.path.join(target, b))
                    else:
                        os.symlink(s, os.path.join(target, b))
            else:
                os.symlink(os.path.join(src_dir, name), target)
    fill("")
    return dst


def launch(argv):
    import argparse
    import subprocess
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--sizes", default="1440x900,1280x720")
    ap.add_argument("--themes", default="light,dark")
    ap.add_argument("--only", default="")
    ap.add_argument("--repo", default=os.environ.get("GRAB_UI_REPO") or DEFAULT_REPO)
    ap.add_argument("--app", default=None)
    ap.add_argument("--addon", default="worktree")
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--profile-from", default=None,
                    help="start each run from a COPY of this folder's _profiles/<tag> "
                         "(a second launch: the theme is then applied at start-up, "
                         "not switched at run time)")
    ap.add_argument("--tag-suffix", default="")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    repo = os.path.abspath(a.repo)
    app = os.path.abspath(a.app or os.environ.get("ATECH_APP_TREE")
                          or os.path.join(repo, "dist", "build", "squashfs-root"))
    if a.addon == "built":
        root = app
    else:
        addon = (os.path.join(repo, "addon", "AcadAgent") if a.addon == "worktree"
                 else os.path.abspath(a.addon))
        root = _overlay(app, repo, addon, os.path.join(out, "_app"))
    usr = os.path.join(root, "usr")
    fake_bin = os.path.join(out, "_bin")
    os.makedirs(fake_bin, exist_ok=True)
    with open(os.path.join(fake_bin, "claude"), "w") as f:
        f.write(FAKE_CLAUDE)
    os.chmod(os.path.join(fake_bin, "claude"), 0o755)
    harness = os.path.join(repo, "addon", "AcadAgent", "tests", "gui")
    summary = []
    for size in a.sizes.split(","):
        w, h = [int(x) for x in size.lower().split("x")]
        for theme in a.themes.split(","):
            base_tag = "%s_%dx%d" % (theme, w, h)
            tag = base_tag + a.tag_suffix
            prof = os.path.join(out, "_profiles", tag)
            import shutil
            if os.path.isdir(prof):
                shutil.rmtree(prof)
            src_prof = (os.path.join(os.path.abspath(a.profile_from), "_profiles", base_tag)
                        if a.profile_from else None)
            if src_prof and os.path.isdir(src_prof):
                shutil.copytree(src_prof, prof, symlinks=True)
                for lock in ("temp",):
                    shutil.rmtree(os.path.join(prof, lock), ignore_errors=True)
            else:
                os.makedirs(prof)
            scr = os.path.join(out, "_screen_%dx%d.json" % (w, h))
            with open(scr, "w") as f:
                json.dump({"screens": [{"name": "S1", "x": 0, "y": 0, "width": w,
                                        "height": h, "logicalDpi": 96,
                                        "logicalBaseDpi": 96, "dpr": 1}]}, f)
            env = {
                "HOME": prof, "FREECAD_USER_HOME": prof,
                "PATH": fake_bin + ":/usr/bin:/bin",
                "LANG": "en_US.UTF-8", "TMPDIR": prof,
                "PREFIX": usr, "PYTHONHOME": usr,
                "PATH_TO_FREECAD_LIBDIR": os.path.join(usr, "lib"),
                "FONTCONFIG_FILE": "/etc/fonts/fonts.conf",
                "FONTCONFIG_PATH": "/etc/fonts",
                "QT_QPA_PLATFORM": "offscreen:configfile=" + scr,
                "PYTHONDONTWRITEBYTECODE": "1",
                "ATECH_GUI_OUT": out, "ATECH_GUI_HARNESS": harness,
                "ATECH_GUI_TIMEOUT": str(a.timeout - 20),
                "GRAB_UI_INNER": "1", "GRAB_UI_TAG": tag,
                "GRAB_UI_W": str(w), "GRAB_UI_H": str(h),
                "GRAB_UI_THEME": theme, "GRAB_UI_ONLY": a.only,
                "GRAB_UI_REPO": repo, "GRAB_UI_HERE": HERE,
                # INT-C1: draw the widgets other areas register in ui_slots
                "ATECH_UI_PROVIDERS": "1",
            }
            for k, v in os.environ.items():
                if k == "XDG_RUNTIME_DIR" or (k.startswith("GRAB_UI_") and k not in env):
                    env[k] = v
            log = os.path.join(out, "_log_%s.txt" % tag)
            t0 = time.time()
            man = os.path.join(out, "manifest_%s.json" % tag)
            if os.path.isfile(man):
                os.remove(man)
            with open(log, "w") as lf:
                # The app does not always exit after the scenario's quit
                # (MEASURED: FreeCAD stays up on offscreen), so the run ends
                # when the manifest exists, or at the timeout.
                p = subprocess.Popen(
                    [os.path.join(usr, "bin", "freecad"), "--log-file", os.path.join(out, "_fclog_%s.txt" % tag), os.path.abspath(__file__)],
                    env=env, stdout=lf, stderr=subprocess.STDOUT, cwd=prof,
                    start_new_session=True)
                rc = None
                while time.time() - t0 < a.timeout:
                    rc = p.poll()
                    if rc is not None:
                        break
                    if os.path.isfile(man):
                        time.sleep(4)
                        rc = p.poll()
                        break
                    time.sleep(1)
                if p.poll() is None:
                    import signal
                    try:
                        os.killpg(p.pid, signal.SIGTERM)
                        p.wait(5)
                    except Exception:                  # noqa: BLE001
                        os.killpg(p.pid, signal.SIGKILL)
                    rc = rc if rc is not None else ("done-killed" if os.path.isfile(man) else "timeout")
            n = len(json.load(open(man))["grabs"]) if os.path.isfile(man) else 0
            line = "%s rc=%s grabs=%d %.0fs log=%s" % (tag, rc, n, time.time() - t0, log)
            print(line, flush=True)
            summary.append(line)
    return 0


# ============================================================ in-app side
def inner():
    sys.path.insert(0, os.environ["ATECH_GUI_HARNESS"])
    from scenario_base import Scenario  # noqa: E402
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402
    import FreeCAD as App  # noqa: E402

    OUT = os.environ["ATECH_GUI_OUT"]
    TAG = os.environ["GRAB_UI_TAG"]
    W, H = int(os.environ["GRAB_UI_W"]), int(os.environ["GRAB_UI_H"])
    THEME = os.environ["GRAB_UI_THEME"]
    ONLY = [g for g in os.environ.get("GRAB_UI_ONLY", "").split(",") if g]
    SURF_ONLY = {g.split(":", 1)[1] for g in ONLY if g.startswith("surfaces:")}
    if SURF_ONLY:
        ONLY.append("surfaces")
    MAN = {"tag": TAG, "screen": [W, H], "grabs": [], "errors": [], "unexpected_modals": [],
           "fonts": None, "sidebar_head_height": None, "viewbar_controls": None,
           "viewbar_ask_text": None}
    KEEP = []

    # MEASURED 2026-11-29 (gdb): on the offscreen platform FreeCAD 1.1.3
    # self-deadlocks a few hundred ms after start-up. Its NotificationArea
    # shows a toast -> QWidget::raise() -> the offscreen plugin warns "does
    # not support raise()" -> FreeCAD's Qt message handler -> Console ->
    # NotificationArea::pushNotification -> the mutex it already holds.
    # Swallow the offscreen plugin's "does not support" warnings (others go
    # to _qtmsg_<tag>.txt).
    _qt_log = open(os.path.join(OUT, "_qtmsg_%s.txt" % TAG), "w")

    def _qt_handler(mode, ctx, msg):
        if "does not support" in msg:
            return
        try:
            _qt_log.write("%s %s\n" % (mode, msg))
            _qt_log.flush()
        except Exception:                              # noqa: BLE001
            pass
    QtCore.qInstallMessageHandler(_qt_handler)

    def want(group):
        return not ONLY or group in ONLY

    import faulthandler
    _fh = open(os.path.join(OUT, "_stack_%s.txt" % TAG), "w")
    faulthandler.enable(file=_fh, all_threads=True)
    faulthandler.dump_traceback_later(float(os.environ.get("GRAB_UI_STACK_AFTER", "75")),
                                      repeat=True, file=_fh)

    def main(s):
        app = s.app
        s.log("grab_ui main start")
        mw = s.mw
        s.wait_shell(90)
        from acadagent import shell, panel as P, style
        sh = shell
        if os.environ.get("GRAB_UI_NO_APP_FILTER") == "1":
            # experiment: take shell.py's application-wide ViewDropFilter off
            vd = sh._S.get("view_drops")
            if vd is not None:
                app.removeEventFilter(vd)
                s.log("removed app-wide ViewDropFilter")

        # --- no OpenGL offscreen: View3DInventor.saveImage() SEGFAULTs
        # (MEASURED: Make it -> product_view.picture -> saveImage). Stand in
        # with the shipped product picture of the open project, if any.
        from acadagent import product_view as _pv, capture as _cap
        repo = os.environ.get("GRAB_UI_REPO", "")
        stand_in = os.path.join(repo, "docs", "screenshots", "projects",
                                "bedside_lamp_product.png")

        def _picture(doc, path):
            import shutil
            if os.path.isfile(stand_in):
                shutil.copy(stand_in, path)
                return path
            return None
        _pv.picture = _picture

        def _no_gl(*_a, **_k):
            raise _cap.CaptureError("no OpenGL on the offscreen platform (grab_ui)")
        for _n in ("capture",):
            if hasattr(_cap, _n):
                setattr(_cap, _n, _no_gl)
        MAN["patched"] = ["product_view.picture -> stand-in PNG",
                          "capture.* saveImage paths -> CaptureError"]

        # --- unexpected modals: grab and dismiss (never block the run)
        ours = set()

        def sweep():
            if os.environ.get("GRAB_UI_DEBUG") == "1":
                tops = [(type(t).__name__, t.objectName(), t.windowTitle())
                        for t in QtWidgets.QApplication.topLevelWidgets() if t.isVisible()]
                s.log("sweep modal=%r popup=%r tops=%r" % (
                    QtWidgets.QApplication.activeModalWidget(),
                    QtWidgets.QApplication.activePopupWidget(), tops[:8]))
            # static calls: FreeCAD's instance() can come back as a
            # QGuiApplication wrapper (no widget methods)
            m = QtWidgets.QApplication.activeModalWidget()
            if m is not None and id(m) not in ours:
                n = len(MAN["unexpected_modals"])
                name = "zz_unexpected_modal_%d" % n
                path = shot(m, name)
                MAN["unexpected_modals"].append({"name": name, "path": path,
                                                 "title": m.windowTitle(),
                                                 "text": getattr(m, "text", lambda: "")()})
                m.close()
        sweeper = QtCore.QTimer(app)
        sweeper.timeout.connect(sweep)
        sweeper.start(400)

        def pump(ms=250):
            s.pump(ms)

        def shot(w, name, note=""):
            path = os.path.join(OUT, "%s__%s.png" % (name, TAG))
            rec = {"name": name, "file": os.path.basename(path), "note": note}
            try:
                pm = w.grab()
                rec["ok"] = bool(pm.save(path, "PNG"))
                rec["size"] = [w.width(), w.height()]
                rec["sizeHint"] = [w.sizeHint().width(), w.sizeHint().height()]
                rec["minimumSizeHint"] = [w.minimumSizeHint().width(),
                                          w.minimumSizeHint().height()]
                rec["fits_screen"] = w.width() <= W and w.height() <= H
                # N1 reads windows only: a whole-scroll-content grab
                # (home_view_fullpage) is taller than the screen on purpose.
                rec["window"] = bool(w.isWindow())
                rec["title"] = w.windowTitle() if w.isWindow() else ""
                rec["texts"] = text_boxes(w)
            except Exception as exc:                   # noqa: BLE001
                rec["ok"] = False
                rec["error"] = repr(exc)
            MAN["grabs"].append(rec)
            return path

        def text_boxes(root):
            """Every visible QLabel / QAbstractButton (check boxes and radio
            buttons included) with text in `root`'s window: class,
            objectName, text, the visible part of its box in root's
            coordinates [x, y, w, h], enabled, sizeHint width."""
            out = []
            seen = set()
            for cls in (QtWidgets.QLabel, QtWidgets.QAbstractButton):
                for c in root.findChildren(cls):
                    if id(c) in seen or not c.isVisible() or not root.isAncestorOf(c):
                        continue
                    seen.add(id(c))
                    try:
                        text = c.text()
                    except Exception:                  # noqa: BLE001
                        text = ""
                    if not isinstance(text, str) or not text.strip():
                        continue
                    vis = c.visibleRegion().boundingRect()
                    if vis.isEmpty():
                        continue
                    tl = c.mapTo(root, vis.topLeft())
                    # "box" is the VISIBLE part (a scroll area may cut
                    # it); "width"/"height" are the widget's own size
                    # (ui_numbers: N3 compares width with sizeHint_width,
                    # N2 skips a box mostly scrolled out of view).
                    out.append({"cls": type(c).__name__, "name": c.objectName(),
                                "text": text[:200],
                                "box": [tl.x(), tl.y(), vis.width(), vis.height()],
                                "width": c.width(), "height": c.height(),
                                "button": isinstance(c, QtWidgets.QAbstractButton),
                                "enabled": c.isEnabled(),
                                "sizeHint_width": c.sizeHint().width()})
                    shown = getattr(c, "shown_text", None)
                    if callable(shown):
                        # a widget that elides on purpose (the project
                        # picker) says what it draws
                        try:
                            out[-1]["shown_text"] = shown()[:200]
                        except Exception:              # noqa: BLE001
                            pass
            return out

        def chrome_numbers():
            """The manifest's sidebar and view bar numbers (null when the
            widget is not there)."""
            try:
                body = sh._S.get("body")
                stack = getattr(body, "stack", None)
                MAN["sidebar_head_height"] = stack.geometry().top() \
                    if stack is not None else None
            except Exception:                          # noqa: BLE001
                MAN["sidebar_head_height"] = None
            try:
                vbs = [v for v in s.find(object_name="ViewBar") if v.isVisible()]
                if vbs:
                    vb = vbs[0]
                    kinds = (QtWidgets.QAbstractButton, QtWidgets.QComboBox)
                    ctl = [c for c in vb.findChildren(QtWidgets.QWidget)
                           if isinstance(c, kinds) and c.isVisible()]
                    ids = {id(c) for c in ctl}

                    def inner_part(c):
                        p = c.parentWidget()
                        while p is not None and p is not vb:
                            if id(p) in ids:
                                return True
                            p = p.parentWidget()
                        return False
                    MAN["viewbar_controls"] = len([c for c in ctl if not inner_part(c)])
                    ask = getattr(vb, "btn_ask", None)
                    MAN["viewbar_ask_text"] = ask.text() if ask is not None else None
            except Exception:                          # noqa: BLE001
                pass

        def guard(name, fn):
            s.log("grab_ui step " + name)
            try:
                fn()
            except Exception as exc:                   # noqa: BLE001
                import traceback
                MAN["errors"].append({"step": name, "error": repr(exc),
                                      "tb": traceback.format_exc()[-1500:]})

        def dialog(name, make, sizes=None, after=None):
            """Show a non-modal dialog, grab it (and optional states), close."""
            d = make()
            if d is None:
                raise RuntimeError("%s: maker returned None" % name)
            ours.add(id(d))
            if not d.isVisible():
                d.show()
            s.log("shown " + name)
            pump(500)
            shot(d, name)
            s.log("grabbed " + name)
            if after:
                after(d)
            # MEASURED 2026-11-29: close() of the Make it window, then the
            # event loop, SEGFAULTs this FreeCAD (QLabel destructor ->
            # ChildRemoved -> a Python application event filter). hide() and
            # keeping a reference avoids the deletion; GRAB_UI_CLOSE=close
            # reproduces it.
            if os.environ.get("GRAB_UI_CLOSE") == "close":
                d.hide(); KEEP.append(d)
            else:
                d.hide()
                KEEP.append(d)
            pump(150)
            s.log("closed " + name)
            return d

        # --- window size and theme
        s.log("resize")
        mw.resize(W, H)
        pump(300)
        sh._set_theme(THEME)
        pump(800)
        from acadagent import onboarding
        for d in list(getattr(onboarding, "_OPEN", [])):
            try:
                MAN["first_run_guide_auto_shown"] = d.isVisible()
                shot(d, "guide_first_run_autoshown")
                d.hide(); KEEP.append(d)
            except RuntimeError:
                pass
        pump(200)
        MAN["fonts"] = {"ui": style.qss("{UI}", reset=False).strip(),
                        "mono": style.qss("{MONO}", reset=False).strip(),
                        "app_font": QtGui.QFontInfo(app.font()).family()}
        dock = sh._S["dock"]
        side = dock.widget()
        sidebar = side if isinstance(side, sh.Sidebar) else (
            side.findChild(sh.Sidebar) if side is not None else None)
        pan = P.get_panel() if hasattr(P, "get_panel") else None

        # ---------------------------------------------------------- HOME
        if want("home"):
            def home():
                sh.show_home(True)
                pump(800)
                hv = [w for w in s.find(object_name="HomeView") if w.isVisible()]
                # The sample projects land in the fresh profile's folder
                # during start-up and Home adds their cards when it next
                # looks: refresh now and let the layout settle, so no grab
                # catches the grid half moved (MEASURED: overlapping cards
                # in one light run).
                if hv and callable(getattr(hv[0], "refresh", None)):
                    hv[0].refresh()
                    pump(800)
                shot(mw, "home_window")
                if hv:
                    shot(hv[0], "home_view")
                    sa = hv[0].findChild(QtWidgets.QScrollArea)
                    if sa is not None and sa.widget() is not None:
                        inner_w = sa.widget()
                        shot(inner_w, "home_view_fullpage", "whole scroll content")
                        sb = sa.verticalScrollBar()
                        sb.setValue(sb.maximum() // 2)
                        pump(300)
                        shot(mw, "home_window_scrolled_mid")
                        sb.setValue(sb.maximum())
                        pump(300)
                        shot(mw, "home_window_scrolled_end")
                        sb.setValue(0)
                        pump(200)
            guard("home", home)

            def gallery():
                from acadagent import examples_gallery as eg
                dialog("examples_gallery", lambda: eg.ExamplesDialog(mw, on_start=lambda r: None))
            guard("examples_gallery", gallery)

        # ---------------------------------------------------------- CHAT (no doc)
        if want("chat"):
            def chat_empty():
                sh.show_home(False)
                pump(600)
                shot(mw, "chat_nodoc_window", "Home closed, no document")
                shot(dock, "chat_nodoc_sidebar")
            guard("chat_empty", chat_empty)

            def engine_missing():
                if pan is None:
                    raise RuntimeError("no panel")
                pan._on_claude_probe(False, "missing", "not found")
                pump(500)
                shot(dock, "chat_engine_missing_sidebar")
                shot(mw, "chat_engine_missing_window")
                pan._on_claude_probe(False, "auth", "signed out")
                pump(500)
                shot(dock, "chat_engine_signedout_sidebar")
                pan._on_claude_probe(True, "", "")
                pump(500)
            guard("engine_missing", engine_missing)

        # ---------------------------------------------------------- CONVERSATION
        doc = None
        projdir = os.path.join(os.environ["HOME"], "Documents", "Atech Projects")
        lamp = os.path.join(projdir, "Bedside lamp.FCStd")
        need_doc = any(want(g) for g in ("conversation", "modules", "dialogs",
                                         "electrical", "viewbar", "menus"))
        if need_doc and os.path.isfile(lamp):
            def open_lamp():
                sh.open_path(lamp)
                s.wait_until(lambda: App.ActiveDocument is not None, 60, "lamp doc")
                pump(3000)
            guard("open_lamp", open_lamp)
            doc = App.ActiveDocument
        MAN["doc"] = getattr(doc, "Label", None)
        if doc is not None:
            pump(300)
            guard("chrome_numbers", chrome_numbers)

        if want("conversation") and doc is not None:
            def convo():
                shot(mw, "conversation_window")
                shot(dock, "conversation_sidebar")
                if pan is not None:
                    sa = pan.findChild(QtWidgets.QScrollArea)
                    if sa is not None and sa.widget() is not None:
                        shot(sa.widget(), "conversation_transcript_full",
                             "whole transcript at sidebar width")
                        sb = sa.verticalScrollBar()
                        sb.setValue(0)
                        pump(200)
                        shot(dock, "conversation_sidebar_top")
                        sb.setValue(sb.maximum())
                        pump(200)
                    # A finished turn, drawn with the panel's own widgets:
                    # the user's message, the build card with lines in
                    # _build_lines' format (R1572 S11: the name cut to fit
                    # and the size; measured from the open doc), the
                    # agent's reply and the Make it offer.
                    pan.say("Make the globe a bit bigger and give the column "
                            "a fluted pattern", role="user")
                    pump(100)
                    card = pan._turn_card(False)
                    line_chars = getattr(P, "BUILD_LINE_CHARS", 36)
                    name_chars = getattr(P, "BUILD_NAME_CHARS", 18)
                    elide = getattr(P, "_elide", lambda t, k: t[:k])
                    n = 0
                    for o in doc.Objects:
                        shp = getattr(o, "Shape", None)
                        if shp is None or not hasattr(shp, "Volume") or shp.isNull():
                            continue
                        if not getattr(o, "Visibility", True) or o.TypeId.startswith("App::"):
                            continue
                        bb = shp.BoundBox
                        dims = "%g x %g x %g" % (round(bb.XLength, 1), round(bb.YLength, 1),
                                                 round(bb.ZLength, 1))
                        room = line_chars - (len(dims) + 5)
                        lab = elide(o.Label or "?", max(8, min(name_chars, room)))
                        if getattr(o, "AtechPorts", None):
                            card.append("%s  on port%s %s" % (
                                lab, "s" if len(o.AtechPorts) > 1 else "",
                                ", ".join(str(x) for x in sorted(o.AtechPorts))))
                        elif getattr(o, "AtechRole", None) == "board":
                            card.append("%s  Atech 14-port board" % lab)
                        else:
                            card.append("%s  %s mm" % (lab, dims))
                        n += 1
                        if n >= 8:
                            break
                    card.set_status("%d built" % n, "ok")
                    pump(100)
                    pan.say("Done. The globe is now 96 mm across (was 80 mm) and "
                            "the column has 12 flutes, 2 mm deep. The three lights "
                            "still sit 10 mm below the globe's equator, and every "
                            "check passed: all parts are one solid each and the "
                            "board fits the base with 0.4 mm clearance.")
                    pump(100)
                    try:
                        pan._offer_make_it(finished_levels=True)
                    except Exception as exc:           # noqa: BLE001
                        MAN["errors"].append({"step": "offer_make_it", "error": repr(exc)})
                    pump(600)
                    sb = sa.verticalScrollBar() if sa is not None else None
                    if sb is not None:
                        sb.setValue(sb.maximum())
                        pump(300)
                    shot(dock, "conversation_built_sidebar")
                    shot(mw, "conversation_built_window")
                    if sa is not None and sa.widget() is not None:
                        shot(sa.widget(), "conversation_built_transcript_full")
                    pan._build_card = None
                    # error notice as the real failure path posts it
                    pan.show_notice(
                        "The agent stopped before finishing",
                        "Something went wrong while the agent was working. Your "
                        "message is back in the box below; press Retry to send it again.",
                        actions=[("Retry", lambda: None)],
                        detail="Traceback (most recent call last):\n  ...\nRuntimeError: boom")
                    pump(500)
                    shot(dock, "conversation_error_notice_sidebar")
                    # a run in progress: a turn card
                    try:
                        card = pan._turn_card(False)
                        pump(300)
                        shot(dock, "conversation_turn_card_sidebar")
                        try:
                            card.set_status("failed", "fail")
                        except Exception:              # noqa: BLE001
                            pass
                    except Exception as exc:           # noqa: BLE001
                        MAN["errors"].append({"step": "turn_card", "error": repr(exc)})
                if sidebar is not None:
                    sidebar.set_parts_open(True)
                    pump(500)
                    shot(dock, "parts_panel_open_sidebar")
                    shot(mw, "parts_panel_open_window")
                    sidebar.set_parts_open(False)
                    pump(300)
            guard("conversation", convo)

        # ---------------------------------------------------------- MODULES
        if want("modules") and sidebar is not None:
            def modules():
                sidebar.show_page(sidebar.PAGE_MODULES)
                pump(2500)
                shot(mw, "modules_window")
                shot(dock, "modules_sidebar")
                mp = getattr(sidebar, "modules_page", None)
                if mp is not None:
                    sa = mp.findChild(QtWidgets.QScrollArea)
                    if sa is not None and sa.widget() is not None:
                        shot(sa.widget(), "modules_page_full")
                sidebar.show_page(sidebar.PAGE_CHAT)
                pump(400)
            guard("modules", modules)

        # ---------------------------------------------------------- VIEW BAR / TOP BAR
        if want("viewbar"):
            def bars():
                vb = s.find(object_name="ViewBar")
                if vb:
                    shot(vb[0], "viewbar")
                mb = mw.menuBar()
                if mb is not None:
                    shot(mb, "topbar_menubar")
                sb = mw.statusBar()
                if sb is not None:
                    shot(sb, "statusbar")
            guard("bars", bars)

        # ---------------------------------------------------------- MENUS
        if want("menus"):
            def menus():
                m = sh.settings_menu(mw)
                ours.add(id(m))
                m.popup(QtCore.QPoint(W - 300, 40))
                pump(400)
                shot(m, "menu_settings")
                m.close()
                from acadagent import navbar
                pick = mw.findChildren(navbar.ProjectPicker)
                if pick:
                    p = pick[0]
                    menu = p.menu() if hasattr(p, "menu") and callable(p.menu) else None
                    if menu is not None:
                        ours.add(id(menu))
                        try:
                            menu.aboutToShow.emit()
                        except Exception:              # noqa: BLE001
                            pass
                        menu.popup(p.mapToGlobal(QtCore.QPoint(0, p.height())))
                        pump(400)
                        shot(menu, "menu_project_picker")
                        menu.close()
                    shot(p, "project_picker_button")
                vbs = s.find(object_name="ViewBar")
                if vbs:
                    for b in vbs[0].findChildren(QtWidgets.QToolButton):
                        if b.menu() is not None and b.isVisible():
                            mm = b.menu()
                            ours.add(id(mm))
                            try:
                                mm.aboutToShow.emit()
                            except Exception:          # noqa: BLE001
                                pass
                            mm.popup(b.mapToGlobal(QtCore.QPoint(0, -10)))
                            pump(300)
                            shot(mm, "menu_viewbar_%s" % (b.objectName() or b.text() or "btn").replace(" ", "_")[:30])
                            mm.close()
            guard("menus", menus)

        # ---------------------------------------------------------- DIALOGS
        if want("dialogs"):
            from acadagent import export_tools
            makers = []

            def add(name, mk):
                makers.append((name, mk))
            add("dlg_make_it", lambda: __import__("acadagent.product_view", fromlist=["x"]).open_make_it(doc, mw))
            add("dlg_share_pack", lambda: __import__("acadagent.share", fromlist=["x"]).ShareDialog(mw))
            add("dlg_export", lambda: export_tools.ExportDialog(mw))
            add("dlg_bom", lambda: export_tools.BomDialog(mw))
            add("dlg_print_plates", lambda: __import__("acadagent.print_plates", fromlist=["x"]).PrintDialog(mw))
            add("dlg_fit_test", lambda: __import__("acadagent.fit_view", fromlist=["x"]).FitDialog(mw))
            add("dlg_order_print", lambda: __import__("acadagent.print_order", fromlist=["x"]).OrderDialog(mw))
            add("dlg_post", lambda: __import__("acadagent.post", fromlist=["x"]).PostDialog(mw))
            add("dlg_makerworld_publish", lambda: __import__("acadagent.makerworld", fromlist=["x"]).PublishDialog(mw, doc))
            add("dlg_appearance", lambda: sh.open_appearance(mw))
            add("dlg_shortcuts", lambda: sh.open_shortcut_sheet(mw))
            for name, mk in makers:
                guard(name, lambda name=name, mk=mk: dialog(name, mk))

        if want("settings"):
            def sett():
                from acadagent import settings as S
                def pages(d):
                    # R1542: every page of the new Settings (page 0 is the
                    # grab above, under its old name)
                    nav = getattr(d, "nav", None)
                    if nav is None or not hasattr(d, "select_page"):
                        return
                    for i in range(1, d.pages.count()):
                        if nav.item(i).isHidden():
                            continue
                        d.select_page(i)
                        pump(300)
                        shot(d, "dlg_settings_%s" % d.pages.widget(i).objectName())
                    d.select_page(0)
                dialog("dlg_agent_settings", lambda: S.SettingsDialog(mw), after=pages)
            guard("settings", sett)

        if want("guide"):
            def guide():
                from acadagent import onboarding as ob
                d = ob.open_guide(0, mw)
                ours.add(id(d))
                pump(500)
                for i, st in enumerate(ob.steps()):
                    d.go(i)
                    pump(400)
                    shot(d, "guide_step%d_%s" % (i, st["key"]))
                d.hide(); KEEP.append(d)
                pump(200)
            guard("guide", guide)

        if want("electrical") and doc is not None:
            def elec():
                from acadagent import electrical_suite as es
                w = es.open_suite(doc, "overview", mw)
                ours.add(id(w))
                pump(1500)
                for key, _words, _ico in es.PAGES:
                    w.show_page(key)
                    pump(1200)
                    shot(w, "electrical_%s" % key)
                w.hide(); KEEP.append(w)
                pump(200)
            guard("electrical", elec)

        if want("surfaces"):
            import types
            ctx = types.SimpleNamespace(mw=mw, shell=sh, panel=pan, doc=doc, pump=pump)
            for area, name, build in load_surfaces(SURFACES_DIR, SURF_ONLY or None,
                                                   MAN["errors"]):
                def one(area=area, name=name, build=build):
                    w = build(ctx)
                    if w is None:
                        MAN["grabs"].append({"name": "surface_" + name, "ok": False,
                                             "note": "%s: build_fn returned None" % area})
                        return
                    ours.add(id(w))
                    if not w.isVisible():
                        w.show()
                    pump(500)
                    shot(w, "surface_" + name, "surfaces/%s.py" % area)
                    w.hide()
                    KEEP.append(w)
                    pump(150)
                guard("surface_" + name, one)

        if MAN["sidebar_head_height"] is None and MAN["viewbar_controls"] is None:
            guard("chrome_numbers", chrome_numbers)
        sweeper.stop()
        MAN["t_total_s"] = round(time.time() - s.t0, 1)
        with open(os.path.join(OUT, "manifest_%s.json" % TAG), "w") as f:
            json.dump(MAN, f, indent=1)

    Scenario("grab_ui_" + TAG).run(main)


if INNER:
    inner()
elif __name__ == "__main__":
    sys.exit(launch(sys.argv[1:]))
