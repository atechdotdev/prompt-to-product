# Changelog

All notable changes to Prompt2Product (called Atech Atelier until
2026-11-10, and Prompt To Product until 2026-11-16) are listed here.
Versions follow [Semantic Versioning](https://semver.org). Before 1.0.0, any
release may change behaviour.

## [Unreleased]

### An order of assembly that can be followed, and steps that can be seen (R1789)

From Julius, 11 December 2026, on the assembly video of a robot: a key cap
"placed floating in the air", the button under it put in before the cap,
a ring that "should slide in from the bottom and not from the side", and
cable steps where "the shell is blocking the view" of the plugs. And: "take
care in making changes that generalize".

- **The order is the plan's where it can be followed.** The plan is written
  before there is any geometry; its order was taken as it stood, and each
  step was asked one thing: is there a way in. `./check` now settles the
  order from what was built (`atech_assembly.settle`) and leaves the plan's
  only where a measurement says a step cannot work:
  - a part goes on only when something it lies against, or is joined to, is
    in place; one that nothing holds yet waits for the first part that does;
  - a part that has no way in once the part that holds it is on is fitted
    into that part first, as a module on a cable already was. The order
    inside is found by taking the finished group apart: what can come out
    goes in last;
  - a part that has no way in at its turn goes on at the last moment it
    still has one. A wrong order used to fail the check with "change the
    order in plan.json"; now it is put right and said;
  - a body the plan does not place goes on last when it still can, and
    otherwise as soon as what holds it is there. Fasteners stay last.
- **`plan.json` follows.** A part the check moved is moved in the plan's
  order of assembly too, to just before what follows it in the settled
  order; every other part keeps its place. So the printed instructions,
  the step pictures and the video say the same. The plan's own rule accepts a part listed just before
  the part it is fitted into, and the instructions say it that way ("Before
  the Shell goes on, put the Key cap into it").
- **A free way in comes first.** A snap, clip or press joint may pass
  through a little material. That allowance now only decides whether a part
  can go on; of the ways in, one with nothing in it is taken before one
  that needs the allowance.
- **Bought parts keep their place.** A body is matched to its part of the
  plan by the part's id too ("Caster_Ball" for "Caster ball (16 mm steel
  ball)"); it was "a body the plan does not list" and went on last.
- **What a step is about can be seen.** A cable step is about the two
  plugs, and its side is chosen for them. When a printed part still covers
  what a step is about, from the best side there is, the video draws that
  part see-through for the step (`atech_steps.views`: "hides"). A part
  fitted into a waiting part is watched from where it goes in.
- Surfaces are sampled densely enough to cover what is behind them: a box
  of twelve triangles used to leave holes a plug "showed" through.
- The measuring was made cheaper so that settling the order fits the time
  the check gives it: rays are tested against the triangles of their own
  4 mm strip only (the same hits), and very fine sample points are merged
  (the same verdicts and directions on the designs compared). A design
  with wheels of 290,000 triangles took 3.1 s before this change, ran out
  of the 25 s with the first version of it, and takes 7.6 s now.
- Not changed: the agent's own step pictures do not draw anything
  see-through; a part is "held" when it touches or is joined to something,
  whether it would stay there if the product were turned over is not asked;
  only straight moves along the axes are measured.

### Text on the product only where it is wanted (R1788)

From Julius, 11 December 2026: "the agent should only add text on the
product if the user has asked for it" (asked for "A robot that follows my
cat", the agent had written "hi, cat!" on the chassis).

- The design steps no longer list lettering among the details to add, and
  say: text on the product only where the person indicated it or it
  obviously belongs. The style's Lettering line and the prompt's own rule,
  which said only "no brand name unless asked", say the same.
- It is a hint to the agent and nothing checks it: whether a text was
  wanted is a matter of reading the person ("add a friendly greeting on
  the front" names no words).
- Text is no longer counted as an exterior detail. The steps ask for a
  number of details on the outside, and a line of lettering was the
  cheapest one to add.
- Not changed: 41 of the 64 examples the agent learns from carry text.

### What the app knows about a module is in one place, most of it Atech's own (R1787)

From Julius, 11 December 2026: define what the app knows about each module
in one place, in a config format; bring most of it in from `atech_docs`;
and "there should be a model for the SD card reader".

- **One record per module.** `agent_kit/modules/<name>.toml` holds what
  Atech's own sources do not say of a module: the words a prompt uses for
  it, what it needs from the product round it, how `./check` judges it, its
  lines in the manual and the QA sheet, its names in the shop and the model
  library. Until now those were tables in about twenty files, each to be
  found and kept in step when a module came or changed. Every one of them
  is now read from the records. One had already drifted: the check of
  whether the firmware does what was asked still held that the soil sensor,
  the camera and the big screen had no firmware, so it never looked for
  them in the code.
- **Atech's own page of each module comes with the app.**
  `tools/vendor_atech.py` now copies, from `atech_docs`, the page of every
  available module the app has a record for, the 14-port board's page and
  the drivers (17 pages, 49 driver files), with a manifest of what came
  from where. Internal blocks are taken out with `atech_docs`' own filter.
  Pages of modules the app does not know or Atech does not sell yet stay
  where they are, and so does any driver that is not, byte for byte, a
  file the public SDK already ships. Until now nothing of `atech_docs`
  was copied.
- **The planner is told what a module is for.** Each module's line was its
  name and the first words of the SDK's description, which is written for
  whoever codes the firmware. It is now the opening of Atech's page (what
  the module is; "Reach for it for ...", and what to reach for instead) and
  one sentence from the record on what it needs from the product: an
  opening, a line of sight, a finger's reach.
- **The agent that writes the firmware can read the module's page.** Each
  page is in its workspace as `reference/MODULE_<name>.md`: the C++ class
  method by method, the usage notes, worked examples.
- **A microSD card module.** A design may now use one (two ports; a card
  slot in its outer face). Its model is Atech's, the one the studio draws.
- **The CO2 sensor is Atech's own model now.** It was a stand-in (a button
  shell with placeholder parts, 10.64 mm tall); it is the model the studio
  draws (10.44 mm, the sensor's can standing 0.9 mm out of the lid).
- **The module models are release v1.17 of `atech-module-renders`**, the
  one the studio serves. The fourteen models the app already had are the
  same files in it.
- The mounting table the building agent reads
  (`reference/ATECH_PRODUCTS.md`, section 3) is written from the records
  and has rows for the microSD card and the CO2 sensor.

### Only modules Atech makes; an assembly video that shows every part going in (R1785-R1786)

From Julius's second trial of 10 December 2026 (a robot that follows a
cat: designed round a "motion sensor", a module Atech does not make; in
its video the button, the sensors and every wire were never seen going
in, and the wheels dropped onto their axles from above).

- **A design uses only modules that exist.** The modules a design may use
  now follow `atech_docs` (the module exists and is sold) and one release
  of the Atech SDK (firmware can be built for it). Five modules the app
  offered are held back: the motion sensor, the weight sensor and the
  power jack (Atech makes no such module), the robot arm and the stepper
  motor (not sold yet). The New project sheet does not list them, a
  prompt that asks for one is told so in the brief, the planner is not
  shown them, and a plan that names one is sent back with the reason.
  Their shapes and examples stay, and a design that already has one still
  opens and builds.
- **Brought up to the Atech SDK 1.0.0a16** (it knew 1.0.0a11 of 26
  October). The big screen, the camera and the soil sensor now have
  firmware: a design with one gets its `project.yaml` entry and the agent
  its C++ API. "Run without a board" is gone from the firmware page: the
  SDK dropped `atech emulate` on 1 November. The app asks for this SDK
  release by number and says so when the `atech` on the machine is
  another one.
- **One step brings Atech's modules and firmware in:**
  `tools/vendor_atech.py` (see CONTRIBUTING). It reads `atech_docs` at a
  pushed commit and the SDK at one release, writes the catalog and a
  record of where it came from, and `--check` says when either has moved
  on. It also compares the SDK's drivers with `atech_docs`' own (at this
  release two of 51 differ: the two screens', newer in `atech_docs`).
  Built like the studio's vendoring, except that it copies no text or
  code of `atech_docs`: this repository is public.
- **The video shows each module going into the part that holds it, and
  each cable being plugged in.** A module on a cable used to arrive
  inside the part that holds it, unseen, and its cable with it. Now the
  part waits lifted off the product; each of its modules goes into it,
  watched from the side that shows the pocket (from underneath, for a
  shell); each cable is lit and drawn from the waiting module down to its
  port on the board; then the part comes down with all of it. The step
  pictures `./check` draws for the agent show the same steps.
- **A wheel goes onto its shaft from the side.** Of several free ways in,
  the one that leads away from what the part is joined to is taken (a
  thin shaft blocks less than the measurement can tell, so "from above"
  was free too, and it was tried first).
- In the video a sideways way in is named as the picture shows it ("from
  the left" is the left of the picture).

### The agent looks at what it built, and an assembly video you ask for (R1780-R1784)

From Julius's own trial of 10 December 2026 (a cat-chasing robot whose
smooth shell had small leftover bits sticking out, and an assembly video
he could not follow).

- **The agent looks the finished product over.** When the last step has
  passed, Prompt2Product sends the agent back to look: at the product from
  its six sides, each a full-size picture (`look_front.png` ...
  `look_bottom.png`), and at the assembly one step to a panel
  (`steps_1.png` ...), in the plan's order, each step drawn from the side
  that shows it. It writes down what does not belong (a bit that sticks
  out of a smooth surface, a part that hangs in the air, a step no hand
  could do), measures, fixes it and looks again. At most two rounds; a
  round that changes nothing ends it. The chat shows these turns as
  "Looking it over (1 of 2)". `./check` draws the pictures for every
  passing build once the Form and Build steps are done.
- **The assembly video is made when you ask for it.** The view bar has an
  **Assembly video** button, by name; the "Ready to make it" notice has
  one too. No build starts a video by itself any more (it takes ten to
  fifteen minutes of every core for a product of thirty parts, and a design
  that is still changing does not need a new one each time). Press it again after a change. The two video
  settings are gone.
- **The video shows the assembly that was checked.** It follows the plan's
  order and brings each part in from the direction `./check` measured it
  can come in from; a module slides along its port, a cabled module comes
  with the part that holds it, a screw turns in along its own length. For
  each step the camera goes to the side that shows the part and its way
  in, and under the product for what goes in from below. No tumbling
  parts, no confetti.
- **It looks like a photograph of the product.** Light is added in linear
  values; every surface has a roughness; the key light stands to one side
  and throws a soft shadow; there are no ink outlines. The Atech board and
  modules are drawn from their own models and materials (the white board,
  black housings, gold pins, clear lids), as the 3D view shows them. One
  stage instead of nine themed ones: the floor of the studio editor.
  Nothing is sent to an AI engine to style the video any more.
- **The studio editor's floor, in the video and in the 3D view.** A round
  mat of dots under the design, sized to it by the editor's own rule (dots
  10 mm apart up to a product about 130 mm across, then spread in
  proportion), fading out toward its rim. In the 3D view it is display
  only: it cannot be picked, is not saved with the design, and Fit all
  does not count it.

### A plan first, three steps, and checks that can be afforded (R1700-R1759)

The round of 9 December 2026: the brief and the plan are in
[`docs/PRODUCTION_READY_BRIEF.md`](docs/PRODUCTION_READY_BRIEF.md) and
[`docs/PRODUCTION_READY_PLAN.md`](docs/PRODUCTION_READY_PLAN.md), with what
was measured at each step. For the person using the app:
[`docs/FROM_IDEA_TO_PRODUCT.md`](docs/FROM_IDEA_TO_PRODUCT.md).

- **You choose before the agent starts.** Every way of starting a project
  opens the New project sheet: what to make; a working product or just the
  shape; the look and its colours; a size; the modules you have, or "let
  the agent choose"; your printer and filament; and whether the agent
  should ask first. The choice between shape only and a working product is
  kept with each project.
