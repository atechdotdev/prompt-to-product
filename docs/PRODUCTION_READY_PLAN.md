# Production-ready plan (R1700 onward)

The plan for the work Julius asked for on 2026-12-09
([`PRODUCTION_READY_BRIEF.md`](PRODUCTION_READY_BRIEF.md) holds his words and
his decisions). Written 2026-12-09 on branch `make-it-complete`, after it was
fast-forwarded to `cad-workflow-merge` (e7a9c07, R1609).

The plan is a route, not a contract: every phase ends with a measurement, and
what the measurement shows may change the next phase. Changes are written into
"Log and changes" at the bottom, with the date and the reason.

## 0. Hand-over (2026-12-09, after R1772)

What was asked for is in the brief. This is where it stands, goal by goal,
with what each statement rests on. "Run" means: done here, on this Linux
computer. Nothing was pushed, and no GitHub Action ran.

| # | Goal | Status | What it rests on |
|---|---|---|---|
| G1 | A finished product in at most 60 min, aiming at 20-30 | **Met for a shape-only product, not met for a working one** | A hinged earbud box, shape only: 24.6 min (run cad4). "I want a car", working product: **79.7 min** (run car6: plan 32 s, Form 7.1 min, Build 45.6 min, Finish 27.0 min; 17.89 USD at API prices). One run each |
| G2 | A first thing to look at within 5 min | Met | First preview after 60 s in car6 and 23 s in cad4; the first passing build after 7.1 min (car) and 58 s (box) |
| G3 | Fast check at most 30 s, full check at most 90 s on the saved car | **Not met** | The saved car: 427 s to 171 s. A fast tier was not built. In car6 a check took 64 s on average and the 46 checks were 62 % of the run; model.py itself is three quarters of a check. R1764 and R1766 (ribbons and fixtures kept between checks when nothing they depend on changed) came after car6: on the finished car, re-checked while the test suite was using the machine, model.py went from 89 s to 71 s and the hardware calls from about 41 s to 11 s, with the same verdict lines. Not measured in a whole run |
| G4 | Runs do not die of time; a limit or a lost connection pauses and can be resumed | Met in tests, not seen live | Failure classes with Resume (unit tests with made-up CLI answers); no run here hit a real usage limit. No check was killed or left unfinished in car6 or cad4 |
| G5 | What passes can be built | Partly | Gates with sabotage tests: the plan, cable reach against the 80 mm cable, parts go in in the plan's order, the D-bore, electrical errors. The finished car passes all of them. **No hand audit of a finished product was done, and nothing was printed** |
| G6 | The same request gives different designs | Partly | Cause one removed (no copied example), cause two removed (drawn starting points; two live plan turns gave different directions). The measure exists (`tests/eval/silhouette.py`); the new car against the old copied car: "different" (outline 0.29). **The same prompt was not built three times** |
| G7 | Every choice before the agent starts; the run can be seen, paused, steered, resumed; the finish leads to Make it | Met in the scripted walk | `tools/ui_shots/surfaces/walk.py`: the real app offscreen with a stand-in engine, two walks, clean at two sizes in both themes. **Not driven by hand in a window, and `ui_numbers` was not rerun** |
| G8 | Both paths work: CAD only, and the whole product | Met | cad4 and car6, each finished and passing |
| G9 | Nothing new blocks Windows | Met as far as a lint can say | `test_posix_lint_r1750`: 58 POSIX-only places in 24 files, none added. Nothing was run on Windows or macOS |
| G10 | No test that passed before fails | Met, with one test this machine now fails on both branches | The whole suite, run twice. On the untouched branch: 3 701 tests in 187 modules, 60 failing. On this branch (at R1770): **4 076 tests in 208 modules, 60 failing**. Test by test: the same 57 fail on both; 2 that failed there pass here (the toy car examples); 2 failed here that passed there: a lint of the new hardware kit that caught a number I had typed (fixed in R1772 and run again), and `test_style_kit_r1403`'s fluted vase, which has a 12 s limit of its own and takes 14.1 s here and 14.2 s on the untouched branch when the two are run back to back now (it took under 12 s there twelve hours earlier). The 21 new modules (375 tests) pass |

### Gustav's fit work: where it is used now

The brief asked whether it is used. Before this round only the motor
D-bore was, as a warning. Now, each from `atech_fit` with its source tag,
and each measured by the hardware tests (`fc_hw_r1730.py`):

| Printed value | Where it is drawn | What happens when it is not kept |
|---|---|---|
| Module pocket 0.9 mm a side, inner corners at most r 2.2 | `hw.pocket` | The call measures what it drew and raises |
| Board recess 0.6 mm a side | `hw.board_cradle` | Same |
| 0.3 mm under every seated module, so slide paths stay free | `hw.board_cradle` | Same |
| D-bore 3.4 / 2.9 on a motor shaft, flat to flat | `cad.d_bore`, `cad.wheel` | A planned product with a round or turned bore fails the check (R1743) |
| Screw boss max(2.5 d, 5) | `cad.screw_boss`, `cad.screw_through` | The kit drew 2.2 d; moved to the table |
| Snap strain 1.5 % for PLA | `cad.snap_fit_pair` | The default bent 1.8 %; now limited, and an explicit one over it raises |

Not from prints, and said so where they are used: the USB-C plug body's
corner radius, the 0.2 mm stops, the ribbon's 0.5 mm gap.

### What is not done

- **Speed of a working product.** 80 minutes for the car. The check is the
  lever (62 % of the run), and inside the check the model's own run, where
  the hardware calls took 40 s of 71. Those are now kept between checks
  (R1764, R1766); what is left is the model's own geometry, about a
  minute for a car of 25 parts. Next: a fast tier of the check, and a way
  to build only what changed.
- **Leading ribbons inside a tight shell** is where the builder loses most
  attempts ("no clean route"). The router plans a centre line for a 14 mm
  ribbon; a nose with three modules in it has little room.
- **Only one working product was built** (the car). The lamp and the desk
  robot of step 3.5 were not run, and the car was not run three times, to
  stay inside the usage Julius set. The three products the hardware agent
  wrote by hand (a car, a lamp, a desk gadget) pass the check.
- **Codex and Cursor** were not run with the new flow. The plan turn and the
  steps go through the same engine layer, so they should work as before;
  that is reasoned, not run.
- **Step 2.7 (a shelf of ready-made mechanical parts), 5.1 (a platform
  module), 5.2 (`./check` started by Python)**: not done. Why, for 5.2, is in
  `WINDOWS_PORT.md`.
- **The view bar's main button** is still "Add screenshot to context": its
  name was a lead decision of an earlier round. Make it is in the strip
  above the chat when a design is done.
