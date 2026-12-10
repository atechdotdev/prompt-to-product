"""p2p_accept - is the product what the brief asked for? (R1110)

The brief (p2p_brief) ends in acceptance criteria: the product's
definition of done. This module tests a built design against them:

    check(brief, facts)      [{"id", "text", "state", "detail"}], one per
                             criterion; state "met" | "not met" | "unknown"
    score(rows)              (met, total)
    line(rows)               one BRIEF line for ./check
    lines(rows)              the ./check BRIEF lines (the summary, then one
                             per criterion not met)
    markdown(rows)           a table for the product pack
    facts_from_check(res, ws)   the facts from ./check's result dict

facts = {
  "modules": [{"module": "button", "ports": [3]}],    # seated or cabled
  "whole_mm": [x, y, z] | None,                       # all printed parts
  "parts": [{"label": "Case", "size_mm": [x, y, z]}], # printed parts
  "check": "pass" | "fail" | None,
  "electrical_errors": 0 | None,
  "code": "setup + loop text of project.yaml" | None,
  "colours": ["black", ...] | None,                   # the printed parts'
  "texts": [{"text": "MIA", "missing": []}] | None,   # cad.text records
}

"unknown" is honest: a fact the caller could not give is never guessed.
Information only: ./check prints it, no verdict changes on it.
Python 3.9+, stdlib only.
"""
import os
import re

import p2p_printers

MET, NOT_MET, UNKNOWN = "met", "not met", "unknown"
#: R1405: brief colour words no part RGB can show (p2p_brief.UNMEASURED).
UNMEASURED = ("clear", "transparent")
#: mm a size may run over the brief before it is "not met" (rounding,
#: a chamfer): the brief reads words, not tolerances.
SIZE_SLACK = 1.0

#: brief trigger/action module -> the firmware instance the code must use
#: (atech_firmware.INSTANCE through SDK_ID); None: this check does not know
#: the module's code (no SDK driver, or one newer than this table: since
#: R1785 the soil sensor, the camera and the big screen have one).
INSTANCE = {
    "button": "btn", "light": "led", "screen": "screen", "speaker": "spk",
    "microphone": "mic", "dc_motor": "motor", "orientation": "imu",
    "temp_humidity": "th", "distance_sensor": "tof", "knob": "knob",
    "stepper_motor": "stepper", "pir": "pir", "scd40_air_quality": "co2",
    "robot_arm": "arm", "timer": "millis", "soil_sensor": None, "load_cell": None,
    "camera": None, "big_screen": None,
}


def _row(a, state, detail=""):
    return {"id": a["id"], "text": a["text"], "state": state, "detail": detail}


def _fmt(dims):
    return " x ".join("any" if d is None else "%g" % round(d, 1) for d in dims)


def size_ok(want, have, slack=SIZE_SLACK):
    """want [x, y, z] (None: any) against the built size have [x, y, z].
    All three given: the product may be turned any way (largest against
    largest). One or two given: those axes as modelled (Z is up)."""
    if not have:
        return None
    if all(w is not None for w in want):
        return all(h <= w + slack for w, h in zip(sorted(want), sorted(have)))
    return all(w is None or h <= w + slack for w, h in zip(want, have))


def code_uses(code, inst):
    """True when the firmware code names the instance (btn.wasPressed(),
    led.setAll(...), millis())."""
    if inst == "millis":
        return re.search(r"\bmillis\s*\(", code) is not None
    return re.search(r"\b%s\d*\s*(?:\.|->|_\w+\b)" % re.escape(inst), code) is not None


