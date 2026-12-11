"""atech_style - the user's STYLE for a product: style.json, the 8 presets,
the per-user taste file, the prompt wording and the STYLE note.

A style is a small JSON file, <workspace>/style.json, next to model.py.
Only Studio writes it (the style sheet, the look check, the eval harness),
always through save(), which writes it read-only (mode 0o444). No file
means "Agent's choice": nothing in the prompt changes.

In model.py the style is read through cad.style():

    S = cad.style()
    body.ViewObject.ShapeColor = S.color("body")    # body, second, accent, trim, lens
    shell = S.edges(shell)                           # the style's edge language
    label = S.mark()                                 # the owner's text, in the style's case ("" when none)

Pure python, stdlib only (no FreeCAD, no Qt): the panel, ./check, the
prompt builder and model.py all import it. The FreeCAD parts of Style
(edges, surface, feet, motif) import atech_detail / atech_cad /
atech_look lazily and return their input when those are missing.

Nothing here raises: load, normalize, prompt_block, summary, check_lines,
facts and every Style method catch every error and return the fallback
value named in their docstring.
"""
import colorsys
import datetime
import glob
import importlib
import json
import math
import os
import random
import re
import textwrap

VERSION = 1
FILE = "style.json"
TASTE_ENV = "ATECH_TASTE_FILE"
WS_ENV = "ATECH_STYLE_WS"
MAX_BYTES = 64 * 1024

ROLES = ("body", "second", "accent", "trim", "lens")
EDGES = ("fillet", "chamfer", "sharp", "facet")
SURFACES = ("none", "flutes", "ribs", "dimples")
ZONES = ("", "band", "grip", "front", "base", "top")
SPLITS = ("groove", "reveal", "band", "hidden", "colour")
GRILLES = ("round", "slot", "hex", "radial")
FEET = ("none", "ring", "bun", "leg", "skid", "pad", "cone", "plinth")
CASES = ("upper", "lower", "title")
DETAILS = ("minimal", "balanced", "rich")
LENSES = ("frosted", "smoked", "clear")
MOTIFS = ("", "star", "heart", "bolt", "leaf", "moon", "drop", "flower", "drawing")
WHERE = ("auto", "front", "top", "back", "base")
SET_BY = ("user", "taste", "surprise", "words", "restyle", "eval")
#: The file name of the user's own drawing (the "My drawing" motif): the
#: style sheet saves it under this name and cad.motif("drawing") traces it.
DRAWING_FILE = "style_drawing.png"

#: Every role and method the build's Style objects were asked for. check.py
#: copies it into res["style_used"]; it is never cleared.
USED = set()
#: Colour roles S.color was asked for that are not a role, a material or a
#: '#rrggbb' value (the body colour was used): check.py names them.
UNKNOWN = set()
#: (helper, reason) for each S.edges / S.surface / S.feet / S.motif call
#: that left its shape unchanged (or only part done): check.py prints one
#: NOTE line each (never a failure) and clears it before each run.
REFUSED = []
REFUSED_MAX = 30

#: A stdlib copy of the atech_detail.MATERIALS rows the palettes and HOUSE
#: use, {name: ((r, g, b), transparency)}. test_style_core_r1401 compares
#: every row with atech_detail.py's literal.
MATERIAL_RGB = {
    "chrome": ((0.82, 0.84, 0.87), 0),
    "brass": ((0.78, 0.64, 0.30), 0),
    "wood": ((0.70, 0.52, 0.33), 0),
    "brushed_alu": ((0.72, 0.74, 0.76), 0),
    "frosted": ((0.92, 0.94, 0.96), 35),
    "smoked": ((0.20, 0.22, 0.25), 50),
    "glass": ((0.62, 0.78, 0.88), 60),
    "matte_white": ((0.93, 0.93, 0.91), 0),
    "graphite": ((0.27, 0.28, 0.30), 0),
    "coral": ((0.98, 0.50, 0.45), 0),
}
#: The lens words of a palette and the MATERIALS row each one means.
LENS_MATERIAL = {"frosted": "frosted", "smoked": "smoked", "clear": "glass"}

#: The house look (no style.json): what today's examples wear.
HOUSE = {"name": "House", "body": "matte_white", "second": "graphite",
         "accent": "coral", "trim": "chrome", "lens": "smoked"}

#: Font keys -> candidate paths relative to FreeCAD's home (App.getHomePath()).
#: Resolved at build time (the AppImage mount path changes every launch).
_MPL = "lib/python3*/site-packages/matplotlib/mpl-data/fonts/ttf/"
FONT_CANDIDATES = {
    "sans": ("fonts/DejaVuSans.ttf",),
    "sans_bold": (_MPL + "DejaVuSans-Bold.ttf",),
    "rounded": ("fonts/Ubuntu-B.ttf",),
    "light": ("fonts/Ubuntu-L.ttf", "fonts/Ubuntu-Th.ttf"),
    "condensed": ("fonts/Ubuntu-C.ttf",),
    "mono": ("fonts/SourceCodePro-Black.ttf",),
    "serif": (_MPL + "DejaVuSerif-Bold.ttf",),
    "technical": ("share/Mod/TechDraw/Resources/fonts/osifont-lgpl3fe.ttf",),
}
#: When a key does not resolve, the next key to try.
FONT_FALLBACK = {"rounded": "sans", "light": "sans", "condensed": "sans",
                 "mono": "sans", "technical": "sans", "serif": "sans",
                 "sans_bold": "sans"}

#: INT-C4: (details, exterior) per detail level.
DETAIL_TARGETS = {"minimal": (12, 8), "balanced": (18, 12), "rich": (25, 15)}

# ------------------------------------------------------------- presets
PRESETS = {}


def _preset(pid, label, blurb, words, edges, radius, small, chamfer, facet,
            surface, zone, split, band, grille, feet, font, case, detail,
            proportion, motif, palettes):
    PRESETS[pid] = {
        "id": pid, "label": label, "blurb": blurb, "words": list(words),
        "edges": edges, "radius_ratio": radius, "small_r": small,
        "chamfer": chamfer, "facet": facet, "surface": surface,
        "surface_zone": zone, "split": split, "band_mm": band,
        "grille": grille, "feet": feet, "font": font, "case": case,
        "detail": detail, "proportion": proportion, "motif": motif,
        "palettes": [dict(zip(("name",) + ROLES, p)) for p in palettes]}


_preset("bubbly", "Sweet and bubbly", "Round, puffy, pastel",
        ("cute", "puffy", "cheerful"), "fillet", 0.38, 2.5, 0.0, 5.0,
        "none", "", "colour", 0.0, "round", "bun", "rounded", "lower",
        "balanced", "a big round head or top over a smaller body, squat and wide",
        "star",
        (("Candy", "#F4A6B7", "#FFF3D6", "#7FD1B9", "#B9A7E0", "frosted"),
         ("Lemon", "#FFE08A", "#FFFFFF", "#FF8FA3", "#9AD0EC", "frosted"),
         ("Mint", "#A8E6CF", "#FDFFFC", "#FFB3C6", "#FFD6A5", "frosted")))
_preset("retro", "Retro radio", "Fifties radio: band, louvres, legs",
        ("warm", "nostalgic", "crafted"), "fillet", 0.12, 1.5, 0.0, 5.0,
        "flutes", "band", "band", 8.0, "slot", "leg", "serif", "upper",
        "balanced", "face-forward, lifted on splayed legs about a fifth of its height",
        "",
        (("Teal", "#2F7F86", "#EFE6D2", "#C8102E", "chrome", "smoked"),
         ("Walnut", "#6B4226", "#EFE6D2", "#D4A017", "brass", "smoked"),
         ("Cherry", "#B3262E", "#F3E9DC", "#1F1F1F", "chrome", "smoked")))
_preset("workshop", "Workshop tool", "Chamfered, screwed, tough",
        ("tough", "honest", "precise"), "chamfer", 0.0, 0.8, 2.0, 5.0,
        "ribs", "grip", "reveal", 0.0, "slot", "skid", "mono", "upper",
        "balanced", "blocky and planted, sides drafted 3 to 5 degrees, nothing ornamental",
        "",
        (("Concrete", "#8A8D8F", "#2B2D2F", "#FF6A13", "brushed_alu", "clear"),
         ("Safety", "#F2B705", "#2B2D2F", "#C8102E", "brushed_alu", "clear"),
         ("Field", "#55613B", "#2B2D2F", "#E8E2D0", "brushed_alu", "smoked")))
_preset("toy", "Chunky toy", "Primary colours, fat parts",
        # R1401: the spec's row had bubbly's form on all five form keys; a
        # ribbed grip, a bumper band, flat pads and bold letters set it apart
        ("bold", "playful", "sturdy"), "fillet", 0.32, 2.5, 0.0, 5.0,
        "ribs", "grip", "band", 6.0, "round", "pad", "sans_bold", "upper",
        "minimal", "squat, oversized keys and wheels, walls at least 2.4 mm",
        "bolt",
        (("Primary", "#FFC72C", "#1F5FBF", "#E63946", "#2A9D8F", "frosted"),
         ("Fire", "#E63946", "#FFFFFF", "#FFC72C", "#1D3557", "frosted"),
         ("Jungle", "#2A9D8F", "#FFC72C", "#E76F51", "#264653", "frosted")))