- **A plan before anything is built.** About half a minute after you
  start, the chat shows the plan: what the product will have (each module
  with its job), the parts to print, what to buy, a few questions with
  choices, and three directions that differ in shape. You pick one, or
  "Surprise me", and press **Build it**. "Change the plan…" sends your
  words back to the planner.
- **The same request no longer gives the same design.** A new product used
  to start as a copy of the closest example: a car made that way kept 700
  of the toy car's 735 lines. Nothing is copied now. And because the
  planner offered the same three ideas every time, each plan now starts
  from three shape ideas drawn out of twenty-four. The hardware does not
  change with the direction.
- **Three steps in place of nine levels**: Form (the shape, with the
  hardware in its places), Build (shells, joints, everything that holds)
  and Finish (details, colour, the last check). A strip above the chat
  shows Plan, Form, Build and Finish with the time so far, and "Pause
  after this step". When a run stops (you pressed Stop, the app was
  closed, a step did not pass) the strip offers **Go on**, and the work so
  far is kept. When it is done it offers **Make it**.
- **Hardware that is right by construction.** The agent no longer types
  port numbers, cable routes and pocket sizes. It says where a module goes;
  `atech_hw` seats it on the plan's port or cables it from the nearest free
  one, routes the ribbon and measures it against the real 80 mm cable, and
  draws what holds the board and each module with the clearances that
  printed (Gustav's fit prints: 0.9 mm a side for a module pocket, 0.6 for
  the board). A ribbon or a holder that nothing changed for is not worked
  out again at the next check. Modules plug into the board unless their
  job is elsewhere:
  at most four on cables, never a two-port module; motors that drive
  wheels get ports that face each other; a two-port module only gets a
  pair of ports it seats on.
- **What passes can be put together.** With a plan, the check asks, part
  by part in the plan's order, whether there is a straight direction the
  part can come in from. A closed box round the board no longer passes. A
  wheel on a motor's D-shaft without its keyed bore, an electrical error,
  a plugged-in module on another port than planned, and a ribbon longer
  than the real cable now fail the check of a planned product.
- **The check is two and a half times faster on a heavy design** (a saved
  car: 427 s to 171 s) and finds the same things. Most of the time was one
  intersection between two parts, computed four times, that can take a
  minute when a part lies in a pocket cut with its own faces. Such
  intersections now run beside the check, several at once, with a time
  limit each; one that runs out of time is judged on sampled points, and
  the check says so.
- **A check report the agent can read.** The check printed up to 75 KB and
  the agent was shown the first 2 KB, without the verdict. It now gets a
  digest (the verdict first and last, every problem in full) and the full
  report in a file.
- **One build per version of the design.** The live preview shows what the
  agent's own check just built instead of building the same script again.
- **A usage limit pauses the run.** A used-up plan, a busy service and a
  lost session are named, with **Resume**; the run no longer rolls a step
  back and starts the next one into the same wall.
- **The assembly paper** follows the plan's order and says how a module
  really goes on: it slides in from the board's side (ports 7 and 8: from
  its ends), it is not pushed down.
- **The assembly video waits for the finished design.** It used to start
  after every clean build, also between the steps of a design.

Measured, one run each: a hinged box for earbuds, shape only, from the
request to a finished 8-part design that passes the check in 24.6 minutes;
"I want a car", a working product with two motors, a speaker, a sensor, a
light and a button, 25 parts, in 79.7 minutes. The car is over the hour
that was the aim: most of it is waiting for the check.
The whole flow is walked in the real app, with a stand-in for the AI
engine, by `tools/ui_shots/surfaces/walk.py`.

Not done in this round, by decision: Windows (a test now keeps POSIX-only
calls from growing, 58 places in 24 files), signing, the website's
download button, GitHub Actions runs, and repairing the examples that
fail the check. Nothing was run on macOS.


### The board and modules look as they do in studio (R1609)

- **No maker's name on what you make.** A product came out with "atech"
  debossed on its shell, and so did most before it: the agent was told to
  put that on the front when you gave no text of your own, and 52 of its
  64 examples did the same. Now a product carries a name only when you
  ask for one (the style sheet's "Text on the front", or in your own
  words). The examples no longer letter the name either; their model
  plates read "CL-1" where they read "ATECH CL-1". A project made before
  this keeps the name until you ask the agent to take it off.
- **A car has four wheels.** The planner is told so (the one product rule
  it has): of six planned cars, four stood on two wheels and a caster.
- **A plan that could not be saved is called that.** When Claude Code
  refuses to write in the chat's folder (it does under any folder named
  `.claude`), the app no longer asks for the plan a second time and then
  says the plan "had a fault": it says the write was refused, where, and
  that a build would be refused too.
- **The look check shows that it is counting.** The Go on button counts
  down ("Go on (87 s)"). When nobody answered, the card says so and its
  buttons are gone; they used to stay, greyed out, which read as a fault.
- **Sharp on Wayland, when asked.** The app runs as an X11 program, and
  Hyprland, Sway and GNOME at a fractional scale stretch such a window:
  everything was blurry. `ATECH_WINDOW_SYSTEM=wayland` starts it natively
  on Wayland (measured on Hyprland at 1.33: sharp, same 3D picture). X11
  stays the default until more of the app has been used on Wayland.
- **The same models as studio.atech.dev.** The 14-port board, the USB-C
  module and the twelve modules with Atech CAD are now the files of renders
  release v1.15, the release studio draws (they were v1.7, and v1.5 for the
  board and USB-C). The board's top is white inside its black frame, with
  black port numbers; the motor's shaft is steel.
- **Parts are shown at rest, as in studio.** Displays are blank, the grid
  LEDs are unlit white, and the knob's lit ring sector is not drawn. The
  release ships these lit and moving for the website; studio lights a part
  only while its emulator drives it, and nothing drives them here.
- **Nothing a fit check measures changed.** Every model's bounding box is
  equal to 0.01 mm and the board's 14 ports are measured at the same places.
  The STLs are untouched.
- `projects/vendor_renders.py` takes one release whole and records each
  file's sha256 in `models/glb/RELEASE.json`; `--check` compares the files
  with it. Before and after, as the app colours the parts (an offline
  preview, not a picture of the app):
  [`docs/screenshots/models/renders_v115_before_after.png`](docs/screenshots/models/renders_v115_before_after.png).
- Not the same as studio yet: the **CO2 sensor**. Studio draws Atech's own
  CAD of it; here it is still the stand-in built from a button shell,
  because taking the real one changes the mesh the fit checks measure.
  The micro-SD module and the 10-port board are not in this app.

### A style for every project (R1401-R1408)

Designs came out looking alike: a cream or graphite rounded box, coral
keys, a dot grille and "ATECH" on the front. The agent's instructions asked
for that look, and there was no place to ask for another.

- **Pick a look.** Under the prompt on Home, in a bar above the chat box and
  in a Style window: eight looks (Sweet and bubbly, Retro radio, Workshop
  tool, Chunky toy, Low-poly neon, Art deco, Calm and simple, From nature),
  "Agent's choice", and "Surprise me". Each look has its own edges (round,
  chamfered, sharp or faceted), surface (flutes, ribs, dimples, facets,
  tiers), feet, lettering font and three colour sets.
- **Make it yours.** A text for the front (a name, up to 24 letters) takes
  the place of "ATECH"; a small symbol or your own drawing; who it is for;
  mood pictures, which are read for mood and colour and not copied. "Make
  this my taste" keeps a look as your default for new projects.
- **A colour change is free.** The model reads its colours from the
  project's style, so a new colour set redraws it at once with no agent
  reply. A change of form is one more agent reply, and the button says so.
- **The agent follows the style.** The style is in its instructions on
  every turn, the design levels ask for that look (a crisp or faceted look
  no longer fails the "no sharp edge" step), and it is told not to keep the
  seeded example's colours and lettering. The instructions also got
  shorter: about 40,100 characters before, 31,300 at most now, inside the
  32,000 limit that had been broken since R600.
- **Look check.** In quality mode the design stops once after the first
  rough shape and shows it: Go on, Change the style, or Tell it what to
  change. It goes on by itself after 90 s; a switch in Settings turns the
  stop off.
- **New shapes for the agent.** Flutes, ribs and dimples that follow a
  curved body, a low-poly outside over a smooth inside, stepped tiers, more
  foot shapes, eight named fonts, a name round a wheel or rim, and a
  drawing turned into an outline. Each checks its own result; when one
  cannot do its job the check says so and the build goes on.
- The style travels in the project file and comes back with undo.

### A cleaner, more even app (R1540-R1575)

- **Dark mode can be read.** Labels, check boxes and radio buttons of plain
  windows were black on the dark theme (contrast 1.1 to 1); they follow the
  theme now.
