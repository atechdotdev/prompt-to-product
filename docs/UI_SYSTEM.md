# The UI system

How Prompt2Product's own windows are drawn: the scales, the colours you may
put text in, the buttons, the slots other parts of the app fill, the
screenshot checks and the lint. Read this before you add a window, a button
or a label.

Everything here lives in `addon/AcadAgent/acadagent/style.py` unless the
text says otherwise.

## Where the values come from

- `brand/tokens.py` holds the colours and the scales. It is the one source.
- `style.py` holds a copy of the same values (`LIGHT`, `DARK`, `DERIVED`,
  `TYPE`, `RADIUS` and so on). `tests/test_style_tokens.py` keeps the two
  equal.
- `brand/assets/AtechLight.qss` and `AtechDark.qss` are generated from the
  tokens by `brand/tools/qss.py`. Never edit them by hand: change the
  tokens or the generator, then run `bash brand/build.sh`.

In a style sheet template, write a token or a scale step in braces, for
example `color: {text_2}; font-size: {fs_small}px;`. `style.qss(TEMPLATE)`
fills them in for the current light or dark mode.

## The scales

Use only these values. The lint (below) counts anything else.

| Scale | Values (px) | Placeholder |
|---|---|---|
| Type size | caption 11, small 12, body 13, lead 15, title 17, h2 22, h1 28, display 40 | `{fs_body}` |
| Weight | regular 400, medium 500, semibold 600, bold 700 | `{fw_semibold}` |
| Corner radius | xs 4, sm 6, md 8, lg 10, xl 14, 2xl 18, 3xl 22 | `{r_lg}` |
| Pill radius | sm 14, md 16, lg 18 (half the control height) | `{r_pill_md}` |
| Control height | sm 28, md 32, lg 36 | `{h_md}`, `{h_md_in}` inside a 1 px border |
| Spacing | 0, 2, 4, 8, 12, 16, 20, 24, 32, 40 | `{sp_12}` |
| Focus ring | 2 px in the accent colour; the box keeps its size | |

A pill's radius is half its height. Qt draws a radius larger than half the
box as a square corner, so `999px` does not work.

## Fonts

Inter (the interface) and Geist Mono (numbers, code, measurements) ship
inside the app, in `acadagent/fonts/`. `style.load_fonts()` registers them
once at start-up. In a template, use `{UI}` and `{MONO}` for the font
family. Never name a system font.

## Text colours: the text roles

Readable text uses one of these roles. Each pair of role and surface below
measures at least 4.5:1 in both modes (`tests/test_contrast_roles_r1554.py`).

| Role | Token | May sit on |
|---|---|---|
| text | `text` | base, panel, sunken, card, hover, composer, track, bubble |
| secondary | `text_2` | the same surfaces as text |
| accent | `accent` | panel, card |
| ok | `ok` | panel, card |
| fail | `fail` | panel, card |
| warn | `warn` | panel, card |
| on_primary | `btn_text` | the primary button |

Rules that follow from the table:

- Secondary text is `text_2`. `muted` and `dim` are for borders, disabled
  text and placeholders, never for text a person must read.
- A coloured word (accent, ok, fail, warn) sits on panel or card, not on
  hover or bubble. The chat's status words ("working", "3 built",
  "failed") sit on a panel-coloured pill with a hairline for this reason.
- An icon that carries meaning is drawn in `text` or `text_2`, not `dim`.

On a QLabel, set the role as a property instead of writing a colour:

```python
lab = QtWidgets.QLabel("Changes here apply right away.")
lab.setProperty("textRole", "caption")
```

The roles are `title`, `lead`, `body`, `secondary`, `section`, `caption`,
`mono`, `ok`, `fail` and `warn`. They are drawn by `style.COMPONENTS_QSS`,
which a surface root gets with `style.qss(TEMPLATE, components=True)`.

## Buttons

There is one button system with five variants and three sizes.

| Variant | Looks like | Use it for |
|---|---|---|
| primary | a filled pill | the ONE main action of a window or a card |
| secondary | an outlined pill | other actions |
| quiet | text only | small actions that should not draw the eye |
| danger | an outlined pill in the fail colour | delete, discard |
| chip | a small outlined pill, checkable | choices in a row (styles, filters) |

Sizes are `sm` (28 px), `md` (32 px) and `lg` (36 px). A chip is always
small.

Make a button with `style.button`:

```python
from . import style

go = style.button("Start", "primary", "lg", name="HeroGo",
                  tip="A new project, and the agent starts on it",
                  on_click=self.make_it)
more = style.button("", "quiet", "sm", icon="settings", tip="Settings")
```

