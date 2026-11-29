# Screenshot plug-ins

`grab_ui.py` takes pictures of the real app. Each part of the app can add
its own windows and widgets to those pictures with one file here.

## Add a file

Make `surfaces/<area>.py` (for example `style.py` or `setup.py`). It must
define one list:

```python
SURFACES = [
    ("style_sheet", build_style_sheet),
    ("style_bar", build_style_bar),
]


def build_style_sheet(ctx):
    from acadagent import style_ui
    return style_ui.StyleSheetDialog(ctx.mw)
```

Each entry is a name and a function. The function gets `ctx` and returns
the widget to grab, or `None` to skip it:

| `ctx.` | What it is |
|---|---|
| `mw` | the main window |
| `shell` | the `acadagent.shell` module |
| `panel` | the chat panel (or `None`) |
| `doc` | the open document (or `None`) |
| `pump(ms)` | lets the app run for `ms` milliseconds |

The harness shows the widget, waits for it to paint, saves
`surface_<name>__<theme>_<W>x<H>.png` and records it in the manifest like
every other picture: its size, whether it fits the screen, and every text
box in it (for the contrast check). Then it hides the widget.

## Rules

- Import the app's modules inside the function, not at the top of the
  file. The file is loaded before the app has started.
- An error does not stop the run. It is written to the manifest's
  `errors` list with the surface's name.
- Files are run in name order. Files that start with `_` are skipped.
- The app runs with `ATECH_UI_PROVIDERS=1`, so widgets registered through
  `acadagent/ui_slots.py` are drawn.
- No personal paths in these files.

## Run only your file

```
python3 tools/ui_shots/grab_ui.py OUT --repo "$PWD" --app "$APP" \
    --only surfaces:style --sizes 1280x720 --themes dark,light
```

`--only surfaces` runs every file here.
