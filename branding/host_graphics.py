#!/usr/bin/env python3
"""Let the system's graphics driver get the system's libdrm (Linux).

Upstream's image bundles libdrm in usr/lib, and the launcher's RPATH finds it
there before the host's. The host's Mesa is built against the host's libdrm,
so on a system newer than the bundle the driver does not load and no window
opens (MEASURED 2026-12-02: Mesa 26.3.1 with the bundled libdrm 2.4.125,
"undefined symbol: amdgpu_va_manager_query_sw_info", then "Could not
initialize GLX").

    host_graphics.py apply ROOT    move usr/lib/libdrm*.so* to
                                   usr/lib/atech-fallback/ and insert
                                   apprun_hostlibs_block.sh before AppRun's
                                   launch line (idempotent)
    host_graphics.py check ROOT    exit 0 when ROOT is in that state

The block decides at launch: host libdrm at least as new as the bundled one
-> the host's is used; otherwise the fallback folder goes on LD_LIBRARY_PATH
and the bundled copy is used, as upstream ships it.
"""
import glob
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "apprun_hostlibs_block.sh")
FALLBACK = os.path.join("usr", "lib", "atech-fallback")
LAUNCH = '"${MAIN}" "$@"'
MARK = 'ATECH_FALLBACK_LIBS="$HERE/usr/lib/atech-fallback"'


def bundled(root):
    """The libdrm files and links still in usr/lib."""
    return sorted(glob.glob(os.path.join(root, "usr", "lib", "libdrm*.so*")))


def apply(root):
    """Returns (files moved, True when the block was inserted now)."""
    dst = os.path.join(root, FALLBACK)
    moved = 0
    for src in bundled(root):
        os.makedirs(dst, exist_ok=True)
        # shutil.move keeps a link a link (its target is a bare file name in
        # the same folder, so it still resolves after the move)
        shutil.move(src, os.path.join(dst, os.path.basename(src)))
        moved += 1
    apprun = os.path.join(root, "AppRun")
    with open(apprun, encoding="utf-8") as fh:
        src = fh.read()
    inserted = False
    if MARK not in src:
        if src.count(LAUNCH) != 1:
            raise ValueError("expected exactly one launch line in AppRun, found %d"
                             % src.count(LAUNCH))
        with open(BLOCK, encoding="utf-8") as fh:
            block = fh.read().rstrip("\n")
        with open(apprun, "w", encoding="utf-8") as fh:
            fh.write(src.replace(LAUNCH, block + "\n\n" + LAUNCH))
        inserted = True
    return moved, inserted


def problems(root):
    """Why ROOT is not in the applied state; empty when it is."""
    out = []
    left = bundled(root)
    if left:
        out.append("libdrm still in usr/lib: %s"
                   % ", ".join(os.path.basename(p) for p in left))
    lib = os.path.join(root, FALLBACK, "libdrm.so.2")
    if not os.path.isfile(lib):
        out.append("no %s/libdrm.so.2" % FALLBACK)
    try:
        with open(os.path.join(root, "AppRun"), encoding="utf-8") as fh:
            src = fh.read()
    except OSError:
        src = ""
    at, launch = src.find(MARK), src.find("\n" + LAUNCH)
    if not 0 <= at < launch:
        out.append("AppRun has no host-libs block before the launch line")
    return out


def main(argv):
    if len(argv) != 2 or argv[0] not in ("apply", "check"):
        sys.stderr.write(__doc__)
        return 2
    root = argv[1]
    if argv[0] == "apply":
        moved, inserted = apply(root)
        bad = problems(root)
        if bad:
            sys.stderr.write("host_graphics: %s\n" % "; ".join(bad))
            return 1
        print("HOST_GRAPHICS moved=%d block=%s" % (moved, "inserted" if inserted else "present"))
        return 0
    bad = problems(root)
    for b in bad:
        print("HOST_GRAPHICS_BAD %s" % b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
