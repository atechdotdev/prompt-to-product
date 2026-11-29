# UI screenshots and the UI numbers

These tools take pictures of the real Prompt2Product app and measure them.
They never use your screen, your profile or your projects: the app runs on
Qt's offscreen platform with a fresh profile inside the output folder.

| File | What it does |
|---|---|
| `grab_ui.py` | starts the built app and grabs every surface, in each theme and screen size you ask for |
| `ui_numbers.py` | reads what `grab_ui.py` wrote and prints the verdicts N1 to N7 |
| `contrast.py` | the contrast of one text box in a picture (used by `ui_numbers.py`) |
| `zoom.py` | crops and enlarges part of a picture |
| `surfaces/` | plug-ins: each part of the app adds its own windows here (see `surfaces/README.md`) |

## What you need

A built app tree (`bash branding/build_appimage.sh --tree-only`, or a tree
someone else built). The tools look for it at
`dist/build/squashfs-root`, or where `$ATECH_APP_TREE` or `--app` points.
Run them with that tree's own python: it has PySide6 and Pillow.

```bash
APP=dist/build/squashfs-root
PY=$APP/usr/bin/python
```

## Take the pictures

```bash
$PY tools/ui_shots/grab_ui.py OUT --repo "$PWD" --app "$APP" \
    --sizes 1440x900,1280x720 --themes light,dark --timeout 400
```

- `--repo "$PWD"` shoots the code in this checkout. The harness lays this
  checkout's `addon/AcadAgent` and `brand/assets/Atech*.qss` over a link
  copy of the built tree, so you do not need a new build to see a change.
- One run per theme and size, about a minute each.
- `--only home,chat,dialogs` shoots some groups only. The groups are
  `home`, `chat`, `conversation`, `modules`, `dialogs`, `guide`,
  `settings`, `menus`, `electrical`, `viewbar` and `surfaces`
  (`surfaces:style` for one plug-in file).
- `--profile-from OUT --tag-suffix _restart` starts again from the profile
  a first run left, to see the app after a restart.

`OUT` then holds `<surface>__<theme>_<W>x<H>.png` and one
`manifest_<theme>_<W>x<H>.json` per run. A manifest lists every picture,
its size, whether it fits the screen, and every text box and button in it
with its place, its size and the width it asks for. It also holds the
fonts in use, the height of the sidebar head, the number of view bar
controls, the view bar's main action label, any error and any dialog that
opened on its own.

The app starts with `ATECH_UI_PROVIDERS=1`, so the widgets other parts of
the app put into Home, the chat and Settings are in the pictures too.

## Measure them

```bash
$PY tools/ui_shots/ui_numbers.py OUT [--json OUT/numbers.json]
```

| Check | PASS when |
|---|---|
| N1 fits_screen | every window fits its screen |
| N2 text contrast | every enabled text box measures at least 4.5:1 |
| N3 no clipped buttons | every button is at least as wide as it asks to be, and no parent cuts off its side |
| N4 sidebar chrome | the sidebar head is at most 136 px at 1280 x 720 |
| N5 view bar | at most 11 view bar controls at 1440 x 900, and its main action keeps its label at 1280 x 720 |
| N6 fonts | the interface font is Inter and the mono font is Geist Mono |
| N7 no surprises | no step raised an error and no dialog opened on its own |

Each check prints PASS, FAIL or CANNOT DETERMINE with the reasons. The
exit status is 1 when something FAILs, 2 when something cannot be
determined and nothing FAILed, and 0 when all pass.

How N2 measures: in each text box, the most common colour is the
background and the pixel farthest from it in brightness is the text. A box
mostly scrolled out of view is skipped (it is counted in the summary line).
A box with no text pixels at all is CANNOT DETERMINE. Disabled text is not
measured.

How N3 treats elided text: a button that cuts its own text with an
ellipsis on purpose (the project picker does, for a long project name)
records what it draws in `shown_text`, and passes.

## Known limits

- The offscreen platform has no OpenGL, so the 3D view is blank in every
  picture. The product picture of the Make it window is a stand-in.
- Fonts other than the bundled ones come from your system's fontconfig.
- Menus and pop-ups are grabbed as plain widgets, without shadows.
- `tests/gui/scn_smoke.py` hangs offscreen; the harness does not use it.

`tests/test_ui_numbers_r1590.py` checks `ui_numbers.py` on fixture
manifests, and `tests/test_ui_shots_frame_r1544.py` checks the plug-in
loader.
