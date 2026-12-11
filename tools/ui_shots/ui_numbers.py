#!/usr/bin/env python3
"""ui_numbers.py - the UI acceptance numbers N1-N7 from a grab_ui.py run.

    python3 ui_numbers.py SHOTS_DIR [--json OUT.json] [--max-lines 25]

SHOTS_DIR is the folder grab_ui.py wrote: manifest_<theme>_<W>x<H>.json and
the PNGs they name. One verdict line per check, then the details:

  N1 fits_screen    every window grab fits its screen (manifest
                    "fits_screen"; grabs of a whole scroll content are not
                    windows and are left out)
  N2 text contrast  every enabled text box in every grab measures at least
                    4.5:1 (contrast.measure on the PNG). A box mostly
                    scrolled out of view is skipped; a box with no text
                    pixels is CANNOT DETERMINE.
  N3 no clipped     every button is at least as wide as its sizeHint
     buttons        (a button that elides its text on purpose and says so
                    in "shown_text" passes)
  N4 sidebar chrome sidebar_head_height <= 136 at 1280x720
  N5 view bar       viewbar_controls <= 11 at 1440x900, and the view bar's
                    main action keeps its label at 1280x720
  N6 fonts          fonts.ui is 'Inter' and fonts.mono is 'Geist Mono'
  N7 no surprises   no errors and no unexpected modals in any manifest

Exit status: 1 when any check FAILs, 2 when something is CANNOT DETERMINE
and nothing FAILed, 0 when all PASS. Run it with a python that has Pillow
(the built app's usr/bin/python has it); without Pillow, N2 is CANNOT
DETERMINE.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

PASS, FAIL, CD = "PASS", "FAIL", "CANNOT DETERMINE"
#: N2: the WCAG AA ratio for body text.
MIN_RATIO = 4.5
#: N2: a box is measured when at least this share of the widget is visible.
MIN_VISIBLE = 0.6
#: N3: a parent may hide this many px of a button's side (rounding).
CUT_SLACK_PX = 2
#: N4, N5
MAX_HEAD = 136
MAX_VIEWBAR = 11
FONT_UI = "'Inter'"
FONT_MONO = "'Geist Mono'"
SMALL = (1280, 720)
LARGE = (1440, 900)

_TAG = re.compile(r"manifest_(.+)\.json$")


def load(folder):
    """[(tag, manifest dict)] in name order. A manifest that is not JSON
    is returned as {"_broken": reason}."""
    out = []
    for path in sorted(glob.glob(os.path.join(folder, "manifest_*.json"))):
        tag = _TAG.search(os.path.basename(path)).group(1)
        try:
            with open(path, encoding="utf-8") as fh:
                out.append((tag, json.load(fh)))
        except (OSError, ValueError) as exc:
            out.append((tag, {"_broken": repr(exc)}))
    return out


def _screen(m):
    s = m.get("screen") or []
    return tuple(s) if len(s) == 2 else None


def _worst(verdicts):
    if FAIL in verdicts:
        return FAIL
    if CD in verdicts or not verdicts:
        return CD
    return PASS


class Check(object):
    """One check's verdict and the lines that explain it."""

    def __init__(self, key, title):
        self.key, self.title = key, title
        self.verdicts = []
        self.lines = []
        self.counts = {}

    def add(self, verdict, line=None):
        self.verdicts.append(verdict)
        if line:
            self.lines.append("%s %s" % ("" if verdict == PASS else verdict + ":", line))

    def note(self, line):
        self.lines.append(line)

    @property
    def verdict(self):
        return _worst(self.verdicts)

    def to_dict(self):
        return {"check": self.key, "title": self.title, "verdict": self.verdict,
                "counts": self.counts, "lines": self.lines}


# ----------------------------------------------------------------- checks
def _broken(check, mans):
    ok = []
    for tag, m in mans:
        if "_broken" in m:
            check.add(CD, "%s: manifest unreadable (%s)" % (tag, m["_broken"]))
        else:
            ok.append((tag, m))
    return ok


def n1(mans):
    c = Check("N1", "fits_screen")
    for tag, m in _broken(c, mans):
        n = 0
        for g in m.get("grabs", []):
            if not g.get("ok"):
                continue
            window = g.get("window")
            if window is None:          # older manifests: no "window" field
                window = "_full" not in g.get("name", "")
            if not window:
                continue
            n += 1
            if "fits_screen" not in g:
                c.add(CD, "%s %s: no fits_screen" % (tag, g.get("name")))
            elif not g["fits_screen"]:
                c.add(FAIL, "%s %s: %sx%s is larger than the screen %s" % (
                    tag, g.get("name"), *(g.get("size") or ["?", "?"]),
                    "x".join(str(v) for v in m.get("screen", []))))
            else:
                c.add(PASS)
        c.counts[tag] = n
        if n == 0:
            c.add(CD, "%s: no window grab" % tag)
    if not mans:
        c.add(CD, "no manifest")
    return c


