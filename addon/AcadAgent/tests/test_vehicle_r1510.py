"""R1510: the vehicle check (atech_mech.vehicle and friends, check.py's
VEHICLE note).

Plain python for the formulas and the texts; fc_vehicle_r1510.py under the
bundled freecadcmd for real shapes and for check.py on a car with real DC
motor modules (skips without freecadcmd, or without the module library).
"""
import ast
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
sys.path.insert(0, ADDON)
sys.path.insert(0, KIT)

import atech_mech as mech  # noqa: E402

SQUARE = [(-30, -50), (30, -50), (30, 50), (-30, 50)]    # 60 wide (x, the axle), 100 long
WORDS_NOT_FOR_USERS = ("MEASURE", "torque", "MPa", "m/s")


class Speed(unittest.TestCase):

    def test_30_rpm_on_60_mm(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)
        self.assertAlmostEqual(v["speed_m_s"], 0.0942, delta=0.0005)
        self.assertAlmostEqual(v["speed_km_h"], 0.0942 * 3.6, delta=0.002)
        self.assertEqual(v["rpm"], mech.MOTORS["atech_dc"]["rpm"])

    def test_60_rpm_doubles_it(self):
        a = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)["speed_m_s"]
        b = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, rpm=60)["speed_m_s"]
        self.assertAlmostEqual(b, 2 * a, delta=0.0002)


class Tip(unittest.TestCase):

    def test_square_footprint(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)
        self.assertAlmostEqual(v["tip_side_deg"], 45.0, delta=0.1)
        self.assertAlmostEqual(v["tip_forward_deg"], 59.0, delta=0.1)
        self.assertEqual((v["verdict"], v["ok"]), ("PASS", True))
        self.assertEqual(v["cg_height_mm"], 30.0)

    def test_order_of_the_points_does_not_matter(self):
        pts = SQUARE[::-1] + [(0, 0), (10, 10), (-30, -50)]
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), pts)
        self.assertAlmostEqual(v["tip_side_deg"], 45.0, delta=0.1)
        self.assertAlmostEqual(v["tip_forward_deg"], 59.0, delta=0.1)

    def test_axle_along_y_swaps_side_and_forward(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, axis=(0, 1, 0))
        self.assertAlmostEqual(v["tip_side_deg"], 59.0, delta=0.1)
        self.assertAlmostEqual(v["tip_forward_deg"], 45.0, delta=0.1)

    def test_sabotage_higher_centre_of_mass_tips_sooner(self):
        lo = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)
        hi = mech.vehicle(60.0, 400.0, (0, 0, 60), SQUARE)
        self.assertLess(hi["tip_side_deg"], lo["tip_side_deg"])
        self.assertLess(hi["tip_forward_deg"], lo["tip_forward_deg"])
        self.assertAlmostEqual(hi["tip_side_deg"], math.degrees(math.atan(30 / 60.0)), delta=0.1)

    def test_sabotage_centre_of_mass_outside_fails(self):
        v = mech.vehicle(60.0, 400.0, (40, 0, 30), SQUARE)
        self.assertEqual((v["verdict"], v["ok"]), ("FAIL", False))
        self.assertEqual((v["tip_side_deg"], v["tip_forward_deg"]), (0.0, 0.0))
        self.assertIn("falls over standing still", v["why"])
        self.assertIn("FAIL", mech.vehicle_line(v))
        self.assertIn("falls over standing still", mech.vehicle_sentence(v))

    def test_two_wheels_alone_do_not_stand(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), [(-30, 0), (30, 0), (0, 0)])
        self.assertEqual(v["verdict"], "FAIL")

    def test_low_tip_angle_warns_of_a_ramp(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 150), SQUARE)       # atan(30/150) = 11.3
        self.assertLess(v["tip_side_deg"], mech.TIP_WARN_DEG)
        self.assertTrue(v["ok"])
        self.assertIn("may tip on a ramp", mech.vehicle_line(v))
        self.assertIn("may tip over on a ramp", mech.vehicle_sentence(v))
        self.assertNotIn("ramp", mech.vehicle_line(mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)))


