# Prompt2Product

*Prompt2Product, made by Atech.dev, powered by FreeCAD.*

(Formerly Atech Atelier.)

<p align="center">
  <a href="https://atech.dev">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="brand/assets/atech_logo-dark.svg">
      <img src="brand/assets/atech_logo-light.svg" alt="Atech" height="56">
    </picture>
  </a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.freecad.org">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/brand/freecad/FreeCAD-wordmark-light.svg">
      <img src="docs/brand/freecad/FreeCAD-wordmark.svg" alt="FreeCAD" height="56">
    </picture>
  </a>
  <br>
  <sub>Made by <a href="https://atech.dev">Atech.dev</a> &nbsp;·&nbsp; based on <a href="https://www.freecad.org">FreeCAD</a></sub>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#common-questions">Common questions</a> ·
  <a href="https://discord.gg/B6kuhUW27S">Discord</a> ·
  <a href="mailto:hello@atech.dev">hello@atech.dev</a> ·
  <a href="https://github.com/atechdotdev/prompt-to-product/releases/latest">Download</a> ·
  <a href="https://atech.dev/community">Community builds</a> ·
  <a href="https://atech.dev">atech.dev</a>
</p>

Prompt2Product is a CAD app you talk to. Describe a part in plain language,
such as *"a 40 mm cube with a 10 mm hole through the middle"*, and the agent
writes a FreeCAD script, runs it, **measures** the result and shows it in the
3D view. The volumes and sizes it reports are measured off the solid. The
result is an ordinary FreeCAD model, so you can keep editing it by hand,
save it as `.FCStd` or export it as STEP or STL for printing.

It also knows the Atech hardware: the 14-port board and its plug-in modules
ship inside the app, so you can design enclosures and parts around real
modules that sit where they really go.

### What you can do

- **Describe it, get a real model.** The agent writes, builds and measures
  every part, and you can ask for changes in the same chat.
- **See the plan first.** A new project starts with a plan you can read:
  what the product will have, the parts to print, a few questions, and
  three directions to pick from. The design is then made in three steps
  (Form, Build, Finish) that you can watch, pause and take up again. See
  [`docs/FROM_IDEA_TO_PRODUCT.md`](docs/FROM_IDEA_TO_PRODUCT.md).
- **Give it your style.** Pick a look before you start (Sweet and bubbly,
  Retro radio, Workshop tool, Low-poly neon and four more, or let the agent
  choose), a colour set, a text for the front such as a name, and a small
  symbol or your own drawing. The agent designs in that look, a colour
  change later redraws the model at once with no agent reply, and the
  design stops once after the first rough shape so you can say if the look
  is right. See [`docs/STYLE.md`](docs/STYLE.md).
- **Start from one of 24 example projects**, each a complete build around real
  Atech modules: a toy car, desk robot, RC tank, 4WD rover, self-balancing
  robot, robot arm dock, room air monitor, motion night light, smart
  speaker, video doorbell, mini arcade, pet feeder, macro pad and more.
  Open one from Home and ask the agent to make it yours.
