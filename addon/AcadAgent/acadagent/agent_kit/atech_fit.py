"""atech_fit - the one source of the Atech print-fit numbers (plan T1).

Everything the fit-first prompt, the kit fit calls (atech_hw, R1730:
hw.pocket, hw.board_cradle, hw.usbc_opening, hw.motor_saddle,
hw.stop_wall; before R1730 the prompt named ac.stop_walls, cad.usbc_port,
ac.saddle, ac.hold_down and ac.cradle, which never existed) and ./check's FIT lines
need is here, so none of them types a fit number of its own:

    FIT          {key: (value, tag, note)}  every number, tagged
    TABLE        {key: "A".."D"}            which prompt table shows it
    KIT_APPLIED  keys a kit call applies itself (left out of the tables;
                 the rules still name them inline through prompt_values())
    STAGES       minute each turn stage starts (./check's TURN CLOCK)
    FORKS        [(request-words regex, example name)], first match wins
    PRESETS      board orientations (plan 4.1 step 1)
    value(key)   the bare value
    text(key)    the value as the prompt prints it ("13.5 x 7.5")
    prompt_values()  {key: text(key)} for str.format of rules R6-R12
    fork_for(request)  the example a new product is seeded from
    render_tables()    prompt text for FIT tables A-D

Tags (plan 4.2):
    CAD  measured from the vendor meshes (frame-2.glb, the module STLs;
         scratchpad fitplan/MEASUREMENTS.md and mods.out)
    EX   proven in a passing example
    STD  from a published standard
    A    an assumption for FDM (0.4 nozzle, 0.2 layer) to confirm with the
         fit coupon (T0); ./check lists the A values a build used
    P    proven on a print (R1210): somebody printed it and it fitted.
         SOURCES says who, when, in which material and where it is
         written down. Most come from Gustav's cad-workflow (Bambu H2S /
         H2D / X2D, 0.4 nozzle): his printers' numbers, to be confirmed on
         ours with the fit coupon (atech_coupon)
    U    the user's own print said so (R1240): a value load_user() put in
         from fit_user.json. It beats every other tag
A tag may join several with "/" ("CAD/A": the hardware number is
measured, the clearance on it is assumed; "P/A": derived from a printed
number by a rule that is itself assumed).

USER VALUES. load_user(path) reads fit_user.json (written by p2p_fitlog
from "how did it fit?") and replaces the values of its active printer and
material profile. Only keys in USER_KEYS can change, each number by at most
USER_SPAN mm: fit classes and hole sizes, never a hardware datum (tag CAD),
a port or a seat tolerance. reset_user() puts the table back.

Board datums are the MEASURED ones (GLB, 2026-10-20), not the plan's draft
row: plan corner radius r 3.0 (ATECH_PRODUCTS.md said ~1), top edge rounded
about r 0.8, 7.00 thick (the STL says 6.49: open item U1), four 3.2 holes
under the spine (ATECH_PRODUCTS.md said none; probably unusable, U12), PCB
1.6 thick, spine plateau at y 4.5 over x 21-39, z 21-99 with a 1 mm 45
degree chamfer down to y 3.5 at x 20/40, z 20/100.

BOARD FIRST (R281, the CAD + electronics mode). hw_mode.electronics() turns
on panel._show_board_first: the real 14-port board is put in the document
and shown BEFORE the agent writes anything, and the CAD is built around it.
So a seeded fork (T5) must never make a second board: model.py takes the
existing one with ap.board_object(doc) (it finds the board by AtechRole,
then by label, and creates one only when none exists) and then sets that
board's Placement for the fork's preset (PRESETS) before any ap.seat.
BOARD_FIRST below records this for the seeding code and its tests.

Pure python: no FreeCAD import, so the prompt builder, the eval harness and
the unit tests can read it anywhere.
"""
import re

#: In CAD + electronics mode the board is already in the document when the
#: agent starts (panel._show_board_first). Seeded forks reuse it through
#: ap.board_object(doc) and only set its Placement for the preset.
BOARD_FIRST = True

TAGS = ("CAD", "EX", "STD", "A", "P", "U")

