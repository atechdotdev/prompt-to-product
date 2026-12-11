"""atech_levels - the DESIGN LEVELS: a new product is designed in gated
levels, the way a product design studio works, one agent turn per level.

Why (R400, round 1 of the launch eval, 2026-10-20): in one 60-minute turn
the agent built 2 of 8 showcase products. It deliberated 9-20 min before
its first write, wrote 300-600 lines at once, and spent the rest of the
hour on a body that never hollowed or split (toy car: 39 of 40 previews
failed). A level is small enough to end on a passing build, and the next
level starts from that build - a failure costs one level, never the
product.

The levels follow the studio process (brief and volume model, packaging,
surfacing, engineering for manufacture, hardware integration, detail
design, colour / material / finish, refinement, design freeze) in the
order the user asked for. Each has a checklist and a GATE: the review that
must pass before the level ends.

The user's own request is LEVEL 1 (its checklist is in the system prompt);
Prompt2Product sends levels 2..N as messages ending with TURN_TAIL once the
previous level built cleanly. The level state lives in the workspace
marker MARKER, so the panel and the eval harness drive the same ladder.

Pure python: no FreeCAD import (like atech_fit), so the prompt builder,
the panel, the eval harness and the unit tests can all read it.
"""
import json
import os
import re

#: The workspace file that holds the ladder's state (read-only to the agent).
MARKER = ".atech_levels.json"

#: The line every level message ends with (is_level_turn).
TURN_TAIL = ("End this level on a passing ./check, reply in two or three "
             "lines, and stop.")

#: Minutes a level is planned to take, and the minute past which nothing
#: new starts (./check's TURN CLOCK restarts with every turn).
LEVEL_MIN, LEVEL_STOP = 8, 15
LEVEL1_MIN = 12

#: R433: the seeded ladder's budget. A seeded model.py already passes
#: ./check, so LEVEL 1 restyles numbers instead of building the volume
#: (about 10 min, not 12) and every level stops adding at the same minute.
SEEDED_LEVEL1_MIN, SEEDED_LEVEL_MIN, SEEDED_LEVEL_STOP = 10, 8, 15

