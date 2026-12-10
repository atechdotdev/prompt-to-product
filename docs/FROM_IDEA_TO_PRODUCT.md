# From an idea to a product

This page says what happens between "I want a car" and a product you can
print and put together: what you choose, what the agent does, what you see
while it works, and what the app has checked when it says a design is done.

It describes the app as of December 2026 (rounds R1700 to R1755). Where a
number is given, it was measured on one Linux computer with Claude Code and
claude-opus-5-5; the measurements are in
[`PRODUCTION_READY_PLAN.md`](PRODUCTION_READY_PLAN.md).

## 1. You say what to make

Every way of starting a project opens the **New project** sheet, whether
you start from the box on Home, from the projects list or from the menu.

| You choose | What it does |
|---|---|
| **What are you making?** | Your words. Pictures or 3D files can be added. |
| **A working product** or **Just the shape** | A working product has the Atech board and modules inside, with wiring and firmware. Just the shape is a 3D model to print, with no electronics. The choice is kept with the project. |
| **Look** and **Colours** | One of the looks in [`STYLE.md`](STYLE.md), or "Agent's choice". A text for the front if you want one. |
| **Size** | Let the agent decide, fits in a pocket, in a hand, on a desk, or your own size. |
| **Parts and printing** | The modules you have (or "let the agent choose"), your printer, your filament. |
| **Ask me first** | On: the agent may ask a few questions before it builds. |

Only the first box must be filled in. The sheet says at the bottom whether
the AI engine is ready, so you find out before you start, not after.

## 2. The agent makes a plan, and you decide

About half a minute after **Start designing**, the chat shows the plan. No
3D model exists yet.

The plan card has:

- **What it is**, in one or two sentences, and about how big.
- **What it will have** (a working product only): each module with its
  job, such as "eyes: sees what is ahead".
- **Parts to print** and **what to buy** (screws, an axle rod).
- **A few questions**, each with two to four answers and one already
  chosen. They are questions whose answer changes the design: who it is
  for, where it is used.
- **Pick a direction**: three designs of the same product that differ in
  outline and proportions, each in a sentence. Or "Surprise me".
- A line for anything else the agent should know.

**Build it** starts the design. **Change the plan…** sends your words back
to the planner, which writes the plan again.

The three directions are different every time you ask, also for the same
words: each plan starts from three shape ideas drawn out of twenty-four
(a pebble, a wedge, a piece of furniture, a drum, a shell, and so on). The
modules and how they are wired do not change with the direction.

### How the hardware is planned

Modules plug straight into the board unless their job is somewhere the
board cannot be. A plan may put at most four modules on cables, and never
a module that takes two ports. Two motors that drive wheels are plugged
into ports that face each other across the board, so the two wheels share
one axis. The Atech cable is 80 mm long; the app allows 72 mm of route for
it and fails a design whose cable is longer.

## 3. Three steps

A strip above the chat shows where the design stands:

    ✓ Plan  ›  Form  ›  Build  ›  Finish          12 min

| Step | What is made | What you can do |
|---|---|---|
| **Form** | The product's shape as solid masses, one per printed part, with the board and the modules already in their places and every cable inside its reach. | When it is built, the **look check** asks whether the look feels right. Go on, change the style, or say what to change. If you do nothing it goes on by itself after 90 seconds (the Go on button counts down); **Wait for me** stops the count. The time, and the look check itself, are under Settings. |
| **Build** | The masses become real parts: hollow shells with even walls, the split between parts, screws and snaps, what holds the board and each module, the openings in front of sensors, lights and the USB-C socket. | Tick **Pause after this step** while it works, and the design waits for you before the last step. |
| **Finish** | The details that make it recognisable, colours and materials, the last check. | When it is done the strip says **Next: print it and put it together** with **Make it**. |

After Finish the agent **looks the product over**: it reads pictures of
the finished product from its six sides and of the assembly step by step,
writes down what does not belong (a bit sticking out of a smooth surface,
a part that hangs in the air, a step no hand could do), fixes it and looks
again. The chat shows these turns as "Looking it over (1 of 2)"; there are
at most two, and a round that finds nothing ends it.

You can write to the agent at any time. A message of your own ends the
three steps: the agent then does what you asked, as in any chat.

**Assembly video** on the view bar makes a video of the design as it is
now: the finished product, then how it goes together, step by step, in
the order and from the directions the check checked. It is made only when
you press the button (ten to fifteen minutes for a product of thirty parts, in
the background); press it again
after a change.

### If it stops

- **Stop** (the button where Send was) ends the turn. The strip then says
  "Stopped in Build." with **Go on**, which takes the step up again where
  it was left. The same after you close the app in the middle of a design
  and open the project again.
- **A usage limit, a busy service, no internet**: the app names what
  happened and offers **Resume**. Nothing is rolled back and the design so
  far is kept. For a usage limit it says when the limit resets, when the
  engine tells it.

### How long it takes

Measured so far, one run each:

| Product | Time | Cost at API prices |
|---|---|---|
| A hinged box for earbuds, shape only | 24.6 min (Form 51 s, Build 9.0 min, Finish 13.3 min) | 6.61 USD |
| "I want a car", a working product with two motors, a speaker, a distance sensor, a light and a button | 79.7 min (Form 7.1 min, Build 45.6 min, Finish 27.0 min) | 17.89 USD |

The first picture of the shape appeared after 23 seconds for the box and
after a minute for the car. A working product takes much longer in Build:
that is where every module gets what holds it and every cable is led
inside the shell. Most of the time is the check, which runs after each
change; making it faster is the next piece of work.

## 4. What "checked" means

Each time the agent changes the design it runs the app's check, and a step
is only done when the check passes. For a product with a plan the check
fails a design when:

- a module of the plan is missing, a module is there that the plan does
  not have, or a plugged-in module sits on another port than planned;
- a cable is longer than the real cable reaches;
- a part cannot be put in: for every part, in the plan's order of
  assembly, the check looks for a straight direction the part can come in
  from with what is already there in place;
- a wheel or gear sits on a motor's D-shaft with a round bore, or with its
  flat turned away from the shaft's;
- the electrical rules have an error: nothing powers the board, a port is
  used twice, a module the firmware cannot drive on that port;
- two parts overlap, a shape is broken, a wall is under 0.6 mm (it does
  not print), or the design misses a number you gave.

A wall between 0.6 and 0.8 mm and a part that hangs over air are warnings:
the agent is told, and the step still passes.

What the check does **not** tell you: whether a snap fit holds in your
filament, whether a pocket that fits in the model fits on your printer
(the clearances come from prints in PETG on one printer; the first print
is the test), and whether the firmware does what you meant. The values the
agent had to assume are named in its last message as "test on the first
print".

## 5. Make it

**Make it** opens the product window: the parts to print with their
orientation, the assembly steps in the order the check tried, the wiring
with the port of every module, the firmware, and a pack with every file.
A module plugged into the board slides in from the board's side (for
ports 7 and 8: from its ends); the steps say so.

## If you only want the shape

Choose **Just the shape** on the sheet. You get the same plan card (parts,
questions, directions) and the same three steps, without modules, wiring
and firmware.
