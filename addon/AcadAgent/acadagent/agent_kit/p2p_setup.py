"""p2p_setup - what the person chose before the run (R1710).

The New project sheet (acadagent/newproject_ui.py) asks a few things before
anything is sent to the agent: what to make, a working product or just the
shape, the size, the Atech modules, the printer and the material, and
whether the agent asks first. This module is that form as data. The style
is not here: it stays in style.json (atech_style).

    default()            the form a person in a hurry gets
    clean(d)             any input -> a valid form (never raises; unknown
                         keys are dropped)
    problems(d)          plain sentences that stop a start (empty: fine)
    agent_text(d)        the short paragraph the agent reads (BRIEF.md)
    save(d, folder)      <folder>/setup.json, written atomically
    load(folder)         the form, or None when there is none

    d = {
      "v": 1,
      "prompt": "a desk buddy that beeps",
      "mode": "product" | "cad",
      "size": {"kind": "auto" | "pocket" | "hand" | "desk" | "custom",
               "mm": [w, d, h]},           # custom only; 0 = any
      "modules": "auto" | [{"module": "button", "count": 2}],
      "printer": "any" | "a1mini" | ...,    # p2p_printers keys
      "material": "PLA" | "PETG",
      "ask_first": True,
      "references": ["/path/to/picture.png"],
      "from_sheet": True,                  # False: only the mode was set
    }

Python 3.9+, stdlib only: no Qt, no FreeCAD. The chat workspace and the
project file (projects_store.CARRIED) both carry setup.json.
"""
import json
import os
import re

VERSION = 1
FILE = "setup.json"
MAX_BYTES = 64 * 1024
MAX_PROMPT = 4000
MAX_REFERENCES = 8

PRODUCT, CAD = "product", "cad"
MODES = (PRODUCT, CAD)
#: hw_mode's names for the two modes (the app's older switch).
HW_MODE = {PRODUCT: "electronics", CAD: "cad_only"}

AUTO = "auto"
#: size kind -> (plain words, the largest box in mm (w, d, h)). pocket and
#: hand are p2p_brief.SIZE_CLASSES "pocket" and "palm".
SIZE_KINDS = (AUTO, "pocket", "hand", "desk", "custom")
SIZE_CLASSES = {
    "pocket": ("fits in a pocket", (120, 75, 30)),
    "hand": ("fits in a hand", (110, 90, 60)),
    "desk": ("sits on a desk", (300, 300, 300)),
}
#: p2p_brief's class name for each kind (the brief's "size"/"class").
BRIEF_CLASS = {"pocket": "pocket", "hand": "palm", "desk": "desk"}
MM_MIN, MM_MAX = 10, 2000

MATERIALS = ("PLA", "PETG")
ANY_PRINTER = "any"
#: The board's ports (projects/atech_ports.py PORT_ONLY): 14 in all, port 8
#: is the USB-C module's, port 12 takes a button only.
BOARD_PORTS = 14
MAX_COUNT = 12

#: The modules a person may pick, in the order the sheet lists them, with
#: their plain names (models/presets.yaml category "module"; the USB-C
#: module is always fitted, so it is not offered).
MODULE_NAMES = (
    ("button", "Button"),
    ("light", "Light"),
    ("screen", "Screen"),
    ("big_screen", "Big screen"),
    ("speaker", "Speaker"),
    ("microphone", "Microphone"),
    ("knob", "Knob"),
    ("dc_motor", "Motor (wheels, fans)"),
    ("stepper_motor", "Stepper motor"),
    ("distance_sensor", "Distance sensor"),
    ("pir", "Motion sensor"),
    ("orientation", "Tilt and shake sensor"),
    ("temp_humidity", "Temperature and humidity sensor"),
    ("scd40_air_quality", "Air quality (CO2) sensor"),
    ("soil_sensor", "Soil moisture sensor"),
    ("load_cell", "Weight sensor"),
    ("camera", "Camera"),
    ("robot_arm", "Robot arm"),
    ("power_jack", "Power jack (12-24 V)"),
)
_NAMES = dict(MODULE_NAMES)
_KEYS = tuple(k for k, _n in MODULE_NAMES)

HERE = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------- the data
def default():
    """The form with every default: a working product, the agent decides
    the size and the modules, any printer, PLA, ask first."""
    return {"v": VERSION, "prompt": "", "mode": PRODUCT,
            "size": {"kind": AUTO, "mm": [0, 0, 0]}, "modules": AUTO,
            "printer": ANY_PRINTER, "material": "PLA", "ask_first": True,
            "references": [], "from_sheet": True}


def printers():
    """[(key, name, (w, d, h))] of p2p_printers, or [] without it."""
    try:
        import importlib
        import sys
        if HERE not in sys.path:
            sys.path.append(HERE)
        return list(importlib.import_module("p2p_printers").PRINTERS)
    except Exception:                                   # noqa: BLE001
        return []


def printer_keys():
    return [k for k, _n, _b in printers()]