#: (title, the studio phase it is, checklist, gate). The checklists name
#: kit calls (cad.*, ap.*) the kit really has; {details}, {exterior},
#: {flaws} and {brief_lines} are filled by level_text().
LEVELS = (
    ("Brief, references and the rough volume",
     "concept and volume model",
     "- DESIGN BRIEF to the user first, at most {brief_lines} lines besides "
     "the detail list:\n"
     "  what it is and who it is for; its character in three words; two or "
     "three real\n"
     "  products it must stand next to on a shop shelf; its silhouette, "
     "proportions and\n"
     "  stance, from what it is and the user's words; the overall size in "
     "mm; the part\n"
     "  split; the colour and material per part; and the numbered\n"
     "  DETAIL LIST - at least {details} items, at least {exterior} on the "
     "outside, the\n"
     "  hero feature first. Decide, do not deliberate.\n"
     "- intent.json with the user's numbers.\n"
     "- model.py: the VOLUME MODEL - the product's own masses at their final "
     "proportions\n"
     "  (body, cabin or head, wheels, base, arm, shade), drawn from the "
     "product, never\n"
     "  from the board's box. No hollowing and no openings yet.\n"
     "- Squint test: look at the front, side and top of the review sheet - "
     "each must\n"
     "  read as the product from its outline alone, never as a box or a "
     "slab.",
     "the build passes and its silhouette reads as the product from the "
     "front, the side and the top, at the size in the brief."),
    ("Package the Atech board inside",
     "packaging",
     "- Set board.Placement from the preset that serves the silhouette "
     "(FLAT for low,\n"
     "  long products, UPRIGHT for tall ones), then seat or cable every "
     "module the brief\n"
     "  names at its place: controls under the hands, lights, sensors and "
     "the screen\n"
     "  where the eyes need them, USB-C where a real product's port would "
     "be.\n"
     "- cad.bound_of(board, *modules, *ribbons) plus clearance and wall is "
     "the floor:\n"
     "  grow or reshape the volume until all of it fits inside - never "
     "shrink the\n"
     "  silhouette onto the board's box.",
     "every piece of hardware lies inside the volume with clearance and wall "
     "to spare on every side, and the level 1 silhouette still holds."),
    ("Shape the surfaces and smooth the edges",
     "form development and surfacing",
     "- Turn the blocks into designed surfaces: crowned tops, drafted or "
     "tapered sides,\n"
     "  one clear character line, and the hero's secondary forms (a cabin "
     "narrower than\n"
     "  the body, wheel arches, a head on a neck, grips).\n"
     "- RADIUS HIERARCHY: large radii on the main masses, one smaller "
     "consistent family\n"
     "  on the secondary forms, no sharp visible edge. Fillet the main forms "
     "now,\n"
     "  before any opening is cut (cad.profile_body fillet=, cad.soften).\n"
     "- Robust forms: straight lines and tangent arcs, or a revolve or a "
     "loft of a few\n"
     "  sections - never many-knot splines.",
     "no sharp or faceted visible edge, every main surface has crown or "
     "draft, and the highlights run on without a break."),
    ("Engineer the shell",
     "engineering for manufacture",
     "- Hollow every housing to one uniform wall (cad.hollow with its own "
     "core, or the\n"
     "  forked example's construction for that body).\n"
     "- Split it into parts along a designed break line - a character line "
     "or a\n"
     "  colour change, never an arbitrary height - with a lip (cad.split).\n"
     "- Fasten it like a real product: screw bosses with ribs and matching "
     "holes\n"
     "  (cad.screw_through or cad.screw_boss with cad.screw), the board held "
     "by a pocket\n"
     "  or ledge plus a rib onto its spine. List the parts fitted after the "
     "modules in\n"
     "  intent.json \"fitted_after\".",
     "every housing is hollow with uniform walls, the parts split on a "
     "designed line and are screwed together, and ./check reports no "
     "overlap and no thin wall."),
    ("Integrate the modules, openings and cable routes",
     "hardware integration",
     "- Every module's working face gets its real opening from its measured "
     "box:\n"
     "  cad.opening_for, a key cap with a flange over a button, a lens over "
     "a light, a\n"
     "  hole field over a speaker or microphone, an open aperture in front "
     "of the\n"
     "  distance sensor, the screen's window with a bezel, the USB-C pocket "
     "with the wall\n"
     "  at most 1.5 mm in front of the mouth.\n"
     "- A seat for every module (a pocket, a ledge or a rib), its slide-in "
     "path clear.\n"
     "- CABLE ROUTES: every ribbon runs in a channel or between guide ribs "
     "moulded into\n"
     "  the shell, routed with ap.cable via waypoints, never through a "
     "wall.",
     "every working face is exposed through a fitted opening, every module "
     "is held, every ribbon has its route, and the Atech check passes."),
    ("Add the 3D details",
     "detail design",
     "- Work down the DETAIL LIST, the hero feature first: the features that "
     "make the\n"
     "  product recognisable, in real 3D (a car: tyres with tread, rims with "
     "spokes,\n"
     "  wheel arches, head and tail lights, a grille, bumpers, mirrors, "
     "handles,\n"
     "  recessed windows; a robot: a face, eyes, ears, arms, feet).\n"
     "- A part of another material is its own part: lenses, glass, tyres, "
     "key caps.\n"
     "- One feature per Edit, each in its own `with cad.detail(\"name\"):` "
     "block, ./check\n"
     "  after every Edit that adds a boolean or a fillet.",
     "at least {exterior} exterior detail-list items are in and the product "
     "reads as the named product in a close-up."),
    ("Colour, material and finish",
     "CMF",
     "- Two or three main materials plus accents: a body colour, a contrast "
     "for the\n"
     "  secondary parts, metal or rubber accents, clear or smoked glass and "
     "lenses, and\n"
     "  one signal colour on what the user touches (buttons, the hero "
     "light).\n"
     "- Colour follows parts: where the material changes, the part changes "
     "(a real\n"
     "  product cannot paint a lens). Set each with cad.color / "
     "cad.transparency.",
     "every part has its material, the split reads as intentional (light "
     "against dark, gloss against matte), and the touch points stand out."),
    ("Cut and refine the details",
     "refinement",
     "- Grilles and vents with a real open area, panel lines and a constant "
     "parting-line\n"
     "  reveal, seams, recessed windows, texture where hands or the ground "
     "touch\n"
     "  (knurl, ribs, tread), edge breaks on every cut edge. Text on the "
     "product\n"
     "  only where the person indicated it or it obviously belongs.\n"
     "- Then a full review round: Read the review sheet and the close-ups, "
     "write down at\n"
     "  least {flaws} concrete flaws (\"the grille sits 3 mm off the "
     "speaker's centre\")\n"
     "  and fix every one, and every detail ./check reports skipped.",
     "every detail-list item is in, none skipped, and the review finds nothing a design "
     "lead would send back."),
    ("Make it product ready",
     "design freeze",
     "- The release audit, as before tooling: uniform walls, draft on "
     "moulded faces,\n"
     "  every fastener with its boss and hole, 0.2-0.3 mm clearance between "
     "fitted parts,\n"
     "  feet, nothing floating, every module's slide-in path clear, an "
     "assembly order\n"
     "  that works.\n"
     "- A last review against the real products named in the brief: fix "
     "whatever falls\n"
     "  short of them on the shelf.\n"
     "- Then the FINAL REPLY for the user (the full one).",
     "a passing ./check with nothing significant left: the design could go "
     "to tooling."),
)

#: R1730: the nine levels above, kept for comparison runs
#: ($ATECH_LADDER=nine).
LEVELS_NINE = LEVELS