_preset("faceted", "Low-poly neon", "Faceted planes, neon on dark",
        ("sharp", "futuristic", "edgy"), "facet", 0.0, 0.8, 0.8, 5.0,
        "none", "", "groove", 0.0, "hex", "cone", "mono", "upper",
        "balanced", "a wedge that leans forward, facets about 5 mm, one glowing strip",
        "",
        (("Night", "#1E1F24", "#4A4E57", "#00E5FF", "#FF2E88", "smoked"),
         ("Ice", "#E8EEF2", "#5B6770", "#3A86FF", "#8338EC", "smoked"),
         ("Lava", "#2B2B2B", "#5A1A1A", "#FF5400", "#FFBD00", "smoked")))
_preset("deco", "Art deco", "Stepped tiers, flutes, brass",
        ("elegant", "stately", "symmetric"), "chamfer", 0.0, 0.8, 1.2, 5.0,
        "flutes", "front", "groove", 0.0, "radial", "plinth", "condensed",
        "upper", "rich",
        "tall and mirror-symmetric, a stepped crown and a stepped plinth", "",
        (("Gatsby", "#111214", "#B8964A", "#EFE6D2", "brass", "smoked"),
         ("Ivory", "#EFE6D2", "#111214", "#B8964A", "brass", "frosted"),
         ("Emerald", "#0F5132", "#B8964A", "#EFE6D2", "brass", "smoked")))
_preset("nordic", "Calm and simple", "Oak and soft white, quiet",
        ("calm", "honest", "quiet"), "fillet", 0.08, 0.8, 0.0, 5.0,
        "none", "", "hidden", 0.0, "round", "pad", "light", "lower",
        "minimal", "simple primitives near a golden ratio, one wood part, no visible screw",
        "",
        (("Oak", "#C9A27A", "#F4F1EC", "#8FA58A", "#4A4A48", "frosted"),
         ("Fog", "#B7C4CF", "#F4F1EC", "#C9A27A", "#4A4A48", "frosted"),
         ("Clay", "#C97B5A", "#F4F1EC", "#4A4A48", "#C9A27A", "frosted")))
_preset("organic", "From nature", "Flowing curves, ribs, moss",
        ("natural", "flowing", "grounded"), "fillet", 0.22, 3.0, 0.0, 5.0,
        "ribs", "base", "groove", 0.0, "radial", "bun", "light", "lower",
        "balanced", "no straight line on the silhouette, it sits low like a stone",
        "leaf",
        (("Moss", "#6B8F71", "#D9CBB0", "#E3B23C", "wood", "frosted"),
         ("Sand", "#D9CBB0", "#6B8F71", "#C1666B", "wood", "frosted"),
         ("Ocean", "#3D7A8C", "#E8E3D9", "#F2A541", "wood", "frosted")))

PRESET_IDS = tuple(PRESETS)

#: The form of "custom" (and of a file with no preset): neutral, house palette.
CUSTOM_BASE = {
    "id": "custom", "label": "Custom", "blurb": "", "words": [],
    "edges": "fillet", "radius_ratio": 0.18, "small_r": 1.2, "chamfer": 1.0,
    "facet": 5.0, "surface": "none", "surface_zone": "", "split": "groove",
    "band_mm": 0.0, "grille": "round", "feet": "ring", "font": "sans",
    "case": "upper", "detail": "balanced", "proportion": "", "motif": "",
    "palettes": [dict(HOUSE)]}

#: Free words -> preset (from_words). Multi-word keys match as phrases.
WORD_TABLE = {
    "retro": ("retro", "vintage", "radio", "fifties", "50s", "nostalgic", "walnut"),
    "bubbly": ("cute", "kawaii", "pastel", "bubbly", "soft", "sweet", "puffy"),
    "workshop": ("rugged", "tough", "industrial", "tool", "workshop", "utility"),
    "toy": ("toy", "kid", "chunky", "primary", "playful"),
    "faceted": ("futuristic", "cyber", "neon", "low poly", "faceted", "sharp", "sci-fi"),
    "deco": ("art deco", "gatsby", "elegant", "luxury", "brass", "gold"),
    "nordic": ("minimal", "scandi", "nordic", "calm", "simple", "oak"),
    "organic": ("organic", "nature", "leaf", "pebble", "moss", "flowing"),
}
#: The 17 brief colour words (p2p_brief.COLOURS) as palette body values.
COLOUR_WORDS = {
    "black": "#1F1F1F", "white": "#F4F4F2", "grey": "#8A8D8F", "gray": "#8A8D8F",
    "red": "#C8102E", "orange": "#FF6A13", "yellow": "#FFC72C", "green": "#3A7D44",
    "blue": "#1F5FBF", "purple": "#8338EC", "pink": "#F4A6B7", "brown": "#6B4226",
    "silver": "chrome", "gold": "brass", "transparent": "frosted",
    "clear": "frosted", "wood": "wood",
}

# ------------------------------------------------------- prompt words
SURFACE_WORDS = {"none": "", "flutes": "flutes", "ribs": "ribs", "dimples": "dimples"}
ZONE_WORDS = {"band": "on the band", "grip": "where the hand grips",
              "front": "on the front", "base": "round the base",
              "top": "on the top", "": ""}
SPLIT_WORDS = {"groove": "a fine groove at the split",
               "reveal": "a 1.2 mm shadow gap at the split",
               "band": "a contrast band %g mm tall at the split",
               "hidden": "the split hidden underneath",
               "colour": "the split is a colour change"}
FEET_WORDS = {"none": "no feet", "ring": "one ring foot", "bun": "round bun feet",
              "leg": "splayed legs", "skid": "skid bars", "pad": "flat pads",
              "cone": "angled cone feet", "plinth": "a stepped plinth"}
GRILLE_WORDS = {"round": "round holes", "slot": "slot louvres",
                "hex": "hex holes", "radial": "radial slots"}
EDGE_WORDS = {
    "fillet": "rounded edges: S.edges(body), r = S.radius(size) (%(r)g x the "
              "smallest size, at least %(s)g mm)",
    "chamfer": "chamfered edges: S.edges(body) (%(c)g mm), no round main edge",
    "sharp": "crisp edges: S.edges(body) (a 0.4 mm break only)",
    "facet": "faceted planes: S.edges(body) (cad.facet %(f)g mm, %(c)g mm chamfers)"}
DETAIL_WORDS = {
    "minimal": "about 12, each with a job; leave out what does not earn its place",
    "balanced": "about 18, each with a job",
    "rich": "about 25, each with a job"}
#: The cap's drop order (prompt_block): first the numbers in brackets on
#: the Form line (S.radius and S.edges apply them anyway), then the generic
#: Details line and "It is for"; the look-defining proportion clause and
#: the user's own words go last.
DROP_ORDER = ("numbers", "detail", "for", "proportion", "note")

LEVEL3_SOFT = "STYLE: the style is rounded, so no sharp or faceted visible edge."
LEVEL7 = ("STYLE: the CMF recipe IS the style palette: body, second, accent "
          "(only what a finger touches), trim and lens from S.color(role). Add "
          "no colour outside it; a material word only where the palette names one.")
LEVEL9 = ("STYLE: also review against the style direction: its words, its edge "
          "language, its palette and the owner's text on the front.")
#: R1779: what the Lettering line says when the owner gave no text. A
#: product is the person's own: it carries no maker's name by default.
#: R1788 (Julius, 2026-12-11: "the agent should only add text on the product
#: if the user has asked for it"; and, the same day: "a hint to the agent
#: that it should only add text if the user has indicated so or if it is
#: obvious"). MEASURED that day: a robot asked for with "A robot that
#: follows my cat" came back with "hi, cat!" written on its chassis.
#: A HINT, on purpose: whether a text was wanted is a matter of reading the
#: person ("add a friendly greeting on the front" names no words), so
#: nothing checks it.
NO_BRAND = "text only if indicated or obvious"
SEED_LINE = ("The seeded example's colours, materials and lettering are NOT "
             "kept: the style direction sets them.")
#: (old, new) replacements of the formatted level texts (level_edits).
EDIT_L1 = ("its character in three words; two or three real\n"
           "  products it must stand next to on a shop shelf",
           "its character in the STYLE words; two or three real\n"
           "  products in that style")
#: STYLE-6: round 1 of the real-agent runs kept the seed's COLOURS dict at
#: level 1 (no S.color in model.py); the volume model wears the palette now.
#: +21 characters: the worst preset had 22 left under the 32,000 budget.
EDIT_L1_COLOUR = ("- Squint test: look at the front",
                  "- S.color(role) on every part. Squint test: the front")
EDIT_L3_RADIUS_OLD = (
    "- RADIUS HIERARCHY: large radii on the main masses, one smaller consistent family\n"
    "  on the secondary forms, no sharp visible edge. Fillet the main forms now,\n"
    "  before any opening is cut (cad.profile_body fillet=, cad.soften).")
