#!/usr/bin/env python3
"""Let the app run natively on Wayland when asked to (Linux).

Upstream's launcher forces X11. In a Wayland session whose compositor scales
XWayland windows itself, the window is then drawn at 1x and stretched: blurry
(MEASURED 2026-12-09, Hyprland at scale 1.33). apprun_window_block.sh adds
ATECH_WINDOW_SYSTEM=wayland, and the keyboard tables Qt's Wayland backend
needs to start at all.

    window_system.py apply ROOT    insert apprun_window_block.sh before
                                   AppRun's launch line (idempotent)
    window_system.py check ROOT    exit 0 when ROOT is in that state
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "apprun_window_block.sh")
LAUNCH = '"${MAIN}" "$@"'
MARK = 'case "${ATECH_WINDOW_SYSTEM:-x11}" in'
FORCED = "\nexport QT_QPA_PLATFORM=xcb\n"       # a line of its own


def apply(root, name="AppRun"):
    """True when the block was inserted now. `name`: the launcher's file
    name in ROOT (a dev tree patches a copy before it takes the place)."""
    apprun = os.path.join(root, name)
    with open(apprun, encoding="utf-8") as fh:
        src = fh.read()
    if MARK in src:
        return False
    if src.count(LAUNCH) != 1:
        raise ValueError("expected exactly one launch line in AppRun, found %d"
                         % src.count(LAUNCH))
    with open(BLOCK, encoding="utf-8") as fh:
        block = fh.read().rstrip("\n")
    # A new file put in the old one's place, never a write into it: bash
    # reads a script as it runs, so an app started from this AppRun goes on
    # at its old offset in the new text when it is rewritten under it
    # (MEASURED 2026-12-09: closing the app then started it a second time).
    tmp = apprun + ".atech-new"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(src.replace(LAUNCH, block + "\n\n" + LAUNCH))
    shutil.copymode(apprun, tmp)
    os.replace(tmp, apprun)
    return True


def problems(root):
    """Why ROOT is not in the applied state; empty when it is."""
    out = []
    try:
        with open(os.path.join(root, "AppRun"), encoding="utf-8") as fh:
            src = fh.read()
    except OSError:
        src = ""
    at, launch = src.find(MARK), src.find("\n" + LAUNCH)
    if not 0 <= at < launch:
        out.append("AppRun has no window-system block before the launch line")
    forced = src.find(FORCED)
    if forced < 0:
        # the block only makes sense after upstream's own choice: without
        # that line the default would be whatever the caller's shell has
        out.append("AppRun no longer forces X11 (%r): read the block again" % FORCED.strip())
    elif 0 <= at < forced:
        out.append("the window-system block is before upstream's %r" % FORCED.strip())
    return out


def main(argv):
    if len(argv) != 2 or argv[0] not in ("apply", "check"):
        sys.stderr.write(__doc__)
        return 2
    root = argv[1]
    if argv[0] == "apply":
        inserted = apply(root)
        bad = problems(root)
        if bad:
            sys.stderr.write("window_system: %s\n" % "; ".join(bad))
            return 1
        print("WINDOW_SYSTEM block=%s" % ("inserted" if inserted else "present"))
        return 0
    bad = problems(root)
    for b in bad:
        print("WINDOW_SYSTEM_BAD %s" % b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
