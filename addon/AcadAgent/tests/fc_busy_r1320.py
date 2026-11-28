"""R1320 under freecadcmd: soften's budget is own time, so the same body
comes out the same when every core is busy (test_busy_r1320.py runs it).

Prints one line BUSY_R1320=<json>: the volume after soften(budget_s=2) and
the own and wall seconds it took, under the load the caller arranged.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "acadagent", "agent_kit")))

import Part  # noqa: E402
from FreeCAD import Vector as V  # noqa: E402

import atech_cad as cad  # noqa: E402
import atech_clock  # noqa: E402
import atech_detail as det  # noqa: E402

pts = [V(0, 0, 5), V(5, 0, 16), V(35, 0, 20), V(55, 0, 32), V(95, 0, 33), V(120, 0, 22),
       V(140, 0, 18), V(142, 0, 6), V(140, 0, 0)]
sp = Part.BSplineCurve()
sp.interpolate(pts)
side = Part.Face(Part.Wire([sp.toShape(), Part.makeLine(pts[-1], V(2, 0, 0)),
                            Part.makeLine(V(2, 0, 0), pts[0])])).extrude(V(0, 60, 0))
side.translate(V(0, -30, 0))
pp = [V(0, -24, 0), V(30, -30, 0), V(110, -30, 0), V(142, -25, 0), V(142, 25, 0),
      V(110, 30, 0), V(30, 30, 0), V(0, 24, 0)]
plan = Part.Face(Part.makePolygon(pp + [pp[0]])).extrude(V(0, 0, 40))
car = cad.cut(side.common(plan), [Part.makeCylinder(13, 80, V(x, -40, 3), V(0, 1, 0))
                                  for x in (28, 112)])
budget = float(os.environ.get("BUSY_BUDGET", "2"))
w0, o0 = time.time(), atech_clock.now()
s = det.soften(car, 2.5, budget_s=budget)
print("BUSY_R1320=" + json.dumps({"volume": round(s.Volume, 3),
                                  "own": round(atech_clock.now() - o0, 2),
                                  "wall": round(time.time() - w0, 2)}))