- **Every window fits a 1280 x 720 screen.** Settings (it was "Agent
  Settings") is now pages that scroll, with a page for your style.
- **One look for buttons and text.** The brand fonts (Inter and Geist Mono)
  now ship with the app, so text no longer falls back to the desktop's
  font. Buttons come in four kinds and three sizes everywhere. A test
  counts stray colours and sizes per file and lets the counts only go down.
- **Less to look at.** The sidebar head is three rows (134 px, was 186).
  Home has one main button, "Start"; "Make it" stays the name of the
  product window. The view bar has 11 controls in groups (it had more than 20); every
  tool and shortcut is still there.
- **Clear notices.** "AI engine not found" and "not signed in" are one short
  text, the command with a Copy button, and one main action.
- **Ctrl+K** opens a list of commands you can search.
- Wording: one name per feature, the right shortcut names per system, no
  file names on cards.

### After the review: fixes, and fifteen more examples (R1599-R1603)

A last review of the whole round by seven readers, each finding checked by
a second one, found these. All are fixed.

- **The app no longer writes or reads through a link in a chat folder.** A
  design script cannot leave its sandbox, but it can write its own chat
  folder. The look check saved its picture there by name, and saving a
  project copied files from there; a link left in the folder could make the
  app overwrite, or copy into the project file, a file outside it.
- **Fifteen more examples build again** inside the port rules (R1600): air
  monitor, arm dock, ball launcher, cloud lamp, coffee scale, desk fan, desk
  organizer, desk robot, filament dry box, focus cube, follower counter,
  fortune ball, hydration coaster, key hook and macro pad. Each keeps its
  modules and parts. The **toy car** follows (R1605): its board is turned
  half round so the USB-C port is at the tail, and its five ribbons are
  routed again so none twists. 35 examples still fail `./check`; they are
  named in
  [`docs/CAD_WORKFLOW_MERGE.md`](docs/CAD_WORKFLOW_MERGE.md).
- **Drawing sheets cannot freeze the app.** Each sheet is drawn in its own
  process and stopped when its time is up. A part with 797 faces blocked
  Make it for over 150 s; the pack now takes at most about 10 s and names
  the part it left out.
- **The style tools hold up in a real check.** A product written the way
  the agent is taught failed `./check` in all three looks tried, because
  its feet only touched the body; it passes now. The check says when a
  style tool could not do its job, and its edge line tells round,
  chamfered, faceted and plain sharp apart.
- Unchecked check boxes and radio buttons could not be seen in dark mode.
  Settings no longer undoes what the setup window just set. A restyle no
  longer throws away what you had typed. The update check box starts
  unticked. The notice before the first message names the style data and is
  shown once more.
- The mesh tool's notices credit the libraries built into it. The release
  script publishes the newest release with `latest.json`. CI runs the
  design counts and the round's style and window tests.
- **The app opens on systems with a newer graphics driver** (R1608). On a
  current Linux with Mesa 26.3 and an AMD card it stopped before any window
  with "Could not initialize GLX": the system's driver was handed the older
  libdrm that ships inside the app. The app now uses the system's libdrm
  when it is as new or newer, and its own copy only when the system has
  none or an older one. Seen and fixed on one machine (AMD); other cards and
  older systems are covered by tests of the choice, not by a real launch.

### How strong it is, how it drives, drawing sheets and mesh cuts (R1500-R1539)

What Gustav's own tools did by hand, the app now does on its own
([`docs/CAD_WORKFLOW_MERGE.md`](docs/CAD_WORKFLOW_MERGE.md), "Gustav's
features in the app").

- **How strong it is.** A part that carries a load (a hook, a clip, a
  mount, an axle) gets a strength test on the computer. The agent says
  where the load goes and what holds the part; the check works out the
  safety factor and draws where the part is under the most stress. The
  product pack and Share get a page, "How strong it is", in plain
  sentences, with the pictures. The shipped bracket holds 50 N with a
  safety factor of 5 (measured: 2.2 to 3.4 s the first time, 0.02 to 0.04 s again).
- **How it drives.** A design with driven wheels gets its speed, the
  slope it tips over on and, when the motor's data allows it, the hill it
  can climb. The same page says it under "How it drives".
- **Drawing sheets.** The pack and Share get a `drawings/` folder: one
  sheet per printed part (up to 12) with three views, the overall sizes
  and a hole table. Bought screws and nuts get none.
- **Cutting a mesh.** On Linux, an STL or 3MF you bring in can be cut and
  joined in seconds and comes back as one clean solid (the manifold3d
  library, now part of the app). FreeCAD's own mesh cuts can crash it, and
  the agent is told never to use them.
- **What the agent knows.** A short list of designs people rejected on
  sight, read at the first design level; where every size came from; and
  how many details a style asks for (minimal about 12, balanced about 18,
  rich about 25).

Known limits: the strength results do not travel inside the project file
(they come back after the agent's next check on the other computer);
nothing of this was tried on macOS. The drive check was first proven on the
toy car's rear axle built alone; since R1605 the whole car builds and the
check runs on it (about 0.08 m/s, tips at 65 degrees to the side).

### Style: tested with the real agent, and a user guide (R1409, R1411)

- **Style test runs.** The test harness can now run an item with a style
  (a look, or a look with your own text and symbol), with design levels
  off, and stop after a given design level (`--style-file`,
  `--max-level`). `tests/eval/style_compare.py` checks each result again
  and says PASS, FAIL or CANNOT DETERMINE for: colours on the palette (by
  area), edges, your text on the front, use of the style's colours in the
  code, and a free colour change with no agent turn. Results:
  [`docs/STYLE_EVAL.md`](docs/STYLE_EVAL.md). The workshop wall hook
  passed every measure; the cars could not be measured, because the
  seeded toy car failed `./check` (USB-C on port 7) and each agent spent
  its level 1 turn on the hardware. The toy car is fixed in R1605, and
  the three cars were then run: three clearly different cars, the two
  styled ones 90 % and 100 % on their colour sets, a colour change free
  on both. The name asked for is not on the car at level 1.
- **Level 1 in a styled chat** now asks for `S.color(role)` on every part.
- **User guide.** [`docs/STYLE.md`](docs/STYLE.md): where to pick a style,
  the eight looks, the style sheet, what a change costs, the look check.
- **Fixed.** A style change in the look check while the app is busy is
  not saved, and the look check stays paused until you choose. Your own message resets the look check's
  redo count. A reopened chat keeps its place. The brief's colour line
  follows a free colour change. Mood pictures you did not use are removed
  from the temporary folder. The style chips on Home and the style bar
  above the chat box keep their size.

### Setting up, checking and updating the app (R1450-R1489)

A new user had to read the README to learn that the chat needs Claude Code,
how to install it and how to sign in. Now the app does it with them.

- **Set up Prompt2Product.** When the AI engine is missing or you are not
  signed in, a window opens at the first start and walks you through it:
  the AI engine (with "Install it for me"), the sign-in (in the window; you
  paste the code from the browser), the design sandbox, your style and the
  update check. It shows every command before it runs, never runs `sudo`,
  and nothing is installed until you click. Once you finish it, it never
  opens by itself again; open it from the gear menu or Settings. The tour
  opens only when setup is not needed.
- **The chat notices.** "Install Claude Code" and "Sign in here" in the
  chat's notices open that step. After you fix something, in the window or
  in a terminal, the chat checks again by itself: when setup reports a
  change, and when you come back to the app (at most once per 5 s).
- **Check your setup from a terminal.** `prompt2product --doctor` (and
  `--json`) prints what the app needs and the command that fixes what is
  missing, and exits 0, 1 or 2. On macOS it is
  `Prompt2Product.app/Contents/Resources/bin/prompt2product-doctor`.
- **The applications menu (Linux).** A downloaded AppImage offers to add
  itself to the applications menu, and to replace an older version there.
- **Update check, off until you say yes.** Once a day the app asks GitHub
  for a small file that names the newest version. Nothing about you or your
  designs is sent, and it never downloads or installs anything by itself.
- **One repository name and the real version** in the installer, the
  README, the app and the release files; `latest.json` is published with
  each release; `docs/RELEASE_CHECKLIST.md` lists the release steps;
  `site/download/` is a tested reference download page for the website (not
  live this round).
- **Windows, phase 1.** Stopping a turn no longer needs `os.killpg`, and
  `freecadcmd` is found by its Windows names. There is no Windows build;
  `docs/WINDOWS_PORT.md` says what stops one.

MEASURED (offscreen, the built tree's python, the fake claude and
installer): `test_fresh_user_r1481` goes from the doctor exiting 1 through
install, sign-in, sandbox, style, updates and Done to the doctor exiting 0
with no notice left in the chat; skipping the sign-in leaves the doctor at
1. The installer ran once for real in an Ubuntu 24.04 container (exit 0,
14.2 s). Not tried: a real sign-in, a real desktop menu, macOS and Windows.

### The UI is measured, and the last review findings are fixed (R1590)

- **UI numbers.** `tools/ui_shots/ui_numbers.py` measures the pictures
  `grab_ui.py` takes: every window fits the screen, every text measures at
  least 4.5:1, no button is clipped, the sidebar head is at most 136 px,
  the view bar keeps its label, the bundled fonts are in use, and no step
  failed. Each check says PASS, FAIL or CANNOT DETERMINE.
- **Readable status words.** The chat's "working", "built" and "failed"
  pills, Home's subtitle and the composer's style bar in dark mode now
  measure at least 4.5:1.
- **Nothing squeezed.** The buttons of the engine notices wrap onto a
  second line; a long project name ends in "…" in the project picker.
- **Plain words.** Messages say "Press Details to see why" instead of
  pointing at the Report view; a failed build names "line 7 of the
  script"; the share and order windows name your file manager on Linux.
- **The first message from Home arrives.** On a new install, Start on
  Home showed the data notice in Home's chat, and switching to the new
  project's chat took the notice and the message away. Now both appear in
  the project's chat.
- **Home's style chips** use the whole row; a single button there keeps
  its own width.
- [`docs/UI_SYSTEM.md`](docs/UI_SYSTEM.md) explains the scales, the
  buttons, the text colours, the slots and the lint.

### A busy computer no longer fails a build (R1310-R1360)

"Make me an RC car" stopped at level 5 of 9. The agent ran `./check` six
times, and each time it was killed at its 210 s hard stop with no result.
`model.py` itself had built in 30-45 s each time; what ran out was the
checker's own work after it, on a computer at load 27. The message said
"make the build lighter", so the agent removed its own level-5 features.
Now a time limit stops only a runaway (a script or operation that never
ends), never a slow computer
([`docs/BUSY_COMPUTER.md`](docs/BUSY_COMPUTER.md)).

- **Own time.** Every time limit and budget counts the time the build
  had the processor (`agent_kit/atech_clock.py`, read from the kernel's
  per-thread record on Linux), not the time it waited for other programs:
  model.py's limit (180 s in quality mode, 60 s in fast mode), the
  analysis budgets, the fillets, and the OCCT hang guard. A busy computer
  now judges and builds the same parts as an idle one.
- **Only model.py has a limit.** The checker's own work after it is never
  cut short by that limit.
- **CHECK UNFINISHED.** `./check` answers within 9 minutes of being asked
  (the agent's shell gives a command 10). When the computer is too busy to
  finish by then, its last line is `CHECK UNFINISHED: the computer is busy
  - <where it was>`, exit code 4. That is never a CHECK FAIL, and never
  "make the build lighter". The agent is told to run it again unchanged,
  and the agent's shell now always allows a command 10 minutes.
- **Studio's own build** is stopped only when it hangs: model.py past its
  own limit, no sign of life for 10 minutes, or 30 minutes in all. It is no
  longer stopped at the limit plus 5 s of wall clock for the whole job.
  Live previews run at a lower priority than your other programs and the
  agent's check.
- **Security (R1325).** `./check` read two files back from the folder the
  sandboxed build can write, and used them in shell arithmetic outside
  the sandbox. A `model.py` could plant `a[$(command)]` there and have the
  command run with your rights. Those files now live outside the sandbox's
  reach, and only digits are read from them.

MEASURED (the RC car's level-5 `model.py`, the real `./check` under
bubblewrap, a busy loop twice over on every core, load 55-60 on 24 cores):
before, `CHECK FAIL: no result (it ran past the hard wall-clock stop of
210 s)` with "Make the build lighter"; after, `CHECK PASS` in 441 s with
0 problems (model.py: 72 s of wall clock, 33 s of its own time).

### Ribbon cables no longer run through parts unseen (R1300)

A ribbon bent across its width (in the direction of its 14 mm side)
tighter than half that width folded inside out: its inner edge ran
backwards. The solid still counted as valid, but its volume was wrong
or negative, and the overlap test, a boolean, found nothing. `./check`
therefore passed cables that ran through walls. In the lamp with its old
35 mm column, 667 of 895 points of the button's ribbon were inside the
shell.

- **The ribbon itself:** its twist is now worked out along the curve,
  so that wherever the curve bends hard, the ribbon bends over its flat
  side. A ribbon whose volume shows it still runs through itself is
  refused, with where the problem is and what to move: a bend too
  tight, or a twist too fast (half a turn in 1 mm).
- **Faster overlap checks against module meshes:** most points are
  judged against the ribbon's tessellation, and only those near its
  surface by OCCT.
- **`./check`:** a part with a negative volume is reported as INSIDE OUT.
  Its overlaps are judged on sampled points, not on a boolean that
  cannot see them.
- **Bedside lamp:** the button's ribbon from port 6 now turns forward
  first and runs level while it twists flat, and only then drops to the
  key. It passes `./check`, and the same lamp with a 35 mm column now
  fails on that ribbon.

### The two projects the app ships with build again (port 8 and 12)

"Bedside lamp" had its USB-C module on port 2 and its globe light on
port 8; "Weather station" had its screen on 11 + 12 and its USB-C on 7.
Port 8 takes the USB-C module only and port 12 a button only, so neither
built. Both are laid out again and pass `./check`.

- **Weather station:** USB-C on 8 (the right side now), the screen on
  10 + 11 with the lens over it, the keys on 2 + 3 under it, the alert
  light on 14. Port 12 stays empty. The screen cannot go on 3 + 4 either:
  those two ports are 20.2 mm apart and the screen's connectors 20.0, so
  it does not seat there.
- **Bedside lamp:** the board is turned so port 8 is at its bottom; the
  USB-C module is cabled from it into the foot, its socket in the foot's
  right side. The globe light rises from port 7, the window lights are on
  2 and 10, the touch button is cabled from port 6. The column is 10 mm
  wider (80 mm) so port 6's ribbon, which leaves the board's edge
  sideways, has room to turn down into the foot; the lamp is 130 mm across
  instead of 120.

### Parts that fit and print: what Gustav's printed parts taught (R1200-R1295)

Gustav's cad-workflow makes parts that fit because every print result goes
back into a number. Its knowledge is now in the app. The plan, the
decisions, the measurements and what a review of the work found are in
`docs/CAD_WORKFLOW_MERGE.md`.

- **A wheel on the DC Motor's shaft is keyed to it.** The motor's shaft is
  a D (3.0 mm round, 2.5 across the flat). The app's own number for the
  bore was 3.10 / 2.60, the size Gustav had to drill open, and no kit call
  cut it: wheels got a round 3.3 mm bore, which has no key, so only
  friction turned them. The bore is now 3.4 / 2.9, the size that printed
  and has shipped with kits (in PETG and PETG-CF; there is no PLA print
  on record). `cad.motor_shaft(motor)` measures a seated motor's shaft
  (its tip, its direction, the side its flat is on), `cad.d_bore` cuts the
  keyed bore and `cad.wheel(..., flat=...)` puts it in the hub. The bore
  goes in from the hub's face toward the gearbox, the way the shaft
  points. In a part thinner than the bore is deep, `cad.d_bore` keeps
  1 mm of floor when the whole 8.8 mm shaft still goes in, and goes
  through the part otherwise; it says which. The "Two-wheel base" starter
  had the round bores; its wheels now push on with the D-bore.
- **Fit numbers say where they come from.** A value proven on a print has
  the tag P and a source (who, when, which printer and filament, where it
  is written down). Only two numbers have it: the D-bore and its depth.
  How much a printed hole shrinks (about 0.25 mm under its drawn size) is
  worked out from how those bores fitted, not measured on a hole.
  `cad.shaft_hole` draws a hole so that it prints with the fit you name.
  On a 3 mm shaft `"press"` is 3.3 (the motor bore that went on warm) and
  `"push"` 3.4 (the one the wheels shipped with), carried over from the
  D-bores to round holes; `"running"` 3.5 and `"clearance"` 3.75 are
  assumed, and so is the 0.3 mm a sleeve is drawn wider than its
  hardware. A printed pin pressed into a printed hole was drawn at the
  hole's own size; it is now drawn 0.15 mm a side smaller, the same press
  fit.
- **Fit test.** Export and share > Fit test makes five pucks with bores
  from 3.2 to 3.6 mm and a plate with three windows for a module (as
  Gustav's own test print), each marked with dots: 4 dots is 3.4 mm, 3
  dots is 0.3 mm a side. Say which puck was snug on the motor shaft and
  which window the module slid through, for which printer and filament.
  For any other printed fit, say whether it fitted, was too tight or too
  loose, and by about how much. Every design after is drawn with those
  numbers. They are kept per printer and filament in
  `~/Documents/Atech Products/fit_user.json`, and a design uses the ones
  for the filament Bambu Studio has selected: results from PLA are not
  drawn into a PETG print. The window says whose results the next design
  uses. Only fit values can change, by at most 1 mm; board sizes, ports
  and seat tolerances cannot.
- **The agent's check looks at printing.** For each printed part: which
  side goes down (as Export lays it), the first layer's area, how many
  pieces it is in and how wide its lines are, and how much hangs over air.
  A first layer narrower than two extrusion lines, or a larger part with
  no flat side, is a warning. For each motor shaft and each pin in a hole:
  the clearance left once the hole has shrunk in printing, and the fit
  that is. A round bore gripping a motor's D-shaft is a warning; a D-bore
  whose flat is turned away from the shaft's flat is a note. A size the
  design script marks `# MEASURE:` is listed, so the reply says it is
  assumed. None of this fails a build.
- **Print slices with every setting.** Bambu Studio's command line reads
  only the preset file it is given, not what that preset inherits, and not
  the printer's own start G-code, which is kept in separate files. Print
  passed it exactly those files. Each preset is now written out whole
  before slicing, and the process names the build plate: without it the
  command line slices for the Cool Plate, and stops for a filament that
  does not print on it (Gustav's note names PETG-CF; PETG has no bed
  temperature for that plate either). The plate is the printer's own
  default, never one the printer or the filament rules out, and the
  result says which plate to use. When some of the printer's own G-code
  is not found, the result names it and asks you to slice again in Bambu
  Studio; before, nothing was said. Print and the Share window both say
  it. The
  sliced file also gets the printer's model id, as a precaution (Gustav's
  notes do not confirm that a printer refuses a file without it). Bambu
  Studio is also found on Linux; it was looked for as a macOS app only.
  The print plan in the product pack says which side of each part goes
  down, its first layer, and why supports are needed.
- **Screw bosses take heat-set inserts.** `cad.screw_boss(kind="insert")`.
  The agent's instructions have named this option since R511, but it did
  not exist, so the first try raised an error.
- **Strength by hand.** `atech_mech`: a cantilever, a strip on two
  supports, a snap hook's strain, a pin in shear, a press fit, each with a
  safety factor. Stiffness and strength are data-sheet values; the
  knock-down across layers, the yield fraction and the snap strain are
  design assumptions. None is measured, and the module says so.
- The agent's TRAPS file has seven lessons from printed parts and three
  rules of Gustav's workflow, and its fit rules name the new calls.
- **Found by the new check, not fixed here:** five examples put a part on
  a motor's D-shaft with a round 3.3 mm bore, which has no key: the toy
  car (four wheels), the RC tank (two sprockets), the desk fan and the pet
  feeder (their rotors) and the photo turntable (its pinion). `./check`
  warns about each. The examples are left as they are for now.
- **Not tried on a real printer or a real Bambu Studio.** The printed
  numbers are from Gustav's printers (Bambu H2S, H2D and X2D; PETG and
  PETG-CF). The slicing changes follow his notes and his real H2S preset
  files, and are tested against a fake support folder, because this
  machine has no Bambu Studio. The app does not yet ask how a print came
  out: the Fit test window is where a result is told to it.

### Port 8 is the USB-C port, port 12 the reset port

- **Port 8 takes the USB-C module and nothing else, and the USB-C module
  goes on no other port.** **Port 12 is the reset port: only a button (the
  board's reset button) goes there**, and most products leave it empty.
  The two housings look like every other port, so until now the app let
  any module go there and only warned.
- The Atech library refuses anything else: placing, cabling, moving or
  swapping a module onto a port it may not use stops with the rule in one
  sentence, and the port check fails it (`port_rule`), so `./check` and the
  build fail and the agent is told to move it.
- The Atech modules page offers only the USB-C module on port 8, only a
  button on port 12, and the USB-C module on no other port.
- The electrical suite reports a broken port rule as an error with its fix,
  and a button on port 12 as the reset button, which the firmware never
  sees (it is left out of project.yaml). "Whether ports 8 and 12 work as
  module ports" is no longer listed as unknown.
- The agent's prompt, API card and hardware reference state the rules.
  Starter projects never put anything on port 12.
- A document that already has a module on such a port still opens and
  re-seats. The Modules page and the port check say what is wrong with
  it, and a build that only carries it along gets a warning, not a
  failure, because only the user can move their own modules.
- **Not done yet:** 52 of the 64 examples still put the USB-C module on
  another port (most on port 7) or a module on 8 or 12. Until they are
  moved, those examples fail `./check`. The same goes for some test
  fixtures built around the old placements: the car and many-hole cases
  in test_kit_round12 (USB-C on 7, speaker on 11 and 12, a sensor cabled
  to 8), the night light in test_agent_kit (USB-C on 5: R152, R164) and
  the R164 socket probe. fc_atech_cad's socket_opening case now prints
  SKIP (USB-C on 5).

### Ten more example products, one in each kind; six new gallery kinds (R1030)

- **Ten new examples to start from**, each passing ./check and every
  restyle knob's ends: a tea timer whose arm lifts the bag out of the cup,
  a fetch machine for dogs, a mailbox flag that pops up when post arrives,
  a water reminder coaster, a star projector for a child's room, a
  filament dry box, a mole bop game, a now playing record stand, a
  drawing robot and a who's home key hook. Each has its own picture in
  the gallery, and the agent forks it for matching requests.
- **The gallery has six new kinds:** Kitchen & food, Pets, Outdoor &
  garden, Health & fitness, Kids & learning and Workshop & making.
  Sixteen older examples moved to the kind they belong to (the cat wand
  and pet feeder to Pets, the coffee scale and sourdough jar to Kitchen,
  the bird cam to Outdoor, and so on).
- **"New" is a filter, not a kind.** The newest examples keep their own
  kind, with a NEW tag on the card; every card now shows its kind.
- Existing installs get the new examples (default projects version 5).

### From the prompt to a product someone can make, use and test (R1100-R1190)

- **The prompt becomes a brief.** The first message of a chat is read into
  a brief (BRIEF.md in the agent's workspace): the Atech modules it asks
  for and why ("two buttons", "no screen"), the size it must fit ("120 x 80
  x 60 mm", "pocket-sized"), power, where it lives, colours, how many, what
  it should do ("when the button is pressed, it plays a tune") and the
  questions still open. Later messages update it ("add a speaker", "make it
  150 mm wide"). It ends in **Done when**: the product's acceptance criteria.
- **./check says whether the design is what was asked for**: BRIEF lines,
  each criterion met, not met or not known (never guessed), and a PRINT line:
  the smallest Bambu printer every part fits, plates, filament and a rough
  time. Information only; no gate changed.
- **Firmware from the brief.** When the agent wrote no code, the product
  pack writes project.yaml's code from the brief's behaviours, with only the
  calls the Atech SDK documents (buttons, knob, motion, temperature, CO2,
  distance, tilt, shake, sound level, timers; tones and tunes, the light's
  colours, the screen, the motor). A seven-behaviour product built with the
  real SDK for the ESP32-S3. Guessed thresholds are named so you can tune them.
- **The product pack has every paper**: brief, done when, print plan per
  Bambu printer, costs (your prices and the atech.dev quote; nothing
  invented), what to buy with exact screw sizes and a one-screw-type hint,
  the user manual, a one-page quick-start card, the product label, the test
  by hand and the changelog (versions: what changed since the last pack).
  Share carries them too, and its status says whether it was tested by hand.
- **Make it shows it**: a "Prompt to product" card (brief, print plan,
  cost, tested, version, open questions), **Test by hand** (pass, fail or
  skip each test, with a note) and the brief.
- **Headless**: `freecadcmd acadagent/p2p_make.py` with P2P_PROMPT and
  P2P_EXAMPLE or P2P_FCSTD makes the whole pack with no window.

### Ten new example products, a landing-page Home (R980, R990)

- **Ten new examples to start from**, each passing ./check at every resize
  knob's ends, with a gallery picture and a shipped default project: Cloud
  lamp (flashes lightning to music), On air sign (lights up when you talk),
  Air theremin (play it by waving your hand), Coin counter pig, Sourdough
  monitor (a jar lid that tracks the rise), Dice tower (counts and announces
  rolls), Cat wand toy (waves a feather when the cat walks by), Drum pad,
  Pill reminder and Fortune ball. They are the gallery's "New"; the ten
  products from R940 moved to their own kinds. Existing installs get the
  new default projects on the next start (manifest version 4).
- **Home is a landing page**: "What will you make?" - describe a product
  and Make it starts a new project and sends it to the agent - with example
  ideas, Explore (picture cards of the examples, by kind), Start simple,
  Your projects (search, bigger thumbnails, Show all), Bring your own model
  (import, and where to find models) and the credits. It no longer shows the
  3D view through it.
- The view bar's "Ask about this view" is now **Add screenshot to context**.
- The **Exploded view** card is a tidy segmented card under the navigation
  cube, and never shows unstyled.

### From prompt to product: Make it, and an electrical engineer suite (R1000-R1006)

- **Make it** (the chat's "Ready to make it" card when a design is done, the
  Atech menu, the Atech modules page, right-click Export and share): the
  design's road to a product in seven steps (Design, Electronics, Firmware,
  Parts list, Print, Assemble, Get it made), each with its state and the
  button that does it.
- **Make the product pack**: one folder in Documents/Atech Products with
  the print file (3MF), a STEP, the parts list, assembly steps written from
  the design, the electrical report (PDF and Markdown), the wiring diagram,
  the block schematic, the power budget, a connection list and netlist,
  the firmware's project.yaml, and **product.html**: the whole product on
  one page that opens in any browser.
- **Electrical suite**, one window for the design's electronics:
  - **Overview**: a verdict ("Ready to wire", "Fix first") and rule checks,
    each with its fix: no power module, a module on a port the Atech SDK
    refuses (with the free ports that would work), a 2-port module off a
    pair, ports 8 and 12, a robot arm without a power module, a stepper's
    own 12-24 V supply, more than 4 PWM motors, stale or missing cables, a
    power budget over the supply.
  - **Schematic**: a block schematic. The board, each module's chip and
    bus (I2C, SPI, I2S, UART, digital) and its Line A/B roles and I2C
    address, quoted from the Atech SDK.
  - **Wiring** (below), **Ports** (all 14: what the SDK lets each do, who
    uses it, its line roles) and **Bring-up** (a first-power-on
    checklist from the SDK's events and actions, ticked off as you go).
  - **Power**: the 5 V budget against the supply you pick (computer USB
    port, USB-C charger), planning figures from chip datasheets where they
    matter (the ESP32-S3's Wi-Fi bursts, the LED grid, the 3 W speaker
    amp), your own measured values in their place, and how long a power
    bank lasts.
  - **Firmware**: project.yaml from the design (or the one the agent
    wrote), and the Atech SDK's Check, Build, Run without a board
    (the SDK's emulator), Flash to board, Board health and Watch events,
    with the output live. Without the SDK it says how to install it, or
    lets you pick an `atech` already installed.
  - **Export**: the report as one PDF, the connection list (CSV), the
    netlist (JSON) and every drawing as PDF, PNG or SVG.
- Facts carry their source (Atech SDK, chip datasheet, you). Pin numbers,
  module currents and wire colours are never invented: they are not
  published, and the suite says so.
- `./check` prints one `ELECTRICAL` line on Atech builds (errors,
  warnings, notes and the power budget); it changes no verdict. The
  agent's API card says what the suite does and to point the user to
  Make it when the design is done.

### Wiring diagrams (R960-R963)

- The Atech modules page has a **Wiring** button: a diagram of which port
  each module uses, plugged in or by cable (with the cable's length), and
  which power modules the design has, followed by the Atech SDK's cautions
  in full and a list of what is not known yet. It follows every change to
  the design while it is open.
- **Export wiring…** saves it as a one-page PDF, a picture (PNG) or an SVG,
  ready to print for the bench or to show in a video. **Open large…** shows
  the full sheet. The Atech menu has **Wiring diagram…**.
- The diagram is port-level on purpose: each port carries DATA1, DATA2,
  GND, 3.3 V, 5 V and a rail labelled 12 V, but which pin is which is not
  published yet, so it never shows pin numbers, wire colours or currents.
- Ports 8 and 12 are marked where a module other than USB-C uses them,
  quoting the two sources that call them reserved.
- `./check` says how each module connects ("plugged in", "by cable 82 mm"),
  prints a `WIRING power modules:` line, and adds a note when a design has
  a robot arm (its 12 V rail needs a power module) or a stepper (it needs
  its own motor supply). The agent's API card tells it to name ports, never
  pins, and to ask before adding a power jack.

### Ten new examples, an examples gallery, and import a model to change it

- **Ten new example products**, each with the Atech board and real modules
  inside: Hype button, Debug duck, Plant pal, Tiny TV, Focus cube, Pixel
  camera, Bird feeder cam, Follower counter, Coffee scale and Photo
  turntable. The agent starts from the right one when you ask for one ("a
  rubber duck debugger").
- **Examples gallery**: Home shows a short row and **All examples**, a
  window with a picture of every example product (37), grouped (New,
  Robots & vehicles, Home & living, Desk & creator, Sound & games,
  Sensors & smart home) and searchable. Also in the right-click menu:
  Examples….
- **Import a model to change** (Home, and the right-click menu): pick STL,
  3MF, GLB, STEP or OBJ files from MakerWorld, Printables, Thingiverse,
  Sketchfab, a scanner app or an AI 3D generator. They come in exactly as
  they are, as a new project; then say what to change ("make the hole
  2 mm wider", "fit the Atech board inside"), or pick one of the
  suggestions. Several files go side by side. Dropping 3D files on Home
  does the same.
- **GLB and glTF files** open, import and can be named in the chat, in
  their own colours and parts (glTF is read in metres). Draco or meshopt
  compressed files are refused with how to export them without it.
- An imported file's own parts touching each other (a part pressed into
  another, an open scan mesh) are no longer sent back to the agent as
  problems to fix.

### New name: Prompt2Product, made by Atech.dev

- Atech Atelier is now called **Prompt2Product**. The app, its window,
  icon label, splash screen, installer, disk image and AppImage carry the
  new name; the only Atech branding left is "Made by Atech.dev" (on the
  splash, Home, About and Credits).
- Your work comes with you: on first start the app copies your chat index,
  trusted builds, parts library and macros from the "Atech Atelier" folder
  (or an older "Atech Studio" one, or a "Prompt To Product" one from a
  development build of 10-16 Nov). The old folder is never changed or
  deleted. On Linux the launcher copies the whole profile, settings
  included; on macOS FreeCAD's own preferences start fresh.
- You stay signed in to your Atech account (the Keychain entry keeps its
  name).
- The installer replaces an installed "Atech Atelier" (or "Prompt To
  Product") app, and on Linux removes its old launcher (`atech-atelier`,
  `prompt-to-product`) and menu entry.
- New ids and file names: `dev.atech.Prompt2Product`,
  `Prompt2Product-<version>-…`, `prompt2product`. The GitHub repository is
  now `atechdotdev/prompt2product` (GitHub redirects the old address); the
  atech.dev pages keep their addresses for now.
- Developer variables `ATELIER_*` are now `P2P_*` (`P2P_PARTS`,
  `P2P_USD_DIR`, `P2P_MUJOCO_DIR`, `P2P_NET_TESTS`).

### atech.dev, one click away

- Home has a new **On atech.dev** row of buttons right under its title:
  community builds, the board and modules, the docs, and what's new in
  Prompt2Product.
- "Made by Atech.dev" under the Home title opens atech.dev, and the line at
  the bottom of Home links Community, Shop, Docs and What's new.
- The sidebar shows an "atech.dev" link next to "Based on FreeCAD", and the
  account menu has "Docs on atech.dev".
- On the site, atech.dev/atelier (also at atech.dev/prompt-to-product) is new:
  a gallery of what the app makes, how it works, and a FAQ.

### Fixed

- The KiCad parts list carried a model author's e-mail address from its
  STEP file, and the release check (no personal data in the app) stopped
  the build. The author's name stays as the credit; addresses are left out.
- The Atech SDK's `atech build` could not find PlatformIO when the app ran
  it: the SDK's own folder now comes first on its PATH.
- The design check knew only 22 of the agent's 31 product types: the ten
  products added on 10 Nov (coffee scale, flip timer, tiny TV, ...) were
  missing from its table. The check's table now has the same rows, in the
  same order, as the agent's.
- Example paths in a code comment (`/Users/a/...`) stopped the build's
  personal-data gate; a new test (`test_no_personal_paths`) finds these
  before a build does.
- Builds reuse the FreeCAD download and unpacked app cached under the old
  name (`~/.cache/atech-atelier-build/`) instead of fetching 650 MB again.

### Use a file in the chat

- Name a file in your message, or drop it on the message box, and the agent
  works from it: "use this one but adjust it for Atech", "use this file and
  make it look cooler". STEP, IGES, BREP, STL, OBJ, PLY, OFF, 3MF
  (including Bambu Studio's sliced `.gcode.3mf`) and PNG/JPG pictures work.
  Atelier copies the file into the chat's own folder, because the agent
  cannot read anything outside it. A Bambu 3MF is split into one part per
  object, with the names from Bambu Studio and the plate picture. The
  sliced G-code is not copied. The agent keeps the parts it does not need
  to change exactly as they are and redesigns the rest. "For Atech" means
  fitting the Atech board, screen and modules into the design. If a part
  in the file is a broken mesh, it is still shown and fitted, but the agent
  is not sent back to repair it.

### Licence: now the GNU GPL v3 or later

- Atech's code is now licensed under the GNU GPL v3 or later (it was the
  GNU LGPL v3 or later). The GPL is copyleft: anyone who distributes a
  version of Atech Atelier, or a program based on Atech's code, must release
  it under the GPL too, with its complete source code. The credit term
  (`LICENSE-ATTRIBUTION.md`) is unchanged. The root `LICENSE` is now the
  GPL v3 text and `LICENSE.GPL-3.0` is gone. The module models stay
  CC BY-NC 4.0. Release 0.1.3 and earlier keep the licence they shipped with.

### More off-the-shelf parts

- **Add off-the-shelf part…** now offers about 170 parts (it was about 75),
  all from the FreeCAD Parts Library. A new **Screws and fittings** kind
  has M2 to M5 socket-head screws, a countersunk screw, set screw, hex and
  lock nuts, washers, M3 standoffs, and 2020 extrusion with T-nuts,
  brackets and plates. **Bearings and mechanics** adds ball bearings
  (608, 623, 624 and more), LM8UU to LM12UU linear bearings, MGN9 and MGN12
  rails and carriages, KP08 and KFL08 bearing blocks, a T8 lead screw and
  nuts, shaft couplers, GT2 pulleys, a cable-chain link and two 3D-printer
  hotends.
- Also new: RAMPS 1.4, an Arduino Nano I/O shield, a RepRap smart LCD, a
  NEMA 23 stepper, servo horns for the SG90 and S3003, a 12 V 7 Ah
  lead-acid battery, more 22 mm panel and mushroom buttons, a multi-turn
  trimmer, more switches, pin and box headers, jumper-wire plugs, a 6-way
  terminal block, Mini-USB, an SD card and a TO-220 MOSFET.
- Each screw and nut says its clearance hole, counterbore or nut-trap size
  and hex key, so the agent can draw the holes they need.

### Bring in your own CAD files and edit them part by part

- **Add file to design…** (right-click menu) puts a STEP, IGES, BREP, STL,
  3MF, OBJ, PLY, OFF or AMF file into the open design, set down beside what
  is there, in the units it was drawn in. A file dropped on an open project
  now goes into it; dropped on Home it still becomes a new project. OBJ
  files open from Home too.
- Each part remembers its file, where it was found, who made it and its
  licence (**Edit part → Edit source…**).
- **Edit part** (view bar, F) changes a part's own faces and edges: click a
  face to **Push / pull** it or **Drill hole** where you clicked; pick edges
  to **Fillet** or **Chamfer**; **Hollow** it with the selected faces left
  open; **Mirror** or **Split** it on X, Y or Z.
- Every edit is listed: **Undo last**, **Remove** any one (the later ones
  are made again without it) or go **Back to original**. The file you
  brought in is never changed, and the edits survive saving.
- STL, 3MF and OBJ files are meshes: **Convert to solid** turns one into a
  solid with real faces (a very big mesh is simplified first). A TinkerCAD
  shape gets **Make editable**.
- **Let the design agent edit it**: ask in the chat ("make the tabs 2 mm
  thicker") and the agent's changes arrive as edits to that part, each one
  undoable. Parts without the tick are designed around, never changed.

### TinkerCAD-style handles, align, mirror and text

- With **Edit shapes** (R) open, the selected part has handles in the 3D
  view: drag the white squares to size it (the far side stays put; Shift
  keeps the proportions), the top square for its height, the black cone to
  raise it, the curved arrows to turn it, or the part itself to slide it
  across the floor. Sizes show while you drag; every drag is one undo step.
- Drags snap to the **Grid** chosen in Edit shapes (1 mm by default); turns
  snap to 15° (Shift: 45°). A curved arrow is grabbed anywhere along it, and
  the handles follow you to another open project.
- New in Edit shapes: **Text** (raised letters), **Mirror X / Y / Z** and
  **Align** two or more parts to their min, centre or max on X, Y or Z.

### MakerWorld

- **From MakerWorld…**: paste a model's link, open its page and download it
  there, then **Use my newest download**. The model comes in with its maker,
  link and licence. Bambu Studio 3MF files are read in full.
- **Publish to MakerWorld…** (Export and share) checks every part you
  brought in first: a model under MakerWorld's Standard Digital File
  License cannot be published, a no-derivatives one cannot be published
  edited, and share-alike or non-commercial terms carry over to your
  design. It then saves the 3MF, STEP, a cover picture and a description
  with "Remix of" credits, ready to upload. **Open in Bambu Studio** saves
  the print profile MakerWorld asks for; **Open MakerWorld** is where they
  go up. MakerWorld has no way for apps to upload or sign in, so Atelier
  never uses your MakerWorld account.

### Codex and Cursor as the chat agent

- **Agent Settings → Agent engine** now offers **Codex** (OpenAI's `codex`
  CLI) and the **Cursor CLI** (`cursor-agent`, preview) beside Claude Code.
  Each uses your own sign-in; the chat, live preview, design levels, fix
  turns, Stop, Retry and "Ask about this view" (read-only) work the same.
- The agent runs inside Codex's or Cursor's own sandbox (it changes files
  only in the chat's folder, with no network). Its `./check` is run by
  Atelier in the usual design sandbox, which the agent's sandbox cannot
  nest: the agent never gets a way out of its sandbox.
- A path and a model per engine in Agent Settings; effort for Claude Code
  and Codex; the budget stays Claude Code's. If an engine is missing or
  signed out, the chat names its install and sign-in commands.
- Each engine has its own data notice (what goes to OpenAI or Cursor, and
  that their sandboxes do not stop the agent reading other files), asked
  once per engine. A chat's agent session belongs to its engine: switching
  starts a new session instead of failing to resume.
- The assembly-video styling reply only runs with the Claude Code engine.

### Sign in with your Atech account

- **Sign in** on Home opens atech.dev in your browser: sign in there as
  usual (password or Google), press **Connect**, and Atelier is signed in
  with the same account your Atech board and projects are on. Your password
  never reaches Atelier, and no token is ever in a link.
- Home then shows your name, with your email, **Your account on atech.dev**
  and **Sign out**. Atelier stays signed in between launches; the session
  is kept in the macOS Keychain (Linux: the keyring, else a private file).
- If the browser cannot reach Atelier, the page shows a code to paste in
  (**Paste a code…**). Sign in waits five minutes, and can be cancelled.
- **Get it made** fills in your account's email.
- A test build pointed at another site (such as staging) keeps its own
  sign-in, and the button shows that site's name beside yours, so a staging
  session is never mistaken for, or sent to, atech.dev.
- The account menu also opens your builds on atech.dev, the Atech shop and
  the site's Atech Atelier page (atech.dev/atelier), which says which account
  Atelier signs in as.
- **Post to atech.dev…** (Export and share, the Atech menu, right-click):
  title, category, description and "Built by" (your name), with a fresh
  share image and the design's newest assembly video. It posts on
  atech.dev/community as your account and opens the new post's page. A
  post says it was made with Atech Atelier (a link, which you can untick).
  Files up to 25 MB each.

### Get it made by Atech: the modules and the 3D prints from atech.dev

- **Get it made by Atech** (the Modules page, the Atech menu, the right-click
  menu's Export and share, and Export for print) lists what the design needs
  from Atech: the board and modules by their shop names, and the printed
  parts with their size laid flat and about how many grams they print with.
  Library parts Atech does not sell (an SG90 servo) are named.
- **3D print vouchers:** each voucher is one print up to 34 x 32 x 34 cm and
  350 g (the shop's size since 6 Nov 2026). The parts are packed onto as
  few voucher beds as they fit, turned either way, and a long part goes
  corner to corner. A part too big for one voucher gets **Ask the agent to split it**; a last print with only a few
  small parts gets **Ask the agent to fit it on fewer**.
- **Add to cart on atech.dev** opens the cart with the board, the modules
  and, ticked, the vouchers. On the site the cart says the build came from
  Atelier, and offers a kit when it has every module for less (or for a
  little more, with its free voucher). Opening it again adds nothing twice.
  The window shows what it costs first, from the site in your currency
  ("About $146 on atech.dev, before shipping"), with the kit the cart will
  offer; offline it just leaves the line out.
  The cart, the order page and Atelier all say the next step: once paid,
  send the prints from Atelier with the email you paid with.
- **Send my prints to Atech** saves one ready plate per voucher (a 3MF,
  parts laid out on the 340 x 320 mm bed) and an order sheet in
  Documents/Atech Prints, and sends them to Atech with your email, order
  number and wishes. While the site cannot take them yet, an email to
  hello@atech.dev opens instead, with the files shown in Finder to drag in.
  Once sent, the button reads **Send again**, so a second voucher is not used
  by accident.
- The design agent knows the voucher's size and keeps each printed part
  within it.
- Click a module on the board, then **Buy on atech.dev** to see that
  module's page in the shop.
- Home has an **Atech shop** button, and its bottom line now links to
  atech.dev and the shop.
- `ATECH_SITE` points the links and the print request at another site
  (staging).
- The README shows the Atech logo first, then FreeCAD.

## [0.1.3] - 2026-10-31 (preview)

### Sesame walker: an open-source robot refitted for Atech

- New on Home: **Sesame walker**, the open-source Sesame quadruped (by
  Dorian Todd, Apache-2.0) refitted for the Atech board. Its frame, bottom
  cover, battery, eight servos and eight leg parts are upstream's, unchanged.
  Only the top cover is new: a deck that screws onto the original frame with
  the original four screws and carries the Atech board flat over the legs,
  and a lid. The Atech screen is the face, upright behind a window at the
  front; an IMU on the board gives the walk its heading; USB-C is at the back.
- The deck is exactly as wide as the legs allow. Every pose in Sesame's
  firmware was replayed on its legs to find where they reach, so a leg never
  hits the deck while it walks, waves or dances.
- The design's own check judges only what is new: parts listed as
  `"imported"` in intent.json are checked for fit and overlaps, not for their
  walls. Screws are never judged as printed walls.
- Cables can now follow several waypoints without looping past their ends:
  `ap.cable(..., smooth=True)`.

### Simulate: watch it work, then run real physics

- A Simulate button on the view bar opens the Simulation card. Play runs
  the design in the 3D view: each motor turns what its shaft drives (a
  wheel and its tyre, a fan, a rotor), lights glow, screens light up and
  a distance sensor shows its beam. Only the picture moves. Every part
  goes back when you stop, build, save or export.
- **Run physics** opens the design in MuJoCo, a free physics simulator,
  in its own window. The design rests on a floor with gravity, and each
  motor drives it at the speed you set on the card, up to the torque of
  a hobby gear motor. The toy car and the rover drive away in a straight
  line; a fan spins on the desk. The first time, it asks before it
  downloads MuJoCo (once, about 30 MB). Every file is checked before it
  is installed.
- **Export for simulators…** saves a folder you can take anywhere: a URDF
  for Gazebo, NVIDIA Isaac Sim, PyBullet and ROS, and a MuJoCo scene
  with a `run_sim.py` to run it. Masses come from each part's volume.
- What it does not do yet: tracks are solid, so the RC tank's sprockets
  turn but it stays put, and parts collide by their outer outline
  (convex hull), so open shapes act as if filled in.

### Simple starter projects

- Home has a new "Start simple" row, between your projects and the
  finished examples, with three small designs to build on:
  - **Just the board:** the Atech board flat in a printed tray, with
    nothing on it yet.
  - **Board in a case:** the board in a base and a rounded cover held by
    four screws, with a button and a light under openings in the top.
  - **Two-wheel base:** two DC motors driving two wheels, a skid at the
    back and a cover over the board. Press Simulate and the wheels turn.
- Each opens as a new project of your own. It passes its own checks, and
  its chat suggests two things to ask next. Starters stay on Home and are
  never copied into your projects folder.

### Parts you can buy, ready to use

- New on the Modules page: "Add off-the-shelf part…". Pick from about 75
  common parts as real 3D models: Arduino Nano, Uno and Mega, ESP32,
  Raspberry Pi 4 and Pico, servos, TT and metal gear motors, steppers,
  fans, AA/AAA cells and holders, a LiPo cell, a buck converter, motor
  drivers, panel buttons, switches, knobs, LEDs, displays, distance
  sensors, a Pi camera and USB, HDMI, Ethernet and audio sockets.
- Search them or pick a kind; see a picture, the measured size and the
  wiring. Install one and it joins your parts: the agent designs around
  it, with notes on what each needs (an opening for a sensor, air for a
  fan, a door for batteries).
- The models come from the FreeCAD Parts Library (CC BY 3.0). Each part
  keeps its authors' names, and every download is checked before it is
  used.

### Five more Atech modules

- New on the Modules page: Camera, Big Screen, Soil Sensor, Load Cell
  Amplifier and Power Jack, from Atech's own simulation models
  (atech-module-simready). They seat on the board, show in the 3D view
  with their real colours and the agent designs around them like any
  module: the soil probe sticks out through a wall, the camera gets a lens
  opening, the power jack's socket faces out of the case.
- The camera and big screen are Atech's CAD. The soil sensor, load cell and
  power jack are drawn from Atech's renders on a real Atech case and pin
  header: the parts on top are placeholders, and the app says so.
- The power jack plugs into one port but covers the next one along; the
  check stops another module going there.
- Atech's software has no drivers for these five yet, so the agent writes
  no firmware for them.
- Not yet: the Micro-SD module. Its model's pins sit 0.13 mm off the
  board's socket, so it would not fit. It comes once the model is fixed.

### Easier to find your way, see inside, and see it work

- The logo always takes you Home to all your projects, like a website's.
  A second click no longer drops you back into the project. Use "Back to
  project" or Esc for that. The top bar's logo on Linux now does the same.
- The exploded view is easier to follow. While the parts are apart, a card
  at the top right of the 3D view lets you pick how they come apart (out
  from the middle, or stacked in layers), how far apart they go, and step
  through the parts one by one with ‹ › or the arrow keys. Each step
  selects the part and says what it is. "Fit to view" and "Put back" sit on
  the card too. Modules now slide straight out of their ports. The board,
  its cables and the cabled modules stay where they are, so the shell comes
  off the electronics instead of everything flying apart.
- "Make assembly video" now has its own button on the view bar, not only a
  menu entry.
- New: Simulate, on the view bar and in the Atech menu. It runs the design
  in the 3D view: each motor turns what its shaft drives (a wheel and its
  tyre, a fan), the lights glow and a distance sensor shows its beam, at a
  motor speed you choose. "Export for simulators…" saves a URDF package
  (the design, a turning joint for each motor and masses from the volumes)
  that MuJoCo, PyBullet, NVIDIA Isaac Sim, Gazebo and ROS can open. Like the
  exploded view, it only changes the picture: every part goes back when
  you close it, build or save.
- Wireframe (the see-through view) keeps the Atech board, its modules and
  their cables solid, so you can see the electronics inside the case.
  Turning it on or off no longer marks the project as changed.
- Edit shapes: Undo and Redo buttons, and ⌘Z / ⌘⇧Z now work while the
  window is in front. They used to reach only the main window. A Drop
  button (D) drops a part onto the part under it, or onto the floor. The
  Turn buttons turn by 90°, 45°, 22.5° or 15°.

### Open source, with credit to Atech and FreeCAD

- Atech's code is now licensed under the GNU LGPL v3 or later, with one
  added term: anyone who shares, sells or builds a product on it must keep
  "Based on Atech Atelier by Atech, built on FreeCAD" in their app's credits
  and documentation (`LICENSE-ATTRIBUTION.md`). It was LGPL v2.1 or later;
  releases up to 0.1.2 keep that licence. The module models stay
  CC BY-NC 4.0.
- The FreeCAD logo now sits under the Atech Atelier name, on Home and in the
  sidebar, as "Based on FreeCAD". Click it to open freecad.org.
- The app is called Atech Atelier everywhere again, as its window, its icon
  and its folders always were (0.1.2 showed "Atech AI CAD" inside the app).
  Pictures and videos now go to the "Atech Atelier" folders.

### Gears that really mesh

- Every build now finds its gears by their teeth and checks them like a
  workshop would. Two gears must share a module, sit at the centre
  distance their teeth need, and turn a full tooth without binding. A gear
  that drives a belt, track or rack needs teeth on that part at its pitch,
  not a smooth surface. A gear needs a shaft through its bore. A problem
  says exactly what to change, such as "turn B 15° about its axis" or
  "move them 0.6 mm apart".
- New helper `cad.mesh_phase` turns a gear so a tooth or a gap faces its
  mate.
- The RC tank starter project's sprockets now drive its tracks: the tracks
  have teeth at the sprocket's pitch, the idlers have a groove for them,
  and the road wheels ride beside them. Before, an 18-tooth sprocket sat
  0.3 mm inside a smooth belt and could not move it.

### Assembly videos of every design

- After each build that finishes cleanly, Atech Atelier makes a ~25 second
  video of the design in the background and puts it in **Movies / Atech
  Atelier**: two seconds of the finished product, then it goes together from
  nothing: the Atech board drops in, each module slides into its port the
  way it really goes in, each cable grows along its run, then every printed
  part flies home in its own colour, the screws spin in, a burst of
  confetti, and it powers on (lights glow, fans and wheels spin) on a
  turntable under its title.
- Each product gets its own setting: a wooden desk, a starry night, a
  sunny patio, a synthwave grid, a blueprint, a marble counter, a workshop
  floor, a sunset or a photo studio. One short Claude reply picks it, with
  a title, a tagline, captions for the parts and what spins and glows.
  Without Claude, the product's name picks the setting.
- **Settings > Video**: "Make an assembly video after each build" (on) and
  "Let Claude style each video" (on). **Make assembly video** in the Atech
  and right-click menus makes one now. Progress shows in the chat, and the
  finished video comes with Play and Show in Finder.
- The video is H.264 MP4 (made with the system's own converter on macOS,
  or ffmpeg where installed). Nothing about it changes the design.

### Real parts from NVIDIA SimReady

- **Install from NVIDIA SimReady…** on the Modules page searches NVIDIA's
  free library of real-object models (2,600 of them: batteries, fuses,
  bulbs, sensors, cameras, bolts and nuts, and much more), with a picture,
  size and weight for each. Electrical only and Fits on a desk are on by
  default.
- Install one and it joins your parts, ready to place beside the board or
  to have the agent build around. Each file is checked against the
  dataset's own record before it is used, and each part keeps NVIDIA's
  credit (CC BY 4.0).
- The first install also fetches the USD reader (about 40 MB, once).
- These are simulation models, not datasheets: a size can be a few
  millimetres off the real part (NVIDIA's 9 V battery is 53 mm tall; a
  real one is 48.5 mm). Atelier uses the size it measures and tells the
  agent to use the real datasheet where a fit matters.

### Your own parts, not only Atech modules

- **Import part…** on the Modules page brings in a part from another
  maker: an Arduino, a Raspberry Pi, a battery holder, a servo. Read from
  STEP, IGES, STL, OBJ, PLY or 3MF, in millimetres, inches, centimetres
  or metres. Its size is measured from the file. Say how it connects
  (I2C, UART, power...), its voltage, where its connectors are and
  anything the design must respect; the design agent gets all of it.
- Imported parts are kept in your own parts library, next to Atech's and
  never inside it, so an update leaves them alone. Right-click one to
  remove it.
- A part made with a real Atech 6-pin header (a board of your own built
  for the Atech connector) seats on the board like any Atech module.
  Every other part is placed by hand, and the agent builds the product
  around it: a cradle or standoffs, openings for its connectors, a route
  for its wires.
- A file that measures metres across (the wrong units) is refused with
  the fix, instead of being imported a thousand times too big.

### A clear way back to all your projects

- The sidebar has an **All projects** button at the top. On Home, while a
  project is open, it reads **Back to project**. The logo, Ctrl+0 and the
  project menu's "All projects" still work too.

### Exploded view and hand edits: nothing gets lost

- The exploded view only changes the picture, whatever else you do. A
  part you move while the parts are apart keeps that move when they go
  back together; Undo while apart puts the part back where it was, not
  somewhere in between; and a file can no longer be saved with its parts
  still pulled apart (using the menu's Exploded view and E together could
  do that).
- **Exploded view (E)** in the right-click and Atech menus now does the
  same as E and the view-bar button: one click apart, one click back.
  How far apart is the slider in **Show and hide**.
- Edit shapes puts an exploded view back together when it opens and
  before each change, so its numbers and its Undo are where the parts
  really are. Export for print and the review sheet always show the
  product assembled.
- Pressing Enter in an Edit shapes box no longer also adds a box shape.
- **Show and hide** opens above its button when there is no room below
  (it opened partly off the bottom of the screen).
- Deleting a part the design agent built now says that the next build
  brings it back, and offers to hide it instead (a hidden part stays
  hidden after every build).

## [0.1.2] - 2026-10-27 (preview)

### Five new Atech hardware examples

- Five more detailed examples on Home's **Start from an example** row,
  built to show off the Atech modules, the newer ones too: a **4WD
  explorer rover** (four DC motors, each on its N20 wheel hub, a distance
  sensor in the nose, an orientation sensor and lights), a **room air
  monitor** (the SCD40 CO2 sensor and the temperature / humidity sensor
  in a vented chamber, a screen and a status light), a **motion night
  light** (the PIR motion sensor behind an open window, lights behind a
  frosted moon diffuser and a mode key), a **robot arm dock** (the
  SO-101 robot arm integrator on a UART port, a screen and controls, and a
  marked mounting plate for the arm's base) and a **self-balancing
  robot** (two DC motors on N20 wheel hubs, a level orientation sensor at
  its centre, a tall narrow body with a screen face).
- As with the other examples: only ports the firmware can drive (never 8
  or 12; the robot arm on port 3 or 4, its UART ports), each passes
  `./check`, and so does every RESTYLE knob at its minimum and maximum.
- Asking for one of these ("a rover", "a CO2 monitor", "a motion sensor
  light", "a robot arm base", "a balancing robot") starts from the
  matching example. Their words go first, so "a robot arm" no longer starts
  from the desk robot, and "a motion sensor night light" no longer from the
  bedside lamp ("a night light" still does).

### The toy car has four motors

- The **toy car** example now has an Atech DC motor in every wheel: the
  rear pair seated on ports 1 and 9 as before, the front pair cabled from
  ports 5 and 13 and held in saddles in the chassis, each driving its
  wheel directly. The headlight and distance-sensor ribbons are re-routed
  round them, each in its own lane.

### Fixed

- A build started just before the Mac went to sleep (lid closed) could
  stop with "did not finish in 180 s" even though it needed under a
  minute. The build time limit now counts only time the computer is
  awake.

### Ten new starter examples

- New detailed examples on Home's **Start from an example** row:
  **smart planter, pet feeder, video doorbell, mini arcade, music box,
  parking sensor, desk organizer, photo frame, metronome and macro pad.**
  Each is a complete product around real Atech modules on ports the
  firmware can drive (never 8 or 12): screw bosses, an opening for every
  working face, lenses, grilles and key caps. Each passes the agent's own
  `./check`, and so does every style variation of it (each RESTYLE knob at
  its minimum and maximum).
- Asking the agent for one of these products ("a doorbell", "an arcade
  game", "a pencil holder", "a garage parking sensor") now starts from the
  matching example. The new product words go first, so "a pet feeder" no
  longer starts from the desk robot, and "an arcade game" no longer from
  the handheld console.

### Fixed

- The desk robot and smart speaker examples failed `./check` again
  ("microphone_p5_4: interference FAIL"). The imported SimReady microphone
  mesh sits 0.05 mm off the board's 4+5 socket pitch, so a microphone on
  ports 4+5 grazed the socket. The library microphone mesh is used for fit
  checks again, and its 3D look is unchanged (models/SIMREADY.json says
  why).

### Edit shapes by hand, TinkerCAD style

- A new **Edit shapes** window: view bar button, or press **R**. It follows
  what you select.
- **Add a shape:** box, cylinder, sphere, cone, torus or roof, 20 mm, set
  down beside the model.
- **Size:** type the exact width, depth and height in mm, with **Keep
  proportions**. A part keeps its footprint centre and its bottom when it
  grows. This works for imported **STEP**, IGES and BREP parts (the solid
  is scaled) and STL/3MF meshes, as well as for the shapes above (their
  own numbers change). A cylinder made oval becomes a plain solid of
  exactly that size, and the window says so.
- **Position:** X and Y (the footprint centre) and the elevation (the
  bottom). The arrow keys nudge by the chosen step; Shift moves up and down.
- **Turn:** 90° about Z, and tilts about X and Y. A tilted part stays on
  the floor.
- **Solid / Hole:** a hole is cut out of the solids it is combined with.
  **Combine** uses FreeCAD's own fuse and cut, so the parts stay editable
  under it; **Ungroup** takes it apart. **Duplicate** and **Delete** too.
- Every change is one undo step.
- Parts the agent built keep their sizes in **Dimensions** (D) or in the
  chat, so its next build can't silently undo a typed size; the window
  says so and opens Dimensions. Atech hardware keeps its real size.

### Home from anywhere

- **Home** (all your projects and the examples) now opens over the 3D view
  while projects are open. Click the Atech logo at the top of the sidebar,
  press **Ctrl+0** (⌘0), or choose **All projects (Home)** at the top of
  the project menu. Opening a project from Home, or **Esc**, goes back.

### Agent: products that work (Atech SDK)

- An Atech product now gets its **firmware** as well as its CAD: beside
  model.py the agent writes a `project.yaml` for the
  [Atech SDK](https://github.com/atechdotdev/python-sdk) (`atech build`,
  `atech upload`). It lists every module on the ports the build used, and
  its `code:` block makes the product do its job.
- Every workspace gets `reference/ATECH_FIRMWARE.md`, which is generated from
  the SDK's own catalog: each module's SDK id, methods, events, actions and
  cautions, plus the ports and port pairs the firmware accepts. The installed
  `atech` package is used when Studio's Python has it. Otherwise the
  snapshot shipped with the kit is used (SDK 1.0.0a11).
- The design levels' MODULE PLAN names what the firmware does with each
  module.
- `./check` prints the build's project.yaml modules block and FIRMWARE
  warnings: a port the SDK refuses, a project.yaml that does not match the
  build, and code that reads Serial, blocks in `delay()`, uses GPIO numbers
  or calls a method the SDK does not have. These are warnings only, never a
  failure. Switch the whole feature off with `ATECH_PROMPT_OFF=firmware`.

### Modules: the SimReady models

- The module library now comes from Atech's
  [atech-module-simready](https://huggingface.co/datasets/atechdev/atech-module-simready)
  dataset (the module-renders v1.7 CAD). Every module but USB-C is updated.
- The **knob** has pins now, so it plugs into the board like any module
  instead of being placed by hand.
- Four new modules: **PIR motion sensor**, **CO2 sensor (SCD40)**, **robot
  arm integrator** and **stepper motor driver**. Atech has no CAD of these
  yet: their case, board and pins are real, but the parts on top are
  placeholders. The Modules page marks them "derived".
- **Connect by cable**: the Modules page can add a module off the board,
  beyond the picked port, wired to that port by a ribbon cable. Move it
  where the design needs it, then press Remake cable. Every module can be
  connected this way.

### Agent: design levels

- A new product is designed in **nine levels, one agent turn each**, the
  way a product design studio works: brief and rough volume, packaging the
  Atech board, surfaces and edges, the shell, modules with their openings
  and cable routes, 3D details, colour and material, refinement, and
  product ready. Each level has a checklist and a gate, and ends on a
  passing build before Atelier sends the next one, so the product improves
  step by step and a failure costs one level, not the whole design. The
  turn card shows the level ("Level 3/9: Shape the surfaces and smooth the
  edges"). Stop, a failed level, or a message of your own ends the run.
- A new product starts from the closest product example (toy car, desk
  robot, smart speaker, bedside lamp, handheld console), which already
  builds, so the 3D view shows a whole product at once instead of after
  10-20 minutes.
- The agent's instructions now set a real-world quality standard: the result
  must stand next to a real product of its kind.
- **Module plan.** Level 1's brief now plans the Atech modules a real
  product of its kind has, even ones the user didn't name, such as eyes
  (a distance sensor, or lights or the screen as a face), motors at the
  wheel, arm or fan they drive, lights, buttons and a speaker. Each one has
  a place on the product. A module whose job is at a place is cabled there
  with `ap.cable`, routed inside the body, instead of sitting wherever its
  port is. Level 2 places every module in the plan, and its gate checks
  them. `./check` warns when the board carries no module or only the USB-C
  (`ATECH_PROMPT_OFF=module_plan` turns the plan off).
- `cad.detail("name")`: a detail that fails with a geometry error is skipped
  and listed by `./check` instead of failing the whole build.
- Each change can be switched off on its own for comparison
  (`ATECH_PROMPT_OFF=levels,seed_fork,real_world`). The eval harness drives
  the same levels, saves a render per level, and reports the level reached.

### macOS

- A macOS app for Apple silicon and Intel, built by
  `branding/build_macos.sh` from FreeCAD 1.1.3's official macOS disk images
  (pinned by sha256; refused unless the FreeCAD Project Association's
  signature on FreeCAD.app verifies). It carries the same Atech workbench,
  theme, module library and notices as the AppImage, passes the same build
  gate (`verify_tree.py`, now platform-aware), and lists every change in
  `ATECH_CHANGES.txt`. FreeCAD's program files and libraries keep their own
  signatures; only the bundle is re-signed (ad-hoc, or a Developer ID with
  notarization when configured).
- Design scripts run in the macOS sandbox (`sandbox-exec`): no network, no
  view of the home folders, `/Volumes` or the temp folders, writes only to
  the chat's folder, and `./check` read-only. Measured with a hostile
  model.py through both the app's build and `./check`. On Linux, bubblewrap
  as before.
- Claude Code runs started by the app are stopped when the app quits or
  crashes (macOS has no `PR_SET_PDEATHSIG`; a small watcher does it).
- Signing in opens Terminal.app; the bundle's own `bin/` and `Mod/` folders
  no longer leak into the `PATH` of Claude Code and the in-app terminal.
- The app never writes Python bytecode into its own bundle, which would
  break its code signature.

### Motors

- The **DC motor** module is offered on the Atech modules page and to the
  agent. It always seated (one connector), but the library filed it under
  `motor` and both only listed `module`. Its description now says what the
  hardware is: the N20 gearmotor sits inside the housing and its shaft
  comes out of the end face.
- A **NEMA 17 stepper motor** (`nema17_stepper`), the motor Atech's stepper
  driver drives, as an off-board part: placed with
  `atech_modules.load_module`, never seated. Its flange, M3 hole square,
  pilot and shaft are the NEMA standard; the body length and shaft length
  are stated as choices. The mesh is generated by `projects/gen_nema17.py`.
- The agent's API card lists off-board parts (the wheel, the NEMA 17) with
  their measured sizes and the call that places them, instead of as
  modules that "cannot be seated".

### Sidebar, as on studio.atech.dev

- A project picker at the top of the sidebar. Its menu lists the open
  projects, recent files, a new project, the Atech starter projects and
  Open file. Each project is a document with its own chat, so switching
  projects switches the chat.
- Two views instead of three tabs: **3D CAD** (the chat with the agent; the
  **Parts** button beside it shows the part tree) and **Atech modules**. The
  switch is Studio's two-tab pill with the sliding black thumb.
- The Atech modules page draws the board the way Studio does: the board's
  own plan-view picture with its port numbers, and each placed module's
  picture seated in its port and facing outward (Studio's sprites, rendered
  from the module models). A port you pick or point at gets a ring.
- The 3D view draws the board and modules as Studio does: the real models
  (atech-module-renders v1.5) with their own materials, meaning black
  shells, navy PCBs, gold pins, clear lids, lit LEDs, the board's printed
  port numbers and the "Atech" screen. It's display only: the STL meshes
  every fit check measures are unchanged, a click still selects the
  module, and nothing is written into your document. Each model is placed
  on its STL by a measured offset (tests/test_board_look.py). The knob's
  model is taller than the knob the checks measure (38.1 vs 29.9 mm).
  Turn the look off with the StudioLook preference.

### Install

- `install.sh`: one command for macOS and Linux
  (`curl -fsSL .../install.sh | bash`). It downloads the newest release for
  this computer, installs nothing unless the file matches the release's
  `SHA256SUMS` (and, on macOS, the app's signature verifies), needs no sudo,
  and checks for Claude Code. `--uninstall` removes the app and keeps your
  data.
- The release workflow builds the macOS disk images next to the AppImage
  and publishes one `SHA256SUMS` for all of them.

## [0.1.1] - 2026-10-04 (preview)

Credits and licence notices corrected. No change to the bundled components:
the same pinned FreeCAD 1.1.3 image.

### Credits corrected

- Licence texts now shipped that 0.1.0 lacked, each taken from the
  component's official repository at the version in the image: the AppImage
  type-2 runtime (MIT), libfuse (LGPL-2.1), squashfuse (BSD-2-Clause), musl
  (MIT) and the FreeType License, alongside the Coin3D, SoQt, PCL,
  Xerces-C, zstd, LGPL-3.0 and GPL-3.0 texts.
- The AppImage runtime is now pinned to the exact file 0.1.0 carried
  (type2-runtime commit 8f39b89) instead of being fetched at pack time.
- Source code is attached to every release from 0.1.1 on: the FreeCAD 1.1.3
  source archive and this repository's source at the release tag.

- FreeCAD's licence is now stated as FreeCAD states it: "LGPL2+" (the GNU
  LGPL version 2 or any later version), from its `LICENSE.html` and About
  banner, noting that its repository `LICENSE` file is the LGPL 2.1 text
  and many source files carry SPDX LGPL-2.1-or-later. The 0.1.0 binary's
  notices said "LGPL-2.1-or-later" without this context (About box, NOTICE,
  CREDITS.md, README, `ATECH_CHANGES.txt`, AppStream metainfo).
- FreeCAD's copyright line is now upstream's own banner, verbatim:
  "(C) 2001-2026 FreeCAD contributors" (Jürgen Riegel credited as the
  person who started FreeCAD in 2001).
- "Atech Atelier is FreeCAD" is now "Atech Atelier is built on FreeCAD".
- "Unmodified" now says what is unmodified: FreeCAD's program files.
  Atech changes AppRun, the icon and the desktop/AppStream entries, and
  adds a branding file (CREDITS, NOTICE, README, metainfo, CHANGELOG).
- Added the FreeCAD Project Association: the FreeCAD logo is its registered
  trademark (Benelux); not endorsed by or affiliated with the FreeCAD
  project or the FPA. Also not endorsed by or affiliated with Anthropic.
- The About box comment no longer claims the LGPL forbids implying
  endorsement; that comes from the FPA's trademark and brand guidelines.
- AppStream: `project_license` is documented as covering Atech's own files
  only.
- Newly credited bundled components: CalculiX, FFmpeg, x264, x265 (all
  GPL-2.0-or-later), GNU Readline (GPL-3.0), IfcOpenShell
  (LGPL-3.0-or-later), Netgen inside SMESH, the components FreeCAD compiles
  in (KDL, libarea, Ondsel Solver, PyCXX, Zipios++), and the other copyleft
  packages (pythonocc-core, CGAL, MPFR/GMP/MPC, MySQL client, libgfortran).
- Newly credited Atech additions: the AppImage type-2 runtime (MIT) and the
  libraries it statically links (libfuse 3.15.0, squashfuse 0.5.2, musl,
  libzstd, zlib); the theme files derived from FreeCAD's (LGPL2+, modified
  by Atech); opencode (MIT, not bundled, optional engine).
- Corrected licence entries: Qt (LGPL-3.0 for the modules FreeCAD uses;
  some shipped modules are GPL-3.0 only), PySide6 (LGPL-3.0 OR GPL-2.0 OR
  GPL-3.0), SMESH (LGPL-2.1-or-later, linked 9.9.0.0), Gmsh (copyright and
  how FreeCAD runs it), Pivy (notice in its `__init__.py`), FreeType (FTL,
  dual-licensed with GPL-2.0-or-later) with the FTL credit sentence.
- Licence texts now shipped in `usr/share/doc/atech-atelier/third_party/`:
  Coin3D, SoQt, Point Cloud Library, Xerces-C (Apache-2.0), libzstd, and
  the GNU LGPL v3 and GPL v3.
- FreeCADMCP is described as what it is: an optional XML-RPC server, off by
  default, that Atech Atelier's own agent does not use.
- Lucide: copyright year added (2026); the icon path data is from older
  Lucide releases (e.g. tag 0.400.0), not from the commit the licence was
  fetched at; "chat" is Feather's. Feather: both copyright notices given
  (2013-present per Lucide's licence, 2013-2023 in Feather's own).
- The UI font fallback order is stated exactly.
- appimagetool: version 1.9.1 (git 8c8c91f) recorded; it was listed as
  "not determined".
- `SOURCE_OFFER.txt`: the package count (326, not "roughly 300"), the
  feedstock names (often not `<package>-feedstock`), no claim that
  anaconda.org links each build's source archive, an "AppImage runtime"
  section, and a full written-offer text used once a contact is set. Until
  then the file says plainly that it carries no written offer. When a
  contact was set, the old text also appended the contact address after
  the offer; fixed.
- `ATECH_CHANGES.txt` records the change date.
- `LICENSE-models.md`: copyright year (2026), the CC BY-NC 4.0 conditions
  (keep notices, link the licence, indicate changes) and a modification
  mark in the suggested attribution.
- The licences grant no right to use the Atech names or logos except to say
  where the software comes from.

## [0.1.0] - 2026-10-03 (preview; published 23:31 UTC)

The first public preview.

### What it is

- Atech Atelier is the official FreeCAD 1.1.3 Linux AppImage with FreeCAD's
  program files unmodified. Atech changes only AppRun, the icon and the
  desktop/AppStream entries, and adds the Atech workbench, branding and
  module library (every change is listed in `ATECH_CHANGES.txt` under
  `usr/share/doc/`).
- Linux x86_64 only, as a single AppImage.

### Added

- A chat panel: describe a part in plain language. The agent writes a
  FreeCAD script, runs it, measures the result and shows it in the 3D view.
  The model stays an ordinary FreeCAD model you can edit.
- Three agent engines, chosen in Agent Settings: Claude Code (the default,
  and the one this release is tested with), a local OpenCode server, or a
  provider API token.
- The Atech module library: the 14-port board and its plug-in modules, with
  their meshes bundled in the image. The Modules page and the
  Atech > New Project menu place them.
- A light and a dark theme, generated from one set of brand colour tokens.
- Credits for FreeCAD and every bundled open-source component, with the
  location of each licence text inside the image.

### Licences

- Atech's code: GNU LGPL v2.1 or later (`LICENSE`).
- Atech board and module models and `presets.yaml`: CC BY-NC 4.0
  (`LICENSE-models.md`).
- FreeCAD and its bundled libraries keep their own licences (`CREDITS.md`).

### Known limits

- Preview quality. Settings and file locations may change before 1.0.0.
- No automatic updates.
