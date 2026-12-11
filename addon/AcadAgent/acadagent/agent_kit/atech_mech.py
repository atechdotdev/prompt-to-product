"""atech_mech - strength by hand, before anybody trusts the geometry (R1290).

The closed-form checks of Gustav's partsmith (mech_calcs.py, materials.py,
2026-08-30), carried over as they are for the cases a printed product has: a
cantilever (a clip arm, a bracket), a simply supported strip (a lid, a
shelf), a snap hook's strain, a pin in double shear, a pin bearing on a
printed hole, a bolt as a stub axle, and a press fit's interference. "The
kind a mechanical engineer does on a napkin": first-order numbers, not FEA.

    import atech_mech as mech
    r = mech.cantilever("clip arm", F=5, L=12, b=6, h=1.6, material="PLA")
    print(r)        # stress_MPa, deflection_mm, allowable, sf, ok

Every function returns a dict with the load, the governing stress or strain,
the allowable, the safety factor `sf`, the one asked for (`sf_required`)
and `ok`. Units: N, mm, MPa.

THE MATERIAL NUMBERS ARE NOT MEASURED. E, the strength and the elongation
are typical data-sheet values for FDM parts at 0.2 mm layers; the Z
knock-down, the yield fraction and the snap strain are design assumptions
(partsmith's, except the snap strain of PLA and PETG, which is the kit's
own: atech_fit "snap_strain", what cad.snap_fit_cantilever designs to -
partsmith has 0.02 and 0.04). None is verified on a printer. They tell a
part that is ten times too weak from one that is plausible; they do not
prove a part. A load across the layers (direction="z") gets the Z
knock-down, the usual place a print breaks.

R1510, a vehicle: how fast it drives, the slope it tips over on, and the
hill it climbs (MEASURE while the motor's torque is not published).

    v = mech.vehicle(wheel_d_mm=60, mass_g=400, cg=(0, 0, 30),
                     support=[(-30, -50), (30, -50), (30, 50), (-30, 50)])
    print(mech.vehicle_line(v))       # the agent's NOTE line
    print(mech.vehicle_sentence(v))   # plain sentences for the pack

vehicle_from() finds the same from a built product (check.py passes the
shapes, the motors' shafts and the wheels on them).

selftest() checks each formula against a textbook case, so a later change
cannot quietly break one. Plain Python, no FreeCAD.
"""
import math

#:   E            tensile modulus, MPa
#:   uts_xy       ultimate tensile strength in the layer plane, MPa
#:   z_knockdown  multiply strengths for loads across layers (Z direction);
#:                a design assumption
#:   yield_frac   design "yield" as a fraction of UTS; a design assumption
#:   snap_strain  most strain a snap or flexure is designed for; a design
#:                assumption (PLA and PETG: the same as atech_fit's)
#:   tg_c         glass transition, deg C (a part in a car or at a lamp)
ALLOWABLES = {
    "PLA":  {"E": 2400.0, "uts_xy": 55.0, "z_knockdown": 0.60, "yield_frac": 0.80,
             "elong_pct": 3.0, "snap_strain": 0.015, "tg_c": 60,
             "source": "Prusament PLA data sheet (typical), read 2026-08-30; unverified"},
    "PETG": {"E": 1500.0, "uts_xy": 47.0, "z_knockdown": 0.70, "yield_frac": 0.80,
             "elong_pct": 8.0, "snap_strain": 0.03, "tg_c": 80,
             "source": "Prusament PETG data sheet (typical), read 2026-08-30; unverified"},
    "ASA":  {"E": 1700.0, "uts_xy": 40.0, "z_knockdown": 0.70, "yield_frac": 0.80,
             "elong_pct": 6.0, "snap_strain": 0.03, "tg_c": 100,
             "source": "Prusament ASA data sheet (typical); unverified"},
    "TPU":  {"E": 60.0, "uts_xy": 30.0, "z_knockdown": 0.80, "yield_frac": 0.50,
             "elong_pct": 400.0, "snap_strain": 0.20, "tg_c": -20,
             "source": "generic 95A TPU data sheet; unverified"},
}