# --------------------------------------------------------------------- FIT
# value: a number, a tuple of numbers (sizes "a x b", ranges lo..hi are
# named *_x/_y/_z or *_range), a dict, or a string.
FIT = {
    # ---- A. hardware datums (board frame: X 0-60 across, Y up with the
    # PCB top at y 0, Z 0-120 along). Source: MEASUREMENTS.md table A.
    "board_x": ((0.013, 59.988), "CAD", "board outline across (carrier frame)"),
    "board_z": ((0.013, 119.988), "CAD", "board outline along"),
    "board_y": ((-2.50, 4.50), "CAD", "underside to spine top"),
    "board_thickness": (7.00, "CAD",
                        "GLB 7.00 (y -2.50..+4.50); the STL says 6.49 "
                        "(top 3.99): conflict, caliper a board (U1)"),
    "board_corner_r": (3.0, "CAD", "plan corner radius, all four corners"),
    "board_edge_r": (0.8, "CAD", "top outer edge rounding (bottom about 0.6)"),
    "board_edge_r_bottom": (0.6, "CAD", "bottom outer edge rounding"),
    "board_underside_y": (-2.50, "CAD",
                          "flat over the whole footprint, nothing below it"),
    "pcb_thickness": (1.60, "CAD", "PCB y -1.60..0, inset 1.0 in the carrier"),
    "pcb_corner_r": (2.0, "CAD", "PCB plan corner radius"),
    "carrier_rim": (0.9, "CAD",
                    "tray rim 0.85-1.0 wide, flush with the PCB top: "
                    "the surface a ledge may bear on"),
    "board_hole_d": (3.2, "CAD", "PCB hole diameter"),
    "board_holes": (((25.0, 25.0), (35.0, 25.0), (25.0, 95.0), (35.0, 95.0)),
                    "CAD",
                    "four PCB holes (x, z), 10 x 70 pattern, UNDER the "
                    "spine, tray solid below: not usable for mounting (U12)"),
    "spine_top_y": (4.50, "CAD", "spine plateau height (STL says 3.85)"),
    "spine_plateau_x": ((21.0, 39.0), "CAD", "flat spine top across"),
    "spine_plateau_z": ((21.0, 99.0), "CAD", "flat spine top along"),
    "spine_frame_x": ((20.0, 40.0), "CAD", "spine footprint across"),
    "spine_frame_z": ((20.0, 100.0), "CAD", "spine footprint along"),
    "spine_chamfer": (1.0, "CAD", "45 deg chamfer, y 3.5 to 4.5"),
    "spine_ledge_y": (2.50, "CAD",
                      "ledges x 16.85-20 / 40-43.2 and z 16.85-20 / "
                      "100-103.2 beside the port rows"),
    "module_proud": ((0.37, 0.67), "CAD",
                     "seated modules stand this far past the board edge"),
    "module_h": (9.54, "CAD", "module case top above the PCB top"),
    "module_size": (19.5, "CAD", "1-connector module, square"),
    "two_connector": ((39.5, 19.5), "CAD",
                      "screen and microphone; speaker 40 x 40"),
    "speaker_box": ((40.0, 40.0, 20.2), "CAD",
                    "20.6 past the board edge, 20.2 tall"),
    "speaker_overhang": (20.6, "CAD", "speaker past the board edge"),
    "motor_overhang": (20.4, "CAD",
                       "dc_motor gearbox past the edge (box 39.5 long)"),
    "motor_shaft": ((3.0, 8.8), "CAD",
                    "dc_motor shaft d 3.0, tip 8.8 past the box "
                    "(29.2 past the board edge)"),
    "motor_shaft_flat": (2.5, "CAD",
                         "dc_motor D-shaft across the flat (module STL: "
                         "2.998 round, 2.500 across; R1210)"),
    "usbc_mouth": ((10.0, 3.5), "CAD",
                   "receptacle, 8.26 deep, 0.25 proud; position from "
                   "atech_geom.socket_face"),
    "ribbon": ((14.0, 0.6), "CAD",
               "stand-in ribbon; straight 3.7 board end, 14.5 module end"),
    "slide_travel": (19.12, "CAD", "slide-in travel (speaker 19.4)"),

    # ---- B. working faces (plan 4.2 B); value = the numbers a kit call
    # or ./check reads, note = the rule the prompt prints.
    "face_screen": ({"active": (25.6, 13.5), "window_min": (27.0, 15.0),
                     "bezel": (0.8, 1.5)}, "CAD/EX",
                    "active 25.6 x 13.5; window >= 27 x 15; bezel recess "
                    "0.8-1.5"),
    "face_distance_sensor": ({"aperture_min": (10.0, 6.0),
                              "per_2mm_wall": 1.0, "chamfer_deg": 15.0},
                             "CAD/A",
                             "aperture >= 10 x 6 + 1.0/side per 2 of wall, "
                             "or 15 deg chamfer; no glass"),
    "face_light": ({"field": (17.0, 17.0), "lens_gap": 0.4}, "CAD/A",
                   "LED field 17 x 17 open, or a separate lens 0.4 off"),
    "face_button": ({"cap_clear": 0.3, "cap_lift": 0.2}, "A",
                    "separate key cap in cap + 0.3; rests 0.2 over the "
                    "actuator; travel unknown"),
    "face_speaker": ({"open_min": 0.40, "seal_gap": 0.2, "air": 1.5},
                     "EX/A",
                     "grille over the cone >= 40 % open; seal ring 0.2 "
                     "off; >= 1.5 air"),
    "face_microphone": ({"open_min": 0.30, "port_d_min": 1.0,
                         "port_len_max": 2.0, "gasket": 0.2}, "A",
                        "grille over the whole face >= 30 % open (port "
                        "position unknown)"),
    "face_temp_humidity": ({"vent_faces": 2, "vent_mm2": 30.0}, "A",
                           "own chamber at the outer wall; vents on 2 "
                           "faces >= 30 mm2 each"),
    "face_orientation": ({}, "A", "no opening; mount rigidly"),
    "face_dc_motor": ({"bearing_d": 3.5}, "CAD/A",
                      "shaft through a 3.5 hole it turns in (assumed); a "
                      "wheel or hub goes on with cad.wheel(flat=...) or "
                      "cad.d_bore; saddle under the gearbox"),
    # ./check FIT faces thresholds (share of rays that reach air).
    "face_open": ({"light": 0.60, "button": 0.60, "speaker": 0.25,
                   "microphone": 0.25, "screen": 1.00}, "A",
                  "FIT faces pass share: light/button 60 %, sound 25 %, "
                  "screen 100 % of the active area"),

    # ---- C. FDM fit classes (per side; "Z" = the part's own print Z).
    # R1730: the module pocket and the board recess that printed
    "pocket_clear": (0.90, "P",
                     "drawn per side round a 1x1 module's case in a pocket "
                     "it drops into: 0.4 per side bound, 0.9 went in "
                     "(atech_hw.pocket)"),
    "pocket_corner_r": (2.2, "P",
                        "most corner radius of a module pocket: an r3 corner "
                        "bound on the modules' r1.5 case corners "
                        "(atech_hw.pocket)"),
    "module_corner_r": (1.5, "CAD",
                        "the 1x1 modules' case corners (Gustav's cad_solids, "
                        "button; the module STLs agree)"),
    "board_recess_clear": (0.60, "P",
                           "drawn per side round the board in the recess it "
                           "drops into: 0.3 was too tight, 0.6 went in "
                           "(atech_hw.board_cradle)"),
    "module_floor_gap": (0.30, "P/A",
                         "a surface round the board stays this far under the "
                         "modules' undersides: a deep pocket hit the module "
                         "bodies (v1 of the printed scale); the 0.3 is "
                         "Gustav's rule, not a measured fit"),
    "slide": (0.30, "A",
              "cavity round hardware, corridors, cabled pockets. Known from "
              "a print: a sleeve drawn at exactly the board socket's width "
              "(15.6) did not slide on. It is drawn 0.30 per side wider "
              "since (cad-workflow module_cases/modules.py), but no fit of "
              "that is on record: assumed until the fit test says"),
    "fence": (0.25, "A", "fence to board frame edge"),
    "fence_top_mod": (-0.3, "CAD", "fence top y on an edge with modules"),
    "rib": (1.2, "A", "fence and rib width"),
    "stop": (0.20, "A", "stop wall or land to a module's outboard face"),
    "backlash_max": (0.50, "CAD/A",
                     "stop + 0.30 proud spread; about 2.1 of pin "
                     "engagement left"),
    "preload": (0.10, "A", "hold-down rib modelled into the spine"),
    "preload_tip": (0.8, "A", "hold-down rib tip width"),
    "preload_max": (0.30, "A", "most preload overlap ./check allows"),
    "layer": (0.2, "A", "Z gaps are 0 or at least this"),
    "hole_z": (0.2, "A", "added in Z to round holes with a horizontal axis"),
    # R1295: was 0.00 "as modelled". With the hole shrink a pin drawn at
    # its hole's size prints as an interference of 0.25, the bore that had
    # to be drilled. 0.15 per side is the press class of the fit bands
    # (hole_for(3.0, "press") = 3.3); no printed pin is on record: assumed.
    "press": (0.15, "A", "per side as drawn, a printed pin pressed in a "
                         "printed hole (3 mm pin: hole drawn 3.3)"),
    "rotate": (0.25, "A", "radial, printed pin turning in a hole"),
    "lip_loose": (0.20, "A", "lid lip, loose"),
    "lip_friction": (0.15, "A", "lid lip, friction"),
    "bearing_d3": (3.5, "A",
                   "hole a 3 mm shaft TURNS in: assumed, one step looser "
                   "than the 3.4 push fit that printed. No turning fit was "
                   "printed"),
    "dbore_d3": ((3.40, 2.90), "P",
                 "push-fit hub on the dc_motor D-shaft: bore / across the "
                 "flat = shaft 3.0 / 2.5 + 0.2 per side, in PETG and "
                 "PETG-CF (no PLA record). 3.1 had to be drilled open, "
                 "3.3 went on only while warm"),
    "dbore_depth": (12.0, "P",
                    "blind D-bore depth (the shaft is 8.8 long), 0.5 "
                    "lead-in at its mouth"),
    "hole_shrink": (0.25, "P/A",
                    "a printed round hole comes out about this much under "
                    "its drawn diameter (0.4 nozzle): worked out from how "
                    "the motor bores fitted, not measured on a hole"),
    # R1295 (review): these bands are anchored on what printed, not on
    # partsmith's FIT_BANDS (those are judged on the modelled part and were
    # never calibrated; read as as-printed they called the 3.1 bore that
    # had to be drilled a valid press fit). On the 3.0 D-shaft, as printed:
    # 3.1 drawn = -0.15, drilled open; 3.3 = +0.05, "super tight, worked
    # when hot"; 3.4 = +0.15, the push fit. The two looser bands are
    # assumed. The bands touch, so every clearance has one class.
    "fit_bands": ({"press": (0.00, 0.10), "push": (0.10, 0.20),
                   "running": (0.20, 0.40), "clearance": (0.40, 1.00)}, "P/A",
                  "fit classes, AS PRINTED hole minus shaft (diametral): "
                  "press went on hot or with force, push is the bore the "
                  "wheels shipped with (both from the motor shaft's "
                  "D-bores, PETG / PETG-CF, carried over to round holes); "
                  "running a shaft that turns and clearance a bolt are "
                  "assumed. Under 0 it has to be drilled"),
    "fit_targets": ({"press": 0.05, "push": 0.15, "running": 0.25,
                     "clearance": 0.50}, "P/A",
                    "the as-printed clearance cad.shaft_hole aims at for "
                    "each class; the hole is drawn hole_shrink larger"),
    "pilot": ({"M2": 1.7, "M2.5": 2.1, "M3": 2.5}, "A",
              "thread-forming pilot, depth >= 2.5 d"),
    "insert": ({"M2": 3.2, "M2.5": 3.6, "M3": 4.0}, "A",
               "heat-set insert hole, depth insert + 0.5"),
    "boss_od_rule": ("max(2.5d, 5.0)", "A", "screw boss outer diameter"),
    "wall": (2.0, "EX", "wall thickness"),
    "wall_min": (1.2, "A", "3 perimeters at 0.4"),
    "corner_keepout": (5.0, "EX",
                       "hardware corner to a rounded inner wall (round-1 "
                       "lesson)"),
    "air_speaker": (1.5, "EX/A", "air over a speaker"),
    "pad_min": ((6.0, 6.0), "A", "pad under the board behind a button"),
    "pin_min": (5.0, "A", "thinnest horizontal printed pin"),
    "snap_strain": ({"PLA": 0.015, "PETG": 0.03}, "A",
                    "snap_fit_pair max_strain"),
    "material": ("PLA", "A", "default material"),
    "bed_face_min": (0.30, "A", "FIT bed: flat face share of the footprint"),
    "desk_tol": (0.05, "A", "FIT desk: product minimum z = 0 within this"),
    "retain_cover": (0.30, "A", "FIT retain: share of the outboard face "
                                "covered within stop +/- 0.1"),

    # ---- D. USB-C and cables.
    "usbc_open": ((13.5, 7.5), "STD/A",
                  "full wall depth; clears a ~12.35 x 6.5 USB-IF overmold"),
    "usbc_r": (3.25, "STD/A", "usbc_open corner radius"),
    "usbc_plug_body": ((12.35, 6.5), "STD/A",
                       "a USB-C plug's overmold, the ~12.35 x 6.5 USB-IF "
                       "size usbc_open's note names (not re-read from the "
                       "standard here): the body hw.usbc_opening must clear"),
    "usbc_keepout": ((13.5, 7.5, 25.0), "A", "kept clear outward"),
    "usbc_land": ((1.5, 0.2), "CAD/A",
                  "lands over/under the receptacle: width, gap"),
    "ribbon_channel": (16.0, "A", "ribbon 14 + 1 per side"),
    "ribbon_gap": (0.5, "A", "ribbon to any part"),
    "fold_allow": (1.8, "A", "per 45 deg fold, 3 x ribbon thickness"),
    "ribbon_bend_r": (3.0, "A", "minimum bend (FFC datasheet pending)"),
    "ribbon_clamp": (0.7, "A", "clamp rib gap over the ribbon, within 5 "
                               "of each plug"),
}

