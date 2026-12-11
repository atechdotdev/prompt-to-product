#!/usr/bin/env python3
"""vendor_atech - bring Atech's modules and firmware into this app (R1785, R1787).

Run it when atech_docs moves or the Atech SDK has a new release:

    python3 tools/vendor_atech.py                    # the SDK release already vendored
    python3 tools/vendor_atech.py --sdk 1.0.0a16     # move to another SDK release
    python3 tools/vendor_atech.py --check            # compare, write nothing
    python3 tools/vendor_atech.py --dirty            # a LOCAL test of unpushed atech_docs

It reads two things and writes into ONE folder,
addon/AcadAgent/acadagent/agent_kit/modules/ (where each module's own
record, <name>.toml, is written by hand):

    atech_docs (a checkout beside this repository, --docs, $ATECH_DOCS)
        the page of every module this app has a record for
        (hardware/prototyping_line/modules/*.md), the 14-port board's
        page, and the drivers (firmware/esp32/)
    the Atech SDK (`atech` on PyPI), at ONE release
        what firmware can be built: its catalog and its drivers

    atech_docs/              the copy: modules/<page>.md, boards/14_port.md,
                             firmware/<driver files>, and MANIFEST.json
                             (the commit, and a sha256 for every file)
    atech_sdk_catalog.json   the SDK's catalog (agent_kit/atech_firmware.py)
    atech_vendor.json        for each module of this app: whether atech_docs
                             says it is available, its page, whether the SDK
                             has firmware for it, whether the SDK's driver
                             is atech_docs' driver; where both came from; a
                             hash of the catalog

BUILT LIKE STUDIO'S (studio: backend/p2p/vendor_ground_truth.py)
    One step, run by a person, that writes into the repository, so the
    bytes that ship are the bytes in git and nothing at run time reads a
    sibling repository. A writing run takes only a pushed, clean commit
    of atech_docs (so the record names something everybody can fetch);
    --check compares any working copy; --dirty writes a working copy and
    records it as <sha>+dirty, which the tests refuse. A copied file is
    never edited here: change atech_docs and run this again.

WHAT IS COPIED, AND WHAT IS NOT (this repository is PUBLIC)
    Julius, 2026-12-11: "the firmware and md files there is fine to copy
    over, the SDK and Studio already does that". Until then (R1785)
    nothing of atech_docs was copied, because atech_docs is private and
    marks every page `visibility: internal` (atech_docs/PUBLISHING.md).
    Three limits stay, each so that this script cannot publish more than
    was cleared:
      * a page is copied only for a module this app has a record for and
        atech_docs marks available, and the 14-port board: not the whole
        hardware/ tree, and not a page that says why a module is not sold
      * `<!-- internal:start -->` .. `<!-- internal:end -->` blocks are
        taken out with ATECH_DOCS' OWN filter (scripts/
        build_public_docs.py: strip_internal_blocks), never a second
        implementation here; a page that filter refuses is not copied,
        and a page that still says "internal:" stops the run
      * a driver file is copied only when it is, byte for byte, a file
        the public Atech SDK release ships: no line of code is published
        here that is not public already. (MEASURED 2026-12-11: the first
        version of this rule went by the file's NAME, and copied two
        screen drivers newer than the SDK's, which include a header the
        SDK does not have.)
    MANIFEST.json COUNTS what was left; it does not name it (the first
    version listed the names of atech_docs' other pages and drivers).
    The pages still carry atech_docs' own `visibility: internal` line:
    they are copies, byte for byte but for the blocks taken out.

WHICH FIRMWARE A PRODUCT GETS
    The Atech SDK builds every product's firmware (`atech build`) from the
    drivers IN THE SDK RELEASE. The drivers copied here are those very
    files (the ones atech_docs and the SDK release have alike), for the
    agent to read. They are not compiled from here. Where atech_docs has
    moved on, atech_vendor.json says so (drivers.differ) and the newer
    file is not copied.

Needs: git; Python 3.11+; and for the SDK either `uv` (it fetches the
release) or --sdk-python, an interpreter that can already import that
release.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "addon", "AcadAgent", "acadagent", "agent_kit")
DOCS_MODULES = "hardware/prototyping_line/modules"
DOCS_BOARDS = "hardware/prototyping_line/boards"
DOCS_DRIVERS = "firmware/esp32"
#: atech_docs' own publish filter: the one implementation of "what is
#: internal" (see _upstream_stripper).
DOCS_FILTER = "scripts/build_public_docs.py"
#: Everything of atech_docs this script reads: what has to be a clean,
#: pushed commit.
READ_PATHS = (DOCS_MODULES, DOCS_BOARDS, DOCS_DRIVERS, DOCS_FILTER)
MARKER = "internal:"
MIRROR_NOTE = ("Copies of atech_docs files, written by tools/vendor_atech.py. Do not "
               "edit: change atech_docs and run it again. `from` is each file's path "
               "there; internal blocks were taken out with atech_docs' own filter.")
#: The board this app designs round, as atech_docs and the SDK name it.
BOARD_DOCS_ID, BOARD_SDK_ID = "14port_board", "14port"
DIRTY = "+dirty"
NOTE = ("Generated by tools/vendor_atech.py from atech_docs and the Atech SDK. "
        "Do not edit: run it again. agent_kit/atech_catalog.py reads it.")


class VendorError(RuntimeError):
    """Said loudly. Facts that half arrived are worse than old facts."""


def _kit():
    if KIT not in sys.path:
        sys.path.insert(0, KIT)
    import atech_catalog
    import atech_firmware
    return atech_catalog, atech_firmware


# ------------------------------------------------------------- atech_docs
def find_docs(start=ROOT, environ=None):
    """The atech_docs checkout: $ATECH_DOCS, else a folder of that name
    beside this repository (looked for upward from `start`, so a git
    worktree under .claude/worktrees finds it too). None when there is
    none."""
    env = (os.environ if environ is None else environ).get("ATECH_DOCS")
    if env:
        return env if os.path.isdir(env) else None
    here = os.path.abspath(start)
    for _n in range(8):
        parent = os.path.dirname(here)
        if parent == here:
            break
        cand = os.path.join(parent, "atech_docs")
        if os.path.isdir(os.path.join(cand, DOCS_MODULES)):
            return cand
        here = parent
    return None


def _git(repo, *args):
    try:
        out = subprocess.run(["git", "-C", repo] + list(args), capture_output=True,
                             text=True, timeout=30, check=True)
    except subprocess.CalledProcessError as exc:
        raise VendorError("git %s failed in %s: %s" % (" ".join(args), repo,
                                                       exc.stderr.strip()))
    except (OSError, subprocess.SubprocessError) as exc:
        raise VendorError("git %s could not run in %s: %s" % (" ".join(args), repo, exc))
    return out.stdout


def pushed_head(repo):
    """HEAD of atech_docs, refusing unless what this script reads IS that
    commit and the commit is on a remote branch (as studio's
    vendor_ground_truth._pushed_head: the facts are read from the working
    tree and labelled with HEAD, so the label is true only then)."""
    head = _git(repo, "rev-parse", "HEAD").strip()
    dirty = _git(repo, "status", "--porcelain=v1", "--untracked-files=all",
                 "--ignored=matching", "--", *READ_PATHS).splitlines()
    if dirty:
        raise VendorError(
            "atech_docs at %s has changes under the paths this script reads, so the "
            "facts would not be commit %s:\n  %s%s\nCommit and push them (or discard "
            "them), then run again. --check compares a working copy without this rule; "
            "--dirty writes one for a local test."
            % (repo, head[:12], "\n  ".join(dirty[:20]), "\n  ..." if len(dirty) > 20 else ""))
    if not _git(repo, "branch", "-r", "--contains", head).strip():
        raise VendorError(
            "atech_docs HEAD %s is on no remote branch this checkout knows, so the record "
            "would name a commit nobody else can fetch. Push it (or check out a pushed "
            "commit), `git fetch`, and run again." % head[:12])
    return head


def commit_label(repo, dirty=False, check=False):
    """What a run records for atech_docs: HEAD when it is pushed and clean;
    with `dirty`, else <HEAD>+dirty; with `check`, HEAD as it is."""
    if check:
        try:
            return _git(repo, "rev-parse", "HEAD").strip()
        except VendorError:
            return None
    if not dirty:
        return pushed_head(repo)
    try:
        return pushed_head(repo)
    except VendorError:
        return _git(repo, "rev-parse", "HEAD").strip() + DIRTY


def front_matter(text):
    """{key: value} of a doc's leading `---` block ({} without one)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        m = re.match(r"\s*([A-Za-z_][\w-]*)\s*:\s*(.*?)\s*$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip("\"'")
    return {}                           # never closed: not front matter


