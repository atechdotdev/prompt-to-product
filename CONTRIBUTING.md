# Contributing to Prompt2Product

Prompt2Product is FreeCAD 1.1.3 with the Atech design-agent workbench built
in. It ships as one Linux x86_64 AppImage. This guide covers how the
repository is laid out, how to build and test it, and the rules that keep
the build honest.

## What lives where

| path | what it is |
|---|---|
| `addon/AcadAgent/` | the workbench: chat panel, agent engines, build/apply, shell. Ships inside the image |
| `addon/AcadAgent/tests/` | the addon's tests. Never shipped |
| `branding/` | the distribution: `build_appimage.sh`, the build gate `verify_tree.py`, `branding.xml`, desktop and metainfo files, third-party notices, the vendored FreeCAD MCP bridge (`vendor/freecad-mcp/`, MIT) |
| `brand/` | brand generators: `tokens.py` (colours) and `tools/` (icons, stylesheets, theme parameters). Their output in `brand/assets/` is generated. Do not edit it by hand |
| `projects/` | the Atech module library readers bundled with the addon |
| `models/` | the Atech board and module meshes and `presets.yaml`. Licensed CC BY-NC 4.0, see `models/LICENSE.md` |
| `cockpit/fixtures/crane/` | the generator for the reference model the build bundles |
| `docs/ATECH_ASSEMBLY.md` | how Atech modules seat on a board |
| `VERSION` | the release version, read by the build and the release workflow |

## Setting up

You need Linux x86_64, Python 3.11 or newer, and git. To build the image you
also need `inkscape`, `patch`, and the Python packages `numpy`, `Pillow`,
`scipy` and `PyYAML`. `appimagetool`, `desktop-file-validate` and
`appstreamcli` are optional: without them the build skips that step and
reports it as CANNOT DETERMINE.

The build downloads the pinned FreeCAD 1.1.3 AppImage (about 820 MB) and
refuses any file whose sha256 differs from `branding/upstream.env`. You can
pass a copy you already have with `-i FILE`.

```bash
./branding/build_appimage.sh --tree-only
dist/build/squashfs-root/AppRun          # run the tree you just built
```

The module models come from `models/` in this repository. To use another
copy of the library, pass `--artifacts DIR` or set `ATECH_ARTIFACTS`. DIR can
be the folder holding `models/` or the `models/` folder itself.

The Linux build also bundles one pinned extra, `manifold3d` (mesh booleans
for the agent kit). `branding/fetch_extras.py` downloads the wheel named in
`branding/extras.lock`, refuses any file whose sha256 or size differs, and
unpacks only its library and licence. Wheels are kept in a cache:
`$ATECH_EXTRAS_CACHE`, else `dist/extras/cache/` (git ignores it). With a
filled cache, `--offline` never uses the network. macOS does not bundle it
yet.

The app's fonts (Inter and Geist Mono, SIL Open Font License) are checked in
under `addon/AcadAgent/acadagent/fonts/`, with their source and sha256 in
`fonts/SOURCES.json`. The build downloads no font. To change a font, replace
the file, update `SOURCES.json`, and run `tests/test_fonts_r1553.py` and
`branding/tests/test_third_party_fonts_r1553.py`.

## Running the checks

Plain Python, no FreeCAD needed. This is what CI runs (`.github/workflows/ci.yml`):

```bash
cd addon/AcadAgent/tests
python3 -m unittest -v test_claude_cli test_engine test_build_apply \
    test_client_parse test_eval_harness test_ws_chat_cli test_build_ws
cd -
python3 -m unittest -v addon/AcadAgent/tests/test_style_tokens.py
python3 branding/tests/test_overlay_sheet.py
bash brand/build.sh --check              # brand generators, verify only
```

The Qt tests need `PySide6-Essentials==6.8.3` and run offscreen:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -v \
    -s addon/AcadAgent/tests -p 'test_shell_*.py'
```

Tests that need FreeCAD's own `freecadcmd` skip without it. To run them,
build the tree first (`--tree-only` is enough): they look for
`dist/build/squashfs-root/usr/bin/freecadcmd`, and some accept another path
in `ATECH_FREECADCMD`. Set `ATECH_REQUIRE_FREECADCMD=1` to make them fail instead of skip. A skip is
reported as a skip and never counts as a pass.

The setup window, the doctor and their wiring into the app have their own
tests. They use a fake `claude`, a fake installer and a fake sign-in
(`tests/_setup_fixtures.py`), so nothing is installed and no browser opens.
`ATECH_UI_PROVIDERS=1` makes the parts of the app that add rows to Home,
Settings and the chat notices register on the offscreen platform too, as
they do in the app:

```bash
cd addon/AcadAgent/tests
QT_QPA_PLATFORM=offscreen ATECH_UI_PROVIDERS=1 python3 -m unittest -v \
    test_setup_check_r1460 test_doctor_r1461 test_setup_ui_r1470 \
    test_setup_chips_r1472 test_setup_wiring_r1480 test_fresh_user_r1481
