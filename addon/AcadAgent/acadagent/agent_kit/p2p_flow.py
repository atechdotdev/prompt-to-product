"""p2p_flow - the run of a new product: plan first, then build (R1731).

    the person's request and choices
        -> the PLAN turn: the agent writes plan.json (the product plan of
           p2p_plan, a few questions, three design directions)
        -> read_proposal(): the plan checked and its ports assigned in
           code; what is wrong goes back once (repair_message)
        -> the person answers the questions and picks a direction, or
           skips ("just build it": the defaults, and a direction picked by
           a stored number so the same choice can be made again)
        -> build_message(): the first build turn - the request, the
           answers and the direction; the three stages follow
           (atech_levels.STAGES)

This file holds the words and the data of that hand-over and nothing that
draws: the chat panel and the headless runner (tools/p2p_run.py) both use
it, so the app and the test runs go through the same steps.

Plain Python 3.9+, standard library only.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

#: The line every plan-turn message ends with (is_plan_turn).
PLAN_TAIL = ("Write plan.json now, reply in two or three lines for the "
             "person, and stop.")
QUESTIONS_MAX = 4
OPTIONS_MAX = 4
DIRECTIONS = 3
PROPOSAL_FILE = "proposal.json"     # the app's own record (answers, the pick)


def _kit(name):
    import sys
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return __import__(name)


def _text(v, n=300):
    return " ".join(str(v or "").split())[:n]


def _short(text, n=84):
    """The start of a description, cut at a word, without its brackets."""
    t = re.sub(r"\s*\([^)]*\)", "", _text(text, 400))
    t = re.split(r"(?<=[a-z0-9])\. ", t)[0].rstrip(".")
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",;:")


# ------------------------------------------------------------ plan turn
def is_plan_turn(request):
    """True when `request` is the plan turn's message, not a build turn."""
    return isinstance(request, str) and request.rstrip().endswith(PLAN_TAIL)


#: R1739: starting points for the three directions. Asked the same thing
#: twice, the planner gives the same three ideas in the same order (measured
#: 2026-12-09: "a small box ... for my earbuds" gave a pebble first in four
#: plan turns of four, and four builds of one 70 x 50 x 30 pebble). So each
#: plan turn is handed three of these, drawn by a number that is kept: the
#: design differs from run to run, the hardware plan does not, and the same
#: number gives the same draw. Shapes only - nothing here names a product,
#: a module or a mechanism.
LENSES = (
    ("pebble", "one soft continuous mass, like a stone worn by water; no flat face but the base"),
    ("facets", "flat planes meeting in clear edges, like a cut gem or folded sheet"),
    ("tall", "tall and slender: height dominates over a small footprint"),
    ("low", "low and wide: it hugs the table, far wider than it is high"),
    ("creature", "a creature: it has a stance and something like a face that looks at you"),
    ("tool", "a tool: honest and technical, with ribs, visible fasteners and a place to grip"),
    ("furniture", "a piece of furniture: a body carried on legs or a separate base"),
    ("stepped", "stacked or stepped volumes, like a small building with a clear ground line"),
    ("retro", "a retro appliance: generous rounded corners, a band round the middle, one "
              "dial-like feature"),
    ("cut", "one plain solid with a single bold diagonal slice or scoop taken out of it"),
    ("twin", "two clearly separate volumes joined by a neck or a bridge"),
    ("wedge", "a wedge: it leans, one end low and one end high"),
    ("drum", "round in plan: a drum, a disc or a short cylinder with a flat top"),
    ("capsule", "a capsule: straight sides and full round ends, one unbroken band"),
    ("frame", "an open frame: slats, struts or gaps, so that the inside shows through"),
    ("shell", "a thin curved shell over what is inside, like a helmet or a beetle's back"),
    ("ribbed", "a plain body wrapped in ribs or fins, and the ribs make the outline"),
    ("lopsided", "asymmetric on purpose: one side heavier, taller or longer than the other"),
    ("chunky", "chunky like a toy: oversized features, thick edges, big radii"),
    ("teardrop", "streamlined: long, and tapering to one end like a drop pulled by the wind"),
    ("bricks", "built of blocks like building bricks, with stepped edges"),
    ("monolith", "a monolith: one calm slab or tower with a single feature on it"),
    ("found", "an outline borrowed from nature: a leaf, a shell, a seed pod, a bone"),
    ("arch", "an arch or a bridge: it stands on two feet with open space under it"),
)
LENS_HEAD = ("STARTING POINTS FOR THE DIRECTIONS (drawn for this run, so that no two "
             "runs give the same three):")
