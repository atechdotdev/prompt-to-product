"""atech_records - the module records, read (R1787).

Everything this app knows about an Atech module that Atech's own sources do
not say is written once, in agent_kit/modules/<name>.toml (README.md there
says what each key is). This file reads those records and nothing else: it
knows no vendored fact, no SDK and no other module of the kit, so anything
may import it.

    records()            {name: record}, as written
    get(name, path)      one fact by a dotted path: get("screen", "atech.sdk")
    column(path)         {name: value} of every record that has the key;
                         each table the app used to keep is one column
    where(path)          the names whose record has a true value there
    order(key)           a list of names from modules/_order.toml
    record_problems()    what is wrong with the records themselves

atech_catalog.py joins the records with what atech_docs and the Atech SDK
say (is the module sold, its page, its firmware) and is where a caller asks
whether a design may use a module.

WHY A FILE OF ITS OWN. MEASURED 2026-12-11: the reader was first written
into atech_catalog.py while the app was open on the same tree, in the
middle of a person's run. A part of the app that loads late (the manual,
the QA sheet) would then have loaded its new code beside the old
atech_catalog already in memory, which had no column(). A reader under a
name of its own is loaded fresh by whoever needs it.

Plain Python 3.11+ (tomllib), no third-party imports: the tests that run
without FreeCAD have no YAML reader, which is why the records are TOML.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
#: THE ONE PLACE: everything about a module is under this folder.
MODULES = os.path.join(HERE, "modules")
ORDER = "_order"

_CACHE = {}


# ------------------------------------------------------------------ reading
def _toml(path):
    try:
        import tomllib
    except ImportError:                 # Python < 3.11
        try:
            import tomli as tomllib     # type: ignore
        except ImportError:
            raise RuntimeError("reading %s needs Python 3.11 or newer (tomllib)"
                               % os.path.basename(path))
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def _load(folder=None):
    """({module name: its record}, the order file, [what could not be read])
    of a modules folder. A record that cannot be read is left out and
    named, it does not stop the others: these tables are read while the
    app's own files load, and one mistyped quote must not keep the app
    from opening. record_problems() (and so the tests) fail on it."""
    folder = folder or MODULES
    recs, order, bad = {}, {}, []
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".toml"))
    except OSError as exc:
        return {}, {}, ["the module records are missing (%s): %s" % (folder, exc)]
    for n in names:
        key = n[:-5]
        try:
            got = _toml(os.path.join(folder, n))
        except Exception as exc:                       # noqa: BLE001
            bad.append("%s cannot be read: %s" % (n, exc))
            continue
        if key == ORDER:
            order = got
        else:
            recs[key] = got
    return recs, order, bad


def records(refresh=False):
    """{module name: record}: modules/<name>.toml as written, one per module
    this app knows. The name is the module library's (models/presets.yaml).
    Read once; never changed by a caller (take a copy to change one)."""
    if refresh:
        _CACHE.clear()
    if "records" not in _CACHE:
        _CACHE["records"], _CACHE["order"], _CACHE["unread"] = _load()
    return _CACHE["records"]


def order(key):
    """A list of module names from modules/_order.toml: "sheet", "asks",
    "when", "then"."""
    records()
    return list(_CACHE["order"].get(key) or [])


def get(name, path, default=None, recs=None):
    """One fact of one module by a dotted path: get("screen", "atech.sdk").
    `default` when the record, or the key, is not there."""
    cur = (records() if recs is None else recs).get(name)
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def column(path, names=None, recs=None):
    """{module name: value} of every record that HAS the dotted key `path`,
    in the order of `names` (a list, or the name of an order: "asks") or by
    name. The app's old per-module tables are each one column:
    column("atech.sdk"), column("words.asks", "asks")."""
    recs = records() if recs is None else recs
    if isinstance(names, str):
        names = order(names)
    out = {}
    for n in (sorted(recs) if names is None else names):
        v = get(n, path, None, recs)
        if v is not None:
            out[n] = v
    return out


def where(path, recs=None):
    """The module names whose record has a true value at `path`, by name."""
    return tuple(n for n, v in column(path, recs=recs).items() if v)


#: The keys a record may carry, and the ones it must: a mistyped key would
#: otherwise be a fact nobody reads. README.md in modules/ says what each is.
KEYS = {
    "": ("name", "label", "phrase", "hold", "atech", "use", "words", "electrical",
         "check", "plan", "mount", "test", "manual", "model"),
    "atech": ("docs", "sdk", "shop", "shop_name", "coming_soon", "instance"),
    "use": ("does", "needs", "limits"),
    "words": ("asks", "not", "when", "then"),
    "electrical": ("chip", "signal", "i2c", "lines", "supply", "quote", "source",
                   "power_in", "power_name", "peak_ma", "peak_why", "own_supply"),
    "check": ("open", "placed_open", "see_through", "min_open_pct", "sealed"),
    "plan": ("ports", "shaft"),
    "mount": ("aka", "size", "conn", "face", "exposed", "opening"),
    "test": ("do", "expect"),
    "manual": ("what", "trouble", "fix"),
    "model": ("glb", "cells", "offset", "sprite", "sim"),
}
REQUIRED = ("name", "label", "phrase", "atech", "use.needs")


def record_problems(folder=None):
    """What is wrong with the records themselves: a list of sentences."""
    recs, orders, out = _load(folder)
    out = list(out)
    if not recs:
        return out + ["no module records in %s" % (folder or MODULES)]
    for name, r in sorted(recs.items()):
        for top, v in r.items():
            if top not in KEYS[""]:
                out.append("%s.toml: unknown key %r" % (name, top))
            elif isinstance(v, dict):
                for k in v:
                    if k not in KEYS.get(top, ()):
                        out.append("%s.toml: unknown key %s.%s" % (name, top, k))
        for path in REQUIRED:
            if get(name, path, None, recs) in (None, ""):
                out.append("%s.toml: %s is missing" % (name, path))
        if get(name, "atech.sdk", None, recs) and not get(name, "atech.instance", None, recs):
            out.append("%s.toml: it has firmware (atech.sdk) and no atech.instance" % name)
        if get(name, "check.placed_open", None, recs) and not (
                get(name, "check.sealed", None, recs) and get(name, "check.open", None, recs)):
            out.append("%s.toml: check.placed_open needs check.open and check.sealed (what "
                       "a sealed one is called)" % name)
        for k in ("asks", "not", "when", "then"):
            v = get(name, "words." + k, [], recs)
            if not isinstance(v, list) or any(not isinstance(w, str) or not w for w in v):
                out.append("%s.toml: words.%s is not a list of words" % (name, k))
    for path, what in (("atech.instance", "firmware name"), ("atech.docs", "atech_docs page"),
                       ("atech.sdk", "Atech SDK id")):
        seen = {}
        for name, v in column(path, recs=recs).items():
            if v in seen:
                out.append("%s and %s carry the same %s %r" % (seen[v], name, what, v))
            seen[v] = name
    for key in ("sheet", "asks", "when", "then"):
        for n in orders.get(key) or []:
            if n not in recs and n != "timer":
                out.append("%s.toml: %s names %r, which has no record" % (ORDER, key, n))
    for key, path in (("asks", "words.asks"), ("when", "words.when"), ("then", "words.then")):
        for n in sorted(set(column(path, recs=recs)) - set(orders.get(key) or [])):
            out.append("%s.toml has words.%s and is not in %s.toml's %s list: its "
                       "words would never be tried" % (n, key, ORDER, key))
    return out