EDIT_L3_RADIUS_HARD = (
    "- EDGE LANGUAGE (the style): S.edges(body) on the main forms now, before\n"
    "  any opening is cut: one chamfer size on the main masses, a smaller one on\n"
    "  the secondary forms; no round main edge.")
EDIT_L3_RADIUS_FACET = (
    "- EDGE LANGUAGE (the style): S.edges(body) on the main forms now, before\n"
    "  any opening is cut: cad.facet planes on the outer form, 0.8 mm chamfers\n"
    "  on the cut edges.")
EDIT_L3_SEEDED = ("crown, draft or round it through the\n"
                  "  seed's own outline and fillet numbers",
                  "crown or draft it, and give its edges the\n"
                  "  style's S.edges through the seed's own outline numbers")
#: Review fix: a seeded hard style was told the seed's fillets were done,
#: and S.edges cannot chamfer an already rounded body.
EDIT_L3_SEEDED_HEAD = (
    "- The seed's surfaces are already filleted. Verify against the GATE; change only\n"
    "  what fails it.",
    "- The seed's main forms are filleted; the style's are not: drop the seed's\n"
    "  fillets (fillet=None in its cad.profile_body calls, no cad.soften on the\n"
    "  body), then body = S.edges(body) before any cut. Verify the rest against\n"
    "  the GATE.")
EDIT_L3_SEEDED_FILLET = ("so a new fillet goes in", "so the new edges go in")
EDIT_L3_GATE = ("no sharp or faceted visible edge, every main surface has crown or "
                "draft, and the highlights run on without a break.",
                "the style's crisp edges and planes are meant (S.edges made "
                "them, nothing rounds them away), one even chamfer or facet "
                "size on the main masses, and no round main edge is left.")

#: ΔRGB (Euclidean, 0-1 values) within which a part colour is on palette.
ON_PALETTE = 0.06

# ------------------------------------------------------------ helpers
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MOOD = re.compile(r"^mood_[1-3]\.jpg$")
_DRAWING = re.compile(r"^[A-Za-z0-9_-]{1,40}\.png$")
_PERSONAL_EXTRA = " .-&'!?"
_FREE_EXTRA = " .,-&'!?:;()/"
_RESERVED = ("fallback", "problem", "problems")


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x \
        and x not in (float("inf"), float("-inf"))


def _chars(s, extra):
    """`s` with only letters, digits and the `extra` characters left, runs of
    white space as one space, stripped."""
    s = "".join(c if (c.isalpha() or c.isdigit() or c in extra) else
                (" " if c.isspace() else "") for c in str(s))
    return " ".join(s.split())


def _cut_words(s, n):
    """`s` cut to at most `n` characters at a word boundary."""
    if len(s) <= n:
        return s
    cut = s[:n]
    if " " in cut and s[n:n + 1] != " ":
        cut = cut.rsplit(" ", 1)[0]
    return cut.strip()


def _material_key(v):
    return str(v).strip().lower().replace(" ", "_").replace("-", "_")


def _role_value(v, lens=False):
    """A palette value as stored ('#RRGGBB', a MATERIAL_RGB name or, for
    the lens, frosted / smoked / clear), or None when it is not one."""
    if not isinstance(v, str):
        return None
    if lens:
        k = v.strip().lower()
        return k if k in LENSES else None
    s = v.strip()
    if _HEX.match(s):
        return s.upper()
    k = _material_key(s)
    return k if k in MATERIAL_RGB else None


def _hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def _rgb_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c * 255)))) for c in rgb)


def _value_rgb(v):
    """rgb 0-1 of a stored palette value (hex, material name or lens word)."""
    if isinstance(v, str) and _HEX.match(v):
        return _hex_rgb(v)
    k = LENS_MATERIAL.get(v, v)
    if k in MATERIAL_RGB:
        return MATERIAL_RGB[k][0]
    return None


def _base_of(pid):
    return PRESETS.get(pid) if isinstance(pid, str) and pid in PRESETS \
        else CUSTOM_BASE


def _clean_palette(pal, base, problems):
    """A palette dict of `base`'s first palette with the good values of `pal`."""
    default = base["palettes"][0]
    out = dict(default)
    if pal is None:
        return out
    if not isinstance(pal, dict):
        problems.append("palette is not an object")
        return out
    if isinstance(pal.get("name"), str):
        out["name"] = _cut_words(_chars(pal["name"], _FREE_EXTRA), 20)
    elif "name" in pal:
        problems.append("palette name is not text")
    for role in ROLES:
        if role not in pal:
            continue
        v = _role_value(pal[role], lens=(role == "lens"))
        if v is None:
            problems.append("palette %s %r is not a colour" % (role, _short(pal[role])))
        else:
            out[role] = v
    return out


def _short(v):
    s = repr(v)
    return s if len(s) <= 24 else s[:21] + "..."


def house_style(problem=""):
    """The house look as a style dict: the custom form and the HOUSE
    palette, with "fallback": True and the one-line `problem`."""
    d = _from_base(CUSTOM_BASE)
    d.update({"preset": None, "label": "House look", "fallback": True,
              "problem": str(problem)[:120], "problems": []})
    return d


def _from_base(base):
    pal = dict(base["palettes"][0])
    return {
        "v": VERSION, "preset": None if base is CUSTOM_BASE else base["id"],
        "set_by": "user", "label": base["label"], "words": list(base["words"]),
        "edges": base["edges"], "radius_ratio": float(base["radius_ratio"]),
        "small_r": float(base["small_r"]), "chamfer": float(base["chamfer"]),
        "facet": float(base["facet"]), "surface": base["surface"],
        "surface_zone": base["surface_zone"], "split": base["split"],
        "band_mm": float(base["band_mm"]), "grille": base["grille"],
        "feet": base["feet"], "font": base["font"], "case": base["case"],
        "detail": base["detail"], "proportion": base["proportion"],
        "palette": pal,
        "personal": {"text": "", "motif": "", "drawing": "", "for": "",
                     "where": "auto"},
        "mood": [], "note": "", "seed": None, "updated": "",
        "fallback": False, "problems": []}


#: The house look with no reason, for reading only (load returns copies).
HOUSE_STYLE = house_style("")

#: float keys and their (low, high) clamps.
_RANGES = {"radius_ratio": (0.0, 0.45), "small_r": (0.4, 4.0),
           "chamfer": (0.0, 4.0), "facet": (2.0, 12.0), "band_mm": (0.0, 20.0)}
_CHOICES = {"edges": EDGES, "surface": SURFACES, "surface_zone": ZONES,
            "split": SPLITS, "grille": GRILLES, "feet": FEET,
            "font": tuple(FONT_CANDIDATES), "case": CASES, "detail": DETAILS}


def normalize(d, ws=None):
    """The style dict `d` (as read from style.json) made safe: every bad
    field gets its default and a short reason in "problems" (at most 5).
    None for None ("Agent's choice"). Not a dict, or "v" other than 1: the
    house look with "fallback": True. With `ws`, mood pictures that are not
    in that folder are dropped. Never raises."""
    try:
        return _normalize(d, ws)
    except Exception as exc:                           # noqa: BLE001
        return house_style("could not be read: %s" % type(exc).__name__)


