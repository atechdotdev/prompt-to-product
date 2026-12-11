"""The Linux applications-menu entry, written by the app itself (R1465).

A user who downloads the AppImage and runs it straight from Downloads has
no menu entry, no icon and no `prompt2product` command. install.sh's Linux
branch writes those; this module writes the very same files, byte for
byte, so a menu entry made here and one made by install.sh are the same
(tests/test_integrate_r1465.py runs both and compares them).

Where install.sh copies the AppImage, `integrate` can also move it (one
rename on the same disk: instant, and the 900 MB are not stored twice).
The running image keeps working after a move: its FUSE mount holds the
open file, and a rename does not change the file.

It never needs sudo, never writes outside `paths()` (plus the rename of
the user's own downloaded file in move mode), never deletes anything of
the user's except the old names' files install.sh removes too, and never
raises: every failure is a Result with ok False and a plain message.

Plain Python, no Qt. Settings are only READ here (offer_kind); the
changes `decline` names are written by the caller on the GUI thread.
"""
import collections
import errno
import hashlib
import os
import re
import shutil
import subprocess
import sys

APP_ID = "dev.atech.Prompt2Product"
OLD_APP_IDS = ("dev.atech.PromptToProduct", "dev.atech.Atelier")
DESKTOP_TEMPLATE = (
    "[Desktop Entry]\n"
    "Type=Application\n"
    "Name={product}\n"
    "GenericName=CAD Application\n"
    "Comment=Parametric CAD with a built-in design agent\n"
    "Exec={run} %F\n"
    "TryExec={img}\n"
    "Terminal=false\n"
    "Icon={app_id}\n"
    "Categories=Graphics;3DGraphics;Engineering;\n"
    "StartupWMClass={product}\n"
    "MimeType=application/x-extension-fcstd;model/step;model/iges;model/stl;\n")
LAUNCHER_TEMPLATE = '#!/bin/sh\nexec {run} "$@"\n'
Result = collections.namedtuple("Result", "ok img desktop launcher icon message")

#: install.sh:132 - the product's display name from the asset's file name.
_PRODUCTS = (
    ("Prompt2Product-", "Prompt2Product"),
    ("PromptToProduct-", "Prompt To Product"),
    ("AtechAtelier-", "Atech Atelier"),
    ("AtechAICAD-", "Atech AI CAD"),
)
#: The version inside a release file name (install.sh's ASSET_RE).
_ASSET_VERSION = re.compile(
    r"^(?:Prompt2Product|PromptToProduct|AtechAtelier|AtechAICAD)-"
    r"(\d[^/]*?)-(?:x86_64\.AppImage|macOS-(?:arm64|x86_64)\.dmg)$")
_CHUNK = 1024 * 1024
_MB = 1024 * 1024
#: Free space a copy keeps on top of the file itself.
SPARE_BYTES = 100 * _MB


def _env(env):
    return dict(os.environ if env is None else env)


def _home(env):
    return env.get("HOME") or os.path.expanduser("~")


def paths(env=None):
    """Where install.sh's Linux branch puts things (install.sh:283-293),
    without its --dir option. Keys: data, dest, img, installed, apps,
    desktop, icons, icon, bin, launcher."""
    env = _env(env)
    home = _home(env)
    data = env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    dest = os.path.join(data, "prompt2product")
    apps = os.path.join(data, "applications")
    icons = os.path.join(data, "icons", "hicolor", "scalable", "apps")
    bindir = os.path.join(home, ".local", "bin")
    return {
        "data": data,
        "dest": dest,
        "img": os.path.join(dest, "Prompt2Product.AppImage"),
        "installed": os.path.join(dest, "INSTALLED"),
        "apps": apps,
        "desktop": os.path.join(apps, APP_ID + ".desktop"),
        "icons": icons,
        "icon": os.path.join(icons, APP_ID + ".svg"),
        "bin": bindir,
        "launcher": os.path.join(bindir, "prompt2product"),
    }


def product_for(name):
    """The display name for a release file name (install.sh:132)."""
    name = os.path.basename(name or "")
    for prefix, product in _PRODUCTS:
        if name.startswith(prefix):
            return product
    return "Prompt2Product"


