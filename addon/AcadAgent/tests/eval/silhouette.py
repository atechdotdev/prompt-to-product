#!/usr/bin/env python3
"""silhouette - how different two designs of one request are (R1739, G6).

"A car" must not give the same car every time. This measures it from the
built geometry, with no agent and no judgment call:

    describe(triangles)  ->  a small record of one design: its size, and its
                             silhouette from the side, from above and from
                             the front, each in a 96 x 96 grid
    compare(a, b)        ->  how much the silhouettes overlap (IoU per view,
                             1.0 = the same outline) and how the proportions
                             differ
    table(records)       ->  every pair of a set of runs, and a verdict

Two things are kept apart on purpose:

  PROPORTIONS  width : length and height : length. A long low car and a
               short tall one differ here even when both are boxes.
  OUTLINE      the silhouette with its bounding box stretched to a square,
               so the proportions are taken out: a wedge, a box and a dome
               differ here even at the same size. Compact things all fill
               most of their box (0.7 to 0.9 of it), so the plain overlap
               of two silhouettes says little: a car and a pebble-shaped
               box overlap 0.81. What tells designs apart is where they do
               NOT fill their box - the cut-away corners, the wheel arches,
               the slope of a bonnet - so "outline" is the overlap of those
               EMPTY parts, and the view in which two designs differ most
               is the one that counts. Measured 2026-12-09, mean of the
               three views: four runs of one request that came out as one
               design 0.70 to 0.82; the car against the box 0.34 to 0.38.

The design is first turned so its longer horizontal side is the length
(Z stays up), and each pair is compared in the mirror image that fits best
(a car facing +X and the same car facing -X are the same car).

fc_build writes describe()'s record as shape.json beside render.png for
every finished run; this file compares them:

    python3 silhouette.py RUN_A/shape.json RUN_B/shape.json [...]

Pure Python + Pillow (the app's own Python has it; so does the dev tree's).
"""
import base64
import json
import sys

N = 96
VIEWS = ("side", "top", "front")
#: R1739: two designs are "the same design" when their outlines match this
#: much in EVERY view (the least of the three counts: a wedge and a box are
#: alike from above and from the front, and not the same design) AND their
#: proportions are this close (verdict()). Measured 2026-12-09: the least
#: view of six pairs of one design 0.54 to 0.74; of the car against the box
#: 0.25 to 0.32. To be set again when there are runs a person calls
#: different designs of one product.
SAME_OUTLINE = 0.50
SAME_PROPORTION = 0.10
#: a view both designs fill this much is a box in both: the outline is the
#: same, and the few empty cells left say nothing
BOX_FILL = 0.97


def _image():
    from PIL import Image, ImageDraw
    return Image, ImageDraw


def describe(triangles, label=""):
    """The record of one design. triangles: an iterable of three (x, y, z)
    points each, in mm, of every printed part (not the board, the modules
    or the cables: they are inside and the same in every design)."""
    Image, ImageDraw = _image()
    tris = [tuple((float(p[0]), float(p[1]), float(p[2])) for p in t) for t in triangles]
    if not tris:
        raise ValueError("no geometry")
    lo = [min(p[i] for t in tris for p in t) for i in range(3)]
    hi = [max(p[i] for t in tris for p in t) for i in range(3)]
    size = [hi[i] - lo[i] for i in range(3)]
    # the longer horizontal side is the length
    swap = size[1] > size[0]
    L, W = (1, 0) if swap else (0, 1)
    dims = [size[L], size[W], size[2]]
    if min(dims) <= 0:
        raise ValueError("flat geometry: %r" % (dims,))

    def unit(p, axis):
        return (p[axis] - lo[axis]) / (hi[axis] - lo[axis])
    planes = {"side": (L, 2), "top": (L, W), "front": (W, 2)}
    masks, fill = {}, {}
    for view, (h, v) in planes.items():
        img = Image.new("1", (N, N), 0)
        draw = ImageDraw.Draw(img)
        k = N - 1
        for t in tris:
            pts = [(unit(p, h) * k, (1.0 - unit(p, v)) * k) for p in t]
            draw.polygon(pts, fill=1, outline=1)
        masks[view] = base64.b64encode(img.tobytes()).decode("ascii")
        fill[view] = round(_count(img) / float(N * N), 4)
    return {"label": label, "n": N, "size_mm": [round(d, 2) for d in dims],
            "turned": bool(swap), "triangles": len(tris), "masks": masks, "fill": fill}


def _count(img):
    return img.convert("L").histogram()[255]


def _mask(rec, view):
    Image, _ = _image()
    n = int(rec.get("n") or N)
    return Image.frombytes("1", (n, n), base64.b64decode(rec["masks"][view]))


def _iou(a, b):
    from PIL import ImageChops
    inter = _count(ImageChops.logical_and(a, b))
    union = _count(ImageChops.logical_or(a, b))
    return inter / float(union) if union else 1.0


def _flip(img, horizontal, vertical=False):
    from PIL import Image
    if horizontal:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    if vertical:
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    return img