def _normalize(d, ws):
    if d is None:
        return None
    if not isinstance(d, dict):
        return house_style("not a JSON object")
    if "v" in d and (d.get("v") != VERSION or isinstance(d.get("v"), bool)):
        return house_style("version %s is not %d" % (_short(d.get("v")), VERSION))
    problems = []
    pid = d.get("preset")
    if pid is not None and pid != "custom" and not (isinstance(pid, str)
                                                    and pid in PRESETS):
        problems.append("unknown preset %s" % _short(pid))
        pid = None
    base = _base_of(pid)
    s = _from_base(base)
    s["preset"] = pid
    sb = d.get("set_by", "user")
    s["set_by"] = sb if sb in SET_BY else "user"
    if pid in PRESETS:
        s["label"] = base["label"]
    elif isinstance(d.get("label"), str) and _chars(d["label"], _FREE_EXTRA):
        s["label"] = _cut_words(_chars(d["label"], _FREE_EXTRA), 32)
    if "words" in d:
        w = d["words"]
        if isinstance(w, list):
            words = []
            for x in w:
                if not isinstance(x, str):
                    continue
                x = " ".join(re.sub(r"[^A-Za-z -]", "", x).split())[:20].strip()
                if x and x not in words:
                    words.append(x)
            if words:
                s["words"] = words[:3]
        else:
            problems.append("words is not a list")
    for k, (lo, hi) in _RANGES.items():
        if k not in d:
            continue
        v = d[k]
        if not _num(v):
            problems.append("%s %s is not a number" % (k, _short(v)))
            continue
        c = min(hi, max(lo, float(v)))
        if c != v:
            problems.append("%s clamped to %g" % (k, c))
        s[k] = c
    for k, allowed in _CHOICES.items():
        if k not in d:
            continue
        if d[k] in allowed:
            s[k] = d[k]
        else:
            problems.append("%s %s is not one of %s" % (k, _short(d[k]), "/".join(
                a or '""' for a in allowed[:4]) + ("..." if len(allowed) > 4 else "")))
    if isinstance(d.get("proportion"), str):
        s["proportion"] = _cut_words(_chars(d["proportion"], _FREE_EXTRA), 100)
    s["palette"] = _clean_palette(d.get("palette"), base, problems)
    per = d.get("personal")
    if isinstance(per, dict):
        p = s["personal"]
        if isinstance(per.get("text"), str):
            p["text"] = _chars(per["text"], _PERSONAL_EXTRA)[:24].strip()
        if isinstance(per.get("for"), str):
            p["for"] = _cut_words(_chars(per["for"], _PERSONAL_EXTRA), 40)
        if per.get("motif") in MOTIFS:
            p["motif"] = per["motif"]
        elif "motif" in per:
            problems.append("motif %s is unknown" % _short(per.get("motif")))
        dr = per.get("drawing")
        if isinstance(dr, str) and _DRAWING.match(dr):
            p["drawing"] = dr
        if per.get("where") in WHERE:
            p["where"] = per["where"]
    elif per is not None:
        problems.append("personal is not an object")
    mood = d.get("mood")
    if isinstance(mood, list):
        out = []
        for m in mood:
            if isinstance(m, str) and _MOOD.match(m) and m not in out:
                if ws and not os.path.isfile(os.path.join(ws, m)):
                    continue
                out.append(m)
        s["mood"] = out[:3]
    elif mood is not None:
        problems.append("mood is not a list")
    if isinstance(d.get("note"), str):
        s["note"] = _cut_words(_chars(d["note"], _FREE_EXTRA), 80)
    seed = d.get("seed")
    if isinstance(seed, int) and not isinstance(seed, bool):
        s["seed"] = seed
    if isinstance(d.get("updated"), str):
        s["updated"] = re.sub(r"[^0-9T:+.Z -]", "", d["updated"])[:40]
    for k, v in d.items():
        if isinstance(k, str) and k not in s and k not in _RESERVED:
            s[k] = v                     # unknown keys: kept on load, dropped on save
    s["fallback"] = False
    s["problems"] = problems[:5]
    return s


#: The keys save() writes, in this order.
SAVED_KEYS = ("v", "preset", "set_by", "label", "words", "edges", "radius_ratio",
              "small_r", "chamfer", "facet", "surface", "surface_zone", "split",
              "band_mm", "grille", "feet", "font", "case", "detail", "proportion",
              "palette", "personal", "mood", "note", "seed", "updated")


def resolve_ws(ws=None):
    """The workspace a style is read from: `ws`, else $ATECH_STYLE_WS (Studio's
    in-process build), else the folder of $ATECH_CHECK_SCRIPT (./check and
    Studio's sandbox build), else the current folder."""
    if ws:
        return ws
    env = os.environ.get(WS_ENV)
    if env:
        return env
    script = os.environ.get("ATECH_CHECK_SCRIPT")
    if script and os.path.dirname(script):
        return os.path.dirname(script)
    try:
        return os.getcwd()
    except OSError:
        return "."


def _read_file(path):
    """(bytes, None) or (None, reason). Links are refused; larger than
    MAX_BYTES is refused."""
    if os.path.islink(path):
        return None, "it is a link"
    if not os.path.isfile(path):
        return None, "not a file"
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as fh:
        raw = fh.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        return None, "larger than 64 KB"
    return raw, None


def load(ws=None):
    """The workspace's style, normalized: None when there is no style.json
    ("Agent's choice"); the house look with "fallback": True and a
    "problem" when it cannot be read (bad JSON, not an object, v != 1,
    larger than 64 KB, a link). Never raises."""
    try:
        ws = resolve_ws(ws)
        path = os.path.join(ws, FILE)
        if not os.path.lexists(path):
            return None
        raw, why = _read_file(path)
        if raw is None:
            return house_style(why)
        try:
            d = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return house_style("not valid JSON")
        if not isinstance(d, dict):
            return house_style("not a JSON object")
        out = normalize(d, ws=ws)
        return out if out is not None else house_style("empty")
    except Exception as exc:                           # noqa: BLE001
        return house_style("could not be read: %s" % type(exc).__name__)


def load_style(ws=None):
    """Style(load(ws)): never None (no file gives the house look)."""
    try:
        w = resolve_ws(ws)
        return Style(load(w), ws=w)
    except Exception:                                  # noqa: BLE001
        return Style(None)


