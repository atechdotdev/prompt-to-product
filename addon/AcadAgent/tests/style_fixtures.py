"""Shared fixtures of the STYLE tests (R1401-R1411): sample style dicts and
one canned ./check result with the style keys check.py writes (INT-C6 plus
style_used). Plain data, no FreeCAD, no Qt.

    CANNED_RES   a ./check result for a retro Walnut style.json (STYLE_RETRO)
                 with the owner's text "LEO": 5 parts, 4 on palette and one
                 off-palette part "Back"; rounded edges; the text record.
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
for _p in (ADDON, KIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

#: style.json of the canned result: retro, Walnut palette, "LEO".
STYLE_RETRO = {"v": 1, "preset": "retro", "set_by": "user",
               "palette": {"name": "Walnut", "body": "#6B4226", "second": "#EFE6D2",
                           "accent": "#D4A017", "trim": "brass", "lens": "smoked"},
               "personal": {"text": "LEO", "motif": "", "for": "", "where": "auto"}}

#: Sample B of the spec (e.1): bubbly, "MIA", for my daughter Mia, star, one mood.
STYLE_B = {"preset": "bubbly",
           "personal": {"text": "MIA", "for": "my daughter Mia", "motif": "star"},
           "mood": ["mood_1.jpg"]}

#: The worst case of the cap table (e.1): every optional part at its longest
#: and a material name in every role.
def style_worst(pid):
    return {"preset": pid,
            "personal": {"text": "W" * 24, "for": "y" * 40, "motif": "flower"},
            "mood": ["mood_1.jpg", "mood_2.jpg", "mood_3.jpg"], "note": "z" * 80,
            "palette": {"body": "brushed_alu", "second": "brushed_alu",
                        "accent": "brushed_alu", "trim": "brushed_alu",
                        "lens": "frosted"}}


def _rgb(h):
    return [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]


#: A ./check result (the keys check.py writes for the style, INT-C6).
CANNED_RES = {
    "ok": True,
    "part_colours": [
        {"label": "Body", "rgb": _rgb("#6B4226"), "area_mm2": 12000.0},
        {"label": "Top", "rgb": _rgb("#6B4226"), "area_mm2": 4000.0},
        {"label": "Knob", "rgb": _rgb("#D4A017"), "area_mm2": 300.0},
        {"label": "Grille", "rgb": [0.78, 0.64, 0.30], "area_mm2": 900.0},
        {"label": "Back", "rgb": _rgb("#E6E6E6"), "area_mm2": 8000.0},
    ],
    "texts": [{"text": "LEO", "label": None, "missing": []}],
    "style_edges": {"Body": {"round": 10, "sharp": 2},
                    "Top": {"round": 2, "sharp": 0}},
    "style_used": ["accent", "body", "edges", "mark", "trim"],
}


def canned_res():
    """A fresh deep copy of CANNED_RES (tests change it)."""
    return copy.deepcopy(CANNED_RES)


def write_style(ws, d):
    """Write `d` as <ws>/style.json the way a hand-made file would be (not
    through atech_style.save)."""
    path = os.path.join(ws, "style.json")
    if os.path.lexists(path):
        os.chmod(path, 0o644)
        os.unlink(path)
    if isinstance(d, str):
        d = d.encode("utf-8")
    elif not isinstance(d, bytes):
        d = json.dumps(d).encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(d)
    return path