#: Which prompt table shows a key ("A".."D"); a key not here is for the kit
#: or ./check only.
TABLE = {}
for _k in ("board_x", "board_z", "board_y", "board_thickness",
           "board_corner_r", "board_edge_r", "board_underside_y",
           "pcb_thickness", "board_holes", "spine_top_y", "spine_plateau_x",
           "spine_plateau_z", "spine_ledge_y", "module_proud", "module_h",
           "two_connector", "speaker_box", "motor_overhang", "motor_shaft",
           "usbc_mouth", "ribbon"):
    TABLE[_k] = "A"
for _k in ("face_screen", "face_distance_sensor", "face_light",
           "face_button", "face_speaker", "face_microphone",
           "face_temp_humidity", "face_orientation", "face_dc_motor"):
    TABLE[_k] = "B"
for _k in ("slide", "fence", "fence_top_mod", "rib", "stop", "backlash_max",
           "preload", "preload_tip", "layer", "hole_z", "press", "rotate",
           "lip_loose", "lip_friction", "bearing_d3", "dbore_d3",
           "dbore_depth", "hole_shrink", "pilot",
           "insert", "boss_od_rule", "wall", "wall_min", "corner_keepout",
           "air_speaker", "pad_min", "pin_min", "snap_strain", "material"):
    TABLE[_k] = "C"
