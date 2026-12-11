#!/usr/bin/env python3
"""vendor_renders - bring the board and module GLBs of ONE atech-module-renders
release into models/glb/, the same release studio.atech.dev draws.

    python3 projects/vendor_renders.py --zip atech_module_glb.zip   # check, copy, record
    python3 projects/vendor_renders.py --check                      # verify; write nothing

Get the zip with
    gh release download <TAG> -R atechdotdev/atech-module-renders -p atech_module_glb.zip

WHAT IT DOES
    The zip must have the sha256 pinned here (ASSET_SHA256, the digest GitHub
    reports for the release asset; studio's backend/p2p/assets/hw/models.json
    records the same one). From its glb_plain/ folder (board_look reads
    KHR_mesh_quantization but not meshopt, which is the only difference to the
    glb_meshopt/ files studio serves) every slug in SLUGS is checked against
    the release's own manifest.json (triangle count) and copied unchanged.
    One release, whole: never one model from one tag and another from the
    next.

    models/glb/RELEASE.json records the tag, the zip's sha256 and, per file,
    its sha256, size and triangle count. models/SIMREADY.json gets the new
    glb_sha256 and visual_source of every module whose GLB is a release file,
    and the release tag. The derived modules' GLBs (written by
    import_simready.py; no Atech CAD exists) and every STL are not touched.

WHAT IT DOES NOT DO
    It does not change geometry the fit checks use: those measure the STLs,
    and atech_ports measures the board's ports from frame-2.glb's `socket`
    material. Before a new tag is taken, compare its bounding boxes with the
    files here and atech_ports.measure_board() before and after
    (MEASURED 2026-12-02, v1.7/v1.5 -> v1.15: every bounding box equal to
    0.01 mm, the 14 ports and offset_glb_to_stl identical. MEASURED
    2026-12-11, v1.15 -> v1.17: the fourteen files taken before are
    byte-identical; only motherboard-10port changed, which is not taken).
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import zipfile

REPO = "atechdotdev/atech-module-renders"
TAG = "v1.17"
ASSET = "atech_module_glb.zip"
ASSET_SHA256 = "6ab39591c2f0879529940d04c44d76f2032fc3aed2781537fd9e8a1126970f81"
VARIANT = "glb_plain"
PREFIX = "atech_3d_pkg/"

#: Release slugs kept in models/glb: the 14-port board, the USB-C module and
#: every module with Atech CAD that the library has an STL for (board_look.SLUG
#: minus the derived modules; tests/test_board_look.py compares the two).
#: micro-sd and co2-sensor (R1787) are not in the simready dataset as Atech
#: CAD: projects/release_stl.py makes their STLs from these GLBs.
#: Not taken: motherboard-10port (this app builds on the 14-port board).
SLUGS = ("frame-2", "usb-c", "button", "led-grid", "temp-sensor",
         "orientation-sensor", "distance-sensor", "dc-motor", "screen",
         "speaker", "knob", "microphone", "big-screen", "camera",
         "micro-sd", "co2-sensor")

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(os.path.dirname(HERE), "models")
RECORD = "RELEASE.json"


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def glb_triangles(b):
    """Triangles in a GLB, from its JSON chunk (indices, else positions)."""
    magic, _ver, _length = struct.unpack("<III", b[:12])
    if magic != 0x46546C67:
        raise ValueError("not a GLB")
    cl, ct = struct.unpack("<II", b[12:20])
    if ct != 0x4E4F534A:
        raise ValueError("GLB has no JSON chunk first")
    js = json.loads(b[20:20 + cl].decode("utf-8"))
    n = 0
    for mesh in js.get("meshes") or []:
        for pr in mesh.get("primitives") or []:
            if pr.get("mode", 4) != 4:
                continue
            a = pr["indices"] if "indices" in pr else pr["attributes"]["POSITION"]
            n += js["accessors"][a]["count"] // 3
    return n, list(js.get("extensionsRequired") or [])


def read_release(zip_path):
    """{slug: bytes} and the manifest, after checking the zip and each file."""
    got = sha256_file(zip_path)
    if got != ASSET_SHA256:
        raise SystemExit("%s: sha256 %s is not release %s's %s (%s)"
                         % (zip_path, got, TAG, ASSET, ASSET_SHA256))
    files = {}
    with zipfile.ZipFile(zip_path) as z:
        manifest = json.loads(z.read(PREFIX + "manifest.json").decode("utf-8"))
        for slug in SLUGS:
            name = "%s%s/%s.glb" % (PREFIX, VARIANT, slug)
            try:
                b = z.read(name)
            except KeyError:
                raise SystemExit("release %s has no %s" % (TAG, name))
            if slug not in manifest:
                raise SystemExit("release %s: %s is not in manifest.json" % (TAG, slug))
            tris, required = glb_triangles(b)
            if tris != manifest[slug]["faces"]:
                raise SystemExit("%s: %d triangles, the manifest says %d"
                                 % (name, tris, manifest[slug]["faces"]))
            if set(required) - {"KHR_mesh_quantization"}:
                raise SystemExit("%s requires %s, which board_look cannot read"
                                 % (name, sorted(required)))
            files[slug] = b
    return files, manifest


def record_of(files, manifest):
    return {
        "generated_by": "projects/vendor_renders.py",
        "release": {"repo": REPO, "tag": TAG, "asset": ASSET,
                    "asset_sha256": ASSET_SHA256, "variant": VARIANT},
        "units": "m",
        "origin": "footprint centre, shell bottom on y=0, outer (board-edge) "
                  "face toward -z; +y up",
        "files": {slug: {"file": slug + ".glb", "sha256": sha256_bytes(b),
                         "bytes": len(b), "faces": manifest[slug]["faces"],
                         "size_mm": manifest[slug]["size_mm"]}
                  for slug, b in sorted(files.items())},
    }


def source_of(slug):
    return "%s@%s %s/%s.glb" % (REPO, TAG, VARIANT, slug)


def problems(models=MODELS):
    """Why models/glb is not the recorded release; empty when it is."""
    out = []
    glb = os.path.join(models, "glb")
    try:
        with open(os.path.join(glb, RECORD), encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError) as exc:
        return ["no readable %s: %s" % (RECORD, exc)]
    rel = rec.get("release") or {}
    if (rel.get("tag"), rel.get("asset_sha256"), rel.get("variant")) != (TAG, ASSET_SHA256, VARIANT):
        out.append("%s is for %s, this script for %s" % (RECORD, rel.get("tag"), TAG))
    if sorted(rec.get("files") or {}) != sorted(SLUGS):
        out.append("%s lists other slugs than SLUGS" % RECORD)
    for slug, f in sorted((rec.get("files") or {}).items()):
        p = os.path.join(glb, f["file"])
        if not os.path.isfile(p):
            out.append("%s is missing" % f["file"])
        elif sha256_file(p) != f["sha256"]:
            out.append("%s is not the release's file" % f["file"])
    try:
        with open(os.path.join(models, "SIMREADY.json"), encoding="utf-8") as fh:
            sim = json.load(fh)
    except (OSError, ValueError) as exc:
        return out + ["no readable SIMREADY.json: %s" % exc]
    if sim.get("renders") != "%s@%s" % (REPO, TAG):
        out.append("SIMREADY.json names %s" % sim.get("renders"))
    for name, m in sorted(sim["modules"].items()):
        slug = m["glb"][:-4]
        if m.get("derived"):
            if slug in (rec.get("files") or {}):
                out.append("%s is derived but its GLB is a release file" % name)
            continue
        f = (rec.get("files") or {}).get(slug)
        if f is None:
            out.append("%s: %s is not a vendored release file" % (name, m["glb"]))
        elif m["glb_sha256"] != f["sha256"] or m["visual_source"] != source_of(slug):
            out.append("SIMREADY.json is stale for %s" % name)
    return out


def vendor(zip_path, models=MODELS):
    files, manifest = read_release(zip_path)
    glb = os.path.join(models, "glb")
    changed = []
    for slug, b in sorted(files.items()):
        dst = os.path.join(glb, slug + ".glb")
        old = sha256_file(dst) if os.path.isfile(dst) else None
        if old != sha256_bytes(b):
            with open(dst, "wb") as fh:
                fh.write(b)
            changed.append(slug)
    rec = record_of(files, manifest)
    with open(os.path.join(glb, RECORD), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, sort_keys=True)
        fh.write("\n")
    sim_path = os.path.join(models, "SIMREADY.json")
    with open(sim_path, encoding="utf-8") as fh:
        sim = json.load(fh)
    sim["renders"] = "%s@%s" % (REPO, TAG)
    for name, m in sim["modules"].items():
        slug = m["glb"][:-4]
        if not m.get("derived") and slug in rec["files"]:
            m["glb_sha256"] = rec["files"][slug]["sha256"]
            m["visual_source"] = source_of(slug)
    with open(sim_path, "w", encoding="utf-8") as fh:
        json.dump(sim, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--zip", help="the release asset %s of %s" % (ASSET, TAG))
    ap.add_argument("--check", action="store_true", help="verify models/glb; write nothing")
    ap.add_argument("--models", default=MODELS, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.check == bool(a.zip):
        ap.error("give --zip FILE or --check")
    if a.zip:
        changed = vendor(a.zip, a.models)
        print("VENDORED %s: %d files, changed: %s"
              % (TAG, len(SLUGS), ", ".join(changed) or "none"))
    bad = problems(a.models)
    for b in bad:
        print("VENDOR_BAD %s" % b)
    if not bad:
        print("VENDOR_OK %s (%d files)" % (TAG, len(SLUGS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