def read_docs(docs):
    """({module doc id: front matter}, {board doc id: front matter}) of
    atech_docs."""
    out = []
    for sub in (DOCS_MODULES, DOCS_BOARDS):
        folder = os.path.join(docs, sub)
        rows = {}
        try:
            names = sorted(n for n in os.listdir(folder) if n.endswith(".md"))
        except OSError:
            raise VendorError("%s is not in atech_docs at %s" % (sub, docs))
        for name in names:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                fm = front_matter(fh.read())
            if not fm.get("id"):
                continue
            if fm["id"] in rows:
                raise VendorError("two docs in %s carry the id %r" % (sub, fm["id"]))
            rows[fm["id"]] = dict(fm, file=name)
        if not rows:
            raise VendorError("no doc with an id under %s in %s" % (sub, docs))
        out.append(rows)
    return out[0], out[1]


def docs_drivers(docs, where=False):
    """{file name: sha256} of atech_docs' driver sources (with `where`,
    {file name: its path in atech_docs})."""
    out = {}
    for sub in ("modules", "drivers"):
        folder = os.path.join(docs, DOCS_DRIVERS, sub)
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            raise VendorError("%s/%s is not in atech_docs at %s" % (DOCS_DRIVERS, sub, docs))
        for name in names:
            if name.endswith((".h", ".cpp")):
                if name in out:
                    raise VendorError("two driver files in atech_docs are called %s" % name)
                if where:
                    out[name] = "%s/%s/%s" % (DOCS_DRIVERS, sub, name)
                    continue
                with open(os.path.join(folder, name), "rb") as fh:
                    out[name] = hashlib.sha256(fh.read()).hexdigest()
    return out


