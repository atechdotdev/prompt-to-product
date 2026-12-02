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
python3 branding/tests/test_publish_release.py    # prints PUBLISH_RELEASE_TESTS_OK
python3 branding/tests/test_no_leftovers.py       # prints NO_LEFTOVERS_TESTS_OK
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

The app's update check and the download page see only the release that
GitHub marks as "Latest". GitHub never marks a draft or a prerelease as
"Latest". So the new release must be published (not a draft), must not be a
prerelease, must carry `latest.json`, and must be the one with the "Latest"
label on the Releases page.

### Publishing by hand instead

`branding/publish_release.sh` publishes a release from a build on your own
computer. It builds `latest.json` with `branding/latest_json.py` the same way
the CI release does, checks it, adds it to `SHA256SUMS` and uploads it with the
AppImage. It publishes the release as the latest release, never as a
prerelease. Run it once without `--execute` and read what it prints.

A release made this way has only the Linux AppImage. The CI build does not
add the Mac disk images to a release that already exists, so Mac users get no
file from it. Use the tag and the CI draft (steps 2 to 5) when the release
must reach Mac users.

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

- [ ] **The setup check from a terminal** (packaging). Run
  `/Applications/Prompt2Product.app/Contents/Resources/bin/prompt2product-doctor`
  and the same with `--json`. It must find the bundle's python (`python3`,
  then `python`), print the setup check and exit 0 or 1. Then
  `codesign --verify --deep --strict /Applications/Prompt2Product.app` must
  still pass. Check the last line `install.sh` prints on macOS: it names the
  same path.
- [ ] **Opening a terminal from the app** (packaging). In the setup window,
  "Open a terminal" on the sign-in page opens Terminal.app with the command
  (a `.command` file, no Automation permission asked). Only the file's
  content was tested on Linux.
- [ ] **The setup window on a new user account** (packaging). "Install it for
  me" installs Claude Code inside the window, the sign-in finishes in the
  window, and afterwards the chat shows no "not installed" or "sign in"
  notice. The install was measured only in a Linux container.
- [ ] **manifold3d** (Gustav, mesh tools). The extras need to be signed before
  the outer sign, and notarization tested with them. Until then they are not
  bundled on macOS.
- [ ] **Strength tools** (Gustav). verify_tree's two rows `strength tools: ccx`
  and `strength tools: gmsh`: say whether both are in the bundle and whether
  Fem imports without a window. Until checked, verify_tree shows them as
  absent on macOS.
- [ ] **Fonts** (UI). Open Settings and the Home page. The log has no
  "Inter styles missing" line, and headings are semibold, not regular (the
  font grouping under CoreText). The fonts come with the addon, in
  `Contents/Resources/Mod/AcadAgent/acadagent/fonts/`, and `style.py`
  (`load_fonts`) loads them when the app starts. build_macos.sh has no
  font step of its own.
- [ ] **Style fonts** (Style). verify_tree prints `style fonts  8 of 8 found`.
  The style font keys are not verified on macOS.
- [ ] **Finder and the key names** (UI). The menus say "Show in Finder", and
  shortcuts show the ⌘ key. Both were checked only with the platform faked
  on Linux.
- [ ] **The sidebar on macOS** (UI). The sidebar's head with the macOS window
  chrome: the brand row is not squeezed at 300, 340 and 380 px. Checked only
  offscreen with Linux fonts.
