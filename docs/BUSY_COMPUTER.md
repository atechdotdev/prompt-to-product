# A busy computer never fails a build (R1310-R1360)

Asked 28 Nov 2026, after the "Make me an RC car" chat stopped at level 5 of
9: "we can't have failing builds because the user has a slow or occupied
computer". Plan written the same day, on the branch `cad-workflow-merge`.

## What happened

Level 5 ran `./check` six times between 15:16 and 15:40, and every run was
killed at the 210 s hard stop with no output. `model.py` itself built in
30-45 s each time (`progress.log`). What did not finish was the checker's
own work after it (about 120 s on this car), on a machine at load 27 with
the app's preview builds running beside the check. The message said
"model.py produced no result ... Make the build lighter or find the
endless loop", so the agent spent 20 minutes switching its own level-5
features off, and then 10 minutes waiting for the load to drop. A network
failure at 15:54 ended the turn.

The same `model.py`, checked again at load 15-18: CHECK PASS in 126-157 s.
Where the time went (157 s, sampled every 2 s): model.py 38, review
pictures 24, ports and cables 18, facts 18, layout 14, holders 12, gears 8,
printability 6, fastening 6, shaft fits 2, the rest 11.

## The rule

A time limit exists to stop a runaway: an endless loop, a script that
sleeps, an operation that will never end. It must not measure how busy
the computer is. So:

1. **Limits count the time the build had the processor ("own time"), not
   the time it waited for other programs.**
2. **Only `model.py` has a limit of its own** (180 s in quality mode, 60 s
   in fast mode, as now). The checker's own work after it is ours, not the
   agent's, and is never cut short by the model's limit.
3. **When the computer is too busy to finish in time, the answer is
   "unfinished, run it again", never a failure** and never "make the build
   lighter".

## The limits today, and what each becomes

| Where | Today | After |
|---|---|---|
| `check.py` SIGALRM on model.py | wall clock, `timeout` | own time: on the alarm, the own time is read; if the budget is not spent, the alarm is set again for what is left |
| `check.py` watchdog thread | wall clock, `timeout` + 10 | own time, the same way |
| `check.py` RLIMIT_CPU | CPU-seconds | unchanged (CPU time does not grow with load) |
| `./check` wrapper's hard stop | `timeout` + 30 s wall clock, for model.py and the whole check | a backstop for a hang only, at the agent's patience (below) + 45 s |
| `./check` lock wait | `flock -w` `timeout` + 60 s, then "exited with code 1" | waits up to the patience; a wait that runs out says UNFINISHED and who held the lock |
| Studio's build (`sandbox.Job.poll`) | `timeout` + 5 s wall clock, whole job | from a heartbeat the child writes: model.py's own time over its limit, no heartbeat for 10 min, or 30 min in all |
| Analysis budgets (PRINT 6 s, walls 20 s, floating 45 s, holders 4 s, motion 8 s, gears 20 s, the bed 6 s) | wall clock | own time: a busy computer judges the same parts as an idle one |
| `atech_form` fillets (25 s), `atech_detail.soften` (8 s) | wall clock, inside model.py | own time: the same script makes the same part on a busy computer |

## Own time

`agent_kit/atech_clock.py`, one function `now()`: seconds of own time since
the process started.

- **Linux.** The kernel keeps, for every thread, the time it ran and the
  time it waited in the run queue (`/proc/self/task/*/schedstat`). Between
  two readings: `busy` is the share of the interval the busiest thread was
  runnable, `share` = run / (run + wait) over all threads, and own time
  grows by wall × (busy × share + (1 − busy)). One starved thread loses
  exactly its wait; eight threads that each ran half the time get half the
  wall; time asleep or blocked counts in full, because a sleep is not
  slowed by a busy computer and a script that sleeps must still reach its
  limit on time.
- **Waiting for a forked child** (atech_form runs makeFillet in a child, to
  kill an OCCT hang): the parent `follow()`s the child, so its idle time
  grows at the child's rate. A starved fillet uses up neither its own guard
  nor its parent's budget.
- **macOS and others.** No such record per thread: the wall time is
  multiplied by cores / load average (at most 1).
- Read at most every 0.1 s; in between, `now()` moves on at the last
  rate. Threads that end between readings drop out.

MEASURED while building it: scaling the whole wall time by run / (run +
wait), the first version, made a loop of 10 ms sleeps take 76 s to reach a
2 s limit at load 33 (each wake-up queued); and counting a sleep at
cores / load let a sleeping fake hang outlast its 12 s guard. Both are
unit tests now.

What it does not see: two threads sharing one physical core (hyperthreads)
both count as running. MEASURED (24 logical cores, one spinning thread
beside 48 busy loops): the loop made 51 % of its idle progress, own time
said 71 %. The 180 s budget against ~40 s of real work leaves room for
that.

## The agent's patience

