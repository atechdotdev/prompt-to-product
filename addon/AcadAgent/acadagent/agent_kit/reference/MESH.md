# Cutting and joining meshes: atech_mesh

Use it when the user brought a mesh (an STL or 3MF: a hull, a figurine)
and you must change it: cut a slot, join a handle, keep only one half.
It runs the cut on the triangles in a separate process and sews the result
once, so a 60,000 triangle mesh is cut in seconds and comes back as one
valid solid. `atech_refs.solid()` on a mesh that big is slow, and a cut on
the sewn solid can leave it invalid.

Never use `Mesh.difference`, `Mesh.union` or `Mesh.intersection`: they
crash FreeCAD on real meshes.

## The calls

```
import atech_mesh
ok, why = atech_mesh.available()        # False outside the Linux app: use atech_refs.solid
s = atech_mesh.cut(base, tool)          # base minus tool
s = atech_mesh.union(a, b, c)           # all joined
s = atech_mesh.intersect(a, b)          # only what both share
r = atech_mesh.section_check(s, axis="z", step=2.0)
# r["verdict"]: PASS, or FAIL with r["gaps"]: where the part falls apart
```

Each input may be a refs pair `("name", "part")`, a `Mesh.Mesh`, the path
of an STL file, or a `Part.Shape` solid (made into triangles 0.05 mm fine).
The result is always one valid `Part.Shape` solid, simplified to at most
30,000 triangles (the tolerance grows from 0.05 mm while it has more).
Results are kept in `.atech_mesh/`, so the next build of the same model.py
is fast.

## Example: a slot through a mesh from refs/

```python
import FreeCAD
import Part
import atech_mesh

slot = Part.makeBox(20, 20, 200, FreeCAD.Vector(-10, -10, -100))
hull = atech_mesh.cut(("hull", "model"), slot)
doc.addObject("Part::Feature", "Hull").Shape = hull
```

## What a MeshError says

- "mesh cutting is not available: ...": not in this app (macOS for now).
  Use `atech_refs.solid()` and Part's own cut.
- "the mesh is not closed (it has holes)": an open mesh has no inside.
  Keep it unchanged (`atech_refs.keep`) and build around it.
- "nothing is left after the cut" / "the two shapes do not overlap": the
  tool is in the wrong place. Print both bounding boxes and move it.
- "the result has too many small details": cut a simpler tool, or a part.
- "the mesh tool took longer than 30 s": the computer is busy. Try once
  more; pass `budget_s=` for a very big mesh.
- "the mesh tool stopped without an answer": it failed. Say so; do not
  fall back to Mesh.difference.