# R1730: THREE STAGES. The nine levels were a fix for October 2026: in one
# long turn the agent built 2 of 8 products, so the design was cut into
# short turns that each end on a passing build. MEASURED since (the saved
# runs of November and December): a product took 4.5 hours to reach level
# 5 of 9, level 1 alone 29-36 minutes, and the whole ladder is one resumed
# session whose context grew from 285 k to 669 k tokens by level 5. The
# gates of the nine levels were never machine-checked: ./check is the gate.
# Three stages keep what the levels gave (a failure costs one stage, never
# the product) at a third of the turns. What the plan fixes (modules,
# ports, parts, joints, the order of assembly: p2p_plan) is no longer
# worked out here; the hardware goes in through the hw.* calls in stage 1.
#
# The wording a style edits (atech_style.level_edits: EDIT_L1,
# EDIT_L1_COLOUR, EDIT_L3_RADIUS_OLD, EDIT_L3_GATE) is kept word for word
# so a chosen style still changes it (STAGE_STYLE says which old level's
# edits and lines a stage takes).
STAGES = (
    ("Form: the product's shape with its hardware in place",
     "concept and volume model",
     "- DESIGN NOTE to the user first, at most {brief_lines} lines: what it is and\n"
     "  who it is for; its character in three words; two or three real\n"
     "  products it must stand next to on a shop shelf; its silhouette, proportions\n"
     "  and stance in words and mm; the colour and material of each part of the\n"
     "  plan; and the numbered DETAIL LIST - about {details} items, at least\n"
     "  {exterior} on the outside, the hero feature first - for the last stage.\n"
     "- intent.json with the user's numbers.\n"
     "- model.py: the VOLUME MODEL - the product's own masses at their final\n"
     "  proportions, one body per printed part of the plan, labelled as the plan\n"
     "  writes them, drawn from the product and the chosen direction, never from\n"
     "  the board's box. No hollowing, no openings, no details yet.\n"
     "- Squint test: look at the front, side and top of the review sheet - each\n"
     "  must read as the product from its outline alone, never as a box or a slab.\n"
     "- Then STOP. This stage is the shape and nothing else: the person looks\n"
     "  at it before anything is built on it.",
     "the build passes and its silhouette reads as the product from the front, "
     "the side and the top, at the size in the note"),
    ("Build: surfaces, shell, joints and everything that holds",
     "engineering for manufacture",
     "- Surfaces: crowned tops, drafted or tapered sides, one clear character line,\n"
     "  the secondary forms of the product.\n"
     "- RADIUS HIERARCHY: large radii on the main masses, one smaller consistent family\n"
     "  on the secondary forms, no sharp visible edge. Fillet the main forms now,\n"
     "  before any opening is cut (cad.profile_body fillet=, cad.soften).\n"
     "- Shell: hollow every housing to one uniform wall (cad.hollow with its own\n"
     "  core) and split it into the plan's parts along designed break lines - a\n"
     "  character line or a colour change - with a lip (cad.split).\n"
     "- JOINTS: every joint of the plan is real geometry of its kind: screws with\n"
     "  bosses, ribs and matching holes (cad.screw_through, cad.screw_boss with\n"
     "  cad.screw), snaps (cad.snap_fit_pair), a slot or lip that goes INTO the\n"
     "  other part, a hinge with its pin, a wheel or gear on a motor's shaft with\n"
     "  cad.d_bore from cad.motor_shaft. Two parts that only touch are not joined.\n"
     "  A SCREW is one call pair, never a hand-drawn hole: a, b =\n"
     "  cad.screw_through(a, b, at, size=\"M3\") makes the through hole and the\n"
     "  boss with its pilot, cad.screw(kind, \"M3\", length, at=at, axis=...) the\n"
     "  screw in it; `at` is on the OUTER face of the part the head sits on, in\n"
     "  air, and the screw's body is labelled Screw_1, Screw_2 ... (./check\n"
     "  then knows its thread from an overlap).\n"
     "- ASSEMBLY: every part goes into its place in the plan's order by a straight\n"
     "  move, with what is already there in the way of nothing.",
     "no sharp or faceted visible edge, every main surface has crown or "
     "draft, and the highlights run on without a break. Every housing is "
     "hollow with uniform walls, every part of the plan is there and joined "
     "as the plan says, and ./check reports no overlap and no thin wall"),
    ("Finish: details, colour and material, and the release check",
     "detail design and design freeze",
     "- DETAIL LIST, the hero feature first: the features that make the product\n"
     "  recognisable, in real 3D, each in its own `with cad.detail(\"name\"):` block\n"
     "  (a detail that fails is skipped and named, it cannot break the build), one\n"
     "  feature per Edit, and ONE ./check after each group of three or four,\n"
     "  not one after every detail. A part of another material is its own\n"
     "  part: lenses, glass, tyres, key caps.\n"
     "- Colour and material: two or three main materials plus accents; where the\n"
     "  material changes, the part changes. Grilles and vents with real open area,\n"
     "  a constant parting-line reveal, texture where hands or the ground touch,\n"
     "  an edge break on every cut edge. Text only where the person indicated\n"
     "  it or it obviously belongs.\n"
     "- REVIEW: Read the review sheet and the close-ups, write down at least\n"
     "  {flaws} concrete flaws (\"the grille sits 3 mm off the speaker's centre\")\n"
     "  and fix every one, and every detail ./check reports skipped.\n"
     "- RELEASE: uniform walls, every fastener with its boss and hole, 0.2-0.3 mm\n"
     "  between fitted parts, feet, nothing floating. Then the FINAL REPLY for the\n"
     "  user (the full one).",
     "at least {exterior} exterior detail-list items are in, none skipped, the "
     "product reads as itself in a close-up, and a passing ./check leaves "
     "nothing a design lead would send back"),
)

