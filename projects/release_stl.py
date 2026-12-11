"""release_stl - the library STL of a module, made straight from its GLB in
the atech-module-renders release (models/glb/, projects/vendor_renders.py).

    freecadcmd projects/release_stl.py                  # write, measure, record
    RELEASE_STL_CHECK=1 freecadcmd projects/release_stl.py    # verify; write nothing

    RELEASE_STL_ONLY=micro_sd_card ...   only those modules (comma separated)
    RELEASE_STL_MODELS=<dir> ...         another models/ folder (the tests)
    RELEASE_STL_REPORT=<file> ...        the lines it prints, as a file too

WHY (R1787)
    Julius, 2026-12-11: "There should be a model for the SD card reader,
    there is one used in studio. Double check the models used here against
    the ones in studio." Studio draws the release's micro-sd.glb and
    co2-sensor.glb. This library had no microSD module at all, and its CO2
    sensor was the dataset's stand-in (a button shell with placeholder
    parts), because every other STL here comes from the
    atech-module-simready dataset (projects/import_simready.py), which has
    neither as Atech CAD.

WHAT IS WRITTEN
    models/stl/<module>.stl: every triangle of the release GLB, in the
    library frame by the rule every module follows (board_look):
        library mm = 1000 * GLB + (10 * cells + 0.15, -2.54, 10.0)
    with ONE change, said here because every fit check measures this file:

    THE PIN HEADER IS THE STANDARD ONE. These two models draw each 6-pin
    header as one closed body with its pins (2.52 x 13.30 x 15.04 mm), not
    as a header block and six separate pins like every other module, so
    atech_ports.measure_module_mesh() finds no connector in them. MEASURED
    2026-12-11 on release v1.17, against the header of temp_humidity.stl:
        co2-sensor   pin rows +0.07 mm along the row, tips 0.08 mm short
        micro-sd     pin rows +0.13 mm along the row, tips 0.23 mm short
    (the microSD figures are those import_simready's NOT_IMPORTED recorded
    for v1.7). It is the same part on the same footprint, drawn a little
    off; a real module's header is soldered where the board's sockets are.
    So each fused header is taken out and the header and six pins of
    DONOR's STL (Atech CAD, measured, seats on every port) are put on the
    cell centre in its place. The module then seats exactly where studio
    draws its GLB, which is the frame rule above. Nothing else is moved,
    added or left out.

    models/RELEASE_STL.json records, per module, the GLB it was made from
    (sha256), the STL written (sha256, triangles, bounding box), what was
    measured of the fused headers, and the connector atech_ports then
    measures. The GLB that is DRAWN stays the release's, unchanged.

WHAT IT DOES NOT DO
    It does not check a design: after a module's STL changes, every design
    that uses the module needs its own ./check.
"""
import hashlib
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

#: library name -> (release slug, port cells).
MODULES = {
    "micro_sd_card": ("micro-sd", 2),
    "scd40_air_quality": ("co2-sensor", 1),
}
#: The library module whose header and pins stand in (one cell, Atech CAD).
DONOR = "temp_humidity"
#: A fused header: one closed body of these sorted bounding-box sizes (mm).
FUSED_DIMS = (2.52, 13.30, 15.04)
FUSED_TOL = 0.05
#: Where a header sits by the frame rule: its row centre on the cell centre.
CELL_PITCH = 20.0
CELL_FIRST = 10.0
ROW_TOL = 0.3            # a fused header this far off a cell centre is not one
RECORD = "RELEASE_STL.json"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def offset(cells):
    """GLB frame (mm) -> library frame: board_look's one rule."""
    return np.array([10.0 * cells + 0.15, -2.54, 10.0])


def _mesh_of(tris):
    """A FreeCAD mesh of (n, 3, 3) triangles with coincident points merged
    (as reading an STL merges them), so its parts can be told apart."""
    import Mesh
    import atech_ports as P
    fd, path = tempfile.mkstemp(suffix=".stl")
    os.close(fd)
    try:
        P._write_binary_stl(path, tris)
        return Mesh.Mesh(path)
    finally:
        os.remove(path)


def _dims(c):
    b = c.BoundBox
    return sorted([b.XLength, b.YLength, b.ZLength])


def _is_fused(c):
    d = _dims(c)
    return all(abs(a - b) <= FUSED_TOL for a, b in zip(d, FUSED_DIMS)) and c.isSolid()


