"""p2p_plan - the product plan: what the product is made of, before any
geometry (R1720).

A design used to start as code: the agent placed modules, routed cables and
split parts inside model.py, and everything the app knew about the product
it read back from the finished model. A wrong port, a part nothing held or
a cable twice as long as the real one was found late, or never.

The plan is the product as DATA, written first (by the agent, from the
person's request and choices), checked here, shown to the person, and then
binding for the build:

    plan = {
      "v": 1, "name": "Explorer car", "summary": "...", "mode": "product",
      "size_mm": [220, 140, 80] | None,
      "modules": [   # the electronics; the board itself is implied
        {"id": "motor_rl", "module": "dc_motor", "does": "drives the rear
         left wheel", "where": "rear left, shaft out to the side",
         "link": "board" | "cable", "ports": [9] | [], "part": "chassis"}],
      "behaviours": [{"when": "...", "then": "...", "uses": ["motor_rl"]}],
      "parts": [     # the tree: an "assembly" groups parts, a part is made
        {"id": "chassis", "name": "Chassis", "kind": "printed",
         "parent": None, "count": 1, "does": "carries the board"}],
      "joints": [    # how two things hold together, or move
        {"a": "body", "b": "chassis", "type": "screws", "note": "4 x M3"}],
      "assembly": ["chassis", "board", "motor_rl", "body", "wheel_rl"],
    }

This is the graph of the product: the tree of parts, the modules hanging on
the parts that hold them, and the joints between them. From it follow, in
code and not in the agent's head:

    clean(d)             the plan in its canonical form (never raises)
    assign_ports(plan)   every module on ports the board and the SDK allow
    problems(plan)       what is wrong, each with how to fix it
    agent_text(plan)     the paragraph the build agent is bound by
    markdown(plan)       the plan for a person
    to_atech(plan)       the shape atech_wiring / atech_electrical read
    compare(plan, built) what model.py built against the plan (./check)
    assembly_steps(plan) the order of assembly in sentences

RULES THIS FILE OWNS
    Ports: the board's rules (atech_wiring.port_rule: 8 is USB-C, 12 the
    reset button) and the SDK's (atech_firmware.issues: interfaces, pairs).
    Power: a product has the USB-C module, on port 8. The plan adds it.
    Cables: the Atech ribbon is a stock part. CABLE_STOCK_MM lists the
    lengths that exist (one today: about 80 mm, not production ready -
    Julius, 2026-12-09). A module "by cable" must sit where such a cable
    reaches; the measuring is ./check's (the route in the model), the rule
    and its number are here.
    Structure: every part and module is joined to the rest, and can be put
    in its place in the order the plan gives.

Plain Python 3.9+, standard library only (no FreeCAD, no Qt): the app, the
agent's ./check, the eval harness and the tests all read it.
"""
import json
import os
import re

try:
    import atech_records
except ImportError:                     # loaded by its path: the kit is not on sys.path yet
    import sys as _sys
    _sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import atech_records

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN_FILE = "plan.json"
VERSION = 1

PRODUCT, CAD = "product", "cad"
BOARD_ID = "board"
USBC = "usbc"
USBC_ID = "power"
USBC_PORT = 8
RESET_PORT = 12
#: The ports a module slides into from the board's ends, not its sides
#: (docs/ATECH_ASSEMBLY.md).
END_PORTS = (7, 8)

#: Stock lengths of the Atech ribbon cable, mm. ONE PLACE: ./check, the
#: parts list and the agent's text read it from here.
CABLE_STOCK_MM = (80,)
#: What a routed cable may use of its stock length: the rest is slack for
#: plugging it in and for a route that is never as tidy as drawn.
CABLE_USABLE = 0.9

LINKS = ("board", "cable")
KINDS = ("assembly", "printed", "bought")
#: joint type -> (words for a person, True when the two parts move)
JOINTS = {
    "screws": ("screwed together", False),
    "snap": ("snapped together", False),
    "press": ("pressed together", False),
    "slot": ("slid into a slot", False),
    "clip": ("held by a clip", False),
    "glue": ("glued", False),
    "magnet": ("held by magnets", False),
    "thread": ("screwed on by its own thread", False),
    "rests": ("resting in place", False),
    "hinge": ("on a hinge", True),
    "slider": ("sliding", True),
    "axle": ("turning freely on an axle", True),
    "shaft": ("driven on a motor's shaft", True),
}
#: joints that hold nothing by themselves: fine for a tray, not for a lid
#: the product is carried by
LOOSE_JOINTS = ("rests",)
#: modules with a shaft a "shaft" joint can drive (`plan.shaft` in the
#: module's record, agent_kit/modules/<name>.toml)
SHAFT_MODULES = atech_records.where("plan.shaft")

#: how many ports a module takes when the SDK catalog at hand has no entry
#: for it (`plan.ports` in its record).
EXTRA_SIZE = atech_records.column("plan.ports")
MAX_MODULES = 14
#: R1749: the most modules a plan may put on cables. MEASURED 2026-12-09,
#: the first whole-product run ("I want a car"): the planner cabled six
#: modules, both motors and a two-port speaker among them, and the builder
#: spent 18 minutes of its first stage moving them about without getting
#: every ribbon inside the 72 mm reach. The board's ports are what the
#: modules are made for; a cable is for the few whose job is elsewhere.
MAX_CABLED = 4
#: R1749: the ports that face each other across the board (same place
#: along its length, opposite long sides): two motors plugged into such a
#: pair have their shafts on one line, pointing out to the two sides. In
#: the order they are given out. 4 and 12 are not a pair to use: port 12
#: is the reset port.
MIRROR_PORTS = ((2, 10), (5, 13), (3, 11), (1, 9), (6, 14))
#: R1756: the pairs of ports a two-port module really seats on. The
#: sockets of ports 3, 4 and 5 stand 0.05 to 0.10 mm off their row in the
#: board's model (atech_ports' card: "real board or export artefact; pairs
#: across them can fail"), and the port check fails a module that spans two
#: sockets not in line. MEASURED 2026-12-09 with atech_ports.check, each
#: two-port module (speaker, screen, microphone, knob, big_screen, camera,
#: stepper_motor) alone on each pair of neighbours: 1+2, 4+5, 9+10, 10+11
#: and 13+14 pass for all seven; 2+3, 3+4 and 5+6 fail "seated" for all
#: seven. The plan gave a car's speaker 3+4 and the builder had to find
#: this out by failing.
PAIRS_THAT_SEAT = ((1, 2), (4, 5), (9, 10), (10, 11), (13, 14))
#: Ways of seating the two-port modules that are looked at, at most (a
#: plan with more two-port modules than the board has pairs for).
SEAT_TRIES = 4000
MAX_PARTS = 60
ERROR, WARNING = "error", "warning"


# ------------------------------------------------------------ the catalog
def _kit(name):
    import sys
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return __import__(name)


def _catalog():
    try:
        return _kit("atech_firmware").catalog() or {}
    except Exception:                                   # noqa: BLE001
        return {}


