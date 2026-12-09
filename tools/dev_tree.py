#!/usr/bin/env python3
"""dev_tree - run this checkout's code in a built app tree, without a build.

A full build (branding/build_appimage.sh --tree-only) takes minutes and
gives dist/build/squashfs-root. This tool makes dist/dev instead: a copy of
a tree somebody already built (on btrfs, XFS and APFS the copy shares its
blocks: seconds, and no extra disk), where the parts this repository owns
are links to the checkout:

    usr/Mod/AcadAgent/acadagent, Init.py, InitGui.py   <- addon/AcadAgent/
    usr/Mod/AcadAgent/projects                         <- projects/
    usr/Mod/AcadAgent/docs/ATECH_ASSEMBLY.md           <- docs/
    usr/share/Gui/Stylesheets/Atech{Light,Dark}.qss    <- brand/assets/

so an edit is live at once: dist/dev/usr/bin/freecadcmd runs this checkout's
kit and ./check, and dist/dev/AppRun opens the app on it.

    python3 tools/dev_tree.py                 # make or refresh dist/dev
    python3 tools/dev_tree.py --base DIR      # the built tree to link to
    python3 tools/dev_tree.py --print         # only print the tree's path

The built tree is looked for at --base, $ATECH_APP_TREE,
dist/build/squashfs-root here, then in the sibling git worktrees (the one
built last).
To open the app on it with this checkout's module library too:

    ATECH_ARTIFACTS="$PWD/models" dist/dev/AppRun

In a Wayland session whose compositor stretches X11 windows (blurry), add
ATECH_WINDOW_SYSTEM=wayland (branding/apprun_window_block.sh; the tree's
AppRun gets that block here even when the base tree was built without it).

What is NOT live in a dev tree without that variable: models/ (copied when the tree is made: run
this again after changing a model), and the default projects and reference
model the build bakes in (they come from the base tree as they were built).
"""
import argparse
import os
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILT = os.path.join("dist", "build", "squashfs-root")


def overrides(repo):
    """Tree path (under usr/) -> the checkout's file or folder."""
    addon = os.path.join(repo, "addon", "AcadAgent")
    out = {
        "Mod/AcadAgent/acadagent": os.path.join(addon, "acadagent"),
        "Mod/AcadAgent/InitGui.py": os.path.join(addon, "InitGui.py"),
        "Mod/AcadAgent/Init.py": os.path.join(addon, "Init.py"),
        "Mod/AcadAgent/projects": os.path.join(repo, "projects"),
        "Mod/AcadAgent/docs/ATECH_ASSEMBLY.md":
            os.path.join(repo, "docs", "ATECH_ASSEMBLY.md"),
    }
    for mode in ("Light", "Dark"):
        name = "Atech%s.qss" % mode
        out["share/Gui/Stylesheets/" + name] = os.path.join(
            repo, "brand", "assets", name)
    return {k: v for k, v in out.items() if os.path.exists(v)}


def _is_tree(path):
    return bool(path) and os.path.isfile(
        os.path.join(path, "usr", "bin", "freecadcmd"))


def find_base(repo, given=None):
    """The built tree to link to, or None."""
    seen = [given, os.environ.get("ATECH_APP_TREE"), os.path.join(repo, BUILT)]
    try:
        text = subprocess.run(
            ["git", "-C", repo, "worktree", "list", "--porcelain"],
            capture_output=True, text=True, encoding="utf-8",
            timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        text = ""
    for line in text.splitlines():
        if line.startswith("worktree "):
            seen.append(os.path.join(line[len("worktree "):], BUILT))
    for path in seen[:3]:
        if _is_tree(path):
            return os.path.realpath(path)
    # among the other worktrees, the tree built last
    built = [p for p in seen[3:] if _is_tree(p)]
    if not built:
        return None
    newest = max(built, key=lambda p: os.path.getmtime(
        os.path.join(p, "usr", "Mod", "AcadAgent")))
    return os.path.realpath(newest)


def _copy_tree(src, dst):
    """Copy `src` to `dst` keeping links; on a copy-on-write file system
    (btrfs, XFS, APFS) the copy shares its blocks and takes seconds."""
    for argv in (["cp", "-a", "--reflink=auto", src, dst],     # GNU
                 ["cp", "-a", "-c", src, dst]):                # macOS clonefile
        try:
            if subprocess.run(argv, capture_output=True,
                              timeout=1800).returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
        if os.path.lexists(dst):
            shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)


