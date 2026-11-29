#!/usr/bin/env python3
"""Report drift between brand/tokens.py and the atech.dev frontend's CSS.

brand/tokens.py says which frontend custom property each colour was copied
from (the comment after each LIGHT / DARK entry, e.g. `# --background`).
This tool reads those pairs, reads the frontend's globals.css (`:root` for
light, `.dark` for dark) and prints one row per pair:

    PASS same
    FAIL drift (tokens X, frontend Y)

It only reports; it writes nothing (owner decision Q1: no colour re-sync
this round). It is not part of brand/build.sh: CI has no frontend checkout.

Usage:
    python3 brand/tools/sync_frontend.py --check [--css PATH]

PATH defaults to $ATECH_FRONTEND_DIR/src/app/globals.css.
Exit: 0 every pair the same, 1 drift, 2 CANNOT DETERMINE (no css file).
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAND = os.path.dirname(HERE)
TOKENS = os.path.join(BRAND, "tokens.py")


def cited_pairs(tokens_path=TOKENS):
    """{mode: [(token, '--property'), ...]} from the provenance comments of
    the LIGHT and DARK dicts. AUTHORED entries cite no property and are
    left out."""
    with open(tokens_path, encoding="utf-8") as fh:
        text = fh.read()
    out = {"light": [], "dark": []}
    mode = None
    for line in text.split("\n"):
        m = re.match(r"^(LIGHT|DARK)\s*=\s*\{", line)
        if m:
            mode = m.group(1).lower()
            continue
        if mode and line.startswith("}"):
            mode = None
            continue
        if mode:
            m = re.match(r'\s*"(\w+)":\s*"#[0-9a-fA-F]+",\s*#\s*(--[\w-]+)', line)
            if m:
                out[mode].append((m.group(1), m.group(2)))
    return out


def token_values(tokens_path=TOKENS):
    ns = {}
    with open(tokens_path, encoding="utf-8") as fh:
        exec(compile(fh.read(), tokens_path, "exec"), ns)
    return {"light": ns["LIGHT"], "dark": ns["DARK"]}


def css_vars(text):
    """{'light': {--prop: value}, 'dark': {...}} from :root and .dark."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out = {"light": {}, "dark": {}}
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
        sel = m.group(1).split(";")[-1].strip()      # after @import ...; lines
        mode = {":root": "light", ".dark": "dark"}.get(sel)
        if mode is None:
            continue
        for d in m.group(2).split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                k = k.strip()
                if k.startswith("--"):
                    out[mode][k] = v.strip()
    return out


def _norm(v):
    v = (v or "").strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3})", v)
    if m:
        v = "#" + "".join(c * 2 for c in m.group(1))
    return v


def check(css_text, tokens_path=TOKENS):
    """[(verdict, mode, token, prop, ours, theirs)]."""
    pairs = cited_pairs(tokens_path)
    vals = token_values(tokens_path)
    fe = css_vars(css_text)
    rows = []
    for mode in ("light", "dark"):
        for tok, prop in pairs[mode]:
            ours = vals[mode][tok]
            theirs = fe[mode].get(prop)
            same = theirs is not None and _norm(theirs) == _norm(ours)
            rows.append(("PASS" if same else "FAIL", mode, tok, prop, ours, theirs))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", required=True,
                    help="report drift (the only mode; nothing is written)")
    ap.add_argument("--css", help="the frontend's globals.css")
    a = ap.parse_args(argv)
    path = a.css
    if not path:
        root = os.environ.get("ATECH_FRONTEND_DIR", "")
        path = os.path.join(root, "src", "app", "globals.css") if root else ""
    if not path or not os.path.isfile(path):
        print("CANNOT DETERMINE: no frontend checkout (%s)" % (path or "set ATECH_FRONTEND_DIR or --css"))
        return 2
    with open(path, encoding="utf-8") as fh:
        rows = check(fh.read())
    drift = 0
    for verdict, mode, tok, prop, ours, theirs in rows:
        if verdict == "PASS":
            print("PASS same   %-5s %-13s %s %s" % (mode, tok, prop, ours))
        else:
            drift += 1
            print("FAIL drift  %-5s %-13s %s (tokens %s, frontend %s)"
                  % (mode, tok, prop, ours, theirs if theirs is not None else "missing"))
    print("%d pair(s), %d drift" % (len(rows), drift))
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