# -------------------------------------------------------------- the copy
def _upstream_stripper(docs):
    """atech_docs' own strip_internal_blocks, loaded from that checkout
    (as studio's vendor_ground_truth does, and for its reason: a second
    implementation of "what is internal" is the one that leaks). No
    fallback: without it nothing is copied."""
    import importlib.util
    src = os.path.join(docs, DOCS_FILTER)
    if not os.path.isfile(src):
        raise VendorError("%s is missing in atech_docs. It owns the filter that takes "
                          "internal blocks out; without it no page is copied." % DOCS_FILTER)
    spec = importlib.util.spec_from_file_location("_atech_build_public_docs", src)
    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as exc:                           # noqa: BLE001
        raise VendorError("could not load %s: %s" % (src, exc))
    fn = getattr(mod, "strip_internal_blocks", None)
    if fn is None:
        raise VendorError("%s no longer defines strip_internal_blocks: read this script "
                          "again against atech_docs' publish rules." % DOCS_FILTER)
    return fn, getattr(mod, "BuildError", Exception)


def mirror(docs, modules, boards, sdk, docs_id):
    """({path in the copy: bytes}, the manifest's "files" and "not_copied").

    modules, boards: read_docs(). sdk: sdk_dump() (the drivers the public
    SDK ships, by name and sha256). docs_id: atech_catalog.DOCS_ID.

    The three limits (the module docstring) are kept HERE:
      a page only of a module that has a record and that atech_docs marks
      available (a page of a module not sold yet says so, and why);
      nothing that still holds "internal:" after atech_docs' own filter;
      a driver only when it is, byte for byte, a file the public SDK
      release ships (so no line of code is published that is not public
      already)."""
    cat, _fw = _kit()
    strip, refused = _upstream_stripper(docs)
    files, rows = {}, {}

    def page(sub, name, dest):
        rel = "%s/%s" % (sub, name)
        with open(os.path.join(docs, rel), encoding="utf-8") as fh:
            text = fh.read()
        try:
            out, n = strip(text, rel)
        except refused as exc:
            raise VendorError("%s: atech_docs' own publish filter refuses this page (%s). "
                              "Correct its markers there; it is not copied as it is."
                              % (rel, exc))
        # atech_docs' own build refuses any output that still says
        # "internal:" (a mistyped marker is not taken out by the filter)
        if MARKER in out:
            raise VendorError("%s still says %r after the filter (a mistyped marker?); "
                              "nothing was written." % (rel, MARKER))
        body = out.encode("utf-8")
        files[dest] = body
        rows[dest] = {"from": rel, "sha256": hashlib.sha256(body).hexdigest(),
                      "bytes": len(body), "internal_blocks_removed": int(n)}

    wanted = {did for did in docs_id.values()
              if did and cat.STATUS_HERE.get(modules[did].get("status")) == "available"}
    for did in sorted(wanted):
        page(DOCS_MODULES, modules[did]["file"], "modules/" + modules[did]["file"])
    page(DOCS_BOARDS, boards[BOARD_DOCS_ID]["file"], "boards/" + boards[BOARD_DOCS_ID]["file"])
    public = sdk.get("driver_sha256") or {}
    where = docs_drivers(docs, where=True)
    newer = []
    for name in sorted(where):
        if name not in public:
            continue
        with open(os.path.join(docs, where[name]), "rb") as fh:
            body = fh.read()
        digest = hashlib.sha256(body).hexdigest()
        if digest != public[name]:
            newer.append(name)          # not the SDK's file: not public yet
            continue
        dest = "firmware/" + name
        files[dest] = body
        rows[dest] = {"from": where[name], "sha256": digest, "bytes": len(body)}
    # What was left is COUNTED, not named: the names of atech_docs' other
    # pages and drivers are not this repository's to publish. (A driver
    # that differs from the SDK's is named: the SDK ships a file of that
    # name.)
    left = {
        "pages": len(modules) - len(wanted) + len(boards) - 1,
        "firmware_not_in_the_sdk": len(set(where) - set(public)),
        "firmware_not_the_sdk_s_file": newer,
    }
    return files, rows, left


