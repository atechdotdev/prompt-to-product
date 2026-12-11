"""R1531: a big mesh in refs/ is cut with atech_mesh, and the README says so.

  TestReadme   the refs README for a 30,000 triangle mesh names
               atech_mesh.cut and reference/MESH.md when atech_mesh works in
               the app; when it does not, the README is byte for byte the
               one before R1531 (sabotage: a README that always names it
               fails). Small meshes and STEP parts keep today's README. A
               mesh with no triangle count is judged by its file size / 50.
  TestKitText  atech_refs.solid() points at atech_mesh; MESH.md is short,
               has the API card and the example, and warns against
               Mesh.difference / union / intersection.

Plain Python, no FreeCAD:  python3 -m unittest -v test_mesh_refs_r1531
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

from acadagent import references as refs                  # noqa: E402

KIT = os.path.join(ADDON, "acadagent", "agent_kit")


def info(triangles=30000, kind="mesh"):
    part = {"name": "model", "file": "model.stl", "kind": kind,
            "min": [0, 0, 0], "max": [200, 90, 70], "size": [200, 90, 70]}
    if triangles is not None:
        part["triangles"] = triangles
    return {"name": "hull", "source": "hull.stl", "kind": kind, "parts": [part]}


#: refs.readme(info()) at af4d5f0, before R1531 (copied from that code's output).
BEFORE = (
    "# refs/hull\n\nhull.stl: a mesh model.\n\nParts (positions in mm, as in the "
    "file):\n\n- model, model.stl, 200 x 90 x 70 mm, 30000 triangles\n\nLoad it in "
    "model.py:\n\n```python\nimport atech_refs\natech_refs.parts('hull')          "
    "# the names above\nk = atech_refs.keep('hull', 'model')   # a part kept "
    "unchanged\ns = atech_refs.solid('hull', 'model')  # a part you change: cut, "
    "fuse, fillet it\ns = atech_refs.solid('hull', 'model', flat=True)  # moved to "
    "sit on z=0 at the origin\ndoc.addObject('Part::Feature', 'model').Shape = k\n"
    "```\n\nEvery part goes in as a Part::Feature (a Mesh::Feature is not built). "
    "Put the Label of each part you keep unchanged in intent.json \"imported\": the "
    "checks fit it but do not judge its walls, and a flaw its maker left in it (a "
    "broken mesh) is not sent back to you. A part you change is a solid "
    "(atech_refs.solid) and is yours to check like any other; solid() says when a "
    "mesh is too broken to cut.\n")


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.mod = refs._mesh_mod()
        self.assertIsNotNone(self.mod, "the kit's atech_mesh did not load")

    def tool(self, ok):
        return mock.patch.object(self.mod, "available",
                                 lambda: (True, "") if ok else (False, "patched"))

    def test_the_kit_module_loads_without_freecad(self):
        self.assertEqual(self.mod.DIRECT_MAX, 20000)
        self.assertTrue(callable(self.mod.cut))

    def test_big_mesh_names_atech_mesh_when_available(self):
        with self.tool(True):
            text = refs.readme(info())
        self.assertIn("import atech_mesh\n", text)
        self.assertIn("s = atech_mesh.cut(('hull', 'model'), tool)  # cut or join a "
                      "big mesh: see reference/MESH.md", text)
        self.assertIn("For a mesh with many triangles use atech_mesh "
                      "(reference/MESH.md): solid() is slow on it.", text)
        self.assertNotIn("s = atech_refs.solid('hull', 'model')  #", text)
        self.assertNotEqual(text, BEFORE)

    def test_unavailable_is_byte_identical_to_before(self):
        with self.tool(False):
            self.assertEqual(refs.readme(info()), BEFORE)

    def test_the_golden_text_bites(self):
        # Sabotage: a README that names atech_mesh even when it cannot run
        # must not pass the byte-identical check above.
        with self.tool(True):
            self.assertNotEqual(refs.readme(info()), BEFORE)

    def test_small_mesh_and_solid_keep_todays_readme(self):
        with self.tool(True):
            self.assertNotIn("atech_mesh", refs.readme(info(triangles=20000)))
            self.assertNotIn("atech_mesh", refs.readme(info(kind="solid")))
            self.assertIn("atech_mesh", refs.readme(info(triangles=20001)))

    def test_no_count_is_estimated_from_the_file_size(self):
        d = tempfile.mkdtemp(prefix="atech-r1531-")
        self.addCleanup(shutil.rmtree, d, True)
        i = info(triangles=None)
        with open(os.path.join(d, "model.stl"), "wb") as fh:
            fh.write(b"\0" * (84 + 50 * 30000))
        with self.tool(True):
            self.assertIn("atech_mesh.cut", refs.readme(i, d))
            self.assertNotIn("atech_mesh", refs.readme(i))   # no folder, no count
        with open(os.path.join(d, "model.stl"), "wb") as fh:
            fh.write(b"\0" * (84 + 50 * 1000))
        with self.tool(True):
            self.assertNotIn("atech_mesh", refs.readme(i, d))

    def test_a_raising_tool_keeps_todays_readme(self):
        def boom():
            raise RuntimeError("broken")
        with mock.patch.object(self.mod, "available", boom):
            self.assertEqual(refs.readme(info()), BEFORE)

    def test_attach_writes_the_big_mesh_line(self):
        ws = tempfile.mkdtemp(prefix="atech-r1531-ws-")
        self.addCleanup(shutil.rmtree, ws, True)
        src = os.path.join(ws, "hull.stl")
        import struct
        n = 20500
        with open(src, "wb") as fh:            # a binary STL of n flat triangles
            fh.write(b"\0" * 80 + struct.pack("<I", n))
            for i in range(n):
                fh.write(struct.pack("<12fH", 0, 0, 1, i, 0, 0, i + 1, 0, 0, i, 1, 0, 0))
        for ok in (True, False):
            with self.tool(ok):
                out = refs.attach(ws, [src])
            self.assertTrue(out and out[0].ok, out and out[0].error)
            with open(os.path.join(ws, out[0].folder, refs.README), encoding="utf-8") as fh:
                text = fh.read()
            self.assertEqual("atech_mesh.cut" in text, ok, text)
            shutil.rmtree(os.path.join(ws, out[0].folder))


class TestKitText(unittest.TestCase):
    def test_solid_docstring_points_at_atech_mesh(self):
        with open(os.path.join(KIT, "atech_refs.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("A mesh with more than 20,000 triangles: cut and join it with "
                      "atech_mesh\n    instead (much faster, and the result stays valid).",
                      src)

    def test_mesh_md(self):
        with open(os.path.join(KIT, "reference", "MESH.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertLessEqual(len(text.splitlines()), 60)
        for want in ("atech_mesh.available()", "atech_mesh.cut(", "atech_mesh.union(",
                     "atech_mesh.intersect(", "atech_mesh.section_check(",
                     'doc.addObject("Part::Feature"', "Mesh.difference",
                     "MeshError", "not closed"):
            self.assertIn(want, text)
        self.assertNotIn("—", text)                  # no em-dashes


if __name__ == "__main__":
    unittest.main()