class Climb(unittest.TestCase):

    def test_torque_unknown_is_measure(self):
        self.assertIsNone(mech.MOTORS["atech_dc"]["torque_Nmm"])
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)
        self.assertEqual(v["climb"], "MEASURE")
        self.assertIsNone(v["climb_deg"])
        self.assertIn("MEASURE", mech.vehicle_line(v))
        self.assertIn("We do not know how steep a hill it can climb", mech.vehicle_sentence(v))

    def test_torque_known_is_grip_limited(self):
        # F = 100 / 30 = 3.33 N, m g = 0.4 x 9.81 = 3.92 N: asin 58.2; atan(0.5) = 26.6
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, torque_Nmm=100, mu=0.5)
        self.assertEqual(v["climb"], "computed")
        self.assertAlmostEqual(v["climb_deg"], 26.6, delta=0.1)
        self.assertIn("climb a hill of about 27 degrees", mech.vehicle_sentence(v))
        self.assertNotIn("MEASURE", mech.vehicle_line(v))

    def test_torque_known_is_drive_limited(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, torque_Nmm=100, mu=5.0)
        self.assertAlmostEqual(v["climb_deg"], math.degrees(math.asin((100 / 30.0) / 3.924)),
                               delta=0.1)
        two = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, torque_Nmm=100, mu=5.0, n_driven=2)
        # 6.7 N on 3.9 N: asin(1) = 90, so the grip limits it: atan(5) = 78.7
        self.assertAlmostEqual(two["climb_deg"], math.degrees(math.atan(5.0)), delta=0.1)


class Texts(unittest.TestCase):

    def cases(self):
        return [mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE),
                mech.vehicle(60.0, 400.0, (40, 0, 30), SQUARE),
                mech.vehicle(60.0, 400.0, (0, 0, 150), SQUARE),
                mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, torque_Nmm=100, mu=0.5)]

    def test_agent_line(self):
        for v in self.cases():
            line = mech.vehicle_line(v)
            self.assertTrue(line.startswith("VEHICLE: "), line)
            self.assertNotIn("—", line)
            self.assertNotIn("–", line)
            self.assertIn("about", line)
            self.assertIn(mech.MOTORS["atech_dc"]["source"], line)
            self.assertIn("modules counted as solid blocks", line)
        line = mech.vehicle_line(self.cases()[0])
        self.assertIn("drives at about 0.09 m/s (0.3 km/h) on 60 mm wheels at 30 rpm", line)
        self.assertIn("Tips over at 45 degrees to the side and 59 degrees forward", line)

    def test_rpm_given_names_its_source(self):
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE, rpm=45)
        self.assertIn("the rpm given", mech.vehicle_line(v))

    def test_user_sentence(self):
        for v in self.cases():
            text = mech.vehicle_sentence(v)
            self.assertNotIn("—", text)
            for w in WORDS_NOT_FOR_USERS:
                self.assertNotIn(w, text, (w, text))
            for w in ("layer", "print", "./check"):
                self.assertNotIn(w, text.lower())
        self.assertEqual(
            mech.vehicle_sentence(self.cases()[0]),
            "It drives at about 0.3 km/h on 60 mm wheels. It tips over on a side slope of "
            "about 45 degrees and on a slope ahead of about 59 degrees. We do not know how "
            "steep a hill it can climb: the motor's pulling power is not published.")