def manifest_of(rows, left, commit, date):
    return {"note": MIRROR_NOTE,
            "atech_docs": {"commit": commit, "date": date},
            "files": rows,
            "not_copied": dict(left, why={
                "pages": "no record of such a module in this app, or atech_docs does "
                         "not mark it available; and this app designs round the "
                         "14-port board only",
                "firmware_not_in_the_sdk": "the public Atech SDK release ships no "
                                           "file of that name",
                "firmware_not_the_sdk_s_file": "atech_docs' file differs from the one "
                                               "the SDK release ships"})}


def mirror_diff(folder, files, text):
    """How the copy in `folder` differs from what a run would write: a list
    of lines (empty: the same)."""
    out = []
    have = set()
    for base, _dirs, names in os.walk(folder):
        for n in names:
            have.add(os.path.relpath(os.path.join(base, n), folder).replace(os.sep, "/"))
    want = dict(files)
    want["MANIFEST.json"] = text.encode("utf-8")
    for rel in sorted(set(want) - have):
        out.append("missing: atech_docs/%s" % rel)
    for rel in sorted(have - set(want)):
        out.append("not atech_docs' any more: atech_docs/%s" % rel)
    for rel in sorted(set(want) & have):
        with open(os.path.join(folder, *rel.split("/")), "rb") as fh:
            body = fh.read()
        if rel == "MANIFEST.json":
            a, b = json.loads(body.decode("utf-8")), json.loads(text)
            a["atech_docs"] = b["atech_docs"] = None
            if a != b:
                out.append("differs: atech_docs/MANIFEST.json")
        elif body != want[rel]:
            out.append("differs: atech_docs/%s" % rel)
    return out


def write_mirror(folder, files, text):
    """Make `folder` exactly the copy: write every file, take away any other."""
    if os.path.islink(folder):
        raise VendorError("%s is a link: the copy is written into a real folder only "
                          "(writing would delete, through the link, every file that is "
                          "not atech_docs')." % folder)
    keep = set(files) | {"MANIFEST.json"}
    for rel, body in sorted(files.items()):
        path = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".part", "wb") as fh:
            fh.write(body)
        os.replace(path + ".part", path)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "MANIFEST.json"), "w", encoding="utf-8") as fh:
        fh.write(text)
    for base, _dirs, names in os.walk(folder):
        for n in names:
            rel = os.path.relpath(os.path.join(base, n), folder).replace(os.sep, "/")
            if rel not in keep:
                os.remove(os.path.join(base, n))