LENS_TAIL = ("Direction a starts from the first, b from the second, c from the third. "
             "A starting point shapes the silhouette and the proportions, nothing "
             "else: the plan, the modules and how it works stay what the product "
             "needs. Where one does not suit this product, or fights the look the "
             "person chose, bend it until it does - the three must still differ.")


def new_seed():
    """A number for one plan's draw (kept in the record)."""
    import random
    return random.SystemRandom().randrange(1, 1000000)


def draw_lenses(seed, n=None):
    """The starting points number `seed` draws: [(key, text)], n of them
    (DIRECTIONS by default), all different. The same number, the same
    draw - on every machine and Python (no hash, no global state)."""
    import random
    n = DIRECTIONS if n is None else int(n)
    rng = random.Random(int(seed))
    return rng.sample(list(LENSES), min(n, len(LENSES)))


def lens_block(seed):
    """The lines of a plan message that give the run its starting points."""
    rows = draw_lenses(seed)
    return "\n".join([LENS_HEAD] + ["%s. %s" % ("abcdefgh"[i], text)
                                    for i, (_key, text) in enumerate(rows)]
                     + [LENS_TAIL])


def save_seed(workspace, seed):
    """Keep the plan's number in the app's record."""
    rec = load_record(workspace)
    rec["seed"] = int(seed)
    _save_record(workspace, rec)
    return rec


def plan_seed(workspace, env=None):
    """The number of this chat's plan: ATECH_PLAN_SEED when set (a test, a
    repeat), else the one in the record (a plan made again keeps its
    draw), else a new one. Kept in the record."""
    env = os.environ if env is None else env
    seed = None
    try:
        seed = int(env.get("ATECH_PLAN_SEED") or "")
    except ValueError:
        seed = None
    if seed is None:
        try:
            seed = int(load_record(workspace).get("seed"))
        except (TypeError, ValueError):
            seed = new_seed()
    save_seed(workspace, seed)
    return seed


def plan_message(prompt, choices="", style="", seed=None):
    """The message that starts the plan turn. choices: the New project
    sheet's choices as text (p2p_setup.agent_text); style: the chosen
    look, as text; seed: the number that draws the directions' starting
    points (None: none are given)."""
    out = [_text(prompt, 6000)]
    if choices:
        out += ["", "THE PERSON'S CHOICES (already made; do not ask them again):",
                choices.strip()]
    if style:
        out += ["", "THE LOOK THEY CHOSE:", style.strip()]
    if seed is not None:
        out += ["", lens_block(seed)]
    out += ["", PLAN_TAIL]
    return "\n".join(out)


def repair_message(problems):
    """The message that sends a plan back once: what is wrong and how to
    fix each."""
    lines = ["The plan cannot be built as written:"]
    for p in problems[:12]:
        lines.append("- %s%s" % (p["text"], " " + p["fix"] if p.get("fix") else ""))
    lines += ["Correct plan.json (keep what was right, the questions and the "
              "directions included).", PLAN_TAIL]
    return "\n".join(lines)