class Kit(unittest.TestCase):

    def test_selftest(self):
        self.assertEqual(mech.selftest(), [])

    def test_sabotage_selftest_catches_a_wrong_motor(self):
        old = mech.MOTORS["atech_dc"]["rpm"]
        mech.MOTORS["atech_dc"]["rpm"] = 60.0
        try:
            self.assertTrue(any("vehicle speed" in f for f in mech.selftest()))
        finally:
            mech.MOTORS["atech_dc"]["rpm"] = old

    def test_contract_names(self):
        for name in ("MOTORS", "MODULE_DENSITY_G_CM3", "TIP_WARN_DEG", "vehicle", "vehicle_line",
                     "vehicle_sentence", "vehicle_from"):
            self.assertTrue(hasattr(mech, name), name)
        self.assertEqual(mech.MODULE_DENSITY_G_CM3, 1.0)
        v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)
        for key in ("case", "speed_m_s", "speed_km_h", "rpm", "wheel_d_mm", "tip_side_deg",
                    "tip_forward_deg", "cg_height_mm", "mass_g", "climb_deg", "climb",
                    "verdict", "why", "ok"):
            self.assertIn(key, v)
        self.assertEqual(v["case"], "vehicle")

    def test_no_freecad_at_module_level(self):
        with open(os.path.join(KIT, "atech_mech.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        names = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add((node.module or "").split(".")[0])
        self.assertEqual(names & {"FreeCAD", "Part", "Mesh", "FreeCADGui", "numpy"}, set(), names)
        code = ("import sys; sys.path.insert(0, %r); import atech_mech; "
                "print(sorted(m for m in ('FreeCAD', 'Part', 'Mesh') if m in sys.modules))" % KIT)
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.stdout.strip(), "[]", out.stderr[-1000:])

    def test_vehicle_from_without_numpy(self):
        """The plain-Python path (numpy missing) gives the same answer."""
        got = []
        for no_numpy in (False, True):
            old = mech._np
            if no_numpy:
                mech._np = lambda: None
            try:
                got.append(mech.vehicle_from(*FakeCar.args()))
            finally:
                mech._np = old
        a, b = got
        self.assertIsNotNone(a)
        for k in ("wheel_d_mm", "tip_side_deg", "tip_forward_deg", "mass_g", "cg_height_mm"):
            self.assertAlmostEqual(a[k], b[k], delta=1e-6, msg=k)

    def test_check_hook_after_wiring(self):
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            src = fh.read()
        i = src.index("    _wiring(res)                                        # R960\n")
        nxt = src[i:].splitlines()[1]
        self.assertEqual(nxt.strip(), "_vehicle(res, doc, ends, ws)                       # R1510")
        self.assertIn("def _vehicle(res, doc, ends, ws):", src)


class _Box(object):
    def __init__(self, x0, y0, z0, x1, y1, z1):
        self.XMin, self.YMin, self.ZMin, self.XMax, self.YMax, self.ZMax = x0, y0, z0, x1, y1, z1


class FakeShape(object):
    """A wheel or a box as surface points, the way vehicle_from reads a shape."""

    def __init__(self, pts, volume):
        self.pts = pts
        self.Volume = volume
        xs, ys, zs = zip(*pts)
        self.BoundBox = _Box(min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
        self.CenterOfMass = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
                             (min(zs) + max(zs)) / 2)

    def tessellate(self, _tol):
        return self.pts, []


class FakeCar(object):

    @staticmethod
    def wheel(x0, y, z, r, w=10.0, r_in=0.0):
        pts = []
        for k in range(72):
            a = 2 * math.pi * k / 72
            for rr in (r, r_in) if r_in else (r,):
                for x in (x0, x0 + w):
                    pts.append((x, y + rr * math.sin(a), z - rr * math.cos(a)))
        return FakeShape(pts, math.pi * (r * r - r_in * r_in) * w)

    @classmethod
    def args(cls):
        box = FakeShape([(x, y, z) for x in (-30, 30) for y in (-60, 60) for z in (10, 30)],
                        60 * 120 * 20)
        shapes = {"Chassis": box,
                  "Hub_RL": cls.wheel(31, -50, 30, 20.0), "Tyre_RL": cls.wheel(31, -50, 30, 30.0,
                                                                               r_in=20.0),
                  "Wheel_RR": cls.wheel(-41, -50, 30, 30.0),
                  "Wheel_FL": cls.wheel(31, 50, 30, 30.0), "Wheel_FR": cls.wheel(-41, 50, 30, 30.0)}
        motors = [{"label": "M_L", "tip": (35, -50, 30), "axis": (1, 0, 0)},
                  {"label": "M_R", "tip": (-35, -50, 30), "axis": (-1, 0, 0)}]
        grams = {k: s.Volume / 1000.0 for k, s in shapes.items()}
        return shapes, motors, grams, {"M_L": ["Hub_RL"], "M_R": ["Wheel_RR"]}


class VehicleFromPlain(unittest.TestCase):
    """vehicle_from on stand-in shapes (no FreeCAD): the same rules as
    fc_vehicle_r1510's Part shapes."""

    def test_is_a_vehicle(self):
        v = mech.vehicle_from(*FakeCar.args())
        self.assertIsNotNone(v)
        self.assertAlmostEqual(v["wheel_d_mm"], 60.0, delta=0.2)
        self.assertEqual(v["n_driven"], 2)
        left = [d for d in v["driven"] if d["motor"] == "M_L"][0]
        self.assertIn("Tyre_RL", left["parts"])         # the ring joined its hub
        self.assertTrue(all("Chassis" not in d["parts"] for d in v["driven"]))
        self.assertTrue(v["ok"])

    def test_sabotage_vertical_shafts(self):
        shapes, motors, grams, parts = FakeCar.args()
        for m in motors:
            m["axis"] = (0, 0, 1)
        self.assertIsNone(mech.vehicle_from(shapes, motors, grams, parts))

    def test_sabotage_turntable_on_a_vertical_shaft(self):
        """A disc lying flat on the ground, round about a vertical motor
        shaft (a turntable): round and on the ground, but no wheel."""
        shapes, _motors, grams, _parts = FakeCar.args()
        pts = []
        for k in range(72):
            a = 2 * math.pi * k / 72
            for z in (0.0, 5.0):
                pts.append((100 + 40 * math.cos(a), 40 * math.sin(a), z))
        shapes["Plate"] = FakeShape(pts, math.pi * 40 * 40 * 5)
        grams["Plate"] = shapes["Plate"].Volume / 1000.0
        motors = [{"label": "M_T", "tip": (100.0, 0.0, 3.0), "axis": (0, 0, 1)}]
        self.assertIsNone(mech.vehicle_from(shapes, motors, grams, {"M_T": ["Plate"]}))
        # the control: the same disc stood on its edge is a wheel
        up = FakeShape([(x, 0.0 + (z - 2.5), 40 + y) for x, y, z in pts], shapes["Plate"].Volume)
        shapes["Plate"] = up
        motors = [{"label": "M_T", "tip": (100.0, 0.0, 40.0), "axis": (0, 1, 0)}]
        self.assertIsNotNone(mech.vehicle_from(shapes, motors, grams, {"M_T": ["Plate"]}))

    def test_sabotage_lifted_wheels(self):
        shapes, motors, grams, parts = FakeCar.args()
        for k in ("Hub_RL", "Tyre_RL", "Wheel_RR"):
            s = shapes[k]
            shapes[k] = FakeShape([(x, y, z + 5.0) for x, y, z in s.pts], s.Volume)
        for m in motors:
            m["tip"] = (m["tip"][0], m["tip"][1], m["tip"][2] + 5.0)
        self.assertIsNone(mech.vehicle_from(shapes, motors, grams, parts))

    def test_sabotage_shaft_in_a_block_is_no_wheel(self):
        """A shaft in a bore of the chassis (a bearing block) does not make
        the chassis a wheel."""
        shapes, motors, grams, _parts = FakeCar.args()
        # square in side view and centred on the shaft (y -50, z 30), on the ground
        shapes["Block"] = FakeShape([(x, y, z) for x in (31, 41) for y in (-80, -20)
                                     for z in (0, 60)], 36000)
        self.assertIsNone(mech.vehicle_from(shapes, motors, grams, {"M_L": ["Block"]}))
        # off the shaft's axis
        shapes["Block"] = FakeShape([(x, y, z) for x in (31, 41) for y in (-70, -10)
                                     for z in (0, 40)], 24000)
        self.assertIsNone(mech.vehicle_from(shapes, motors, grams, {"M_L": ["Block"]}))
        # the control: the same call with the hub is a vehicle
        self.assertIsNotNone(mech.vehicle_from(shapes, motors, grams, {"M_L": ["Hub_RL"]}))

    def test_sabotage_no_motor(self):
        shapes, _motors, grams, parts = FakeCar.args()
        self.assertIsNone(mech.vehicle_from(shapes, [], grams, parts))


def _check_ns():
    """check.py's functions (exec'd under another name: main() does not run)."""
    path = os.path.join(KIT, "check.py")
    ns = {"__name__": "atech_check_vehicle_file_test", "__file__": path}
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec"), ns)
    return ns


class VehicleFile(unittest.TestCase):
    """check.py's _vehicle writes <ws>/.atech_strength/vehicle.json and
    removes it when the build is no vehicle; never through a link the
    workspace's writer planted, and never an exception into the build."""

    class Doc(object):
        Objects = []

    def setUp(self):
        self.ns = _check_ns()
        self.tmp = tempfile.mkdtemp(prefix="atech-vehicle-file-")
        self.ws = os.path.join(self.tmp, "ws")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.ws)
        os.makedirs(self.outside)
        self.victim = os.path.join(self.outside, "vehicle.json")
        with open(self.victim, "w", encoding="utf-8") as fh:
            fh.write("the user's own file")
        self.old_from = mech.vehicle_from
        self.v = mech.vehicle(60.0, 400.0, (0, 0, 30), SQUARE)

    def tearDown(self):
        mech.vehicle_from = self.old_from
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_vehicle(self, v):
        """_vehicle with one motor whose shaft sits in a part, and
        vehicle_from answering v."""
        self.ns["_motor_shafts"] = lambda doc: [{"label": "M", "tip": (0, 0, 0),
                                                 "axis": (1, 0, 0)}]
        mech.vehicle_from = lambda *a, **k: v
        res = {"fits": {"motors": [{"motor": "M", "part": "W"}]}, "objects": [], "notes": []}
        self.ns["_vehicle"](res, self.Doc(), [], self.ws)
        return res

    def victim_intact(self):
        with open(self.victim, encoding="utf-8") as fh:
            return fh.read() == "the user's own file"

    def test_writes_and_removes(self):
        res = self.run_vehicle(self.v)
        p = os.path.join(self.ws, ".atech_strength", "vehicle.json")
        with open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
        self.assertEqual(doc["version"], 1)
        self.assertEqual(doc["vehicle"]["wheel_d_mm"], 60.0)
        self.assertEqual(res["vehicle"]["wheel_d_mm"], 60.0)
        self.assertTrue(any(n.startswith("VEHICLE: ") for n in res["notes"]))
        self.assertFalse(os.path.exists(p + ".tmp"))
        res = self.run_vehicle(None)
        self.assertNotIn("vehicle", res)
        self.assertFalse(os.path.exists(p))

    def test_sabotage_linked_folder_is_not_followed(self):
        os.symlink(self.outside, os.path.join(self.ws, ".atech_strength"))
        self.run_vehicle(None)                          # "remove the old file"
        self.assertTrue(self.victim_intact())
        self.run_vehicle(self.v)                        # "write the new one"
        self.assertTrue(self.victim_intact())

    def test_sabotage_linked_files_are_not_followed(self):
        d = os.path.join(self.ws, ".atech_strength")
        os.makedirs(d)
        os.symlink(self.victim, os.path.join(d, "vehicle.json.tmp"))
        self.run_vehicle(self.v)
        self.assertTrue(self.victim_intact())
        os.unlink(os.path.join(d, "vehicle.json"))
        os.symlink(self.victim, os.path.join(d, "vehicle.json"))
        self.run_vehicle(self.v)
        self.assertTrue(self.victim_intact())
        self.assertFalse(os.path.islink(os.path.join(d, "vehicle.json")))

    def test_a_bad_value_never_stops_the_build(self):
        v = dict(self.v, odd=object())                  # not JSON
        res = self.run_vehicle(v)                       # must not raise
        self.assertIn("vehicle", res)