def run_command(img, which=shutil.which):
    """The Exec line's command. Without FUSE (neither fusermount nor
    fusermount3) an AppImage cannot mount itself; it can still run by
    extracting itself first (install.sh:316-321)."""
    if not which("fusermount") and not which("fusermount3"):
        return 'env APPIMAGE_EXTRACT_AND_RUN=1 "%s"' % img
    return '"%s"' % img


def desktop_text(img, run, product="Prompt2Product"):
    """The desktop file, the same bytes as install.sh's heredoc."""
    return DESKTOP_TEMPLATE.format(product=product, run=run, img=img, app_id=APP_ID)


def is_integrated(env=None):
    """True when the menu entry (the desktop file) exists."""
    return os.path.isfile(paths(env)["desktop"])


def running_appimage(env=None):
    """The realpath of $APPIMAGE when it names a file, else None."""
    p = _env(env).get("APPIMAGE") or ""
    if p and os.path.isfile(p):
        return os.path.realpath(p)
    return None


def installed_version(env=None):
    """The version in INSTALLED's file name ("<sha256>  Prompt2Product-0.1.4-
    x86_64.AppImage" -> "0.1.4"); None when INSTALLED is missing or its
    name has no version."""
    try:
        with open(paths(env)["installed"], encoding="utf-8") as fh:
            line = fh.readline()
    except (OSError, UnicodeDecodeError):
        return None
    parts = line.rstrip("\n").split("  ", 1)
    if len(parts) != 2:
        return None
    m = _ASSET_VERSION.match(parts[1].strip())
    if not m:
        return None
    from . import updates
    v = m.group(1)
    return v if updates.parse_version(v) else None


def _current():
    try:
        import importlib
        pkg = importlib.import_module(__package__ or "acadagent")
        return str(getattr(pkg, "__version__", "") or "")
    except Exception:                                   # noqa: BLE001
        return ""


def _cfg():
    try:
        from . import settings
        return settings.load()
    except Exception:                                   # noqa: BLE001
        return {}


def offer_kind(env=None, cfg=None, platform=None, ignore_declined=False, current=None):
    """What the app may offer: "add" (no menu entry yet), "replace" (the
    menu runs an older version than this download) or None.

    Never offered: off Linux; offscreen (unless ATECH_INTEGRATE=1);
    ATECH_INTEGRATE=0; not an AppImage run (unless ATECH_INTEGRATE=1);
    the run is the installed copy itself. "replace" never offers a
    downgrade. A "Not now" (integrate_declined, integrate_replace_declined
    for this version) is honoured unless `ignore_declined`."""
    env = _env(env)
    platform = sys.platform if platform is None else platform
    if not str(platform).startswith("linux"):
        return None
    flag = env.get("ATECH_INTEGRATE", "")
    if flag == "0":
        return None
    forced = flag == "1"
    if env.get("QT_QPA_PLATFORM") == "offscreen" and not forced:
        return None
    appimage = running_appimage(env)
    if appimage is None and not forced:
        return None
    p = paths(env)
    if appimage is not None and appimage == os.path.realpath(p["img"]):
        return None
    cfg = _cfg() if cfg is None else cfg
    if not os.path.isfile(p["desktop"]):
        if not ignore_declined and cfg.get("integrate_declined") is True:
            return None
        return "add"
    from . import updates
    current = _current() if current is None else current
    have = installed_version(env)
    if have is not None and not updates.newer(current, have):
        return None
    if not ignore_declined and cfg.get("integrate_replace_declined", "") == current:
        return None
    return "replace"


def should_offer(env=None, cfg=None, platform=None, ignore_declined=False):
    """offer_kind(...) is not None (the menu item's `when`)."""
    return offer_kind(env=env, cfg=cfg, platform=platform,
                      ignore_declined=ignore_declined) is not None


def _existing_parent(path):
    path = os.path.abspath(path)
    while not os.path.exists(path):
        up = os.path.dirname(path)
        if up == path:
            break
        path = up
    return path