def printer(key):
    """(name, (w, d, h)) of a printer key, or None (also for "any")."""
    for k, n, bed in printers():
        if k == key:
            return n, bed
    return None


def module_name(key):
    """The plain name of a module key ("pir" -> "Motion sensor")."""
    if key == "usbc":
        return "USB-C"
    return _NAMES.get(key) or str(key).replace("_", " ").capitalize()


def _presets_paths():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
    out = []
    env = os.environ.get("ATECH_ARTIFACTS")
    if env:
        out.append(os.path.join(env, "models", "presets.yaml"))
        out.append(os.path.join(env, "presets.yaml"))
    out.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), "data",
                            "models", "presets.yaml"))       # the built app
    out.append(os.path.join(root, "models", "presets.yaml"))  # a checkout
    return out


def library_modules(paths=None):
    """The keys of models/presets.yaml entries with "category: module", or
    None when no presets.yaml is found."""
    for p in paths or _presets_paths():
        try:
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        keys = set()
        for m in re.finditer(r"(?m)^([a-z_0-9]+):\s*\n((?:[ \t]+.*\n?)*)", text):
            if re.search(r"(?m)^\s+category:\s*module\s*$", m.group(2)):
                keys.add(m.group(1))
        return keys
    return None


def catalog(paths=None):
    """[(key, plain name)] the sheet offers: MODULE_NAMES, less any the
    module library here does not have (all of them without a library),
    and less the modules a new design may not use (R1785,
    atech_catalog: Atech makes no such module, does not sell it yet, or
    the SDK has no firmware for it)."""
    have = library_modules(paths)
    out = [(k, n) for k, n in MODULE_NAMES if have is None or k in have]
    try:
        import sys
        if HERE not in sys.path:
            sys.path.append(HERE)
        import atech_catalog
        out = [(k, n) for k, n in out if atech_catalog.is_offered(k)]
    except Exception:                                   # noqa: BLE001
        pass
    return out


def _int(v, lo, hi, fallback):
    try:
        if isinstance(v, bool):
            return fallback
        n = int(round(float(v)))
    except (TypeError, ValueError, OverflowError):
        return fallback
    return max(lo, min(hi, n))


def _size(v):
    out = {"kind": AUTO, "mm": [0, 0, 0]}
    if isinstance(v, str):
        v = {"kind": v}
    if not isinstance(v, dict):
        return out
    kind = v.get("kind")
    if kind not in SIZE_KINDS:
        return out
    out["kind"] = kind
    mm = v.get("mm")
    if kind == "custom" and isinstance(mm, (list, tuple)):
        vals = []
        for x in list(mm)[:3]:
            n = _int(x, 0, MM_MAX, 0)
            vals.append(n if n == 0 or n >= MM_MIN else MM_MIN)
        vals += [0] * (3 - len(vals))
        out["mm"] = vals
        if not any(vals):
            out["kind"] = AUTO
            out["mm"] = [0, 0, 0]
    return out


def _modules(v):
    if not isinstance(v, (list, tuple)):
        return AUTO
    counts = {}
    for item in v:
        if isinstance(item, str):
            item = {"module": item, "count": 1}
        if not isinstance(item, dict):
            continue
        key = item.get("module")
        if not isinstance(key, str) or key not in _KEYS:
            continue
        n = _int(item.get("count", 1), 0, MAX_COUNT, 0)
        if n:
            counts[key] = min(MAX_COUNT, counts.get(key, 0) + n)
    return [{"module": k, "count": counts[k]} for k in _KEYS if k in counts]


def _references(v):
    if not isinstance(v, (list, tuple)):
        return []
    out = []
    for p in v:
        if isinstance(p, str) and p.strip() and p not in out:
            out.append(p.strip())
        if len(out) == MAX_REFERENCES:
            break
    return out


def clean(d):
    """Any value -> a valid form. Missing or bad fields take their default;
    unknown keys are dropped. Never raises."""
    out = default()
    try:
        if not isinstance(d, dict):
            return out
        p = d.get("prompt")
        if isinstance(p, str):
            out["prompt"] = p.strip()[:MAX_PROMPT]
        mode = d.get("mode")
        if mode in MODES:
            out["mode"] = mode
        elif mode in HW_MODE.values():
            out["mode"] = PRODUCT if mode == HW_MODE[PRODUCT] else CAD
        out["size"] = _size(d.get("size"))
        out["modules"] = _modules(d.get("modules"))
        pr = d.get("printer")
        if isinstance(pr, str) and (pr == ANY_PRINTER or pr in printer_keys()):
            out["printer"] = pr
        mat = d.get("material")
        if isinstance(mat, str) and mat.upper() in MATERIALS:
            out["material"] = mat.upper()
        if isinstance(d.get("ask_first"), bool):
            out["ask_first"] = d["ask_first"]
        out["references"] = _references(d.get("references"))
        if isinstance(d.get("from_sheet"), bool):
            out["from_sheet"] = d["from_sheet"]
    except Exception:                                   # noqa: BLE001
        return default()
    return out