def _launcher_blocks(repo, dst, name="AppRun"):
    """The launcher blocks this checkout has and the base tree's AppRun was
    built without (branding/window_system.py: ATECH_WINDOW_SYSTEM)."""
    branding = os.path.join(repo, "branding")
    if not os.path.isfile(os.path.join(branding, "window_system.py")):
        return
    sys.path.insert(0, branding)
    try:
        import window_system
        window_system.apply(dst, name)
    except (ImportError, OSError, ValueError) as exc:
        print("dev_tree: AppRun kept as built (%s)" % exc, file=sys.stderr)
    finally:
        sys.path.remove(branding)


def make(base, repo, dst):
    """Write the dev tree at `dst`; returns dst.

    usr/ is a COPY of the base tree's, not links to it: ./check runs
    freecadcmd in a sandbox that hides the home folder and shows only the
    tree freecadcmd is in, so links leading out of the tree would dangle
    there. Only the paths this repository owns are links, and the sandbox
    is told about those separately (the kit folder, and the folders on
    ./check's path)."""
    if os.path.lexists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    out = os.path.join(dst, "usr")
    _copy_tree(os.path.join(base, "usr"), out)
    # models/ is copied, not linked: ./check gets the folder ABOVE it on its
    # path, and a link out of that folder would dangle in the sandbox
    models = os.path.join(repo, "models")
    if os.path.isdir(models):
        target = os.path.join(out, "Mod", "AcadAgent", "data", "models")
        if os.path.lexists(target):
            shutil.rmtree(target)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        _copy_tree(models, target)
    for rel, src in sorted(overrides(repo).items()):
        target = os.path.join(out, rel)
        if os.path.islink(target) or os.path.isfile(target):
            os.unlink(target)
        elif os.path.isdir(target):
            shutil.rmtree(target)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.symlink(src, target)
    for name in sorted(os.listdir(base)):
        if name == "usr":
            continue
        src = os.path.join(base, name)
        if name == "AppRun":
            # it finds usr/ by its own path. A new file each time, never a
            # write into the old one: an app running from this tree is a
            # bash still reading it (branding/window_system.py apply).
            tmp = os.path.join(dst, name + ".atech-new")
            shutil.copy2(src, tmp)
            _launcher_blocks(repo, dst, name + ".atech-new")
            os.replace(tmp, os.path.join(dst, name))
        else:
            os.symlink(src, os.path.join(dst, name))
    with open(os.path.join(dst, "DEV_TREE.txt"), "w", encoding="utf-8") as fh:
        fh.write("A dev tree made by tools/dev_tree.py.\nbase: %s\nrepo: %s\n"
                 % (base, repo))
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", help="the built tree (holds usr/bin/freecadcmd)")
    ap.add_argument("--out", help="where to write it (default dist/dev)")
    ap.add_argument("--print", action="store_true", dest="only_print",
                    help="print the dev tree's path and make nothing")
    a = ap.parse_args(argv)
    dst = os.path.abspath(a.out or os.path.join(REPO, "dist", "dev"))
    if a.only_print:
        print(dst)
        return 0 if _is_tree(dst) else 1
    base = find_base(REPO, a.base)
    if base is None:
        sys.stderr.write(
            "dev_tree: no built tree found. Build one with\n"
            "  bash branding/build_appimage.sh --tree-only\n"
            "or pass --base DIR (a folder holding usr/bin/freecadcmd).\n")
        return 2
    if os.path.realpath(dst) == base:
        sys.stderr.write("dev_tree: --out is the base tree itself.\n")
        return 2
    make(base, REPO, dst)
    print("DEV_TREE=%s" % dst)
    print("base: %s" % base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