#: R1745: how a stage's closing line begins (STAGES, stage 1)
STAGE_STOP = "- Then STOP."
#: R1730: the hardware lines of a stage (a working product; a shape-only
#: design has none): (checklist lines, gate words).
HW_STAGE = {
    1: ("\n- HARDWARE from THE PLAN, through the hw.* calls only (no port number, no\n"
        "  cable waypoint typed by hand): hw.board where the product's shape wants\n"
        "  the board, hw.seat_all for the modules plugged into it, hw.mount for\n"
        "  each cabled module AT ITS PLACE on the product (eyes where it looks, a\n"
        "  motor at what it drives, a light where it shines) - ask hw.reach first:\n"
        "  its ribbon is a real cable of a fixed length. Grow or reshape the\n"
        "  volume until all of it lies inside with wall to spare; never shrink the\n"
        "  silhouette onto the board's box. Call hw.mount WITHOUT keep_in= in this\n"
        "  stage: the bodies are still solid, so where a ribbon runs does not\n"
        "  count yet - only that each module is at its place and within reach.",
        "; every module of the plan is in place, inside the volume, each cable "
        "within its reach"),
    2: ("\n- RIBBONS INSIDE: once the shell is hollow, give every hw.mount\n"
        "  keep_in=<the shell's inner volume>, so each ribbon is led inside it.\n"
        "  When a ribbon finds no way, the place is too tight: give it room\n"
        "  (move the module a little, raise the roof there) before anything else.\n"
        "- HOLD AND OPEN, with the hw.* calls: hw.board_cradle in the part that\n"
        "  carries the board; hw.pocket for every cabled module; hw.motor_saddle\n"
        "  under a motor; an opening over every module's working face\n"
        "  (cad.opening_for; a key cap over a button, a lens over a light, a hole\n"
        "  field over a speaker or microphone, an open aperture in front of the\n"
        "  distance sensor, a bezel round a screen); hw.usbc_opening to the\n"
        "  outside. Pass every part that is in place before the modules go in\n"
        "  through hw.clear, so each module and plug still gets in.",
        "; the board and every module are held, every working face is exposed, "
        "and the Atech check passes"),
}
#: R1730: stage 2's firmware line (with the hardware and firmware on).
FIRMWARE_STAGE = {
    2: ("\n- project.yaml (FIRMWARE): the modules block ./check prints and the code\n"
        "  that makes the product do what the plan's behaviours say.", ""),
}
#: R1730: which of the nine levels' style wording a stage takes
#: (atech_style.level_edits / level_lines are keyed by the old numbers).
STAGE_STYLE = {1: (1,), 2: (3,), 3: (7, 9)}
#: R1735: the thinking effort each stage runs at when the person chose
#: none (build.stage_effort; the eval harness reads it too).
STAGE_EFFORT = {1: "medium", 2: "high", 3: "high"}
#: The name of each stage in the stage file p2p_plan.stage reads.
STAGE_NAMES = ("form", "build", "finish")
LADDER_ENV = "ATECH_LADDER"


def nine():
    """True when the old nine-level ladder runs ($ATECH_LADDER=nine)."""
    return (os.environ.get(LADDER_ENV) or "").strip().lower() == "nine"


LEVELS = LEVELS_NINE if nine() else STAGES
COUNT = len(LEVELS)

#: R431: the first checklist line of every SEEDED level. Restyling a
#: passing example must never undo what makes it a product.
HERO_RULE = ("- NEVER seal a working opening or drop a lens the hardware "
             "needs (examples/{seed}):\n"
             "  when the form changes, move the opening with its module.")

#: R430: what changes when model.py was seeded (build.seed_model): LEVEL 1
#: RESTYLES the passing example instead of building a volume model, and
#: LEVELS 2-5 verify what the example already has against their GATE
#: instead of building it again. Round 1: rebuilding the shell cost the
#: hour in OCCT hollow / split / fillet failures. {n: (checklist, gate)};
#: LEVELS 6-9 keep their own checklist and gate (after HERO_RULE).
SEEDED = {
    1: ("- DESIGN BRIEF to the user first, at most {brief_lines} lines "
        "besides the detail list:\n"
        "  what it is and who it is for; its character in three words; two "
        "or three real\n"
        "  products it must stand next to on a shop shelf; its silhouette, "
        "proportions and\n"
        "  stance, from what it is and the user's words; the overall size "
        "in mm; the part\n"
        "  split; the colour and material per part; and the numbered\n"
        "  DETAIL LIST - at least {details} items, at least {exterior} on "
        "the outside, the\n"
        "  hero feature first. Decide, do not deliberate.\n"
        "- intent.json with the user's numbers.\n"
        "- model.py already holds examples/{seed}, a build that passes "
        "./check. KEEP its\n"
        "  hardware and fit code: the board placement, modules and cables, "
        "cradle, stops,\n"
        "  openings and fasteners. Its body is not your design: REDESIGN the "
        "silhouette\n"
        "  freely for this request - new side, front and plan outlines, "
        "proportions and\n"
        "  parts - on its construction calls (cad.profile_body, cad.hollow, "
        "cad.split) with\n"
        "  your numbers, and move the hardware where the new form needs it.\n"
        "- Squint test: look at the front, side and top of the review sheet "
        "- each must\n"
        "  read as the requested product from its outline alone, never as a "
        "box or a slab.\n"
        "- End on CHECK PASS.",
        "CHECK PASS; the silhouette reads as the requested product (not the "
        "example, not a box) from the front, side and top; the board held, "
        "the modules retained and open, the USB-C reachable."),
    2: ("- The seed's board, modules and ribbons are already packaged. "
        "Verify against the GATE;\n"
        "  change only what fails it.\n"
        "- A module the brief names that the seed lacks: seat or cable it "
        "at its place\n"
        "  (controls under the hands, lights, sensors and the screen where "
        "the eyes need\n"
        "  them); one the brief drops goes with its opening, seat and "
        "route.\n"
        "- cad.bound_of(board, *modules, *ribbons) plus clearance and wall "
        "is the floor: where\n"
        "  the restyle cut into it, grow the volume back - never shrink the "
        "silhouette onto\n"
        "  the board's box.",
        "every piece of hardware lies inside the volume with clearance and "
        "wall to spare on every side, and the level 1 silhouette still "
        "holds."),
    3: ("- The seed's surfaces are already filleted. Verify against the "
        "GATE; change only\n"
        "  what fails it.\n"
        "- A flat or sharp main surface the restyle left: crown, draft or "
        "round it through the\n"
        "  seed's own outline and fillet numbers in the parameter block - "
        "the openings are\n"
        "  already cut, so a new fillet goes in the body code BEFORE its "
        "cuts, never on the\n"
        "  cut body.\n"
        "- Robust forms: straight lines and tangent arcs, or a revolve or a "
        "loft of a few\n"
        "  sections - never many-knot splines.",
        "no sharp or faceted visible edge, every main surface has crown or "
        "draft, and the highlights run on without a break."),
    4: ("- The seed's housing is already hollow, split and screwed. Verify "
        "against the GATE;\n"
        "  change only what fails it.\n"
        "- A thin wall or an overlap the restyle caused is fixed by its "
        "number (wall,\n"
        "  clearance, boss or split position) in the parameter block - never "
        "by a shell of\n"
        "  your own. A part the restyle added gets its own boss and screw "
        "(cad.screw_through\n"
        "  or cad.screw_boss with cad.screw) and its place in intent.json "
        "\"fitted_after\".",
        "every housing is hollow with uniform walls, the parts split on a "
        "designed line and are screwed together, and ./check reports no "
        "overlap and no thin wall."),
    5: ("- The seed's openings, seats and cable routes are already in. "
        "Verify against the GATE;\n"
        "  change only what fails it.\n"
        "- A module added or moved at LEVEL 2 gets its real opening from "
        "its measured box\n"
        "  (cad.opening_for, a key cap, a lens, a hole field, the open ToF "
        "aperture, the\n"
        "  screen window with a bezel, the USB-C pocket), a seat and an "
        "ap.cable route in a\n"
        "  channel or between guide ribs.\n"
        "- An opening the restyle moved off its module's face moves back "
        "onto it.",
        "every working face is exposed through a fitted opening, every "
        "module is held, every ribbon has its route, and the Atech check "
        "passes."),
}

