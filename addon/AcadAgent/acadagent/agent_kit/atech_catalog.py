"""atech_catalog - everything the app knows about an Atech module, read
from ONE place (R1787), and which modules a design may use (R1785).

Julius, 2026-12-11: "We should definitely define the information about
each module in one place (in a reasonable config format such that it can
be read programmatically where needed). For the most part we should vendor
from atech_docs [...]. Usage information like what each module can be
useful for can be defined here for now and for each such instance we can
discuss if it should be added to an appropriate place in atech_docs
instead."

THE PLACE: agent_kit/modules/ (its README.md says what each file and key is)

    <name>.toml              one record per module, written by hand: what
                             Atech's own sources do not say (the words a
                             prompt uses for it, what it needs from the
                             product round it, how ./check judges it, ...)
    _order.toml              the order between modules
    atech_docs/              copies from atech_docs: Atech's own page of
                             each module, the drivers, MANIFEST.json
    atech_vendor.json        what atech_docs and the SDK say of each module
    atech_sdk_catalog.json   the SDK's catalog (atech_firmware reads it)

The last three are written by tools/vendor_atech.py and never by hand.
Until R1787 a module's facts were tables in about twenty files (the brief's
words, the sheet's names, the electrical facts, the QA and manual lines,
the shop's and the models' names, ...), each to be found and kept in step
when a module came or changed. Every one of those tables is now a COLUMN of
the records: column("words.asks"), column("atech.sdk"). MEASURED that day:
one of them (the acceptance check's firmware names) had not followed the
SDK, and said three modules had no firmware.

    records()            {name: record}
    get(name, path)      one fact: get("screen", "atech.sdk")
    column(path)         {name: value} of every record with that key
    record(name)         one module, everything joined
    describe(name)       what a planner is told of it (Atech's page + record)
    page(name)           Atech's own page of it
    offered(), held()    may a new design use it, and why not

Julius, 2026-12-10: "The firmware and module selection should follow studio
... A big problem with the current system is that we do not have a PIR
sensor so that is just wrong. We need a consistent way to bring in module
and firmware updates from the atech_docs."

MEASURED that day: the app designed a cat-following robot round a "motion
sensor" (pir). Atech makes no such module. The app knew it only from a
copy of the Atech SDK's catalog made on 2026-10-26 (1.0.0a11); the SDK
dropped the PIR five days later.

THREE THINGS HAVE TO BE TRUE OF A MODULE, AND EACH HAS ONE SOURCE

    it exists       atech_docs: a module doc whose status says it is
                    available. atech_docs is where Atech writes down its
                    hardware; studio reads the same.
    it can be made  the Atech SDK (`pip install atech`) has firmware for
    to work         it, at the release this app was last brought up to.
                    The SDK is what builds the firmware of every product
                    made here (sdk_tools.py), and its drivers come from
                    atech_docs.
    it can be       the module library (models/presets.yaml) has its
    designed round  shape.

tools/vendor_atech.py brings the first two in: it reads atech_docs at a
pushed commit and the SDK at one release. Nothing at run time reads
another repository or the network.

OFFERED OR HELD (studio's rule, p2p/catalog.py there)
    A module that fails one of the three, or carries a `hold` reason in its
    record, is HELD: the New project sheet does not list it, the brief does
    not pick it from a prompt, the planner is not shown it and a plan that
    names it is sent back with the reason. Nothing is deleted: its shape,
    its examples and a design that already has it still open and build.

Plain Python 3.11+ (tomllib), no third-party imports: the tests that run
without FreeCAD have no YAML reader, which is why the records are TOML.
"""
import json
import os
import re

try:
    import atech_records as _R
except ImportError:                     # loaded by its path: the kit is not on sys.path yet
    import sys as _sys
    _sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import atech_records as _R

HERE = os.path.dirname(os.path.abspath(__file__))
#: THE ONE PLACE (R1787): everything about a module is under this folder.
MODULES = _R.MODULES
VENDOR = os.path.join(MODULES, "atech_vendor.json")
SNAPSHOT = os.path.join(MODULES, "atech_sdk_catalog.json")
MIRROR = os.path.join(MODULES, "atech_docs")
MANIFEST = os.path.join(MIRROR, "MANIFEST.json")
ORDER = _R.ORDER
USBC = "usbc"

_CACHE = {}

# The records themselves are read by atech_records.py; the same calls are
# here so that one import gives a caller everything about a module.
records = _R.records
order = _R.order
get = _R.get
column = _R.column
where = _R.where
record_problems = _R.record_problems
KEYS, REQUIRED = _R.KEYS, _R.REQUIRED


