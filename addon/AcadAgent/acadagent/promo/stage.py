"""The stage of the assembly video: the floor of the studio editor.

R1783 (Julius, 2026-12-10: "the floor should look like the floor in the
studio editor, appropriately sized for the product at hand"). Until then
the video chose one of nine themed worlds (marble, neon grid, a sunset);
none of them is where the product is made. Now there is one stage, the
one atech.dev's editor shows a board on (its viewer.js, `_sizeGrid`):

  * no floor surface of its own: the page shows through. Here that is
    the 3D view's own ground, light or dark as the app is;
  * a round mat of dots, one every `cell` mm, each a flat disc lying on
    the floor that shrinks and fades with its distance from the middle
    and is gone before the rim, so the mat has no edge;
  * the product's shadow on it, and nothing else.

grid() is the mat's size for a product - the editor's own rule (the dots
10 mm apart up to a product about 130 mm across, then spread in
proportion; at least 40 cells wide) - and the 3D view's floor
(acadagent/floor.py) is drawn from the same numbers.

No FreeCAD, no Qt.
"""
import numpy as np

#: The mat, as viewer.js draws it: dot colour and strength, a dot's radius
#: in the middle (in mm on a 10 mm grid), how fast the dots fade, and the
#: shadow's strength.
DOT_COLOR = (0x6b / 255.0, 0x72 / 255.0, 0x80 / 255.0)
DOT_OPACITY = 0.6
DOT_RADIUS = 0.9
DOT_FADE = 2.2
CELL_MM = 10.0
MIN_CELLS = 40
SHADOW = 0.28

#: The ground behind the product: the 3D view's own (style.py view_top /
#: view_bot), with the words that read on it.
THEMES = {
    "light": {"top": (0.984, 0.984, 0.984), "bot": (0.894, 0.898, 0.910),
              "text": (0.09, 0.09, 0.10), "panel": (1.0, 1.0, 1.0)},
    "dark": {"top": (0.110, 0.110, 0.118), "bot": (0.043, 0.043, 0.047),
             "text": (0.96, 0.96, 0.96), "panel": (0.10, 0.10, 0.11)},
}
#: Kept for callers that list the stages by name: there is one.
ENVIRONMENTS = {"studio": "the studio editor's floor: a mat of dots, the product's shadow"}

#: Where the lights stand, seen from the camera: the key light KEY_SIDE
#: degrees to its right and KEY_UP above the floor, the fill light on the
#: other side. The editor's own arrangement (viewer.js: the key at
#: (90, 150, 90) for a camera at (-95, 82, 110)) - a light off to one side
#: is what shows a shape; one behind the camera flattens it.
KEY_SIDE, KEY_UP = 78.0, 48.0
FILL_SIDE, FILL_UP = -105.0, 22.0

_BASE = {
    "key_color": (1.0, 0.99, 0.97), "fill_color": (0.80, 0.87, 1.0),
    "sky_light": (0.95, 0.98, 1.04), "ground_light": (1.0, 0.98, 0.95),
    "accent": (0.16, 0.74, 0.62), "vignette": 0.0, "shadow": SHADOW,
}


def _toward(az, el):
    a, e = np.radians(az), np.radians(el)
    return np.array([-np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])


def lights(cam):
    """(toward the key light, toward the fill light), unit vectors, for a
    camera: they keep their place beside it as it walks round the product
    - the picture a product gives on a turntable under fixed lamps, so
    every step is lit from the side whichever side it is watched from.
    Seen from under the floor the lamps are under it too (the product
    turned over in the hand)."""
    v = np.asarray(cam["v"], float)
    az = np.degrees(np.arctan2(-v[0], -v[1]))
    below = -1.0 if v[2] < -0.05 else 1.0
    return (_toward(az - KEY_SIDE, KEY_UP * below), _toward(az - FILL_SIDE, FILL_UP * below))


def environment(name=None, accent=None, theme=None):
    """The stage: the lights, the ground's two colours, the text colours.
    `theme`: "light" / "dark", or a dict with any of "top", "bot", "text",
    "panel" (display rgb 0..1) - the app's own colours. `name` is ignored
    (there is one stage); `accent` (r, g, b) replaces the stage's own."""
    env = dict(_BASE)
    th = dict(THEMES["light"])
    if isinstance(theme, dict):
        th.update({k: tuple(float(x) for x in v)[:3] for k, v in theme.items()
                   if k in th and v is not None})
    elif theme in THEMES:
        th = dict(THEMES[theme])
    env.update(th)
    env["name"] = "studio"
    env["dark"] = sum(th["bot"]) < 1.2
    if accent is not None:
        env["accent"] = tuple(float(c) for c in accent)[:3]
    return env