The agent's command line gives one shell command at most 10 minutes.
`./check` therefore always answers within that: at the patience (540 s of
wall clock from the moment `./check` was asked, the lock wait included) the
check ends with

    CHECK UNFINISHED: the computer is busy - <what had finished, where it was>.
    This is not a fault in model.py: run ./check again.

and exit code 4. Studio's own build has no patience: the person sees it
building and can cancel it.

## Steps

| # | Step | Done when |
|---|------|-----------|
| R1310 | **This plan; `atech_clock`; model.py's limit on own time.** `_arm_timeout` re-arms on own time; the messages say "of its own time". | Unit tests: the clock against fake schedstat readings (idle, half starved, sleeping, a thread that ends); a FreeCAD test: an endless loop and a sleep are still stopped at the limit; a script that is slow only because every core is busy is not. |
| R1320 | **The analysis and the fillets on own time.** Every budget above reads `atech_clock.now()`. | A test per budget's module that the deadline is own time (a fake clock); the fillet result does not change under load. |
| R1330 | **CHECK UNFINISHED.** A stage name and heartbeat from `check.py`; the patience; `_emit` prints UNFINISHED; the wrapper's hard stop, lock wait and "no result" texts; the stage and model.py's time in every such message, never "make the build lighter" when model.py had finished. | Tests on the wrapper text (patience, no 240 s lock wait, the messages); a FreeCAD test of an unfinished check (a tiny patience). |
| R1340 | **Studio's build on the heartbeat.** `Job.poll` stops a child only as the table says; the app's preview builds run at lower priority. | Unit tests of `poll` with fake heartbeats; an offscreen test that a preview build starts with lower priority. |
| R1350 | **Everyone who reads a result knows UNFINISHED**: the panel, the level loop, the eval harness, the prompts and TRAPS. | Their tests; the prompt stays within its budget. |
| R1360 | **Prove it.** The RC car's level-5 `model.py` under artificial load (a busy loop on every core), before and after; the test suite before and after; CHANGELOG, README, results below. | Before: no result at the hard stop. After: CHECK PASS (or UNFINISHED, never FAIL). No new test failures. |

## Results

Commits on `cad-workflow-merge`, one per step: R1310 `ded40d8`, R1325
`22a3c1e`, R1320 `98b85d8`, R1330 `454f921`, R1340 `ac6953a`, R1350
`0089729`, R1360 (this section, CHANGELOG, README).

Found on the way:

- **R1325, a sandbox escape (fixed).** The wrapper kept its exit status
  and start time in the scratch HOME, which the sandboxed child may write,
  and read them back into `$((...))` outside the sandbox. With bash as
  `/bin/sh` (as on this machine), a `model.py` that wrote `a[$(cmd)]` to
  `$HOME/rc.t` had `cmd` run with the user's rights (MEASURED: a marker
  file was created; `test_check_wrapper_r1325` fails on the old wrapper).
- **The clock's first formula was wrong twice** (see Own time): a loop of
  short sleeps reached a 2 s limit only after 76 s at load 33, and a
  sleeping fake hang outlived its 12 s guard. Both are unit tests now.
- **The prompt budget** (`test_design_first_r600`, 32 000 characters) was
  already over before this work (40 761); the UNFINISHED lines add 108.

### R1360: the proof

The RC car's level-5 `model.py` from the chat that stopped, through the
real `./check` (bubblewrap, quality mode, the chat's own context), with a
busy loop twice over on every core (load 55-60 on 24 logical cores):

| | before (`907b18b`, R1300) | after (`0089729`, R1350) |
|---|---|---|
| last line | `CHECK FAIL: no result (it ran past the hard wall-clock stop of 210 s)` | `CHECK PASS` |
| advice | "Make the build lighter ... or find the endless loop" | none needed |
| `./check` wall clock | 210 s (killed) | 441 s (inside the 540 s patience) |
| model.py | not known (no result) | 72 s wall, 33 s own time |
| problems | - | 0 |

Test suite (every module in its own process, 3 at a time, the bundled
Python and freecadcmd), before on `907b18b`, after on `0089729`:

| | before | after |
|---|---|---|
| modules | 129 | 135 (6 new: `test_busy_r1310`-`r1350`, `test_check_wrapper_r1325`) |
| modules passing | 101 | 110 |
| failing test cases | 185 | 182 |

No module and no test case that passed before fails after. Three modules
that failed before pass after (`test_import_gallery_r970`,
`test_kit_form_r270`, `test_kit_detail`: their wall-clock speed checks,
which the busy machine decides either way). The 25 modules that fail on
both are failures of the tree before this work (102 of the 182 cases are
`test_every_seed_passes_its_archetype` and `test_every_example_passes`).

## Not in this plan

- Making the checker itself faster. Worth doing (the review pictures and
  the port check are 40 % of it), but a faster check still must not fail
  on a slower computer.
- Running stages in parallel.
- Remembering finished stages between runs (only overlap pairs are cached
  today, `.atech_check_cache.json`).