#: module name -> the id of its page in atech_docs (hardware/
#: prototyping_line/modules/*.md, front matter `id`); None: atech_docs has
#: no page of such a module. Read from the records (`atech.docs`):
#: atech_docs does not know the names the module library gives its shapes.
#: tools/vendor_atech.py stops when an id here is not in atech_docs.
DOCS_ID = {n: get(n, "atech.docs") for n in sorted(records())}

#: A reason of this app's own to hold a module back ({name: one sentence a
#: person can read}; `hold = "..."` in its record), whatever the three
#: sources say.
HOLD = column("hold")

#: The statuses a module doc can carry, as this app reads them. Only an
#: available module is offered. A doc with another status is a module
#: Atech has written about and does not sell (yet).
#: ("passive": a module that carries no firmware, the USB-C module; it is sold.)
STATUS_HERE = {"available": "available", "passive": "available"}
NOT_YET = "not available yet"
NONE = "none"

#: Why a module is held, in the words the person and the agent are told.
WHY = {
    "none": "Atech makes no such module",
    "not_yet": "Atech does not sell this module yet",
    "firmware": "the Atech SDK this app is built on has no firmware for it",
    "model": "this app has no shape of it to design round",
}


def facts(refresh=False):
    """atech_vendor.json as a dict ({} when it is missing or unreadable:
    then nothing is held for want of a fact, and problems() says so)."""
    if refresh:
        _CACHE.pop("facts", None)
    if "facts" not in _CACHE:
        try:
            with open(VENDOR, encoding="utf-8") as fh:
                got = json.load(fh)
            _CACHE["facts"] = got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            _CACHE["facts"] = {}
    return _CACHE["facts"]


def known():
    """Every CAD module name this app has a row for."""
    return sorted(DOCS_ID)


def reasons(module, have=None, data=None):
    """Why `module` is held: a list of sentences, empty when it is offered.

    have: the module names the library here has shapes for (None: not
    asked). data: facts() (for the tests)."""
    data = facts() if data is None else data
    out = []
    if HOLD.get(module):
        out.append(str(HOLD[module]).strip())
    if module not in DOCS_ID:
        return out + [WHY["none"]]
    rows = data.get("modules") or {}
    if rows:                            # without the facts nothing is known
        row = rows.get(module) or {}
        status = row.get("status") or NONE
        if status == NONE:
            out.append(WHY["none"])
        elif status != "available":
            out.append(WHY["not_yet"])
        elif module != USBC and not row.get("firmware"):
            out.append(WHY["firmware"])
    if have is not None and module not in have:
        out.append(WHY["model"])
    return out


def why(module, have=None, data=None):
    """One sentence, or "" when the module is offered."""
    got = reasons(module, have, data)
    return "; ".join(got)


def is_offered(module, have=None, data=None):
    return not reasons(module, have, data)


def offered(have=None, data=None):
    """The CAD module names a new design may use."""
    return [m for m in known() if is_offered(m, have, data)]


def held(have=None, data=None):
    """{CAD module name: why} of the modules a new design may not use."""
    return {m: why(m, have, data) for m in known() if not is_offered(m, have, data)}


def sources(data=None):
    """"atech_docs 8de1fe3 (2026-11-27), Atech SDK 1.0.0a16", or "" when
    the facts are missing."""
    data = facts() if data is None else data
    docs, sdk = data.get("atech_docs") or {}, data.get("sdk") or {}
    bits = []
    if docs.get("commit"):
        bits.append("atech_docs %s%s" % (
            str(docs["commit"])[:7], " (%s)" % docs["date"] if docs.get("date") else ""))
    if sdk.get("version"):
        bits.append("Atech SDK %s" % sdk["version"])
    return ", ".join(bits)


def sdk_version(data=None):
    """The SDK release the app was last brought up to, or None."""
    data = facts() if data is None else data
    return (data.get("sdk") or {}).get("version") or None


