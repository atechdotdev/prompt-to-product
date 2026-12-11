"""Assembly video overlays, drawn on each finished frame with PIL: the
product's name over the opening shot, each step's caption (its number,
what goes on and where it comes from), a progress line, and the name
again at the end. Sizes are fractions of the frame height, so any
resolution works.

R1783: no confetti, no flash, no landing rings - the picture is the
assembly and nothing is drawn over the product.
"""
import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont

_FACES = {}
# (path, ttc index) per weight, best first; any that loads wins
_CANDIDATES = {
    "heavy": [("/System/Library/Fonts/Avenir Next.ttc", 8), ("/System/Library/Fonts/Avenir Next.ttc", 0),
              ("/System/Library/Fonts/HelveticaNeue.ttc", 1), ("DejaVuSans-Bold.ttf", 0)],
    "bold": [("/System/Library/Fonts/Avenir Next.ttc", 2), ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
             ("DejaVuSans-Bold.ttf", 0)],
    "regular": [("/System/Library/Fonts/Avenir Next.ttc", 5), ("/System/Library/Fonts/HelveticaNeue.ttc", 0),
                ("DejaVuSans.ttf", 0)],
}
#: The app's own typeface (acadagent/fonts), tried first when it is there.
_OWN = {"heavy": "Inter-Bold.ttf", "bold": "Inter-SemiBold.ttf", "regular": "Inter-Regular.ttf"}


def _find(name):
    """A font file: an absolute path as it is, else `name` in the usual
    folders (the app's fonts/, the bundle's, matplotlib's, the system's)."""
    if os.path.isabs(name):
        return name if os.path.isfile(name) else None
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    roots = [os.path.join(here, "fonts"), os.path.join(sys.prefix, "fonts"),
             os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(sys.executable or ""))),
                          "fonts"),
             "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/TTF", "/usr/share/fonts/dejavu"]
    roots += glob.glob(os.path.join(sys.prefix, "lib", "python3*", "site-packages", "matplotlib",
                                    "mpl-data", "fonts", "ttf"))
    for r in roots:
        p = os.path.join(r, name)
        if os.path.isfile(p):
            return p
    return None


def font(weight, px):
    key = (weight, int(px))
    if key in _FACES:
        return _FACES[key]
    f = None
    for path, idx in [(_OWN.get(weight, ""), 0)] + _CANDIDATES.get(weight, []):
        p = _find(path) if path else None
        if not p:
            continue
        try:
            f = ImageFont.truetype(p, int(px), index=idx)
            break
        except OSError:
            continue
    if f is None:
        try:
            f = ImageFont.load_default(size=int(px))
        except TypeError:
            f = ImageFont.load_default()
    _FACES[key] = f
    return f


def _rgb(c, a=1.0):
    return tuple(int(max(0, min(1, x)) * 255) for x in c[:3]) + (int(max(0, min(1, a)) * 255),)


def draw(img, plan, st, env, spec, W, H):
    """img: uint8 HxWx3 -> PIL RGB with this frame's overlays."""
    base = Image.fromarray(img).convert("RGBA")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    u = H / 100.0                                      # 1 % of the height
    text_c = env.get("text", (0.09, 0.09, 0.10))
    accent = plan.accent
    title = str(spec.get("title") or "Your design")[:48]
    # --- the name over the opening shot, and at the end
    for a, sub in ((st.get("title") or 0.0, spec.get("tagline") or ""),
                   (st.get("end") or 0.0, spec.get("summary") or "")):
        if a <= 0:
            continue
        x0 = 6 * u
        d.rectangle((x0, H - 21.0 * u, x0 + 6 * u * a, H - 20.3 * u), fill=_rgb(accent, a))
        d.text((x0, H - 12.5 * u), title, font=font("heavy", 7.0 * u), fill=_rgb(text_c, a),
               anchor="ls")
        if sub:
            d.text((x0 + 0.2 * u, H - 7.6 * u), str(sub)[:90], font=font("regular", 3.0 * u),
                   fill=_rgb(text_c, 0.72 * a), anchor="ls")
    # --- the step's caption (lower left) and its number (lower right)
    step = st.get("step")
    if step:
        i, s, a = step[0], step[1], step[2]
        f1, f2, f3 = font("bold", 4.2 * u), font("regular", 2.7 * u), font("bold", 2.4 * u)
        x, y = 6 * u, H - 9.4 * u
        d.rectangle((x - 2.0 * u, y - 3.6 * u, x - 1.5 * u, y + (3.4 * u if s.sub else 0.6 * u)),
                    fill=_rgb(accent, a))
        d.text((x, y), s.title, font=f1, fill=_rgb(text_c, a), anchor="ls")
        if s.sub:
            d.text((x, y + 3.4 * u), s.sub, font=f2, fill=_rgb(text_c, 0.72 * a), anchor="ls")
        d.text((W - 6 * u, y + 3.4 * u), "%d / %d" % (i + 1, len(plan.steps)), font=f3,
               fill=_rgb(text_c, 0.72 * a), anchor="rs")
    prog = st.get("progress")
    if prog is not None:
        d.rectangle((0, H - 0.5 * u, W * prog, H), fill=_rgb(accent, 0.95))
    return Image.alpha_composite(base, layer).convert("RGB")
