"""board_look: the studio.atech.dev look of the board and modules.

Holds the measured facts the 3D look stands on, with plain Python + numpy
(no FreeCAD, no Qt; skipped without numpy):

  * every library part drawn by the look has its GLB in models/glb;
  * every GLB decodes (KHR_mesh_quantization, or plain float for the
    derived modules) and is the same size as the library STL every fit
    check measures;
  * models/SIMREADY.json (projects/import_simready.py) agrees with the files
    on disk, and only the modules without Atech CAD are derived;
  * the board and every module with Atech CAD are the files of ONE renders
    release, the one studio draws (models/glb/RELEASE.json,
    projects/vendor_renders.py);
  * OFFSETS_MM puts each GLB exactly on its STL (bounding-box minima agree);
  * the colour rules: linear -> sRGB, lit LEDs, clear glass, the unlit
    silkscreen, a textured part and its UV transform;
  * AT REST, as studio draws them: blank displays, the knob's lit sector not
    drawn, unlit white grid LEDs.

The look in the real app (picking still selects the module, nothing saved
into the document, the screen art) was measured with the GUI; see the
module docstring.

    python -m unittest -v test_board_look
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(ADDON))
MODELS = os.path.join(REPO, "models")
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

try:
    import numpy as np
    from acadagent import board_look as bl
except ImportError:
    np = bl = None


def stl_points(path):
    """Vertices of a binary (or ASCII) STL, (n,3) float."""
    with open(path, "rb") as fh:
        b = fh.read()
    n = struct.unpack("<I", b[80:84])[0]
    if len(b) == 84 + 50 * n:
        rec = np.frombuffer(b, dtype=[("n", "<f4", (3,)), ("v", "<f4", (9,)),
                                      ("a", "<u2")], count=n, offset=84)
        return rec["v"].reshape(-1, 3).astype(float)
    pts = [list(map(float, ln.split()[1:4])) for ln in b.decode("ascii", "replace").splitlines()
           if ln.strip().startswith("vertex")]
    return np.array(pts, float)


def glb_points(path):
    """Vertices of every triangle with an area. A display's flipbook frames
    are parked at scale 0 and collapse to a point 0.25 mm outside the shell
    (renders v1.15, MEASURED on big-screen): they draw nothing and are not
    part of the size."""
    data = bl.read_glb(path)
    return np.concatenate([pos[np.unique(bl._clean(pos, tri))]
                           for _m, pos, tri, _uv in data["prims"]])


@unittest.skipIf(bl is None, "numpy not installed")
class TestModels(unittest.TestCase):
    def test_every_part_has_its_glb(self):
        glb = os.path.join(MODELS, "glb")
        missing = [m for m in bl.SLUG if bl.glb_path(m, glb) is None]
        self.assertEqual(missing, [])

    def test_glbs_match_their_stls(self):
        glb = os.path.join(MODELS, "glb")
        for module, off in sorted(bl.OFFSETS_MM.items()):
            stl = os.path.join(MODELS, "stl", module + ".stl")
            if not os.path.isfile(stl):
                continue
            G = glb_points(bl.glb_path(module, glb)) + np.array(off)
            S = stl_points(stl)
            np.testing.assert_allclose(np.ptp(G, 0), np.ptp(S, 0), atol=0.15,
                                       err_msg="%s: GLB and STL sizes" % module)
            np.testing.assert_allclose(G.min(0), S.min(0), atol=0.15,
                                       err_msg="%s: offset puts the GLB off its STL" % module)

    def test_offsets_follow_one_rule(self):
        # Each GLB's origin (its connector, on the cell centre) lands at
        # x = 10 mm per port + 0.15, y = -2.54, z = 10.0 (+/- 0.13) in the
        # STL frame: import_simready.py writes the dataset STLs with this
        # rule, or with the old library frame (LIBRARY_FRAME: dc_motor,
        # speaker); usbc (v1.5, MEASURED) is 0.125 off in z. The speaker's
        # STL frame differs in y (its body hangs below the board plane). An
        # entry that breaks the rule is a red flag, not a tweak.
        glb = os.path.join(MODELS, "glb")
        for module, (x, y, z) in bl.OFFSETS_MM.items():
            w = np.ptp(glb_points(bl.glb_path(module, glb))[:, 0])
            ports = int(round(w / 20.0))
            self.assertAlmostEqual(x, 10.0 * ports + 0.15, delta=0.02, msg=module)
            self.assertAlmostEqual(z, 10.0, delta=0.13, msg=module)
            if module != "speaker":
                self.assertAlmostEqual(y, -2.54, delta=0.03, msg=module)

    def test_simready_record_matches_the_files(self):
        import hashlib
        import json
        with open(os.path.join(MODELS, "SIMREADY.json"), encoding="utf-8") as fh:
            rec = json.load(fh)

        def sha(p):
            with open(p, "rb") as fh:
                return hashlib.sha256(fh.read()).hexdigest()
        derived = set()
        for module, m in rec["modules"].items():
            self.assertEqual(bl.SLUG.get(module) + ".glb", m["glb"], module)
            self.assertEqual(sha(os.path.join(MODELS, "stl", module + ".stl")),
                             m["stl_sha256"], module)
            self.assertEqual(sha(os.path.join(MODELS, "glb", m["glb"])),
                             m["glb_sha256"], module)
            self.assertEqual(m["derived"], m["visual_source"].startswith("derived:"), module)
            if m["derived"]:
                derived.add(module)
        # R1787: the CO2 sensor is Atech's own CAD now (models/RELEASE_STL.json)
        self.assertEqual(derived, {"pir", "robot_arm", "stepper_motor", "soil_sensor",
                                   "load_cell", "power_jack"})
        self.assertNotIn("scd40_air_quality", rec["modules"])

    def test_release_files_are_one_release(self):
        # The board, USB-C and every module with Atech CAD come from one
        # atech-module-renders release, checked file by file against the
        # record the vendoring wrote.
        sys.path.insert(0, os.path.join(REPO, "projects"))
        try:
            import vendor_renders as vr
        finally:
            sys.path.pop(0)
        self.assertEqual(vr.problems(MODELS), [])
        import json
        with open(os.path.join(MODELS, "SIMREADY.json"), encoding="utf-8") as fh:
            derived = {m["glb"][:-4] for m in json.load(fh)["modules"].values() if m["derived"]}
        self.assertEqual(set(vr.SLUGS), set(bl.SLUG.values()) - derived)

    def test_release_check_notices_a_changed_file(self):
        # sabotage: one byte of one GLB changed in a copy of the library
        import shutil
        import tempfile
        sys.path.insert(0, os.path.join(REPO, "projects"))
        try:
            import vendor_renders as vr
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as d:
            copy = os.path.join(d, "models")
            os.makedirs(os.path.join(copy, "glb"))
            shutil.copy(os.path.join(MODELS, "SIMREADY.json"), copy)
            for f in os.listdir(os.path.join(MODELS, "glb")):
                shutil.copy(os.path.join(MODELS, "glb", f), os.path.join(copy, "glb", f))
            self.assertEqual(vr.problems(copy), [])
            with open(os.path.join(copy, "glb", "button.glb"), "r+b") as fh:
                fh.seek(-1, os.SEEK_END)
                last = fh.read(1)
                fh.seek(-1, os.SEEK_END)
                fh.write(bytes([last[0] ^ 1]))
            self.assertEqual(vr.problems(copy), ["button.glb is not the release's file"])

    def test_board_hides_only_what_atech_ports_hides(self):
        import ast
        import re
        with open(os.path.join(REPO, "projects", "atech_ports.py"), encoding="utf-8") as fh:
            m = re.search(r"^HIDDEN_MATERIALS = (.+)$", fh.read(), re.M)
        self.assertIsNotNone(m, "atech_ports.HIDDEN_MATERIALS not found")
        self.assertEqual(tuple(ast.literal_eval(m.group(1))), bl.BOARD_HIDDEN)


@unittest.skipIf(bl is None, "numpy not installed")
class TestNoSharedNodes(unittest.TestCase):
    """The crash fix (2026-10-20): ONE cached Coin scene per part, hung under
    every object in every document, crashed the app on Close All / quit with
    2+ unsaved documents (a shared SoTexture2 outlived the GL contexts that
    used it). Only plain data may be cached; every object builds its own
    scene."""

    def test_cache_holds_plain_data_only(self):
        glb = bl.glb_path("screen", os.path.join(MODELS, "glb"))
        prep = bl.prepare(bl.read_glb(glb), (1, 2, 3))
        self.assertEqual(prep["offset"], (1.0, 2.0, 3.0))
        self.assertTrue(prep["parts"])
        for part in prep["parts"]:
            self.assertIsInstance(part["points"], list)
            self.assertIsInstance(part["index"], list)
            self.assertIn(part["png"].__class__, (bytes, type(None)))
            for v in part["look"].values():
                self.assertNotIn("pivy", type(v).__module__ or "")
        # at rest the display is blank: no part carries a picture
        self.assertEqual([p for p in prep["parts"] if p["png"] is not None], [])

    def test_no_module_level_coin_cache(self):
        with open(bl.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("_SCENES", src)
        self.assertNotIn(".ref()", src)                  # nothing pinned or shared
        self.assertIn("node = scene_for(mod)", src)      # built per object


@unittest.skipIf(bl is None, "numpy not installed")
class TestColour(unittest.TestCase):
    def test_srgb(self):
        self.assertAlmostEqual(bl.srgb(0.0), 0.0)
        self.assertAlmostEqual(bl.srgb(1.0), 1.0)
        self.assertAlmostEqual(bl.srgb(0.214), 0.5, delta=0.01)

    def test_led_glass_unlit_and_black(self):
        led = bl.coin_material({"pbrMetallicRoughness": {"baseColorFactor": [1, 0.02, 0.01, 1]},
                                "emissiveFactor": [1, 0.02, 0.01]})
        self.assertGreater(led["emissive"][0], 0.9)
        glass = bl.coin_material({"pbrMetallicRoughness": {"baseColorFactor": [0.86, 0.9, 0.93, 0.42]},
                                  "alphaMode": "BLEND",
                                  "extensions": {"KHR_materials_transmission": {}}})
        self.assertGreater(glass["transparency"], 0.3)
        silk = bl.coin_material({"pbrMetallicRoughness": {"baseColorFactor": [0.69, 0.69, 0.73, 1]},
                                 "extensions": {"KHR_materials_unlit": {}}})
        self.assertEqual(silk["diffuse"], (0, 0, 0))
        self.assertGreater(min(silk["emissive"]), 0.8)
        black = bl.coin_material({"pbrMetallicRoughness": {"baseColorFactor": [0.003, 0.004, 0.004, 1]}})
        self.assertGreaterEqual(min(black["diffuse"]), 0.2)      # charcoal, not a hole

    def test_a_textured_part_is_self_lit_with_its_uv_transform(self):
        # The release ships the display lit: frame screen_f0 carries a picture
        # as an emissive texture. Read as authored (not at rest) it is the
        # textured, self-lit case of coin_material.
        glb = bl.glb_path("screen", os.path.join(MODELS, "glb"))
        data = bl.read_glb(glb)
        art = [(m, uv) for mi, _p, _t, uv in data["prims"]
               for m in [data["materials"][mi]] if m.get("name") == "screen_f0"]
        self.assertEqual(len(art), 1)
        m, uv = art[0]
        look = bl.coin_material(m)
        self.assertIsNotNone(look["texture"])
        self.assertEqual(look["emissive"], (1, 1, 1))
        self.assertIsNotNone(bl._texture_bytes(data, look["texture"]))
        uvt = bl.uv_transformed(uv, look["uv_transform"])
        # MEASURED: quantized UVs times the transform's 16.0037 span 0..1
        self.assertAlmostEqual(float(uvt.min()), 0.0, places=2)
        self.assertAlmostEqual(float(uvt.max()), 1.0, places=2)

    def test_uv_transform_order(self):
        uv = np.array([[0.5, 0.25]])
        out = bl.uv_transformed(uv, {"scale": [2, 4], "offset": [0.1, 0.2]})
        np.testing.assert_allclose(out, [[1.1, 1.2]])


def _tris(parts):
    return sum(len(p["index"]) // 4 for p in parts)


@unittest.skipIf(bl is None, "numpy not installed")
class TestAtRest(unittest.TestCase):
    """The release ships parts lit and moving; studio draws them at rest
    (its meshload.js atRest) and so does this app: blank displays, the
    knob's lit sector not drawn, unlit white grid LEDs."""

    GLB = os.path.join(MODELS, "glb")

    def _data(self, module):
        return bl.read_glb(bl.glb_path(module, self.GLB))

    def test_displays_are_blank(self):
        for module in ("screen", "big_screen"):
            data = self._data(module)
            names = [m.get("name") for m in data["materials"]]
            for i in range(12):
                self.assertIn("screen_f%d" % i, names, module)
            prep = bl.prepare(data, (0, 0, 0))
            self.assertEqual([p for p in prep["parts"] if p["png"] is not None], [], module)
            self.assertEqual([p for p in prep["parts"] if max(p["look"]["emissive"]) > 0.05],
                             [], module)
            # frame 0 is still drawn (2 triangles, a dark panel): without it
            # the glossy panel beneath would show
            f0 = bl.coin_material(bl.rest_material(data["materials"][names.index("screen_f0")]))
            self.assertIsNone(f0["texture"])
            self.assertEqual(f0["emissive"], (0.0, 0.0, 0.0))
            self.assertLessEqual(max(f0["diffuse"]), 0.21)
            drawn = [path for (_m, pos, tri, _u), path in zip(data["prims"], data["paths"])
                     if "screen_f0" in path and len(bl._clean(pos, tri))]
            self.assertEqual(len(drawn), 1, module)

    def test_sabotage_without_the_rule_the_display_is_lit(self):
        data = self._data("screen")
        keep = (bl.rest_material, bl.rest_hidden)
        bl.rest_material, bl.rest_hidden = (lambda m: m), (lambda path: False)
        try:
            prep = bl.prepare(data, (0, 0, 0))
        finally:
            bl.rest_material, bl.rest_hidden = keep
        lit = [p for p in prep["parts"] if p["png"] is not None]
        self.assertEqual(len(lit), 1)
        self.assertEqual(lit[0]["look"]["emissive"], (1, 1, 1))

    def test_the_other_frames_and_the_knob_sector_are_not_drawn(self):
        self.assertTrue(bl.rest_hidden(("screen_f1", "")))
        self.assertTrue(bl.rest_hidden(("screen_f11", "")))
        self.assertTrue(bl.rest_hidden(("root", "ring_lit", "")))
        self.assertFalse(bl.rest_hidden(("screen_f0", "")))
        self.assertFalse(bl.rest_hidden(("led_0", "")))
        self.assertFalse(bl.rest_hidden(()))
        data = self._data("knob")
        sector = [(pos, tri) for (_m, pos, tri, _u), path in zip(data["prims"], data["paths"])
                  if "ring_lit" in path]
        self.assertEqual(len(sector), 1)
        hidden = len(bl._clean(*sector[0]))
        self.assertGreater(hidden, 0)
        total = sum(len(bl._clean(pos, tri)) for _m, pos, tri, _u in data["prims"])
        self.assertEqual(_tris(bl.prepare(data, (0, 0, 0))["parts"]), total - hidden)
        # the ring LEDs stay as authored (lit), as in studio
        ring = [m for m in data["materials"] if m.get("name") == "led_ring"]
        self.assertEqual(len(ring), 1)
        self.assertIs(bl.rest_material(ring[0]), ring[0])
        self.assertGreater(max(bl.coin_material(ring[0])["emissive"]), 0.5)

    def test_grid_leds_are_unlit_white(self):
        data = self._data("light")
        leds = [m for m in data["materials"] if bl.REST_UNLIT_MATERIAL.match(m.get("name") or "")]
        self.assertEqual(sorted(m["name"] for m in leds), ["led_%d" % i for i in range(9)])
        coloured = 0
        for m in leds:
            raw = bl.coin_material(m)
            self.assertGreater(max(raw["emissive"]), 0.9, m["name"])     # shipped lit
            coloured += min(raw["emissive"]) < 0.9
            look = bl.coin_material(bl.rest_material(m))
            self.assertEqual(look["emissive"], (0.0, 0.0, 0.0), m["name"])
            self.assertGreater(min(look["diffuse"]), 0.99, m["name"])
            self.assertNotIn("emissiveFactor", bl.rest_material(m))
            self.assertIn("emissiveFactor", m)                           # the original is not changed
        self.assertEqual(coloured, 8)                                    # led_8 ships white

    def test_other_materials_are_left_alone(self):
        for m in ({"name": "black"}, {"name": "led_ring", "emissiveFactor": [1, 1, 1]},
                  {"name": "led_or", "emissiveFactor": [1, 0.5, 0]}, {"name": "led_9"},
                  {"name": "screen_f1"}, {}):
            self.assertIs(bl.rest_material(m), m)

    def test_the_board_is_white_with_dark_numbers(self):
        # renders v1.15: the 14-port board's top is white inside its black
        # frame, the port numbers are black (before: a near-black top)
        data = self._data("motherboard_14_port")
        looks = {m.get("name"): bl.coin_material(m) for m in data["materials"]}
        self.assertGreater(min(looks["board"]["diffuse"]), 0.9)
        self.assertLess(max(looks["frame"]["diffuse"]), 0.25)
        self.assertEqual(looks["silk"]["diffuse"], (0, 0, 0))
        self.assertLess(max(looks["silk"]["emissive"]), 0.25)

    def test_the_motor_shaft_is_steel(self):
        names = [m.get("name") for m in self._data("dc_motor")["materials"]]
        self.assertIn("steel", names)


if __name__ == "__main__":
    unittest.main()