- `name` is the objectName. Tests and style sheets find the button by it.
- With no text and an `icon`, the button is a square icon button.
- To change a shown button's look, call `style.set_variant(b, "secondary")`.
  Setting the property alone does nothing on a widget that is already shown.
- After a theme switch, `style.restyle_button(b)` redraws its icon in the
  variant's colour.

Rules:

- One primary per window. Home's "Start" is the only primary on Home.
- Labels are in sentence case: "Show folder", not "Show Folder".
- A label that opens a window ends with the ellipsis character "…", never
  three dots.
- Do not write a shortcut into a label or a tooltip by hand. Use
  `shell.key_text("Ctrl+K")` (it writes ⌘K on a Mac).
- Do not name a file such as `model.py` on a card, a notice or a button.
  Say "the script".

## Windows that fit the screen

The smallest screen we support is 1280 x 720. Give every dialog its size
through `style.fit_to_screen(dialog, width, height)`: it clamps the window
to the screen it is on. The body of a tall dialog must scroll, so the
clamp never cuts off its buttons.

A row of buttons that may not fit (for example a notice in the 380 px
sidebar) goes in a row that wraps: `shell.FlowRow`, or `panel._flow_row()`
inside the chat.

## Slots: adding to a shared surface

Home, the chat composer, the Settings dialog, the engine notices, the gear
menu and the command palette each keep named slots. Another part of the
app adds a widget or an action to a slot through
`acadagent/ui_slots.py`. Nobody edits those surfaces to add a row.

| Slot | Where | Kind |
|---|---|---|
| `home.setup` | above Home's title | widget |
| `home.style` | under Home's prompt | widget |
| `composer.style` | above the chat's message box | widget |
| `settings.setup` | top of the AI engine page | widget |
| `settings.agent` | bottom of the AI engine page | widget |
| `settings.style` | the Design style page | widget |
| `settings.updates` | the About page | widget |
| `notice.engine_install`, `notice.signin` | the engine notices | action |
| `menu.settings` | the gear menu | action |
| `palette` | the command palette (Ctrl+K) | action |

```python
from . import ui_slots

ui_slots.register("home.style", "style", lambda container: StyleChips(container))
ui_slots.register_action("menu.settings", "setup", "Set up Prompt2Product…",
                         lambda source: open_setup(source))
```

Rules:

- A module that registers is listed in `ui_slots.PROVIDERS`. Importing it
  only registers: no thread, no timer, no network, no file write.
- In the offscreen tests the providers are not imported unless
  `ATECH_UI_PROVIDERS=1`, so each surface looks as its owner draws it.
- On Home, use only the chip, secondary and quiet variants. A Home slot
  places a single button at the left at its own width. Any other widget,
  such as a row of chips, gets the whole width of the row.
- A widget that carries its own style sheet needs a `restyle()` method.
  Home and the chat call it when the theme changes.
- Settings rows apply at once. Show the caption "Changes here apply right
  away." under them.

`tests/test_slots_wired_r1591.py` checks that each slot holds the real
widget of its owner.

## Screenshots and the UI numbers

`tools/ui_shots/` takes pictures of the real app, offscreen, and measures
them. See `tools/ui_shots/README.md` for the commands. In short:

1. `grab_ui.py` starts the built app with a private profile and grabs every
   surface in light and dark at 1440 x 900 and 1280 x 720. Next to each
   picture it records every text box and button in a manifest.
2. `ui_numbers.py` reads the manifests and gives a verdict for each of
   N1 to N7: windows fit the screen, text contrast at least 4.5:1, no
   clipped buttons, the sidebar head at most 136 px, the view bar at most
   11 controls with the main action labelled, the bundled fonts in use, no
   errors and no unexpected dialogs.

To add your window to the pictures, add a file to `tools/ui_shots/surfaces/`
(see the README there).

## The lint

`tests/test_style_lint_r1552.py` reads every module in `acadagent/` (not
`agent_kit/`) and counts six things: colour literals (L1), sizes off the
scales (L2), one objectName styled in two templates (L3), bare button
rules (L4), `{dim}` on readable text (L5) and unknown variants (L6).

The counts may only go down. `BASELINE` at the top of the test holds the
count per check and file; a new file starts at 0. When you fix a finding,
the test prints the new line for `BASELINE`. Put that line in the test in
the same change, so the count cannot come back. To see all counts:

```bash
python3 addon/AcadAgent/tests/test_style_lint_r1552.py --measure
```

A value that is a colour by nature (the ink of a drawing sheet) may stay
when its line carries `# design-ok: <reason>`.