for _k in ("usbc_open", "usbc_r", "usbc_keepout", "usbc_land",
           "ribbon_channel", "ribbon_gap", "fold_allow", "ribbon_bend_r",
           "ribbon_clamp"):
    TABLE[_k] = "D"
del _k

#: Keys a kit call applies itself (plan T3): the rules still quote them
#: inline, but the tables leave them out to save prompt length.
KIT_APPLIED = frozenset((
    # R1730: no kit call draws fences (hw.board_cradle draws a recess
    # instead, board_recess_clear); rib is hw.pocket's cap and
    # hw.stop_wall's wall
    "fence", "fence_top_mod", "rib",
    # R1730: no kit call draws the board's preload rib yet
    "preload", "preload_tip",
    "usbc_r", "usbc_keepout", "usbc_land",           # hw.usbc_opening
    "pilot", "insert", "boss_od_rule",               # ad.screw_boss
    "dbore_d3", "dbore_depth",                       # cad.wheel(flat=True), cad.d_bore
    # R1730: cad.split's groove is the loose lid lip (0.2, as it always
    # drew); this said lip_friction (0.15), which no kit call applies
    "lip_loose",                                     # cad.split default
))

#: The {placeholders} of prompt rules R6-R12 and procedure 4.1 (plan 3.4).
RULE_KEYS = (
    "stop", "slide", "usbc_open", "usbc_r", "usbc_keepout", "ribbon_gap",
    "ribbon_channel", "fold_allow", "ribbon_bend_r", "ribbon_clamp", "layer",
    "hole_z", "pin_min", "material", "corner_keepout", "wall", "wall_min",
    "air_speaker", "fence", "rib", "fence_top_mod", "pad_min", "preload_tip",
    "preload", "backlash_max", "lip_loose", "boss_od_rule", "snap_strain",
)
#: R1220: placeholders of the rules added after that plan (SHAFTS).
RULE_KEYS_R1220 = ("hole_shrink",)

# ----------------------------------------------------------------- sources
#: R1210: where each printed (P) number comes from. "ref" is a path in
#: Gustav's cad-workflow repository (snapshot of 2026-11-26). A key whose
#: tag has P must be here (test_cadwf_r1210).
_GUSTAV = "Gustav (cad-workflow)"
_BAMBU = "Bambu H2S / H2D / X2D, 0.4 nozzle"
SOURCES = {
    "dbore_d3": {
        "by": _GUSTAV, "date": "2026-10-26", "printer": _BAMBU,
        "material": "PETG, PETG-CF",
        "ref": "builds/wheels/wheel.py (BORE_CLR 0.2), builds/wheels/"
               "README.md; confirmed by Gustav 2026-11-27",
        "result": "customer wheels printed on the X2D, H2S and H2D and "
                  "shipped with kits; drawn 3.1 / 2.6 had to be drilled "
                  "open, 3.3 / 2.8 (PETG, H2S / H2D) was 'super tight, "
                  "worked when hot'. No PLA fit on record"},
    "dbore_depth": {
        "by": _GUSTAV, "date": "2026-10-26", "printer": _BAMBU,
        "material": "PETG, PETG-CF",
        "ref": "builds/wheels/wheel.py (BORE_DEPTH 12)",
        "result": "the same wheels"},
    "hole_shrink": {
        "by": _GUSTAV, "date": "2026-10-20", "printer": _BAMBU,
        "material": "PETG",
        "ref": "builds/wheels/README.md (the rule Gustav set after the "
               "first wheel)",
        "result": "not measured on a hole: worked out from the D-bore "
                  "verdicts (drawn 3.1 drilled open, 3.3 tight until "
                  "warm, 3.4 shipped). The testfit pucks were printed; "
                  "their result is not on record"},
    "fit_bands": {
        "by": _GUSTAV, "date": "2026-10-26", "printer": _BAMBU,
        "material": "PETG, PETG-CF",
        "ref": "builds/wheels/README.md (the bore's history on the 3.0 "
               "D-shaft)",
        "result": "press and push only: drawn 3.1 was drilled open, 3.3 "
                  "was 'super tight, worked when hot', 3.4 is the push fit; "
                  "running and clearance are assumed"},
}
SOURCES["fit_targets"] = SOURCES["fit_bands"]
# R1730: the pocket and recess numbers atech_hw draws with
SOURCES["pocket_clear"] = {
    "by": _GUSTAV, "date": "2026-10-26", "printer": "Bambu H2S, 0.4 nozzle",
    "material": "PETG-CF",
    "ref": "builds/box_insert/insert.py (P1S = 21.3, P1 = 20.3) and its "
           "README, 'Small tray v3'",
    "result": "the 1-port cells drawn 20.3 for the 19.5 case (0.4 per side) "
              "were 'way too tight for the 1x1 modules'; drawn 21.3 (0.9 per "
              "side) they go in"}