def render_contact():
    import render
    return render.CONTACT


def grid(size_mm, reach_mm=0.0):
    """The mat for a product `size_mm` (x, y, z) large: {"cell": mm
    between dots, "half": the mat's radius in mm, "dot": a middle dot's
    radius in mm}. viewer.js: the grid is scaled by max(1, 3 * the
    largest size / 400) and is never under 40 cells across."""
    big = max([float(v) for v in size_mm] + [1.0])
    k = max(1.0, big * 3.0 / 400.0)
    cell = CELL_MM * k
    cells = max(MIN_CELLS, 2 * int(np.ceil(reach_mm / cell + 2)))
    return {"cell": cell, "half": cells / 2.0 * cell, "dot": DOT_RADIUS * k}


def dots(gx, gy, g, footprint):
    """How much of the dot colour lies over the floor at (gx, gy) mm from
    the mat's middle (arrays), 0..1; `footprint`: the width of a pixel on
    the floor there, mm (the dots' edges are that soft)."""
    cell, half, dot = g["cell"], g["half"], g["dot"]
    u, v = gx / cell, gy / cell
    cu, cv = np.round(u), np.round(v)
    d = np.hypot(u - cu, v - cv) * cell
    t = np.hypot(cu, cv) * cell / half               # the dot's own place: 0 middle, 1 rim
    fade = np.clip(1 - t, 0, 1) ** DOT_FADE
    r = dot * (1 - 0.5 * np.clip(t, 0, 1))
    fp = np.maximum(footprint, 1e-6)
    cover = np.clip((r - d) / fp + 0.5, 0, 1)
    # a dot smaller than a pixel still darkens it by its share
    cover = cover * np.minimum(1.0, (2 * r / fp))
    return np.where(fade > 0.02, cover * fade * DOT_OPACITY, 0.0)


def backdrop(env, scene, cam, Ws, Hs, s, ox, oy, shadow, t=0.0):
    """The ground, the mat and the product's shadow for one frame,
    display rgb (Hs, Ws, 3)."""
    gy = np.linspace(0, 1, Hs)[:, None, None]
    top, bot = np.asarray(env["top"], float), np.asarray(env["bot"], float)
    img = np.empty((Hs, Ws, 3))
    img[:] = top * (1 - gy) + bot * gy
    # pixel rays through the target plane -> the floor z = scene.floor
    yy, xx = np.mgrid[0:Hs, 0:Ws]
    px = (xx + 0.5 - ox) / s
    py = (oy - yy - 0.5) / s
    eye = cam["ctr"] + cam["v"] * cam["dist"]
    Pp = cam["ctr"] + px[..., None] * cam["r"] + py[..., None] * cam["u"]
    D = Pp - eye
    dz = D[..., 2]
    tt = (scene.floor - eye[2]) / np.where(np.abs(dz) < 1e-9, -1e-9, dz)
    hit = (tt > 0) & (dz < 0)                 # from under the floor: no floor
    if not hit.any():
        return img
    G = eye + D[hit] * tt[hit][:, None]
    g = grid(scene.max - scene.min)
    rel = G[:, :2] - scene.centre[:2]
    # a pixel's width on the floor: its width at the target plane, farther
    # away in proportion, stretched where the floor is seen at a slant
    dist = np.linalg.norm(G - eye, axis=1)
    slant = np.clip(np.abs(D[hit][:, 2]) / np.maximum(np.linalg.norm(D[hit], axis=1), 1e-9),
                    0.08, 1.0)
    fp = dist / (cam["dist"] * s) / slant
    col = img[hit]
    if shadow is not None:
        rad = np.linalg.norm(rel, axis=1)
        dark = (1 - shadow.lit(G, spread=1.0)) * env.get("shadow", SHADOW)
        dark = dark * np.clip(1.2 - rad / g["half"], 0, 1)
        # ... and the dark right under it, where it stands
        dark = 1 - (1 - dark) * (1 - render_contact() * shadow.contact(G))
        col = col * (1 - dark)[:, None]
    a = dots(rel[:, 0], rel[:, 1], g, fp)[:, None]
    col = col * (1 - a) + np.asarray(DOT_COLOR) * a
    img[hit] = col
    return img