def problems(data=None, snapshot=None):
    """What is wrong with the vendored facts themselves: a list of
    sentences (empty: they hang together). The tests and
    tools/vendor_atech.py --check ask this.

    snapshot: the path of atech_sdk_catalog.json (default: SNAPSHOT)."""
    import hashlib
    data = facts() if data is None else data
    out = []
    if not data:
        return ["atech_vendor.json is missing or unreadable: run tools/vendor_atech.py"]
    commit = (data.get("atech_docs") or {}).get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        out.append("atech_docs commit is %r, not a commit%s" % (
            commit, ": vendored with --dirty from a working copy, for a local test only"
            if str(commit).endswith("+dirty") else ""))
    rows = data.get("modules") or {}
    for m in known():
        if m not in rows:
            out.append("no facts for the module %r: run tools/vendor_atech.py" % m)
    for m in sorted(set(rows) - set(DOCS_ID)):
        out.append("facts for %r, which DOCS_ID does not name" % m)
    snapshot = snapshot or SNAPSHOT
    want = (data.get("sdk") or {}).get("catalog_sha256")
    try:
        with open(snapshot, "rb") as fh:
            raw = fh.read()
        got = hashlib.sha256(raw).hexdigest()
        version = json.loads(raw.decode("utf-8")).get("sdk_version")
    except (OSError, ValueError):
        got, version = None, None
    if got is None:
        out.append("atech_sdk_catalog.json is missing or unreadable")
    elif got != want:
        out.append("atech_sdk_catalog.json is not the catalog tools/vendor_atech.py "
                   "wrote (its hash differs): it was edited or synced by hand")
    if version and version != sdk_version(data):
        out.append("atech_sdk_catalog.json is SDK %s, atech_vendor.json says %s"
                   % (version, sdk_version(data)))
    return out


# ------------------------------------------------- Atech's own pages (R1787)
# tools/vendor_atech.py copies the page of every module here out of
# atech_docs (modules/atech_docs/, MANIFEST.json). What a module IS and what
# to reach for it for is read from that page, not written a second time.
#: How the paragraph of a page's Overview that says what to use the module
#: for begins.
REACH = re.compile(r"^(Reach for|The natural fit|Almost every project)")


def manifest(refresh=False):
    """modules/atech_docs/MANIFEST.json as a dict ({} when it is missing)."""
    if refresh:
        _CACHE.pop("manifest", None)
    if "manifest" not in _CACHE:
        try:
            with open(MANIFEST, encoding="utf-8") as fh:
                got = json.load(fh)
            _CACHE["manifest"] = got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            _CACHE["manifest"] = {}
    return _CACHE["manifest"]


def page_path(module, data=None):
    """The file of Atech's page of a module (a copy of atech_docs'), or
    None when atech_docs has no page of it or the copy is not there."""
    data = facts() if data is None else data
    rel = ((data.get("modules") or {}).get(module) or {}).get("page")
    if not rel:
        return None
    path = os.path.join(MIRROR, *rel.split("/"))
    return path if os.path.isfile(path) else None


def page(module):
    """The text of Atech's page of a module, "" when there is none."""
    path = page_path(module)
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def sections(text):
    """{heading: body} of a page's `## ` sections, in order."""
    out, name, buf = {}, None, []
    for line in (text or "").splitlines():
        if line.startswith("## "):
            if name is not None:
                out[name] = "\n".join(buf).strip()
            name, buf = line[3:].strip(), []
        elif name is not None:
            buf.append(line)
    if name is not None:
        out[name] = "\n".join(buf).strip()
    return out