SOURCES["pocket_corner_r"] = {
    "by": _GUSTAV, "date": "2026-10-26", "printer": "Bambu H2S, 0.4 nozzle",
    "material": "PETG-CF",
    "ref": "builds/box_insert/insert.py (R_POCKET_1P = 2.2) and its README, "
           "'Small tray v3'",
    "result": "r3 pocket corners bound on the modules' r1.5 corners (0.06 mm "
              "left along the diagonal before shrink); pockets under 25 mm "
              "got r2.2"}
SOURCES["board_recess_clear"] = {
    "by": _GUSTAV, "date": "2026-11-26", "printer": _BAMBU,
    "material": "not recorded",
    "ref": "partsmith/models/scale_dims.py (MB_CLEAR = 0.6, 'v4: was 0.3, "
           "too tight')",
    "result": "the board in its bottom cover did not drop into a recess "
              "drawn 0.3 per side; 0.6 per side is what v4 used. His board "
              "was in its 62 x 122 bottom cover; the fit is taken as the "
              "same for the board's own outline"}
SOURCES["module_floor_gap"] = {
    "by": _GUSTAV, "date": "2026-11-26", "printer": _BAMBU,
    "material": "not recorded",
    "ref": "partsmith/models/scale_dims.py (header comment: 'the base surface "
           "around the board must stay >= 0.3 mm below ... (v1 bug)')",
    "result": "v1 sat the board in a deep pocket and the module bodies hit "
              "the base; the 0.3 is the rule he then drew with"}


def source(key):
    """SOURCES[key] as one line, or "" when the key has no print source."""
    s = SOURCES.get(key)
    if not s:
        return ""
    return "%s, %s, %s, %s: %s (%s)" % (
        s["by"], s["date"], s["material"], s["printer"], s["result"],
        s["ref"])


# ------------------------------------------------------------- fit classes
def printed_clearance(hole_d, shaft_d):
    """The diametral clearance a hole drawn hole_d leaves round a shaft of
    shaft_d once printed (the hole shrinks by hole_shrink)."""
    return float(hole_d) - value("hole_shrink") - float(shaft_d)


FIT_ORDER = ("press", "push", "running", "clearance")


def fit_word(clearance):
    """The class of an AS-PRINTED diametral clearance: "interference" under
    0 (it has to be drilled), then press, push, running, clearance, and
    "loose" past the last band. The bands touch: a value on a boundary
    belongs to the looser one."""
    c = round(float(clearance), 6)
    bands = value("fit_bands")
    if c < bands[FIT_ORDER[0]][0]:
        return "interference"
    for name in FIT_ORDER:
        if c < bands[name][1]:
            return name
    return "loose"


def hole_for(shaft_d, fit="running"):
    """The diameter to DRAW a round hole for a shaft of shaft_d so that it
    prints with fit's clearance (fit_targets; shrink added, rounded to
    0.05). On a 3 mm shaft: press 3.3, push 3.4, running 3.5."""
    targets = value("fit_targets")
    if fit not in targets:
        raise KeyError("atech_fit.hole_for: fit must be one of %s"
                       % ", ".join(FIT_ORDER))
    d = float(shaft_d) + targets[fit] + value("hole_shrink")
    return round(round(d / 0.05) * 0.05, 2)


_BOSS_RULE = re.compile(r"^\s*max\(\s*([0-9.]+)\s*d\s*,\s*([0-9.]+)\s*\)\s*$")


def boss_od(d):
    """R1730: the outer diameter of a screw boss for an M`d` screw, read
    from boss_od_rule ("max(2.5d, 5.0)"): the number cad.screw_boss
    draws, so the rule the prompt prints and the boss agree."""
    m = _BOSS_RULE.match(str(value("boss_od_rule")))
    if not m:
        raise ValueError("atech_fit: boss_od_rule %r is not 'max(<k>d, <mm>)'"
                         % (value("boss_od_rule"),))
    return max(float(m.group(1)) * float(d), float(m.group(2)))


# ------------------------------------------------------------- user values
#: R1240: the fit values a user's own prints may replace, and by how much.
#: Fit classes and hole sizes only: no hardware datum, port or seat number.
USER_KEYS = frozenset((
    "slide", "fence", "stop", "press", "rotate", "lip_loose", "lip_friction",
    "bearing_d3", "dbore_d3", "hole_shrink", "hole_z", "preload",
))
USER_SPAN = 1.0
#: key -> {"value", "note", "date", "profile"} of the user values now in FIT
USER = {}
_BASE = {}


