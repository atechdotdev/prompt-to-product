#!/usr/bin/env bash
#
# publish_release.sh — upload a built Prompt2Product release to GitHub Releases
# (ADR-006). DRY RUN BY DEFAULT: it checks the files and prints the exact
# commands, and changes nothing anywhere.
#
#   branding/publish_release.sh [--dist DIR]            # dry run
#   branding/publish_release.sh [--dist DIR] --execute  # really publish
#
# --execute additionally requires ATECH_PUBLISH_CONFIRM to equal the target
# repository ("atechdotdev/prompt-to-product"), so a stray flag cannot publish.
# Publishing is an OUTWARD action: the owner decides when, and to which repo.
# This is the public repository. This script never creates a repository.
#
# What it checks before printing or running anything:
#   - dist/Prompt2Product-<VERSION>-x86_64.AppImage exists and is not a stub
#   - SHA256SUMS lists it (and the .zsync when present) and `sha256sum -c` passes
#   - the tag v<VERSION> is the root VERSION file's value
#   - latest.json can be built for the files it uploads (branding/latest_json.py,
#     the same way as release.yml), and it passes latest_json.py --check
#
# The release is published as the LATEST release, never a prerelease: the
# app's update check and the download page read
# /releases/latest/download/latest.json, and GitHub's "latest" skips
# prereleases. --execute writes latest.json into DIST and adds it to
# SHA256SUMS before it uploads; a dry run writes nothing.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$HERE/.." && pwd)"
GH_REPO="atechdotdev/prompt-to-product"
DIST="$REPO_DIR/dist"
EXECUTE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dist)    DIST="$2"; shift 2 ;;
    --execute) EXECUTE=1; shift ;;
    -h|--help) sed -n '2,26p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
fail() { echo "FAIL: $*" >&2; exit 1; }

VERSION="$(python3 "$HERE/release_meta.py" version)" || fail "VERSION is not valid"
IMG="$(python3 "$HERE/release_meta.py" outname x86_64)"
TAG="v$VERSION"
[[ -f "$DIST/$IMG" ]] || fail "$DIST/$IMG not found (build it first)"
# A real AppImage is an ELF with the AppImage type-2 magic 'AI\x02' at offset 8.
MAGIC="$(od -An -tx1 -j8 -N3 "$DIST/$IMG" | tr -d ' \n')"
[[ "$MAGIC" == "414902" ]] || fail "$IMG is not a type-2 AppImage (magic '$MAGIC'); a stub or a broken repack"
[[ -f "$DIST/SHA256SUMS" ]] || fail "$DIST/SHA256SUMS missing"
grep -q "  $IMG\$" "$DIST/SHA256SUMS" || fail "SHA256SUMS does not list $IMG"
( cd "$DIST" && sha256sum -c --quiet SHA256SUMS ) || fail "SHA256SUMS does not match the files"

# latest.json lists only what this script uploads (the AppImage), so it is
# built in a scratch folder that holds a link to the AppImage alone; a disk
# image lying in DIST would otherwise be listed but never uploaded.
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
ln -s "$DIST/$IMG" "$STAGE/$IMG"
grep -v "  latest\.json\$" "$DIST/SHA256SUMS" > "$STAGE/SHA256SUMS" || true
DATE="$(git -C "$REPO_DIR" log -1 --format=%cs 2>/dev/null || date -u +%F)"
python3 "$HERE/latest_json.py" --dir "$STAGE" --sums "$STAGE/SHA256SUMS" --tag "$TAG" \
  --repo "$GH_REPO" --date "$DATE" -o "$STAGE/latest.json" >/dev/null \
  || fail "latest.json could not be built"
python3 "$HERE/latest_json.py" --check "$STAGE/latest.json" --dir "$STAGE" >/dev/null \
  || fail "latest.json does not match the files"
( cd "$STAGE" && sha256sum latest.json >> SHA256SUMS )

FILES=("$DIST/$IMG" "$DIST/SHA256SUMS" "$DIST/latest.json")
[[ -f "$DIST/$IMG.zsync" ]] && FILES+=("$DIST/$IMG.zsync")

NOTES="Prompt2Product $VERSION (preview), Linux x86_64 AppImage.

Built on unmodified FreeCAD 1.1.3. Atech's code: GPL-3.0-or-later (credit Atech and FreeCAD). Atech
module models: CC BY-NC 4.0. Not endorsed by or affiliated with the FreeCAD
project. Verify the download with: sha256sum -c SHA256SUMS --ignore-missing
latest.json lists every file with its size and sha256 (the download page and the app read it)."

CMD=(gh release create "$TAG" --repo "$GH_REPO" --title "Prompt2Product $VERSION"
     --latest --notes "$NOTES" "${FILES[@]}")

echo "release      $GH_REPO $TAG (latest release, not a prerelease)"
for f in "${FILES[@]}"; do
  if [[ -f "$f" && "$f" != "$DIST/latest.json" && "$f" != "$DIST/SHA256SUMS" ]]; then
    echo "asset        $(basename "$f")  $(du -h "$f" | cut -f1)"
  else
    echo "asset        $(basename "$f")  (written by --execute)"
  fi
done
echo "latest.json  $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("version %s, %s" % (d["version"], ", ".join(a["name"] for a in d["assets"])))' "$STAGE/latest.json")"
echo "command      $(printf '%q ' "${CMD[@]}")"

if [[ "$EXECUTE" != 1 ]]; then
  echo "DRY RUN: nothing was published and nothing was written. Re-run with"
  echo "--execute and ATECH_PUBLISH_CONFIRM=$GH_REPO once the owner has said so."
  exit 0
fi
[[ "${ATECH_PUBLISH_CONFIRM:-}" == "$GH_REPO" ]] \
  || fail "--execute needs ATECH_PUBLISH_CONFIRM=$GH_REPO"
command -v gh >/dev/null 2>&1 || fail "gh (GitHub CLI) not installed"
install -m 0644 "$STAGE/latest.json" "$DIST/latest.json"
install -m 0644 "$STAGE/SHA256SUMS" "$DIST/SHA256SUMS"
( cd "$DIST" && sha256sum -c --quiet SHA256SUMS ) || fail "SHA256SUMS does not match after adding latest.json"
python3 "$HERE/latest_json.py" --check "$DIST/latest.json" --against-sums "$DIST/SHA256SUMS" >/dev/null \
  || fail "latest.json does not match SHA256SUMS"
"${CMD[@]}"
echo "published $GH_REPO $TAG"