```

`test_fresh_user_r1481` runs the doctor as a separate process and needs a
`freecadcmd` (`ATECH_FREECADCMD`, as above).

**The design-system lint is a ratchet.** `tests/test_style_lint_r1552.py`
counts colour literals, off-scale sizes, duplicate style rules and unknown
button variants in every UI module. A file's count may only go down. When
you fix some, the test prints the lower number: lower `BASELINE` to it in
the same commit. A new file starts at 0.

**Screenshots.** `tools/ui_shots/grab_ui.py OUT_DIR` runs the built app on
Qt's offscreen platform with a throwaway profile and saves a picture of
every surface, in light and dark and at each screen size, plus a manifest
with each widget's size, whether it fits the screen and its text boxes.
`tools/ui_shots/contrast.py IMG x0 y0 x1 y1` measures the contrast of one
text box (the manifest has the boxes). Add a window of your own with one file in
`tools/ui_shots/surfaces/` (see its README). Run it with
`ATECH_UI_PROVIDERS=1` to see the rows other parts add. It never opens a
window on your screen.

### On a Mac

The same tests run on macOS, plus `test_macos` (the macOS sandbox, the
orphan guard, the bundle identity) and the installer test:

```bash
cd addon/AcadAgent/tests
python3 -m unittest -v test_macos
cd -
bash branding/tests/test_install.sh      # install.sh end to end, throwaway HOME
```

`test_macos`'s live sandbox tests need a built app. They build a hostile
model.py through `sandbox.run()` and through `./check`, and require that
it can't list your home folder, reach the network or rewrite `./check`:

```bash
./branding/build_macos.sh --app-only --brand-from-repo
ATECH_FREECADCMD="$PWD/dist/build-macos-$(uname -m)/Prompt2Product.app/Contents/Resources/bin/freecadcmd" \
    python3 -m unittest -v addon/AcadAgent/tests/test_macos.py