def _numbers(v):
    """v as a tuple of floats when it is a number or a flat tuple/list of
    numbers, else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return (float(v),)
    if isinstance(v, (tuple, list)) and v and all(
            isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return tuple(float(x) for x in v)
    return None


def table_value(key):
    """FIT[key]'s value as the table has it, whatever the user's prints put
    in its place."""
    return _BASE.get(key, FIT[key])[0]


def user_value(key, val):
    """`val` as a user value for `key`, shaped like the table's (a number
    or a tuple). Raises ValueError when the key may not change, the value
    has another shape than the table's, or a number is more than USER_SPAN
    from it. Changes nothing."""
    if key not in USER_KEYS:
        raise ValueError("%r is not a value a print result may change "
                         "(only: %s)" % (key, ", ".join(sorted(USER_KEYS))))
    base = _BASE.get(key, FIT[key])
    old = _numbers(base[0])
    new = _numbers(val)
    if old is None or new is None or len(old) != len(new):
        raise ValueError("%s: expected %d number(s) like %r, got %r"
                         % (key, len(old or ()), base[0], val))
    for a, b in zip(old, new):
        if b != b or abs(b - a) > USER_SPAN + 1e-9:
            raise ValueError("%s: %g is more than %g mm from the table's %g"
                             % (key, b, USER_SPAN, a))
        if b < 0:
            raise ValueError("%s: %g is below zero - a clearance or a hole "
                             "size cannot be negative" % (key, b))
    if key == "dbore_d3" and not (new[0] / 2.0 < new[1] < new[0]):
        raise ValueError("dbore_d3: %g across the flat is not a D in a %g bore "
                         "(it must be between half the bore and the bore)"
                         % (new[1], new[0]))
    return new[0] if isinstance(base[0], (int, float)) else new


def set_user(key, val, note="", date="", profile=""):
    """Put the user's own printed value for `key` into FIT (tag U). Raises
    ValueError as user_value does."""
    shaped = user_value(key, val)
    base = _BASE.get(key, FIT[key])
    _BASE.setdefault(key, FIT[key])
    why = "your print" + ((" (%s)" % profile) if profile else "") \
        + ((", " + date) if date else "") + ((": " + note) if note else "") \
        + "; the table had %s" % _fmt(base[0], key)
    FIT[key] = (shaped, "U", why)
    USER[key] = {"value": shaped, "note": note, "date": date,
                 "profile": profile}
    return shaped


def reset_user():
    """Take every user value out again."""
    for key, entry in _BASE.items():
        FIT[key] = entry
    _BASE.clear()
    USER.clear()


def apply_user(data):
    """Apply a parsed fit_user.json: the values of its active profile.
    Returns (applied keys, [(key, why refused)]). Starts from the table."""
    reset_user()
    applied, refused = [], []
    if not isinstance(data, dict):
        return applied, [("", "fit_user.json is not an object")]
    profiles = data.get("profiles")
    name = data.get("active")
    prof = profiles.get(name) if isinstance(profiles, dict) \
        and isinstance(name, str) else None
    if not isinstance(prof, dict):
        return applied, refused
    values = prof.get("values")
    for key, rec in sorted((values if isinstance(values, dict) else {}).items()):
        rec = rec if isinstance(rec, dict) else {"value": rec}
        try:
            set_user(key, rec.get("value"), note=str(rec.get("note") or ""),
                     date=str(rec.get("date") or ""), profile=str(name or ""))
            applied.append(key)
        except (ValueError, KeyError) as exc:
            refused.append((key, str(exc)))
    return applied, refused


def load_user(path):
    """Read fit_user.json at `path` and apply it. Never raises: with a
    missing or broken file the table's own values count (values an earlier
    call put in are taken out). Returns the applied keys."""
    import json
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        reset_user()
        return []
    return apply_user(data)[0]


# ------------------------------------------------------------------ stages
#: Minute of the turn each stage starts (assumed; retune from Phase 0).
STAGES = {"A": 0, "B": 12, "C": 28, "STOP": 48}


def stage_at(minutes):
    """The stage a turn is in after `minutes`."""
    cur = "A"
    for name, start in sorted(STAGES.items(), key=lambda kv: kv[1]):
        if minutes >= start:
            cur = name
    return cur


# ------------------------------------------------------------------- forks
#: (request-words regex, example name); the first match wins (plan 5).
# R414: each showcase archetype forks its own example (ATECH_PRODUCTS.md
# section 0A says the same). First match wins: the tank before the car
# words, the robot before the clock / fan / weather / speaker words ("a
# speaker robot" is a robot), the fan before the lamp words ("a desk fan
# with lights" is a fan).
FORKS = [
    # R1030: ten products in ten kinds (2026-11-20), first: a tea timer
    # before the clock's "timer", a star projector before the lamp
    # words, a drawing robot before the robots
    (r'\b(tea[- ]?(timers?|steepers?|brewers?|dunkers?)|tea ?bag (lifters?|dippers?|dunkers?|timers?)|(auto(matic)?|smart) tea (makers?|brewers?|steepers?)|steeping (timers?|machines?))\b', 'tea_steeper'),
    (r'\b(mail ?box(es)?|letter ?box(es)?|post ?box(es)?|parcel ?box(es)?|mail ?(sensors?|alerts?|notifiers?|flags?)|(post|mail|letters?) (has )?(arrives?|arrived|came|comes))\b', 'mail_notifier'),
    (r'\b((smart |drinks? |water |bottle |cup |mug )?coasters?|(water|hydration|drinking) (reminders?|trackers?)|bottle (bases?|stands?)|forget to drink|remind me to drink)\b', 'hydration_coaster'),
    (r'\b((star|night[- ]?sky|galaxy|starry[- ]?sky|constellation|nebula) (projectors?|lamps?|night ?lights?|balls?)|planetarium( night ?light| lamp)?|(nursery|ceiling) projectors?|stars? on (the|my|his|her|their) ceiling|ceiling with stars)\b', 'star_projector'),
    (r'\b(filament (dry ?box|dryer|storage|box|cabinet)s?|dry ?box(es)?|spool (dry ?box|box|dryer|holder)s?|desiccant (box|cabinet)s?|(3d[- ]?)?printer filament (box|storage))\b', 'filament_dryer'),
    (r'\b(now[- ]playing|record (?:stand|sleeve|ledge|display|holder)|vinyl (?:stand|display|ledge|holder)|album (?:stand|display|sleeve)|lp (?:stand|display)|(?:album|record|song|track)s? (?:i\x27?m|i am|that\x27?s|that is) (?:listening to|playing))\b', 'vinyl_stand'),
    (r'\b(draw(ing)?[ -]?(ro)?bots?|turtle[ -]?(ro)?bots?|logo turtles?|(pen|floor)[ -]?plotter( robots?)?|sketch[ -]?bots?|doodle[ -]?bots?|robots? that draws?|robot turtles?|(draws?|drawing) (with a pen|pictures|on paper))\b', 'drawing_bot'),
    (r'\b(key[ -]?(hooks?|racks?|holders?|hangers?)|key boards?|who\'?s home|(entryway|hallway) (organi[sz]ers?|keys?))\b', 'key_hook'),
    (r'\b((automatic |auto[- ]?)?(tennis )?ball (launch|throw|shoot|pitch)(er|ers|ing machines?)|fetch (machines?|toys?|launchers?)|plays? fetch|(pitching|throwing) machines?)\b', 'ball_launcher'),
    (r'\b(moles?[ -]?(bop|bopper|bopping|game|bash(er|ing)?|smash(er|ing)?|hunt)s?|(bop|bonk|smack|hit|whack|tap|boop)(ping)?[ -]?(the|a|some)?[ -]?(light[- ]?up |glowing )?moles?|moles? (that )?(pop|light)|reaction (games?|testers?|trainers?|timers? game)|reflex (games?|trainers?|testers?)|(light[- ]up|glowing) (button|target)s? games?|(tap|hit|bop) the lights? games?)\b', 'mole_bop'),
    # R990: ten more products (2026-11-17), first: a cat toy before the
    # motion light's "motion-activated", a drum pad before the giant
    # button's "soundboard", a cloud lamp before the lamp words
    (r'\b((thunder|storm|rain|lightning|cumulus|fluffy|puffy|cotton)[ -]?clouds?|clouds? (lamps?|lights?|night ?lights?)|(storm|thunder|lightning) (lamps?|lights?))\b', 'cloud_lamp'),
    (r'\b(on[- ]?air|recording light|studio light|busy light|tally light|do[- ]not[- ]disturb (?:sign|light)|in[- ]a[- ]meeting (?:sign|light))\b', 'on_air_sign'),
    (r'\b(theremin|air (?:instrument|synth|harp)|touchless (?:instrument|synth)|gesture (?:synth|instrument)|(?:wave|waving) (?:your |my )?hand.{0,40}(?:music|pitch|note|sound|play)|(?:instrument|music|notes?|synth)\b.{0,60}\b(?:wave|waving) (?:your |my )?hands?)', 'theremin'),
    (r'\b(piggy ?banks?|coin (banks?|counters?|pigs?)|money ?box(es)?|savings (jars?|banks?|pigs?))\b', 'piggy_bank'),
    (r'\b(sourdough|levain|(sourdough |bread )?starter (jar|monitor|tracker)|(smart|sensor) (jar )?lids?|jar lids?|ferment(ation|ing)? (jar|monitor|lid)s?|kombucha (jar|monitor)s?|mason jar)\b', 'starter_jar'),
    (r'\bdice\b.*\b(tower|roller|tray|keep|castle)\b|\b(tower|castle)\b.*\bdice\b|\bdice (roller|counter)\b', 'dice_tower'),
    (r'\b(cat (toys?|teasers?|wands?)|kitt(y|en) toys?|(feather|teaser) (wands?|toys?)|pet teasers?|feather teasers?|wand toys?|(interactive|automatic|motion[- ]?(activated|triggered|sensing)) (cat|kitten|pet) toys?)\b', 'cat_wand'),
    (r'\b(finger[ -]?drums?|drum[ -]?(pads?|machines?|controllers?)|beat[ -]?(pads?|makers?|machines?)|sampler[ -]?pads?|pad[ -]?controllers?|mpc)\b', 'drum_pad'),
    (r'\b(pill ?(box|boxes|organi[sz]ers?|reminders?|cases?|dispensers?|trays?)|medication (reminder|organi[sz]er|box)s?|medicine (box|organi[sz]er)s?|(weekly|daily|7[- ]?day) pills?)\b', 'pill_box'),
    (r'\b(fortune (telling )?ball|magic (answer |8 )?ball|crystal ball|oracle (ball|orb)|decision ball|shake(-| )to(-| )answer|yes[- /]no ball|answer ball)\b', 'fortune_ball'),
    # R940: ten viral products (2026-11-10), first: a bird feeder camera
    # before the feeder, a pot with a face before the planter, a flip
    # timer before the clock's "timer", the duck before the robot words
    (r'\b(bird ?(feeder|house|box)?[ -]?(cams?|cameras?)|smart bird ?feeders?|bird ?feeders?|bird ?houses?|nest ?box(es)?)\b', 'bird_cam'),
    (r'\b((plant )?pots? with (a )?faces?|planters? with (a )?faces?|plant ?(pals?|buddy|buddies)|cute planters?|living planters?|talking plant ?pots?|thirsty plants?|kawaii planters?)\b', 'plant_pal'),
    (r'\b(flip(ping)? (focus )?timers?|pomodoro\w*|focus (cubes?|timers?)|flip cubes?|cube timers?)\b', 'focus_cube'),
    (r'\b((coffee|pour[- ]?over|barista|espresso|kitchen|food|digital|weighing) scales?|load[- ]?cell)\b', 'coffee_scale'),
    (r'\b((photo|product|display|360|motori[sz]ed|cake) turntables?|lazy susans?|product spinners?|(rotating|spinning) (platforms?|displays?))\b', 'photo_turntable'),
    (r'\b((retro|tiny|mini|vintage|crt|gif) (tvs?|televisions?)|televisions?|crt|gif players?|rabbit[- ]ears?)\b', 'tiny_tv'),
    (r'\b((follower|subscriber|sub|like|fan) (counters?|counts?|displays?)|creator (trophy|trophies|awards?|plaques?)|desk trophy|milestone (plaques?|counters?))\b', 'follower_counter'),
    (r'\b((giant|big red|huge) (sound )?buttons?|(hype|meme|airhorn|panic|sound|buzzer) buttons?|do not press|game ?show buzzers?|soundboards?)\b', 'hype_button'),
    (r'\b((rubber )?duck(y|ies|s)?( debugger)?|debug(ging)? ducks?)\b', 'debug_duck'),
    (r'\b((retro|pixel|toy|kids?\'?|instant|digital|snapshot|8[- ]?bit) cameras?|point[- ]and[- ]shoot)\b', 'retro_camera'),
    # R803: the five Atech-hardware examples, first: a balancing robot and
    # a robot arm before desk_robot's "robot", a motion sensor light before
    # the lamp's "light" ("a night light" stays the bedside lamp), a rover
    # before the car words
    (r'\b(self[ -]?balanc\w*|balanc(e|ing)[ -]?(ro)?bots?|segways?|inverted[ -]pendulums?)\b', 'balance_bot'),
    (r'\b(robot(ic)?[ -]?arms?|arm[ -]?(docks?|bases?|mounts?|controllers?)|so[ -]?101|so[ -]?arm\w*)\b', 'arm_dock'),
    (r'\b(motion[ -]?(sensing|sensors?|activated|detecting|triggered|lights?|lamps?)|pir)\b', 'motion_light'),
    (r'\b(air[ -]?(quality|monitors?|sensors?|meters?)|co2|carbon dioxide)\b', 'air_monitor'),
    (r'\b(rovers?|4wd|crawlers?|all[ -]terrain)\b', 'rover'),
    # R802: the ten starter examples, first (their words are specific)
    (r'\b(planters?|(?:plant|flower) ?pots?|flowerpots?|cachepots?|herb gardens?)\b', 'smart_planter'),
    (r'\b(feeders?|kibble|feeding stations?)\b|\b(?:pet|cat|dog) food\b', 'pet_feeder'),
    (r'\b(door ?bells?|intercoms?|entry ?phones?)\b', 'video_doorbell'),
    (r'\b(arcades?|bartops?)\b', 'mini_arcade'),
    (r'\b(music[ -]?box(es)?|juke[ -]?box(es)?|record[ -]?players?)\b', 'music_box'),
    (r'\b(parking|garage)\b', 'parking_sensor'),
    (r'\b(organi[sz]ers?|pen(cil)? ?(holders?|cups?)|desk ?tid(y|ies)|(desk )?cadd(y|ies)|stationery)\b', 'desk_organizer'),
    (r'\b(photo ?frames?|picture ?frames?|digital (photo |picture )?frames?)\b', 'photo_frame'),
    (r'\b(metronomes?|tempo|bpm)\b', 'metronome'),
    (r'\b(macro[ -]?pads?|stream[ -]?decks?|keypads?|keyboards?)\b', 'macro_pad'),
    (r"\btanks?\b", "rc_tank"),
    (r"\b(cars?|vehicles?|trucks?)\b", "toy_car"),
    (r"\b(robots?|desk[ -]?pets?)\b", "desk_robot"),
    (r"\b(clocks?|alarms?|timers?)\b", "alarm_clock"),
    (r"\bfans?\b", "desk_fan"),
    (r"\b(weather|thermometers?|barometers?|stations?)\b", "weather_station"),
    (r"\bspeakers?\b", "smart_speaker"),
    (r"\b(lamps?|lights?)\b", "bedside_lamp"),
    (r"\b(consoles?|games?|gaming)\b", "handheld_console"),
]
DEFAULT_FORK = "atech_case"


def fork_for(request):
    """The example a new product is seeded from."""
    text = (request or "").lower()
    for pattern, name in FORKS:
        if re.search(pattern, text):
            return name
    return DEFAULT_FORK


#: Board orientations (plan 4.1 step 1). rotation: (axis, degrees), or None
#: when the API card gives it. Set on the board ap.board_object(doc) returns.
PRESETS = {
    "FLAT": {"rotation": ((1, 0, 0), 90), "faces": "+Z", "mode": "drop_in"},
    "UPRIGHT_FRONT": {"rotation": ((0, 0, 1), 180), "faces": "-Y",
                      "mode": "slide"},
    "LANDSCAPE_UP": {"rotation": None, "faces": "-Y", "mode": "slide"},
    "LANDSCAPE_FRONT": {"rotation": None, "faces": "-Y", "mode": "slide"},
}


# ---------------------------------------------------------------- reading
def value(key):
    """The bare value of FIT[key]."""
    try:
        return FIT[key][0]
    except KeyError:
        raise KeyError("atech_fit has no %r (keys: %s)"
                       % (key, ", ".join(sorted(FIT))))


#: Keys whose 2-tuple value is a lo..hi range, not a size.
RANGE_KEYS = frozenset(("board_x", "board_y", "board_z", "spine_plateau_x",
                        "spine_plateau_z", "spine_frame_x", "spine_frame_z",
                        "module_proud"))


def _num(x):
    return ("%.3f" % x).rstrip("0").rstrip(".") if isinstance(x, float) \
        else str(x)


def _fmt(v, key=None):
    if isinstance(v, dict):
        return ", ".join("%s %s" % (k, _fmt(x)) for k, x in v.items())
    if isinstance(v, tuple):
        if v and all(isinstance(x, tuple) for x in v):
            return " ".join("(%s)" % ",".join(_num(y) for y in x) for x in v)
        return ("..." if key in RANGE_KEYS else " x ").join(
            _num(x) for x in v).replace("...", "..")
    return _num(v)


def text(key):
    """FIT[key]'s value as the prompt prints it."""
    return _fmt(value(key), key)