#: R620 (the user, 2026-10-26: "mix relevant atech modules with the 3D cad
#: and use wires to put things like eyes or motors at different places"):
#: the MODULE PLAN. Before it, level 2 seated or cabled only the modules
#: the brief NAMED, so a product the user described without hardware came
#: out with the seed's modules or none, sitting wherever the ports are.
#: Lines added to a level's checklist and gate when build passes
#: module_plan=True (Atech hardware on, switch "module_plan" not off).
MODULE_PLAN = {
    1: ("\n- MODULE PLAN in the brief, one line per module: its job -> the "
        "Atech module ->\n"
        "  where on the product -> seated on port N, or CABLED from port N "
        "and the route.\n"
        "  Plan what a real product of its kind has, not only what the user "
        "named: eyes\n"
        "  (distance_sensor, or lights / the screen as a face), motors "
        "(dc_motor at the\n"
        "  wheel, arm, head or fan it drives), lights where they shine, "
        "buttons under the\n"
        "  fingers, a speaker or microphone where it is heard, a sensor "
        "where it senses,\n"
        "  usbc for power. A module whose job is at a PLACE on the product "
        "is cabled there\n"
        "  (ap.cable, via waypoints inside the body) unless its seat is "
        "already that place;\n"
        "  where a port happens to sit never moves the eyes or the motor.",
        ""),
    2: ("\n- Seat or cable every module in the MODULE PLAN at its planned "
        "place: each cabled\n"
        "  one at its feature (eyes in the head or nose, a motor at what it "
        "drives), its\n"
        "  ribbon inside the volume. A module you drop leaves the plan with "
        "a reason in the\n"
        "  reply.",
        "; every module in the MODULE PLAN is in place, the cabled ones at "
        "their features"),
}

#: R630: the firmware half of the MODULE PLAN (build.firmware_on - the
#: Atech SDK catalog loads): what each module does, then project.yaml.
FIRMWARE_PLAN = {
    1: ("\n- End each MODULE PLAN line with its firmware job (an SDK method "
        "or event).",
        ""),
    2: ("\n- project.yaml (FIRMWARE) lists every module on its build ports "
        "and its code:\n"
        "  does what the MODULE PLAN says; ./check's FIRMWARE lines are clean "
        "or named\n"
        "  in the reply.",
        ""),
}

#: R432/R600: the levels whose checklist carries the archetype's design
#: note. R600 (the user, 2026-10-26: "it overfits too much to be a box
#: now"): an advisory note in the checklist, never a GATE - no level gates
#: on archetype minimums.
ARCHETYPE_LEVELS = (1, 6)
#: R1730: stage 1's note to the user is short (the brief of the nine levels
#: took 25 lines; the plan now holds what most of them said).
STAGE_NOTE_LINES = 12

#: R600: how a level's checklist names the archetype (build.archetype_note).
ARCHETYPE_NOTE = "\n- Design note (advisory, never a gate): %s"

#: R433: the seeded level's time line.
SEEDED_BUDGET = ("\nTIME: about %d min for this level; past %d min on the "
                 "TURN CLOCK add nothing new.")


#: R1404 (INT-C5): LEVEL 1's line for the rejected-designs reference, put
#: in front of REJECTED_ANCHOR in LEVELS[0]'s and SEEDED[1]'s checklist
#: while REJECTED_FILE is in the kit (GUS-5 ships it).
REJECTED_LINE = ("- Read reference/REJECTED.md once: designs people rejected "
                 "on sight.")
REJECTED_ANCHOR = "- intent.json with the user's numbers.\n"
REJECTED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "reference", "REJECTED.md")