def check(brief, facts):
    facts = facts or {}
    mods = {}
    for m in facts.get("modules") or []:
        mods[m.get("module")] = mods.get(m.get("module"), 0) + 1
    known_mods = facts.get("modules") is not None
    out = []
    for a in brief.get("acceptance") or []:
        k = a["kind"]
        if k == "module":
            if not known_mods:
                out.append(_row(a, UNKNOWN, "no build yet"))
            else:
                n = mods.get(a["module"], 0)
                out.append(_row(a, MET if n >= a["min"] else NOT_MET,
                                "%d in the build" % n))
        elif k == "without":
            if not known_mods:
                out.append(_row(a, UNKNOWN, "no build yet"))
            else:
                n = mods.get(a["module"], 0)
                out.append(_row(a, NOT_MET if n else MET,
                                "%d in the build" % n if n else ""))
        elif k == "print_only":
            if not known_mods:
                out.append(_row(a, UNKNOWN, "no build yet"))
            else:
                out.append(_row(a, MET if not mods else NOT_MET,
                                ("%d module%s in the build" % (sum(mods.values()),
                                 "" if sum(mods.values()) == 1 else "s")) if mods else ""))
        elif k == "size":
            have = facts.get("whole_mm")
            ok = size_ok(a["max_mm"], have)
            out.append(_row(a, UNKNOWN if ok is None else (MET if ok else NOT_MET),
                            ("is %s mm" % _fmt(have)) if have else "no build yet"))
        elif k == "printable":
            parts = facts.get("parts")
            if parts is None:
                out.append(_row(a, UNKNOWN, "no build yet"))
            else:
                big = [p["label"] for p in parts
                       if not p2p_printers.printers_for(p["size_mm"])]
                small = [p["label"] for p in parts
                         if p2p_printers.printers_for(p["size_mm"]) and not
                         p2p_printers.fits(p["size_mm"], p2p_printers.PRINTERS[0][2])]
                if big:
                    out.append(_row(a, NOT_MET, "too big for every Bambu bed: %s"
                                    % ", ".join(big)))
                else:
                    out.append(_row(a, MET, ("needs a 256 mm bed or bigger: %s"
                                             % ", ".join(small)) if small else
                                    "fits even the A1 mini"))
        elif k == "checked":
            c = facts.get("check")
            out.append(_row(a, UNKNOWN if c is None else (MET if c == "pass" else NOT_MET)))
        elif k == "electrical":
            e = facts.get("electrical_errors")
            out.append(_row(a, UNKNOWN if e is None else (MET if e == 0 else NOT_MET),
                            ("%d error%s" % (e, "" if e == 1 else "s")) if e else ""))
        elif k == "firmware":
            out.append(_firmware_row(a, brief, facts.get("code")))
        elif k == "personal_text":
            out.append(_personal_row(a, facts.get("texts")))
        elif k == "colours":
            have = facts.get("colours")
            if not have:
                out.append(_row(a, UNKNOWN, "no colours set on the parts"))
            else:
                have = _colour_words(have)
                miss = [c for c in a["colours"] if c not in have]
                # R1405: a part's RGB never says "clear" (a transparency)
                if miss and all(c in UNMEASURED for c in miss):
                    out.append(_row(a, UNKNOWN, "%s is a transparency, not "
                                    "measured" % " and ".join(miss)))
                elif miss and isinstance(a.get("style_roles"), dict):
                    # R1405 review: a style's row names the roles it misses
                    roles = [str(a["style_roles"].get(c) or c) for c in miss]
                    out.append(_row(a, NOT_MET, "no part in the style's %s colour"
                                    % " and ".join(roles)))
                else:
                    out.append(_row(a, NOT_MET if miss else MET,
                                    ("missing %s" % ", ".join(miss)) if miss else ""))
        else:
            out.append(_row(a, UNKNOWN, "not a criterion this app can test"))
    return out


def _colour_words(have):
    """R1405 review: the part colours a caller gave, as brief colour words.
    The product window gives export names ("Signal red", "Matte white") or
    "#rrggbb" for a colour outside the kit's list (a style's palette): a
    hex counts as its nearest brief word, a name as the brief words in it."""
    import p2p_brief
    out = set()
    for c in have:
        if not isinstance(c, str):
            continue
        low = c.strip().lower()
        out.add(low)
        if re.match(r"^#[0-9a-f]{6}$", low):
            w = p2p_brief.colour_word(low)
            if w:
                out.add(w)
            continue
        for w in p2p_brief.COLOURS:
            if re.search(r"(?<![\w-])%s(?![\w-])" % w, low):
                out.add("grey" if w == "gray" else w)
    return out


def _personal_row(a, texts):
    """R1405: the owner's text (the style's personal text) against ./check's
    text records: met when a recorded text holds it (any case) with every
    letter drawn; not met when none holds it or a letter is missing; unknown
    without a record."""
    want = str(a.get("personal_text") or "")
    if not isinstance(texts, list):
        return _row(a, UNKNOWN, "the lettering was not checked")
    missing = []
    for t in texts:
        if not isinstance(t, dict) or not isinstance(t.get("text"), str):
            continue
        if want.lower() in t["text"].lower():
            miss = [str(m) for m in (t.get("missing") or [])]
            if not miss:
                return _row(a, MET, 'found in "%s"' % t["text"])
            missing = miss
    if missing:
        return _row(a, NOT_MET, "letters the font cannot draw: %s" % "".join(missing))
    return _row(a, NOT_MET, "not on the product" if texts else "no text on the product")