def _atomic_write(path, data, mode):
    tmp = os.path.join(os.path.dirname(path) or ".",
                       ".%s.%d.tmp" % (os.path.basename(path), os.getpid()))
    if os.path.lexists(tmp):
        os.unlink(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            os.fchmod(fh.fileno(), mode)
        if os.path.islink(path):
            os.unlink(path)
        os.replace(tmp, path)
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def to_file(d):
    """The dict save() writes: the schema keys of a normalized style only."""
    s = normalize(d)
    if s is None or s.get("fallback"):
        return None
    return {k: s[k] for k in SAVED_KEYS}


def save(ws, d, mode=0o444):
    """Normalize `d` and write <ws>/style.json atomically (a temp file and
    os.replace, which works over the read-only file), mode 0o444. Unknown
    keys are dropped. Returns the path, or None (no folder, nothing to save,
    a write error)."""
    try:
        if not ws or not os.path.isdir(ws):
            return None
        s = normalize(d, ws=ws)
        if s is None or s.get("fallback"):
            return None
        s["updated"] = datetime.datetime.now().isoformat(timespec="seconds")
        out = {k: s[k] for k in SAVED_KEYS}
        path = os.path.join(ws, FILE)
        _atomic_write(path, (json.dumps(out, indent=1, ensure_ascii=False)
                             + "\n").encode("utf-8"), mode)
        return path
    except Exception:                                  # noqa: BLE001
        return None


def clear(ws):
    """Remove <ws>/style.json ("Agent's choice"). True when none is left."""
    try:
        path = os.path.join(ws, FILE)
        if os.path.lexists(path):
            os.unlink(path)
        return not os.path.lexists(path)
    except Exception:                                  # noqa: BLE001
        return False


def from_preset(pid, palette=0):
    """The style of preset `pid` with its palette number `palette` (or a
    palette name); "custom" gives the neutral form; None for an unknown id."""
    if pid != "custom" and not (isinstance(pid, str) and pid in PRESETS):
        return None
    s = normalize({"v": VERSION, "preset": pid})
    return with_palette(s, palette)


def _find_palette(base, palette):
    pals = base["palettes"]
    if isinstance(palette, int) and not isinstance(palette, bool):
        return dict(pals[palette]) if 0 <= palette < len(pals) else None
    if isinstance(palette, str):
        key = palette.strip().lower()
        for p in pals:
            if p["name"].lower() == key:
                return dict(p)
        for pr in PRESETS.values():
            for p in pr["palettes"]:
                if p["name"].lower() == key:
                    return dict(p)
    return None


def with_palette(d, palette):
    """`d` with another palette: an index into its preset's palettes, a
    palette name (its preset's first, then any preset's), or a dict of
    roles (merged over the current palette). A bad value leaves the
    palette as it is. Never raises."""
    try:
        s = normalize(d)
        if s is None or s.get("fallback"):
            s = normalize({"v": VERSION, "preset": "custom"})
        base = _base_of(s.get("preset"))
        if isinstance(palette, dict):
            pal = dict(s["palette"])
            pal.update(palette)
        else:
            pal = _find_palette(base, palette)
            if pal is None:
                return s
        t = dict(s)
        t["palette"] = pal
        out = normalize(t)
        out["palette"] = {k: out["palette"][k] for k in ("name",) + ROLES}
        return out
    except Exception:                                  # noqa: BLE001
        return normalize(d) if isinstance(d, dict) else _from_base(CUSTOM_BASE)


def _word_re(w):
    return re.compile(r"(?<![A-Za-z0-9])%s(?:s|es)?(?![A-Za-z0-9])"
                      % re.escape(w).replace(r"\ ", r"[\s-]+"), re.I)


def from_words(text):
    """A preset style for free words ("a cute pastel lamp" -> bubbly), or
    None when no keyword matches. The best score wins, a tie goes to the
    earlier preset; the matched keywords become the style's words (padded
    from the preset); a colour word or a #rrggbb value sets the body."""
    try:
        text = str(text or "")
        best, best_hits = None, []
        for pid in PRESET_IDS:
            hits = []
            for w in WORD_TABLE[pid]:
                m = _word_re(w).search(text)
                if m:
                    hits.append((m.start(), w))
            if len(hits) > len(best_hits):
                best, best_hits = pid, hits
        if best is None:
            return None
        s = from_preset(best)
        words = []
        for _pos, w in sorted(best_hits):
            w = re.sub(r"[^A-Za-z -]", "", w).strip()
            if w and w not in words:
                words.append(w)
        for w in PRESETS[best]["words"]:
            if len(words) >= 3:
                break
            if w not in words:
                words.append(w)
        s["words"] = words[:3]
        body = None
        m = re.search(r"#[0-9A-Fa-f]{6}\b", text)
        if m:
            body = m.group(0).upper()
        else:
            first = None
            for c, v in COLOUR_WORDS.items():
                mm = re.search(r"(?<![A-Za-z])%s(?![A-Za-z])" % c, text, re.I)
                if mm and (first is None or mm.start() < first[0]):
                    first = (mm.start(), v)
            if first:
                body = first[1]
        if body:
            s["palette"]["body"] = body
        s["set_by"] = "words"
        return normalize(s)
    except Exception:                                  # noqa: BLE001
        return None


def _band(v):
    rgb = _value_rgb(v)
    if rgb is None:
        return None
    return min(2, int(colorsys.rgb_to_hls(*rgb)[1] * 3))


def surprise(seed=None):
    """A random preset and palette; with probability 0.5 one of second /
    accent / trim is swapped for the same role of another preset's palette
    of the same lightness band. The same seed gives the same style (a
    seed is drawn and kept when none is given)."""
    try:
        if not isinstance(seed, int) or isinstance(seed, bool):
            seed = random.SystemRandom().randrange(1 << 31)
        rng = random.Random(seed)
        pid = rng.choice(PRESET_IDS)
        idx = rng.randrange(len(PRESETS[pid]["palettes"]))
        s = from_preset(pid, idx)
        if rng.random() < 0.5:
            role = rng.choice(("second", "accent", "trim"))
            cur = s["palette"][role]
            band = _band(cur)
            pool = sorted({p[role] for q in PRESET_IDS if q != pid
                           for p in PRESETS[q]["palettes"]
                           if p[role] != cur and _band(p[role]) == band})
            if pool:
                s["palette"][role] = rng.choice(pool)
        s["set_by"] = "surprise"
        s["seed"] = seed
        return normalize(s)
    except Exception:                                  # noqa: BLE001
        return from_preset(PRESET_IDS[0])


def _usable(d):
    """The normalized style when it is a real choice (not None, not the
    fallback), else None."""
    s = normalize(d) if isinstance(d, dict) and "problems" not in d else d
    if not isinstance(s, dict) or s.get("fallback"):
        return None
    return s


def summary(d):
    """One line for a chip, at most 60 characters: "Retro radio · Walnut ·
    LEO"; "House look" for an unreadable file; "" for None."""
    try:
        if d is None:
            return ""
        if not isinstance(d, dict) or d.get("fallback"):
            return "House look"
        s = _usable(d)
        if s is None:
            return "House look"
        parts = [s.get("label") or "", (s.get("palette") or {}).get("name") or "",
                 (s.get("personal") or {}).get("text") or ""]
        out = " · ".join(p for p in parts if p)
        return out if len(out) <= 60 else out[:59].rstrip() + "…"
    except Exception:                                  # noqa: BLE001
        return ""


def _block(s, drop=(), levels=False):
    pal, per = s["palette"], s["personal"]
    lines = ["STYLE, the user's choice: it beats your taste and the seed's look, "
             "never a fit, port, print or ./check rule."]
    ch = "- Character: "
    words = ", ".join(s["words"])
    ch += "%s (%s)" % (words, s["label"]) if words else s["label"]
    if "proportion" not in drop and s.get("proportion"):
        ch += "; " + s["proportion"]
    lines.append(ch + ".")
    edge = EDGE_WORDS[s["edges"]] % {"r": s["radius_ratio"], "s": s["small_r"],
                                     "c": s["chamfer"], "f": s["facet"]}
    if "numbers" in drop:
        # R1404: drop the bracketed numbers of the FORMATTED words (on the
        # template the "%(r)g" brackets cut the sentence in two)
        edge = re.sub(r" \([^)]*\)", "", edge)
    bits = [edge,
            SPLIT_WORDS[s["split"]] % s["band_mm"] if s["split"] == "band"
            else SPLIT_WORDS[s["split"]]]
    if s["surface"] != "none":
        bits.append(("%s %s" % (SURFACE_WORDS[s["surface"]],
                                ZONE_WORDS[s["surface_zone"]])).strip()
                    + " (S.surface)")
    bits.append(GRILLE_WORDS[s["grille"]] + " in grilles")
    # review fix: a foot that only touches fails ./check, so the call that
    # fuses them is named (+22 characters, paid by the Colour line's -24)
    bits.append(("body = S.feet(pts,body=body): " if FOOT_STYLE.get(s["feet"])
                 else "S.feet: ") + FEET_WORDS[s["feet"]])
    lines.append("- Form: " + "; ".join(bits) + ".")
    lines.append("- Colour: S = cad.style(); every ShapeColor = S.color(role): "
                 "body %s, second %s, accent %s (touch points), trim %s, lens %s. "
                 "Not the seed's colours."
                 % (pal["body"], pal["second"], pal["accent"], pal["trim"],
                    pal["lens"]))
    # R1779: no name is the default. The line used to ask for a front mark
    # whose fallback was the maker's name, so every styled product carried
    # it; now a mark is asked for only when the owner gave a text.
    let = "- Lettering: font=S.font, %s case; " % s["case"]
    if per.get("text"):
        let += 'the front mark S.mark() gives "%s"' % per["text"]
    else:
        let += NO_BRAND
    lines.append(let + ".")
    if per.get("for") and "for" not in drop:
        lines.append("- It is for %s: make it theirs." % per["for"])
    if per.get("motif"):
        lines.append("- Motif: cad.motif(\"%s\", size), inlaid, one hero detail."
                     % per["motif"])
    if "detail" not in drop and not levels:
        lines.append("- Details: %s." % DETAIL_WORDS[s["detail"]])
    if s["mood"]:
        lines.append("- Mood picture%s %s: Read at LEVEL 1; take colours, "
                     "materials and feel, not shape."
                     % ("s" if len(s["mood"]) > 1 else "", ", ".join(s["mood"])))
    if s.get("note") and "note" not in drop:
        lines.append('- Their words: "%s".' % s["note"])
    out = [textwrap.fill(x, width=78, subsequent_indent="  ",
                         break_on_hyphens=False, break_long_words=True)
           if x.startswith("- ") else textwrap.fill(x, width=78) for x in lines]
    return "\n".join(out) + "\n"


#: The block's cap (spec: 900). Review fix: any block up to the cap can
#: occur, and the R601 prompt budget had room for 894 characters (the
#: worst sample was 893), so the cap is that room.
BLOCK_MAX = 894


def prompt_block(d, limit=BLOCK_MAX, levels=False):
    """The {style} block of the system prompt, at most `limit` characters
    when it can be (parts are dropped in DROP_ORDER); "" for None or an
    unreadable file. levels=True leaves out the Details line (LEVEL 1
    states the numbers)."""
    try:
        s = _usable(d)
        if s is None:
            return ""
        drop = []
        t = _block(s, drop, levels)
        for k in DROP_ORDER:
            if len(t) <= limit:
                break
            drop.append(k)
            t = _block(s, drop, levels)
        return t
    except Exception:                                  # noqa: BLE001
        return ""


def is_soft(d):
    """True for a rounded style (fillet edges, radius ratio >= 0.05) and for
    no style; False for chamfer, sharp and facet styles."""
    try:
        s = _usable(d)
        if s is None:
            return True
        return s["edges"] == "fillet" and float(s["radius_ratio"]) >= 0.05
    except Exception:                                  # noqa: BLE001
        return True


def level_lines(d):
    """{level: line} appended to the per-turn level messages; {} for None."""
    try:
        s = _usable(d)
        if s is None:
            return {}
        out = {7: LEVEL7, 9: LEVEL9}
        if is_soft(s):
            out[3] = LEVEL3_SOFT
        return dict(sorted(out.items()))
    except Exception:                                  # noqa: BLE001
        return {}


def level_edits(d):
    """{level: ((old, new), ...)} replacements (str.replace) of the formatted
    level texts; {} for None. Level 1 for every style; level 3 for a hard
    style (chamfer, sharp, facet)."""
    try:
        s = _usable(d)
        if s is None:
            return {}
        out = {1: (EDIT_L1, EDIT_L1_COLOUR)}
        if not is_soft(s):
            radius = EDIT_L3_RADIUS_FACET if s["edges"] == "facet" \
                else EDIT_L3_RADIUS_HARD
            out[3] = ((EDIT_L3_RADIUS_OLD, radius), EDIT_L3_SEEDED_HEAD,
                      EDIT_L3_SEEDED, EDIT_L3_SEEDED_FILLET, EDIT_L3_GATE)
        return out
    except Exception:                                  # noqa: BLE001
        return {}


def seed_line(d):
    """The line for seeded per-turn level messages (levels 2-9); "" for None."""
    return SEED_LINE if _usable_safe(d) is not None else ""


def _usable_safe(d):
    try:
        return _usable(d)
    except Exception:                                  # noqa: BLE001
        return None


def detail_targets(d):
    """INT-C4: (details, exterior) for the style's detail level: minimal
    (12, 8), balanced (18, 12), rich (25, 15); None for no style or an
    unreadable file."""
    s = _usable_safe(d)
    if s is None:
        return None
    return DETAIL_TARGETS.get(s.get("detail"))


def palette_hex(d):
    """role -> "#RRGGBB" (material names resolved); the HOUSE palette for
    None."""
    try:
        s = _usable(d)
        pal = s["palette"] if s is not None else HOUSE
        out = {}
        for role in ROLES:
            rgb = _value_rgb(pal.get(role)) or _value_rgb(HOUSE[role])
            out[role] = _rgb_hex(rgb)
        return out
    except Exception:                                  # noqa: BLE001
        return {r: _rgb_hex(_value_rgb(HOUSE[r])) for r in ROLES}


def font_file(key, home):
    """The first existing candidate of font `key` under `home` (FreeCAD's
    home), following FONT_FALLBACK when the key does not resolve; None
    when nothing is found or the key is unknown."""
    try:
        seen = set()
        while key in FONT_CANDIDATES and key not in seen:
            seen.add(key)
            for rel in FONT_CANDIDATES[key]:
                for p in sorted(glob.glob(os.path.join(home or "", rel))):
                    if os.path.isfile(p):
                        return p
            key = FONT_FALLBACK.get(key)
        return None
    except Exception:                                  # noqa: BLE001
        return None


# ------------------------------------------------------------- taste
def taste_path():
    """$ATECH_TASTE_FILE, else ~/.config/acadagent/taste.json."""
    env = os.environ.get(TASTE_ENV)
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), ".config", "acadagent",
                        "taste.json")