#: bought parts used as structure
BOUGHT = {
    "steel_bolt_4.8": {"E": 200000.0, "yield": 320.0, "uts": 400.0,
                       "source": "ISO 898-1 class 4.8"},
    "pla_filament_pin_1.75": {"E": 2400.0, "uts": 55.0, "shear": 33.0,
                              "note": "extruded filament, no layers"},
}

SAFETY_FACTORS = {
    "static": 2.0,   # sustained loads (its own weight, a preload)
    "impact": 3.0,   # repeated knocks (a wheel on a kerb, a button pressed hard)
    "drop": 1.5,     # the one fall it must survive: it may yield, not break
}

#: ISO metric coarse thread, minor diameter (mm): where a bolt bends
MINOR_D = {"M2": 1.567, "M2.5": 2.013, "M3": 2.459, "M4": 3.242, "M5": 4.134}


def _mat(name):
    try:
        return ALLOWABLES[str(name).upper()]
    except KeyError:
        raise ValueError("atech_mech: no data for %r (have: %s)"
                         % (name, ", ".join(sorted(ALLOWABLES))))


def allowable_stress(name, direction="xy", mode="tension"):
    """Design allowable in MPa: UTS x yield_frac, x the Z knock-down for a
    load across the layers (direction="z"), x 0.6 in shear."""
    a = _mat(name)
    s = a["uts_xy"] * a["yield_frac"]
    if str(direction).lower() == "z":
        s *= a["z_knockdown"]
    if mode == "shear":
        s *= 0.6
    return s


def _result(name, load, value, unit, allowable, sf_required, **extra):
    sf = (allowable / value) if value > 0 else float("inf")
    out = {"case": name, "load_N": round(load, 3), unit: round(value, 4),
           "allowable": round(allowable, 3), "sf": round(sf, 2),
           "sf_required": sf_required, "ok": sf >= sf_required}
    out.update(extra)
    return out


def cantilever(name, F, L, b, h, material="PLA", direction="xy",
               sf_required=SAFETY_FACTORS["static"]):
    """A beam b wide and h deep (in the bending direction) fixed at one end,
    load F at its tip L away: stress F L / (b h^2 / 6), tip deflection
    F L^3 / (3 E I)."""
    E = _mat(material)["E"]
    I = b * h ** 3 / 12.0
    Z = b * h ** 2 / 6.0
    sigma = F * L / Z
    delta = F * L ** 3 / (3 * E * I)
    return _result(name, F, sigma, "stress_MPa", allowable_stress(material, direction),
                   sf_required, deflection_mm=round(delta, 3), L_mm=L, section_mm=[b, h],
                   direction=direction)


def ss_beam(name, F, L, b, h, material="PLA", direction="xy", uniform=True,
            stress_factor=1.0, sf_required=SAFETY_FACTORS["static"]):
    """A strip b x h resting on both ends over span L: M = F L / 8 for a
    load F spread along it, F L / 4 at its middle. stress_factor carries a
    concentration (a window's corner)."""
    E = _mat(material)["E"]
    I = b * h ** 3 / 12.0
    Z = b * h ** 2 / 6.0
    M = F * L / (8.0 if uniform else 4.0)
    sigma = stress_factor * M / Z
    delta = (5.0 * F * L ** 3 / (384 * E * I)) if uniform else (F * L ** 3 / (48 * E * I))
    return _result(name, F, sigma, "stress_MPa", allowable_stress(material, direction),
                   sf_required, deflection_mm=round(delta, 3), L_mm=L, section_mm=[b, h],
                   stress_factor=stress_factor, direction=direction)


def snap_strain(name, deflection, L, t, material="PLA"):
    """A snap hook or flexure of thickness t and length L bent `deflection`
    at its tip: strain 1.5 x deflection x t / L^2 (the formula
    cad.snap_fit_cantilever uses)."""
    eps = 1.5 * deflection * t / L ** 2
    allow = _mat(material)["snap_strain"]
    return _result(name, 0.0, eps, "strain", allow, 1.0, deflection_mm=deflection, L_mm=L,
                   t_mm=t)