def module_table():
    """The Atech modules for the planner: one card each. The first line is
    the key, its plain name and how many ports it takes. Under it, what the
    module is and what to reach for it for (Atech's own page of the module,
    copied from atech_docs: atech_catalog.describe), then what it needs
    from the product round it (the module's record here).

    Until R1787 a module had one line, ending in the first 84 characters of
    the SDK's description, which is written for whoever codes the firmware:
    it said what bus the module is on, not what it is good for. MEASURED
    2026-12-10: asked for a robot that follows a cat, the planner chose a
    motion sensor; the distance sensor's page says "presence detection ...
    obstacle avoidance" and its line did not."""
    P = _kit("p2p_plan")
    try:
        names = dict(_kit("p2p_setup").MODULE_NAMES)
    except Exception:                                   # noqa: BLE001
        names = {}
    cat = {}
    try:
        cat = _kit("atech_firmware").catalog() or {}
    except Exception:                                   # noqa: BLE001
        pass
    try:
        describe = _kit("atech_catalog").describe
    except Exception:                                   # noqa: BLE001
        describe = None
    rows = []
    held = []
    for key in P.known_modules():
        if key == P.USBC:
            continue
        why = P.why_held(key)
        if why:                         # R1785: not shown as a choice
            held.append("%s (%s)" % (names.get(key, key.replace("_", " ")), why))
            continue
        spec = P.module_spec(key, cat)
        rows.append("  %-18s %s; %d port%s%s" % (
            key, names.get(key, key.replace("_", " ")), spec["size"],
            "" if spec["size"] == 1 else "s (a pair)",
            "" if spec["sdk"] or key == "power_jack" else "; no firmware yet"))
        said = {}
        try:
            said = describe(key) if describe else {}
        except Exception:                               # noqa: BLE001
            said = {}
        if not (said.get("what") or said.get("use")):
            # no page of it: the SDK's own first words, as before
            sdk = (cat.get("modules") or {}).get(spec["sdk"] or "") or {}
            if sdk.get("description"):
                said = dict(said, what=_short(sdk["description"]))
        for lead, k in (("", "what"), ("", "use"), ("It needs: ", "needs"),
                        ("It cannot: ", "limits")):
            if said.get(k):
                rows.append("      %s%s" % (lead, said[k]))
    if held:
        rows.append("  These are the only modules there are. NOT available, whatever "
                    "an example or a reference shows: %s." % "; ".join(held))
    return "\n".join(rows)


PLAN_PROMPT = """\
You are the product planner inside Prompt2Product, a CAD app that turns a
request into a product a person prints and puts together{with_hw}.

THIS TURN you write ONE file and nothing else:
    {ws}/plan.json
No model.py, no ./check, no other file. Nothing is drawn in this turn. The
app checks the plan, shows it to the person with your questions and
directions, and only then is the product built - to this plan.

plan.json is one JSON object:
{{
 "name": "short product name", "summary": "one sentence",
 "mode": "{mode}",
 "size_mm": [length, width, height] or null,
{modules_schema} "parts": [{{"id": "chassis", "name": "Chassis", "kind": "printed",
    "parent": null, "count": 1, "does": "carries the board and the motors"}}],
 "joints": [{{"a": "body", "b": "chassis", "type": "screws", "note": "4 x M3 from below"}}],
 "assembly": ["chassis", {assembly_example}"body"],
 "questions": [{{"id": "use", "ask": "Where will it be used?",
    "options": ["On a desk", "On the floor", "Outdoors"], "default": "On a desk"}}],
 "directions": [{{"id": "a", "name": "two or three words", "idea": "one sentence",
    "silhouette": "what its outline is, from the side and from above",
    "proportions": "length : width : height, and what dominates",
    "details": ["three to five signature features"]}}]
}}

PARTS - the tree of the product. Every part that is printed is a part with
"kind": "printed"; a bought part (a screw set, a bearing, a magnet, a
spring, a ball) is "bought"; "assembly" is a group other parts name as
their "parent" (drive train, head). Few parts, each with a job; a housing
that must open to take the hardware is at least two parts. "count" for
identical parts (4 wheels). A car has four wheels unless the person
asks for another kind.
JOINTS - how any two things hold together or move, by id: {joints}.
Every part is joined to the rest; a part that moves has a moving joint
(hinge, slider, axle, shaft).{joints_hw}
ASSEMBLY - the ids in the order a person puts the product together: each
thing after what holds it{assembly_hw}.
{hardware}
QUESTIONS - {q_max} at most, only those whose answer would change the design
and that the person has not answered (their choices are in the message):
who or what it is for, how it is used or held, a size it must fit, a
feature that could go either way. Each with two to {o_max} short options and
your default. Never ask what you can decide well yourself.
DIRECTIONS - exactly {directions}, for the same plan: three different products
to look at, not three colours of one shape. They must differ in
silhouette, proportions and character (say low and wide, tall and slender,
soft and round against crisp and faceted; a creature, a tool, a piece of
furniture), each true to the request and to the look the person chose.
Plain words a person can picture.

Keep it something a person can print and build in an evening. State what
you assumed in your reply, in two or three lines, for the person.
"""

MODULES_SCHEMA = """\
 "modules": [{{"id": "eyes", "module": "distance_sensor", "does": "sees what is ahead",
    "where": "in the nose, looking forward", "link": "cable", "ports": [],
    "part": "body"}}],
 "behaviours": [{{"when": "something is nearer than 15 cm", "then": "it turns away",
    "uses": ["eyes"]}}],
"""