def proportions(rec):
    """(width : length, height : length) of a record."""
    length, width, height = rec["size_mm"]
    return (width / length, height / length)


def _empty(img):
    from PIL import ImageChops
    return ImageChops.invert(img.convert("L")).convert("1")


def _outline(a, b):
    """The overlap of the EMPTY parts of two silhouettes (see the module
    text); 1.0 when both fill their box."""
    n = float(a.width * a.height)
    if _count(a) / n >= BOX_FILL and _count(b) / n >= BOX_FILL:
        return 1.0
    return _iou(_empty(a), _empty(b))


def compare(a, b):
    """How two records differ: {"outline": {view: 0..1} the overlap of the
    empty parts, "outline_mean", "outline_least" (the view in which they
    differ most), "iou": {view: 0..1} the plain overlap,
    "iou_mean", "mirror": the mirror image of b that fits best ("",
    "length", "width", "length+width"), "proportion_diff": the larger
    relative difference of width : length and height : length,
    "size_ratio": b's length over a's, "same": verdict()}."""
    if int(a.get("n") or N) != int(b.get("n") or N):
        raise ValueError("records of different grids")
    ma = {v: _mask(a, v) for v in VIEWS}
    best = None
    for fl in (False, True):            # b mirrored along its length
        for fw in (False, True):        # ... and across its width
            mb = {"side": _flip(_mask(b, "side"), fl),
                  # top: length runs across, width runs up
                  "top": _flip(_mask(b, "top"), fl, fw),
                  "front": _flip(_mask(b, "front"), fw)}
            outline = {v: _outline(ma[v], mb[v]) for v in VIEWS}
            mean = sum(outline.values()) / 3.0
            if best is None or mean > best[0]:
                best = (mean, outline, {v: _iou(ma[v], mb[v]) for v in VIEWS},
                        "+".join(n for n, on in (("length", fl), ("width", fw)) if on))
    mean, outline, iou, mirror = best
    pa, pb = proportions(a), proportions(b)
    pdiff = max(abs(x - y) / max(x, y) for x, y in zip(pa, pb))
    out = {"outline": {k: round(v, 3) for k, v in outline.items()},
           "outline_mean": round(mean, 3),
           "outline_least": round(min(outline.values()), 3),
           "iou": {k: round(v, 3) for k, v in iou.items()},
           "iou_mean": round(sum(iou.values()) / 3.0, 3),
           "mirror": mirror, "proportion_diff": round(pdiff, 3),
           "size_ratio": round(b["size_mm"][0] / a["size_mm"][0], 3)}
    out["same"] = verdict(out)
    return out


def verdict(cmp):
    """True when two designs are the same design for a person looking at
    them: the same outline from three sides AND the same proportions."""
    return cmp["outline_least"] >= SAME_OUTLINE and \
        cmp["proportion_diff"] <= SAME_PROPORTION


def table(records):
    """Every pair of `records`: {"pairs": [{"a", "b", ...compare()}],
    "same_pairs": n, "distinct": True when no pair is the same design,
    "least_iou", "most_iou"}."""
    pairs = []
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            row = compare(records[i], records[j])
            row.update(a=records[i].get("label") or str(i),
                       b=records[j].get("label") or str(j))
            pairs.append(row)
    marks = [p["outline_least"] for p in pairs]
    return {"pairs": pairs, "same_pairs": sum(1 for p in pairs if p["same"]),
            "distinct": bool(pairs) and not any(p["same"] for p in pairs),
            "least_outline": min(marks) if marks else None,
            "most_outline": max(marks) if marks else None}


def text(tab):
    """table() as lines a person reads."""
    lines = ["%-22s %-22s  outline: side  top front least  proportions  verdict"
             % ("a", "b")]
    for p in tab["pairs"]:
        lines.append("%-22s %-22s           %.2f %.2f  %.2f  %.2f  %5.0f %%      %s" % (
            p["a"][:22], p["b"][:22], p["outline"]["side"], p["outline"]["top"],
            p["outline"]["front"], p["outline_least"], 100 * p["proportion_diff"],
            "THE SAME DESIGN" if p["same"] else "different"))
    lines.append("%d pair(s), %d the same design: %s" % (
        len(tab["pairs"]), tab["same_pairs"],
        "every run is its own design" if tab["distinct"] else "NOT all different"))
    return "\n".join(lines)


def ascii_art(rec, view="side", cols=48):
    """A record's silhouette as text, to look at in a terminal."""
    img = _mask(rec, view).convert("L").resize((cols, cols // 2))
    px = img.load()
    return "\n".join("".join("#" if px[x, y] > 127 else "." for x in range(img.width))
                     for y in range(img.height))


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    recs = []
    for path in argv:
        with open(path, encoding="utf-8") as fh:
            rec = json.load(fh)
        if not rec.get("label"):
            rec["label"] = path
        recs.append(rec)
    print(text(table(recs)))


if __name__ == "__main__":
    main(sys.argv[1:])