def pin_double_shear(name, F, d, pin="pla_filament_pin_1.75",
                     sf_required=SAFETY_FACTORS["impact"]):
    """A pin of diameter d held on both sides of the part that loads it."""
    tau = F / (2 * math.pi * d ** 2 / 4.0)
    p = BOUGHT[pin]
    allow = p.get("shear", 0.6 * p.get("yield", p.get("uts", 0)))
    return _result(name, F, tau, "stress_MPa", allow, sf_required, d_mm=d, pin=pin)


def bearing(name, F, d, t, material="PLA", direction="xy",
            sf_required=SAFETY_FACTORS["impact"]):
    """A pin of diameter d pressing on a printed hole in a wall t thick:
    F / (d t), allowable about 1.5 x tension."""
    sigma = F / (d * t)
    return _result(name, F, sigma, "stress_MPa", 1.5 * allowable_stress(material, direction),
                   sf_required, d_mm=d, t_mm=t, direction=direction)


def bolt_cantilever(name, F, L, size="M3", grade="steel_bolt_4.8", threaded=True,
                    sf_required=SAFETY_FACTORS["impact"]):
    """A bolt as a stub axle, load F at L from where it is held: it bends
    at its thread's minor diameter (threaded=True)."""
    d = MINOR_D[size] if threaded else float(size[1:])
    Z = math.pi * d ** 3 / 32.0
    sigma = F * L / Z
    return _result(name, F, sigma, "stress_MPa", BOUGHT[grade]["yield"], sf_required,
                   L_mm=L, d_mm=d, threaded=threaded)


def press_fit(name, d_shaft, d_bore, material="PLA"):
    """A shaft pressed into a printed hole, AS PRINTED sizes: a screen, not
    a prediction. The interference strain against the material's yield
    strain: over about 5 % the hub may split; between yield and 5 % the
    fit holds by local yielding and relaxes with time."""
    a = _mat(material)
    delta = d_shaft - d_bore
    eps = delta / d_shaft
    eps_y = a["uts_xy"] * a["yield_frac"] / a["E"]
    verdict = ("clearance - nothing holds it" if delta <= 0 else
               "light elastic fit" if eps < eps_y else
               "holds by local yielding (normal for a printed press fit)" if eps <= 0.05 else
               "the hub may split: interference strain over 5 %")
    return {"case": name, "interference_mm": round(delta, 3), "strain": round(eps, 4),
            "yield_strain": round(eps_y, 4), "allowable": 0.05,
            "sf": round(0.05 / eps, 2) if eps > 0 else float("inf"), "sf_required": 1.0,
            "ok": 0 < eps <= 0.05, "verdict": verdict}


# ------------------------------------------------------------ R1510 vehicle
#: driving motors: rpm at the shaft, torque (None: not published), source
MOTORS = {"atech_dc": {"rpm": 30.0, "torque_Nmm": None,
                       "source": "Atech DC motor module data: up to about 30 rpm"}}
TIP_WARN_DEG = 15.0          # below this the line adds "it may tip on a ramp"
MODULE_DENSITY_G_CM3 = 1.0   # ASSUMED: a hardware module weighs its solid volume at this
GRIP_MU = 0.5                # ASSUMED grip of a wheel on a table, when none is given
SIDE_DOT = 0.7               # a hull edge whose outward normal is this much along the axle: a side
GRAVITY = 9.81
WHEEL_TOUCH_MM = 0.5         # a printed part this close to a wheel part joins its wheel
WHEEL_AXIS_MM = 2.0          # ... when its middle lies this close to the shaft's axis
WHEEL_GROUND_MM = 2.0        # a wheel this close to the product's lowest point stands on the ground
CONTACT_MM = 1.0             # contact points: surface points this close to the lowest point