def _board(cat=None):
    cat = cat if cat is not None else _catalog()
    b = (cat.get("boards") or {}).get("14port") or {}
    ports = sorted(int(p) for p in (b.get("ports") or {}))
    if not ports:                    # no catalog: the board as the CAD has it
        ports = [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 13, 14]
        near = [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (9, 10), (10, 11), (13, 14)]
        iface = {}
    else:
        near = sorted(tuple(int(x) for x in q) for q in b.get("adjacent") or ())
        iface = {int(p): set(v) for p, v in (b.get("ports") or {}).items()}
    # "pairs": where a two-port module may go (neighbours it seats on);
    # "adjacent": every pair of neighbours
    seat = [q for q in near if q in PAIRS_THAT_SEAT]
    return {"ports": ports, "pairs": seat or near, "adjacent": near, "iface": iface}


def module_spec(module, cat=None):
    """{"size", "interface" or None, "sdk" (id or None), "known"} of a CAD
    module name."""
    cat = cat if cat is not None else _catalog()
    try:
        sdk_ids = _kit("atech_firmware").SDK_ID
    except Exception:                                   # noqa: BLE001
        sdk_ids = {}
    sid = sdk_ids.get(module)
    spec = (cat.get("modules") or {}).get(sid) if sid else None
    if spec:
        return {"size": int(spec.get("size") or 1),
                "interface": spec.get("interface"), "sdk": sid, "known": True}
    if module in EXTRA_SIZE or module in sdk_ids:
        return {"size": EXTRA_SIZE.get(module, 1), "interface": None,
                "sdk": None, "known": True}
    return {"size": 1, "interface": None, "sdk": None, "known": False}


def known_modules():
    """CAD module names a plan may use: the modules the firmware map
    knows (atech_firmware.SDK_ID), the power modules included. Not every
    mesh in the library: a wheel or the board itself is not a module."""
    names = set()
    try:
        names |= set(_kit("atech_firmware").SDK_ID)
    except Exception:                                   # noqa: BLE001
        pass
    return sorted(names | set(EXTRA_SIZE))


def why_held(module):
    """R1785: why a new design may not use `module` (atech_catalog), or ""
    when it may."""
    try:
        return _kit("atech_catalog").why(module)
    except Exception:                                   # noqa: BLE001
        return ""


def offered_modules():
    """The CAD module names a plan may use NOW: known_modules() less the
    ones that are held (why_held)."""
    return [m for m in known_modules() if not why_held(m)]


def cable_reach_mm():
    """The longest route a cabled module's ribbon may take in the model."""
    return round(max(CABLE_STOCK_MM) * CABLE_USABLE, 1)


def cable_for(route_mm):
    """The stock cable for a route of `route_mm`, or None when none is long
    enough."""
    for stock in sorted(CABLE_STOCK_MM):
        if route_mm <= stock * CABLE_USABLE + 1e-9:
            return stock
    return None


# ----------------------------------------------------------------- clean
_ID = re.compile(r"[^a-z0-9_]+")


def _id(text, fallback=""):
    s = _ID.sub("_", str(text or "").strip().lower()).strip("_")
    return s[:40] or fallback


def _text(v, n=240):
    if v is None:
        return ""
    return " ".join(str(v).split())[:n]


def _ports(v):
    out = []
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = [v]
    for p in v if isinstance(v, (list, tuple)) else ():
        try:
            n = int(p)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= 14 and n not in out:
            out.append(n)
    return sorted(out)[:2]


def norm_label(text):
    """A name as model.py labels and the plan agree on it: "Body shell",
    "Body_Shell" and "body-shell" are one part."""
    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())


def _fastener(label):
    try:
        import atech_assembly
        return bool(atech_assembly.FASTENER.search(label))
    except ImportError:
        return False


def bodies_of_parts(plan, labels):
    """{part id: [labels]}: which of the bodies model.py drew (their
    labels) is which part of the plan. A body is a part's when its label
    is the part's name ("Ball keeper": Ball_Keeper, and Wheel_1, Wheel_2
    for a part there are several of). R1789: a part that is still without
    a body then takes the ones named by its id, or by its name without
    what stands in brackets - "Caster_Ball" for the part caster_ball,
    "Caster ball (16 mm steel ball)". MEASURED: that ball was "a body
    the plan does not list", so the plan's place for it (before the ring
    that keeps it in) was lost and it went on last, through the ring.
    Groups ("assembly") have no body."""
    norm = [(lab, norm_label(lab)) for lab in labels]
    taken, out = set(), {}

    def fits(text, want):
        return bool(want) and (text == want or (
            text.startswith(want) and text[len(want):].isdigit()))
    parts = [p for p in clean(plan)["parts"] if p["kind"] != "assembly"]
    for p in parts:
        want = norm_label(p["name"])
        out[p["id"]] = [lab for lab, text in norm if fits(text, want)]
        taken.update(out[p["id"]])
    for p in parts:
        if out[p["id"]]:
            continue
        wants = {norm_label(p["id"]), norm_label(re.sub(r"\(.*?\)", " ", p["name"]))}
        # ... but not the fasteners: Screw_1 stays what it is, a screw
        # that goes in last along its own length, whatever the plan calls
        # its bag of them
        out[p["id"]] = [lab for lab, text in norm if lab not in taken
                        and not _fastener(lab) and any(fits(text, w) for w in wants)]
        taken.update(out[p["id"]])
    return out


def label_for(name):
    """The label model.py gives the part named `name`: Body_Shell."""
    words = re.findall(r"[A-Za-z0-9]+", str(name or ""))
    return "_".join(w[:1].upper() + w[1:] for w in words) or "Part"