def _empty_taste():
    return {"v": 1, "use_default": False, "default": None, "recent": []}


def _taste_style(d):
    s = normalize(d) if isinstance(d, dict) else None
    if s is None or s.get("fallback"):
        return None
    out = {k: s[k] for k in SAVED_KEYS if k not in ("mood", "seed", "updated")}
    return out


def _recent_item(r):
    if not isinstance(r, dict):
        return None
    pid = r.get("preset")
    if pid is not None and pid != "custom" and not (isinstance(pid, str)
                                                    and pid in PRESETS):
        return None
    pal = r.get("palette")
    pal = _cut_words(_chars(pal, _FREE_EXTRA), 20) if isinstance(pal, str) else ""
    txt = r.get("personal_text")
    txt = _chars(txt, _PERSONAL_EXTRA)[:24].strip() if isinstance(txt, str) else ""
    return {"preset": pid, "palette": pal, "personal_text": txt}


def _clean_taste(t):
    out = _empty_taste()
    if not isinstance(t, dict) or t.get("v", 1) != 1:
        return out
    out["use_default"] = t.get("use_default") is True
    out["default"] = _taste_style(t.get("default"))
    rec = []
    for r in t.get("recent") or () if isinstance(t.get("recent"), list) else ():
        it = _recent_item(r)
        if it is not None and it not in rec:
            rec.append(it)
    out["recent"] = rec[:8]
    return out


def load_taste():
    """The per-user taste document {"v", "use_default", "default", "recent"};
    the empty one on any problem."""
    try:
        raw, _why = _read_file(taste_path())
        if raw is None:
            return _empty_taste()
        return _clean_taste(json.loads(raw.decode("utf-8")))
    except Exception:                                  # noqa: BLE001
        return _empty_taste()


def save_taste(t):
    """Write the whole taste document (cleaned) to taste_path(). True when
    written."""
    try:
        t = _clean_taste(t)
        path = taste_path()
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        _atomic_write(path, (json.dumps(t, indent=1, ensure_ascii=False)
                             + "\n").encode("utf-8"), 0o600)
        return True
    except Exception:                                  # noqa: BLE001
        return False


def taste_default():
    """The taste's default style when "use_default" is on, else None."""
    try:
        t = load_taste()
        if not t.get("use_default") or not t.get("default"):
            return None
        return normalize(t["default"])
    except Exception:                                  # noqa: BLE001
        return None


def remember(d):
    """Put style `d` first in the taste's "recent" list (8 at most, no
    duplicates). Never raises."""
    try:
        s = _usable(d)
        if s is None:
            return None
        item = {"preset": s.get("preset"),
                "palette": (s.get("palette") or {}).get("name") or "",
                "personal_text": (s.get("personal") or {}).get("text") or ""}
        t = load_taste()
        rec = [item] + [r for r in t["recent"] if r != item]
        t["recent"] = rec[:8]
        save_taste(t)
    except Exception:                                  # noqa: BLE001
        pass
    return None


# ------------------------------------------------------- STYLE note
def _dist(a, b):
    return sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)) ** 0.5


def facts(res, ws=None):
    """Measured style facts of a ./check result `res` (keys part_colours,
    texts, style_edges, style_used) against the workspace's style:
    {"style", "summary", "palette", "edges", "text", "used"}. A part of it
    is None when its record is missing (CANNOT DETERMINE). {} when there is
    no style or on any error."""
    try:
        s = load(ws)
        if s is None:
            return {}
        if s.get("fallback"):
            return {"style": None, "fallback": True, "problem": s.get("problem", "")}
        res = res if isinstance(res, dict) else {}
        out = {"style": s.get("preset") or "custom", "fallback": False,
               "summary": " · ".join(p for p in (
                   s.get("label"), (s.get("palette") or {}).get("name")) if p)}
        hexes = palette_hex(s)
        pal_rgb = {r: _hex_rgb(h) for r, h in hexes.items()}
        pc = res.get("part_colours")
        if isinstance(pc, list):
            by_role, off, on = {}, [], 0
            for p in pc:
                if not isinstance(p, dict):
                    continue
                rgb = p.get("rgb")
                if not (isinstance(rgb, (list, tuple)) and len(rgb) >= 3
                        and all(_num(c) for c in rgb[:3])):
                    continue
                best = min(ROLES, key=lambda r: _dist(rgb, pal_rgb[r]))
                if _dist(rgb, pal_rgb[best]) <= ON_PALETTE:
                    on += 1
                    by_role[best] = by_role.get(best, 0) + 1
                else:
                    off.append({"hex": _rgb_hex(rgb[:3]),
                                "label": str(p.get("label") or "")})
            out["palette"] = {"on": on, "total": on + len(off),
                              "by_role": {r: {"hex": hexes[r], "parts": by_role[r]}
                                          for r in ROLES if r in by_role},
                              "off": off}
        else:
            out["palette"] = None
        se = res.get("style_edges")
        if isinstance(se, dict):
            rows = [v for v in se.values() if isinstance(v, dict)]
            # review fix: check.py measures the main forms' convex edges by
            # length, with chamfers and facets apart ("_mm" keys); an older
            # record has only round / sharp counts
            mm = bool(rows) and all("round_mm" in v for v in rows)

            def total(key):
                return sum(float(v.get(key + ("_mm" if mm else "")) or 0) for v in rows)
            rnd, shp, chf, fac = (total(k) for k in ("round", "sharp", "chamfer", "facet"))
            soft = is_soft(s)
            tot = rnd + shp + chf + fac
            good = rnd if soft else (chf + fac if mm else shp)
            ok = None if tot <= 0 else (good * 2 >= tot)
            if not mm:
                rnd, shp = int(rnd), int(shp)
            out["edges"] = {"round": rnd, "sharp": shp, "chamfer": chf, "facet": fac,
                            "unit": "mm" if mm else "edges", "kind": s.get("edges"),
                            "soft": soft, "ok": ok}
        else:
            out["edges"] = None
        want = (s.get("personal") or {}).get("text") or ""
        texts = res.get("texts")
        if not want:
            out["text"] = {"want": "", "state": "none", "missing": []}
        elif not isinstance(texts, list):
            out["text"] = {"want": want, "state": "cannot determine", "missing": []}
        else:
            state, missing = "not found", []
            for t in texts:
                if not isinstance(t, dict) or not isinstance(t.get("text"), str):
                    continue
                if want.lower() in t["text"].lower():
                    miss = [str(m) for m in (t.get("missing") or [])]
                    if miss:
                        state, missing = "missing letters", miss
                    else:
                        state, missing = "found", []
                        break
            out["text"] = {"want": want, "state": state, "missing": missing}
        used = res.get("style_used")
        out["used"] = sorted(str(u) for u in used) if isinstance(used, (list, tuple)) \
            else None
        return out
    except Exception:                                  # noqa: BLE001
        return {}


#: the hard styles' edge words in the STYLE note
_HARD_WORD = {"chamfer": "chamfered", "sharp": "crisp with a fine chamfer",
              "facet": "faceted"}