def plain(md):
    """A paragraph of a page as one line of plain words: links as their
    text, no bold or italics, one space between words."""
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md or "")
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
    t = re.sub(r"(?<![\w*])\*(\S(?:[^*\n]*\S)?)\*(?![\w*])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def overview(module):
    """The paragraphs of the Overview of Atech's page of a module, as plain
    words ([] without a page)."""
    body = sections(page(module)).get("Overview") or ""
    return [plain(p) for p in re.split(r"\n\s*\n", body) if p.strip()]


def describe(module):
    """What a planner is told of a module, each "" when nothing says it:

        what    what the module is: the first paragraph of Atech's page
        use     what to reach for it for: the page's "Reach for it ..."
                paragraph, or `use.does` of the record when the record has
                one (written here because the page says nothing, or says
                something that is not so in this app; the record says why)
        needs   what it needs from the product round it (`use.needs`)
        limits  what it cannot do that a planner might expect (`use.limits`)
    """
    paras = overview(module)
    reach = next((p for p in paras[1:] if REACH.match(p)), "")
    return {"what": paras[0] if paras else "",
            "use": get(module, "use.does") or reach,
            "needs": get(module, "use.needs") or "",
            "limits": get(module, "use.limits") or ""}


def record(module, have=None, data=None):
    """EVERYTHING about one module, joined: its record here (a copy), under
    "atech" also what atech_docs and the SDK say of it (status, size,
    firmware, driver, page), and

        "module"    its name
        "offered"   may a new design use it
        "why"       the reason when it may not, else ""
        "says"      describe(module): what a planner is told

    None for a name with no record."""
    import copy
    rec = records().get(module)
    if rec is None:
        return None
    data = facts() if data is None else data
    out = copy.deepcopy(rec)
    out["module"] = module
    out["atech"] = dict(out.get("atech") or {},
                        **{k: v for k, v in ((data.get("modules") or {}).get(module)
                                             or {}).items() if k not in ("docs", "sdk")})
    out["why"] = why(module, have, data)
    out["offered"] = not out["why"]
    out["says"] = describe(module)
    return out


#: Sections of Atech's page that are not so for a product made HERE, and
#: are left out of the copy the agent reads (the copy in modules/atech_docs
#: is whole): "Host API" lists the events and actions of the firmware
#: Atech's studio writes, and this app's firmware is written by the Atech
#: SDK, whose own are in ATECH_FIRMWARE.md; "See also" and "CAD" point at
#: files of atech_docs that are not here.
AGENT_DROP = ("Host API", "See also", "CAD")
#: The file a workspace gets for a module: reference/MODULE_<name>.md.
AGENT_PAGE = "MODULE_%s.md"


def agent_page(module):
    """Atech's page of a module as the agent is given it, "" without one:
    the page without its front matter and the AGENT_DROP sections, under a
    few lines that say what it is and where it does not hold here."""
    text = page(module)
    if not text:
        return ""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines = lines[i + 1:]
                break
    kept, skip = [], False
    for line in lines:
        if line.startswith("## "):
            skip = line[3:].strip() in AGENT_DROP
        if not skip:
            kept.append(line)
    body = "\n".join(kept).strip()
    inst = get(module, "atech.instance")
    head = ["<!-- %s: Atech's own page of the module this app calls `%s`, copied from "
            "atech_docs %s. -->" % (AGENT_PAGE % module, module,
                                    str((facts().get("atech_docs") or {}).get("commit"))[:7]),
            "",
            "> **In this product.** This page is Atech's, written for every way of using the",
            "> module. Three things differ here:",
            "> - The firmware is built by the Atech SDK from `project.yaml`. The SDK makes",
            ">   each module's object for you" + (
                " and names the first one `%s`" % inst if inst else "") + ": do not write a",
            ">   constructor or pin numbers as the examples below do.",
            "> - The events and actions an app sees are the ones in `ATECH_FIRMWARE.md`.",
            ">   (The page's \"Host API\" section lists another firmware's and is left out.)",
            "> - Where this page and `ATECH_FIRMWARE.md` name a method differently,",
            ">   `ATECH_FIRMWARE.md` is the SDK release that compiles.",
            ""]
    return "\n".join(head) + "\n" + body + "\n"


def mirror_problems(folder=None, data=None):
    """What is wrong with the copy of atech_docs: a list of sentences."""
    import hashlib
    folder = folder or MIRROR
    try:
        with open(os.path.join(folder, "MANIFEST.json"), encoding="utf-8") as fh:
            man = json.load(fh)
    except (OSError, ValueError):
        return ["modules/atech_docs/MANIFEST.json is missing or unreadable: run "
                "tools/vendor_atech.py"]
    out = []
    files = man.get("files") or {}
    have = set()
    for base, _dirs, names in os.walk(folder):
        for n in names:
            have.add(os.path.relpath(os.path.join(base, n), folder).replace(os.sep, "/"))
    have.discard("MANIFEST.json")
    for rel in sorted(set(files) - have):
        out.append("atech_docs/%s is in the manifest and not in the folder" % rel)
    for rel in sorted(have - set(files)):
        out.append("atech_docs/%s is not a file tools/vendor_atech.py wrote" % rel)
    for rel in sorted(set(files) & have):
        with open(os.path.join(folder, *rel.split("/")), "rb") as fh:
            body = fh.read()
        if hashlib.sha256(body).hexdigest() != files[rel].get("sha256"):
            out.append("atech_docs/%s was edited here: change atech_docs and run "
                       "tools/vendor_atech.py" % rel)
        if rel.endswith(".md") and b"internal:" in body:
            out.append("atech_docs/%s holds an internal marker" % rel)
    data = facts() if data is None else data
    public = (data.get("drivers") or {}).get("sdk_sha256") or {}
    for rel in sorted(files):
        if rel.startswith("firmware/") and \
                files[rel].get("sha256") != public.get(rel[len("firmware/"):]):
            out.append("atech_docs/%s is not the file the public SDK release ships" % rel)
    left = man.get("not_copied") or {}
    if any(isinstance(left.get(k), list) for k in ("pages", "firmware_not_in_the_sdk")):
        out.append("the manifest names files that were left in atech_docs")
    if (man.get("atech_docs") or {}).get("commit") != (data.get("atech_docs") or {}).get("commit"):
        out.append("the copy and atech_vendor.json are of two atech_docs commits")
    for m, row in sorted((data.get("modules") or {}).items()):
        if row.get("page") and row["page"] not in files:
            out.append("%s: its page %r is not in the copy" % (m, row["page"]))
        elif row.get("docs") and row.get("status") == "available" and not row.get("page"):
            out.append("%s is available and has no page in the copy" % m)
    return out


# ---------------------------------------- the mounting table (R1787)
# reference/ATECH_PRODUCTS.md section 3 tells whoever builds the product
# what each module shows and what opening it needs. Its rows are the
# `[mount]` tables of the records; the file holds a copy between two
# marker lines that a test keeps equal (and --reference rewrites).
MOUNT_START = "<!-- modules:start (written from agent_kit/modules/*.toml [mount] by: python3 atech_catalog.py --reference) -->"
MOUNT_END = "<!-- modules:end -->"
MOUNT_HEAD = ("| Module | Size | Conn | Working face | What must be exposed | Opening spec |",
              "|---|---|---|---|---|---|")
PRODUCTS_MD = os.path.join(HERE, "reference", "ATECH_PRODUCTS.md")


def mount_table():
    """The table's lines, one row per module with a `[mount]` table, in
    the `mount` order of modules/_order.toml."""
    rows = list(MOUNT_HEAD)
    for m, t in column("mount", "mount").items():
        rows.append("| **%s**%s | %s | %s | %s | %s | %s |" % (
            m, " (%s)" % t["aka"] if t.get("aka") else "", t.get("size", ""),
            t.get("conn", ""), t.get("face", ""), t.get("exposed", ""), t.get("opening", "")))
    return rows


def reference_block(text):
    """(before, the lines between the markers, after) of ATECH_PRODUCTS.md,
    or None when the markers are not both there, once each, in order."""
    if text.count(MOUNT_START) != 1 or text.count(MOUNT_END) != 1:
        return None
    a = text.index(MOUNT_START) + len(MOUNT_START)
    b = text.index(MOUNT_END)
    if b < a:
        return None
    return text[:a], text[a:b].strip("\n").split("\n"), text[b:]


def reference_problems(path=None):
    """Why ATECH_PRODUCTS.md's module table is not the records': a list."""
    try:
        with open(path or PRODUCTS_MD, encoding="utf-8") as fh:
            got = reference_block(fh.read())
    except OSError as exc:
        return ["reference/ATECH_PRODUCTS.md cannot be read: %s" % exc]
    if got is None:
        return ["reference/ATECH_PRODUCTS.md has lost the markers round its module table"]
    if got[1] != mount_table():
        return ["reference/ATECH_PRODUCTS.md's module table is not what the records say: "
                "run `python3 atech_catalog.py --reference`"]
    missing = sorted(set(column("mount")) - set(order("mount")))
    return ["%s.toml has a [mount] table and is not in %s.toml's mount list"
            % (m, ORDER) for m in missing]


def write_reference(path=None):
    """Rewrite the table in ATECH_PRODUCTS.md from the records. True when
    the file changed."""
    path = path or PRODUCTS_MD
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    got = reference_block(text)
    if got is None:
        raise RuntimeError("%s has lost the markers round its module table" % path)
    new = got[0] + "\n" + "\n".join(mount_table()) + "\n" + got[2]
    if new == text:
        return False
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)
    return True


def main(argv=None):
    """python3 atech_catalog.py            what is wrong, if anything
       python3 atech_catalog.py --reference   rewrite ATECH_PRODUCTS.md's table
       python3 atech_catalog.py --cards       what a planner is told of each module"""
    import sys
    argv = sys.argv[1:] if argv is None else argv
    if "--reference" in argv:
        print("ATECH_PRODUCTS.md: %s" % ("rewritten" if write_reference() else "already the records'"))
    if "--cards" in argv:
        for m in offered():
            d = describe(m)
            print("%s (%s)" % (m, get(m, "name")))
            for k in ("what", "use", "needs", "limits"):
                if d[k]:
                    print("    %-7s %s" % (k, d[k]))
    bad = record_problems() + problems() + mirror_problems() + reference_problems()
    for line in bad:
        print("PROBLEM %s" % line)
    if not bad:
        print("ok: %d module records, %d offered, %s" % (len(records()), len(offered()), sources()))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