def rejected_line():
    """REJECTED_LINE while REJECTED_FILE exists, else ""."""
    return REJECTED_LINE if os.path.isfile(REJECTED_FILE) else ""


def _style_module():
    """atech_style (beside this file), or None when the kit has none."""
    try:
        import atech_style
        return atech_style
    except Exception:                                  # noqa: BLE001
        return None


def load_style(workspace):
    """R1404: the workspace's style (atech_style.load), or None for no
    style, no workspace or no atech_style module. Never raises."""
    S = _style_module()
    if S is None or not workspace:
        return None
    try:
        return S.load(workspace)
    except Exception:                                  # noqa: BLE001
        return None


def detail_targets(style):
    """R1404 (INT-C4): (details, exterior) for the style's detail level, or
    None (no style, an unreadable one, no atech_style module)."""
    S = _style_module()
    if S is None or style is None:
        return None
    try:
        t = S.detail_targets(style)
    except Exception:                                  # noqa: BLE001
        return None
    return tuple(t) if t else None


def _style_wording(style, n, seed):
    """((old, new) edits, [lines to append]) of LEVEL n for `style`."""
    S = _style_module() if style is not None else None
    if S is None:
        return (), []
    try:
        edits = tuple(S.level_edits(style).get(n, ()))
        extra = []
        line = S.level_lines(style).get(n)
        if line:
            extra.append(line)
        if seed and n >= 2:
            line = S.seed_line(style)
            if line:
                extra.append(line)
        return edits, extra
    except Exception:                                  # noqa: BLE001
        return (), []


def _values(details, exterior, flaws, brief_lines, seed=None):
    return {"details": details, "exterior": exterior, "flaws": flaws,
            "brief_lines": brief_lines, "seed": seed or "the seed"}


def budget(n, seed=None):
    """R433: (planned minutes, stop minute) for LEVEL n."""
    if seed:
        return (SEEDED_LEVEL1_MIN if n == 1 else SEEDED_LEVEL_MIN,
                SEEDED_LEVEL_STOP)
    return (LEVEL1_MIN if n == 1 else LEVEL_MIN, LEVEL_STOP)


def level_text(n, details=25, exterior=15, flaws=5, brief_lines=25,
               seed=None, archetype=None, module_plan=False, firmware=False,
               style=None):
    """LEVEL n's block: its title, checklist and gate (1-based).

    R430: `seed` (the example model.py was seeded from) gives the seeded
    wording - LEVEL 1 restyles, LEVELS 2-5 verify, every checklist starts
    with HERO_RULE (R431) and a TIME line ends it (R433). Without a seed the
    text is exactly the unseeded ladder's. R432: `archetype` (a line from
    build.archetype_note) is an advisory checklist line of ARCHETYPE_LEVELS
    (R600: never part of the GATE). R620: `module_plan` adds MODULE_PLAN's
    lines to LEVELS 1 and 2; without it the text is unchanged. R630:
    `firmware` (with module_plan) adds FIRMWARE_PLAN's lines after them.

    R1404: LEVEL 1 carries REJECTED_LINE while reference/REJECTED.md is
    in the kit (INT-C5). `style` (atech_style.load's dict) applies the
    style's level wording (atech_style.level_edits, level_lines and, for a
    seeded LEVEL 2-9, seed_line); None, an unreadable style or no
    atech_style module leave the text as it is."""
    title, phase, checklist, gate = LEVELS[n - 1]
    staged = LEVELS is STAGES
    if staged:
        seed = archetype = None      # R1730: no copied example, no kind note
        brief_lines = min(brief_lines, STAGE_NOTE_LINES)
    v = _values(details, exterior, flaws, brief_lines, seed)
    if seed:
        checklist, gate = SEEDED.get(n, (checklist, gate))
        checklist = HERO_RULE + "\n" + checklist
    if n == 1 and rejected_line():
        checklist = checklist.replace(
            REJECTED_ANCHOR, rejected_line() + "\n" + REJECTED_ANCHOR, 1)
    checklist = checklist.format(**v)
    gate = gate.format(**v)
    hw_plan = HW_STAGE if staged else MODULE_PLAN
    fw_plan = FIRMWARE_STAGE if staged else FIRMWARE_PLAN
    if module_plan and n in hw_plan:
        more = hw_plan[n][0]
        if firmware and n in fw_plan:
            more += fw_plan[n][0]
        # R1745: a stage's hardware lines go before its closing line
        # ("Then STOP ..."), not after it
        at = checklist.rfind(STAGE_STOP) if staged else -1
        if at >= 0:
            checklist = checklist[:at] + more.lstrip("\n") + "\n" + checklist[at:]
        else:
            checklist += more
        gate += hw_plan[n][1]
        if firmware and n in fw_plan:
            gate += fw_plan[n][1]
    if archetype and n in ARCHETYPE_LEVELS:
        checklist += ARCHETYPE_NOTE % archetype
    edits, extra = (), []
    for old_n in (STAGE_STYLE.get(n, ()) if staged else (n,)):
        e, x = _style_wording(style, old_n, seed)
        edits += tuple(e)
        extra += x
    for line in extra:
        checklist += "\n" + line
    text = "%s %d of %d - %s (%s)\n%s\nGATE: %s." % (
        "STAGE" if staged else "LEVEL", n, COUNT, title.upper(), phase,
        checklist, gate.rstrip("."))
    for old, new in edits:
        text = text.replace(old, new)
    if seed:
        text += SEEDED_BUDGET % budget(n, seed)
    return text