def _edge_line(e):
    """The STYLE note's edges line from length-weighted edge facts."""
    tot = e["round"] + e["sharp"] + e["chamfer"] + e["facet"]
    if e["soft"]:
        if e["ok"]:
            return ("  edges: rounded, as the style asks (%d of %d mm of main outer "
                    "edge round)" % (e["round"], tot))
        return ("  edges: %d of %d mm of main outer edge sharp or chamfered; the "
                "style is rounded (S.edges)" % (tot - e["round"], tot))
    word = _HARD_WORD.get(e.get("kind"), "crisp")
    if e["ok"]:
        return ("  edges: %s, as the style asks (%d of %d mm of main outer edge "
                "chamfered or faceted)" % (word, e["chamfer"] + e["facet"], tot))
    if e["round"] >= e["sharp"]:
        return ("  edges: %d of %d mm of main outer edge round; the style is %s "
                "(S.edges)" % (e["round"], tot, word))
    return ("  edges: %d of %d mm of main outer edge sharp, with no chamfer; the "
            "style is %s (S.edges)" % (e["sharp"], tot, word))


def check_lines(res, ws=None):
    """The advisory STYLE note of ./check (never a gate): a header and one
    line each for palette, edges, the owner's text and the roles used.
    [] when there is no style; one line when style.json could not be
    read. Never raises."""
    try:
        s = load(ws)
        if s is None:
            return []
        if s.get("fallback"):
            return ["STYLE note: style.json could not be read (%s); the house "
                    "look was used." % (s.get("problem") or "unknown")]
        f = facts(res, ws)
        if not f:
            return []
        lines = ["STYLE note: %s (advisory, never a gate)" % (f.get("summary") or "style")]
        p = f.get("palette")
        if p is None:
            lines.append("  palette: CANNOT DETERMINE (no part colour record)")
        else:
            roles = ", ".join("%s %s %d part%s" % (r, v["hex"], v["parts"],
                                                  "" if v["parts"] == 1 else "s")
                              for r, v in p["by_role"].items())
            t = "  palette: %d/%d parts on palette" % (p["on"], p["total"])
            if roles:
                t += " (%s)" % roles
            if p["off"]:
                cols = []
                for o in p["off"]:
                    c = '%s ("%s")' % (o["hex"], o["label"]) if o["label"] else o["hex"]
                    if c not in cols:
                        cols.append(c)
                t += "; %d colour%s off palette: %s" % (
                    len(cols), "" if len(cols) == 1 else "s", ", ".join(cols[:3])
                    + (", ..." if len(cols) > 3 else ""))
            lines.append(t)
        e = f.get("edges")
        if e is None:
            lines.append("  edges: CANNOT DETERMINE (no edge record)")
        elif e["ok"] is None:
            lines.append("  edges: CANNOT DETERMINE (no outer edge measured)")
        elif e.get("unit") == "mm":
            lines.append(_edge_line(e))
        elif e["soft"]:
            tot = e["round"] + e["sharp"]
            lines.append("  edges: rounded, as the style asks (%d of %d outer edges "
                         "round)" % (e["round"], tot) if e["ok"] else
                         "  edges: %d sharp outer edges; the style is rounded"
                         % e["sharp"])
        else:
            tot = e["round"] + e["sharp"]
            lines.append("  edges: crisp, as the style asks (%d of %d outer edges "
                         "sharp)" % (e["sharp"], tot) if e["ok"] else
                         "  edges: %d round outer edges; the style is crisp"
                         % e["round"])
        t = f.get("text") or {}
        if t.get("state") == "found":
            lines.append('  owner\'s text: "%s" found' % t["want"])
        elif t.get("state") == "not found":
            lines.append('  owner\'s text: "%s" not found' % t["want"])
        elif t.get("state") == "missing letters":
            lines.append("  owner's text: letters this font cannot draw: %s"
                         % "".join(t["missing"]))
        elif t.get("state") == "cannot determine":
            lines.append("  owner's text: CANNOT DETERMINE (no text record)")
        used = f.get("used")
        if used is None:
            lines.append("  style roles used by model.py: CANNOT DETERMINE (no record)")
        else:
            roles = [r for r in ROLES if r in used]
            never = [r for r in ROLES if r not in used]
            t = "  style roles used by model.py: %s" % (", ".join(roles) or
                                                        "none (S.color never called)")
            if roles and never:
                t += " (%s never asked)" % ", ".join(never)
            lines.append(t)
        unknown = res.get("style_unknown") if isinstance(res, dict) else None
        if isinstance(unknown, (list, tuple)) and unknown:
            names = ", ".join(_short(str(u)) for u in list(unknown)[:5])
            lines.append("  unknown colour role%s %s: the body colour was used (the "
                         "roles are %s)" % ("" if len(unknown) == 1 else "s", names,
                                           ", ".join(ROLES)))
        return lines
    except Exception:                                  # noqa: BLE001
        return []


# -------------------------------------------------------------- Style
def _kit(name):
    """A kit module (atech_detail, atech_cad, atech_look) beside this one,
    or None."""
    try:
        return importlib.import_module(name)
    except Exception:                                  # noqa: BLE001
        pass
    if __package__:
        try:
            return importlib.import_module("%s.%s" % (__package__, name))
        except Exception:                              # noqa: BLE001
            pass
    return None


def _set_reason(reason):
    cad = _kit("atech_cad")
    try:
        if cad is not None:
            cad._LAST_REASON[0] = reason
    except Exception:                                  # noqa: BLE001
        pass
    print(reason)


def _last_reason():
    cad = _kit("atech_cad")
    try:
        return cad._LAST_REASON[0] if cad is not None else None
    except Exception:                                  # noqa: BLE001
        return None


def _clear_reason():
    cad = _kit("atech_cad")
    try:
        if cad is not None:
            cad._LAST_REASON[0] = None
    except Exception:                                  # noqa: BLE001
        pass


def _refused(helper, why):
    """Record that `helper` (S.edges, S.surface, ...) did not do its job,
    for ./check's NOTE lines. Never raises."""
    try:
        why = " ".join(str(why).split())[:300]
        row = (helper, why)
        if why and row not in REFUSED and len(REFUSED) < REFUSED_MAX:
            REFUSED.append(row)
    except Exception:                                  # noqa: BLE001
        pass


def _xyz(p):
    try:
        if hasattr(p, "x"):
            return float(p.x), float(p.y), float(getattr(p, "z", 0.0))
        t = [float(c) for c in p]
        return (t + [0.0, 0.0, 0.0])[0], (t + [0.0, 0.0])[1], \
            (t[2] if len(t) > 2 else 0.0)
    except Exception:                                  # noqa: BLE001
        return None


#: Style.feet: the style's feet -> atech_detail.foot(style=...).
FOOT_STYLE = {"bun": "bun", "leg": "leg", "skid": "skid", "pad": "pad",
              "cone": "cone", "plinth": "dome"}
LEG_SPLAY = 12.0
#: Style.feet: how far (mm) each foot reaches up into the body above its
#: point, so fusing it shares volume (a face touch fails ./check's joint
#: gate when the foot is a separate part)
FOOT_STUB = 0.5