def same_filesystem(appimage, env=None):
    """True when `appimage` and the install folder are on one filesystem,
    so a move is a rename."""
    try:
        return (os.stat(appimage).st_dev
                == os.stat(_existing_parent(paths(env)["dest"])).st_dev)
    except OSError:
        return False


def _tilde(path, env):
    home = _home(env).rstrip("/")
    if home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home):]
    return path


def _reason(exc):
    text = (getattr(exc, "strerror", None) or str(exc) or "unknown error").strip()
    text = text.rstrip(".")
    return text[:1].lower() + text[1:]


def _failed(reason):
    return Result(False, "", "", "", "",
                  "Could not add it to the applications menu: %s." % reason)


def _hash_file(path, total, progress):
    h = hashlib.sha256()
    done = 0
    with open(path, "rb") as fh:
        while True:
            block = fh.read(_CHUNK)
            if not block:
                break
            h.update(block)
            done += len(block)
            if progress:
                progress(done, total)
    return h.hexdigest()


def _copy_hashing(src, dst, total, progress):
    h = hashlib.sha256()
    done = 0
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        while True:
            block = fi.read(_CHUNK)
            if not block:
                break
            h.update(block)
            fo.write(block)
            done += len(block)
            if progress:
                progress(done, total)
    return h.hexdigest()


def _write(path, text, mode=None):
    tmp = path + ".new"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError:
        _remove(tmp)
        raise


def _remove(path):
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def _remove_old_names(p):
    """install.sh:298-305: the previous names' launcher, menu entry, icon
    and image. Missing files are ignored; a folder goes only when empty."""
    data, apps, icons, bindir = p["data"], p["apps"], p["icons"], p["bin"]
    for o in OLD_APP_IDS:
        _remove(os.path.join(apps, o + ".desktop"))
        _remove(os.path.join(icons, o + ".svg"))
    for cmd, folder, image in (("atech-atelier", "atech-atelier", "AtechAtelier.AppImage"),
                               ("prompt-to-product", "prompt-to-product",
                                "PromptToProduct.AppImage")):
        _remove(os.path.join(bindir, cmd))
        _remove(os.path.join(data, folder, image))
        _remove(os.path.join(data, folder, "INSTALLED"))
        try:
            os.rmdir(os.path.join(data, folder))
        except OSError:
            pass