def _firmware_row(a, brief, code):
    if not code or not code.strip() or not re.search(r"[;(]", code):
        return _row(a, NOT_MET if code is not None else UNKNOWN,
                    "project.yaml has no code yet" if code is not None else "no project.yaml")
    miss, skip = [], []
    for r in brief.get("behaviours") or []:
        for mod in (r.get("trigger"), r.get("action")):
            if not mod:
                continue
            inst = INSTANCE.get(mod)
            if inst is None:
                skip.append(mod)
            elif not code_uses(code, inst):
                miss.append("%s (%s)" % (inst, "when %s" % r["when"] if mod == r.get("trigger")
                                         else r["then"]))
    if miss:
        return _row(a, NOT_MET, "the code never uses %s" % "; ".join(miss))
    if skip:
        return _row(a, UNKNOWN, "no Atech SDK driver yet for %s" % ", ".join(sorted(set(skip))))
    return _row(a, MET, "the code uses every module the behaviours name")


def score(rows):
    return sum(r["state"] == MET for r in rows), len(rows)


def line(rows):
    met, total = score(rows)
    bad = [r for r in rows if r["state"] == NOT_MET]
    unk = [r for r in rows if r["state"] == UNKNOWN]
    s = "BRIEF %d of %d criteria met" % (met, total)
    if bad:
        s += "; not met: %d" % len(bad)
    if unk:
        s += "; unknown: %d" % len(unk)
    return s + " (BRIEF.md 'Done when'; information, not a gate)"


def lines(rows):
    out = [line(rows)]
    for r in rows:
        if r["state"] == NOT_MET:
            out.append("BRIEF   not met: %s%s" % (r["text"], " - %s" % r["detail"]
                                                  if r["detail"] else ""))
    return out


STATE_MARK = {MET: "yes", NOT_MET: "**no**", UNKNOWN: "not known"}


def markdown(rows, title="Done when"):
    met, total = score(rows)
    L = ["## %s (%d of %d)" % (title, met, total), "", "| Criterion | Met | Why |",
         "|---|---|---|"]
    for r in rows:
        L.append("| %s | %s | %s |" % (r["text"].replace("|", "/"), STATE_MARK[r["state"]],
                                       (r["detail"] or "").replace("|", "/")))
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ ./check
def _code_from_project(ws):
    p = os.path.join(ws, "project.yaml")
    if not os.path.isfile(p):
        return None
    try:
        import atech_firmware
        proj = atech_firmware.read_project(p) or {}
        code = proj.get("code") or {}
        if isinstance(code, dict):
            return "%s\n%s" % (code.get("setup") or "", code.get("loop") or "")
        return str(code)
    except Exception:                                   # noqa: BLE001
        try:
            with open(p, encoding="utf-8") as fh:
                t = fh.read()
            return t.split("code:", 1)[1] if "code:" in t else ""
        except OSError:
            return None


def part_colour_words(part_colours):
    """R1405: ./check's res["part_colours"] (INT-C6) -> the sorted,
    de-duplicated brief colour words (p2p_brief.COLOURS) nearest to each
    part's rgb; None when there is no list (CANNOT DETERMINE)."""
    if not isinstance(part_colours, list):
        return None
    import p2p_brief
    words = set()
    for p in part_colours:
        if isinstance(p, dict):
            w = p2p_brief.colour_word(p.get("rgb"))
            if w:
                words.add(w)
    return sorted(words)


def facts_from_check(res, ws, electrical_errors=None):
    """./check's result dict -> facts. Printed parts are the objects that
    are not Atech hardware (the board, modules and cables are meshes and
    not in res["objects"]). R1405: "colours" from res["part_colours"],
    "texts" from res["texts"] (both None when ./check has no record)."""
    parts = []
    for f in res.get("objects") or []:
        if f.get("error") or not f.get("size"):
            continue
        parts.append({"label": f.get("label"), "size_mm": list(f["size"])[:3]})
    at = res.get("atech") or {}
    mods = [{"module": m.get("module") or m.get("label"), "ports": m.get("ports")}
            for m in at.get("modules") or []]
    return {
        "modules": mods,
        "whole_mm": res.get("whole_size"),
        "parts": parts,
        "check": "fail" if res.get("problems") else "pass",
        "electrical_errors": electrical_errors,
        "code": _code_from_project(ws) if ws else None,
        "colours": part_colour_words(res.get("part_colours")),
        "texts": res.get("texts") if isinstance(res.get("texts"), list) else None,
    }