def donor_parts(models):
    """(header triangles, [six pins' triangles]) of DONOR's STL, and what
    atech_ports measures of them."""
    import Mesh
    import atech_ports as P
    mesh = Mesh.Mesh(os.path.join(models, "stl", DONOR + ".stl"))
    head, pins = [], []
    for c in mesh.getSeparateComponents():
        d = _dims(c)
        if abs(d[0] - P.PIN_SECTION) <= 0.03 and 5.0 < d[2] < 20.0:
            pins.append(P._tris(c))
        elif P._dims_match(d, P.HEADER_DIMS):
            head.append(P._tris(c))
    if len(head) != 1 or len(pins) != 6:
        raise SystemExit("%s.stl has %d header bodies and %d pins, not 1 and 6"
                         % (DONOR, len(head), len(pins)))
    feat = P.measure_module_mesh(mesh, DONOR)
    g = feat["groups"][0]
    return head[0], pins, {"row_centre": g["row_centre"], "header_front": g["header_front"],
                           "tip": g["pins"][0]["tip"], "up": g["pins"][0]["up"]}


def _fused_facts(c, std):
    """How one fused header differs from the standard one (mm)."""
    import atech_ports as P
    V = P._tris(c).reshape(-1, 3)
    b = c.BoundBox
    tip = V[V[:, 2] > b.ZMax - 1.0]
    xs = np.sort(np.unique(np.round(tip[:, 0], 3)))
    row_centre = float((xs.min() + xs.max()) / 2.0)
    cell = int(round((row_centre - CELL_FIRST) / CELL_PITCH))
    centre = CELL_FIRST + CELL_PITCH * cell
    return {"cell": cell, "row_off": round(row_centre - centre, 3),
            "tip_short": round(std["tip"] - float(b.ZMax), 3),
            "bbox": [round(v, 3) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]}


def build(name, models):
    """((n, 3, 3) triangles of the library STL, record) for one module."""
    import atech_ports as P
    slug, cells = MODULES[name]
    glb = os.path.join(models, "glb", slug + ".glb")
    parts = P._glb_triangles(glb)
    soup = np.concatenate([parts[k] for k in sorted(parts)]) + offset(cells)
    mesh = _mesh_of(soup)
    head, pins, std = donor_parts(models)
    keep, fused = [], []
    for c in mesh.getSeparateComponents():
        (fused if _is_fused(c) else keep).append(c)
    if len(fused) != cells:
        raise SystemExit("%s: %d fused headers found, %d port cells: this script "
                         "does not know this model" % (slug, len(fused), cells))
    facts = sorted((_fused_facts(c, std) for c in fused), key=lambda f: f["cell"])
    if [f["cell"] for f in facts] != list(range(cells)) or \
            any(abs(f["row_off"]) > ROW_TOL for f in facts):
        raise SystemExit("%s: its headers are not on the cell centres: %s" % (slug, facts))
    out = [P._tris(c) for c in keep]
    for f in facts:
        move = np.array([CELL_PITCH * f["cell"] + CELL_FIRST - std["row_centre"], 0.0, 0.0])
        out.append(head + move)
        out.extend(p + move for p in pins)
    tris = np.concatenate(out)
    rec = {"slug": slug, "cells": cells, "glb": slug + ".glb",
           "glb_sha256": sha256_file(glb), "glb_triangles": int(len(soup)),
           "header": {"donor": DONOR + ".stl",
                      "donor_sha256": sha256_file(os.path.join(models, "stl", DONOR + ".stl")),
                      "fused": facts}}
    return tris, rec


def measure(path, name):
    """What atech_ports measures of the written STL: the connector(s) and
    the bounding box. Raises when it does not sit by the frame rule."""
    import Mesh
    import atech_ports as P
    mesh = Mesh.Mesh(path)
    feat = P.measure_module_mesh(mesh, name)
    cells = MODULES[name][1]
    rows = [round(g["row_centre"], 3) for g in feat["groups"]]
    want = [CELL_FIRST + CELL_PITCH * k for k in range(cells)]
    if len(rows) != cells or any(abs(a - b) > 0.01 for a, b in zip(rows, want)):
        raise SystemExit("%s: connector rows %s, the frame rule says %s" % (name, rows, want))
    b = mesh.BoundBox
    return {"rows": rows,
            "header_front": round(feat["groups"][0]["header_front"], 3),
            "pin_tip": round(feat["groups"][0]["pins"][0]["tip"], 3),
            "triangles": int(mesh.CountFacets),
            "bbox": [round(v, 3) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)],
            "size_mm": [round(b.XLength, 2), round(b.YLength, 2), round(b.ZLength, 2)],
            "faces": [f["word"] for f in feat["faces"]]}