def prompt_values():
    """{key: text} for str.format of the rule texts."""
    return {k: text(k) for k in FIT}


_TITLES = {
    "A": "A. Hardware datums (CAD, board frame mm; PCB top y 0)",
    "B": "B. Working faces",
    "C": "C. FDM fits (per side)",
    "D": "D. USB-C and cables",
}

#: Table A's line for a key, when FIT's note is longer than the prompt
#: needs (the note stays the full record).
_SHORT_A = {
    "board_x": "", "board_z": "", "board_y": "underside..spine top",
    "board_thickness": "GLB; STL says 6.49, unconfirmed",
    "board_corner_r": "plan corners", "board_edge_r": "top edge",
    "board_underside_y": "flat, nothing below",
    "pcb_thickness": "",
    "board_holes": "d 3.2 (x,z), under the spine: not for mounting",
    "spine_top_y": "spine top", "spine_plateau_x": "flat top",
    "spine_plateau_z": "flat top",
    "spine_ledge_y": "ledges beside the port rows, x 16.85..43.2",
    "module_proud": "seated module past the board edge",
    "module_h": "module top", "two_connector": "screen, microphone",
    "speaker_box": "20.6 past the edge",
    "motor_overhang": "gearbox past the edge",
    "motor_shaft": "shaft d, tip past the gearbox",
    "usbc_mouth": "receptacle, 0.25 proud",
    "ribbon": "stand-in; straight 3.7 / 14.5",
}


def _shown(table):
    return [k for k, t in TABLE.items() if t == table and k not in KIT_APPLIED]


def render_tables():
    """The FIT NUMBERS prompt section: tables A-D, without KIT_APPLIED keys.
    A: value and a short fact; B: the rule; C, D: key value(tag) runs."""
    out = ["FIT NUMBERS. Tags: CAD measured, EX example, STD standard, "
           "P printed and fitted in PETG / PETG-CF, U your own print, A assumed (test on the "
           "first print)."]
    out.append(_TITLES["A"])
    for k in _shown("A"):
        val, tag, note = FIT[k]
        short = _SHORT_A.get(k, note)
        out.append("- %s %s%s" % (k, _fmt(val, k),
                                  (": " + short) if short else ""))
    out.append(_TITLES["B"])
    for k in _shown("B"):
        val, tag, note = FIT[k]
        out.append("- %s: %s (%s)" % (k[len("face_"):], note, tag))
    for table in "CD":
        out.append(_TITLES[table])
        out.append("; ".join("%s %s (%s)" % (k, _fmt(FIT[k][0], k), FIT[k][1])
                             for k in _shown(table)))
    return "\n".join(out)