def _visible_enough(t):
    x, y, w, h = t["box"]
    fw, fh = t.get("width"), t.get("height")
    if fw and fh:
        return w >= MIN_VISIBLE * fw and h >= MIN_VISIBLE * fh
    return h >= 8 and w >= 4


def _cut_by_parent(t):
    """The px of a button its parent shows when the parent cuts it from
    the side (shown width < own width, while its height shows), else None.
    A button scrolled half out of view (height cut) is not counted here."""
    fw, fh = t.get("width"), t.get("height")
    if not fw or not fh:
        return None
    x, y, w, h = t["box"]
    if h >= MIN_VISIBLE * fh and w < fw - CUT_SLACK_PX:
        return w
    return None


def n2(mans, folder, measure=None):
    c = Check("N2", "text contrast >= %.1f" % MIN_RATIO)
    if measure is None:
        try:
            sys.path.insert(0, HERE)
            from contrast import measure                 # noqa: F811
            from PIL import Image
        except ImportError as exc:
            c.add(CD, "Pillow is not available here (%s): run with the built "
                      "app's python" % exc)
            return c
    else:
        from PIL import Image
    boxes = skipped = disabled = 0
    bad = {}
    for tag, m in _broken(c, mans):
        for g in m.get("grabs", []):
            if not g.get("ok") or not g.get("file"):
                continue
            path = os.path.join(folder, g["file"])
            if not os.path.isfile(path):
                c.add(CD, "%s %s: picture %s is missing" % (tag, g.get("name"), g["file"]))
                continue
            img = None
            for t in g.get("texts", []):
                if not (t.get("text") or "").strip():
                    continue
                if not t.get("enabled", True):
                    disabled += 1
                    continue
                if not _visible_enough(t):
                    skipped += 1
                    continue
                if img is None:
                    img = Image.open(path).convert("RGB")
                x, y, w, h = t["box"]
                x0, y0 = max(0, x), max(0, y)
                x1, y1 = min(img.width, x + w), min(img.height, y + h)
                where = "%s %s %s %r" % (tag, g.get("name"), t.get("name") or t.get("cls"),
                                         t["text"][:40])
                boxes += 1
                if x1 - x0 < 2 or y1 - y0 < 2:
                    c.add(CD, where + ": the box is outside the picture")
                    continue
                bg, fg, ratio = measure(img, (x0, y0, x1, y1))
                if bg == fg:
                    c.add(CD, where + ": no text pixels in the box")
                    continue
                if ratio < MIN_RATIO:
                    key = (tag, t.get("name") or t.get("cls"), t["text"][:40])
                    prev = bad.get(key)
                    if prev is None or ratio < prev[0]:
                        bad[key] = (ratio, g.get("name"), bg, fg)
                    c.verdicts.append(FAIL)
                else:
                    c.add(PASS)
    for (tag, name, text), (ratio, grab, bg, fg) in sorted(bad.items()):
        c.lines.append("FAIL: %s %s %s %r %.2f:1 (fg #%02x%02x%02x on #%02x%02x%02x)" % (
            tag, grab, name, text, ratio, *fg, *bg))
    c.counts = {"boxes": boxes, "below": len(bad), "skipped_partly_hidden": skipped,
                "disabled": disabled}
    c.note("%d boxes measured, %d below %.1f (unique), %d skipped as mostly "
           "scrolled out of view, %d disabled" % (boxes, len(bad), MIN_RATIO,
                                                  skipped, disabled))
    if not mans:
        c.add(CD, "no manifest")
    return c


def _is_button(t):
    b = t.get("button")
    if b is not None:
        return bool(b)
    cls = t.get("cls", "")
    return "Button" in cls or cls in ("QCheckBox", "QRadioButton")


def n3(mans):
    c = Check("N3", "no clipped buttons")
    n = elided = 0
    bad = {}
    for tag, m in _broken(c, mans):
        for g in m.get("grabs", []):
            for t in g.get("texts", []):
                if not _is_button(t):
                    continue
                w = t.get("width")
                if w is None:
                    if not _visible_enough(t):
                        continue
                    w = t["box"][2]
                hint = t.get("sizeHint_width")
                if hint is None:
                    c.add(CD, "%s %s %r: no sizeHint_width" % (tag, g.get("name"), t.get("text")))
                    continue
                n += 1
                cut = _cut_by_parent(t)
                if cut is not None:
                    # R1590: wide enough itself, but its parent shows only
                    # part of it (a chip row squeezed to one column)
                    key = (tag, t.get("name") or t.get("cls"), (t.get("text") or "")[:40])
                    bad.setdefault(key, (cut, t.get("width"), g.get("name")))
                    c.verdicts.append(FAIL)
                    continue
                if w >= hint:
                    c.add(PASS)
                    continue
                shown = t.get("shown_text")
                if shown is not None and shown != t.get("text"):
                    elided += 1
                    c.add(PASS)
                    continue
                key = (tag, t.get("name") or t.get("cls"), (t.get("text") or "")[:40])
                bad.setdefault(key, (w, hint, g.get("name")))
                c.verdicts.append(FAIL)
    for (tag, name, text), (w, hint, grab) in sorted(bad.items()):
        c.lines.append("FAIL: %s %s %s %r shows %d px, needs %d" % (tag, grab, name, text, w, hint))
    c.counts = {"buttons": n, "clipped": len(bad), "elided_on_purpose": elided}
    c.note("%d buttons, %d clipped (unique), %d elide on purpose" % (n, len(bad), elided))
    if not mans:
        c.add(CD, "no manifest")
    return c