HARDWARE = """\
HARDWARE - the Atech board (60 x 120 x 7 mm, an ESP32-S3) and its plug-in
modules. Give the product the modules a real product of its kind has, not
only the ones the person named, and no more than it needs.
{table}
- "link": "board" plugs the module straight into its port: it then sticks
  out of the board's long side at that port (ports 1-6 along one side, 9-14
  along the other, 20 mm apart; 7 at one end). THIS IS THE NORMAL WAY: the
  modules are made to plug in, it needs no cable and it cannot come loose.
  Put the board where most of the modules do their job - flat under a
  deck, upright behind a face - and plug them in.
- "link": "cable" puts a module away from the board on a ribbon cable, a
  stock part {stock} mm long: it sits within about {reach} mm of ribbon from
  the board. Only for a module whose job is somewhere the board cannot be
  (eyes in a nose, a light at the far end, a button on a handle): at most
  {max_cabled} in a product, never a module that takes two ports, and a motor
  only when the product cannot work with it plugged in.
- WHEELS DRIVEN BY MOTORS: plug the two dc_motors into the board with
  "ports": [] - the app gives them two ports that face each other across
  the board, so their shafts point out to the two sides on one line and
  the board lies flat between the wheels, across the product. Each wheel
  sits on its motor's shaft; the board's place is the axle's place.
  A car still has four wheels: the two without a motor turn freely on
  an axle of their own.
- "part": the printed part the module sits in. "where": the place on the
  product its job needs (eyes where it looks, a motor at what it drives, a
  light where it shines, a button under a finger).
- "ports": leave [] and the app assigns them; name ports only when the
  side of the board matters. Port 8 is the USB-C power module (added for
  you, always); port 12 takes only a reset button. Two-port modules take a
  pair: {pairs}. At most {n_ports} ports in all.
- "behaviours": what the product does, as when / then, naming the modules.
- The board is a node too: its id is "board". Something must hold it
  (a joint with "board"), and it comes before the modules plugged into it.
"""


def plan_system_prompt(workspace, product=True):
    """The plan turn's system prompt."""
    P = _kit("p2p_plan")
    board = P._board()
    joints = ", ".join("%s (%s)" % (k, v[0]) for k, v in P.JOINTS.items())
    hardware = ""
    if product:
        hardware = HARDWARE.format(
            table=module_table(), stock="/".join(str(x) for x in P.CABLE_STOCK_MM),
            reach="%g" % P.cable_reach_mm(), max_cabled=P.MAX_CABLED,
            pairs=" ".join("%d+%d" % q for q in board["pairs"]),
            n_ports=len(board["ports"]))
    return PLAN_PROMPT.format(
        ws=workspace,
        with_hw=(": a designed form with real Atech electronics working inside"
                 if product else ": a designed form, shape only, no electronics"),
        mode=P.PRODUCT if product else P.CAD,
        modules_schema=MODULES_SCHEMA.format() if product else "",
        assembly_example='"board", "eyes", ' if product else "",
        joints=joints,
        joints_hw=(" A wheel, fan or gear a motor turns is joined to that "
                   "motor module by \"shaft\"." if product else ""),
        assembly_hw=(", the board before the modules plugged into it"
                     if product else ""),
        hardware=hardware, q_max=QUESTIONS_MAX, o_max=OPTIONS_MAX,
        directions=DIRECTIONS)


# ------------------------------------------------------------- proposal
def clean_questions(v):
    out, seen = [], set()
    for raw in v if isinstance(v, list) else ():
        if not isinstance(raw, dict):
            continue
        ask = _text(raw.get("ask") or raw.get("question"), 200)
        opts = []
        for o in raw.get("options") if isinstance(raw.get("options"), list) else ():
            o = _text(o, 80)
            if o and o not in opts:
                opts.append(o)
        if not ask or len(opts) < 2:
            continue
        qid = re.sub(r"[^a-z0-9_]+", "_", str(raw.get("id") or ask).lower()).strip("_")[:30] \
            or "q%d" % (len(out) + 1)
        while qid in seen:
            qid += "_"
        seen.add(qid)
        opts = opts[:OPTIONS_MAX]
        default = _text(raw.get("default"), 80)
        out.append({"id": qid, "ask": ask, "options": opts,
                    "default": default if default in opts else opts[0]})
        if len(out) >= QUESTIONS_MAX:
            break
    return out