```

Some Qt suites (`test_chat_robustness`, `test_ws_chat_panel`, rounds 5 and
11, one shell test) measure Linux-only things (`/proc`, DejaVu font metrics,
`PR_SET_PDEATHSIG`) and fail on macOS. They run in Linux CI.

### Atech's modules: one place (`agent_kit/modules/`)

Everything the app knows about an Atech module is in
`addon/AcadAgent/acadagent/agent_kit/modules/`, and its `README.md` says
what each file and key is. Do not add a table of modules to another file:
`tests/test_modules_r1787.py` fails on one.

| | Written by | What |
|---|---|---|
| `<name>.toml` | a person | One record per module: what Atech's own sources do not say (the words a prompt uses for it, what it needs from the product round it, how `./check` judges it, its lines in the manual, ...) |
| `atech_docs/` | `tools/vendor_atech.py` | Copies from `atech_docs`: Atech's page of each module, the drivers, a manifest. Never edited here |
| `atech_vendor.json`, `atech_sdk_catalog.json` | `tools/vendor_atech.py` | Whether each module is available, and the SDK's catalog at one release |

`agent_kit/atech_catalog.py` reads all of it. The tables the code used to
keep are each one column of the records (`atech_catalog.column("words.asks")`).
What a module *is* and what to reach for it for comes from Atech's own page
(`atech_catalog.describe`); the planner is given that, and the agent that
writes the firmware gets the page in its workspace.

Three things have to be true of a module before a new design may use it,
and each has one source:

| | Source |
|---|---|
| The module exists and is sold | `atech_docs`: its page says `status: available` |
| Firmware can be built for it | the Atech SDK (`atech` on PyPI) at ONE release |
| A design can be drawn round it | `models/`: its shape |

A module that fails one is **held** (with the reason a person is shown):
not listed on the New project sheet, not picked from a prompt, not shown
to the planner, and a plan that names it is sent back. Its shape and its
examples stay, and a design that already has it still builds.

Run the vendoring when `atech_docs` moves or the SDK has a new release:

```bash
python3 tools/vendor_atech.py                  # the SDK release already vendored
python3 tools/vendor_atech.py --sdk 1.0.0a16   # move to another release
python3 tools/vendor_atech.py --check          # compare, write nothing
python3 addon/AcadAgent/acadagent/agent_kit/atech_catalog.py   # is all of it sound?
```

Then run `tests/test_modules_r1787.py`, `tests/test_catalog_r1785.py` and
`tests/test_firmware_r630.py`.

- It needs `atech_docs` checked out beside this repository (or `--docs`,
  `$ATECH_DOCS`) and `uv`, which fetches the SDK release (or
  `--sdk-python`, an interpreter that already has it). Nothing at run
  time needs either.
- A writing run takes only a **pushed, clean commit** of `atech_docs`, so
  the record names a commit everybody can fetch. `--dirty` writes a
  working copy for a local test, recorded as `<sha>+dirty`; the tests
  fail on it.
- **This repository is public and `atech_docs` is not.** Its module pages
  and drivers were cleared for copying (2026-12-11). The script keeps
  three limits so that it cannot copy more than that: a page only for a
  module that has a record here and that `atech_docs` marks available
  (and the 14-port board); internal blocks taken out with `atech_docs`'
  own filter, no copy without it, and none that still says "internal:";
  a driver file only when it is, byte for byte, a file the public SDK
  release ships. `atech_docs/MANIFEST.json` counts what was left and
  does not name it. Do not widen these without asking.
- **The firmware of a product is the SDK's.** `atech build` compiles the
  drivers of the SDK release. The drivers copied here are those same
  files, for the agent to read. Where `atech_docs` has a newer one, it is
  not copied and `atech_vendor.json` names it (`drivers.differ`).
- A new module needs a shape in `models/`, a record, its name in
  `_order.toml`, and a vendor run; the script stops when a record and its
  source disagree.
- The app asks for the SDK release it was brought up to (`uv tool install
  atech==<release>`) and tells the person when the `atech` it finds is
  another one (`sdk_tools.version_note`).

### The module models (`models/`)

`models/glb/SOURCE.md` says where every model comes from. In short:

```bash
gh release download v1.17 -R atechdotdev/atech-module-renders -p atech_module_glb.zip
python3 projects/vendor_renders.py --zip atech_module_glb.zip   # the drawn models, one release
freecadcmd projects/release_stl.py                              # meshes made from them
python3 projects/vendor_renders.py --check
```

Every fit check measures the STL of a module, so after a module's STL
changes, run `./check` on the designs that use it.

## Rules that matter

**Measure, do not assert.** A claim about the product, such as a size, a
count or a behaviour, comes from running something and reading the number.
A check must compare against something that cannot agree with it by
construction, such as upstream's own files, a validator or a rendered pixel.
It must not compare against another value written in the same change.

**Every check must be able to fail.** When you add a gate, show it failing
once: break the thing it guards, watch it fail, then restore it. Several
tests here have such a sabotage case. Keep them.

**`freecadcmd` exits 0 even when the script raised.** Never trust its exit
code. Scripts run under it print an explicit marker line (for example
`VERIFY_FAILURES=0`), and callers look for that line.

**Three verdicts.** PASS, FAIL or CANNOT DETERMINE. A missing tool or a
missing input is CANNOT DETERMINE or a skip, never a quiet pass.

**Upstream stays unmodified.** No FreeCAD source file is patched or
recompiled. The build adds files, replaces the desktop entry and extends
AppRun. It writes a measured list of every difference into the image
(`ATECH_CHANGES.txt` under `usr/share/doc/`). If your change alters the
image, that list will show it.

**Generated files are regenerated, not edited.** Change `brand/tokens.py` or
the generator in `brand/tools/`, then run `bash brand/build.sh`.

**The UI only gets better.** `addon/AcadAgent/tests/test_style_lint_r1552.py`
counts colour literals, off-scale sizes and other departures from the design
system per file. A count may go down, never up: when you fix one, lower its
`BASELINE` line in the same change. Before and after a change to a window,
take pictures with `tools/ui_shots/grab_ui.py` and measure them with
`tools/ui_shots/ui_numbers.py` (fit, contrast, clipped buttons, fonts); see
[`tools/ui_shots/README.md`](tools/ui_shots/README.md) and
[`docs/UI_SYSTEM.md`](docs/UI_SYSTEM.md).

**No personal or machine-specific data.** Tracked files must not contain
absolute home-directory paths, usernames, e-mail addresses, tokens or local
tool paths. Use paths relative to the repository, or environment variables
with a documented default.

**File names must not differ only in letter case.** macOS and Windows
clones would lose one of them. `branding/tests/test_case_collisions.py`
checks this.

**Only use artwork you have the right to use.** No third-party trademarks,
logos or branded product replicas in examples, fixtures or screenshots.

## Changes and pull requests

- Keep each change to one concern. Say in the description what you measured
  and how (the command and its result).
- Add or extend a test where the code can be tested headless.
- Run the checks above before you open the pull request.
- The maintainers decide irreversible product choices, such as licences,
  releases and the update channel.

## Licence

By contributing you agree that your contribution is licensed under the same
terms as the file you change:

- Atech's code (everything outside `models/`, except the third-party files
  below): GNU GPL v3 or later with a credit term, see `LICENSE` and
  `LICENSE-ATTRIBUTION.md`.
- Module models and `presets.yaml` in `models/`: CC BY-NC 4.0, see
  `LICENSE-models.md`.
- Third-party files keep their own licences: the FreeCAD MCP bridge in
  `branding/vendor/freecad-mcp/` is MIT (its `LICENSE` file), and the other
  bundled components are listed with their licences in
  `branding/third_party/NOTICE.third_party` and `CREDITS.md`.

FreeCAD itself is LGPL-2.1-or-later. Prompt2Product is not endorsed by,
affiliated with, or a product of the FreeCAD project.