def clean(d):
    """The plan in its canonical form. Never raises: what it cannot read
    it leaves out, and problems() says what is then missing."""
    d = d if isinstance(d, dict) else {}
    mode = CAD if str(d.get("mode") or "").lower() in (CAD, "cad_only", "shape") \
        else PRODUCT
    out = {"v": VERSION, "name": _text(d.get("name"), 60),
           "summary": _text(d.get("summary"), 400), "mode": mode,
           "size_mm": None, "modules": [], "behaviours": [], "parts": [],
           "joints": [], "assembly": []}
    size = d.get("size_mm")
    if isinstance(size, (list, tuple)) and len(size) == 3:
        try:
            vals = [round(float(x), 1) for x in size]
            if all(1.0 <= x <= 2000.0 for x in vals):
                out["size_mm"] = vals
        except (TypeError, ValueError):
            pass
    seen = {BOARD_ID}
    # parts first: modules name the part that holds them
    for raw in (d.get("parts") or [])[:MAX_PARTS] if isinstance(d.get("parts"), list) else ():
        if not isinstance(raw, dict):
            continue
        name = _text(raw.get("name") or raw.get("id"), 60)
        pid = _id(raw.get("id") or name)
        if not pid or pid in seen:
            continue
        seen.add(pid)
        kind = str(raw.get("kind") or "printed").lower()
        try:
            count = max(1, min(64, int(raw.get("count") or 1)))
        except (TypeError, ValueError):
            count = 1
        out["parts"].append({
            "id": pid, "name": name or pid, "kind": kind if kind in KINDS else "printed",
            "parent": _id(raw.get("parent")) or None, "count": count,
            "does": _text(raw.get("does") or raw.get("note"))})
    part_ids = {p["id"] for p in out["parts"]}
    for p in out["parts"]:
        if p["parent"] not in part_ids or p["parent"] == p["id"]:
            p["parent"] = None
    if mode == PRODUCT:
        for raw in (d.get("modules") or [])[:MAX_MODULES] \
                if isinstance(d.get("modules"), list) else ():
            if not isinstance(raw, dict):
                continue
            module = _id(raw.get("module"))
            if not module:
                continue
            mid = _id(raw.get("id") or module)
            base, n = mid, 2
            while mid in seen:
                mid = "%s_%d" % (base, n)
                n += 1
            seen.add(mid)
            link = str(raw.get("link") or "").lower()
            out["modules"].append({
                "id": mid, "module": module, "does": _text(raw.get("does")),
                "where": _text(raw.get("where")),
                "link": link if link in LINKS else "board",
                "ports": _ports(raw.get("ports") if raw.get("ports") is not None
                                else raw.get("port")),
                "part": _id(raw.get("part")) or None})
    ids = seen
    for raw in d.get("behaviours") or [] if isinstance(d.get("behaviours"), list) else ():
        if not isinstance(raw, dict):
            continue
        when, then = _text(raw.get("when")), _text(raw.get("then"))
        if when or then:
            uses = [_id(u) for u in raw.get("uses") or []
                    if isinstance(raw.get("uses"), list)]
            out["behaviours"].append({"when": when, "then": then,
                                      "uses": [u for u in uses if u in ids]})
    for raw in d.get("joints") or [] if isinstance(d.get("joints"), list) else ():
        if not isinstance(raw, dict):
            continue
        a, b = _id(raw.get("a")), _id(raw.get("b"))
        kind = str(raw.get("type") or "").lower()
        if a and b and a != b:
            out["joints"].append({"a": a, "b": b, "type": kind,
                                  "note": _text(raw.get("note"))})
    order = []
    for x in d.get("assembly") or [] if isinstance(d.get("assembly"), list) else ():
        x = _id(x)
        if x and x not in order:
            order.append(x)
    out["assembly"] = order
    return out


