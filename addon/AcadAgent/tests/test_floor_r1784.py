"""R1784: the studio editor's floor under the design in the 3D view.

Julius, 2026-12-10: "the floor should look like the floor in the studio
editor (appropriately sized for the product at hand, show this both in
the assembly video and in the editor here if possible)".

  Mat    floor.py takes the mat's numbers from the video's stage
         (promo/stage.grid, the studio viewer's own rule), so the editor
         and the video cannot drift apart
  Scene  (needs pivy) the node is display only: unpickable, unlit, named
         so it is found again, one transparency per dot

No FreeCAD: a stand-in document. Each block has a sabotage test.

    cd addon/AcadAgent/tests && <built python> -m unittest -v test_floor_r1784
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, "..", "acadagent"))
for p in (os.path.join(PKG, "agent_kit"), os.path.dirname(PKG)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import numpy  # noqa: F401
    HAVE = True
except ImportError:                                       # pragma: no cover
    HAVE = False
try:
    from pivy import coin
except Exception:                                         # noqa: BLE001
    coin = None


def mat_for(lo, hi):
    from acadagent import floor
    with mock.patch.object(floor, "bounds", lambda doc: (lo, hi)):
        return floor.mat(object())


@unittest.skipUnless(HAVE, "numpy")
class Mat(unittest.TestCase):
    def test_sized_to_the_product_by_the_studios_rule(self):
        from acadagent import floor
        from acadagent.promo import stage
        m = mat_for((-40, -30, 5), (60, 30, 45))
        self.assertEqual((m["cx"], m["cy"], m["z"]), (10.0, 0.0, 5))   # under its lowest point
        self.assertEqual((m["cell"], m["half"]), (10.0, 200.0))        # 100 mm: 10 mm dots
        self.assertAlmostEqual(m["dot"], 0.9)
        big = mat_for((0, 0, 0), (400, 100, 50))
        self.assertAlmostEqual(big["cell"], 30.0)                      # a large one: spread out
        self.assertAlmostEqual(big["half"], 600.0)
        # the same numbers as the assembly video's stage
        g = stage.grid((400, 100, 50))
        self.assertEqual((big["cell"], big["half"], big["dot"]), (g["cell"], g["half"], g["dot"]))
        with mock.patch.object(floor, "bounds", lambda doc: None):
            self.assertIsNone(floor.mat(object()))                     # nothing to stand on it

    def test_the_dots_fade_out_before_the_rim(self):
        from acadagent import floor
        from acadagent.promo import stage
        m = mat_for((-50, -50, 0), (50, 50, 20))
        dots = floor.spots(m)
        mid = [d for d in dots if (d[0], d[1]) == (0.0, 0.0)][0]
        self.assertAlmostEqual(mid[2], 0.9)
        self.assertAlmostEqual(mid[3], stage.DOT_OPACITY)
        far = max(dots, key=lambda d: d[0] ** 2 + d[1] ** 2)
        self.assertLess((far[0] ** 2 + far[1] ** 2) ** 0.5, m["half"])
        self.assertLess(far[3], 0.05)
        self.assertLess(far[2], mid[2])
        # every dot on the grid, and the same strength the video draws there
        import numpy as np
        for x, y, _r, a in dots[::97]:
            self.assertAlmostEqual(x % m["cell"], 0.0)
            on = stage.dots(np.array([x]), np.array([y]), m, 0.01)
            self.assertAlmostEqual(float(on[0]), a, places=3)
        self.assertGreater(len(dots), 800)

    def test_redrawn_only_when_it_changed(self):
        from acadagent import floor
        a = floor.signature(mat_for((0, 0, 0), (100, 60, 40)))
        b = floor.signature(mat_for((0, 0, 0), (100.001, 60, 40)))
        c = floor.signature(mat_for((0, 0, 0), (100, 60, 40)) | {"z": -3.0})
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertIsNone(floor.signature(None))

    def test_sabotage_a_mat_of_one_size_is_caught(self):
        from acadagent import floor
        from acadagent.promo import stage
        with mock.patch.object(stage, "grid", lambda size, reach_mm=0.0:
                               {"cell": 10.0, "half": 200.0, "dot": 0.9}):
            big = mat_for((0, 0, 0), (400, 100, 50))
        self.assertFalse(big["half"] > 400 / 2 * 1.5, "a 400 mm product would overhang it")
        self.assertIsNotNone(floor)

    def test_it_is_installed_with_the_view_and_left_out_of_fit(self):
        with open(os.path.join(PKG, "viewport.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("floor.install()", src)
        self.assertIn("floor.hidden(v)", src)
        with open(os.path.join(PKG, "floor.py"), encoding="utf-8") as fh:
            fl = fh.read()
        self.assertIn('"EXCLUDE_BBOX"', fl)
        for never in ("addObject", "addProperty", "recompute("):
            self.assertNotIn(never, fl, "the floor writes nothing to the document")


@unittest.skipUnless(HAVE and coin is not None, "numpy and pivy")
class Scene(unittest.TestCase):
    def test_the_node_is_display_only(self):
        from acadagent import floor
        m = mat_for((-50, -50, 0), (50, 50, 20))
        root = floor.build(m)
        self.assertEqual(str(root.getName()), floor.TAG)
        kinds = []

        def walk(n):
            kinds.append(n.getTypeId().getName().getString())
            if n.isOfType(coin.SoGroup.getClassTypeId()):
                for i in range(n.getNumChildren()):
                    walk(n.getChild(i))
        walk(root)
        for want in ("PickStyle", "LightModel", "Material", "MaterialBinding",
                     "Coordinate3", "IndexedFaceSet"):
            self.assertIn(want, kinds)
        sa = coin.SoSearchAction()
        sa.setType(coin.SoPickStyle.getClassTypeId())
        sa.apply(root)
        pick = sa.getPath().getTail()
        self.assertEqual(pick.style.getValue(), coin.SoPickStyle.UNPICKABLE)
        sa = coin.SoSearchAction()
        sa.setType(coin.SoMaterial.getClassTypeId())
        sa.apply(root)
        mat = sa.getPath().getTail()
        n = len(floor.spots(m))
        self.assertEqual(mat.transparency.getNum(), n)                 # one strength per dot
        sa = coin.SoSearchAction()
        sa.setType(coin.SoCoordinate3.getClassTypeId())
        sa.apply(root)
        pts = sa.getPath().getTail().point
        self.assertEqual(pts.getNum(), n * floor.SEGMENTS)
        self.assertAlmostEqual(pts[0][2], m["z"] - floor.BELOW_MM, places=4)

    def test_two_views_never_share_a_node(self):
        from acadagent import floor
        m = mat_for((-50, -50, 0), (50, 50, 20))
        self.assertIsNot(floor.build(m), floor.build(m))


if __name__ == "__main__":
    unittest.main()
