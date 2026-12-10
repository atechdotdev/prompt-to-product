"""atech_catalog - which Atech modules a design may use, and why not (R1785).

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
pushed commit and the SDK at one release, and writes, beside this file,

    atech_sdk_catalog.json   the SDK's catalog (atech_firmware reads it)
    atech_vendor.json        what atech_docs says of each module below,
                             where both came from, and a hash of the
                             catalog (so the two cannot drift apart)

Nothing at run time reads another repository or the network.

OFFERED OR HELD (studio's rule, p2p/catalog.py there)
    A module that fails one of the three, or carries a reason in HOLD, is
    HELD: the New project sheet does not list it, the brief does not pick
    it from a prompt, the planner is not shown it and a plan that names it
    is sent back with the reason. Nothing is deleted: its shape, its
    examples and a design that already has it still open and build.

Plain Python 3.9+, no third-party imports.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, "atech_vendor.json")
USBC = "usbc"

#: CAD module name (models/presets.yaml) -> the id of its module doc in
#: atech_docs (hardware/prototyping_line/modules/*.md, front matter `id`).
#: None: atech_docs has no doc of such a module. THIS APP OWNS THIS TABLE:
#: atech_docs does not know the names the module library gives its shapes.
#: tools/vendor_atech.py stops when an id here is not in atech_docs.
DOCS_ID = {
    "button": "button_module",
    "light": "neopixel_grid",
    "screen": "st7735_tft",
    "big_screen": "st7789_tft",
    "speaker": "speaker",
    "microphone": "microphone",
    "knob": "rotary_encoder_knob",
    "dc_motor": "dc_motor",
    "stepper_motor": "stepper_motor",
    "distance_sensor": "vl53l5cx_distance",
    "orientation": "icm40608_imu",
    "temp_humidity": "aht20_sensor",
    "scd40_air_quality": "scd40_air_quality",
    "soil_sensor": "soil_sensor",
    "camera": "ov5640_camera",
    "robot_arm": "robot_arm",
    "usbc": "usbc",
    "pir": None,
    "load_cell": None,
    "power_jack": None,
}

#: A reason of this app's own to hold a module back ({CAD name: one
#: sentence a person can read}), whatever the three sources say.
HOLD = {}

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

_CACHE = {}


def facts(refresh=False):
    """atech_vendor.json as a dict ({} when it is missing or unreadable:
    then nothing is held for want of a fact, and problems() says so)."""
    if refresh:
        _CACHE.clear()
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

    snapshot: the path of atech_sdk_catalog.json (default: beside this
    file)."""
    import hashlib
    import re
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
    snapshot = snapshot or os.path.join(HERE, "atech_sdk_catalog.json")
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