def clean_directions(v):
    out, seen = [], set()
    for raw in v if isinstance(v, list) else ():
        if not isinstance(raw, dict):
            continue
        name = _text(raw.get("name"), 60)
        idea = _text(raw.get("idea"), 240)
        if not name and not idea:
            continue
        did = re.sub(r"[^a-z0-9_]+", "_", str(raw.get("id") or name).lower()).strip("_")[:20] \
            or "d%d" % (len(out) + 1)
        while did in seen:
            did += "_"
        seen.add(did)
        details = [_text(x, 120) for x in raw.get("details") or []
                   if isinstance(raw.get("details"), list) and _text(x)]
        out.append({"id": did, "name": name or idea[:40], "idea": idea,
                    "silhouette": _text(raw.get("silhouette"), 240),
                    "proportions": _text(raw.get("proportions"), 160),
                    "details": details[:6]})
        if len(out) >= 6:
            break
    return out


def read_proposal(workspace):
    """What the plan turn left in plan.json, checked: {"found", "plan"
    (ports assigned, the USB-C module added), "changes", "problems"
    (p2p_plan.problems), "errors", "questions", "directions"}. The
    assigned plan is written back, so the build and ./check read the
    plan the person is shown. Never raises."""
    P = _kit("p2p_plan")
    out = {"found": False, "plan": None, "changes": [], "problems": [],
           "errors": [], "questions": [], "directions": []}
    path = os.path.join(workspace, P.PLAN_FILE)
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return out
        with open(path, encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except (OSError, ValueError) as exc:
        out["problems"] = [{"level": P.ERROR, "where": "plan.json",
                            "text": "plan.json is not valid JSON (%s)." % _text(exc, 120),
                            "fix": "Write it again as one JSON object."}]
        out["errors"] = list(out["problems"])
        return out
    if not isinstance(raw, dict):
        out["problems"] = [{"level": P.ERROR, "where": "plan.json",
                            "text": "plan.json is not a JSON object.",
                            "fix": "Write it again as one JSON object."}]
        out["errors"] = list(out["problems"])
        return out
    out["found"] = True
    plan, changes = P.assign_ports(raw)
    out["plan"], out["changes"] = plan, changes
    out["problems"] = P.problems(plan)
    out["errors"] = [p for p in out["problems"] if p["level"] == P.ERROR]
    out["questions"] = clean_questions(raw.get("questions"))
    out["directions"] = clean_directions(raw.get("directions"))
    # plan.json is written back as the plan alone, so the questions and
    # directions are kept in the app's own record; a later read (a chat
    # opened again) takes them from there
    kept = load_record(workspace)
    if out["questions"] or out["directions"]:
        kept.update(questions=out["questions"], directions=out["directions"])
        _save_record(workspace, kept)
    else:
        out["questions"] = clean_questions(kept.get("questions"))
        out["directions"] = clean_directions(kept.get("directions"))
    try:
        P.save(plan, workspace)
    except OSError:
        pass
    return out


def load_record(workspace):
    """The app's record of this chat's proposal ({"questions",
    "directions", "answers", "direction", "number"}), or {}."""
    path = os.path.join(workspace, PROPOSAL_FILE)
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return {}
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _save_record(workspace, rec):
    path = os.path.join(workspace, PROPOSAL_FILE)
    tmp = path + ".tmp"
    try:
        for p in (path, tmp):
            if os.path.islink(p):
                os.unlink(p)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(dict(rec, v=1), fh, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except OSError:
        pass


def pick_direction(directions, number):
    """The direction a number picks (the same number, the same pick): for
    "surprise me" and "just build it". None when there are none."""
    if not directions:
        return None
    try:
        n = int(number)
    except (TypeError, ValueError):
        n = 0
    return directions[n % len(directions)]


def save_choice(workspace, answers, direction, number=None):
    """Keep what the person answered and picked (the app's record, so a
    run can be repeated and the papers can say what was chosen)."""
    rec = load_record(workspace)
    rec.update({"v": 1, "answers": dict(answers or {}),
                "direction": dict(direction) if direction else None,
                "number": number})
    _save_record(workspace, rec)
    return rec


def chosen_lines(questions=(), answers=None, direction=None):
    """What the person answered and the direction they picked, as the
    lines a build message carries."""
    answers = answers or {}
    out, rows = [], []
    for q in questions or ():
        a = _text(answers.get(q["id"]) or q.get("default"), 200)
        if a:
            rows.append("- %s %s" % (q["ask"], a))
    extra = _text(answers.get("_note"), 600)
    if rows or extra:
        out += ["", "WHAT THE PERSON ANSWERED:"] + rows
        if extra:
            out.append("- They added: %s" % extra)
    if direction:
        out += ["", "THE DIRECTION THEY PICKED - design THIS one, with its "
                "silhouette and proportions; the other directions are not "
                "wanted:",
                "%s: %s" % (direction.get("name") or "Direction",
                            direction.get("idea") or "")]
        if direction.get("silhouette"):
            out.append("Silhouette: %s" % direction["silhouette"])
        if direction.get("proportions"):
            out.append("Proportions: %s" % direction["proportions"])
        if direction.get("details"):
            out.append("Signature details: %s" % "; ".join(direction["details"]))
    return out


def build_message(prompt, questions=(), answers=None, direction=None):
    """The first build turn's message: the person's request, what they
    answered, and the direction to design in."""
    out = [_text(prompt, 6000)]
    out += chosen_lines(questions, answers, direction)
    out += ["", START_NOW]
    return "\n".join(out)


#: R1744: a run taken up again (after Stop, or after the app was closed):
#: the session may be a new one, so the message says where the work stands
#: and repeats what the person chose.
RESUME_NOTE = (
    "Go on with this step where the work stopped. model.py and the other "
    "files in this folder are as they were left: Read model.py, run ./check "
    "to see where it stands, then finish the step. Do not start over.")


def resume_lines(workspace):
    """The head of a resume message: RESUME_NOTE and what the person chose
    (from the record of this chat)."""
    rec = load_record(workspace)
    out = [RESUME_NOTE]
    out += chosen_lines(clean_questions(rec.get("questions")),
                        rec.get("answers") if isinstance(rec.get("answers"), dict) else {},
                        rec.get("direction") if isinstance(rec.get("direction"), dict)
                        else None)
    return "\n".join(out)


#: R1734: how the first build turn begins. MEASURED in the first two
#: end-to-end runs (a hinged box, claude-opus-5-5, effort high): the agent
#: read hinge and snap helpers and examples and thought for 5 and for more
#: than 11 minutes before its first write, in the stage that only blocks
#: out the shape. The first write now comes first.
START_NOW = (
    "START NOW, STAGE 1 ONLY. Your FIRST tool call writes model.py: the "
    "volume model - one simple solid per printed part of the plan at its "
    "final proportions and place, in the direction above, 60 lines at most - "
    "BEFORE you read any file or helper. Then run ./check, Read review.png, "
    "and adjust the outlines until front, side and top read as the product. "
    "Say the design note in a few lines when the shape stands. Then STOP: "
    "the person looks at it. Hinges, snaps, screws, the shell, openings and "
    "details come in the next stages - do not read up on them or plan them "
    "now.")


# ------------------------------------------------------------ run state
#: The steps a person sees, in order: the plan, then the three stages.
STEPS = ("Plan", "Form", "Build", "Finish")


def run_state(workspace, planning=False):
    """Where a product's run stands, for the chat's run header:
    {"show", "steps", "current" (index into STEPS, or None), "done",
    "waiting" (True: the plan is made and the person has not pressed
    Build it)}. A chat without a plan shows no header ("show" False)
    unless a plan turn is running now (`planning`)."""
    out = {"show": False, "steps": list(STEPS), "current": None,
           "done": False, "waiting": False}
    if planning:
        out.update(show=True, current=0)
        return out
    try:
        plan = _kit("p2p_plan").load(workspace)
    except Exception:                                   # noqa: BLE001
        plan = None
    if plan is None:
        return out
    out["show"] = True
    try:
        ladder = _kit("atech_levels").read(workspace)
    except Exception:                                   # noqa: BLE001
        ladder = None
    if ladder:
        out["current"] = max(1, min(len(STEPS) - 1, int(ladder["level"])))
    elif os.path.isfile(os.path.join(workspace, "model.py")):
        out["done"] = True
    else:
        out.update(current=0, waiting=True)
    return out


def minutes(seconds):
    """A run's time as a person says it: "under a minute", "1 min",
    "27 min", "1 h 5 min"."""
    try:
        m = int(float(seconds) // 60)
    except (TypeError, ValueError):
        return ""
    if m < 1:
        return "under a minute"
    if m < 60:
        return "%d min" % m
    return "%d h %d min" % (m // 60, m % 60)
