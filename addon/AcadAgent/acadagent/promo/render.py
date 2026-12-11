"""Assembly video frames: review.py's exact z-buffer rasterizer, with parts
that move, shaded the way a studio photograph of the product would look.

R1783 (Julius, 2026-12-10: "The style of the assembly video is weird. It
does not look real. I suspect this is due to the shading."). What the
frames were until then: the review sheet's drawing style - display colours
multiplied by a light term, a hard white highlight, dark ink outlines
round every part - on a themed stage. What they are now:

  * light is added up in LINEAR values and brought to the screen by a
    tone curve that keeps a part's own colour (tone()), so
    a pink shell is its pink in the light and a darker pink in the shade,
    never a washed-out one;
  * every surface has a material - base colour, roughness, metalness,
    see-through - and answers a key light with a soft shadow, a fill
    light, the sky above, the floor below and the reflection of a lit
    room (a roughness-wide highlight, not a white dot). Printed parts are
    a satin plastic; the Atech board and modules carry the materials of
    their own models (promo_video.collect reads the same GLB files the 3D
    view shows): the white board, black housings, gold pins, clear lids;
  * no outlines. Parts are told apart as in a photograph: by shade, by
    the shadow one throws on the next and by the darkening where two
    surfaces meet;
  * see-through parts are drawn over what is behind them.

No FreeCAD, no Qt: numpy + PIL in the video job's worker processes.
"""
import math

import numpy as np

import review
import stage

SPLIT_PX = 48.0                    # no screen triangle wider than this (review: 64)
SHADOW_RES = 1024
#: A printed part: satin plastic (the studio viewer's own numbers).
PRINTED = {"rough": 0.52, "metal": 0.0}
#: Light, in linear values (see _shade). A white surface square to the key
#: light comes out just under white; one in shade at about a quarter.
KEY_LIGHT = 0.88
FILL_LIGHT = 0.15
SKY_LIGHT = 0.30
GROUND_LIGHT = 0.11
ROOM = 0.9                         # the reflected room's strength
OCCLUSION = 0.7                    # how dark a crease gets (sky and room light)
#: A part within this share of the product's size above the floor darkens
#: it (the contact shadow), by at most CONTACT.
CONTACT_REACH = 0.10
CONTACT = 0.30