- **Edit by hand, TinkerCAD-style.** Press **R** to add boxes, cylinders and
  other shapes, type exact sizes in mm (imported **STEP** and STL parts too),
  move, turn, and cut holes. [More below](#edit-by-hand).
- **Build around real hardware.** Place modules on the 14-port Atech board,
  shown as in [Atech Studio](https://studio.atech.dev); each one is checked
  for fit.
- **From prompt to product.** When a design is done, **Make it** walks you
  through the rest: electronics, firmware, parts list, print, assembly and
  ordering. **Make the product pack** saves everything in one folder: print
  files, STEP, parts list, assembly steps, electrical report, firmware and a
  one-page `product.html`.
- **Know if it holds, and get drawings.** For a part that carries a load
  (a hook, a clip, a bracket), the agent states the load and the check
  works out the stress with the CalculiX solver that comes with FreeCAD;
  the result is an estimate, written in plain words in the product pack.
  A car gets its speed and the slope it tips on. The pack and Share also
  hold a drawing sheet per printed part, with its sizes and a hole table.
- **An electrical engineer suite.** Rule checks with fixes, a block
  schematic, the 14-port map, a 5 V power budget against your supply, a
  bring-up checklist, and the firmware: Check, Build, **Run without a board**
  (the Atech SDK's emulator) and **Flash to board**, with the
  [Atech SDK](https://atech.dev/docs) (`uv tool install atech`).
- **Parts that fit, drawn for your printer.** A wheel pushes onto the DC
  Motor's D-shaft with the bore that was printed and fitted (in PETG and
  PETG-CF), not a guessed one. The agent's check says how each part will
  lie on the bed, what its first layer is and what hangs over air, and
  what each shaft-in-bore prints as. **Fit test** (Export and share)
  prints five pucks and a gauge once per printer and filament; say which
  fitted, or that a printed fit was too tight or too loose, and every
  design after uses your printer's own numbers for that filament. Most
  other fit values are still assumptions, and say so.
- **Get back to your projects anytime.** Click the Atech logo or press
  **Ctrl+0** for Home.
- **Export** as STEP or STL for printing, or keep the `.FCStd`.
- **Get it made by Atech.** One window lists the modules your design needs
  and how many 3D print vouchers its parts take (one print up to
  34 x 32 x 34 cm and 350 g each). Put it all in the
  [atech.dev](https://atech.dev) cart, then send the ready-to-print files to
  Atech.

Prompt2Product is the official FreeCAD 1.1.3 release, with FreeCAD's program
files unmodified (no FreeCAD source patched or recompiled), plus the Atech
workbench, theme and module library. Atech changes only the launcher
(`AppRun`), the icon and the desktop/AppStream entries, and adds a FreeCAD
branding file; `ATECH_CHANGES.txt` lists every change. It comes as a macOS
app (Apple silicon and Intel) and a Linux AppImage (x86_64), installed with
one command, and nothing is installed system-wide.

> Prompt2Product is built on FreeCAD ((C) 2001-2026 FreeCAD contributors,
> licensed "LGPL2+": the GNU LGPL version 2 or any later version). It is not
> endorsed by, affiliated with, or a product of the FreeCAD project or the
> FreeCAD Project Association.
>
> FreeCAD itself is free: you can download it from
> [freecad.org](https://www.freecad.org) and use it on its own. The FreeCAD
> inside Prompt2Product is FreeCAD's official release with its program files
> unmodified, and the complete source of FreeCAD and of every copyleft library
> it bundles is published on each
> [release page](https://github.com/atechdotdev/prompt-to-product/releases).

**Status: a preview.** The latest release is 0.1.3: Simulate, starter
projects, assembly videos, gears that mesh, and the Sesame walker. Expect
rough edges, and please report them.

---

## Screenshots

**Starter projects, built around real Atech hardware.** All 24 open from
Home. Each one is shown finished, cut open to the Atech board and modules
inside, and exploded:

| Product | Inside (the Atech hardware) | Exploded |
|:---:|:---:|:---:|
| ![A 4WD explorer rover](docs/screenshots/projects/rover_product.png) | ![The rover cut open: the board and its modules](docs/screenshots/projects/rover_inside.png) | ![The rover exploded](docs/screenshots/projects/rover_exploded.png) |
| **a 4WD explorer rover**: four DC motors, a distance sensor, an orientation sensor, lights | | |
| ![A self-balancing robot](docs/screenshots/projects/balance_bot_product.png) | ![The balancing robot cut open: the board and its modules](docs/screenshots/projects/balance_bot_inside.png) | ![The balancing robot exploded](docs/screenshots/projects/balance_bot_exploded.png) |
| **a self-balancing robot**: two DC motors and an orientation sensor at the axle, a screen face | | |
| ![A robot arm dock](docs/screenshots/projects/arm_dock_product.png) | ![The arm dock cut open: the board and its modules](docs/screenshots/projects/arm_dock_inside.png) | ![The arm dock exploded](docs/screenshots/projects/arm_dock_exploded.png) |
| **a robot arm dock**: the robot arm integrator on port 3, a screen, a jog dial, REC and PLAY keys | | |
| ![A room air quality monitor](docs/screenshots/projects/air_monitor_product.png) | ![The air monitor cut open: the board and its modules](docs/screenshots/projects/air_monitor_inside.png) | ![The air monitor exploded](docs/screenshots/projects/air_monitor_exploded.png) |
| **a room air quality monitor**: a CO2 sensor and a temperature/humidity sensor in a vented chamber, a screen, a status light | | |
| ![A motion-sensing night light](docs/screenshots/projects/motion_light_product.png) | ![The night light cut open: the board and its modules](docs/screenshots/projects/motion_light_inside.png) | ![The night light exploded](docs/screenshots/projects/motion_light_exploded.png) |
| **a motion-sensing night light**: a PIR sensor, four lights behind a frosted moon, a mode key | | |
| ![A toy car](docs/screenshots/projects/toy_car_product.png) | ![The toy car cut open: the board and its modules](docs/screenshots/projects/toy_car_inside.png) | ![The toy car exploded](docs/screenshots/projects/toy_car_exploded.png) |
| **a toy car**: four DC motors (one per wheel), headlights, a distance sensor | | |
| ![A desk robot](docs/screenshots/projects/desk_robot_product.png) | ![The desk robot cut open: the board and its modules](docs/screenshots/projects/desk_robot_inside.png) | ![The desk robot exploded](docs/screenshots/projects/desk_robot_exploded.png) |
| **a desk robot**: a screen face, a speaker and a microphone, a button on its head | | |
| ![A smart speaker](docs/screenshots/projects/smart_speaker_product.png) | ![The smart speaker cut open: the board and its modules](docs/screenshots/projects/smart_speaker_inside.png) | ![The smart speaker exploded](docs/screenshots/projects/smart_speaker_exploded.png) |
| **a smart speaker**: a light ring, two buttons, a speaker and a microphone | | |
| ![A bedside lamp](docs/screenshots/projects/bedside_lamp_product.png) | ![The bedside lamp cut open: the board and its modules](docs/screenshots/projects/bedside_lamp_inside.png) | ![The bedside lamp exploded](docs/screenshots/projects/bedside_lamp_exploded.png) |
| **a bedside lamp**: three lights in a frosted globe, a touch button on the base | | |
| ![A handheld console](docs/screenshots/projects/handheld_console_product.png) | ![The handheld console cut open: the board and its modules](docs/screenshots/projects/handheld_console_inside.png) | ![The handheld console exploded](docs/screenshots/projects/handheld_console_exploded.png) |
| **a handheld console**: a big screen, a D-pad and A / B buttons | | |
| ![An alarm clock](docs/screenshots/projects/alarm_clock_product.png) | ![The alarm clock cut open: the board and its modules](docs/screenshots/projects/alarm_clock_inside.png) | ![The alarm clock exploded](docs/screenshots/projects/alarm_clock_exploded.png) |
| **an alarm clock**: a screen face, a speaker, a snooze bar and keys | | |
| ![A desk fan](docs/screenshots/projects/desk_fan_product.png) | ![The desk fan cut open: the board and its modules](docs/screenshots/projects/desk_fan_inside.png) | ![The desk fan exploded](docs/screenshots/projects/desk_fan_exploded.png) |
| **a desk fan**: a DC motor drives the fan; a button and a light on the foot | | |
| ![A weather station](docs/screenshots/projects/weather_station_product.png) | ![The weather station cut open: the board and its modules](docs/screenshots/projects/weather_station_inside.png) | ![The weather station exploded](docs/screenshots/projects/weather_station_exploded.png) |
| **a weather station**: a screen, and a temperature / humidity sensor in a louvred hut | | |
| ![An RC tank](docs/screenshots/projects/rc_tank_product.png) | ![The RC tank cut open: the board and its modules](docs/screenshots/projects/rc_tank_inside.png) | ![The RC tank exploded](docs/screenshots/projects/rc_tank_exploded.png) |
| **an RC tank**: two DC motors drive the tracks; lights and a distance sensor | | |
| ![A smart planter](docs/screenshots/projects/smart_planter_product.png) | ![The smart planter cut open: the board and its modules](docs/screenshots/projects/smart_planter_inside.png) | ![The smart planter exploded](docs/screenshots/projects/smart_planter_exploded.png) |
| **a smart planter**: a soil and air readout, a temperature / humidity sensor, a status glow | | |
| ![A pet feeder](docs/screenshots/projects/pet_feeder_product.png) | ![The pet feeder cut open: the board and its modules](docs/screenshots/projects/pet_feeder_inside.png) | ![The pet feeder exploded](docs/screenshots/projects/pet_feeder_exploded.png) |
| **a pet feeder**: a motor turns the portion rotor; a FEED key, a light and a screen | | |
| ![A video doorbell](docs/screenshots/projects/video_doorbell_product.png) | ![The video doorbell cut open: the board and its modules](docs/screenshots/projects/video_doorbell_inside.png) | ![The video doorbell exploded](docs/screenshots/projects/video_doorbell_exploded.png) |
| **a video doorbell**: a glowing button, a distance sensor, a microphone and a speaker | | |
| ![A mini arcade](docs/screenshots/projects/mini_arcade_product.png) | ![The mini arcade cut open: the board and its modules](docs/screenshots/projects/mini_arcade_inside.png) | ![The mini arcade exploded](docs/screenshots/projects/mini_arcade_exploded.png) |
| **a mini arcade**: a spinner, two buttons, a screen and a speaker | | |
| ![A music box](docs/screenshots/projects/music_box_product.png) | ![The music box cut open: the board and its modules](docs/screenshots/projects/music_box_inside.png) | ![The music box exploded](docs/screenshots/projects/music_box_exploded.png) |
| **a music box**: a speaker, a lit LED window and a knob on a glowing ring | | |
| ![A parking sensor](docs/screenshots/projects/parking_sensor_product.png) | ![The parking sensor cut open: the board and its modules](docs/screenshots/projects/parking_sensor_inside.png) | ![The parking sensor exploded](docs/screenshots/projects/parking_sensor_exploded.png) |
| **a parking sensor**: a distance sensor, a traffic light and a screen | | |
| ![A desk organizer](docs/screenshots/projects/desk_organizer_product.png) | ![The desk organizer cut open: the board and its modules](docs/screenshots/projects/desk_organizer_inside.png) | ![The desk organizer exploded](docs/screenshots/projects/desk_organizer_exploded.png) |
| **a desk organizer**: a screen, a temperature / humidity sensor and a key | | |
| ![A photo frame](docs/screenshots/projects/photo_frame_product.png) | ![The photo frame cut open: the board and its modules](docs/screenshots/projects/photo_frame_inside.png) | ![The photo frame exploded](docs/screenshots/projects/photo_frame_exploded.png) |
| **a photo frame**: a portrait screen, a backlight, an orientation sensor and a key | | |
| ![A metronome](docs/screenshots/projects/metronome_product.png) | ![The metronome cut open: the board and its modules](docs/screenshots/projects/metronome_inside.png) | ![The metronome exploded](docs/screenshots/projects/metronome_exploded.png) |
| **a metronome**: a tempo dial, a click speaker, a BPM screen, a beat light and a tap key | | |
| ![A macro pad](docs/screenshots/projects/macro_pad_product.png) | ![The macro pad cut open: the board and its modules](docs/screenshots/projects/macro_pad_inside.png) | ![The macro pad exploded](docs/screenshots/projects/macro_pad_exploded.png) |
| **a macro pad**: two keys, a label screen, a status strip and a volume dial | | |

To see your own design these ways in the app: **E** (or **Exploded view** in
the view bar) pulls the parts apart and puts them back; the slider in **Show
and hide** sets how far. To see inside, pick the shell in **Show and hide**
and choose **See-through** (or select it and press **T**), or cut the model
open with **Section view** (Shift+S).

**Light and dark.**

![Home in the light and dark themes](docs/screenshots/light_dark.png)

---

## Install

One command, on macOS or Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/atechdotdev/prompt-to-product/main/install.sh | bash
```

It finds the newest release for your computer, downloads it and that
release's `SHA256SUMS` over HTTPS, and **installs nothing unless the file's
checksum matches**. It needs no `sudo` and installs only for you:

- **macOS**: the app goes into `/Applications` (or `~/Applications`). Its
  code signature is checked before it is copied.
- **Linux**: the AppImage goes into `~/.local/share/prompt2product/`, with a
  menu entry and the command `prompt2product`.

Then it checks for Claude Code (below) and tells you the next step. It does
not install Claude Code unless you say yes (or pass `--with-claude`).

The first time the app starts and something it needs is missing, the
**Set up Prompt2Product** window opens. It walks you through the AI engine,
the sign-in, the design sandbox, your style and the update check. It shows
every command before anything runs, and nothing is installed until you
click. You can open it again at any time: the gear menu has
**Set up Prompt2Product…**, and so does **Settings → AI engine**.

Prefer to read it first? Download
[`install.sh`](install.sh), read it, and run `bash install.sh`. Options:
`--version X.Y.Z`, `--file <download>` (installs a file you downloaded, which
must have `SHA256SUMS` next to it), `--uninstall`, `--help`.

### Requirements

- **macOS** 11 (Big Sur) or later, on Apple silicon or Intel, **or Linux** x86_64
  with a desktop session.
- **Claude Code**, Anthropic's command-line agent, installed and signed in.
  The chat runs on it, and Prompt2Product does not include it. Claude Code
  needs a Claude account that includes it; see Anthropic's setup page
  (<https://code.claude.com/docs/en/setup>) for which plans do.
  Or, instead, **Codex** (OpenAI) or the **Cursor CLI**: see
  [Use Codex or Cursor instead](#use-codex-or-cursor-instead-optional).
- Linux only: **FUSE 3** to run AppImages directly (most desktops have it;
  the installer tells you if not), and optionally **bubblewrap** (`bwrap`)
  for the design sandbox (see below). On Debian/Ubuntu:
  `sudo apt install bubblewrap`.

**Design scripts run in a sandbox.** Every script the agent writes is built
in a separate process that can't read your files, can't reach the network
and can write only to that chat's own folder. On macOS this is the built-in
macOS sandbox, and nothing needs to be installed. On Linux it's bubblewrap.
Without bubblewrap the app still works, and tells you once what a design
script can still reach.

### Download by hand

From the [Releases page](https://github.com/atechdotdev/prompt-to-product/releases),
download the file for your computer and `SHA256SUMS`:

| computer | file |
|---|---|
| Mac with Apple silicon (M1 and later) | `Prompt2Product-<version>-macOS-arm64.dmg` |
| Mac with an Intel processor | `Prompt2Product-<version>-macOS-x86_64.dmg` |
| Linux x86_64 | `Prompt2Product-<version>-x86_64.AppImage` |

(Releases up to 0.1.3 name the files `AtechAtelier-<version>-…`. 0.1.1 and earlier
are Linux only.)

**macOS**: check the download, then open the disk image and drag the app to
Applications:

```bash
shasum -a 256 -c --ignore-missing SHA256SUMS
```

If macOS says the app "cannot be opened" or that Apple "could not verify" it,
that release was not notarized by Apple. Install it with
`bash install.sh --file <the .dmg>` instead, which checks the same checksum and
the app's signature.

**Linux**:

```bash
sha256sum -c --ignore-missing SHA256SUMS
chmod +x Prompt2Product-*-x86_64.AppImage
./Prompt2Product-*-x86_64.AppImage
```

(For 0.1.3 and earlier the file is called `AtechAtelier-<version>-x86_64.AppImage`.)

Prompt2Product opens on its own workbench. The sidebar has a project picker at the
top (open, recent and new projects), then **3D CAD** (the chat with the agent)
and **Atech modules** (the board). The app comes with ready-made example
projects (24 of them: a toy car, a desk robot, a 4WD rover, a video doorbell,
a mini arcade and more) in your projects folder. They are all on **Home** (the Atech logo,
or Ctrl+0).

### Check your setup

The same check runs from a terminal, without opening the app. It prints one
line for each thing the app needs, and the command that fixes what is
missing:

```bash
prompt2product --doctor
```

(For an AppImage you downloaded by hand: `./Prompt2Product-*-x86_64.AppImage --doctor`.
On macOS:
`/Applications/Prompt2Product.app/Contents/Resources/bin/prompt2product-doctor`.)
It exits with 0 when everything the app needs is there, 1 when something is
missing, and 2 when something could not be checked. Add `--json` for the
same report as JSON. It only reads: it changes nothing and sends nothing.

## Set up Claude Code (once)

### 1. Install it

The installer recommended on Anthropic's setup page
(<https://code.claude.com/docs/en/setup>):

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

It puts the `claude` command in `~/.local/bin/claude`, the first place
Prompt2Product looks (on macOS too; Homebrew's `/opt/homebrew/bin/claude` and the
common Node installs are also found). Check that it works:

```bash
claude --version
```

### 2. Sign in

```bash
claude auth login
```

Follow the steps it shows (it opens your browser). On an older Claude Code
without `claude auth`, run `claude`, type `/login`, and `/exit` when done.
Check it with:

```bash
claude auth status
```

Prompt2Product uses this same sign-in. It never asks for your password or an
API key.

You can also do both steps in the app, in **Set up Prompt2Product**.
If you skip either step, the chat tells you what is missing and shows the
same commands, as text you can copy, with a **Retry** button. When you fix
it in a terminal or in the setup window, the chat notices by itself once
you come back to the app.

### 3. Build something

On **Home**, type what you want to make and press **Start**. The New
project sheet opens: choose a working product or just the shape, a look,
and press **Start designing**. Before your first message is sent, the app
shows what leaves your computer (below) and asks you to continue. About
half a minute later the chat shows a plan; press **Build it**. When the
design is done, **Make it** (the product window) walks you through the
rest. [`docs/FROM_IDEA_TO_PRODUCT.md`](docs/FROM_IDEA_TO_PRODUCT.md) has
every step.

## Use Codex or Cursor instead (optional)

The chat can run on **Codex** (OpenAI's `codex` CLI) or the **Cursor CLI**
(`cursor-agent`) instead of Claude Code. Install and sign in to the one you
want, then pick it in **Settings → AI engine**:

| engine | install | sign in |
|---|---|---|
| Codex | `npm install -g @openai/codex` (or `brew install --cask codex`) | `codex login` |
| Cursor CLI (preview) | `curl https://cursor.com/install -fsS \| bash` | `cursor-agent login` |

Settings also has a path field for each (for an install the app
cannot find) and a model field per engine. **Effort** applies to Claude
Code and Codex; the **budget per reply** only to Claude Code (Codex and
Cursor have no spending limit of their own).

What differs from Claude Code:

- The agent runs inside **Codex's or Cursor's own sandbox**: it can change
  files only in the chat's folder and has no network, but unlike with
  Claude Code it **can read other files** on your computer.
- The design check (`./check`) is run by Prompt2Product for the agent, in
  the same design sandbox as always (the agent's sandbox cannot run it).
- Codex runs without your own `~/.codex/config.toml`, rules, plugins and
  connectors. The Cursor CLI also uses **your own Cursor MCP servers and
  rules**, and turning its sandbox on may keep it on for your own Cursor CLI
  sessions.
- Each engine shows its own data notice before its first message, and a
  chat started on one engine starts a new agent session if you switch.
- **Cursor support is a preview**: it follows Cursor's documentation and has
  not yet been tried with a signed-in Cursor CLI.

## Atech modules

The **Atech modules** page and the **Atech → New Project** menu place real Atech
hardware modules (the 14-port board and its plug-in modules) from the library
inside the app. Nothing extra is downloaded. If the page says *"Atech modules
are missing from this installation"*, the download is incomplete: download it
again.

## Edit by hand

Not everything needs the chat. Press **R** (or the **Edit shapes** button
in the view bar) and select a part:

- **Add a shape**: a box, cylinder, sphere, cone, torus or roof, 20 mm, set
  down beside the model.
- **Type its size**: width, depth and height in mm, with **Keep
  proportions**. This works for imported STEP, IGES, BREP and STL parts too.
- **Place it**: X and Y, and the elevation of its bottom; the arrow keys
  nudge it.
- **Turn it** 90°, or tilt it.
- **Make it a hole**, then **Combine**: holes are cut out of the solids,
  as in TinkerCAD.

Every change is one undo step (Ctrl+Z). Parts the design agent built
change their sizes with **Dimensions** (D), so its next build keeps them.

**Home**: click the Atech logo, or press Ctrl+0, to see all your projects
and the examples at any time. Esc goes back.

## Privacy: what is sent, and what is stored

The chat runs Claude Code **on your computer**, signed in to **your own**
Claude account. Atech does not run a server, and nothing goes to Atech.

**Sent to Anthropic**, through your Claude Code account, each time you send a
chat message:

- what you type;
- a summary of the open document: its name, each solid's name, volume and
  size, the Atech board and modules on it, and what you have selected in the
  3D view;
- any picture of the 3D view you attach with **Add view** or **Ask about this
  view**;
- the files the agent reads in that chat's own folder while it works: its
  design script, the pictures it renders of its own build to check it,
  the Atech reference files copied there, and what its build check
  (`./check`) prints, measurements included. The agent is started with that
  folder as its only working folder.

The style you pick, the text you ask for on the front, who it is for, your
own words about the look, and any mood pictures you add are sent to the AI
engine with your request, like the rest of the chat. The notice before your
first message says so too; if you accepted an earlier notice, you see it
once more.

Claude Code also includes what it adds to any session, such as the chat
folder's path and the name of your operating system. What Anthropic does with
all of this is set by the terms of your Claude account.

With **Codex** or the **Cursor CLI** as the engine, the same goes to OpenAI or
Cursor instead, through your account there, and the agent may also read (and
so send) files outside the chat's folder; see
[Use Codex or Cursor instead](#use-codex-or-cursor-instead-optional). Their
own conversation history is kept under `~/.codex/` or `~/.cursor/`.

**Update check (off until you say yes).** If you say yes in the setup
assistant, on the Home page or in Settings, the app asks github.com once a
day for a small file that names the newest version (`latest.json` on the
project's release page). The request carries the app's version in its
User-Agent, and GitHub sees your IP address, as with any download. Nothing
about you or your designs is sent. The app never downloads or installs an
update by itself: **Download** opens the file in your browser.

**Stored on your computer** (Linux paths; on macOS,
`~/.local/share/Prompt2Product/` is `~/Library/Application Support/Prompt2Product/`,
`~/.config/Prompt2Product/` is `~/Library/Preferences/Prompt2Product/`, and the cache is under
`~/Library/Caches/`):

| what | where |
|---|---|
| one folder per chat (design script, pictures) | `~/.local/share/Prompt2Product/v1-1/agent/` |
| the list of agent builds you accepted, and which chat belongs to which document | `~/.local/share/Prompt2Product/v1-1/AcadAgent/`, `.../agent/sessions.json` |
| the design script of every document the agent built into | inside that `.FCStd` file, wherever you save it |
| Settings (engine, model, budget, `claude` path, the update check) | `~/.config/acadagent/settings.json` |
| your style default and the last looks you used, with their front text | `~/.config/acadagent/taste.json` |
| app preferences (theme, layout) | `~/.config/Prompt2Product/` and `~/.config/Atech/` |
| your fit test results, per printer and filament | `~/Documents/Atech Products/fit_user.json` (a copy goes into each chat folder, so the agent's check can read it) |
| cache | `~/.cache/Prompt2Product/` |
| Claude Code's own conversation history | `~/.claude/` (managed by Claude Code) |

Chat folders are kept until you delete them: **Settings → Projects and
chats → Delete old chat folders**. To reset Prompt2Product completely, close it and delete the
folders above.

Your normal FreeCAD installation, its settings and its addons are not
touched: Prompt2Product keeps its own profile.

## Common questions

**Do I need Atech hardware to use Prompt2Product?**
No. It is a full CAD app on its own. The Atech board and modules are built in
for when you want to design around them.

**Where are WiFi and Bluetooth?**
On the board. Every Atech motherboard (the 14-port and the 10-port) carries an
**ESP32-S3**, so WiFi and Bluetooth 5.0 LE come with the board itself. No
extra radio module is needed. WiFi is 2.4 GHz only. A board talks to your
computer or phone over WiFi or USB serial, with a simple JSON protocol.

**Can I wire the modules myself, without the board?**
Yes. Every Atech port carries the same six lines: **two data lines
(DATA1, DATA2), GND, 3.3 V, 5 V and 12 V**. A module only uses the lines it
needs. You can connect one to your own ESP32 or other microcontroller with
jumper wires: ground, the supply voltage the module needs, and its data
line(s) to two GPIO pins. Before you power anything, check which pin is which
on your module. **We are still writing the public wiring guide**, so ask us
for the pinout of your module on [Discord](https://discord.gg/B6kuhUW27S) or
at [hello@atech.dev](mailto:hello@atech.dev), and we will send it.

**Can I see how my design is wired?**
Yes. Open the **Atech modules** page and press **Wiring**: it shows which
port each module uses, whether it is plugged in or on a cable (and how
long), and which power modules the design has. **Export wiring…** saves it
as a PDF, picture or SVG. It is a port-level diagram: until the pin order
is published it never shows pin numbers or wire colours.

**Does it work offline?**
The CAD side does: modelling, measuring and exporting all run on your
computer. The chat needs the internet, because Claude Code runs on
Anthropic's servers.

**Which systems does it run on?**
macOS (Apple silicon and Intel, macOS 11 or later) and Linux x86_64. The
same one-line installer works on both, and nothing is installed system-wide.

**Is it free and open source?**
Yes. Atech's code is open source under the GPL v3 (or later): anyone may use,
change and share it, also commercially, as long as they credit Atech and
FreeCAD, and anything they build on it and share is released as open source
under the GPL too. FreeCAD is LGPL2+. The Atech board and module 3D models are
CC BY-NC 4.0. See [Licences](#licences). The chat needs a
Claude account that includes Claude Code.

**Is this the app that was called Atech Atelier?**
Yes. Atech Atelier became Prompt To Product and is now Prompt2Product (and version 0.1.2 showed the
name Atech AI CAD inside the app). On first start the app copies your
chats, trusted builds, parts library and macros from the old profile folder
(Prompt To Product, Atech Atelier, or the older Atech Studio), which it never changes; on
Linux the launcher copies the whole profile, settings included. The
installer replaces an installed Atech Atelier app.

**How do I reach the team?**
Join the [Atech Discord](https://discord.gg/B6kuhUW27S) to meet other Atech
builders, show what you made and get help. You can always mail anyone on the
team (see [atech.dev](https://atech.dev)), or write to
[hello@atech.dev](mailto:hello@atech.dev). Bugs and feature requests are also
welcome as [GitHub issues](https://github.com/atechdotdev/prompt-to-product/issues).

## Troubleshooting

**macOS: "cannot be opened", or Apple "could not verify" the app.** The
release you downloaded in a browser was not notarized by Apple. Install it
with the installer instead (`curl ... | bash` above, or
`bash install.sh --file <the .dmg>`). It checks the published checksum and
the app's signature, and the app then opens normally.

**macOS: "Terminal would like to manage apps" or "Operation not permitted"
while installing or updating.** macOS protects installed apps. Allow it once
(*System Settings → Privacy & Security → App Management*), or quit
Prompt2Product and run the installer again.

**"Permission denied" when starting.** Run `chmod +x` on the file (see
above).

**"No suitable fusermount binary found" or "Cannot mount AppImage".** The app
needs FUSE to start directly. Install FUSE 3 (Debian and Ubuntu:
`sudo apt install fuse3`; Fedora: `sudo dnf install fuse3`; Arch:
`sudo pacman -S fuse3`), or start it without FUSE:

```bash
./Prompt2Product-*-x86_64.AppImage --appimage-extract-and-run
```

**The whole window looks blurry (Linux, Wayland).** The app runs as an X11
program, and some desktops (Hyprland, Sway, GNOME with a display scale that
is not a whole number) stretch X11 windows. Start it natively on Wayland:

```bash
ATECH_WINDOW_SYSTEM=wayland prompt2product
```

This is new and X11 is still the default; if something looks or behaves
wrong on Wayland, start it without the variable and please report it.

**The chat says Claude Code is not found.** Check `claude --version` in a
terminal. If it works there but not in the app, the app does not see the same
`PATH` (a shell function or alias does not count; on macOS, an app started
from the Dock never reads your shell's `PATH`). Set the full path to the
program in **Settings → AI engine** (for the official installer:
`~/.local/bin/claude`).

**The chat says you are not signed in.** Run `claude auth login` in a terminal,
then press **Retry** in the chat. Or use **Sign in here** in the chat's notice,
which signs you in inside the app.

**Something else is missing.** Run `prompt2product --doctor` (see
[Check your setup](#check-your-setup)). It names what is missing and the
command that fixes it. **Set up Prompt2Product…** in the gear menu does the
same steps in a window.

### Bubblewrap is installed, but does not work

On Linux the design sandbox is bubblewrap (`bwrap`). Some systems block the
kind of sandbox it makes. A security rule (AppArmor, on Ubuntu for example)
can forbid it, or the kernel can have the feature it needs (unprivileged user
namespaces) switched off. Then the setup check says "Bubblewrap is installed,
but the system blocked it", followed by bubblewrap's own message, for
example `bwrap: setting up uid map: Permission denied`.

The app still works: design scripts then run without the sandbox, and the
app tells you once what a script can still reach. To let bubblewrap work,
ask whoever looks after the computer, or look up the message bubblewrap
printed for your Linux version. The usual fix is an AppArmor profile that
allows `bwrap` to use user namespaces; turning the protection off for the
whole system is not needed. Press **Check again** in the setup window
afterwards.

**The chat shows CHECK UNFINISHED.** The computer was too busy (other
programs, or several builds at once) for the agent's design check to finish
in the 9 minutes it can wait. This is no fault in the design: the agent runs
the check again without changing anything. Builds only get slower on a busy
computer; they never fail because of it. If it keeps happening, close other
heavy programs while the agent works.

**The 3D view is empty on first start.** Use **Atech → Open Sample Crane** to
load the bundled example.

**Anything else.** Start the app from a terminal and keep what it prints. The
Report view (*View → Panels → Report view*) also shows errors from inside the
app.

## Licences

Prompt2Product contains parts under different licences. Each applies only to
its own files.

| what | licence | text |
|---|---|---|
| Atech's code: the Atech workbench (`addon/AcadAgent`), the branding and build scripts | **GPL-3.0-or-later** (copyleft: anything built on it and shared must also be GPL, with its source), with one added term: anyone who shares or sells it, or a product built on it, must credit Atech and FreeCAD | [`LICENSE`](LICENSE), [`LICENSE-ATTRIBUTION.md`](LICENSE-ATTRIBUTION.md) |
| Atech board and module 3D models, and `presets.yaml` | **CC BY-NC 4.0**: share and adapt for non-commercial purposes, crediting Atech, keeping the notices, linking the licence and saying if you changed them | [`LICENSE-models.md`](LICENSE-models.md) |
| FreeCAD and the libraries it bundles | their own licences (FreeCAD: "LGPL2+", the GNU LGPL version 2 or any later version, per its `LICENSE.html`; its source files mostly carry LGPL-2.1-or-later) | FreeCAD's list: `share/doc/FreeCAD/ThirdPartyLibraries.html`; every package: `packages.txt` (Linux: at the image root; macOS: `Contents/packages.txt`); texts: `share/doc/<package>/`, `share/licenses/`, `site-packages/*.dist-info/` in the app |
| third-party components Atech added (FreeCADMCP, Lucide, Feather, the AppImage type-2 runtime and the libraries it statically links), theme files derived from FreeCAD's own, and licence texts Atech adds for bundled libraries that lacked them | their own licences | `share/doc/prompt2product/third_party/` in the app |

**Building on Prompt2Product?** You are welcome to, commercially too, as long
as you release your work as open source under the GPL v3 (or later), with its
complete source code, just as Atech's code is. Keep this line in your app's
About or Credits screen and in your documentation
([`LICENSE-ATTRIBUTION.md`](LICENSE-ATTRIBUTION.md) has the exact terms):

> Based on Prompt2Product by Atech (https://studio.atech.dev),
> built on FreeCAD (https://www.freecad.org).

Releases up to 0.1.2 were LGPL-2.1-or-later without this term; 0.1.3 was
LGPL-3.0-or-later with it.

Inside the app, `share/doc/prompt2product/` also holds `CREDITS.md`,
`SOURCE_OFFER.txt` (where to get the source) and `ATECH_CHANGES.txt` (every
file Atech added or changed compared with the upstream FreeCAD image, measured
file by file). On a Mac that folder is in `Prompt2Product.app/Contents/Resources/`
(right-click the app, **Show Package Contents**). On Linux it is in `usr/`
inside the AppImage; to browse it without running the app, run
`./Prompt2Product-*-x86_64.AppImage --appimage-extract` and look under
`squashfs-root/usr/share/doc/`.

**Source code.** Atech's own source is this repository. The complete
corresponding source of FreeCAD and of every bundled copyleft (GPL, LGPL, MPL,
EPL) library is attached to each
[release](https://github.com/atechdotdev/prompt-to-product/releases):
`freecad_source_<version>.tar.gz`, the `copyleft-sources-*.tar` files (each
library's upstream source plus its build recipe and patches) and `SOURCES.md`,
which says what is where.

Claude Code is a proprietary Anthropic product. It is **not** part of
Prompt2Product: the app runs the copy you installed, under Anthropic's terms.
Prompt2Product is not endorsed by or affiliated with Anthropic.

The FreeCAD logo is a registered trademark (Benelux) of the FreeCAD Project
Association AISBL (FPA), which holds the rights over commercial use of the
FreeCAD name and logo. We use the FreeCAD name and the official, unaltered
FreeCAD wordmark (top of this page, from the FPA's logo kit) only to say that
Prompt2Product is built on FreeCAD and to link to freecad.org, as the FPA's
[brand guidelines](https://fpa.freecad.org/handbook/process/logo.html) and
FreeCAD's [licence page](https://wiki.freecad.org/License) allow. It is not
Atech's logo. These licences do not grant any right to use the names "Atech" or
"Prompt2Product" or the Atech logos except to describe where the software comes from.

## Credits

Prompt2Product stands on FreeCAD. Thank you to the FreeCAD project and its
community for the modeller, the geometry kernel integration and the whole
application this is built on, and to the people behind Open CASCADE, Qt,
Coin3D, Python and the many other open-source projects FreeCAD brings with it.

[`CREDITS.md`](CREDITS.md) lists the main projects we build on or ship (and
every component Atech adds), with the version we ship, its licence and where
its licence text is in the app; `packages.txt` at the image root lists all 326
bundled packages. In the app: *Help → Credits & Open-Source Licences* (also in the *Atech* menu).

## Building from source

The AppImage is assembled from the official FreeCAD 1.1.3 AppImage (fetched
from FreeCAD's GitHub release and checked against a pinned sha256), the Atech
workbench and branding in this repository, and the Atech module library.
FreeCAD itself is not recompiled.

```bash
./branding/build_appimage.sh --tree-only   # build and verify the app folder
./branding/build_appimage.sh               # ...and pack it into dist/Prompt2Product-<version>-x86_64.AppImage
dist/build/squashfs-root/AppRun            # run the built folder directly
```

On a Mac, the same app is built from FreeCAD's official macOS release (its
disk image is pinned by sha256 in `branding/upstream.env`, and the build
refuses it unless the FreeCAD Project Association's signature on it is
valid):

```bash
./branding/build_macos.sh --app-only       # build, verify, sign and smoke-test the .app
./branding/build_macos.sh                  # ...and the disk image dist/Prompt2Product-<version>-macOS-<arch>.dmg
```

Without a Developer ID the app is ad-hoc signed. Set `ATECH_MAC_SIGN_IDENTITY`
and `ATECH_NOTARY_PROFILE` to sign it with your Developer ID and have Apple
notarize it (see `./branding/build_macos.sh --help`).

Packing needs `appimagetool`. The build also needs python3 with numpy, Pillow
and scipy, inkscape, curl, and the Atech module library (`--artifacts DIR`).
The build checks itself and fails loudly when anything is missing. See
[`branding/README.md`](branding/README.md) for every option and dependency.
