# Style with the real agent (R1409, R1411)

Does the agent follow the style a person picks? This page holds the real-agent
runs of 2026-11-29, what `style_compare` measured on them, and what the
pictures show. The user guide is [STYLE.md](STYLE.md).

Short answer: **for the wall hook, yes, on every measure. For the cars, it
could not be measured**: in all four car runs the agent spent its whole
25-minute level 1 turn re-planning the seeded toy car's hardware, so no car
body was ever drawn, styled or not.

## How to run it

From `addon/AcadAgent`:

```
python3 tests/eval/run_eval.py --style-file tests/eval/style_items.json \
    --only car_none,car_retro,car_bubbly_mia --max-level 1 --jobs 1 --tag style_r1
python3 tests/eval/run_eval.py --style-file tests/eval/style_items.json \
    --only car_retro,hook_workshop --max-level 1 --jobs 1 --tag style_r2
python3 tests/eval/style_compare.py ../../docs/verification/eval/style_r1_1 \
    ../../docs/verification/eval/style_r2_1
```

`ATECH_ARTIFACTS` must name the parts library by its real path (no symbolic
link in it): the agent's `./check` runs in a sandbox that cannot follow a link
into the home folder. The first try of round 1 died on exactly that (see
"Runs").

`style_compare` checks each item's `model.py` again with the built
`freecadcmd` and the item's own `style.json`, and writes `style_compare.md`,
`style_compare.json` and a contact sheet `style_compare.png` into the last run
folder. Its pictures go to `style_compare_pictures/`. It costs no agent turn.

## The items

`tests/eval/style_items.json`:

