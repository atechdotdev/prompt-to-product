# Strength: does the part hold its load? (atech_fea, R1500)

Declare a case when a part carries a load: a hook, a hinge, a clip, a mount,
a wheel axle, a shelf. `fea.case(...)` only records; ./check measures it as
its last stage (after the picture) and prints `NOTE STRENGTH ...`. It never
fails the check. Each case takes a few seconds; the result is kept until the
part's shape or the case changes. At most 3 cases are measured.

```python
import atech_fea as fea
import atech_mech as mech
import atech_cad as cad
W, L, H, T, HOLE_D = 40.0, 60.0, 35.0, 5.0, 4.5        # examples/bracket.py
body = cad.fuse_one(cad.rounded_box(L, W, T, 0), cad.rounded_box(T, W, H, 0))
for x in (25.0, 48.0):
    for y in (10.0, W - 10.0):
        body = cad.hole(body, at=(x, y, T), axis="-Z", d=HOLE_D, through=True)
for y in (10.0, W - 10.0):
    body = cad.hole(body, at=(0, y, 25.0), axis="+X", d=HOLE_D, through=True)
obj = doc.addObject("Part::Feature", "Bracket")
obj.Shape = body
fea.case("hook load", part=obj,
         fixed=fea.holes(obj, d=4.5, axis="z"),         # the 4 screws in the base
         load=fea.holes(obj, d=4.5, axis="x"),          # the hook hangs on these
         force_N=50, direction=(0, 0, -1), material="PLA", sf="static",
         hand=mech.cantilever("base", F=50, L=22.5, b=40, h=5, material="PLA"))
```

Selections (found on the final shape): `fea.faces_at(part, "xmin")` (flat
faces on that side: zmin zmax xmin xmax ymin ymax), `fea.holes(part, d=,
axis=, near=, n=)` (round holes), `fea.faces_near(part, point, r)`,
`fea.faces(part, ["Face3"])` (fragile). `fixed` is what holds the part (screw
holes, a clamped end); `load` is where the force goes in. `direction` points
the way the force pushes. `sf`: "static" (2), "impact" (3), "drop" (1.5).
`hand=`: the atech_mech formula for the same place, printed beside it.

A clip arm (rounded_box), pushed 2 N at its tip:

```python
import atech_fea as fea
import atech_mech as mech
import atech_cad as cad
base = cad.rounded_box(6, 8, 8, 1.0)                    # the block it grows from
arm = cad.rounded_box(26, 8, 2.0, 0.5, at=(5, 0, 0))    # 25 mm free, 2 thick
obj = doc.addObject("Part::Feature", "Clip")
obj.Shape = cad.fuse_one(base, arm)
fea.case("finger push", part=obj, fixed=fea.faces_at(obj, "xmin"),
         load=fea.faces_at(obj, "xmax"), force_N=2, direction=(0, 0, -1),
         sf="impact", hand=mech.cantilever("arm", F=2, L=25, b=8, h=2.0))
```

An axle in a plate: the plate hangs from two screws, a 5 mm axle sits in its
middle hole and carries 20 N. A screwed end does not turn, so the hand case is
each half: half the load over a quarter of the span, as a cantilever:

```python
import atech_fea as fea
import atech_mech as mech
import atech_cad as cad
plate = cad.rounded_box(60, 20, 4, 3)
for x in (5.0, 55.0):
    plate = cad.hole(plate, at=(x, 10, 4), axis="-Z", d=3.4, through=True)
plate = cad.hole(plate, at=(30, 10, 4), axis="-Z", d=5.0, through=True)
obj = doc.addObject("Part::Feature", "Axle_Plate")
obj.Shape = plate
fea.case("axle load", part=obj, fixed=fea.holes(obj, d=3.4, axis="z"),
         load=fea.holes(obj, d=5.0, axis="z"), force_N=20, direction=(0, 0, -1),
         hand=mech.cantilever("each half", F=10, L=12.5, b=15, h=4))
```

Reading the line: `Stress 8.2 MPa near the hold (limit 44, and 26 across the
layers). Safety factor 5.4, needs 2. Bends 0.21 mm. PASS.` The stress is read
2 mm away from every hold and load. "At the lettering" is measured on its own.
A FLAG means the computer and the hand formula disagree by 2x or more: check
the hand case, the load and the hold. CANNOT DETERMINE says why (no faces
found, tools missing, too many small details); "not measured this time" means
the computer was busy, not that the part is wrong.

What to tell the person: the verdict and the safety factor in plain words, no
MPa. "It holds 50 N with a safety factor of 5." / "It may break under 50 N:
I made the base thicker." Say it is a computer estimate for the plastic, not
a test.

A FAIL is a reason to thicken the part where it bends or add a rib, then
./check again. Lettering that is the weakest place is made shallower or
moved, not removed.