def _fc():
    try:
        from acadagent import sandbox
        return sandbox.find_freecadcmd()
    except Exception:                                   # noqa: BLE001
        return os.environ.get("ATECH_FREECADCMD")


def run_fc(part, timeout):
    fc = _fc()
    if fc is None:
        if os.environ.get("ATECH_REQUIRE_FREECADCMD") == "1":
            raise AssertionError("ATECH_REQUIRE_FREECADCMD=1 but no freecadcmd")
        raise unittest.SkipTest("bundled freecadcmd not found (set ATECH_FREECADCMD)")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", FC_VEHICLE_PART=part,
               ATECH_FREECADCMD=fc)
    env.setdefault("ATECH_SDK_CATALOG", "snapshot")
    p = subprocess.run([fc, os.path.join(HERE, "fc_vehicle_r1510.py")], capture_output=True,
                       text=True, timeout=timeout, cwd=tempfile.gettempdir(), env=env)
    return p.stdout + p.stderr


class UnderFreeCAD(unittest.TestCase):

    def test_synthetic_chassis(self):
        out = run_fc("synthetic", 300)
        self.assertIn("\nFC_VEHICLE_OK", out, out[-3000:])
        for name in ("synthetic_wheel_d", "sabotage_vertical_axis_not_a_vehicle",
                     "sabotage_lifted_wheels_not_a_vehicle"):
            self.assertIn("PASS " + name, out)

    def test_real_motors_through_check(self):
        out = run_fc("real", 1100)
        skip = [ln for ln in out.splitlines() if ln.startswith("SKIP real")]
        if skip and "FC_VEHICLE_OK" in out:
            self.skipTest(skip[0])
        self.assertIn("\nFC_VEHICLE_OK", out, out[-3000:])
        for name in ("real_has_vehicle", "real_wheel_d", "sabotage_no_motor_shafts_no_vehicle"):
            self.assertIn("PASS " + name, out)


if __name__ == "__main__":
    unittest.main()