def overview():
    """One line per level, for the system prompt."""
    return "\n".join("  %d. %s (%s)" % (i + 1, t, p)
                     for i, (t, p, _c, _g) in enumerate(LEVELS))


def level_message(n, seed=None, **kw):
    """The message Prompt2Product sends to start LEVEL n (n >= 2); `seed` and the
    other keywords go to level_text (R430)."""
    return "%s\n%s" % (level_text(n, seed=seed, **kw), TURN_TAIL)


def is_level_turn(request):
    """True when `request` is Prompt2Product's level message, not the user's."""
    return isinstance(request, str) and request.rstrip().endswith(TURN_TAIL)


# ------------------------------------------------------------------ marker
def _path(workspace):
    return os.path.join(workspace, MARKER)


def read(workspace):
    """The ladder's state {"level": n, "count": N, "seed": name or None}
    (plus "archetype": the design note, when write() was given one - R432),
    or None when no ladder runs in `workspace` (or the marker is not a
    regular file the panel wrote)."""
    p = _path(workspace)
    if not workspace or os.path.islink(p) or not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            state = json.load(fh)
        level = int(state["level"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not 1 <= level <= COUNT:
        return None
    state["level"] = level
    state["count"] = COUNT
    return state


def write(workspace, level, seed=None, archetype=None, look=None):
    """Record LEVEL `level` as the running one (read-only to the agent;
    a link planted at the marker is removed, never followed). R432:
    `archetype` (build.archetype_note's line) is kept for the levels that
    show it; the key is only written when there is one. R1781: `look`
    ({"round": n, "sha": model.py's when the round was sent}) while the
    finished build is being looked over."""
    p = _path(workspace)
    if os.path.islink(p):
        os.unlink(p)
    elif os.path.exists(p):
        os.chmod(p, 0o644)
    tmp = p + ".tmp"
    if os.path.lexists(tmp):
        os.unlink(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        state = {"level": int(level), "count": COUNT, "seed": seed}
        if archetype:
            state["archetype"] = str(archetype)
        if look:
            state["look"] = {"round": int(look["round"]), "sha": look.get("sha")}
        json.dump(state, fh)
        if hasattr(os, "fchmod"):       # not on Windows; the file is the app's
            os.fchmod(fh.fileno(), 0o444)
    os.replace(tmp, p)
    _write_stage(workspace, level)


#: R1730: the file p2p_plan.stage() and ./check read (p2p_plan.STAGE_FILE; a
#: test keeps the two names equal).
STAGE_FILE = ".atech_stage.json"


def stage_name(level):
    """"form" / "build" / "finish" for a stage of the three-stage ladder;
    None for the nine-level ladder (its checks hold the plan in full)."""
    if LEVELS is not STAGES or not 1 <= int(level) <= len(STAGE_NAMES):
        return None
    return STAGE_NAMES[int(level) - 1]


def _write_stage(workspace, level):
    """Say which stage runs, for ./check (R1721: in the form stage the
    plan's printed parts are still to come). Never through a link."""
    p = os.path.join(workspace, STAGE_FILE)
    try:
        if os.path.islink(p):
            os.unlink(p)
        name = stage_name(level) if level is not None else None
        if name is None:
            if os.path.lexists(p):
                os.chmod(p, 0o644)
                os.unlink(p)
            return
        if os.path.exists(p):
            os.chmod(p, 0o644)
        tmp = p + ".tmp"
        if os.path.lexists(tmp):
            os.unlink(tmp)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"stage": name, "level": int(level)}, fh)
        os.replace(tmp, p)
    except OSError:
        pass


def clear(workspace):
    """End the ladder (the user took over with a message of their own)."""
    p = _path(workspace)
    try:
        if os.path.lexists(p):
            os.unlink(p)
    except OSError:
        pass
    _write_stage(workspace, None)


# ------------------------------------------------ R1781: look it over
# Julius, 2026-12-10, on a product whose smooth shell had "little leftover
# bits sticking out": "I suspect a lot of these smaller issues are due to
# the agent not really seeing the spatial relationships of all parts ...
# forcing the agent to actually look at the build (combined with measuring
# tools) and then edit -> iterate is a good pattern, with some limits on
# number of iterations so that it does not loop forever." The last stage's
# own REVIEW line asks for it in words, in the same turn that adds twenty
# details, on a sheet of six small views. So once the last stage has
# passed, Prompt2Product itself sends the agent back to LOOK: at the
# pictures ./check drew of the six sides at full size and of the assembly
# step by step (check._look_pictures). A round that changes nothing ends
# it; LOOK_ROUNDS is the most there are.
LOOK_ROUNDS = 2
LOOK_ROUNDS_ENV = "ATECH_LOOK_ROUNDS"      # 0: no look-over
LOOK_HEAD = "LOOK IT OVER"
LOOK_SIDES = ("front", "back", "left", "right", "top", "bottom")
LOOK_TEXT = """\
%(head)s - round %(n)d of %(of)d. The product is built and passes. Before it
is handed over, look at it the way the person who gets it will.
./check drew it from its six sides, each a full-size picture:
  %(sides)s%(steps)s
1. Read EVERY one of these pictures.
2. For each, write one line: what is there that should not be, or is
   missing. On the sides: a bit that sticks out of a smooth surface, the
   stub or sliver a cut left behind, a part that pokes through another or
   hangs in the air, a gap or a step where two parts should meet, a detail
   that is cut off, mirrored or in the wrong place.%(steps_judge)s
3. Measure what you found before you change it, fix each thing in
   model.py, run ./check and Read again the pictures of what you changed.
   A fix that cannot be made to pass is undone.
If you find nothing, change nothing and say so in one line.
"""
LOOK_STEPS = """
and the assembly one step at a time, in its order (the part a step
puts on is orange at its place and pale where it comes from; what was put
on before it is pale grey; a module on a cable goes into the part that
holds it BEFORE that part goes on, so in its step, and in the step that
plugs its cable in, that part is drawn where it waits - lifted off the
product - and the cable is drawn stretched from there to the board):
  %s"""
LOOK_STEPS_JUDGE = """
   In the steps: a part with nothing to sit on or hold it when it goes on,
   one that has to pass through another to reach its place (a caption
   that says NOT a free way in), one that goes on before what carries it,
   one no hand or tool could reach then, a module with no opening to get
   into its pocket by. Do not judge a cable's length from its step: it is
   drawn stretched, and ./check measures its length itself."""
LOOK_AGAIN = """\
%(head)s - round %(n)d of %(of)d. ./check has drawn the same pictures again
from the build as you left it:
  %(sides)s%(steps)s
Read every one again. Write one line for each: what is still wrong, and
what the last round's fixes broke. Fix it as before: measure, change
model.py, run ./check, look again. If you find nothing, change nothing and
say so in one line.
"""


def look_rounds():
    """How many look-over rounds follow the last level (0: none)."""
    v = os.environ.get(LOOK_ROUNDS_ENV)
    if v is None or not str(v).strip():
        return LOOK_ROUNDS
    try:
        return max(0, min(5, int(v)))
    except ValueError:
        return LOOK_ROUNDS


def look_files(workspace):
    """(the six sides' pictures, the step sheets) ./check left in
    `workspace` (file names; review.LOOK_PREFIX / STEPS_PREFIX)."""
    try:
        names = set(os.listdir(workspace))
    except OSError:
        return [], []
    sides = ["look_%s.png" % k for k in LOOK_SIDES if "look_%s.png" % k in names]
    steps = sorted((n for n in names if re.match(r"steps_\d+\.png$", n)),
                   key=lambda n: int(n[6:-4]))
    return sides, steps


def look_message(n, of, sides, steps=()):
    """The message that sends the agent to look the finished build over
    (round n of `of`); it ends as a level message does (is_level_turn)."""
    v = {"head": LOOK_HEAD, "n": n, "of": of, "sides": ", ".join(sides),
         "steps": LOOK_STEPS % ", ".join(steps) if steps else "",
         "steps_judge": LOOK_STEPS_JUDGE if steps else ""}
    return (LOOK_TEXT if n == 1 else LOOK_AGAIN) % v + TURN_TAIL


def is_look_turn(request):
    """True when `request` is a look-over message (look_message)."""
    return is_level_turn(request) and str(request).lstrip().startswith(LOOK_HEAD)


def _model_sha(workspace):
    import hashlib
    try:
        with open(os.path.join(workspace, "model.py"), "rb") as fh:
            return hashlib.sha1(fh.read()).hexdigest()
    except OSError:
        return None


def _look_over(workspace, state):
    """The next look-over message after the last level, or None when the
    looking is done: every round was used, the last one changed nothing
    (model.py is as it was when the round was sent), or ./check left no
    pictures to look at. The round is recorded in the marker."""
    of = look_rounds()
    look = state.get("look") if isinstance(state.get("look"), dict) else {}
    try:
        done = int(look.get("round") or 0)
    except (TypeError, ValueError):
        done = 0
    sha = _model_sha(workspace)
    if done >= of or (done and sha is not None and sha == look.get("sha")):
        return None
    sides, steps = look_files(workspace)
    if not sides:
        return None
    arch = state.get("archetype")
    write(workspace, state["level"], state.get("seed"),
          arch if isinstance(arch, str) else None,
          look={"round": done + 1, "sha": sha})
    return look_message(done + 1, of, sides, steps)


def look_again(workspace, state=None):
    """The look-over message of the round that runs in `workspace` (a
    stopped run takes it up again), or None when none does."""
    state = read(workspace) if state is None else state
    look = (state or {}).get("look")
    if not isinstance(look, dict):
        return None
    sides, steps = look_files(workspace)
    try:
        n = int(look.get("round") or 0)
    except (TypeError, ValueError):
        return None
    if n < 1 or not sides:
        return None
    return look_message(n, max(n, look_rounds()), sides, steps)


def advance(workspace, **kw):
    """After LEVEL n built cleanly: record n + 1 and return its message, or
    None when no ladder runs or the last level is done (the marker then
    goes, so a later turn is an ordinary one). R1781: after the last level
    come the look-over rounds (_look_over), then None."""
    state = read(workspace)
    if state is None:
        return None
    nxt = state["level"] + 1
    if nxt > COUNT:
        msg = _look_over(workspace, state)              # R1781
        if msg is None:
            clear(workspace)
        return msg
    # R430/R432: the seed and the archetype line ride along to every level
    # (a caller's own keyword wins).
    seed, arch = state.get("seed"), state.get("archetype")
    write(workspace, nxt, seed, arch)
    kw.setdefault("seed", seed)
    kw.setdefault("archetype", arch if isinstance(arch, str) else None)
    # R1404 (INT-C4): the workspace's style and its detail targets, so a
    # caller that passes no keywords (run_eval's lv.advance(ws)) gets them.
    if "style" not in kw:
        kw["style"] = load_style(workspace)
    t = detail_targets(kw["style"])
    if t:
        kw.setdefault("details", t[0])
        kw.setdefault("exterior", t[1])
    return level_message(nxt, **kw)