def _update_database(apps, env, which):
    tool = which("update-desktop-database")
    if not tool:
        return
    try:
        from .terminal import clean_env
        child_env = clean_env(env)
    except Exception:                                   # noqa: BLE001
        child_env = dict(env)
    try:
        subprocess.run([tool, apps], env=child_env, timeout=10,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
    except Exception:                                   # noqa: BLE001
        pass


def integrate(appimage=None, appdir=None, env=None, which=shutil.which, progress=None,
              mode="auto"):
    """Put this AppImage into the applications menu, like install.sh.

    mode "copy" copies it (install.sh's way), "move" renames it into place,
    "auto" moves when it is on the same filesystem as the install folder
    and its own folder may be changed, else copies. `progress(done_bytes, total_bytes)` is called while the
    file is copied or hashed. Returns a Result; never raises."""
    try:
        return _integrate(appimage, appdir, env, which, progress, mode)
    except Exception as exc:                            # noqa: BLE001  (OSError and the rest)
        return _failed(_reason(exc))


def _integrate(appimage, appdir, env, which, progress, mode):
    env = _env(env)
    if which is shutil.which:
        search = env.get("PATH")
        which = lambda name: shutil.which(name, path=search)  # noqa: E731
    appimage = appimage or running_appimage(env)
    if not appimage or not os.path.isfile(appimage):
        return _failed("this is not a downloaded app file")
    appimage = os.path.abspath(appimage)
    appdir = appdir if appdir is not None else env.get("APPDIR") or ""
    p = paths(env)
    auto = mode == "auto"
    if auto:
        # A move needs the same filesystem and a folder the user may change
        # (a file in /opt or on a read-only disk is copied instead).
        movable = (same_filesystem(appimage, env)
                   and os.access(os.path.dirname(os.path.realpath(appimage)),
                                 os.W_OK | os.X_OK))
        mode = "move" if movable else "copy"
    if mode not in ("copy", "move"):
        return _failed("unknown mode %r" % mode)
    name = os.path.basename(appimage)
    img = p["img"]
    total = os.path.getsize(appimage)
    for d in (p["dest"], p["apps"], p["icons"], p["bin"]):
        os.makedirs(d, exist_ok=True)
    # Before anything changes: every folder must take new files, so a
    # root-owned ~/.local/bin cannot stop it halfway (the download already
    # moved, the menu entry without its command).
    for d in (p["dest"], p["apps"], p["icons"], p["bin"]):
        if not os.access(d, os.W_OK | os.X_OK):
            return _failed("the folder %s cannot be changed" % _tilde(d, env))
    same_file = os.path.realpath(appimage) == os.path.realpath(img)
    moved = False
    if mode == "move" or same_file:
        src = os.path.realpath(appimage)       # move the file, not a link to it
        digest = _hash_file(src, total, progress)
        if not same_file:
            try:
                os.chmod(src, 0o755)
                os.replace(src, img)
                moved = True
            except OSError as exc:
                # Same device number but another mount (a bind mount): a
                # rename cannot cross it. "auto" copies then.
                if not (auto and exc.errno == errno.EXDEV):
                    raise
                mode = "copy"
        else:
            os.chmod(src, 0o755)
    if mode == "copy" and not same_file:
        free = shutil.disk_usage(p["dest"]).free
        need = total + SPARE_BYTES
        if free <= need:
            return Result(False, "", "", "", "",
                          "Not enough free space. It needs about %d MB."
                          % ((need + _MB - 1) // _MB))
        tmp = img + ".new"
        try:
            digest = _copy_hashing(appimage, tmp, total, progress)
            os.chmod(tmp, 0o755)
            os.replace(tmp, img)
        except BaseException:
            _remove(tmp)
            raise
    _write(p["installed"], "%s  %s\n" % (digest, name))
    _remove_old_names(p)

    icon = ""
    src_icon = os.path.join(appdir, APP_ID + ".svg") if appdir else ""
    if src_icon and os.path.isfile(src_icon):
        tmp = p["icon"] + ".new"
        try:
            shutil.copyfile(src_icon, tmp)
            os.chmod(tmp, 0o644)
            os.replace(tmp, p["icon"])
        except OSError:
            _remove(tmp)
            raise
        icon = p["icon"]

    run = run_command(img, which=which)
    _write(p["desktop"], desktop_text(img, run, product_for(name)))
    _write(p["launcher"], LAUNCHER_TEMPLATE.format(run=run), 0o755)
    _update_database(p["apps"], env, which)

    if moved:
        message = ("Added to the applications menu. The downloaded file was moved to %s."
                   % _tilde(p["dest"], env))
    else:
        message = "Added to the applications menu."
    return Result(True, img, p["desktop"], p["launcher"], icon, message)


def remove_download(path):
    """Delete the downloaded copy after a "copy" integrate. Only on the
    user's click. Never the installed copy. True when it was deleted."""
    if not path or not os.path.isfile(path):
        return False
    try:
        if os.path.realpath(path) == os.path.realpath(paths()["img"]):
            return False
    except Exception:                                   # noqa: BLE001
        return False
    return _remove(path)


def decline(kind="add", version=None):
    """The settings changes for "Not now"; the caller writes them on the
    GUI thread. "add" -> {"integrate_declined": True}; "replace" ->
    {"integrate_replace_declined": version} (default: this app's version)."""
    if kind == "replace":
        return {"integrate_replace_declined": version if version is not None else _current()}
    return {"integrate_declined": True}


__all__ = [
    "APP_ID", "OLD_APP_IDS", "DESKTOP_TEMPLATE", "LAUNCHER_TEMPLATE", "Result",
    "paths", "product_for", "run_command", "desktop_text", "is_integrated",
    "running_appimage", "installed_version", "offer_kind", "should_offer",
    "same_filesystem", "integrate", "remove_download", "decline",
]