def hw_mode(d):
    """"electronics" or "cad_only" (hw_mode's names) for a form."""
    return HW_MODE[clean(d)["mode"]]


def size_mm(d):
    """The largest box [w, d, h] in mm the person allows (None in a place
    means any), or None when the agent decides."""
    s = clean(d)["size"]
    if s["kind"] == AUTO:
        return None
    if s["kind"] == "custom":
        return [v or None for v in s["mm"]]
    return list(SIZE_CLASSES[s["kind"]][1])


def size_words(d):
    """"fits in a pocket (up to 120 x 75 x 30 mm)", "at most 150 x any x
    80 mm", or "" when the agent decides."""
    s = clean(d)["size"]
    mm = size_mm(d)
    if mm is None:
        return ""
    dims = " x ".join("any" if v is None else "%d" % v for v in mm)
    if s["kind"] == "custom":
        return "at most %s mm" % dims
    return "%s (up to %s mm)" % (SIZE_CLASSES[s["kind"]][0], dims)


def module_count(d):
    """The number of modules picked (USB-C not counted); 0 for "auto"."""
    mods = clean(d)["modules"]
    return 0 if mods == AUTO else sum(m["count"] for m in mods)


def problems(d):
    """Plain sentences for what stops this form from starting (empty when
    it may start).

    The ports check is simple on purpose: the board has 14 ports, port 8 is
    the USB-C module's and port 12 takes only a button. Which module goes on
    which port, and modules that need more than one port, are decided later
    by the port solver; this only catches a list that can never fit."""
    out = []
    try:
        c = clean(d)
        if c["mode"] == PRODUCT and c["modules"] != AUTO:
            n = module_count(c)
            buttons = sum(m["count"] for m in c["modules"] if m["module"] == "button")
            others = n - buttons
            free = BOARD_PORTS - 2          # less port 8 (USB-C), port 12 (reset)
            if n > free + 1 or others > free:
                out.append("The board has room for %d modules, and you picked %d. "
                           "Take some away, or let the agent choose."
                           % (free + (1 if buttons else 0), n))
        if c["mode"] == PRODUCT and c["modules"] == []:
            out.append("Pick at least one module, or let the agent choose.")
    except Exception:                                   # noqa: BLE001
        pass
    return out


def _module_list(mods):
    return ", ".join("%s%s" % ("%d x " % m["count"] if m["count"] > 1 else "",
                               module_name(m["module"]).lower())
                     for m in mods)


def lines(d):
    """The person's choices as short sentences (the agent's paragraph and
    BRIEF.md list them)."""
    c = clean(d)
    out = []
    if c["mode"] == CAD:
        out.append("Make the shape only (CAD): no Atech board, no modules, "
                   "no wiring, no firmware.")
    else:
        out.append("Make a working product: the shape with the Atech board, "
                   "modules, wiring and firmware.")
    words = size_words(c)
    out.append("Size: %s." % words if words else "Size: yours to choose.")
    if c["mode"] == PRODUCT:
        if c["modules"] == AUTO:
            out.append("Atech modules: yours to choose.")
        else:
            out.append("Atech modules: %s, plus the USB-C module for power. "
                       "Use these and no others." % _module_list(c["modules"]))
    pr = printer(c["printer"])
    if pr:
        out.append("Printer: %s (bed %s mm). Every printed part must fit it."
                   % (pr[0], " x ".join("%g" % v for v in pr[1])))
    else:
        out.append("Printer: any Bambu Lab printer.")
    out.append("Material: %s." % c["material"])
    if c["references"]:
        out.append("Reference files: %d, attached to the first message."
                   % len(c["references"]))
    return out


def agent_text(d):
    """The short paragraph the agent reads: the person's own choices,
    which are not questions any more."""
    return "\n".join(["THE PERSON'S CHOICES (made before the design started; "
                      "follow them and do not ask about them again):"]
                     + ["- %s" % ln for ln in lines(d)])


# ------------------------------------------------------------- the file
def path(folder):
    return os.path.join(folder, FILE)


def save(d, folder):
    """Write the cleaned form to <folder>/setup.json (a temp file, then
    os.replace). Returns the path, or None when it could not be written."""
    try:
        os.makedirs(folder, exist_ok=True)
        p = path(folder)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(clean(d), fh, indent=2, ensure_ascii=False)
        os.replace(tmp, p)
        return p
    except (OSError, TypeError, ValueError):
        return None


def loads(text):
    """The form in a JSON text, or None."""
    try:
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        if len(text) > MAX_BYTES:
            return None
        data = json.loads(text)
    except (ValueError, UnicodeDecodeError, TypeError):
        return None
    return clean(data) if isinstance(data, dict) else None


def load(folder):
    """The form saved in `folder`, or None (no file, unreadable, too big)."""
    if not folder:
        return None
    try:
        p = path(folder)
        if os.path.getsize(p) > MAX_BYTES:
            return None
        with open(p, encoding="utf-8") as fh:
            return loads(fh.read())
    except OSError:
        return None


if __name__ == "__main__":
    print(agent_text(default()))
