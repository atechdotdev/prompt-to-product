"""R1510 under freecadcmd: the vehicle check on real shapes.

Run by test_vehicle_r1510.py. FC_VEHICLE_PART picks the part:

  synthetic  a chassis box and four wheels built with Part, through
             atech_mech.vehicle_from: a vehicle with the right wheel size;
             a tyre ring joins the hub it touches; sabotage: the shafts
             vertical, the driven wheels lifted 5 mm -> not a vehicle.
  real       check.py on a car with two real DC motor modules (Studio's
             build: ATECH_CHECK_OUT set), read from result.json: a vehicle
             whose wheels are 2 x R of examples/toy_car.py; sabotage:
             check.py with _motor_shafts returning [] -> no vehicle, and
             the stale vehicle.json is gone. toy_car.py itself is tried
             first; it is used when it builds.

Prints one "PASS|FAIL <id> <detail>" line per assertion, "SKIP <reason>"
when the module library is missing, and FC_VEHICLE_OK when nothing failed.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(ADDON))
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
PROJECTS = os.path.join(REPO, "projects")
for p in (ADDON, KIT):
    if p not in sys.path:
        sys.path.insert(0, p)

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import atech_mech as mech  # noqa: E402

V = App.Vector
FAIL = []


def check(name, ok, detail=""):
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail))
    sys.stdout.flush()
    if not ok:
        FAIL.append(name)


# ------------------------------------------------------------ synthetic
def wheel(x0, y, z, r, w=10.0):
    """A wheel cylinder along +X from x0, its axis at (y, z)."""
    return Part.makeCylinder(r, w, V(x0, y, z), V(1, 0, 0))


def car(lift=0.0):
    """Chassis 60 x 120 x 20 (z 10..30); wheels r 30 at y -+50, axis z 30;
    the rear-left wheel is a hub r 20 with a tyre ring r 20..30 on it."""
    s = {"Chassis": Part.makeBox(60, 120, 20, V(-30, -60, 10))}
    hub = wheel(31, -50, 30 + lift, 20.0)
    ring = wheel(31, -50, 30 + lift, 30.0).cut(wheel(31, -50, 30 + lift, 20.0))
    s["Hub_RL"], s["Tyre_RL"] = hub, ring
    s["Wheel_RR"] = wheel(-41, -50, 30 + lift, 30.0)
    s["Wheel_FL"] = wheel(31, 50, 30, 30.0)
    s["Wheel_FR"] = wheel(-41, 50, 30, 30.0)
    return s


def motors(axis=(1, 0, 0)):
    return [{"label": "Motor_L", "tip": (35.0, -50.0, 30.0), "axis": axis},
            {"label": "Motor_R", "tip": (-35.0, -50.0, 30.0), "axis": tuple(-a for a in axis)}]


def synthetic():
    shapes = car()
    grams = {k: s.Volume / 1000.0 * 1.24 for k, s in shapes.items()}
    parts = {"Motor_L": ["Hub_RL"], "Motor_R": ["Wheel_RR"]}
    t = time.time()
    v = mech.vehicle_from(shapes, motors(), grams, parts)
    dt = time.time() - t
    check("synthetic_is_vehicle", v is not None, v)
    if v is None:
        return
    check("synthetic_wheel_d", abs(v["wheel_d_mm"] - 60.0) <= 0.2, v["wheel_d_mm"])
    left = [d for d in v["driven"] if d["motor"] == "Motor_L"]
    check("synthetic_tyre_joins_hub", left and "Tyre_RL" in left[0]["parts"]
          and abs(left[0]["wheel_d_mm"] - 60.0) <= 0.2, v["driven"])
    check("synthetic_chassis_not_a_wheel",
          all("Chassis" not in d["parts"] for d in v["driven"]), v["driven"])
    check("synthetic_two_driven", v["n_driven"] == 2, v["n_driven"])
    # the four wheels stand at x 31..41 / -41..-31, y -+50 (each 0 wide
    # where it touches): the support is 82 x 100, the centre about mid-way
    check("synthetic_stands", v["ok"] and v["verdict"] == "PASS", v["why"])
    check("synthetic_speed", abs(v["speed_m_s"] - 30 / 60.0 * 3.14159265 * 0.060) < 0.0005,
          v["speed_m_s"])
    check("synthetic_tip_side_below_forward", v["tip_side_deg"] < v["tip_forward_deg"],
          (v["tip_side_deg"], v["tip_forward_deg"]))
    check("synthetic_fast", dt < 2.0, "%.2f s" % dt)
    # sabotage: the shafts vertical
    check("sabotage_vertical_axis_not_a_vehicle",
          mech.vehicle_from(shapes, motors((0, 0, 1)), grams, parts) is None)
    # sabotage: the driven (rear) wheels 5 mm off the ground
    lifted = car(lift=5.0)
    check("sabotage_lifted_wheels_not_a_vehicle",
          mech.vehicle_from(lifted, motors(), grams, parts) is None)
    # sabotage: no wheel on the shafts
    check("sabotage_no_wheel_parts_not_a_vehicle",
          mech.vehicle_from(shapes, motors(), grams, {}) is None)
    # sabotage: the left shaft in a square block on the ground, centred on it
    blocked = dict(shapes, Block=Part.makeBox(10, 60, 60, V(31, -80, 0)))
    check("sabotage_square_block_is_no_wheel", mech.vehicle_from(
        blocked, motors(), grams, {"Motor_L": ["Block"]}) is None)


# ------------------------------------------------------------ real path
# The rear axle of examples/toy_car.py (its board, motors on ports 1 and 9,
# its wheel call), with free front wheels: used when toy_car.py itself does
# not build at this commit.
MINI_CAR = '''import atech_ports as ap
import atech_cad as cad
from FreeCAD import Vector, Placement, Rotation
V = Vector
R = %(R)r
WHEEL_W = 14.0
board = ap.board_object(doc)
L = R - 10.14
board.Placement = Placement(Vector(0, 0, L), Rotation(Vector(1, 0, 0), 90))
mot_l = ap.seat(doc, "dc_motor", 1)
mot_r = ap.seat(doc, "dc_motor", 9)
mb = ap.bbox(mot_l)
SHAFT_Y = (mb.YMin + mb.YMax) / 2
w = cad.wheel(2 * R, WHEEL_W, spokes=5, tread="rib", bore=3.3, axis="-X",
              at=(30 - 60.5, SHAFT_Y, R))
parts = {"Tyre_RL": w["tyre"], "Rim_RL": w["rim"],
         "Tyre_RR": cad.mirror(w["tyre"], "YZ", (30, 0, 0)),
         "Rim_RR": cad.mirror(w["rim"], "YZ", (30, 0, 0))}
for k in ("Tyre_RL", "Rim_RL", "Tyre_RR", "Rim_RR"):
    s = parts[k].copy()
    s.translate(V(0, -120, 0))
    parts[k.replace("_R", "_F", 1)] = s
for nm, sh in parts.items():
    doc.addObject("Part::Feature", nm).Shape = sh
'''

SABOTAGE = '''import os
CHECK = %(check)r
ns = {"__name__": "atech_check_vehicle_sabotage", "__file__": CHECK}
exec(compile(open(CHECK, encoding="utf-8").read(), CHECK, "exec"), ns)
ns["_motor_shafts"] = lambda doc: []
ns["main"]()
'''


def toy_car_r():
    """R of examples/toy_car.py (its wheel radius), read from the file."""
    src = open(os.path.join(KIT, "examples", "toy_car.py"), encoding="utf-8").read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "R" for t in node.targets):
            return float(ast.literal_eval(node.value)), src
    raise AssertionError("toy_car.py has no R = ...")


def freecadcmd():
    fc = os.environ.get("ATECH_FREECADCMD")
    if fc and os.path.isfile(fc):
        return fc
    from acadagent import sandbox
    return sandbox.find_freecadcmd()


def run_check(fc, ws, code, script=None, intent=None):
    """check.py (or `script`) on model.py = code in ws, ATECH_CHECK_OUT =
    ws/out: (result.json or None, stdout)."""
    with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
        fh.write(code)
    if intent is not None:
        with open(os.path.join(ws, "intent.json"), "w", encoding="utf-8") as fh:
            json.dump(intent, fh)
    out = os.path.join(ws, "out")
    shutil.rmtree(out, ignore_errors=True)
    env = dict(os.environ, ATECH_CHECK_SCRIPT=os.path.join(ws, "model.py"), ATECH_CHECK_PNG="",
               ATECH_CHECK_PATH=PROJECTS, ATECH_CHECK_OUT=out, ATECH_CHECK_TIMEOUT="300",
               QT_QPA_PLATFORM="offscreen")
    env.setdefault("ATECH_SDK_CATALOG", "snapshot")
    p = subprocess.run([fc, script or os.path.join(KIT, "check.py")], env=env, cwd=ws,
                       capture_output=True, text=True, timeout=900)
    try:
        with open(os.path.join(out, "result.json"), encoding="utf-8") as fh:
            return json.load(fh), p.stdout + p.stderr
    except (OSError, ValueError):
        return None, p.stdout + p.stderr


def real():
    if not os.path.isfile(os.path.join(PROJECTS, "atech_ports.py")):
        print("SKIP real: the Atech module library (projects/atech_ports.py) is not here")
        return
    fc = freecadcmd()
    if not fc:
        print("SKIP real: no freecadcmd to run check.py with")
        return
    R, src = toy_car_r()
    intent = None
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "INTENT"
                                                for t in node.targets):
            intent = ast.literal_eval(node.value)
    ws = tempfile.mkdtemp(prefix="atech-vehicle-")
    try:
        res, text = run_check(fc, ws, src, intent=intent)
        if res is None or not res.get("ok"):
            err = ((res or {}).get("error") or text[-300:] or "no result").strip()
            if "LibraryMissing" in err:
                print("SKIP real: the module library's data is missing (%s)" % err[-200:])
                return
            print("INFO toy_car.py does not build at this commit (%s): its rear axle, "
                  "built alone" % err.splitlines()[-1][:200])
            os.unlink(os.path.join(ws, "intent.json")) if intent is not None else None
            res, text = run_check(fc, ws, MINI_CAR % {"R": R})
            which = "rear axle of toy_car"
        else:
            which = "toy_car"
        if res is not None and "LibraryMissing" in (res.get("error") or ""):
            print("SKIP real: the module library's data is missing")
            return
        check("real_builds", res is not None and res.get("ok"),
              (res or {}).get("error") or text[-500:])
        if res is None:
            return
        v = res.get("vehicle")
        check("real_has_vehicle", isinstance(v, dict), "%s: %s" % (which, sorted(res)))
        if not isinstance(v, dict):
            return
        # the wheel's diameter: 2 x R (cad.wheel(2 * R, ...): the tyre's outside)
        check("real_wheel_d", abs(v["wheel_d_mm"] - 2 * R) <= 1.0,
              "%s: %s vs %s" % (which, v["wheel_d_mm"], 2 * R))
        check("real_driven_motors", v["n_driven"] >= 2 and all(
            d["motor"].startswith("dc_motor") for d in v["driven"]), v.get("driven"))
        check("real_note", any(n.startswith("VEHICLE: ") for n in res.get("notes") or ()),
              [n[:60] for n in res.get("notes") or ()])
        check("real_not_a_problem", not any("VEHICLE" in p for p in res.get("problems") or ())
              and not any("VEHICLE" in w for w in res.get("warnings") or ()))
        # 4 s for the whole car (four driven wheels; measured 1.97 s alone and
        # 2.55 s with eight test modules running). The limit was 1.5 while
        # only the rear axle could be built.
        check("real_fast", (res.get("vehicle_seconds") or 99) < 4.0,
              "%s s" % res.get("vehicle_seconds"))
        vj = os.path.join(ws, ".atech_strength", "vehicle.json")
        try:
            with open(vj, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError) as exc:
            doc = {"error": str(exc)}
        check("real_vehicle_json", doc.get("version") == 1
              and doc.get("vehicle", {}).get("wheel_d_mm") == v["wheel_d_mm"], doc)
        # sabotage: check.py sees no motor shaft -> no vehicle, no file
        wrap = os.path.join(ws, "sabotage_check.py")
        with open(wrap, "w", encoding="utf-8") as fh:
            fh.write(SABOTAGE % {"check": os.path.join(KIT, "check.py")})
        code = open(os.path.join(ws, "model.py"), encoding="utf-8").read()
        res2, text2 = run_check(fc, ws, code, script=wrap)
        check("sabotage_builds", res2 is not None and res2.get("ok"),
              (res2 or {}).get("error") or text2[-500:])
        check("sabotage_no_motor_shafts_no_vehicle", res2 is not None and "vehicle" not in res2
              and not any(n.startswith("VEHICLE") for n in res2.get("notes") or ()),
              sorted(res2 or {}))
        check("sabotage_stale_vehicle_json_removed", not os.path.exists(vj))
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def main():
    part = os.environ.get("FC_VEHICLE_PART", "synthetic")
    try:
        (real if part == "real" else synthetic)()
    except Exception:                                   # noqa: BLE001
        check("crashed", False, traceback.format_exc()[-1500:])
    print("FC_VEHICLE_FAILS=%d" % len(FAIL))
    if not FAIL:
        print("FC_VEHICLE_OK")
    sys.stdout.flush()
    os._exit(0)


main()
