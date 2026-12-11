#!/usr/bin/env python3
"""latest.json for a release: what the download page and the app read (R1455).

One small JSON file, uploaded as a release asset next to SHA256SUMS. GitHub
serves the newest published release (never a draft, never a prerelease) at
one stable URL:

    https://github.com/atechdotdev/prompt-to-product/releases/latest/download/latest.json

It names every file of the release with its size and sha256. Both values are
MEASURED from the files in --dir and cross-checked against SHA256SUMS; when
the two disagree the script fails and writes nothing.

    python3 branding/latest_json.py --dir DIR [--sums DIR/SHA256SUMS] [--repo OWNER/NAME]
            [--tag vX.Y.Z] [--date YYYY-MM-DD] [--prerelease] [--page-url URL] -o DIR/latest.json
    python3 branding/latest_json.py --check FILE --dir DIR                 # re-measure every listed file
    python3 branding/latest_json.py --check FILE --against-sums SHA256SUMS  # no binaries needed

Without --sums, DIR/SHA256SUMS is used when it exists.
A dmg's notarization comes from a marker file <name>.notary next to it
(release.yml writes "accepted" or "skipped"); without one it is null (not known).

Exit codes: 0 written or check passed, 1 a problem (one per line), 2 usage error.
Standard library only, python 3.9 or later.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import release_meta  # noqa: E402

REPO = "atechdotdev/prompt-to-product"           # the one constant (C1)
SCHEMA = 1
PRODUCT = "Prompt2Product"
LABELS = {("macos", "arm64"): "Mac with Apple silicon",
          ("macos", "x86_64"): "Mac with an Intel processor",
          ("linux", "x86_64"): "Linux (x86_64)"}
ORDER = [("macos", "arm64"), ("macos", "x86_64"), ("linux", "x86_64")]
KINDS = {"macos": "dmg", "linux": "appimage"}
REQUIRES = {
    "macos": "macOS 11 or later",
    "linux": "Linux on a 64-bit Intel or AMD processor (x86_64), with a desktop",
    "agent": "an AI engine such as Claude Code (a Claude plan, or an Anthropic Console account that pays per use)",
}
NOTARY = {"accepted": True, "skipped": False}

_V = r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.]+)?"
_DMG = re.compile(r"^%s-(%s)-macOS-(arm64|x86_64)\.dmg$" % (release_meta.FILE_STEM, _V))
_APPIMAGE = re.compile(r"^%s-(%s)-(x86_64)\.AppImage$" % (release_meta.FILE_STEM, _V))
_VERSION = re.compile(r"^%s$" % _V)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HEX = re.compile(r"^[0-9a-f]{64}$")
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def classify(name):
    """(os, arch, kind, version) for a release binary's file name, else None.

    The patterns are release_meta.dmg_name and release_meta.out_name. Anything
    else (the .zsync, SHA256SUMS, a .notary marker) is not an asset."""
    m = _DMG.match(name)
    if m:
        return ("macos", m.group(2), "dmg", m.group(1))
    m = _APPIMAGE.match(name)
    if m:
        return ("linux", m.group(2), "appimage", m.group(1))
    return None


def read_sums(path):
    """name -> sha256 from a sha256sum file; the binary "*name" form is accepted."""
    out = {}
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            m = re.match(r"^([0-9a-fA-F]{64}) [ *](.+)$", line)
            if not m:
                raise ValueError("%s line %d is not '<sha256>  <name>': %r"
                                 % (os.path.basename(path), n, line))
            out[m.group(2)] = m.group(1).lower()
    return out


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sums_dict(sums):
    if sums is None or isinstance(sums, dict):
        return sums
    return read_sums(sums)


def _notarized(path):
    marker = path + ".notary"
    if not os.path.exists(marker):
        return None
    with open(marker, encoding="utf-8") as fh:
        word = fh.read().strip()
    if word not in NOTARY:
        raise ValueError("%s says %r, expected accepted or skipped"
                         % (os.path.basename(marker), word))
    return NOTARY[word]


def _urls(repo, tag):
    gh = "https://github.com/%s" % repo
    return {
        "page": "%s/releases/tag/%s" % (gh, tag),
        "notes": "%s/blob/%s/CHANGELOG.md" % (gh, tag),
        "asset": "%s/releases/download/%s/" % (gh, tag),
        "install": ("curl -fsSL https://raw.githubusercontent.com/%s/main/install.sh | bash"
                    % repo),
    }


def build(dir, *, version=None, repo=REPO, tag=None, date=None, prerelease=False,
          sums=None, page_url=None):
    """The latest.json object (schema 1) for the release files in `dir`."""
    if version is None:
        version = release_meta.read_version()
    if not _VERSION.match(version):
        raise ValueError("bad version %r" % version)
    if tag is None:
        tag = "v" + version
    if tag != "v" + version:
        raise ValueError("tag %s does not match version %s" % (tag, version))
    if not _REPO.match(repo or ""):
        raise ValueError("bad repository %r (want owner/name)" % repo)
    if date is None:
        date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    if not _DATE.match(date):
        raise ValueError("bad date %r (want YYYY-MM-DD)" % date)
    sums = _sums_dict(sums)
    urls = _urls(repo, tag)

    found = {}
    for name in sorted(os.listdir(dir)):
        path = os.path.join(dir, name)
        c = classify(name)
        if c is None or not os.path.isfile(path):
            continue
        os_, arch, kind, v = c
        if v != version:
            raise ValueError("%s is version %s, expected %s" % (name, v, version))
        sha = sha256_file(path)
        if sums is not None:
            if name not in sums:
                raise ValueError("%s is not listed in SHA256SUMS" % name)
            if sums[name] != sha:
                raise ValueError("%s: measured sha256 %s, SHA256SUMS says %s"
                                 % (name, sha, sums[name]))
        asset = {"os": os_, "arch": arch, "kind": kind, "label": LABELS[(os_, arch)],
                 "name": name, "url": urls["asset"] + name,
                 "size": os.path.getsize(path), "sha256": sha}
        if kind == "dmg":
            asset["notarized"] = _notarized(path)
        found[(os_, arch)] = asset
    if not found:
        raise ValueError("no release files in %s (want %s or %s)"
                         % (dir, release_meta.dmg_name(version, "arm64"),
                            release_meta.out_name(version)))

    doc = {
        "schema": SCHEMA,
        "product": PRODUCT,
        "version": version,
        "tag": tag,
        "date": date,
        "prerelease": bool(prerelease),
        "repo": repo,
        "page_url": page_url or urls["page"],
        "notes_url": urls["notes"],
        "install": {"unix": urls["install"]},
        "requires": dict(REQUIRES),
        "assets": [found[k] for k in ORDER if k in found],
    }
    problems = validate(doc)
    if problems:
        raise ValueError("; ".join(problems))
    return doc


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def validate(doc):
    """Every way `doc` is not a schema-1 latest.json; [] = valid."""
    if not isinstance(doc, dict):
        return ["not a JSON object"]
    p = []
    if doc.get("schema") != SCHEMA:
        p.append("schema is %r, expected %d" % (doc.get("schema"), SCHEMA))
        return p
    if doc.get("product") != PRODUCT:
        p.append("product is %r, expected %s" % (doc.get("product"), PRODUCT))
    version = doc.get("version")
    if not isinstance(version, str) or not _VERSION.match(version):
        p.append("version %r is not like 1.2.3" % (version,))
        version = None
    tag = doc.get("tag")
    if version and tag != "v" + version:
        p.append("tag %r does not match version %s" % (tag, version))
    if not isinstance(doc.get("date"), str) or not _DATE.match(doc["date"]):
        p.append("date %r is not YYYY-MM-DD" % (doc.get("date"),))
    if not isinstance(doc.get("prerelease"), bool):
        p.append("prerelease is not true or false")
    repo = doc.get("repo")
    if not isinstance(repo, str) or not _REPO.match(repo):
        p.append("repo %r is not owner/name" % (repo,))
        repo = None
    for key in ("page_url", "notes_url"):
        v = doc.get(key)
        if not isinstance(v, str) or not v.startswith("https://"):
            p.append("%s %r is not an https link" % (key, v))
    inst = doc.get("install")
    if not isinstance(inst, dict) or not isinstance(inst.get("unix"), str) \
            or "install.sh" not in inst["unix"]:
        p.append("install.unix is missing")
    req = doc.get("requires")
    if not isinstance(req, dict) or any(not isinstance(req.get(k), str) for k in REQUIRES):
        p.append("requires must name %s" % ", ".join(REQUIRES))
    assets = doc.get("assets")
    if not isinstance(assets, list) or not assets:
        p.append("assets is empty")
        return p
    keys = []
    for i, a in enumerate(assets):
        where = "asset %d" % i
        if not isinstance(a, dict):
            p.append("%s is not an object" % where)
            continue
        name = a.get("name")
        where = "asset %s" % name
        c = classify(name) if isinstance(name, str) else None
        if c is None:
            p.append("%s: name is not a release file name" % where)
            continue
        os_, arch, kind, v = c
        if (a.get("os"), a.get("arch"), a.get("kind")) != (os_, arch, kind):
            p.append("%s: os/arch/kind %r do not match the name"
                     % (where, (a.get("os"), a.get("arch"), a.get("kind"))))
        if version and v != version:
            p.append("%s is version %s, expected %s" % (where, v, version))
        if a.get("label") != LABELS[(os_, arch)]:
            p.append("%s: label %r, expected %r" % (where, a.get("label"), LABELS[(os_, arch)]))
        url = a.get("url")
        if repo and version and url != _urls(repo, "v" + version)["asset"] + name:
            p.append("%s: url %r is not this release's download link" % (where, url))
        if not _is_int(a.get("size")) or a["size"] <= 0:
            p.append("%s: size %r is not a positive whole number" % (where, a.get("size")))
        if not isinstance(a.get("sha256"), str) or not _HEX.match(a["sha256"]):
            p.append("%s: sha256 is not 64 lowercase hex digits" % where)
        if kind == "dmg":
            if "notarized" not in a or a["notarized"] not in (True, False, None):
                p.append("%s: notarized must be true, false or null" % where)
        elif "notarized" in a:
            p.append("%s: notarized belongs to disk images only" % where)
        keys.append((os_, arch))
    if len(set(keys)) != len(keys):
        p.append("an asset is listed twice")
    elif keys != [k for k in ORDER if k in keys]:
        p.append("assets are not in the fixed order (macos arm64, macos x86_64, linux x86_64)")
    return p


def _assets(doc):
    return [a for a in (doc.get("assets") or []) if isinstance(a, dict)]


def check_files(doc, dir):
    """Re-measure every listed file in `dir`: problems, [] = all match."""
    p = []
    for a in _assets(doc):
        name = a.get("name")
        path = os.path.join(dir, str(name))
        if not os.path.isfile(path):
            p.append("%s: file not found in %s" % (name, dir))
            continue
        size = os.path.getsize(path)
        if size != a.get("size"):
            p.append("%s: size is %d, latest.json says %r" % (name, size, a.get("size")))
        sha = sha256_file(path)
        if sha != a.get("sha256"):
            p.append("%s: sha256 is %s, latest.json says %s" % (name, sha, a.get("sha256")))
    return p


def check_against_sums(doc, sums):
    """Every listed file is in SHA256SUMS with the same sha256."""
    sums = _sums_dict(sums)
    p = []
    for a in _assets(doc):
        name = a.get("name")
        if name not in sums:
            p.append("%s is not listed in SHA256SUMS" % name)
        elif sums[name] != a.get("sha256"):
            p.append("%s: SHA256SUMS says %s, latest.json says %s"
                     % (name, sums[name], a.get("sha256")))
    return p


def _write(path, doc):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def _fail(problems):
    for line in problems:
        print("latest_json: %s" % line, file=sys.stderr)
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="latest_json.py", description=__doc__.split("\n")[0])
    ap.add_argument("--dir")
    ap.add_argument("--sums")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--tag")
    ap.add_argument("--date")
    ap.add_argument("--prerelease", action="store_true")
    ap.add_argument("--page-url")
    ap.add_argument("-o", "--output")
    ap.add_argument("--check", metavar="FILE")
    ap.add_argument("--against-sums", metavar="SHA256SUMS")
    a = ap.parse_args(argv)

    if a.check:
        if bool(a.dir) == bool(a.against_sums) or a.output:
            ap.print_usage(sys.stderr)
            print("latest_json.py: --check needs exactly one of --dir or --against-sums",
                  file=sys.stderr)
            return 2
        try:
            with open(a.check, encoding="utf-8") as fh:
                doc = json.load(fh)
            problems = validate(doc)
            if not problems:
                problems = (check_files(doc, a.dir) if a.dir
                            else check_against_sums(doc, a.against_sums))
        except (OSError, ValueError) as e:
            problems = [str(e)]
        if problems:
            return _fail(problems)
        print("latest_json: %s matches (%d files)" % (a.check, len(doc["assets"])))
        return 0

    if not a.dir or not a.output or a.against_sums:
        ap.print_usage(sys.stderr)
        print("latest_json.py: writing needs --dir and -o", file=sys.stderr)
        return 2
    sums = a.sums
    if sums is None and os.path.isfile(os.path.join(a.dir, "SHA256SUMS")):
        sums = os.path.join(a.dir, "SHA256SUMS")
    try:
        doc = build(a.dir, repo=a.repo, tag=a.tag, date=a.date, prerelease=a.prerelease,
                    sums=sums, page_url=a.page_url)
        _write(a.output, doc)
    except (OSError, ValueError) as e:
        return _fail([str(e)])
    print("latest_json: wrote %s (version %s, %d files)"
          % (a.output, doc["version"], len(doc["assets"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