def save(plan, folder):
    path = os.path.join(folder, PLAN_FILE)
    tmp = path + ".tmp"
    for p in (path, tmp):
        if os.path.islink(p):
            os.unlink(p)
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(clean(plan), fh, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return path


def load(folder):
    """The cleaned plan in `folder`, or None. Never through a link."""
    path = os.path.join(folder, PLAN_FILE)
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return None
    return clean(got) if isinstance(got, dict) else None


# ----------------------------------------------------------------- ports
def with_power(plan):
    """The plan with the USB-C module (a product is powered; port 8 is its
    port). A copy; a plan that has one keeps it."""
    plan = clean(plan)
    if plan["mode"] != PRODUCT:
        return plan
    for m in plan["modules"]:
        if m["module"] == USBC:
            return plan
    ids = {m["id"] for m in plan["modules"]} | {p["id"] for p in plan["parts"]}
    mid = USBC_ID if USBC_ID not in ids else "usbc_power"
    holder = next((m["part"] for m in plan["modules"] if m["part"]), None)
    plan["modules"].append({"id": mid, "module": USBC,
                            "does": "brings power in, and is where the code is loaded",
                            "where": "on the board's USB-C port, reachable from outside",
                            "link": "board", "ports": [USBC_PORT], "part": holder})
    return plan


def _port_ok(module, ports, board, cat):
    """None when `module` may sit on `ports`, else why not (a sentence)."""
    try:
        why = _kit("atech_wiring").port_rule(module, ports)
    except Exception:                                   # noqa: BLE001
        why = None
    if why:
        return why
    spec = module_spec(module, cat)
    if len(ports) != spec["size"]:
        return "it takes %d port%s" % (spec["size"], "" if spec["size"] == 1 else "s")
    for p in ports:
        if p not in board["ports"] and not (module == USBC and p == USBC_PORT) \
                and not (module == "button" and p == RESET_PORT):
            return "port %d takes no module" % p
    if spec["size"] == 2 and tuple(ports) not in board["pairs"]:
        if tuple(ports) in (board.get("adjacent") or ()):
            return ("a two-port module does not seat on ports %d and %d (their "
                    "sockets are not in line on this board); it seats on %s" % (
                        ports[0], ports[1],
                        ", ".join("%d+%d" % q for q in board["pairs"])))
        return "ports %d and %d are not next to each other" % tuple(ports)
    need = spec["interface"]
    if need:
        for p in ports:
            iface = set(board["iface"].get(p) or ())
            if not iface:
                continue
            if need == "gpio":
                iface |= {"gpio", "digital"}
            if need not in iface:
                return "port %d cannot do what it needs (%s)" % (p, need)
    return None


def _choices(module, board, cat):
    """Every port set `module` may take, in port order."""
    spec = module_spec(module, cat)
    if module == USBC:
        return [(USBC_PORT,)]
    cands = [tuple(q) for q in board["pairs"]] if spec["size"] == 2 \
        else [(p,) for p in board["ports"]]
    return [c for c in cands if _port_ok(module, list(c), board, cat) is None]


def assign_ports(plan, cat=None):
    """(plan, changes): every module on ports it may use, no port twice.

    A module that asks for ports it may have keeps them: where a module
    sits on the board decides which way it sticks out, and that is the
    designer's choice. A module with no ports, with ports it may not use,
    or with a port another module already has, is given free ones - the
    modules with the fewest choices first, by search, so a fit is found
    whenever one exists. `changes`: sentences on what was assigned or
    moved. A module that cannot be placed keeps "ports": [] and problems()
    names it."""
    plan = with_power(plan)
    if plan["mode"] != PRODUCT:
        return plan, []
    cat = cat if cat is not None else _catalog()
    board = _board(cat)
    changes, taken = [], {}
    fixed, loose = [], []
    for m in plan["modules"]:
        want = list(m["ports"])
        if want and _port_ok(m["module"], want, board, cat) is None \
                and not any(p in taken for p in want):
            for p in want:
                taken[p] = m["id"]
            fixed.append(m)
        else:
            loose.append(m)
    # R1749: motors plugged into the board go on ports that face each
    # other, two by two, so a pair of driven wheels shares one axis
    paired = _mirror_motors(loose, taken, board, cat)
    for a, b, pa, pb in paired:
        changes.append("%s and %s given ports %d and %d, opposite each other across "
                       "the board: their shafts are on one line" % (
                           a["id"], b["id"], pa, pb))
        loose = [m for m in loose if m is not a and m is not b]
    options = {m["id"]: _choices(m["module"], board, cat) for m in loose}
    got = _seat(loose, options, set(taken))
    for m in loose:
        new = got.get(m["id"], [])
        old = list(m["ports"])
        if new and old and new != old:
            changes.append("%s moved from port %s to port %s (%s)" % (
                m["id"], _port_words(old), _port_words(new),
                _port_ok(m["module"], old, board, cat) or "the port was taken"))
        elif new and not old:
            changes.append("%s given port %s" % (m["id"], _port_words(new)))
        m["ports"] = new
    return plan, changes


def _mirror_motors(loose, taken, board, cat):
    """Give the plugged-in dc_motors among `loose` that asked for no port
    ports that face each other (MIRROR_PORTS), two by two, in plan order.
    `taken` gains them; the modules get their "ports". Returns
    [(module a, module b, port a, port b)]. An odd motor is left to the
    general search."""
    motors = [m for m in loose if m["module"] == "dc_motor" and m["link"] == "board"
              and not m["ports"]]
    out = []
    while len(motors) >= 2:
        a, b = motors[0], motors[1]
        pair = next(((pa, pb) for pa, pb in MIRROR_PORTS
                     if pa not in taken and pb not in taken
                     and _port_ok("dc_motor", [pa], board, cat) is None
                     and _port_ok("dc_motor", [pb], board, cat) is None), None)
        if pair is None:
            break
        a["ports"], b["ports"] = [pair[0]], [pair[1]]
        taken[pair[0]], taken[pair[1]] = a["id"], b["id"]
        out.append((a, b, pair[0], pair[1]))
        motors = motors[2:]
    return out


def _match(singles, options, used):
    """Most single-port modules on a free port each (augmenting paths):
    {module id: port}. Polynomial, whatever the modules are."""
    port_of, owner = {}, {}

    def grow(mid, seen):
        for (p,) in options[mid]:
            if p in used or p in seen:
                continue
            seen.add(p)
            if p not in owner or grow(owner[p], seen):
                owner[p] = mid
                port_of[mid] = p
                return True
        return False
    for mid in sorted(singles, key=lambda i: (len(options[i]), i)):
        grow(mid, set())
    return port_of


def _seat(loose, options, taken):
    """{module id: [ports]} for as many of `loose` as fit beside the
    `taken` ports: every way of giving the two-port modules a pair is
    tried (there are at most five pairs that do not share a port), and for
    each the one-port modules are matched to the ports left. The first
    way that seats everything wins; else the one that seats the most."""
    doubles = sorted((m["id"] for m in loose
                      if any(len(c) == 2 for c in options[m["id"]])),
                     key=lambda i: (len(options[i]), i))
    singles = [m["id"] for m in loose if m["id"] not in doubles]
    best = [None, -1]
    tries = [0]

    def finish(pairs, used):
        tries[0] += 1
        if tries[0] > SEAT_TRIES:
            return True                 # enough looked at: the best so far
        port_of = _match(singles, options, used)
        got = dict(pairs)
        got.update({mid: [p] for mid, p in port_of.items()})
        if len(got) > best[1]:
            best[0], best[1] = got, len(got)
        return len(got) == len(loose)

    def place(i, pairs, used):
        if i == len(doubles):
            return finish(pairs, used)
        mid = doubles[i]
        for c in options[mid]:
            if any(p in used for p in c):
                continue
            pairs[mid] = list(c)
            if place(i + 1, pairs, used | set(c)):
                return True
            del pairs[mid]
        # this one cannot be seated beside the others: go on without it
        return place(i + 1, pairs, used)
    place(0, {}, set(taken))
    return best[0] or {}


def _port_words(ports):
    return "+".join(str(p) for p in ports) if ports else "none"


# -------------------------------------------------------------- problems
def _p(level, where, text, fix=""):
    return {"level": level, "where": where, "text": text, "fix": fix}


def nodes(plan):
    """Everything that is put together: {id: ("part" | "module" | "board",
    record)}; assemblies (groups) are not nodes."""
    out = {}
    if plan["mode"] == PRODUCT:
        out[BOARD_ID] = ("board", {"id": BOARD_ID, "name": "Atech board"})
    for p in plan["parts"]:
        if p["kind"] != "assembly":
            out[p["id"]] = ("part", p)
    for m in plan["modules"]:
        out[m["id"]] = ("module", m)
    return out


def edges(plan):
    """[(a, b, type)]: the joints, each module to the part that holds it
    and to the board, and the board to its holder."""
    ns = nodes(plan)
    out = [(j["a"], j["b"], j["type"]) for j in plan["joints"]
           if j["a"] in ns and j["b"] in ns]
    for m in plan["modules"]:
        if m["part"] in ns:
            out.append((m["part"], m["id"], "holds"))
        if BOARD_ID in ns:
            out.append((BOARD_ID, m["id"], m["link"]))
    return out


def problems(plan, cat=None):
    """What is wrong with the plan: [{"level": "error" | "warning",
    "where", "text", "fix"}]. Errors stop the build; a warning is shown.
    Run on assign_ports()'s plan."""
    plan = clean(plan)
    cat = cat if cat is not None else _catalog()
    out = []
    if not plan["name"]:
        out.append(_p(WARNING, "name", "The plan has no name.",
                      "Give the product a short name."))
    ns = nodes(plan)
    parts = [p for p in plan["parts"] if p["kind"] != "assembly"]
    if not [p for p in parts if p["kind"] == "printed"]:
        out.append(_p(ERROR, "parts", "The plan has no printed part.",
                      "List the parts to print, each with an id and a name."))
    known = set(known_modules())
    board = _board(cat)
    if plan["mode"] == PRODUCT:
        mods = plan["modules"]
        if not [m for m in mods if m["module"] != USBC]:
            out.append(_p(ERROR, "modules", "A working product needs at least "
                          "one Atech module besides power.",
                          "Add the modules that make it work, or make it a shape only."))
        if not [m for m in mods if m["module"] == USBC]:
            out.append(_p(ERROR, "modules", "Nothing powers the board.",
                          "Add the USB-C module (port 8)."))
        taken = {}
        offered = offered_modules()
        for m in mods:
            if m["module"] not in known:
                out.append(_p(ERROR, m["id"], "There is no Atech module called "
                              "\"%s\"." % m["module"],
                              "Use one of: %s." % ", ".join(offered)))
                continue
            held = why_held(m["module"])
            if held:
                # R1785: a part nobody can buy makes a product nobody can
                # make. "held": errors() leaves it out - a plan is accepted
                # or sent back when it is made, not while a design that was
                # accepted with the module is being built.
                out.append(dict(_p(
                    ERROR, m["id"], "The module \"%s\" (%s) cannot be used: %s."
                    % (m["module"], m["id"], held),
                    "Do its job with one of: %s. If none can, leave it out "
                    "and say in the summary what the product then cannot do."
                    % ", ".join(x for x in offered if x != USBC)), held=True))
            if not m["ports"]:
                out.append(_p(ERROR, m["id"], "No port is free for %s (%s)." % (
                    m["id"], m["module"]),
                    "Take a module away: the board has %d ports for modules, "
                    "and some modules take two." % len(board["ports"])))
                continue
            why = _port_ok(m["module"], m["ports"], board, cat)
            if why:
                out.append(_p(ERROR, m["id"], "%s cannot use port %s: %s." % (
                    m["id"], _port_words(m["ports"]), why.rstrip(".")),
                    "Ports it may use: %s." % (", ".join(
                        _port_words(c) for c in _choices(m["module"], board, cat))
                        or "none")))
            for p in m["ports"]:
                if p in taken:
                    out.append(_p(ERROR, m["id"], "Port %d is used by both %s "
                                  "and %s." % (p, taken[p], m["id"]),
                                  "Give one of them another port."))
                taken[p] = m["id"]
            if not m["part"]:
                out.append(_p(ERROR, m["id"], "Nothing holds %s." % m["id"],
                              "Say which part it sits in (\"part\")."))
            elif m["part"] not in ns or ns[m["part"]][0] != "part":
                out.append(_p(ERROR, m["id"], "%s is held by \"%s\", which is "
                              "not a part of the plan." % (m["id"], m["part"]),
                              "Name a printed part from the parts list."))
            if m["link"] == "cable" and m["module"] == USBC:
                out.append(_p(ERROR, m["id"], "The USB-C module plugs straight "
                              "into port 8; it has no cable.",
                              "Set its link to \"board\" and bring port 8 to an "
                              "outside wall."))
            elif m["link"] == "cable" and module_spec(m["module"], cat)["size"] == 2:
                # R1749
                out.append(_p(ERROR, m["id"], "%s (%s) takes two ports, so on a "
                              "cable it needs two ribbons side by side, which "
                              "seldom find a way." % (m["id"], m["module"]),
                              "Plug it into the board (\"link\": \"board\") and "
                              "put the board where this module does its job."))
            elif m["link"] == "cable" and m["module"] in SHAFT_MODULES:
                out.append(_p(WARNING, m["id"], "%s is a motor on a cable: it "
                              "then needs a holder strong enough to take what it "
                              "drives." % m["id"],
                              "A motor plugged into the board is held by the "
                              "board's cradle and a saddle."))
        cabled = [m["id"] for m in plan["modules"] if m["link"] == "cable"]
        if len(cabled) > MAX_CABLED:
            out.append(_p(ERROR, "modules", "%d modules are on cables (%s); a "
                          "product takes %d at most." % (
                              len(cabled), ", ".join(cabled), MAX_CABLED),
                          "Plug the others into the board: put the board where "
                          "most of the modules do their job, and keep cables "
                          "for the few whose job is elsewhere."))
        out += _power_problems(plan, cat)
    elif plan["modules"]:
        out.append(_p(WARNING, "modules", "A shape-only plan lists modules; "
                      "they are ignored.", ""))
    # joints
    for j in plan["joints"]:
        for end in (j["a"], j["b"]):
            if end not in ns:
                out.append(_p(ERROR, "joints", "A joint names \"%s\", which is "
                              "not in the plan." % end,
                              "Use the ids of the parts and modules."))
        if j["type"] not in JOINTS:
            out.append(_p(ERROR, "joints", "\"%s\" between %s and %s is not a "
                          "kind of joint." % (j["type"], j["a"], j["b"]),
                          "Use one of: %s." % ", ".join(sorted(JOINTS))))
        elif j["type"] == "shaft":
            ends = [ns[e] for e in (j["a"], j["b"]) if e in ns]
            if not any(k == "module" and r["module"] in SHAFT_MODULES
                       for k, r in ends):
                out.append(_p(ERROR, "joints", "The shaft joint between %s and "
                              "%s has no motor." % (j["a"], j["b"]),
                              "One end of a shaft joint is a motor module "
                              "(%s)." % ", ".join(SHAFT_MODULES)))
    # everything hangs together
    if ns:
        root = BOARD_ID if BOARD_ID in ns else next(
            (p["id"] for p in parts if p["kind"] == "printed"), next(iter(ns)))
        near = {}
        for a, b, _t in edges(plan):
            near.setdefault(a, set()).add(b)
            near.setdefault(b, set()).add(a)
        seen, todo = {root}, [root]
        while todo:
            for nb in near.get(todo.pop(), ()):
                if nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
        for nid in sorted(set(ns) - seen):
            out.append(_p(ERROR, nid, "%s is not joined to the rest of the "
                          "product." % _name(ns, nid),
                          "Add a joint that says how it is held (%s)."
                          % ", ".join(sorted(JOINTS))))
        if BOARD_ID in ns and not any(
                BOARD_ID in (a, b) and ns.get(a if b == BOARD_ID else b, ("",))[0] == "part"
                for a, b, _t in edges(plan)):
            out.append(_p(ERROR, BOARD_ID, "Nothing holds the Atech board.",
                          "Add a joint between \"board\" and the part that "
                          "carries it (for example type \"slot\" or \"clip\")."))
    # only loose joints on a part
    for p in parts:
        mine = [j["type"] for j in plan["joints"] if p["id"] in (j["a"], j["b"])]
        if mine and all(t in LOOSE_JOINTS for t in mine):
            out.append(_p(WARNING, p["id"], "\"%s\" only rests in place: it "
                          "falls off when the product is turned over." % p["name"],
                          "Give it a snap, screws, a slot or magnets, unless "
                          "it is meant to lift off."))
    out += _order_problems(plan, ns)
    return out


def _name(ns, nid):
    kind, rec = ns.get(nid, ("", {}))
    if kind == "module":
        return "%s (%s)" % (nid, rec.get("module"))
    return rec.get("name") or nid


def _power_problems(plan, cat):
    out = []
    try:
        E = _kit("atech_electrical")
        r = E.analyse(atech=to_atech(plan), cat=cat or None)
    except Exception:                                   # noqa: BLE001
        return out
    b = r.get("budget") or {}
    if b.get("status") == "over":
        out.append(_p(ERROR, "power", "The modules need about %d mA and the "
                      "supply gives %d mA." % (b.get("total_ma") or 0,
                                               b.get("supply_ma") or 0),
                      "Take a module away, or plan a stronger supply."))
    elif b.get("status") == "tight":
        out.append(_p(WARNING, "power", "The modules need about %d mA of the "
                      "supply's %d mA: little room is left." % (
                          b.get("total_ma") or 0, b.get("supply_ma") or 0), ""))
    for rule in r.get("rules") or []:
        if rule.get("level") != "error":
            continue
        text = _text(rule.get("text"), 300)
        if any(text in p["text"] or p["text"] in text for p in out):
            continue
        out.append(_p(ERROR, "electrical", text, _text(rule.get("fix"), 300)))
    return out


def full_order(plan):
    """The assembly order with everything in it: the plan's own order,
    then whatever it left out (board, parts, modules) in a buildable
    order - each after something it is joined to."""
    ns = nodes(plan)
    order = [x for x in plan["assembly"] if x in ns]
    near = {}
    for a, b, _t in edges(plan):
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    left = [n for n in ns if n not in order]
    rank = {"part": 0, "board": 1, "module": 2}
    left.sort(key=lambda n: (rank[ns[n][0]], n))
    mods = {m["id"]: m for m in plan["modules"]}
    late = [n for n in left if ns[n][0] == "module"]
    left = [n for n in left if n not in late]
    while left:
        pick = next((n for n in left if not order or near.get(n, set()) & set(order)),
                    left[0])
        order.append(pick)
        left.remove(pick)
    # R1755: a module the order leaves out goes on where it can: one that
    # plugs into the board right after the board (and the modules already
    # there), one on a cable after the board and the part that holds it.
    # MEASURED: the USB-C module, which the planner never lists, was put
    # last - after the body that closes the product - and the assembly
    # check rightly said it could not get in.
    for n in late:
        m = mods.get(n) or {}
        after = [BOARD_ID] + ([m.get("part")] if m.get("link") == "cable" else [])
        at = [order.index(a) for a in after if a in order]
        pos = max(at) + 1 if at else len(order)
        while pos < len(order) and ns[order[pos]][0] == "module" \
                and (mods.get(order[pos]) or {}).get("link") == "board":
            pos += 1
        order.insert(pos, n)
    return order


def fitted_first(order, i, near, ns):
    """R1789: the part that order[i] is fitted INTO before that part goes
    on, or None. A thing listed before everything it is joined to is not
    out of place when a PART that comes after it is one it is joined to,
    and all that stands between the two goes into that part as well: a
    key cap, then the button behind it, then the shell both sit in. That
    is how a person does it - the cap goes into the shell from inside,
    the button over it, then the shell goes on - and it is the order
    ./check settles when a part has no way in once the part that holds
    it is on (atech_assembly). What stands between is joined to that
    part, or to something between that is - other parts that go into it
    and modules on a cable; the board and a module that plugs into the
    board are not fitted into anything."""
    for j in range(i + 1, len(order)):
        kind, rec = ns.get(order[j], ("", {}))
        if kind == "board" or (kind == "module" and rec.get("link") != "cable"):
            return None
        if kind == "part" and _all_into(order[i:j], order[j], near):
            return order[j]
    return None


def _all_into(group, into, near):
    """Is every thing of `group` joined to `into`, or to one of the group
    that is (through however many of them)?"""
    linked = {y for y in group if into in near.get(y, set())}
    grew = bool(linked)
    while grew:
        more = {y for y in group if y not in linked and near.get(y, set()) & linked}
        linked |= more
        grew = bool(more)
    return linked == set(group)


def _order_problems(plan, ns):
    out = []
    for x in plan["assembly"]:
        if x not in ns:
            out.append(_p(ERROR, "assembly", "The assembly order names \"%s\", "
                          "which is not in the plan." % x,
                          "List the ids of parts and modules, and \"board\"."))
    given = [x for x in plan["assembly"] if x in ns]
    if not given:
        out.append(_p(WARNING, "assembly", "The plan gives no assembly order; "
                      "one was worked out from the joints.", ""))
        return out
    missing = [n for n in ns if n not in given]
    if missing:
        only_power = missing == [USBC_ID]
        if not only_power:              # the USB-C module is added for the planner
            out.append(_p(WARNING, "assembly", "The assembly order leaves out %s; "
                          "they were put where they can go on." % ", ".join(
                              sorted(missing)), ""))
    near = {}
    for a, b, _t in edges(plan):
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    for i, x in enumerate(given[1:], 1):
        if not near.get(x, set()) & set(given[:i]) and fitted_first(given, i, near, ns) is None:
            out.append(_p(ERROR, "assembly", "%s comes in step %d, before "
                          "anything it is joined to." % (_name(ns, x), i + 1),
                          "Move it after the part that holds it."))
    pos = {x: i for i, x in enumerate(given)}
    if BOARD_ID in pos:
        for m in plan["modules"]:
            if m["id"] in pos and pos[m["id"]] < pos[BOARD_ID] and m["link"] == "board":
                out.append(_p(ERROR, "assembly", "%s plugs into the board but "
                              "comes before it." % m["id"],
                              "Put \"board\" first, then the modules on it."))
    return out


def errors(plan, cat=None):
    """The errors a BUILD of the plan stops for: problems()'s, less a
    module that is held back (R1785, why_held). A plan is accepted or sent
    back for such a module when it is MADE (p2p_flow.read_proposal reads
    problems() itself); a design whose plan was accepted with one keeps
    it (the studio's rule) and held_notes() says so. It is left out HERE,
    for every caller, because a chat folder keeps its own copy of
    atech_hw.py until its next turn: an older copy must not fail a design
    on the day a module is held."""
    return [p for p in problems(plan, cat) if p["level"] == ERROR and not p.get("held")]


def held_notes(plan):
    """Sentences for ./check on the modules of `plan` a new design could
    not have: the build goes on, and the agent is told."""
    out = []
    for m in clean(plan)["modules"]:
        why = why_held(m["module"])
        if why:
            out.append("PLAN note: the module \"%s\" (%s) is not available for a new "
                       "design (%s). This design keeps it, because its plan was accepted "
                       "with it; do not add another, and if the person asks for a "
                       "product that can be made, plan it without." % (
                           m["module"], m["id"], why))
    return out


# ---------------------------------------------------------- other shapes
def to_atech(plan):
    """The plan's modules as check.py's res["atech"] (what atech_wiring
    and atech_electrical read): cables carry the stock length."""
    mods = []
    for m in clean(plan)["modules"]:
        rec = {"module": m["module"], "ports": list(m["ports"]), "label": m["id"],
               "joint": "cable" if m["link"] == "cable" else "seat"}
        if m["link"] == "cable":
            rec["cables"] = [{"port": p, "length": float(max(CABLE_STOCK_MM)),
                              "state": "ok"} for p in m["ports"]]
        mods.append(rec)
    return {"modules": mods}


def firmware_modules(plan, cat=None):
    """project.yaml's module entries, from the plan (atech_firmware.plan)."""
    try:
        F = _kit("atech_firmware")
        return F.plan(to_atech(plan)["modules"], cat or None)
    except Exception:                                   # noqa: BLE001
        return []


def moving(plan):
    """The joints that move: [(a, b, type)]."""
    return [(j["a"], j["b"], j["type"]) for j in clean(plan)["joints"]
            if JOINTS.get(j["type"], ("", False))[1]]


def module_words(m):
    spec = module_spec(m["module"])
    how = ("plugged into port %s" if m["link"] == "board"
           else "on a cable from port %s") % _port_words(m["ports"])
    return "%s: %s, %s%s" % (m["id"], m["module"], how,
                             "" if spec["known"] else " (unknown module)")


def agent_text(plan):
    """What the build agent is bound by: one block of text."""
    plan = clean(plan)
    ns = nodes(plan)
    out = ["THE PLAN (binding: build exactly this; ./check compares model.py "
           "with it. To change it, say why and change plan.json first.)",
           "%s - %s" % (plan["name"] or "Product", plan["summary"] or "")]
    if plan["size_mm"]:
        out.append("Overall size at most %s mm." % " x ".join(
            "%g" % v for v in plan["size_mm"]))
    if plan["mode"] == PRODUCT:
        out.append("MODULES (a plugged-in module's port is decided; a cabled "
                   "module's ribbon is a stock part %s mm long, so its route in "
                   "the model may be at most %g mm, and it is cabled from the "
                   "free port that is nearest):" % (
                       "/".join(str(x) for x in CABLE_STOCK_MM), cable_reach_mm()))
        for m in plan["modules"]:
            out.append("- %s; in %s%s%s" % (
                module_words(m), label_for(ns[m["part"]][1]["name"])
                if m["part"] in ns else "?",
                "; %s" % m["where"] if m["where"] else "",
                "; it %s" % m["does"] if m["does"] else ""))
    else:
        out.append("A shape only: no Atech board, no modules.")
    out.append("PARTS (label each body in model.py exactly as written):")
    for p in plan["parts"]:
        if p["kind"] == "assembly":
            continue
        out.append("- %s%s (%s)%s" % (
            label_for(p["name"]),
            " x %d (%s_1 ..)" % (p["count"], label_for(p["name"])) if p["count"] > 1 else "",
            "printed" if p["kind"] == "printed" else "bought, not printed",
            ": " + p["does"] if p["does"] else ""))
    if plan["joints"]:
        out.append("JOINTS (each must be real geometry, not a touch):")
        for j in plan["joints"]:
            out.append("- %s and %s: %s%s" % (
                _label(ns, j["a"]), _label(ns, j["b"]),
                JOINTS.get(j["type"], (j["type"], False))[0],
                " (%s)" % j["note"] if j["note"] else ""))
    out.append("ASSEMBLY ORDER (every part must be able to go into its place "
               "in this order, by a straight move): " + ", ".join(
                   _label(ns, x) for x in full_order(plan)))
    return "\n".join(out)


def _label(ns, nid):
    kind, rec = ns.get(nid, ("", {}))
    if kind == "part":
        return label_for(rec["name"])
    if kind == "board":
        return "the board"
    return nid


def markdown(plan, issues=None):
    """The plan for a person."""
    plan = clean(plan)
    ns = nodes(plan)
    out = ["# %s" % (plan["name"] or "The plan"), ""]
    if plan["summary"]:
        out += [plan["summary"], ""]
    if plan["size_mm"]:
        out += ["Size: at most %s mm." % " x ".join("%g" % v for v in plan["size_mm"]), ""]
    if plan["mode"] == PRODUCT and plan["modules"]:
        out += ["## Electronics", ""]
        for m in plan["modules"]:
            out.append("- **%s** on port %s%s%s" % (
                m["module"], _port_words(m["ports"]),
                " (by cable)" if m["link"] == "cable" else "",
                ": " + m["does"] if m["does"] else ""))
        out.append("")
    if plan["behaviours"]:
        out += ["## What it does", ""]
        out += ["- When %s: %s" % (b["when"], b["then"]) for b in plan["behaviours"]]
        out.append("")
    out += ["## Parts", ""]
    kids = {}
    for p in plan["parts"]:
        kids.setdefault(p["parent"], []).append(p)

    def walk(parent, depth):
        for p in kids.get(parent, []):
            out.append("%s- %s%s%s" % (
                "  " * depth, p["name"],
                " x %d" % p["count"] if p["count"] > 1 else "",
                "" if p["kind"] == "printed" else " (%s)" % (
                    "a group" if p["kind"] == "assembly" else "bought")))
            walk(p["id"], depth + 1)
    walk(None, 0)
    out.append("")
    if plan["joints"]:
        out += ["## How it holds together", ""]
        for j in plan["joints"]:
            out.append("- %s and %s: %s%s" % (
                _name(ns, j["a"]), _name(ns, j["b"]),
                JOINTS.get(j["type"], (j["type"], False))[0],
                " (%s)" % j["note"] if j["note"] else ""))
        out.append("")
    steps = assembly_steps(plan)
    if steps:
        out += ["## Putting it together", ""]
        out += ["%d. %s" % (i, s) for i, s in enumerate(steps, 1)]
        out.append("")
    if issues:
        out += ["## To sort out", ""]
        out += ["- %s%s" % (p["text"], " " + p["fix"] if p["fix"] else "")
                for p in issues]
        out.append("")
    return "\n".join(out)


def assembly_steps(plan):
    """The assembly in sentences, in full_order()."""
    plan = clean(plan)
    ns = nodes(plan)
    order = full_order(plan)
    near = {}
    for a, b, _t in edges(plan):
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    steps, done = [], []
    for x in order:
        kind, rec = ns[x]
        if kind == "part":
            js = [j for j in plan["joints"] if x in (j["a"], j["b"])
                  and (j["b"] if j["a"] == x else j["a"]) in done]
            name = rec["name"] + (" (%d of them)" % rec["count"] if rec["count"] > 1 else "")
            first = None if js or not done else fitted_first(order, order.index(x), near, ns)
            if not done:
                steps.append("Start with the %s." % name)
            elif first is not None:
                # R1789: fitted into a part before that part goes on
                j = next((j for j in plan["joints"] if {j["a"], j["b"]} == {x, first}), None)
                steps.append("Before %s goes on, put the %s into it%s." % (
                    _the(ns, first), name,
                    ": %s%s" % (JOINTS.get(j["type"], (j["type"], 0))[0],
                                ", " + j["note"] if j["note"] else "") if j else ""))
            elif js:
                j = js[0]
                other = j["b"] if j["a"] == x else j["a"]
                steps.append("Fit the %s to %s: %s%s." % (
                    name, _the(ns, other), JOINTS.get(j["type"], (j["type"], 0))[0],
                    ", " + j["note"] if j["note"] else ""))
            else:
                steps.append("Add the %s." % name)
        elif kind == "board":
            holder = next((b if a == BOARD_ID else a for a, b, t in edges(plan)
                           if BOARD_ID in (a, b) and t in JOINTS
                           and (b if a == BOARD_ID else a) in done), None)
            steps.append("Put the Atech board into %s." % _the(ns, holder)
                         if holder else "Take the Atech board.")
        else:
            port = _port_words(rec["ports"])
            holder = _the(ns, rec["part"]) if rec["part"] in ns else "its place"
            if rec["link"] == "cable":
                steps.append("Seat the %s (%s) in %s and run its cable to port "
                             "%s of the board." % (rec["module"], x, holder, port))
            else:
                # docs/ATECH_ASSEMBLY.md: a module slides in parallel to the
                # board, from its long side; ports 7 and 8 from its ends
                end = any(p in END_PORTS for p in rec["ports"])
                steps.append("Slide the %s (%s) into port %s of the board, from "
                             "the %s." % (rec["module"], x, port,
                                          "board's end" if end else "side"))
        done.append(x)
    return steps


def _the(ns, nid):
    kind, rec = ns.get(nid, ("", {}))
    if kind == "board":
        return "the board"
    if kind == "module":
        return "the %s" % rec.get("module")
    return "the %s" % (rec.get("name") or nid)


# ------------------------------------------------- the build against it
#: The file that says which stage of the design a chat is in, written by
#: the app (read-only to the agent): {"stage": "form" | "build" | "finish"}.
STAGE_FILE = ".atech_stage.json"
STAGES = ("form", "build", "finish")


def stage(folder):
    """The design stage of the chat in `folder`, or None (no stage file:
    the plan is held in full)."""
    path = os.path.join(folder, STAGE_FILE)
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return None
    st = got.get("stage") if isinstance(got, dict) else None
    return st if st in STAGES else None


def _match_built(plan, got):
    """{plan module id: built row}: which thing model.py built is which
    module of the plan (the rows are marked "used"). In this order: the
    row labelled with the module's id (the hw.* calls label what they
    place), then a row of its kind on its planned ports, then any row of
    its kind. got: compare()'s rows."""
    match = {}

    def take(m, test):
        if m["id"] in match:
            return
        hit = next((g for g in got if not g["used"] and g["module"] == m["module"]
                    and test(g)), None)
        if hit is not None:
            hit["used"] = True
            match[m["id"]] = hit
    for m in plan["modules"]:
        take(m, lambda g: g["label"] == m["id"])
    for m in plan["modules"]:
        take(m, lambda g: g["ports"] == sorted(m["ports"]))
    for m in plan["modules"]:
        take(m, lambda g: g["cable"] == (m["link"] == "cable"))
    for m in plan["modules"]:
        take(m, lambda g: True)
    return match


def _built_rows(built):
    return [{"module": str(m.get("module") or ""),
             "ports": sorted(int(p) for p in m.get("ports") or ()),
             "cable": m.get("joint") == "cable",
             "cables": list(m.get("cables") or []), "used": False,
             "label": str(m.get("label") or "")}
            for m in built.get("modules") or []]


def sync_ports(plan, built):
    """R1749: the plan with its CABLED modules on the ports model.py
    cabled them from. Returns (plan, changes): changes is [(id, planned
    ports, built ports)], empty when the plan already says what is built.

    Only a cabled module moves, and only to where a cabled module of its
    kind stands in the build (_match_built says which is which); a
    plugged-in module on another port than planned stays a problem
    (compare)."""
    plan = clean(plan)
    if plan["mode"] != PRODUCT:
        return plan, []
    match = _match_built(plan, _built_rows(built))
    changes = []
    for m in plan["modules"]:
        hit = match.get(m["id"])
        if hit is None or m["link"] != "cable" or not hit["cable"]:
            continue
        if hit["ports"] != sorted(m["ports"]):
            changes.append((m["id"], list(m["ports"]), list(hit["ports"])))
            m["ports"] = list(hit["ports"])
    return plan, changes


def compare(plan, built, parts_to_come=False):
    """What model.py built against the plan.

    parts_to_come: True in the first stage of a design (the form), where
    the hardware must already be as planned but the printed parts are
    still being drawn - a planned part with no body is then a note.

    built: {"modules": check.py's res["atech"]["modules"] ([{"module",
    "ports", "joint", "cables": [{"port", "length"}]}]), "parts": [labels
    of the bodies model.py made]}. Returns (problems, notes): sentences.
    A problem: a planned module missing or on other ports, a module the
    plan does not have, a planned printed part with no body, a cable
    longer than the stock cable reaches. A note: bodies the plan does not
    list (details are welcome)."""
    plan = clean(plan)
    probs, notes = [], []
    got = _built_rows(built)
    if plan["mode"] == PRODUCT:
        match = _match_built(plan, got)
        for m in plan["modules"]:
            hit = match.get(m["id"])
            if hit is None:
                probs.append(
                    "PLAN: %s (%s on port %s) is in the plan and not in "
                    "model.py. Seat or cable it." % (
                        m["id"], m["module"], _port_words(m["ports"])))
                continue
            if hit["ports"] != sorted(m["ports"]):
                if hit["cable"] and m["link"] == "cable":
                    # R1749: a cabled module is cabled from the free port
                    # its ribbon reaches best (hw.mount); the plan follows
                    notes.append(
                        "PLAN: %s (%s) is cabled from port %s; the plan said %s. "
                        "The plan follows what is built." % (
                            m["id"], m["module"], _port_words(hit["ports"]),
                            _port_words(m["ports"])))
                else:
                    probs.append(
                        "PLAN: %s (%s) is planned on port %s; model.py has it on "
                        "port %s. Use the planned port, or change plan.json first."
                        % (m["id"], m["module"], _port_words(m["ports"]),
                           _port_words(hit["ports"])))
                    continue
            if hit["cable"] != (m["link"] == "cable"):
                probs.append(
                    "PLAN: %s is planned %s; model.py has it %s." % (
                        m["id"],
                        "on a cable" if m["link"] == "cable" else "plugged into the board",
                        "on a cable" if hit["cable"] else "plugged into the board"))
        for g in got:
            if not g["used"]:
                probs.append(
                    "PLAN: model.py has a %s on port %s that the plan does not. "
                    "Take it out, or add it to plan.json first." % (
                        g["module"], _port_words(g["ports"])))
    reach = cable_reach_mm()
    for g in got:
        for cb in g["cables"]:
            try:
                length = float(cb.get("length"))
            except (TypeError, ValueError):
                continue
            if length > reach + 1e-6:
                probs.append(
                    "CABLE: the ribbon of the %s on port %s is %.0f mm long in "
                    "the model. The Atech cable is %s mm, and %g mm of route is "
                    "what it reaches: move the module nearer the board, or move "
                    "or turn the board (hw.mount picks the nearest free port)."
                    % (g["module"], cb.get("port"), length,
                       "/".join(str(x) for x in CABLE_STOCK_MM), reach))
    labels = [norm_label(x) for x in built.get("parts") or []]
    placed = {lab for labs in bodies_of_parts(plan, built.get("parts") or []).values()
              for lab in labs}
    planned = set()
    for p in plan["parts"]:
        if p["kind"] == "assembly":
            continue
        want = norm_label(p["name"])
        planned.add(want)
        n = sum(1 for x in labels if x == want or (
            x.startswith(want) and x[len(want):].isdigit()))
        if p["kind"] == "printed" and n < p["count"]:
            (notes if parts_to_come else probs).append(
                "PLAN: the plan has %s%s; model.py has %s. Label the bod%s %s%s."
                % (p["name"], " x %d" % p["count"] if p["count"] > 1 else "",
                   "none" if n == 0 else "%d" % n,
                   "y" if p["count"] == 1 else "ies", label_for(p["name"]),
                   "" if p["count"] == 1 else "_1 .. _%d" % p["count"]))
    extra = sorted({x for x in built.get("parts") or [] if x not in placed})
    if extra and planned:
        notes.append("PLAN: bodies the plan does not list (fine for details): %s"
                     % ", ".join(extra[:12]) + (" ..." if len(extra) > 12 else ""))
    return probs, notes
