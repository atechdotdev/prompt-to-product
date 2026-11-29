#!/usr/bin/env python3
"""Fetch and unpack the pinned extras the Linux app bundles (R1530).

Today one extra: manifold3d (mesh booleans for the agent kit's atech_mesh).
Each wheel is pinned in extras.lock (platform, URL, sha256, size). This
script downloads the wheel for one platform into a cache, refuses any
sha256 or size mismatch, and unpacks ONLY:

    the top-level manifold3d*.so and manifold3d.pyi -> <dest>/manifold3d/
    *.dist-info/licenses/LICENSE                     -> <dest>/LICENSE.manifold3d

then writes <dest>/MANIFEST.sha256 (sha256sum format) and prints
EXTRAS_OK=<number of files>. Nothing else in the wheel is ever written.

    python3 branding/fetch_extras.py --platform linux-x86_64 --into DEST
            [--cache DIR] [--offline] [--lock FILE]
    python3 branding/fetch_extras.py --verify DEST

--cache     where wheels are kept (default: $ATECH_EXTRAS_CACHE, else
            dist/extras/cache/ in this checkout, which git ignores)
--offline   use only the cache, never the network
--verify    re-hash an unpacked tree against its MANIFEST.sha256; a missing,
            changed or extra file fails (exit 1)

Exit status: 0 ok, 1 a refused download or a failed verify, 2 a usage
error or a platform with no pinned wheel. Standard library only.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LOCK = os.path.join(HERE, "extras.lock")
MANIFEST = "MANIFEST.sha256"
LICENSE_NAME = "LICENSE.manifold3d"
PKG_DIR = "manifold3d"
_SO = re.compile(r"^manifold3d[^/]*\.so$")
_PYI = "manifold3d.pyi"
_LICENSE = re.compile(r"^[^/]+\.dist-info/licenses/LICENSE$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class FetchError(Exception):
    pass


def read_lock(path=LOCK):
    """[{"platform", "url", "sha256", "size"}] from the lock file."""
    out = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            bits = line.split()
            if len(bits) != 4 or not _HEX64.match(bits[2]) or not bits[3].isdigit():
                raise FetchError("%s line %d: want 'platform url sha256 size'" % (path, n))
            out.append({"platform": bits[0], "url": bits[1],
                        "sha256": bits[2], "size": int(bits[3])})
    return out


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _matches(path, entry):
    return (os.path.isfile(path) and os.path.getsize(path) == entry["size"]
            and sha256_file(path) == entry["sha256"])


def wheel_name(entry):
    return entry["url"].rstrip("/").rsplit("/", 1)[-1]


def fetch(entry, cache, offline=False):
    """The cached wheel for `entry`, downloaded when absent; FetchError on a
    hash or size mismatch (a bad cached copy is removed first)."""
    os.makedirs(cache, exist_ok=True)
    dst = os.path.join(cache, wheel_name(entry))
    if os.path.exists(dst):
        if _matches(dst, entry):
            return dst
        os.unlink(dst)
        if offline:
            raise FetchError("the cached %s does not match its pin (removed)"
                             % wheel_name(entry))
    if offline:
        raise FetchError("%s is not in the cache %s (--offline)" % (wheel_name(entry), cache))
    import urllib.request
    part = dst + ".part"
    with urllib.request.urlopen(entry["url"], timeout=60) as r, open(part, "wb") as fh:
        got = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            got += len(chunk)
            if got > entry["size"]:
                break
            fh.write(chunk)
    if not _matches(part, entry):
        size = os.path.getsize(part)
        digest = sha256_file(part)
        os.unlink(part)
        raise FetchError("refused %s: got %d bytes sha256 %s, pinned %d bytes sha256 %s"
                         % (wheel_name(entry), size, digest, entry["size"], entry["sha256"]))
    os.replace(part, dst)
    return dst


def _pick(names):
    """{zip member: path relative to dest} for exactly what we ship."""
    out = {}
    for n in names:
        if "/" not in n and (_SO.match(n) or n == _PYI):
            out[n] = PKG_DIR + "/" + n
        elif _LICENSE.match(n):
            out[n] = LICENSE_NAME
    if not any(v.endswith(".so") for v in out.values()):
        raise FetchError("the wheel has no top-level manifold3d .so")
    if LICENSE_NAME not in out.values():
        raise FetchError("the wheel has no dist-info licence")
    return out


def unpack(wheel, dest):
    """Unpack the picked members of `wheel` into `dest`; returns the list of
    relative paths written (MANIFEST.sha256 not counted)."""
    with zipfile.ZipFile(wheel) as z:
        picks = _pick(z.namelist())
        os.makedirs(dest, exist_ok=True)
        # Only what this script owns is replaced: the folder and two files.
        shutil.rmtree(os.path.join(dest, PKG_DIR), ignore_errors=True)
        for own in (LICENSE_NAME, MANIFEST):
            p = os.path.join(dest, own)
            if os.path.lexists(p):
                os.unlink(p)
        os.makedirs(os.path.join(dest, PKG_DIR))
        written = []
        for member, rel in sorted(picks.items(), key=lambda kv: kv[1]):
            out = os.path.join(dest, *rel.split("/"))
            with z.open(member) as src, open(out, "wb") as fh:
                shutil.copyfileobj(src, fh)
            os.chmod(out, 0o755 if rel.endswith(".so") else 0o644)
            written.append(rel)
    with open(os.path.join(dest, MANIFEST), "w", encoding="utf-8") as fh:
        for rel in written:
            fh.write("%s  %s\n" % (sha256_file(os.path.join(dest, *rel.split("/"))), rel))
    return written


def verify(dest):
    """(ok, problems) for an unpacked tree against its manifest."""
    mpath = os.path.join(dest, MANIFEST)
    try:
        with open(mpath, encoding="utf-8") as fh:
            lines = [ln.rstrip("\n") for ln in fh if ln.strip()]
    except OSError:
        return False, ["no %s" % MANIFEST]
    problems, listed = [], set()
    for ln in lines:
        m = re.match(r"^([0-9a-f]{64})  (\S+)$", ln)
        if not m or m.group(2).startswith("/") or ".." in m.group(2).split("/"):
            problems.append("bad manifest line: %r" % ln)
            continue
        rel = m.group(2)
        listed.add(rel)
        p = os.path.join(dest, *rel.split("/"))
        if not os.path.isfile(p):
            problems.append("missing %s" % rel)
        elif sha256_file(p) != m.group(1):
            problems.append("changed %s" % rel)
    for dp, _dns, fns in os.walk(dest):
        for f in fns:
            rel = os.path.relpath(os.path.join(dp, f), dest).replace(os.sep, "/")
            if rel != MANIFEST and rel not in listed:
                problems.append("not in the manifest: %s" % rel)
    return not problems and bool(listed), problems


def default_cache():
    env = (os.environ.get("ATECH_EXTRAS_CACHE") or "").strip()
    return os.path.abspath(env) if env else os.path.join(REPO, "dist", "extras", "cache")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--platform")
    ap.add_argument("--into")
    ap.add_argument("--cache")
    ap.add_argument("--lock", default=LOCK)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--verify", metavar="DIR")
    a = ap.parse_args(argv)
    if a.verify:
        ok, problems = verify(a.verify)
        for p in problems:
            print("EXTRAS_VERIFY_PROBLEM=%s" % p)
        print("EXTRAS_VERIFY=%s" % ("OK" if ok else "FAIL"))
        return 0 if ok else 1
    if not a.platform or not a.into:
        print("usage: fetch_extras.py --platform P --into DIR | --verify DIR", file=sys.stderr)
        return 2
    try:
        entries = [e for e in read_lock(a.lock) if e["platform"] == a.platform]
    except (OSError, FetchError) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 2
    if not entries:
        print("no pinned wheel for %s" % a.platform, file=sys.stderr)
        return 2
    cache = os.path.abspath(a.cache) if a.cache else default_cache()
    n = 0
    try:
        for e in entries:
            wheel = fetch(e, cache, offline=a.offline)
            n += len(unpack(wheel, a.into))
            m = re.match(r"^manifold3d-([^-]+)-", wheel_name(e))
            if m:
                print("EXTRAS_VERSION=manifold3d %s" % m.group(1))
    except (OSError, FetchError, zipfile.BadZipFile) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 1
    ok, problems = verify(a.into)
    if not ok:
        print("FAIL: the unpacked tree does not match its manifest: %s"
              % "; ".join(problems), file=sys.stderr)
        return 1
    print("EXTRAS_OK=%d" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