def read_record(models):
    try:
        with open(os.path.join(models, RECORD), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def problems(models, names=None):
    """Why models/stl is not what the record says; empty when it is."""
    out = []
    rec = read_record(models).get("modules") or {}
    for name in names or sorted(MODULES):
        r = rec.get(name)
        stl = os.path.join(models, "stl", name + ".stl")
        if not r:
            out.append("%s: no entry in %s" % (name, RECORD))
            continue
        if not os.path.isfile(stl):
            out.append("%s.stl is missing" % name)
            continue
        if sha256_file(stl) != r.get("stl_sha256"):
            out.append("%s.stl is not the file %s records" % (name, RECORD))
        glb = os.path.join(models, "glb", r.get("glb") or "?")
        if not os.path.isfile(glb) or sha256_file(glb) != r.get("glb_sha256"):
            out.append("%s: %s is not the GLB its STL was made from: run this "
                       "script again" % (name, r.get("glb")))
            continue
        donor = os.path.join(models, "stl", DONOR + ".stl")
        if sha256_file(donor) != (r.get("header") or {}).get("donor_sha256"):
            out.append("%s: %s.stl, whose header it carries, has changed: run this "
                       "script again" % (name, DONOR))
            continue
        # made again from the GLB and the donor, it must be the same file
        fd, again = tempfile.mkstemp(suffix=".stl")
        os.close(fd)
        try:
            import atech_ports as P
            P._write_binary_stl(again, build(name, models)[0])
            if sha256_file(again) != r.get("stl_sha256"):
                out.append("%s.stl is not what this script makes from %s now"
                           % (name, r.get("glb")))
        finally:
            os.remove(again)
        try:
            got = measure(stl, name)
            if got["rows"] != r.get("measured", {}).get("rows"):
                out.append("%s: its connector measures differently now" % name)
        except SystemExit as exc:
            out.append(str(exc))
        except Exception as exc:                       # noqa: BLE001
            out.append("%s: %s" % (name, exc))
    return out


def write(models, names=None):
    import atech_ports as P
    said = []
    rec = read_record(models)
    rec.setdefault("modules", {})
    rec["generated_by"] = "projects/release_stl.py"
    rec["frame"] = ("library mm = 1000 * GLB + (10 * cells + 0.15, -2.54, 10.0); "
                    "each fused pin header replaced by the standard header and pins "
                    "of %s.stl on the cell centre" % DONOR)
    for name in names or sorted(MODULES):
        tris, r = build(name, models)
        stl = os.path.join(models, "stl", name + ".stl")
        P._write_binary_stl(stl, tris)
        r["stl"] = name + ".stl"
        r["stl_sha256"] = sha256_file(stl)
        r["measured"] = measure(stl, name)
        rec["modules"][name] = r
        said.append("RELEASE_STL %s <- %s: %d triangles, %s mm, rows %s, header(s) %s"
                    % (name, r["glb"], r["measured"]["triangles"],
                       " x ".join("%g" % v for v in r["measured"]["size_mm"]),
                       r["measured"]["rows"],
                       "; ".join("cell %d was %+.2f mm along the row, tips %.2f mm short"
                                 % (f["cell"], f["row_off"], f["tip_short"])
                                 for f in r["header"]["fused"])))
    with open(os.path.join(models, RECORD), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return said


def main():
    import atech_ports as P
    models = os.environ.get("RELEASE_STL_MODELS") or P.MODELS_DIR
    only = [n for n in (os.environ.get("RELEASE_STL_ONLY") or "").split(",") if n.strip()]
    for n in only:
        if n not in MODULES:
            raise SystemExit("RELEASE_STL_ONLY: %r is not one of %s" % (n, sorted(MODULES)))
    said = []
    if not os.environ.get("RELEASE_STL_CHECK"):
        said += write(models, only or None)
    bad = problems(models, only or None)
    said += ["RELEASE_STL_BAD %s" % b for b in bad]
    if not bad:
        said.append("RELEASE_STL_OK %s" % ", ".join(only or sorted(MODULES)))
    for line in said:
        print(line)
    report = os.environ.get("RELEASE_STL_REPORT")
    if report:
        with open(report, "w", encoding="utf-8") as fh:
            fh.write("\n".join(said) + "\n")
    return 1 if bad else 0


# freecadcmd runs a script under its file's name, not "__main__": run when
# this file is the script given, stay quiet when it is imported.
if __name__ == "__main__" or any(
        os.path.basename(a) == os.path.basename(__file__) for a in sys.argv[1:]):
    main()