def rot(axis, deg):
    """3x3 rotation of `deg` degrees about the unit vector `axis`."""
    a = np.asarray(axis, float)
    a = a / max(np.linalg.norm(a), 1e-12)
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    x, y, z = a
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def to_linear(c):
    """Display (sRGB) values 0..1 -> linear."""
    c = np.clip(np.asarray(c, float), 0, 1)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_display(c):
    """Linear values 0..1 -> display (sRGB)."""
    c = np.clip(np.asarray(c, float), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def tone(rgb):
    """Linear light (n, 3), any range -> linear 0..1. The highlight end of
    Khronos' PBR Neutral curve: below 0.8 a colour passes unchanged (a
    product's own colours stay true), above it the brightest channel
    rolls off toward 1 and the colour toward white - never a hard clip."""
    rgb = np.maximum(np.asarray(rgb, float), 0.0)
    start = 0.8
    peak = rgb.max(axis=-1)
    hot = peak > start
    if hot.any():
        d = 1.0 - start
        new = 1.0 - d * d / (peak[hot] + d - start)
        c = rgb[hot] * (new / peak[hot])[..., None]
        g = 1.0 - 1.0 / (0.15 * (peak[hot] - new) + 1.0)
        rgb = rgb.copy()
        rgb[hot] = c * (1 - g)[..., None] + new[..., None] * g[..., None]
    return np.clip(rgb, 0, 1)


def material(color, rough=None, metal=None, alpha=1.0, emissive=None, linear=False):
    """One material: {"color": linear rgb, "rough", "metal", "alpha" (1 =
    solid), "emissive": linear rgb}. `color` is a display colour unless
    `linear`."""
    c = np.asarray(color, float)[:3]
    return {"color": [float(x) for x in (c if linear else to_linear(c))],
            "rough": float(PRINTED["rough"] if rough is None else rough),
            "metal": float(PRINTED["metal"] if metal is None else metal),
            "alpha": float(alpha),
            "emissive": [float(x) for x in (emissive or (0.0, 0.0, 0.0))][:3]}


class Scene(object):
    """The assembled product: per part its triangles (world, assembled),
    normals and materials. Loaded from the job's scene.npz + parts.json
    (+ materials.json and the npz's "M": a material per triangle; without
    them every part is one printed material of its colour)."""

    def __init__(self, parts, T, N, starts, M=None, materials=None):
        self.parts = parts                      # dicts from parts.json
        n = len(parts)
        self.T = [T[starts[k]:starts[k + 1]].astype(np.float64) for k in range(n)]
        self.N = [N[starts[k]:starts[k + 1]].astype(np.float64) for k in range(n)]
        P = T.reshape(-1, 3)
        self.min = P.min(0).astype(float)
        self.max = P.max(0).astype(float)
        self.centre = (self.min + self.max) / 2
        self.diag = float(np.linalg.norm(self.max - self.min))
        self.radius = max(self.diag / 2, 1.0)
        self.floor = float(self.min[2])
        self.colors = np.array([p.get("color") or review.DEFAULT for p in parts], float)[:, :3]
        if M is None or not materials:
            materials = [material(self.colors[k],
                                  alpha=1.0 - min(0.85, float(p.get("transparency") or 0) / 100.0))
                         for k, p in enumerate(parts)]
            self.M = [np.full(len(self.T[k]), k, np.int32) for k in range(n)]
        else:
            self.M = [np.asarray(M[starts[k]:starts[k + 1]], np.int32) for k in range(n)]
        self.materials = materials
        self.m_color = np.array([m["color"] for m in materials], float)
        self.m_rough = np.array([m.get("rough", PRINTED["rough"]) for m in materials], float)
        self.m_metal = np.array([m.get("metal", 0.0) for m in materials], float)
        self.m_alpha = np.array([m.get("alpha", 1.0) for m in materials], float)
        self.m_emis = np.array([m.get("emissive") or (0, 0, 0) for m in materials], float)

    def pose(self, xf, materials=False):
        """(T, N, O) of every shown part placed by `xf` {k: {"R", "pivot",
        "t", "w", "clip": (point, normal), "hidden"}} (missing k = at home);
        with `materials` also each triangle's material, (T, N, O, M)."""
        Ts, Ns, Os, Ms = [], [], [], []
        for k in range(len(self.parts)):
            x = xf.get(k) or {}
            if x.get("hidden"):
                continue
            T, N, M = self.T[k], self.N[k], self.M[k]
            R = x.get("R")
            if R is not None:
                pv = np.asarray(x.get("pivot", self.centre), float)
                T = (T - pv) @ R.T + pv
                N = N @ R.T
            t = x.get("t")
            if t is not None:
                w = x.get("w")
                # "w": how much of the move each corner takes (a cable
                # that gives along its length); without it the part is rigid
                T = T + (np.asarray(t, float) if w is None
                         else np.asarray(w, float)[..., None] * np.asarray(t, float))
            O = np.full(len(T), k, np.int32)
            clip = x.get("clip")
            if clip is not None and len(T):
                # the material rides through the cut as the object id does
                T, N, M = review.clip_plane(T, N, M, np.ones(len(self.materials), bool),
                                            clip[0], clip[1])
                O = np.full(len(T), k, np.int32)
            if len(T):
                Ts.append(T)
                Ns.append(N)
                Os.append(O)
                Ms.append(M)
        if not Ts:
            z = (np.zeros((0, 3, 3)), np.zeros((0, 3, 3)), np.zeros(0, np.int32))
            return z + (np.zeros(0, np.int32),) if materials else z
        out = (np.concatenate(Ts), np.concatenate(Ns), np.concatenate(Os))
        return out + (np.concatenate(Ms),) if materials else out


# ---------------------------------------------------------------- camera
def camera(scene, az, el, zoom=1.0, target=None, persp=4.2):
    """Perspective camera orbiting the product: az 0 looks at the front
    (from -Y), positive turns toward the product's left (-X); el above
    the floor, degrees (negative: from under it). zoom > 1 is closer."""
    a, e = math.radians(az), math.radians(el)
    v = np.array([-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    ctr = scene.centre if target is None else np.asarray(target, float)
    cam = review.camera(v, (0, 0, 1), ctr, 1.0, False)
    cam["dist"] = persp * scene.radius
    cam["zoom"] = zoom
    return cam


def _px(cam, scene, W, H):
    """px per mm at the target plane, and the image centre."""
    s = (min(W, H) * 0.5) / (scene.radius * 1.12) * cam.get("zoom", 1.0)
    return s, W / 2.0, H / 2.0 + (0.04 - cam.get("shift", 0.0)) * H


def project_px(cam, scene, W, H, P):
    """World points (...,3) -> pixel x, y (and depth, larger = nearer)."""
    s, ox, oy = _px(cam, scene, W, H)
    x, y, d = review.project(cam, np.asarray(P, float))
    return ox + s * x, oy - s * y, d


# ---------------------------------------------------------------- shadow
#: Where a soft shadow is sampled, in units of its width: a ring and the
#: middle (the frame is drawn at twice its size and averaged, which
#: smooths what nine samples leave).
_TAPS = [(0.0, 0.0)] + [(math.cos(a) * r, math.sin(a) * r)
                        for r, n, a0 in ((0.55, 4, 0.4), (1.0, 4, 1.2))
                        for a in [a0 + 2 * math.pi * i / n for i in range(n)]]


class Shadow(object):
    """Key-light depth map over a FIXED box (the assembled product, grown),
    so parts moving in do not change its resolution frame to frame."""

    def __init__(self, scene, T, O, light, res=SHADOW_RES):
        self.cam = review.camera(light, (0, 0, 1) if abs(light[2]) < 0.95 else (0, 1, 0),
                                 scene.centre, 1.0)
        r = scene.radius * 1.9
        self.lo = np.array([-r, -r])
        self.s = (res - 1) / (2 * r)
        self.res = res
        self.bias = scene.diag * 0.006
        self.soft = scene.radius * 0.022 * self.s        # the shadow's edge, texels
        self.near = None
        if not len(T):
            self.zb = np.full((res, res), -np.inf)
            return
        self._contact(scene, T)
        x, y, d = review.project(self.cam, T)
        xy = np.stack([(x - self.lo[0]) * self.s, (y - self.lo[1]) * self.s], -1)
        T2, _N, _O, xy = review._bisect(T, T, O, xy, review.SPLIT_PX)
        _, _, d = review.project(self.cam, T2)
        _, _, self.zb = review.rasterize(xy, d, res, res)

    def _contact(self, scene, T, res=160):
        """How close the product is above each spot of the floor (1: on
        it, 0: more than CONTACT_REACH of its size up, or nothing there),
        blurred: the dark a thing leaves where it stands."""
        import atech_assembly
        reach = CONTACT_REACH * scene.radius
        low = T[T[:, :, 2].min(axis=1) < scene.floor + reach]
        if not len(low):
            return
        half = scene.radius * 1.9
        cell = 2 * half / res
        pts, _a, _n = atech_assembly.samples(low, max_area=cell * cell, cap=60000, inset=0.0)
        if not len(pts):
            return
        w = np.clip(1 - (pts[:, 2] - scene.floor) / reach, 0, 1)
        ix = np.floor((pts[:, 0] - scene.centre[0] + half) / cell).astype(np.int64)
        iy = np.floor((pts[:, 1] - scene.centre[1] + half) / cell).astype(np.int64)
        ok = (ix >= 0) & (ix < res) & (iy >= 0) & (iy < res) & (w > 0)
        g = np.zeros(res * res)
        np.maximum.at(g, iy[ok] * res + ix[ok], w[ok])
        g = g.reshape(res, res)
        r = max(1, int(round(0.03 * scene.radius / cell)))
        g = review._box_blur(review._box_blur(g, r), r)
        self.near = (g, half, cell, res, scene.centre[:2].copy())

    def contact(self, G):
        """0..1 for floor points G (n, 3): how much of the product stands
        close above them."""
        if self.near is None:
            return np.zeros(len(G))
        g, half, cell, res, ctr = self.near
        ix = np.floor((G[:, 0] - ctr[0] + half) / cell).astype(np.int64)
        iy = np.floor((G[:, 1] - ctr[1] + half) / cell).astype(np.int64)
        ok = (ix >= 0) & (ix < res) & (iy >= 0) & (iy < res)
        out = np.zeros(len(G))
        out[ok] = g[iy[ok], ix[ok]]
        return out

    def lit(self, P, spread=1.0):
        """Fraction lit (0..1) of world points P (..., 3): the mean of nine
        samples over a disc `spread` times the shadow's soft edge wide."""
        x, y, d = review.project(self.cam, P)
        ix = (x - self.lo[0]) * self.s
        iy = (y - self.lo[1]) * self.s
        w = max(self.soft * spread, 1.2)
        acc = np.zeros(d.shape)
        for dx, dy in _TAPS:
            fx, fy = ix + dx * w, iy + dy * w
            jx = np.clip(np.round(fx).astype(int), 0, self.res - 1)
            jy = np.clip(np.round(fy).astype(int), 0, self.res - 1)
            inside = (fx >= 0) & (fx < self.res) & (fy >= 0) & (fy < self.res)
            acc += ~((self.zb[jy, jx] > d + self.bias) & inside)
        return acc / len(_TAPS)


# ---------------------------------------------------------------- frame
def render(scene, xf, cam, env, W, H, ss=2, t=0.0, glow=None, shadow=None, ghost=None):
    """One frame: display RGB (H, W, 3) in 0..1.

    xf: part poses (Scene.pose). glow: {k: (r, g, b)} light a part gives
    off (linear). shadow: a Shadow (None: built here from this pose). t:
    seconds (kept for callers; the stage does not move). The lamps stand
    where stage.lights puts them for this camera. ghost: {k: 0..1} parts
    drawn see-through by that much (1: as they are), whatever they are
    made of - a part that stands in front of what a step is about
    (R1789, atech_steps.views)."""
    Ws, Hs = W * ss, H * ss
    T, N, O, M = scene.pose(xf, materials=True)
    key, fill = stage.lights(cam)
    if shadow is None:
        shadow = Shadow(scene, T, O, key)
    s, ox, oy = _px(cam, scene, Ws, Hs)
    # the stage is smooth: drawn at the output size, only the product is
    # drawn at twice it (MEASURED: half the frame's time otherwise)
    img = stage.backdrop(env, scene, cam, W, H, s / ss, ox / ss, oy / ss, shadow, t)
    if ss > 1:
        img = img.repeat(ss, 0).repeat(ss, 1)
    if len(T):
        # perspective: drop what is at or behind the eye
        _, _, d0 = review.project(cam, T)
        keep = (d0 < cam["dist"] * 0.8).all(1)
        T, N, O, M = T[keep], N[keep], O[keep], M[keep]
    if len(T):
        thin = None
        if ghost:
            thin = np.ones(len(scene.parts))
            for k, a in ghost.items():
                if 0 <= int(k) < len(thin):
                    thin[int(k)] = float(a)
        clear = scene.m_alpha[M] < 0.999
        if thin is not None:
            clear = clear | (thin[O] < 0.999)
        behind = None
        for layer in (~clear, clear):
            if layer.any():
                zb = _draw(scene, env, cam, img, T[layer], N[layer], O[layer], M[layer],
                           (key, fill), shadow, glow, Ws, Hs, s, ox, oy,
                           behind=behind, see_through=layer is clear, thin=thin)
                behind = zb if layer is not clear else behind
    v = env.get("vignette", 0.0)
    if v:
        yy = np.linspace(-1, 1, Hs)[:, None]
        xx = np.linspace(-1, 1, Ws)[None]
        r = np.sqrt(xx ** 2 * 0.8 + yy ** 2)
        img = img * (1 - v * np.clip(r - 0.6, 0, 1) ** 1.6)[..., None]
    img = np.clip(img, 0, 1)
    return img.reshape(H, ss, W, ss, 3).mean((1, 3))


def _draw(scene, env, cam, img, T, N, O, M, lamps, shadow, glow, Ws, Hs, s, ox, oy,
          behind=None, see_through=False, thin=None):
    """Rasterize and shade one layer into img (display values). Returns
    the layer's depth image (-inf where empty). The see-through layer is
    drawn only where it is in front of `behind` (the solid layer's depth)
    and blended over what is there. thin: per part how much of it shows
    (render()'s ghost), or None."""
    x, y, _ = review.project(cam, T)
    xy = np.stack([ox + s * x, oy - s * y], -1)
    # one id carries the object and the material through the split
    nm = len(scene.materials)
    T2, N2, C2, xy = review._bisect(T, N, O.astype(np.int64) * nm + M, xy, SPLIT_PX)
    _, _, d = review.project(cam, T2)
    tid, bc, zb = review.rasterize(xy, d, Ws, Hs)
    fg = tid >= 0
    depth = np.where(fg, zb, -np.inf)
    if see_through and behind is not None:
        fg &= ~(behind >= zb)
    if not fg.any():
        return depth
    t = tid[fg]
    w = bc[fg]
    P = np.einsum("nk,nkj->nj", w, T2[t])
    n = np.einsum("nk,nkj->nj", w, N2[t])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    eye = cam["ctr"] + cam["v"] * cam["dist"]
    vd = eye - P
    vd /= np.maximum(np.linalg.norm(vd, axis=1), 1e-9)[:, None]
    flip = np.einsum("ij,ij->i", n, vd) < 0
    n[flip] *= -1
    obj, m = C2[t] // nm, C2[t] % nm
    # crease darkening from the depth image, as review.render_view
    zf = np.where(tid >= 0, zb, np.nanmin(zb[tid >= 0]))
    r = max(2, int(0.012 * max(Ws, Hs)))
    ao = np.clip((review._box_blur(zf, r) - zf) / (0.035 * max(scene.diag, 1e-6)), 0, 1)[fg]
    lit = shadow.lit(P + n * scene.diag * 0.002)
    body, shine = _shade(scene, env, n, vd, m, lamps, lit, ao)
    if glow:
        for k, c in glow.items():
            sel = obj == k
            if sel.any():
                body[sel] += np.asarray(c, float)
    if see_through:
        a = scene.m_alpha[m]
        if thin is not None:
            a = np.minimum(a, thin[obj])
        a = a[:, None]
        img[fg] = img[fg] * (1 - a) + to_display(tone(body)) * a + to_display(tone(shine)) * (1 - a)
    else:
        img[fg] = to_display(tone(body + shine))
    return depth


def room(r, rough):
    """Light arriving from direction r (n, 3) in the room the product
    stands in, blurred by `rough` (n,): a pale ceiling with a large soft
    lamp above, a window on each side, a dark floor. Linear, grey."""
    up = r[:, 2]
    w = 0.18 + 0.9 * rough
    base = 0.10 + 0.42 * np.clip(up * 0.5 + 0.5, 0, 1) ** 1.5
    out = base + 1.9 * np.exp(-((1 - up) / (0.35 + w)) ** 2) * (1 - 0.55 * rough)
    for d, power in (((-0.62, -0.55, 0.56), 1.5), ((0.78, 0.25, 0.57), 1.0),
                     ((0.1, 0.9, 0.42), 0.6)):
        d = np.asarray(d) / np.linalg.norm(d)
        c = np.clip(r @ d, -1, 1)
        out = out + power * np.exp(-((1 - c) / (0.10 + 0.8 * w * w + 0.25 * w)) ** 2) \
            * (1 - 0.6 * rough)
    return out


def _shade(scene, env, n, vd, m, lamps, lit, ao):
    """Linear light leaving each surface point toward the eye: (what the
    surface scatters of its own colour, what it mirrors)."""
    base = scene.m_color[m]
    rough = np.clip(scene.m_rough[m], 0.06, 1.0)
    metal = np.clip(scene.m_metal[m], 0.0, 1.0)
    alb = base * (1 - metal)[:, None]
    f0 = 0.04 * (1 - metal)[:, None] + base * metal[:, None]
    ndv = np.clip(np.einsum("ij,ij->i", n, vd), 1e-4, 1)
    key, fill = lamps
    ndl = np.clip(n @ key, 0, 1)
    kc = np.asarray(env.get("key_color", (1, 1, 1)), float)
    fc = np.asarray(env.get("fill_color", (0.80, 0.87, 1.0)), float)
    sky = np.asarray(env.get("sky_light", (1.0, 1.0, 1.0)), float) * SKY_LIGHT
    gnd = np.asarray(env.get("ground_light", (1.0, 1.0, 1.0)), float) * GROUND_LIGHT
    hemi = (0.5 + 0.5 * n[:, 2])[:, None]
    occ = (1 - OCCLUSION * ao)[:, None]
    diffuse = (KEY_LIGHT * ndl * lit)[:, None] * kc \
        + (FILL_LIGHT * np.clip(n @ fill, 0, 1))[:, None] * fc \
        + (gnd + (sky - gnd) * hemi) * occ
    # the key light's own highlight (GGX), as wide as the surface is rough
    h = key[None] + vd
    h /= np.maximum(np.linalg.norm(h, axis=1), 1e-9)[:, None]
    ndh = np.clip(np.einsum("ij,ij->i", n, h), 0, 1)
    vdh = np.clip(np.einsum("ij,ij->i", vd, h), 0, 1)
    a = rough * rough
    a2 = a * a
    D = a2 / (math.pi * (ndh * ndh * (a2 - 1) + 1) ** 2)
    V = 0.5 / (ndl * (ndv * (1 - a) + a) + ndv * (ndl * (1 - a) + a) + 1e-5)
    F = f0 + (1 - f0) * ((1 - vdh) ** 5)[:, None]
    spec = (D * V * ndl * lit * KEY_LIGHT * math.pi)[:, None] * F * kc
    # the room, mirrored
    refl = 2 * ndv[:, None] * n - vd
    # how much of it a surface this rough mirrors at this angle (Karis'
    # fit of the split-sum integral): a satin plastic a few percent, more
    # at a glancing angle, never the mirror a smooth one would be
    rx = 1.0 - rough
    ry = 0.0425 - 0.0275 * rough
    a4 = np.minimum(rx * rx, np.exp2(-9.28 * ndv)) * rx + ry
    scale = (-1.04 * a4 + 1.04 - 0.572 * rough)[:, None]
    bias = (1.04 * a4 - 0.04 + 0.022 * rough)[:, None]
    spec = spec + np.clip(f0 * scale + bias, 0, 1) * (room(refl, rough) * ROOM)[:, None] * occ
    return alb * diffuse + scene.m_emis[m], spec
