# Release checklist

Follow these steps for every release, in order. Tick each one. If a step
fails, stop and fix it before you go on.

## 1. Before the tag

- `VERSION` has the new version (one line, like `0.1.4`).
- `CHANGELOG.md` has a section for it.
- These pass on your computer:

```bash
python3 branding/tests/test_repo_urls.py
python3 branding/tests/test_latest_json.py        # prints LATEST_JSON_TESTS_OK
python3 branding/tests/test_release_meta.py
bash branding/tests/test_install.sh
node --test site/download/tests/download.test.js  # name the file, not the folder
```

- The addon test `test_version_r1450` passes (run it from
  `addon/AcadAgent/tests` with the built python, like the other addon tests).

## 2. Tag and push

```bash
git tag vX.Y.Z
git push origin vX.Y.Z
```

Wait for the three build jobs (Linux, Mac with Apple silicon, Mac with Intel).

Read both macOS logs. Each prints a line `notarization: accepted` or
`notarization: skipped`. Ship only with "accepted" on both, or decide on
purpose to ship with "skipped". With "skipped", Gatekeeper blocks a disk image
downloaded in a browser, and the download page tells Mac users to use the
terminal installer.

## 3. Check the draft release

The draft must hold: the AppImage, both disk images, `SHA256SUMS`,
`latest.json` and GitHub's source archives. No `.notary` files.

Check `latest.json` without downloading the large files:

```bash
gh release download vX.Y.Z -p latest.json -p SHA256SUMS
python3 branding/latest_json.py --check latest.json --against-sums SHA256SUMS
```

It must print "matches". Open `latest.json` and read it once: the version,
the date, and `notarized` on both disk images.

## 4. Try it on real computers

- A new macOS user account: download the disk image in Safari and open it.
  When it is notarized, macOS shows no warning.
- An Ubuntu 24.04 live session: download the AppImage, allow it to run,
  double-click it. The app offers "Add to applications menu". Then try the
  one-line terminal installer as well.
- In the app: the setup assistant installs Claude Code and signs in.
- `prompt2product --doctor` exits 0.

## 5. Publish

Un-draft the release. Do NOT mark it as a prerelease: the download page and
the app read only the latest full release.

Then check that the stable link shows the new version:

```bash
curl -sL https://github.com/atechdotdev/prompt-to-product/releases/latest/download/latest.json
```

## 6. The website download page

NOT LIVE this round. atech.dev/download answers 404. The folder
`site/download/` in this repository is a tested reference for the website
team.

Owner task: "Website team: port site/download/ to atech.dev/download (see
site/download/README.md)."

Until it is live, the README's Download link, the app's update notice and
this checklist all point at
https://github.com/atechdotdev/prompt-to-product/releases/latest

When it is live: open it and check it shows the new version (it may take up
to 10 minutes). Then switch the README's Download link to it in the same
release.

## 7. Owner decisions to confirm for each release

- The notarization secrets are set (`APPLE_ID`, `APPLE_TEAM_ID`,
  `APPLE_APP_PASSWORD`, and the Developer ID secrets).
- The AppImage update channel (`.zsync`) is on or off on purpose: the
  repository variable `ATECH_UPDATE_INFO`.
- The release is marked as the latest release.

## 8. Later, not this round (Mac disk image)

- A window layout and background for the disk image, made with dmgbuild.
- A smaller compression. Ours is UDZO (zlib), 816 MB for Apple silicon.
  FreeCAD's own disk image is UDBZ, 650 MB.

Both need a Mac to test.

## 9. macOS items that landed untested

These were written on Linux and never run on a Mac. For each one: build on a
Mac, run it once, tick it.

<!-- One line per item, added from the other work packages' hand-overs. -->