- **The New project sheet** still scrolls on a 720-pixel-high window.
- **Wayland is opt-in** (R1775, `ATECH_WINDOW_SYSTEM=wayland`). On X11 the
  window is blurry on Hyprland at scale 1.33 (Julius's laptop), and will be
  on any compositor that stretches XWayland windows. Natively on Wayland it
  is sharp; looked at there: the start, Home, opening a project, the 3D
  view. Not looked at: dialogs and menus, drag and drop, the terminal,
  "Add view", window decorations on GNOME. Making it the default in a
  Wayland session is one word in `branding/apprun_window_block.sh`, and
  Julius's call once he has used it.
- Left out by Julius's decisions: pushing and GitHub Actions, Windows and
  macOS runs, signing, the website's download button, text-to-image,
  repairing the examples that fail the check.

### Where to look

- For a person using the app: [`FROM_IDEA_TO_PRODUCT.md`](FROM_IDEA_TO_PRODUCT.md).
- The finished car: `.claude/analysis/make-it-complete/e2e/car6_1/car/`
  (`render.png`, `model.py`, `plan.json`); the box: `e2e/cad4_1/earbud_box/`.
  That folder is outside git (in the main checkout's `.claude/`).
- To run the app's flow without tokens: `python3 tools/dev_tree.py`, then
  `python3 tools/ui_shots/grab_ui.py OUT --only surfaces:walk --app
  "$PWD/dist/dev" --addon built`.
- To run a product end to end as the app does: `tests/eval/run_eval.py
  --style-file items.json` (the plan turn first, then the three steps).

## 1. Where things stand (measured 2026-12-09)

The six analysis reports are in
`/home/julius/Atech/prompt-to-product/.claude/analysis/make-it-complete/`
(outside git). They were written against `main`; the points below were
rechecked on this branch.

| Area | Fact | How it was measured |
|---|---|---|
| Check time | One full `./check` of the saved car (27 parts) takes **442 s** on an idle 24-thread machine: `model.py` 66 s, overlaps 175 s, joints 136 s, archetype 12 s, pictures 12 s, ports 7 s. It runs on one core. | Run here in a scratch copy of `chat-20261202-160220`, inside bwrap |
| Check output | 74.7 KB on stdout, one line of 56 KB. The agent's CLI shows it a 2 KB preview without the verdict. | Same run |
| Double work | The app's live preview rebuilds `model.py` while the agent's check runs. | Analyst, from `progress.log` pairs and the agent's own words in the car chat |
| Run length | The RC car run took 4.5 h and stopped at level 5 of 9. Level 1 alone is 29-36 min. | Analyst, from the saved chats and `STYLE_EVAL.md` |
| Sameness | A new product starts as a copy of the closest example (`build.seed_model`); the level texts say "change only what fails". The car of 2 Dec is 95 % the lines of `toy_car.py`. | Analyst (difflib); the seeding code read here |
| Cables | The saved car has ribbons of 127 and 149 mm. The real cables are about 80 mm. Nothing checks a cable against a stock length. | Check output here; Julius for the 80 mm |
| Assembly | A closed box round the board passes when it is listed under `fitted_after`. Nothing checks that parts can be put in. | Analyst's probe |
| Fit knowledge | Of Gustav's numbers only the motor D-bore is in the path, as a warning. Module pockets are drawn at 0.30 mm per side; his prints needed 0.9. `cradle`, `stop_walls`, `saddle`, `usbc_port`, `hold_down` are named in the prompt and do not exist. | Analyst; the missing helpers confirmed here by grep on this branch |
| Questions | The prompt says "NEVER ask clarifying questions". | `build.py` |
| UI | This branch has a design system, style chips on Home, a "CAD + electronics" chip, a setup assistant and a look check. There is still no brief before the run, no plan the user approves, no way to steer a run, and the view bar's main button is "Add screenshot to context". | 79 offscreen screenshots taken here (`shots-base/`) |
| Failures | A usage limit, an overloaded API or a lost network is not recognised; the level is rolled back and the next one starts. No run log on disk. | Analyst; `claude_cli.classify_failure` |
| Platforms | Linux and macOS are built. Windows: phase 1 groundwork only (`WINDOWS_PORT.md`); `./check` is a POSIX shell script. | Docs on this branch |
| CI | `ci.yml` runs on every push. | The file |

Not measured yet: the test suite on this branch (step 0.2), and anything on
macOS (there is no Mac here).

## 2. What "done" means

| # | Goal | Measure |
|---|---|---|
| G1 | A finished product in at most 60 min, aiming at 20-30 | Wall clock of end-to-end runs on this machine, one at a time |
| G2 | A first thing to look at within 5 min | Same runs |
| G3 | A check the agent can afford: fast tier at most 30 s, full check at most 90 s on the saved car | `tools/bench_check.py` on the benchmark models |
| G4 | Runs do not die of time: no kill or "unfinished" on an idle machine; a limit or network failure pauses the run and it can be resumed | End-to-end runs; unit tests with fake CLIs |
| G5 | What passes can be built: ports, cable reach with real cable lengths, parts that can be put in, in an order; shaft bores; electrical errors; drawings and steps that say what is true | Gates with sabotage tests; a hand audit of three finished products |
| G6 | The same request gives different designs, and each still passes G5 | The same prompt three times: silhouette overlap and proportions differ; all pass |
| G7 | Every choice that matters is made before the agent starts; the run can be seen, paused, steered and resumed; the finish leads to Make it | A scripted walk through the app offscreen; `ui_numbers` N1-N7 pass at three sizes in both themes |
| G8 | Both paths work: CAD only, and the whole product | One end-to-end run of each at the end |
| G9 | Nothing new blocks Windows | A review against `WINDOWS_PORT.md`; no new POSIX-only call outside the platform module |
| G10 | No test that passed before fails | The suite against the 0.2 baseline |

## 3. The design this plan builds

```
New project sheet  ->  Plan  ->  Form  ->  Build  ->  Finish  ->  Make it
(the person)          (agent,   (agent)   (agent)    (agent)     (code)
                       short)
```

1. **New project sheet** (the app, no agent). What to make; shape only or a
   working product; style and colours; size; what the person has. Stored in
   the project.
2. **Plan** (one short agent call). It returns three things as data: a few
   questions with suggested answers, the **product plan** and two or three
   design directions. The person answers, picks a direction or skips ("just
   build it").
   The product plan is Julius's graph: a tree (product -> sub-assemblies ->
   parts) with the Atech modules, what each does, the joints between parts
   and the order of assembly. Trusted code checks it (port rules, the SDK
   catalog, power, cable reach) and assigns the ports.
3. **Form** (agent). The volume model in the chosen direction, with the
   hardware placed through calls that only take "where and facing which
   way"; the code draws the seat, the pocket, the opening and the cable.
   Ends on a fast check and the look check that exists today.
4. **Build** (agent). Shell, split, fixtures, joints, fasteners. Ends on a
   full check.
5. **Finish** (agent). Details and the style. Ends on a full check and the
   "can it be built" gates.
6. **Make it** (code). Wiring, firmware, parts list with real cables,
   assembly steps in the checked order, print plan: written from the plan
   and the measured model, not by the agent.

What stays as it is: FreeCAD as the kernel and the window, the user's own
coding CLI as the agent, `model.py` plus the kit, `./check` as the judge,
the port and seating code, the style system, the design system.

What goes: starting from a copy of an example, the nine levels, the
"never ask" rule, the car as the prompt's standing example, `fitted_after`
as an unchecked excuse, the app and the agent building the same script at
the same time.

CAD only is the same route without the hardware in the plan.

## 4. Phases

Order: the check first (nothing else can be tested quickly while a check
takes seven minutes), then what makes a product buildable, then the new run,
with the UI alongside. Each step has an owner set of files so two workers
never edit the same file.

### Phase 0 - Footing

| Step | What | Done when |
|---|---|---|
| 0.1 | A dev tree for this checkout without a full rebuild (the way `grab_ui.py` overlays the checkout on a built tree) | `tools/dev_tree.py` gives a tree whose `freecadcmd` runs this checkout's kit |
| 0.2 | Test suite baseline on this branch, one module per process | A list of failing tests kept outside git |
| 0.3 | `tools/bench_check.py`: the check's stage times and verdict lines on a fixed set of models (the saved car, the RC car, two shipped examples that pass, one small part) | The table of today's numbers is in this file |
| 0.4 | Brief and plan committed | Done |

### Phase 1 - A check that is fast and can be read (G3, G4)

Files: `agent_kit/check.py`, `agent_kit/atech_geom.py` (overlaps, joints),
`sandbox.py`, `check_broker.py`, `build.py` (preview and apply only),
`claude_cli.py` (failure classes), `panel.py` (failure handling only).

| Step | What | Done when |
|---|---|---|
| 1.1 | Overlaps and joints: profile them; skip pairs whose boxes are apart; remember a pair's result while neither part changed; run the remaining pairs on several cores where the platform can fork (serial elsewhere) | The benchmark's verdicts are the same as before and the full check meets G3 |
| 1.2 | Two tiers. `./check` while working: build, validity, hardware rules, collisions with the hardware. `./check full` at the end of a stage: everything. A rule that was not run is "not checked", never a pass. A stage cannot end on the fast tier. | Tests of both tiers; a sabotage per rule moved |
| 1.3 | Output: the verdict and the problems first, at most 4 KB; the full report and the JSON in files the agent can read | The agent's preview always holds the verdict |
| 1.4 | One build per version of the script: the app shows what the agent's check built instead of building it again | No paired builds in the run log |
| 1.5 | Failures by name (usage limit, overloaded, no network, session lost), a paused run that can be resumed, and a run log on disk per chat | Unit tests with fake CLIs; the log exists after a run |

Gate: the benchmark table before and after, and one end-to-end run on the
old ladder to see that nothing broke (the cheapest prompt, stopped after
level 1).

### Phase 2 - Correct by construction (G5)

Files: new `agent_kit/p2p_plan.py` (the product plan), new
`agent_kit/atech_hw.py` (fixtures and placement), `agent_kit/atech_fit.py`,
`agent_kit/atech_cad.py` and `atech_detail.py` (kit fixes only),
`projects/atech_ports.py` (cables), `agent_kit/check.py` (gates),
`product.py`, `export_tools.py`.

| Step | What | Done when |
|---|---|---|
| 2.1 | The product plan: its form, a checker (port rules, catalog, power, a cable no longer than the stock cable), a port assigner, the tree of sub-assemblies with joints and assembly order. Plain Python. | Unit tests; a wrong plan is refused with a sentence that says how to fix it |
| 2.2 | The fixtures the prompt promises: module pocket (Gustav's 0.9 mm per side and corner relief), board cradle, stop walls, USB-C opening, motor saddle, hold-down, cable channel. Each checks its own result. The kit's own drift fixed (boss diameter, snap strain, lid lip). | FreeCAD tests measure each; the fit table and the code agree |
| 2.3 | Cables: stock lengths (80 mm now, a list in one place), a router that finds the path and adds slack, the plug's way in; a cable longer than stock fails | The saved car fails for its 127 and 149 mm cables; a re-laid car passes |
| 2.4 | Placement by declaration: the agent says where a module sits and which way it faces; the code seats it, cuts its opening, holds it and cables it | A car, a lamp and a desk robot written by hand on these calls pass every gate |
| 2.5 | Gates: parts go in, in the plan's order, along a clear straight path (replaces `fitted_after`); a motor-shaft bore that is not the D-bore; electrical errors in product mode; a cap on allowed overlaps; the built model against the plan | A sabotage test per gate; the false alarms counted on the examples that pass today |
| 2.6 | Papers from the plan: `project.yaml` modules, wiring, parts list with stock cables, assembly steps in the checked order with the true direction of each move | The three hand-written products' papers read right, by hand |
| 2.7 | A components shelf for mechanics the agent should not draw from nothing: wheel on the D-shaft, hinge, snap, screw boss, gear pair, axle and bearing seat, lid. One card the agent can search; each component measured. First an inventory of what the kit already has. | The card is generated from the code; each entry has a test |

Gate: the three hand-written products, the sabotage tests, and the full
check still inside G3 with the new gates.

### Phase 3 - The new run (G1, G2, G6, G8)

Files: `build.py` (prompts), `agent_kit/atech_levels.py` (becomes the
stages), `panel.py` (the driver), `tests/eval/`.

| Step | What | Done when |
|---|---|---|
| 3.1 | No copy of an example. The examples become things to read for technique. The car leaves the prompt. The kinds table keeps what a product needs, not how it looks. | Prompt tests; the prompt inside its size limit |
| 3.2 | The stages of section 3, with the effort per stage chosen by measurement and the session handed over in writing where a fresh one is cheaper | The harness drives the same code as the app |
| 3.3 | The Plan call: questions, the product plan, directions. A stored seed so "surprise me" can be repeated. | Unit tests on recorded answers; one live call |
| 3.4 | Measures in the harness: time per stage, the G5 gates, silhouette overlap between runs of one prompt | Works on saved runs with no agent |
| 3.5 | Runs, one at a time: the car three times, a lamp, a desk robot, a hinged box (CAD only). Fix what they show; run again. | G1, G2, G6 met or the gap explained |

This phase is where iteration is expected. Budget: about twelve runs.

### Phase 4 - The UI (G7)

Files: `shell.py` (Home), new `newproject_ui.py` and `plan_ui.py`,
`panel.py` (run header and messages; after phase 3's driver is in),
`projects_store.py`, `settings.py`, `product_view.py`, the view bar.

| Step | What | Done when |
|---|---|---|
| 4.1 | The New project sheet behind every way of starting; choices stored per project; says whether the AI engine is ready before anything starts. Can be built alongside phases 1-2. | Offscreen walk; screenshots in both themes at three sizes |
| 4.2 | The questions, the plan as a card the person can change (modules, what each does, the parts tree), the direction picker | Same |
| 4.3 | The run: which stage, time so far and to expect, cost, pause after this stage, say something to the agent while it works, stop and resume, failures by name, a notice when it ends | Same, plus the fake-CLI tests |
| 4.4 | The finish: "Make it" always in reach; one start screen instead of two; the view bar's main button is the next useful step | Same |
| 4.5 | A pass over every window: plain words (no "level", "intent.json", "xhigh"), small screens, dark mode, keys, screen readers | `ui_numbers` passes; a list of what was changed |

### Phase 5 - Platforms and housekeeping (G9)

| Step | What | Done when |
|---|---|---|
| 5.1 | One platform module for process groups, killing a tree, atomic writes, opening files and terminals, subprocess text | A lint counts POSIX-only calls outside it, and the count only goes down |
| 5.2 | `./check` started by Python, not `/bin/sh`, through the broker for every engine | The shell wrapper is gone on Linux too |
| 5.3 | `WINDOWS_PORT.md` brought up to date: what is ready, what is left for the day there is a Windows computer | Written |
| 5.4 | README, CHANGELOG, the user guide for the new flow | Written |

### Phase 6 - Prove it

The whole suite against the baseline; one whole-product run and one
CAD-only run from an empty profile; the hand-over, saying what was done,
what was not, and what was only reasoned about and not run.

## 5. Left out on purpose (Julius's decisions)

GitHub Actions and anything that triggers them (**a push triggers `ci.yml`,
so nothing is pushed** unless Julius says so); a Windows build, installer
and test; signing and notarisation; the website's download button; a
text-to-image step; repairing the 35 examples that fail; parts other than
Atech's as electronics.

## 6. How the work is done

- **Subagents:** Opus, few, each with a list of files it owns. Reading is
  done by the lead unless an area is large and separate. No panels of
  reviewers; one second reader at the end of phase 2, where a wrong gate
  costs the most.
- **The machine:** benchmarks and agent runs are never run two at a time,
  and never while a subagent runs FreeCAD.
- **Budget:** at most about half the weekly limit for everything: subagents,
  the lead, and the test runs through the `claude` CLI. The ledger below is
  kept up to date. Working figure: 10 million subagent and test-run tokens
  in total (the round that hit the limit used about 25 million).
- **Commits:** one per step, on `make-it-complete`, each with the
  measurement in its message. No push.
- **Tests:** each step adds a small test file of its own; only the touched
  modules are re-run after a step; the whole suite at phase ends.

## 7. Ledger

| Date | What | Tokens (subagents / runs) |
|---|---|---|
| 2026-12-09 | Six analysis agents | 1.62 M |
| 2026-12-09 | The New project sheet (one Opus agent) | 0.44 M |
| 2026-12-09 | The hardware calls (one Opus agent, 2 h 11 min) | 0.80 M |
| 2026-12-09 | Test runs through the `claude` CLI: one plan turn, four runs of the hinged box (two stopped early) | about 12 USD at API prices; cad4 alone 65.7 k output and 7.0 M input tokens, nearly all read from cache |
| 2026-12-09 | Test runs through the `claude` CLI: four plan turns (0.08 to 0.14 USD each) and the car runs one to six | car6 alone: 17.89 USD at API prices, 147 k output and 17.4 M input tokens (nearly all read from cache). The five runs that were stopped left no cost record; by their length (11 to 32 min each) about as much again together |

Subagents in all: 2.86 M tokens (three rounds, one agent at a time after the
first six). How much of the weekly limit that and the runs came to cannot
be read from here; the runs were stopped as soon as each had shown its
fault, and the lamp, the desk robot and the car's repeats were left out to
stay on the safe side of the half Julius set.

## 8. Log and changes

- 2026-12-09: plan written. The benchmark numbers of section 1 are the
  starting line.
- 2026-12-09, steps 0.1 and 0.3 done (`tools/dev_tree.py`,
  `tools/bench_check.py`). The starting line, each model checked once with
  no cache on an idle machine (`bench-0-base/`, outside git):

  | model | parts | whole check s | model.py | overlaps | joints | ports | pictures | output bytes | verdict |
  |---|---|---|---|---|---|---|---|---|---|
  | the saved car (2 Dec chat) | 32 | 427.5 | 65.9 | 175.2 | 133.2 | 7.0 | 12.2 | 74 536 | pass |
  | the saved RC car (28 Nov chat) | 31 | 90.0 | 14.5 | 22.1 | 9.0 | 6.7 | 8.6 | 62 315 | pass |
  | `examples/toy_car.py` | 32 | 176.5 | 52.6 | 55.9 | 13.4 | 7.0 | 12.2 | 69 478 | fail (slide paths) |
  | `examples/desk_robot.py` | 20 | 62.1 | 28.1 | 9.3 | 5.5 | 3.1 | 8.3 | 45 649 | fail (a button sealed in) |
  | `examples/bracket.py` | 1 | 4.5 | 0.2 | 0.0 | | | 1.9 | 5 540 | pass |

  Two shipped examples fail the check as plain files (no `intent.json`
  beside them); not looked into, the examples are out of scope.
- 2026-12-09, part of step 1.5 done early (R1702): usage limit, busy
  service and lost session are named and pause the run with Resume. The
  run log and the resume of a whole run come with phase 3's driver.
- 2026-12-09, step 1.1 (R1703). The profile of the saved car: of 303 s
  spent on 148 part pairs, 242 s were ONE boolean (the body shell against
  a tail light in a pocket cut with its own surfaces, about 60 s) done four
  times. That boolean is erratic whatever is tried (0.7 to 134 s with
  clip boxes and fuzzy tolerances), and a forked copy of the process hangs
  in OCCT (74 of 74 children). What was built instead: the shared volume
  of a pair is measured once a run; the pairs go to fresh `freecadcmd`
  helpers (`atech_pairs`, up to 8, 10 s a pair, no fork and no POSIX-only
  call); a pair that runs out of time is judged on sampled points of the
  two parts' local pieces and `./check` says so. Result, cold, idle
  machine, the verdict files unchanged but for the two new notes:

  | model | before s | after s |
  |---|---|---|
  | the saved car | 427.5 | 170.6 |
  | `examples/toy_car.py` | 176.5 | 145.3 |
  | the saved RC car | 90.0 | 84.5 |
  | `examples/desk_robot.py` | 62.1 | 58.8 |
  | `examples/bracket.py` | 4.5 | 4.7 |

  G3's 90 s for the full check is NOT met on the car: 66 s of the 171 are
  `model.py` itself (spread over some sixty kit booleans, no single hot
  spot), 40 s overlaps, the rest a dozen small stages.
- **Change to step 1.2:** no fast tier for now. The stage times show a
  fast tier would save about 45 of 171 s on the car and cost the agent
  its pictures; the larger costs were elsewhere (the duplicate build, the
  unreadable report, nine turns). Looked at again after the first
  end-to-end runs. Two further ideas are noted and not built: the analysis
  stages after `model.py` run beside each other from a saved document
  (about 60 s on the car), and kit calls remembered between runs.
- 2026-12-09, step 1.3 done (R1705): the digest. The desk robot's output
  45 649 -> 3 323 bytes. Step 1.4 done in a leaner form than planned
  (R1706): the agent's check leaves what it built for the live PREVIEW,
  which no longer builds the same script again; the build that ends a
  turn stays the app's own (the chat folder is the agent's to write, so
  what lies in it is good enough to look at, never to judge by). The
  "app as the one build service for every engine" is left for step 5.2.
- 2026-12-09, phase 2 started. Step 2.1 done (R1720, `p2p_plan`) and the
  plan is held by `./check` (R1721). Steps 2.2-2.4 (the hardware calls)
  are with one Opus agent in its own worktree.
- 2026-12-09, phase 3 started. Three stages in place of nine levels, no
  copied example (R1730); the plan turn, the proposal and the first build
  message (R1731, `p2p_flow`); the harness runs the plan turn first. One
  live plan turn for "I want a car" (claude-opus-5-5, effort medium):
  32 s, about 0.15 USD, a sound plan at the first try and three
  directions that differ in shape (a low sports car 190:115:60, a chunky
  off-roader 170:120:85, a round bubble car 160:115:80).
- 2026-12-09, phase 4: the plan card (R1732) and the run header with
  "pause after this step" (R1733). Plan-first applies to projects started
  from the New project sheet; a message typed into a chat that never saw
  the sheet goes out as before.
- 2026-12-09, phase 2: the assembly check (R1740, `atech_assembly`), the
  form stage's rule (R1741), the assembly paper from the plan (R1742), and
  the shaft-bore and electrical gates for planned products (R1743).
- 2026-12-09, **the first end-to-end runs of the new flow** (step 3.5), a
  shape-only product: "a small box with a hinged lid and a snap catch, to
  keep my earbuds in", claude-opus-5-5, one run at a time:

  | run | what was different | result |
  |---|---|---|
  | cad1 | effort high for every turn | Stage 1 built the WHOLE product (hinge, pin, snap, liner, lettering; a good design, nothing copied) and was still refining at 25 min: stopped |
  | cad2 | the stage text says "stop the moment it passes" | 11 min of reading hinge and snap helpers before the first write: stopped |
  | cad3 | the first build message ends with START NOW (write the volume model first), effort medium | Stage 1 done in 92 s, first write at 17 s; the run ended there: the ladder only started for Atech products |
  | **cad4** | every planned product is staged; effort medium for plan and form, high for build and finish | **Finished: 24.6 min, 6.61 USD.** Plan 16 s; form 51 s; build 9.0 min (14 checks); finish 13.3 min (15 checks). 8 parts, passes `./check`. 31 checks took 753 s in all: half the run |

  G1 (at most 60 min, wish 20-30) and G2 (something to look at within
  5 min: 67 s) are met for this product. What the numbers say next: the
  check is half the run even on a small model, and the finish stage ran a
  check per detail; its text now asks for one check per group of three or
  four details.
- 2026-12-09, **the hardware calls are in** (step 2.2 to 2.4, merged as
  R1730; `agent_kit/atech_hw.py`, 2 087 lines, with its tests). The agent's
  three hand-written products pass the real `./check`, with the plan, cable
  and assembly gates of this branch on top (the car here: 90 s, `model.py`
  39 s, ribbons 68, 58 and 58 mm of the 72 mm reach). Left out by the
  agent: a cable channel or clip, and a hold-down rib for the board. What
  it found in existing code and what was done about it:

  | Finding | Done |
  |---|---|
  | The prompt said `cad.split(..., lip=0.2)`: a lip 0.2 mm high, not a fit | Fixed (R1747) |
  | Screw bosses were drawn at 2.2 d; the fit table says max(2.5 d, 5) | The agent moved the code to the table |
  | A snap hook's default bent 1.8 %; the table allows PLA 1.5 % | The agent moved the default to the table |
  | `cad.opening_for` starts its rays 1 mm behind the part: in a 0.9 mm pocket it notches the back wall and leaves the front closed, without an error | Open. `hw.pocket` works round it |
  | `cad.socket_opening`'s default margin gives 13 x 6.5 for USB-C: no room in height for a 6.5 mm plug body | Open. Planned products use `hw.usbc_opening` (13.5 x 7.5) |
  | The check's holder hint asks for a pocket 0.1 to 0.3 mm off; printed pockets need 0.9 | Open |
  | `p2p_plan.with_power` adds the USB-C module without saying so | Open (the plan card shows it) |

- 2026-12-09, what the agent reads now follows the calls (R1737, R1745):
  with a plan the fit section names the `hw.*` call for each job, the
  Atech reference has no seat-and-cable lessons, and `examples/` holds
  one worked script on the calls in place of the 57 hand-wired products.
- 2026-12-09, **sameness, measured and fixed at its second cause** (R1739).
  Removing the copied example was not enough: four runs of one request
  built one 70 x 50 x 30 mm pebble, because the planner offers the same
  three ideas in the same order and the first was built. Each plan turn
  now gets three starting points drawn from 24 by a kept number.
  `tests/eval/silhouette.py` is the measure for G6 (proportions, and the
  overlap of the empty parts of the bounding box, least view): the four
  boxes 0.54 to 0.74, a car against a box 0.25 to 0.32. Its threshold
  (0.50) is to be set again on runs a person calls different designs of
  one product.
- 2026-12-09, the run can be picked up and ended in the strip above the
  chat: Go on for a run that stopped (R1744), Make it when it is done
  (R1738). The view bar's main button is unchanged ("Add screenshot to
  context"): its name and place were a lead decision of an earlier round,
  so step 4.4's "the view bar's main button is the next useful step" is
  left for Julius.
- 2026-12-09, step 5.2 (`./check` started by Python) is NOT done, on
  purpose: see `docs/WINDOWS_PORT.md`. Step 5.1 is the lint of R1750 only
  (no platform module).
- 2026-12-09, the suite on this branch was started and stopped at 42 of
  201 modules so the first whole-product run could have the machine to
  itself; the old-ladder test modules it showed failing run the ladder
  behind its switch now (R1746). The whole suite is run at the end.
- 2026-12-09, **the first whole-product run** ("I want a car",
  claude-opus-5-5): stopped by hand after 18 min in stage 1. Plan 33 s + 8 s
  (one error sent back); first `model.py` at 95 s. Then the builder fought
  the cables: the plan had six modules on cables (both motors, a two-port
  speaker), on ports assigned without knowing where anything stands, and
  check after check ended in "its ribbon would be 88 mm" or "no clean
  route". The picture of what it had is `e2e/car1_stopped/review.png`: a
  tangle. Fixed where the fault was made (R1749): the planner plugs
  modules in and cables at most four, never a two-port one; plugged-in
  motors get facing ports; `hw.mount` takes the nearest free port and
  `plan.json` follows.
- 2026-12-09, **the car, runs two and three**, and what each showed:

  | run | result | what it showed, and the fix |
  |---|---|---|
  | car2 | Form in 8.5 min, every module placed and every cable within reach; first passing check at 4 min 45 s. Stopped by hand in the fix turn that followed | The app's own build gate did not know about steps and failed the volume model for "Body_Shell and motherboard intersect" (the masses are solid in Form). `build.failures` now judges Form as `./check` does (R1753) |
  | car3 | Form built and accepted in 4 min 7 s. Build drew the whole car (28 parts) and was 8 problems from passing when the harness's 25 minutes for one step ran out; the step was then rolled back | Five faults of the system, each fixed: the speaker was planned on ports it cannot seat on (R1756); the USB-C module was put last in the order of assembly (R1755); the checker crashed on an empty body (R1755); `hw.clear(..., "Chassis")` was refused for the part "chassis" (R1757); and a step that does not pass was rolled back, throwing its work away (R1757: the work is kept and Go on takes it up) |

  The car of run three is in `e2e/car3_stopped/review.png`: a faceted
  wedge on four wheels, nothing like the toy car every earlier car was a
  copy of.
- 2026-12-09, **a scripted walk through the real app** (R1754, R1758;
  `tools/ui_shots/surfaces/walk.py`): the app offscreen with a stand-in
  engine, 15 s a run, no tokens. It walks New project, the plan card,
  Build it, Form, the look check, Build with a pause, Go on, Finish, Make
  it; and a second time with a Build step that never passes. Clean at
  1440 x 900 and 1024 x 640 in both themes. It found three faults in the
  app on its first runs (an assembly video started after every step; Go on
  offered beside the look check; the pause switch shown while something
  waited), fixed with it. This is G7's "scripted walk"; `ui_numbers` was
  not rerun.
- 2026-12-09, **the car, runs four to six.** Runs four and five were
  stopped when they showed a fault that was then fixed; run six finished.

  | run | result | what it showed, and the fix |
  |---|---|---|
  | car4 | Form passed at 7 min, then 13 more minutes leading ribbons inside an inner volume the builder had to guess | Form's text: `hw.mount` without `keep_in=`; the ribbons are led inside the shell in Build (R1759) |
  | car5 | Form 5.8 min; Build down to 3 problems at 21 min | The check knew a screw only by a label that starts with "Screw": the plan's "M3 screw set" stayed four overlaps (R1761). The assembly check let the start button, which sits in the body's own roof, block the body (R1762). The router's message listed ten ways one by one (R1760) |
  | **car6** | **Finished: 79.7 min, 17.89 USD, 25 parts, passes every gate.** Plan 32 s; Form 7.1 min (9 checks); Build 45.6 min (29 checks); Finish 27.0 min (8 checks). First preview after 60 s. 46 checks took 2 952 s: 62 % of the run | In Build, 70 % of the time was waiting on checks; a check was 94 s, model.py 71 s of it, three `hw.mount` calls 25 s of that: R1764 keeps a ribbon whose inputs did not change (after this run; not measured in one). The USB-C opening's cut "removed nothing" three times after six fixtures were fused in (R1763) |

  The car of run six (`e2e/car6_1/car/render.png`): a red faceted wedge,
  two driven wheels with O-ring tyres on the motors' D-shafts, a ball
  caster, the speaker plugged in under a grille, eyes and a headlight in
  the nose on 72 mm of ribbon or less, a "GO" key over the button, the
  USB-C opening in the tail.
- 2026-12-09, **the whole suite against the baseline** (phase 6). The
  first run on this branch (at R1764) had 90 failing against the
  baseline's 60: 32 tests in 15 modules that pass on the untouched branch.
  Each was looked at (R1768 to R1770):

  | What it was | Modules | What was done |
  |---|---|---|
  | Tests that pin the nine-level ladder's wording | 8 | They run the ladder behind `ATECH_LADDER=nine`; the three steps have their own tests and the walk |
  | Tests that read `./check`'s every line (the agent now gets a digest) | 4 | `ATECH_CHECK_DIGEST=0 ./check` gives every line; the tests use it |
  | **The digest hid what model.py itself printed** | found through the above | The digest carries the script's own last lines and the `hw:` lines (R1768) |
  | **Two step texts spoke of minutes**, against R510 ("results, not how long it takes", Julius, 20 October) | 2 | Reworded; a test holds the three steps to the rule (R1769) |
  | **The prompt named `cad.snap_strain_limit` as the call that places snap hooks** | 1 | `kit_snap_pair` passes the new helper over (R1770) |
  | The prompt was 23 to 37 characters over its size budget | 1 | Two sentences shortened |
  | Lists and hashes this round changed on purpose | 4 | The tests follow |

  The second run (at R1770): 4 076 tests, 60 failing, as the baseline;
  the comparison test by test is in the hand-over table. After it: R1771
  (the strip follows at once when a turn starts) and R1772, with the
  panel's and the hardware kit's tests run again (254 tests, all pass)
  and both walks clean.
- End-to-end runs use a frozen checkout (`.claude/worktrees/e2e-run`) so
  work in progress here cannot change a run under way.
- 2026-12-09: step 4.1 (the New project sheet) was started alongside phase
  1 by one Opus agent in its own worktree; it shares no file with phase 1
  except `build.board_default` and one call site in `panel.py`.
- 2026-12-09, after the hand-over, from Julius trying the app: R1774 (the
  planner is told a car has four wheels) and R1775 (the window was blurry:
  upstream's launcher forces X11 and Hyprland stretches XWayland windows
  at his 1.33 scale; `ATECH_WINDOW_SYSTEM=wayland`, and the keyboard tables
  without which Qt's Wayland backend crashes at the first keymap). Found on
  the way: a launcher rewritten in place under a running app starts the
  app again when it is closed (bash reads a script as it runs), so the
  block is put in by replacing the file. His trial runs on a copy of his
  settings, first in `.claude/analysis/make-it-complete/trial/`: wrong,
  Claude Code writes nothing under a folder named `.claude`, so his first
  plan could not be saved (and the app said the plan "had a fault", after
  asking twice). The trial is now in `~/Atech/p2p-trial/`; R1776 makes the
  app say what happened. The end-to-end harness did not meet this: it
  takes the app's own agent flags, but the agent works in a temporary
  folder and only the results are copied under `.claude/analysis/`.
- 2026-12-09, from the same trial: R1777 and R1778 (the look check's card
  shows that it is counting) and R1779. His robot came out with "atech"
  debossed on its shell: "We do not want this to be the default. This
  program will be used by consumers and other non-atech people." The name
  reached products four ways: the style block's Lettering line asked for
  `S.mark("ATECH")` on the front; `S.mark()` fell back to it when the owner
  gave no text; 52 of the 64 examples lettered it on the product (56
  debossed "ATECH" and 21 model plates that began with it); the reference
  sheet's recipes listed it as a detail and one level asked for "the
  logo". All four are changed, and
  `test_no_brand_r1779.py` holds them. `cad.text("")` now adds nothing
  (it raised), so a model written for an owner's text still builds when
  the text is taken away. Not done: the shipped example projects and the
  example pictures are built from the examples at build time and were not
  rebuilt here, and a project made before this keeps the name in its
  `model.py` until the agent is asked to take it off.
- 2026-12-10, from the same trial, five things in one message: R1780 to
  R1784. (1) "Little leftover bits sticking out from the otherwise smooth
  exterior ... I suspect letting it take actual pictures of the product
  will remedy that." The agent did get a picture: one sheet of six views
  at 600 x 450. MEASURED on his cat robot: at 1500 px a side the same
  build shows a clip's lugs through the back wall and the lettering lying
  sideways on the nose. `./check` now draws the six sides one picture each
  and (2) the assembly one step to a panel, from the plan's order and the
  ways in it already measured (`atech_steps`); the app's own build keeps
  the steps and draws nothing. Looking is not left to the last step's
  checklist: once that step has passed, the engine sends up to two
  look-over turns and stops at the first that changes nothing
  (`atech_levels`, "with some limits on number of iterations so that it
  does not loop forever"). One live round on a copy of the robot, a fresh
  session that had not built it: it read all eleven pictures, moved the
  clip's lugs inside (they stood 1.5 to 2 mm out of the tail tunnel),
  stopped the eye's bore short of the shell's bottom edge and took the
  lettering off; three checks, 15.4 minutes on a machine that was also
  running the tests, 0.95 M tokens of which 0.86 M were re-read. Not
  measured: a second round, a whole product run with the rounds in it,
  and what the rounds add to the time of a product (the hour is the
  limit; `ATECH_LOOK_ROUNDS` sets how many there are). (3) The video has
  a named button on the view bar and nothing else makes one; the bar has
  12 controls, not the 11 of SPEC-ui F.3. (4, 5) The video follows the
  checked steps, each watched from the side that shows it, and is drawn
  as a photograph would be: linear light, roughness, a side light with a
  soft shadow, the modules' own models and materials, the studio
  editor's dotted floor, which the 3D view now has too. The reply that
  "directed" each video is gone with the nine themed stages. A 41 s
  video of the robot (17 steps, 374 000 triangles) took 11 minutes with
  8 worker processes and 11.6 with 14 while tests ran beside it; not
  measured on an idle machine. Not done: the
  three videos in `docs/videos` are the old style; the floor and the
  button were checked in the app off screen (pictures and the scene
  graph), not by a person on a screen; streaks remain where a face is
  meshed in long thin triangles next to lettering. A multi-agent review
  of this change was refused by the permission rules of the session, so
  it was reviewed by its author only.
- **2026-12-10, later: R1785-R1786** (Julius's second trial that day, the
  robot that follows a cat). (1) "The firmware and module selection
  should follow studio ... we do not have a PIR sensor so that is just
  wrong. We need a consistent way to bring in module and firmware updates
  from the atech_docs." MEASURED: the app knew the Atech SDK 1.0.0a11 (a
  copy of 26 October); the `atech` on the machine was 1.0.0a12, the
  newest on PyPI 1.0.0a16; the SDK dropped the PIR sensor on 31 October
  and `atech emulate` on 1 November; atech_docs has no doc of a PIR
  module at all. Now `tools/vendor_atech.py` brings in the SDK's catalog
  at one release and, from atech_docs, which modules are available; a
  module is offered when atech_docs says it is available, the SDK has
  firmware for it and the library has its shape (`atech_catalog.py`).
  Held: pir, load_cell, power_jack (no doc), robot_arm (`driver-only`),
  stepper_motor (`firmware-only`). Offered: 14 modules and USB-C; the
  studio offers 13 (it has the microSD card, which has no shape here,
  and holds the camera and the soil sensor for reasons of its own
  editor). The studio's vendoring was the model (a script a person
  runs, a pushed clean commit, a record, `--check`, `--dirty`), with one
  difference that is not a choice: the studio mirrors atech_docs whole,
  and it is private; this repository is public and every atech_docs doc
  is `visibility: internal`, so nothing of its text or code is copied
  here, only a few words per module the public SDK already ships. The
  firmware of a product is still built by the SDK (`atech build`), whose
  drivers come from atech_docs: the script compares them file by file
  (51 compared at 1.0.0a16 against atech_docs 8de1fe3, 2 differ, both
  screens', newer in atech_docs). Not done, and Julius's to decide: ten
  of the 64 kit examples use a held module (bird_cam, cat_wand, key_hook,
  motion_light; drawing_bot, mail_notifier, tea_steeper; arm_dock;
  coffee_scale, hydration_coaster), and so do shipped example projects
  made from them; they are unchanged and still build, and a plan made
  from one is sent back for the held module. No shape for the microSD
  card. No whole product run was made on the new catalog. (2) The
  assembly video: the modules in the shell and every cable arrived inside
  the shell, unseen; the wheels came down from above. Now a cabled module
  and its cable are steps of their own (`atech_steps.build`: "fit",
  "cable"), shown while the part that holds them waits lifted where its
  own step brings it from; a cable is drawn from the waiting module to
  the board (its corners take a share of the lift by how far they are
  from either end). Of several free ways in, the one away from the
  part's mate is tried first (`atech_assembly.outward`): the thin motor
  shaft blocks less than the 3 mm2 the measurement can tell, so "from
  above" was free too. MEASURED on a copy of that robot: `./check`
  passes, 27 steps (19 before), wheels "from the -Y side" and "from the
  +Y side", seven step sheets. A 47.7 s video of it (1145 frames, 549 000
  triangles) took 14.8 minutes with 14 worker processes on a machine
  doing nothing else; the app now says ten to fifteen minutes. Found by
  running `./check` on that copy and fixed the same day: the build
  itself read the plan's errors, so the design failed on its own PIR
  sensor the moment the module was held (now a plan is refused for a
  held module when it is made, and a design that has one keeps it, with
  a note); and the light, which drops down a chimney of the shell,
  started out of sight (a module whose way in is free now starts
  outside the part that holds it). Three of the four modules in that
  shell have no free way into their pockets (188 to 201 mm2 in the
  way); the step sheets now say so for the agent to judge. Tests: 142
  modules that touch the changed code; the ones that fail are the ones
  that fail on the commit before (the example builds among them, 35 of
  them before and after), and four that failed only while the machine
  was busy passed alone (the toy car's check: 132 s after, 131 s
  before). Not done: the
  running app was not restarted and nobody has watched the video on a
  screen but its author, frame by frame; the look-over rounds read seven
  step sheets for this robot where they read five, and what that adds
  to a round was not measured.
- 2026-12-11, R1787 and R1788 (Julius, the same day: "define the
  information about each module in one place ... for the most part we
  should vendor from atech_docs"; "the agent should only add text on the
  product if the user has asked for it", then: a hint, not a check).
  **R1787.** What the app knows of a module was in some twenty tables in
  fifteen files. It is now one record per module,
  `agent_kit/modules/<name>.toml` (21 of them, read by
  `agent_kit/atech_records.py` with the standard library; TOML because
  CI runs plain Python without PyYAML), and every one of those tables is
  a view of the records. A dump of all of them before and after differs
  only where it was meant to: the microSD card reader is new, three
  modules got the name the firmware calls them by, an empty key is gone.
  Atech's own page of each offered module and the firmware drivers are
  copied from atech_docs (commit `8de1fe3a11b0`) by
  `tools/vendor_atech.py` into `agent_kit/modules/atech_docs/` with a
  manifest: 17 pages, 49 driver files. This repo is public and
  atech_docs is not, so the copy keeps limits: a page only for a module
  that has a record and is available; blocks marked internal are cut
  with atech_docs' own filter and any output still carrying the marker
  is refused; a driver only when it is byte for byte the one in the
  released SDK (1.0.0a16, MIT) - two newer screen drivers are therefore
  not copied; the manifest counts what was left out and does not name
  it. The planner is given a card per module (what it is, what to reach
  for it for, what it needs) where it had one line ending in the
  firmware's description; its instructions are 15,254 characters where
  they were under 8,000, and the test that guards their length was moved
  to 17,000. The builder gets each offered module's page as
  `reference/MODULE_<name>.md`. Offered modules: 16 (the microSD card
  reader and the CO2 sensor now with Atech's own models). The models
  were compared with atech-module-renders v1.17, which Studio uses: the
  14 GLBs here are byte for byte the same; `micro-sd.glb` and
  `co2-sensor.glb` were added and their STLs built from them
  (`projects/release_stl.py`, which also proves a stored STL is the one
  it would build). The CO2 sensor's stand-in model is gone.
  **R1788.** The agent is told, in the three places that spoke of
  lettering, that text goes on the product only where the person
  indicated it or it obviously belongs; lettering no longer counts as
  one of the details a product needs. No check: what a person meant by
  "a friendly greeting" cannot be measured.
  MEASURED: the whole suite on the final state, 4,202 tests in 215
  modules, 7,277 s. 25 modules fail; 19 of them are the ones that fail
  on the commit before (the example builds among them), one is an
  environment path (`test_style_eval_hooks_r1409`), one was this change
  (the planner length guard, moved), two failed only under the load of
  the suite and pass alone (`test_busy_r1320`, `test_style_kit_r1403`),
  one is two timing limits of form helpers this change does not touch
  (`test_kit_form`: 5.73 s where 5 s is allowed, 14.86 s where 7 s is),
  and one is a broken example build (`test_product_fc_r1004`: the debug
  duck's port rule). `./check` on a copy of the cat robot passes with
  the new code. An independent review (one agent, read-only) was
  acted on before this entry: among what it found and what was fixed, a
  manifest that named the private files left out, and drivers copied by
  name where they are now copied only when identical to the SDK's.
  Not done: no whole product run on this state; the open app was started
  before it; `micro_sd_card` has no opening for `./check` to judge (the
  card slot is not checked); the SDK's limits of one card reader a
  project and of which modules share the SPI bus are not in the plan
  check; how far a card stands out of the reader was not measured;
  `--sdk-python` of the vendoring tool needs Python 3.11 or newer. I
  edited kit code while a product run of Julius's was live in the app
  that runs from this tree; its transcript shows no failed check. The
  reader was split so that old and new code can be loaded side by side,
  and the suite is now started through a guard that stops it when a run
  begins.
- 2026-12-11, R1789 (Julius, on the assembly video of his robot: the key
  cap "cannot be placed floating in the air", the button "is put in place
  before the green button on top of it", the ball keeper "should also
  slide in from the bottom and not from the side", the cable steps are
  not clear because "the shell is blocking the view"; "look over how the
  agent/harness handles direction in combination with ordering of steps
  in general"; "take care in making changes that generalize").
  What was wrong in general: the plan's order is written before there is
  geometry and was taken as it stood; each step was asked only whether
  there is a way in; a direction that needed the snap allowance ranked
  the same as a free one; a bought part whose body is named by the
  part's id was "not in the plan" and went on last; a step's picture was
  judged by the part's box, not by whether the part can be seen.
  What is there now: `atech_assembly.settle` makes the order followable
  from the built geometry and moves only what a measurement says cannot
  work (a part waits until something it touches or is joined to is in
  place; a part with no way in once its holder is on is fitted into the
  holder first, the order inside found by taking the group apart; a part
  blocked at its turn goes on at the last moment it still has a way in);
  a free way in is taken before one that needs the allowance; the moved
  parts are moved in `plan.json` too; `atech_steps.views` says which
  printed parts cover what a step is about and the video draws them
  see-through. No rule names a part, a product or a kind of product.
  MEASURED on a copy of the robot: the keeper is free from below and
  passes through 37.3 mm2 of the base sideways; the ball is blocked only
  by the keeper; the cap is blocked by the shell from above (65 mm2) and
  by the button from below. `./check` passes; the assembly part of it
  takes 2.6 s where it took 6.3 s. 22 steps: ball and keeper from below,
  light, cap and button fitted into the waiting shell from below in that
  order, the two cable steps with the shell see-through, the shell on
  "with Light, Button cap, Button". The video was rendered (989 frames,
  41 s; 1,478 s to render with 14 workers on a busy machine) and its
  frames were looked at: the three things reported are gone. On a fresh
  copy the check changes one thing in `plan.json`: the cap now stands
  before the button.
  Five other saved designs, old code against new: four pass with both
  and keep their order (three get see-through cable steps); the desk
  robot fails with both on a sealed button it had before, and its old
  "Head_Front cannot be put in its place" is gone (it is fitted into the
  head's back first). A design with wheels of 290,000 triangles ran out
  of the 25 s the check gives the assembly with the first version; rays
  by 4 mm strips and merged fine samples bring it to 7.6 s (3.1 s
  before this change), with the same verdicts and directions on the two
  designs compared with and without the merging.
  An independent review (one agent, read-only) found thirteen things;
  twelve were acted on, each with a test that fails when its fix is
  taken out. Three were real faults of the first version: a crash on one
  shape of plan, a cabled module lost when its holder is itself fitted
  into a part, and a part passed without being measured when its
  holder's direction was unknown. 750 random designs through the
  reviewer's script: no exception, no body lost. The whole suite on
  commit `5f02f35`: 4,255 tests in 216 modules, 5,979 s; 24 modules fail, 60 tests, every one of them a test
  that failed on the state before (the planner length guard of R1787
  no longer does). One fix came after that run, with its test: moving a
  part in the plan also listed the USB-C module where the plan had left
  it to be implied. `test_order_r1789` (53 tests now),
  `test_assembly_r1740` and `test_steps_r1780` pass on the final state,
  and so does the robot's check.
  Not done: the agent's own step pictures draw nothing see-through; a
  part is "held" when it touches or is joined to something, whether it
  stays there when the product is turned over is not asked; only
  straight moves along the six axes are measured; the video shows the
  cap going up into an upright shell that hangs in the air, where a
  person would turn the shell over; three thresholds were set on few
  cases (`CABLE_END`, `FIT_WAY`, `SNAP_STEP_MM2`); moving a part in the
  plan can change what the next build cuts for it (`hw.clear` follows
  the order); no whole product run on this state.
  FOUND, not fixed: the same `model.py` does not build the same shapes
  every time. Six builds of the robot gave a shell of 607, 621 or 625
  faces and a chassis of 494 or 498 (three of them with
  `PYTHONHASHSEED=0`), and the wall probe, which samples 166 points a
  part, then flips: one check of the unchanged robot failed on "a wall
  only 0.08 mm thick" that the runs before and after did not have. The
  cause is not known; a step of the kit that works against a time
  budget is a guess. It predates this change.