def n4(mans):
    c = Check("N4", "sidebar chrome <= %d px at %dx%d" % ((MAX_HEAD,) + SMALL))
    seen = False
    for tag, m in _broken(c, mans):
        if _screen(m) != SMALL:
            continue
        seen = True
        v = m.get("sidebar_head_height")
        if v is None:
            c.add(CD, "%s: sidebar_head_height is null (no sidebar stack found)" % tag)
        elif v > MAX_HEAD:
            c.add(FAIL, "%s: %d px" % (tag, v))
        else:
            c.add(PASS, "%s: %d px" % (tag, v))
    if not seen:
        c.add(CD, "no %dx%d manifest" % SMALL)
    return c


def n5(mans):
    c = Check("N5", "view bar <= %d controls at %dx%d, main action labelled at %dx%d"
              % ((MAX_VIEWBAR,) + LARGE + SMALL))
    big = small = False
    for tag, m in _broken(c, mans):
        scr = _screen(m)
        if scr == LARGE:
            big = True
            v = m.get("viewbar_controls")
            if v is None:
                c.add(CD, "%s: viewbar_controls is null (no view bar counted)" % tag)
            elif v > MAX_VIEWBAR:
                c.add(FAIL, "%s: %d controls" % (tag, v))
            else:
                c.add(PASS, "%s: %d controls" % (tag, v))
        if scr == SMALL:
            small = True
            if "viewbar_ask_text" not in m or m["viewbar_ask_text"] is None:
                c.add(CD, "%s: viewbar_ask_text is null" % tag)
            elif not str(m["viewbar_ask_text"]).strip():
                c.add(FAIL, "%s: the main action lost its label" % tag)
            else:
                c.add(PASS, "%s: main action %r" % (tag, m["viewbar_ask_text"]))
    if not big:
        c.add(CD, "no %dx%d manifest" % LARGE)
    if not small:
        c.add(CD, "no %dx%d manifest" % SMALL)
    return c


def n6(mans):
    c = Check("N6", "fonts %s and %s" % (FONT_UI, FONT_MONO))
    for tag, m in _broken(c, mans):
        f = m.get("fonts")
        if not isinstance(f, dict):
            c.add(CD, "%s: fonts is null" % tag)
            continue
        ui, mono = f.get("ui"), f.get("mono")
        if ui == FONT_UI and mono == FONT_MONO:
            c.add(PASS, "%s: %s / %s" % (tag, ui, mono))
        else:
            c.add(FAIL, "%s: ui %r, mono %r" % (tag, ui, mono))
    if not mans:
        c.add(CD, "no manifest")
    return c


def n7(mans):
    c = Check("N7", "no errors, no unexpected modals")
    for tag, m in _broken(c, mans):
        errs = m.get("errors")
        mods = m.get("unexpected_modals")
        if errs is None or mods is None:
            c.add(CD, "%s: errors or unexpected_modals missing" % tag)
            continue
        for e in errs:
            c.add(FAIL, "%s error in %s: %s" % (tag, e.get("step"), (e.get("error") or "")[:160]))
        for mm in mods:
            c.add(FAIL, "%s unexpected modal %r: %s" % (tag, mm.get("title"),
                                                         (mm.get("text") or "")[:120]))
        if not errs and not mods:
            c.add(PASS)
    if not mans:
        c.add(CD, "no manifest")
    return c


def evaluate(folder, measure=None):
    """[Check] for N1-N7 over the manifests in `folder`."""
    mans = load(folder)
    return [n1(mans), n2(mans, folder, measure), n3(mans), n4(mans), n5(mans),
            n6(mans), n7(mans)]


def exit_code(checks):
    vs = [c.verdict for c in checks]
    return 1 if FAIL in vs else (2 if CD in vs else 0)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("shots")
    ap.add_argument("--json", default=None)
    ap.add_argument("--max-lines", type=int, default=25)
    a = ap.parse_args(argv)
    mans = load(a.shots)
    print("manifests: %s" % (", ".join(t for t, _m in mans) or "none"))
    checks = evaluate(a.shots)
    for c in checks:
        print("%s %-60s %s" % (c.key, c.title, c.verdict))
        lines = [ln for ln in c.lines if ln.strip()]
        for ln in lines[:a.max_lines]:
            print("    " + ln.strip())
        if len(lines) > a.max_lines:
            print("    ... %d more" % (len(lines) - a.max_lines))
    code = exit_code(checks)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"shots": os.path.abspath(a.shots), "exit": code,
                       "checks": [c.to_dict() for c in checks]}, fh, indent=1)
    return code


if __name__ == "__main__":
    sys.exit(main())