| id | prompt | style | levels |
|---|---|---|---|
| car_none | I want a car | none (Agent's choice) | on, stop after level 1 |
| car_retro | I want a car | Retro radio, Teal | on, stop after level 1 |
| car_bubbly_mia | I want a car | Sweet and bubbly, Candy; text "MIA", for "my daughter Mia", a star | on, stop after level 1 |
| hook_workshop | a wall hook for headphones | Workshop tool, Concrete | off (one turn) |

## What is measured

Each measure is PASS, FAIL or CANNOT DETERMINE. CANNOT DETERMINE means the
measure had nothing to look at; it is never counted as a pass.

| measure | how | PASS when |
|---|---|---|
| palette | share of the designed parts' surface area whose colour is a palette colour (within 0.06) | at least 80 % |
| edges | round and sharp edges counted by the check, against the style's edge language | the style's kind of edge wins |
| owner's text | the text the check finds on the model | the owner's text is there |
| S.color roles | the palette roles `S.color(role)` was called with | at least one |
| free recolour | the same `model.py` checked again under the style's second palette, no agent turn; mean colour of the model in the 3/4 view | it moves by dRGB 0.15 or more |
| distinctness | mean model colour in the level render, between items with the same prompt | dRGB 0.15 or more |

`style_compare` also reads `model.py` without running it: does it call
`cad.style()`, which style calls does it make, and does it write palette
colours as literals (they would not follow a recolour). A model that kills
the check before its `ATECH_CHECK=` line, a check that prints nothing, or one
that wrote its result file but no `ATECH_CHECK=` line, is
CANNOT DETERMINE (tested: `tests/test_style_eval_hooks_r1409.py`).

## Runs

Five real-agent runs, as planned, plus one repeat of a run that died for a
technical reason.

| run | items | result | wall | cost |
|---|---|---|---|---|
| round 1, first try | car_none, car_retro | died: the library path was a symbolic link the sandbox could not follow, so `./check` failed with "library missing" in every call. Stopped, fixed (`readlink -f`), repeated once. | - | car_none $2.79; car_retro unknown |
| round 1 | car_none | timed out at the 25 min level turn limit | 1503 s | unknown (killed before the CLI's result) |
| round 1 | car_retro | timed out at the 25 min level turn limit | 1518 s | unknown |
| round 1 | car_bubbly_mia | timed out at the 25 min level turn limit | 1500 s | unknown |
| round 2 | car_retro | timed out at the 25 min level turn limit | 1500 s | unknown |
| round 2 | hook_workshop | built, check PASS, 3 of 3 checks | 1558 s | $8.02 |

Each run record names the add-on file it loaded (`acadagent_file`): the
checkout's own `acadagent/build.py`, not an installed copy.

## Results

| run | item | built / check | palette | edges | owner's text | S.color roles | free recolour |
|---|---|---|---|---|---|---|---|
| round 1 | car_none | no / FAIL | CANNOT DETERMINE | CANNOT DETERMINE | - | CANNOT DETERMINE | - |
| round 1 | car_retro | yes / FAIL | CANNOT DETERMINE | CANNOT DETERMINE | - | none (FAIL) | dRGB 0.00 to Walnut (FAIL) |
| round 1 | car_bubbly_mia | no / FAIL | CANNOT DETERMINE | CANNOT DETERMINE | "MIA": CANNOT DETERMINE | CANNOT DETERMINE | CANNOT DETERMINE (nothing built) |
| round 2 | car_retro | no / FAIL | CANNOT DETERMINE | CANNOT DETERMINE | - | CANNOT DETERMINE | CANNOT DETERMINE (nothing built) |
| round 2 | hook_workshop | yes / PASS | 100 % of 50,858 mm² (PASS) | 18 round, 683 sharp (PASS) | - | body, second, accent, trim (PASS) | dRGB 0.20 to Safety (PASS) |

What `model.py` asks for, read without running it:

| run | item | cad.style() | style calls | palette colours as literals |
|---|---|---|---|---|
| round 1 | car_none | no | none | none |
| round 1 | car_retro | no | none | none |
| round 1 | car_bubbly_mia | no | none | none |
| round 2 | car_retro | no | none | none |
| round 2 | hook_workshop | yes | color x9, edges x5, mark x1 | none |

### car_retro, round 1 and round 2

| | round 1 | round 2 |
|---|---|---|
| level 1 wording | as shipped | plus "S.color(role) on every part" (see below) |
| system prompt | 31,133 characters | 31,154 characters |
| outcome | timed out after 3 failing `./check` runs | timed out before its first `./check` |
| its own model.py | written, 13 parts: board, motors, modules and ribbons; no body | not written: `intent.json` and `project.yaml` were written at 23 min, the kill came before `model.py` |
| S.color | none | CANNOT DETERMINE |

Neither round reached the style. The wording change could not be judged.

### Distinctness

No pair of cars could be compared: only round 1's car_retro has a level
render, and it shows bare hardware. Every car pair is CANNOT DETERMINE.

### Prompt size

| item | system prompt |
|---|---|
| car_none (no style) | 30,754 |
| car_retro | 31,133 (round 2: 31,154) |
| car_bubbly_mia | 31,241 |
| hook_workshop (levels off, one turn) | 41,809 |

A styled car prompt is 379 to 487 characters longer than the plain one. The
comparison with the pre-trim `launch_simple_car` result is CANNOT DETERMINE:
there is no such result on this computer.

## What the pictures show

![The 3/4 view of every item](screenshots/style/style_runs_r1_r2.png)

*Looked at on 2026-11-29.*

- **The three cars do not look different, and the styled ones have no more
  character.** There is no car to look at: every car picture shows the Atech
  board, the wheel motors and some ribbon cables, in the library's own dark
  grey. car_none, car_bubbly_mia and round 2's car_retro show the same seeded
  hardware up to its first error. This says nothing about the style either
  way.
- **The workshop hook follows its style closely.** Chamfered edges on every
  plate and the arm, concrete grey body, safety orange on the parts a hand
  touches (the tip cap and the cable cleat), dark rubber pads, visible
  screw heads, and "ATECH" and "1 KG" debossed on the spine in the style's
  font (`S.mark`, `S.font`). It reads as a
  tool, not as a generic bracket. Its colours move with the palette (the
  free recolour passes), because every colour comes from `S.color`.

## Why the cars never got a body

"I want a car" is seeded with the toy car example. At this tree's base that
example fails `./check` at once: its USB-C module is on port 7, and the
library now allows it only on port 8. With that changed, the next ribbon
cable (the port 5 motor, line 223) fails the newer ribbon rules too. Level 1
tells the agent the seed "is a build that passes ./check", and keeps its
hardware. So each agent re-planned the whole hardware layout first (USB-C to
port 8, new motor ports, new ribbon routes) and hit the 25-minute limit of a
level turn before drawing a body. The same seeds fail in the test suite
today (`test_every_seed_passes_its_archetype`).

The hook has no seed, so its agent drew the product from the first build.

## Changed after round 1

None of the four car `model.py` files called `cad.style()`. Three are still
the seed, with its own colour table; round 1's car_retro wrote a "hardware
probe" (board, motors and ribbons only) with no colours at all. The STYLE
block of the system prompt asks for `S.color`, but LEVEL 1's own checklist
named colours only for the brief, not for `model.py`. A styled LEVEL 1 now says "S.color(role) on every part"
(`atech_style.EDIT_L1_COLOUR`, 21 characters). The worst preset's system
prompt is now 31,299 of the 31,300 the budget allows, so the next style
words must take room from somewhere else.

Round 2's car_retro did not get far enough to show whether this helps.

## Round 3: the three cars, after the toy car was fixed (2 Dec 2026)

The seeded toy car follows the port rules since R1605, so the three car
items were run once more, each to the end of design level 1 (`--max-level
1`, real agent, three at a time):

![The three cars: no style, Retro radio, Sweet and bubbly](screenshots/style/cars_r3.png)

Left to right: no style, Retro radio (Teal), Sweet and bubbly (Candy, with
the text MIA asked for).

| item | built, check | palette (share of area) | style colours used | free recolour | cost, time |
|---|---|---|---|---|---|
| car_none | yes, PASS | no style to judge against | none | - | $6.01, 32 min |
| car_retro | yes, PASS | 90 % (PASS; the four black tyres are off it) | body, second, accent, trim, lens | PASS (to Walnut, no agent reply) | $6.95, 29 min |
| car_bubbly_mia | yes, PASS | 100 % (PASS) | body, second, trim, lens | PASS (to Lemon, no agent reply) | $7.14, 36 min |

What a person sees: three different cars. With no style the agent drew a
boxy green off-roader with a cream hardtop. Retro radio gave a low teal
coupe with chrome grille bars, cream lamps and tube bumpers. Sweet and
bubbly gave a pink rounded car with a bubble dome and lilac tyres. The
mean colour of the two styled cars differs by 0.63; each differs from the
unstyled one by 0.16 and 0.68.

What level 1 does not show yet:

- **The name.** "MIA" is not on the bubbly car at level 1. Lettering comes
  at a later design level; no run went that far, so it is not known from
  these runs that the name appears.
- **Edges.** Both styled cars count as "not yet in the style's edges" (about
  870 round to 1000 sharp). The edge language is level 3's job.
- Every item still shows the seed's `Body_Shell` to `Screw` overlap of
  0.057 mm3 in the harness's own overlap measure. `./check` passes.

So: the style reaches the agent, sets the colours and the kind of shape at
the first level, and a colour change is free. Whether the later levels
finish the look (edges, surface, the name) needs one full nine-level run.

## What to do next

1. Make the seeded examples pass `./check` again (port 8 for USB-C, and
   their ribbon routes). Until then, a car run measures the seed, not the
   style.
2. Then run car_none, car_retro and car_bubbly_mia again at level 1 and
   compare them with `style_compare`. That is the run this page could not
   do.
3. (Done in R1602.) Pass `ATECH_ARTIFACTS` into the sandbox by its real path, so a library
   behind a symbolic link works.