class Style(object):
    """The style a model.py builds with (cad.style()). With no style.json
    `chosen` is False and it behaves as the house look; an unreadable file
    gives the house look with `fallback` True. No method raises."""

    def __init__(self, d=None, ws=None):
        try:
            s = normalize(d) if isinstance(d, dict) and "problems" not in d else d
            if not isinstance(s, dict):
                s = None
        except Exception:                              # noqa: BLE001
            s = None
        self.chosen = s is not None
        self.fallback = bool(s and s.get("fallback"))
        self.ws = ws
        self.data = s if s is not None else house_style("")
        if s is None:
            self.data["fallback"] = False
        d = self.data
        self.preset = d.get("preset")
        self.label = d.get("label") or ""
        self.words = tuple(d.get("words") or ())
        self.palette = dict(d.get("palette") or HOUSE)
        self.font = d.get("font") or "sans"
        self.case = d.get("case") or "upper"
        self.problems = list(d.get("problems") or ())
        if self.fallback and d.get("problem"):
            self.problems.insert(0, d["problem"])

    def __repr__(self):
        return "Style(%s)" % (summary(self.data) if self.chosen else "house look")

    def _problem(self, text):
        if text not in self.problems and len(self.problems) < 20:
            self.problems.append(text)

    def color(self, role="body"):
        """rgb 0-1 of `role` (body, second, accent, trim, lens), of a
        material name or of a '#rrggbb' value. An unknown role gives the
        body colour."""
        try:
            USED.add(str(role)[:24])
            v = self.palette.get(role) if role in ROLES else role
            rgb = _value_rgb(v) if isinstance(v, str) else None
            if rgb is None and isinstance(v, str):
                mats = getattr(_kit("atech_detail"), "MATERIALS", None) or {}
                row = mats.get(_material_key(v))
                if row:
                    rgb = tuple(float(c) for c in row["ShapeColor"][:3])
            if rgb is None:
                self._problem("unknown colour role %s" % _short(role))
                if len(UNKNOWN) < 20:
                    UNKNOWN.add(str(role)[:24])
                rgb = _value_rgb(self.palette.get("body")) or _value_rgb(HOUSE["body"])
            return tuple(float(c) for c in rgb)
        except Exception:                              # noqa: BLE001
            return MATERIAL_RGB["matte_white"][0]

    def transparency(self, role="lens"):
        """Transparency for `role`: the lens is frosted 35, smoked 50, clear
        60 (the MATERIALS values); other roles 0."""
        try:
            USED.add(str(role)[:24])
            if role != "lens":
                return 0
            return MATERIAL_RGB[LENS_MATERIAL.get(self.palette.get("lens"),
                                                  "smoked")][1]
        except Exception:                              # noqa: BLE001
            return 0

    def radius(self, size):
        """The main edge radius for a body whose smallest outer size is
        `size`: max(small_r, radius_ratio x size), at most 0.45 x size, for
        rounded styles; 0.4 for sharp; the chamfer size for chamfer and
        facet styles. A bad size gives small_r."""
        try:
            USED.add("radius")
            d = self.data
            e = d.get("edges")
            if e == "sharp":
                return 0.4
            if e == "chamfer":
                return float(d.get("chamfer") or 0.4)
            if e == "facet":
                return 0.8
            if not _num(size) or size <= 0:
                return float(d.get("small_r") or 1.2)
            r = max(float(d["small_r"]), float(d["radius_ratio"]) * float(size))
            return min(r, 0.45 * float(size))
        except Exception:                              # noqa: BLE001
            return 1.2

    def edges(self, shape, edges=None):
        """`shape` with the style's edge language: rounded (atech_detail.
        soften), chamfered (cad.chamfer_safe), crisp (a 0.4 mm chamfer) or
        faceted (cad.facet, then 0.8 mm chamfers). On any failure it
        returns `shape` unchanged, with the reason in cad.last_reason()
        (./check names it in a NOTE). A chamfer or facet style needs a body
        built WITHOUT fillets (no fillet=, no cad.soften): a rounded body
        has no edge left to chamfer."""
        try:
            USED.add("edges")
            e = self.data.get("edges")
            _clear_reason()
            if e == "fillet":
                det = _kit("atech_detail")
                bb = shape.BoundBox
                size = min(bb.XLength, bb.YLength, bb.ZLength)
                out = det.soften(shape, self.radius(size), edges)
                why = _last_reason()
                if why and "no sharp edges" not in why:
                    _refused("S.edges", why)
                return out
            cad = _kit("atech_cad")
            why = None
            if e == "facet":
                look = _kit("atech_look")
                if look is None:
                    _set_reason("style edges: cad.facet is not in this kit "
                                "(the shape was kept unchanged)")
                    _refused("S.edges", _last_reason())
                    return shape
                faceted = look.facet(shape, float(self.data.get("facet") or 5.0))
                why = _last_reason()
                out = cad.chamfer_safe(faceted, 0.8, edges)
            elif e in ("chamfer", "sharp"):
                size = float(self.data.get("chamfer") or 0.4) if e == "chamfer" else 0.4
                out = cad.chamfer_safe(shape, size, edges)
            else:
                return shape
            why = why or _last_reason()
            if why:
                if "no suitable edges" in why:
                    why += (" - the body is already rounded: build it without fillet= "
                            "or cad.soften, then S.edges(body)")
                _refused("S.edges", why)
            return out
        except Exception as exc:                       # noqa: BLE001
            _set_reason("style edges failed: %s (the shape was kept unchanged)"
                        % (" ".join(str(exc).split()) or type(exc).__name__))
            _refused("S.edges", _last_reason())
            return shape

    def surface(self, body, core=None, zone=None, depth=None):
        """`body` with the style's surface pattern (flutes, ribs, dimples)
        through cad.skin_pattern; "none" returns `body`. On a hollow body
        pass core= (its smooth inner part), or call it before cad.hollow.
        On failure it returns `body` unchanged (./check names why)."""
        try:
            USED.add("surface")
            kind = self.data.get("surface")
            if kind in (None, "none"):
                return body
            look = _kit("atech_look")
            if look is None:
                _set_reason("style surface: cad.skin_pattern is not in this kit "
                            "(the shape was kept unchanged)")
                _refused("S.surface", _last_reason())
                return body
            _clear_reason()
            out = look.skin_pattern(body, kind, zone=zone or
                                    self.data.get("surface_zone") or None,
                                    core=core, depth=depth)
            why = _last_reason()
            if why and out is body:
                if core is None and "core" in why:
                    why += (" - pass core= (the body's smooth inner part, about 0.8 mm "
                            "in), or on a hollow body call S.surface before cad.hollow")
                _refused("S.surface", why)
            return out
        except Exception as exc:                       # noqa: BLE001
            _set_reason("style surface failed: %s (the shape was kept unchanged)"
                        % (" ".join(str(exc).split()) or type(exc).__name__))
            _refused("S.surface", _last_reason())
            return body

    def mark(self, default=""):
        """The owner's text in the style's case when set, else `default` in the style's case; "" when there is neither (cad.text adds nothing for ""), so a product carries no name unless its owner asked for one."""
        try:
            USED.add("mark")
            t = (self.data.get("personal") or {}).get("text") or \
                (str(default) if default else "")
            c = self.case
            return t.upper() if c == "upper" else t.lower() if c == "lower" else t.title()
        except Exception:                              # noqa: BLE001
            return ""

    def feet(self, points, h=4.0, d=None, body=None):
        """The style's feet, one per point (x, y, z) on the body's underside: each tread ends flat at z - h and each foot reaches 0.5 mm up into the body; fuse them in with body = S.feet(points, body=body), never add them as parts of their own (./check fails a foot that only touches).

        Without body= it returns the list of feet (fuse them yourself with
        cad.fuse_one). Legs splay 12 degrees away from the centre of
        `points`. Ring and none feet give [] (with body=: the body
        unchanged). A foot that cannot be made is skipped and ./check
        names it."""
        out = []
        try:
            USED.add("feet")
            kind = FOOT_STYLE.get(self.data.get("feet"))
            det = _kit("atech_detail")
            pts = [q for q in (_xyz(p) for p in (points or ())) if q is not None]
            if kind is None or det is None or not pts:
                return [] if body is None else body
            hh = float(h) if _num(h) and h > 0 else 4.0
            dd = float(d) if _num(d) and d > 0 else 10.0
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            for p in pts:
                try:
                    f = self._foot(det, kind, p, hh, dd, cx, cy)
                except Exception as exc:               # noqa: BLE001
                    _refused("S.feet", "a foot at (%g, %g, %g) could not be made: %s"
                             % (p[0], p[1], p[2], " ".join(str(exc).split())[:120]))
                    continue
                out.append(f)
            if body is None:
                return out
            if not out:
                return body
            try:
                return _kit("atech_cad").fuse_one(body, *out)
            except Exception as exc:                   # noqa: BLE001
                _refused("S.feet", "the feet could not be fused into the body (%s); "
                         "the body was kept without them"
                         % " ".join(str(exc).split())[:160])
                return body
        except Exception:                              # noqa: BLE001
            return out if body is None else body

    @staticmethod
    def _foot(det, kind, p, h, d, cx, cy):
        """One foot of `kind` under point p: tread flat at p.z - h, top
        FOOT_STUB above p.z."""
        part = _kit("Part")
        app = _kit("FreeCAD")
        x, y, z = p
        if kind != "leg":
            return det.foot(d, h + FOOT_STUB, style=kind, at=(x, y, z + FOOT_STUB))
        # a leg: its axis through p, tilted LEG_SPLAY degrees away from the
        # centre, tapering to 0.7 d like atech_detail's; a ruled loft of
        # two level circles, so the tread lies flat at z - h and the top at
        # z + FOOT_STUB (a tilted cone cut level kept a loose bounding box)
        ux, uy = x - cx, y - cy
        n = (ux * ux + uy * uy) ** 0.5
        ux, uy = (ux / n, uy / n) if n > 1e-9 else (0.0, 0.0)
        k = math.tan(math.radians(LEG_SPLAY))
        bot = app.Vector(x + ux * k * h, y + uy * k * h, z - h)
        top = app.Vector(x - ux * k * FOOT_STUB, y - uy * k * FOOT_STUB, z + FOOT_STUB)
        up = app.Vector(0, 0, 1)
        f = part.makeLoft([part.Wire(part.makeCircle(0.35 * d, bot, up)),
                           part.Wire(part.makeCircle(0.5 * d, top, up))], True, True)
        if len(f.Solids) != 1 or not f.isValid():
            raise ValueError("the leg is not one solid")
        f = f.Solids[0]
        if f.Volume < 0:
            f.reverse()
        return f

    def motif(self, size=12.0):
        """The owner's motif as a 2D face (cad.motif), or None."""
        try:
            USED.add("motif")
            name = (self.data.get("personal") or {}).get("motif") or ""
            if not name:
                return None
            look = _kit("atech_look")
            if look is None:
                return None
            _clear_reason()
            if name == "drawing":
                drawing = (self.data.get("personal") or {}).get("drawing") or DRAWING_FILE
                out = look.motif(name, size, self.ws, drawing=drawing)
            else:
                out = look.motif(name, size, self.ws)
            if out is None and _last_reason():
                _refused("S.motif", _last_reason())
            return out
        except Exception:                              # noqa: BLE001
            return None