# ---------------------------------------------------------------- the SDK
def sdk_dump(version, python=None, run=subprocess.run):
    """The catalog of SDK release `version` (atech_firmware.py --dump): with
    `python`, an interpreter that can import it; else fetched by uv."""
    script = os.path.join(KIT, "atech_firmware.py")
    if python:
        argv = [python, script, "--dump"]
    else:
        argv = ["uv", "run", "--no-project", "--python", "3.12", "--prerelease=allow",
                "--with", "atech==%s" % version, "python", script, "--dump"]
    try:
        p = run(argv, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        raise VendorError("could not run %s: %s. Install uv, or pass --sdk-python (an "
                          "interpreter with `atech==%s` installed)." % (argv[0], exc, version))
    if p.returncode != 0:
        raise VendorError("reading the Atech SDK %s failed:\n%s" % (
            version, (p.stderr or p.stdout).strip()[-800:]))
    try:
        cat = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise VendorError("the Atech SDK dump is not JSON: %r" % p.stdout[-200:])
    if cat.get("sdk_version") != version:
        raise VendorError("asked for the Atech SDK %s, got %s (is --sdk-python the right "
                          "interpreter?)" % (version, cat.get("sdk_version")))
    return cat


# ---------------------------------------------------------------- the facts
def library_modules(root=ROOT):
    """The module names of models/presets.yaml (category: module)."""
    path = os.path.join(root, "models", "presets.yaml")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        raise VendorError("models/presets.yaml is missing at %s" % root)
    keys = set()
    for m in re.finditer(r"(?m)^([a-z_0-9]+):\s*\n((?:[ \t]+.*\n?)*)", text):
        if re.search(r"(?m)^\s+category:\s*module\s*$", m.group(2)):
            keys.add(m.group(1))
    return keys


def facts(modules, boards, sdk, upstream, docs_commit, docs_date, docs_id, sdk_id,
          library):
    """atech_vendor.json's content (without the catalog's hash).

    modules, boards: read_docs(). sdk: sdk_dump(). upstream:
    docs_drivers(). docs_id: atech_catalog.DOCS_ID. sdk_id:
    atech_firmware.SDK_ID. library: library_modules()."""
    cat, _fw = _kit()
    missing = sorted(set(library) - set(docs_id))
    if missing:
        raise VendorError(
            "the module library has modules atech_catalog.DOCS_ID does not name: %s. Give "
            "each a record (agent_kit/modules/<name>.toml) with its atech_docs id "
            "(`atech.docs`), or none when atech_docs has no page of it."
            % ", ".join(missing))
    gone = sorted(v for v in docs_id.values() if v and v not in modules)
    if gone:
        raise VendorError(
            "atech_catalog.DOCS_ID names docs atech_docs does not have: %s. A doc was "
            "renamed or removed there: correct `atech.docs` in the module's record."
            % ", ".join(gone))
    mine, theirs = sdk.get("driver_sha256") or {}, upstream
    files_of = sdk.get("driver_files") or {}
    rows = {}
    for cad in sorted(docs_id):
        did, sid = docs_id[cad], sdk_id.get(cad)
        fm = modules.get(did) if did else None
        row = {"docs": did, "status": cat.NONE, "size": None,
               "sdk": sid if sid in (sdk.get("modules") or {}) else None}
        if fm is not None:
            row["status"] = cat.STATUS_HERE.get(fm.get("status"), cat.NOT_YET)
            try:
                row["size"] = int(fm.get("size"))
            except (TypeError, ValueError):
                row["size"] = None
        # its page in the copy (agent_kit/modules/atech_docs/): only an
        # available module's page is copied (mirror())
        row["page"] = ("modules/" + fm["file"]
                       if fm is not None and row["status"] == "available" else None)
        row["firmware"] = row["sdk"] is not None
        row["driver"] = None
        if row["sdk"]:
            names = files_of.get(row["sdk"]) or []
            size = (sdk["modules"][row["sdk"]] or {}).get("size")
            if row["status"] == "available" and row["size"] and size \
                    and int(size) != row["size"]:
                raise VendorError(
                    "%s takes %s port(s) in atech_docs (%s) and %s in the Atech SDK %s (%s): "
                    "one of them is wrong, and a design made on either would not fit."
                    % (cad, row["size"], did, size, sdk.get("sdk_version"), row["sdk"]))
            if names:
                row["driver"] = "same" if all(
                    mine.get(n) and mine.get(n) == theirs.get(n) for n in names) else "differs"
        rows[cad] = row
    board = boards.get(BOARD_DOCS_ID)
    if board is None:
        raise VendorError("atech_docs has no board doc with the id %r" % BOARD_DOCS_ID)
    if BOARD_SDK_ID not in (sdk.get("boards") or {}):
        raise VendorError("the Atech SDK %s has no board %r" % (sdk.get("sdk_version"),
                                                              BOARD_SDK_ID))
    both = sorted(set(mine) & set(theirs))
    used = {v for v in sdk_id.values() if v}
    return {
        "note": NOTE,
        "atech_docs": {"commit": docs_commit, "date": docs_date},
        "sdk": {"version": sdk.get("sdk_version")},
        "board": {"docs": BOARD_DOCS_ID, "sdk": BOARD_SDK_ID,
                  "status": cat.STATUS_HERE.get(board.get("status"), cat.NOT_YET)},
        "modules": rows,
        # the SDK's drivers against atech_docs' own, file by file
        "drivers": {"compared": len(both),
                    "differ": [n for n in both if mine[n] != theirs[n]],
                    "only_in_sdk": sorted(set(mine) - set(theirs)),
                    # the SDK release's own files (public): a copied driver
                    # must be one of these, byte for byte
                    "sdk_sha256": dict(sorted(mine.items()))},
        # modules the SDK can build that this app has no shape for
        "no_shape_here": sorted(set(sdk.get("modules") or {}) - used),
    }


def render(data):
    return json.dumps(data, indent=1, sort_keys=True) + "\n"


def build(docs, version, python=None, check=False, dirty=False, out_dir=None, root=ROOT,
          run=subprocess.run, say=print):
    """Vendor (or with `check` compare). Returns the exit status."""
    cat, fw = _kit()
    if not docs or not os.path.isdir(docs):
        raise VendorError(
            "atech_docs is not checked out (%s). It says which modules exist; clone it "
            "beside this repository, or pass --docs / set $ATECH_DOCS. Nothing at run "
            "time needs it, only this script." % (docs or "looked beside this repository"))
    out_dir = out_dir or cat.MODULES
    vendor_path = os.path.join(out_dir, os.path.basename(cat.VENDOR))
    snap_path = os.path.join(out_dir, os.path.basename(fw.SNAPSHOT))
    mirror_dir = os.path.join(out_dir, os.path.basename(cat.MIRROR))
    old = {}
    try:
        with open(vendor_path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    version = version or (old.get("sdk") or {}).get("version")
    if not version:
        raise VendorError("which Atech SDK release? Pass --sdk (for example --sdk 1.0.0a16); "
                          "after the first run the release in use is remembered.")
    label = commit_label(docs, dirty=dirty, check=check)     # before a byte is read
    modules, boards = read_docs(docs)
    upstream = docs_drivers(docs)
    sdk = sdk_dump(version, python, run)
    after = commit_label(docs, dirty=dirty, check=check)
    if after != label:
        raise VendorError("atech_docs moved while this script read it; nothing was "
                          "written. Run again.")
    date = None
    if label:
        try:
            date = _git(docs, "show", "-s", "--format=%cs", label.replace(DIRTY, "")).strip()
        except VendorError:
            date = None
    data = facts(modules, boards, sdk, upstream, label, date, cat.DOCS_ID, fw.SDK_ID,
                 library_modules(root))
    files, rows, left = mirror(docs, modules, boards, sdk, cat.DOCS_ID)
    manifest = render(manifest_of(rows, left, label, date))
    snap = fw.snapshot_text(sdk)
    data["sdk"]["catalog_sha256"] = hashlib.sha256(snap.encode("utf-8")).hexdigest()
    text = render(data)
    held = cat.held(data=data)
    if check:
        bad = []
        for path, want in ((snap_path, snap), (vendor_path, text)):
            try:
                with open(path, encoding="utf-8") as fh:
                    have = fh.read()
            except OSError:
                bad.append("missing: %s" % os.path.basename(path))
                continue
            if path == vendor_path:
                # the commit is the one thing a newer atech_docs may change
                # without changing a fact: compare the facts, name the commit
                a, b = json.loads(have), json.loads(want)
                was = (a.get("atech_docs") or {}).get("commit")
                a["atech_docs"] = b["atech_docs"] = None
                if a != b:
                    bad.append("differs: %s (%s)" % (os.path.basename(path), _diff(a, b)))
                elif was != label:
                    say("note: the facts are the same at atech_docs %s as at the vendored %s"
                        % (str(label)[:12], str(was)[:12]))
            elif have != want:
                bad.append("differs: %s" % os.path.basename(path))
        bad += mirror_diff(mirror_dir, files, manifest)
        for line in bad:
            say("  " + line)
        say("%s: Atech SDK %s, atech_docs %s, %d problem(s)" % (
            "FAIL" if bad else "ok", version, str(label)[:12], len(bad)))
        return 1 if bad else 0
    os.makedirs(out_dir, exist_ok=True)
    for path, body in ((snap_path, snap), (vendor_path, text)):
        with open(path + ".part", "w", encoding="utf-8") as fh:
            fh.write(body)
        os.replace(path + ".part", path)
    write_mirror(mirror_dir, files, manifest)
    say("ok: Atech SDK %s (%d modules), atech_docs %s" % (
        version, len(sdk.get("modules") or {}), str(label)[:12]))
    pages = [r for r in rows if r.endswith(".md")]
    say("copied:  %d pages (%d internal blocks taken out), %d driver files; left in "
        "atech_docs: %d pages, %d driver files%s" % (
            len(pages), sum(rows[r].get("internal_blocks_removed", 0) for r in pages),
            len(rows) - len(pages), left["pages"],
            left["firmware_not_in_the_sdk"] + len(left["firmware_not_the_sdk_s_file"]),
            " (%s: newer than the SDK's)" % ", ".join(left["firmware_not_the_sdk_s_file"])
            if left["firmware_not_the_sdk_s_file"] else ""))
    say("offered: %s" % ", ".join(cat.offered(data=data)))
    for m, reason in sorted(held.items()):
        say("held:    %s - %s" % (m, reason))
    d = data["drivers"]
    say("drivers: %d compared with atech_docs, %d differ%s" % (
        d["compared"], len(d["differ"]),
        " (%s)" % ", ".join(d["differ"]) if d["differ"] else ""))
    if data["no_shape_here"]:
        say("the SDK can build these, and this app has no shape for them: %s"
            % ", ".join(data["no_shape_here"]))
    if str(label).endswith(DIRTY):
        say("DIRTY: the facts are atech_docs' working copy, recorded as %s. Test locally; "
            "do not commit them. The tests fail until atech_docs is pushed and this is "
            "run again without --dirty." % label[:7 + len(DIRTY)])
    return 0


def _diff(a, b, at=""):
    """The first few places two JSON values differ, in words."""
    out = []

    def walk(x, y, where):
        if len(out) >= 4:
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                walk(x.get(k), y.get(k), "%s.%s" % (where, k) if where else str(k))
        elif x != y:
            out.append("%s: %r here, %r upstream" % (where, x, y))
    walk(a, b, at)
    return "; ".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="compare what is vendored with atech_docs and the SDK; write nothing")
    mode.add_argument("--dirty", action="store_true",
                      help="write from atech_docs' working copy even when it is unpushed, "
                           "recorded as <sha>+dirty: a local test, never committed")
    ap.add_argument("--sdk", metavar="VERSION",
                    help="the Atech SDK release to bring in (default: the one vendored)")
    ap.add_argument("--sdk-python", metavar="PATH",
                    help="an interpreter that can import that release (default: uv fetches it)")
    ap.add_argument("--docs", metavar="DIR", help="the atech_docs checkout")
    args = ap.parse_args(argv)
    try:
        return build(args.docs or find_docs(), args.sdk, args.sdk_python,
                     check=args.check, dirty=args.dirty)
    except VendorError as exc:
        print("vendor_atech: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