def _hull(points):
    """2D convex hull, counter-clockwise, no repeated or collinear points."""
    pts = sorted(set((round(float(x), 6), round(float(y), 6)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 1e-9:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 1e-9:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _rnd(x, n):
    return None if x is None else round(float(x), n)


def vehicle(wheel_d_mm, mass_g, cg, support, ground_z=0.0, motor="atech_dc",
            rpm=None, torque_Nmm=None, n_driven=1, mu=None, axis=(1, 0, 0)):
    """How a product on driven wheels drives and stands.

    wheel_d_mm  the driven wheels' diameter; mass_g its mass; cg (x, y, z)
    its centre of mass (mm); support the (x, y) points it stands on (any
    order, at least 3); axis the wheels' axle direction (sides are the
    hull edges facing along it). rpm / torque_Nmm default to MOTORS[motor].

    Speed rpm / 60 x pi x d. Tip angle over each edge of the support's
    convex hull: atan(distance from the centre of mass, seen from above,
    to the edge / its height); the smallest over the sides and over the
    rest (forward and back). A centre of mass outside the hull: tip 0,
    FAIL ("it falls over standing still"). Climb only with a known torque:
    min(asin(F / m g), atan(mu)), F = n_driven x torque / wheel radius;
    else "climb": "MEASURE"."""
    m = MOTORS.get(motor) or {}
    if rpm is None:
        rpm, rpm_source = float(m.get("rpm") or 0.0), m.get("source") or "no source"
    else:
        rpm, rpm_source = float(rpm), "the rpm given"
    if torque_Nmm is None:
        torque_Nmm = m.get("torque_Nmm")
    d = float(wheel_d_mm)
    speed = rpm / 60.0 * math.pi * d / 1000.0
    gx, gy, gz = (float(c) for c in cg)
    h = max(gz - float(ground_z), 1e-6)
    ax, ay = float(axis[0]), float(axis[1])
    an = math.hypot(ax, ay) or 1.0
    ax, ay = ax / an, ay / an
    hull = _hull(support)
    side, fwd, inside = [], [], len(hull) >= 3
    for i in range(len(hull) if inside else 0):
        (x0, y0), (x1, y1) = hull[i], hull[(i + 1) % len(hull)]
        ln = math.hypot(x1 - x0, y1 - y0)
        if ln <= 0:
            continue
        dist = ((x1 - x0) * (gy - y0) - (y1 - y0) * (gx - x0)) / ln   # > 0 inside (CCW)
        if dist < 0:
            inside = False
        nx, ny = (y1 - y0) / ln, -(x1 - x0) / ln                     # outward normal
        ang = math.degrees(math.atan2(max(dist, 0.0), h))
        (side if abs(nx * ax + ny * ay) > SIDE_DOT else fwd).append(ang)
    tip_side = min(side) if side else None
    tip_fwd = min(fwd) if fwd else None
    if not inside:
        tip_side = tip_fwd = 0.0
    climb_deg, climb = None, "MEASURE"
    if torque_Nmm is not None and mass_g and d > 0:
        mu = GRIP_MU if mu is None else float(mu)
        F = n_driven * float(torque_Nmm) / (d / 2.0)
        W = float(mass_g) / 1000.0 * GRAVITY
        climb_deg = min(math.degrees(math.asin(min(1.0, F / W))), math.degrees(math.atan(mu)))
        climb = "computed"
    if not inside:
        verdict, ok = "FAIL", False
        why = ("it falls over standing still: its centre of mass is not over what it "
               "stands on" if len(hull) >= 3 else
               "it falls over standing still: it stands on one line (two wheels and "
               "nothing else), so it falls unless it balances itself")
    else:
        verdict, ok = "PASS", True
        low = min(a for a in (tip_side, tip_fwd) if a is not None)
        why = ("it stands on its wheels; it may tip on a ramp" if low < TIP_WARN_DEG
               else "it stands on its wheels")
    return {"case": "vehicle", "speed_m_s": _rnd(speed, 4), "speed_km_h": _rnd(speed * 3.6, 3),
            "rpm": _rnd(rpm, 2), "rpm_source": rpm_source, "wheel_d_mm": _rnd(d, 2),
            "tip_side_deg": _rnd(tip_side, 1), "tip_forward_deg": _rnd(tip_fwd, 1),
            "cg_height_mm": _rnd(h, 1), "mass_g": _rnd(mass_g, 1),
            "climb_deg": _rnd(climb_deg, 1), "climb": climb,
            "torque_Nmm": torque_Nmm, "mu": mu if climb == "computed" else None,
            "n_driven": int(n_driven), "verdict": verdict, "why": why, "ok": ok}


def _num(x, small="%.2f"):
    """A short number: 0.09 (small: under 1), 2.5, 41."""
    x = float(x)
    if abs(x) >= 10:
        return "%.0f" % x
    return (small % x) if abs(x) < 1 else ("%.1f" % x)


def _tips(v, side_word, fwd_word):
    parts = []
    if v.get("tip_side_deg") is not None:
        parts.append(side_word % ("%.0f" % v["tip_side_deg"]))
    if v.get("tip_forward_deg") is not None:
        parts.append(fwd_word % ("%.0f" % v["tip_forward_deg"]))
    return " and ".join(parts)


def vehicle_line(v):
    """The agent's ./check text (after "NOTE "): speed, tip angles, climb."""
    drive = ("drives at about %s m/s (%s km/h) on %.0f mm wheels at %s rpm (%s)"
             % (_num(v["speed_m_s"]), _num(v["speed_km_h"], "%.1f"), v["wheel_d_mm"],
                "%g" % v["rpm"], v.get("rpm_source") or "no source"))
    mass = ("centre of mass %.0f mm up, about %.0f g; modules counted as solid blocks"
            % (v["cg_height_mm"], v.get("mass_g") or 0.0))
    if v.get("climb") == "computed":
        climb = ("Climbs about %.0f degrees (%d driven wheel%s, torque %g N mm, grip %g)"
                 % (v["climb_deg"], v.get("n_driven") or 1,
                    "" if (v.get("n_driven") or 1) == 1 else "s", v["torque_Nmm"], v["mu"]))
    else:
        climb = ("Climb and push: MEASURE (the motor's torque is not published; hang a "
                 "weight on a wheel and see where it stops)")
    if not v.get("ok"):
        return ("VEHICLE: FAIL: %s (%s). It %s. %s."
                % (v.get("why"), mass, drive, climb))
    tips = _tips(v, "%s degrees to the side", "%s degrees forward")
    ramp = (" It may tip on a ramp (under %.0f degrees)." % TIP_WARN_DEG
            if "ramp" in (v.get("why") or "") else "")
    return ("VEHICLE: %s. Tips over at %s (%s).%s %s."
            % (drive, tips, mass, ramp, climb))


def vehicle_sentence(v):
    """Plain sentences for the pack paper: no units of force, no jargon."""
    out = []
    if not v.get("ok"):
        out.append("It falls over standing still: its weight is not over its wheels.")
    out.append("It drives at about %s km/h on %.0f mm wheels."
               % (_num(v["speed_km_h"], "%.1f"), v["wheel_d_mm"]))
    if v.get("ok"):
        tips = _tips(v, "on a side slope of about %s degrees",
                     "on a slope ahead of about %s degrees")
        if tips:
            out.append("It tips over %s." % tips)
        if "ramp" in (v.get("why") or ""):
            out.append("It may tip over on a ramp.")
    if v.get("climb") == "computed" and v.get("climb_deg") is not None:
        out.append("It can climb a hill of about %.0f degrees." % v["climb_deg"])
    else:
        out.append("We do not know how steep a hill it can climb: the motor's pulling "
                   "power is not published.")
    return " ".join(out)


def _xyz(p):
    try:
        return float(p.x), float(p.y), float(p.z)
    except AttributeError:
        return float(p[0]), float(p[1]), float(p[2])


def _np():
    try:
        import numpy
        return numpy
    except ImportError:                                 # plain Python still works
        return None


def _points(s):
    """Surface points of a Part.Shape (tessellated at 0.2 mm) or a mesh."""
    if hasattr(s, "tessellate"):
        return s.tessellate(0.2)[0]
    return getattr(s, "Points", None) or ()


def _as_points(raw):
    """(n, 3) numpy array, or a list of (x, y, z) without numpy."""
    np = _np()
    if np is not None:
        if isinstance(raw, np.ndarray):
            return raw.reshape(-1, 3).astype(float)
        return np.array([_xyz(p) for p in raw], dtype=float).reshape(-1, 3)
    return [_xyz(p) for p in raw]


def _perp(ax):
    """Two unit vectors square to unit ax and to each other."""
    ref = (0.0, 0.0, 1.0) if abs(ax[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = (ax[1] * ref[2] - ax[2] * ref[1], ax[2] * ref[0] - ax[0] * ref[2],
         ax[0] * ref[1] - ax[1] * ref[0])
    n = math.sqrt(sum(c * c for c in u))
    u = tuple(c / n for c in u)
    w = (ax[1] * u[2] - ax[2] * u[1], ax[2] * u[0] - ax[0] * u[2], ax[0] * u[1] - ax[1] * u[0])
    return u, w


def _axis_stats(P, tip, ax):
    """Points P seen from the shaft (the line through tip along unit ax):
    {"rmin", "rmax"} distance from the axis, {"tmin", "tmax"} along it,
    {"u", "w"} (min, max) across it in two square directions."""
    u, w = _perp(ax)
    np = _np()
    if np is not None and not isinstance(P, list):
        if not len(P):
            return None
        D = P - np.array(tip, dtype=float)
        t, a, b = D @ np.array(ax), D @ np.array(u), D @ np.array(w)
        r = np.sqrt(a * a + b * b)
        return {"rmin": float(r.min()), "rmax": float(r.max()), "tmin": float(t.min()),
                "tmax": float(t.max()), "u": (float(a.min()), float(a.max())),
                "w": (float(b.min()), float(b.max()))}
    if not P:
        return None
    T, A, B = [], [], []
    for p in P:
        d = [p[i] - tip[i] for i in range(3)]
        T.append(sum(d[i] * ax[i] for i in range(3)))
        A.append(sum(d[i] * u[i] for i in range(3)))
        B.append(sum(d[i] * w[i] for i in range(3)))
    R = [math.hypot(x, y) for x, y in zip(A, B)]
    return {"rmin": min(R), "rmax": max(R), "tmin": min(T), "tmax": max(T),
            "u": (min(A), max(A)), "w": (min(B), max(B))}


def _low_xy(P, zmax):
    """(x, y) of the points at or under zmax."""
    np = _np()
    if np is not None and not isinstance(P, list):
        return [tuple(q) for q in P[P[:, 2] <= zmax][:, :2].tolist()]
    return [(p[0], p[1]) for p in P if p[2] <= zmax]


def _centre(s):
    for attr in ("CenterOfMass", "CenterOfGravity"):
        try:
            c = getattr(s, attr)
            if c is not None:
                return _xyz(c)
        except Exception:                               # noqa: BLE001
            pass
    try:
        solids = list(s.Solids)
        vol = sum(x.Volume for x in solids)
        if solids and vol > 0:
            cs = [(_xyz(x.CenterOfMass), x.Volume) for x in solids]
            return tuple(sum(c[i] * w for c, w in cs) / vol for i in range(3))
    except Exception:                                   # noqa: BLE001
        pass
    return _centre_box(s)


def _off_axis(p, tip, ax):
    """Distance of point p from the line through tip along unit ax."""
    d = [p[i] - tip[i] for i in range(3)]
    t = sum(d[i] * ax[i] for i in range(3))
    return math.sqrt(max(0.0, sum(c * c for c in d) - t * t))


def _round_on_axis(st):
    """A part that is round about the shaft: centred on it (WHEEL_AXIS_MM),
    as wide across it one way as the other, and no corner further out than
    half that width (a square's corners are 41 % further; 10 % allowed)."""
    eu, ew = st["u"][1] - st["u"][0], st["w"][1] - st["w"][0]
    mid = math.hypot((st["u"][0] + st["u"][1]) / 2, (st["w"][0] + st["w"][1]) / 2)
    wide = max(eu, ew, 1e-9)
    return (mid <= WHEEL_AXIS_MM and abs(eu - ew) <= 0.1 * wide
            and st["rmax"] <= 1.1 * wide / 2)


def _wheel_gap(a, b):
    """The gap between two parts round one axis: radially (one's inside to
    the other's outside) and along the axis; 0 where they meet."""
    radial = max(0.0, max(a["rmin"], b["rmin"]) - min(a["rmax"], b["rmax"]))
    axial = max(0.0, max(a["tmin"], b["tmin"]) - min(a["tmax"], b["tmax"]))
    return math.hypot(radial, axial)


def vehicle_from(shapes, motors, grams, wheel_parts, points=None):
    """The vehicle() of a built product, or None when it is not a vehicle.

    shapes       {label: Part.Shape or mesh} every body and module
    motors       [{"label", "tip", "axis"}] the driving motors' shafts
    grams        {label: g} (missing: its solid volume at MODULE_DENSITY_G_CM3)
    wheel_parts  {motor label: [part labels]} the parts on each shaft
    points       optional shape -> surface points (check.py's cached ones)

    A printed part round the shaft's axis (a tyre ring, a hub cap) that
    meets a wheel part (WHEEL_TOUCH_MM, radially or along the axis) joins
    that wheel. A motor drives a wheel when its shaft is level
    (|axis z| < 0.1) and the wheel reaches within WHEEL_GROUND_MM of the
    product's lowest point; its diameter is twice the furthest wheel point
    from the shaft's axis. The product stands on the surface points within
    CONTACT_MM of its lowest point. Plain data in, no FreeCAD import."""
    pts_of = points or _points
    cache = {}

    def pts(label):
        if label not in cache:
            cache[label] = _as_points(pts_of(shapes[label]))
        return cache[label]
    if not shapes or not motors:
        return None
    lows = {lab: float(s.BoundBox.ZMin) for lab, s in shapes.items()}
    ground = min(lows.values())
    driven = []
    for m in motors:
        group = [lab for lab in (wheel_parts or {}).get(m["label"]) or () if lab in shapes]
        ax = [float(c) for c in m["axis"]]
        n = math.sqrt(sum(c * c for c in ax)) or 1.0
        ax = [c / n for c in ax]
        if not group or abs(ax[2]) >= 0.1:
            continue
        tip = [float(c) for c in m["tip"]]
        stats = {lab: _axis_stats(pts(lab), tip, ax) for lab in group}
        # a wheel is round about its shaft: a block the shaft runs through
        # (a bearing block, the chassis) is no wheel
        group = [lab for lab in group if stats[lab] is not None and _round_on_axis(stats[lab])]
        stats = {lab: stats[lab] for lab in group}
        if not group:
            continue
        grew = True
        while grew:
            grew = False
            for lab, s in shapes.items():
                if lab in group or not hasattr(s, "tessellate"):
                    continue                            # a module is no wheel part
                if _off_axis(_centre_box(s), tip, ax) > WHEEL_AXIS_MM:
                    continue
                if not any(_box_gap(s, shapes[g]) <= WHEEL_TOUCH_MM for g in group):
                    continue
                st = _axis_stats(pts(lab), tip, ax)
                if st is None or not _round_on_axis(st):
                    continue
                if any(_wheel_gap(st, stats[g]) <= WHEEL_TOUCH_MM for g in group):
                    group.append(lab)
                    stats[lab] = st
                    grew = True
        if min(lows[lab] for lab in group) - ground > WHEEL_GROUND_MM:
            continue
        r = max(st["rmax"] for st in stats.values())
        driven.append({"motor": m["label"], "parts": group, "wheel_d_mm": round(2 * r, 2),
                       "axis": ax})
    if not driven:
        return None
    support = []
    for lab, z in lows.items():
        if z <= ground + CONTACT_MM:
            support += _low_xy(pts(lab), ground + CONTACT_MM)
    mass, mom = 0.0, [0.0, 0.0, 0.0]
    for lab, s in shapes.items():
        g = (grams or {}).get(lab)
        if g is None:
            g = abs(float(getattr(s, "Volume", 0.0) or 0.0)) / 1000.0 * MODULE_DENSITY_G_CM3
        c = _centre(s)
        mass += g
        for i in range(3):
            mom[i] += g * c[i]
    if mass <= 0:
        return None
    cg = [c / mass for c in mom]
    d = max(x["wheel_d_mm"] for x in driven)
    v = vehicle(d, mass, cg, support, ground_z=ground, n_driven=len(driven),
                axis=driven[0]["axis"])
    v["driven"] = [{"motor": x["motor"], "parts": x["parts"], "wheel_d_mm": x["wheel_d_mm"]}
                   for x in driven]
    v["cg"] = [round(c, 1) for c in cg]
    return v


def _centre_box(s):
    b = s.BoundBox
    return ((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2, (b.ZMin + b.ZMax) / 2)


def _box_gap(a, b):
    """The gap between two bounding boxes (0 when they meet)."""
    A, B = a.BoundBox, b.BoundBox
    gx = max(0.0, max(A.XMin, B.XMin) - min(A.XMax, B.XMax))
    gy = max(0.0, max(A.YMin, B.YMin) - min(A.YMax, B.YMax))
    gz = max(0.0, max(A.ZMin, B.ZMin) - min(A.ZMax, B.ZMax))
    return math.sqrt(gx * gx + gy * gy + gz * gz)


def selftest():
    """Textbook checks; a list of failures (empty = pass)."""
    fails = []
    # R1510: 30 rpm on 60 mm wheels: 0.0942 m/s; a 100 long x 60 wide
    # footprint, centre of mass 30 up: 45.0 degrees to the side, 59.0 forward
    v = vehicle(60.0, 400.0, (0, 0, 30), [(-30, -50), (30, -50), (30, 50), (-30, 50)])
    if abs(v["speed_m_s"] - 0.0942) > 0.0005:
        fails.append("vehicle speed %s" % v["speed_m_s"])
    if abs(v["tip_side_deg"] - 45.0) > 0.1 or abs(v["tip_forward_deg"] - 59.0) > 0.1:
        fails.append("vehicle tip %s / %s" % (v["tip_side_deg"], v["tip_forward_deg"]))
    if v["climb"] != "MEASURE" or not v["ok"]:
        fails.append("vehicle climb or verdict")
    if vehicle(60.0, 400.0, (40, 0, 30), [(-30, -50), (30, -50), (30, 50), (-30, 50)])["ok"]:
        fails.append("vehicle centre of mass outside stands")
    # 10 N at 100 mm on 10 x 10: Z = 166.67 -> 6 MPa
    r = cantilever("t", 10.0, 100.0, 10.0, 10.0, "PLA")
    if abs(r["stress_MPa"] - 6.0) > 1e-6:
        fails.append("cantilever stress %s" % r["stress_MPa"])
    exp = 10.0 * 100 ** 3 / (3 * 2400.0 * (10 * 10 ** 3 / 12))
    if abs(r["deflection_mm"] - round(exp, 3)) > 1e-3:
        fails.append("cantilever deflection")
    if r["allowable"] != 44.0 or r["sf"] != round(44.0 / 6.0, 2) or not r["ok"]:
        fails.append("cantilever allowable")
    if abs(cantilever("t", 10.0, 100.0, 10.0, 10.0, "PLA", "z")["allowable"] - 26.4) > 1e-9:
        fails.append("z knock-down")
    if abs(pin_double_shear("t", 100.0, 2.0)["stress_MPa"] - 100 / (2 * math.pi)) > 1e-3:
        fails.append("pin shear")
    if abs(bearing("t", 10.0, 2.0, 5.0, "PLA")["stress_MPa"] - 1.0) > 1e-9:
        fails.append("bearing")
    if abs(snap_strain("t", 1.0, 10.0, 1.0, "PLA")["strain"] - 0.015) > 1e-9:
        fails.append("snap strain")
    # 10 N at 10 mm on an M3's minor diameter 2.459
    r = bolt_cantilever("t", 10.0, 10.0, "M3")
    if abs(r["stress_MPa"] - 100.0 / (math.pi * 2.459 ** 3 / 32)) > 1e-3:
        fails.append("bolt cantilever")
    # 3.0 shaft in a 2.9 bore: 3.3 %, yields, ok; 2.8: 6.7 %, may split; 3.2: clearance
    if not press_fit("t", 3.0, 2.9)["ok"] or press_fit("t", 3.0, 2.8)["ok"] \
            or press_fit("t", 3.0, 3.2)["ok"]:
        fails.append("press fit screen")
    # uniform 80 N over 20 mm on 30 x 2: M = 200, Z = 20 -> 10 MPa
    if abs(ss_beam("t", 80.0, 20.0, 30.0, 2.0, "PLA")["stress_MPa"] - 10.0) > 1e-6:
        fails.append("ss beam")
    # the same at the middle: M = 400 -> 20 MPa
    if abs(ss_beam("t", 80.0, 20.0, 30.0, 2.0, "PLA", uniform=False)["stress_MPa"] - 20.0) > 1e-6:
        fails.append("ss beam centre load")
    return fails
