# Production-ready brief (Julius, 2026-12-09)

Julius's instructions for the `make-it-complete` work, saved word for word so
they can be re-read during the work. Decisions made after this brief are
recorded at the bottom, under "Decisions".

## The brief (verbatim)

We wish to make this program a production ready piece of software and you will be given the main responsibility of making that happen.

The UI needs to be polished such that it is comfortable for a human user to use. Buttons need to be easily located, the workflow should be clear from the start (i.e. how do I start a project, how do I control design direction, etc). The user should not have to fumble to start a project and only after the agent working for a while they realize the didn't get to select certain settings they wanted (style, colors, CAD only or complete prompt2product, etc).

We also want to enable the program to work on MAC, linux and windows.

Eventually we want to have a download button from our website (/home/julius/Atech/studio, create a worktree there if you start work on that).

The program has had a lot of issues with failing due to timouts and similar, that needs to be fixed. You have a lot of freedom when it comes to choosing how the actual prompt2product (and just CAD, note "AND", both CAD on its own and prompt2product, i.e. electronics and wires, needs to work. I think in practice making prompt2product work implies CAD will work about as well so focus on the harder task first) should work. Look up state of the art repos (like text-to-cad) and draw inspiration from there.

Do end-to-end tests to make sure the program actually works after you have made major changes. Note that the current program seems to do a multi step process before a product is completed. You can cut that down as long as quality is intact.

Wiring and assembly needs to be thoughfully executed as otherwise the products generated can't actually be realize in which case this program is useless. Fittings of parts and the like has been well studied by Gustav and his agent(s) (I think this work is already implemented, it should be in Git, take a look and make sure it is actually used properly).

Make a detailed plan for this work. You are free to choose the order in which to do things.

Use subagents strategically. Spawning 10 agents just to read the code is not always a good option. Similarly parallel review agents tend to just consume added token usage and takes more time, without really adding to the benefits. Use them sparingly and carefully. When work can actually be done in parallel (doesn't interfere code wise and performance wise (note that running the program can be quite compute intense so parallel runs will worsen performance which can be confusing if not considered)).

The UI work likely needs more thorough work than you initially think. Attention to detail is important.

A lot of the example builds in this repo are broken due to some recent changes made, no need to fix them, that will take way too long. Though, I have noticed that for example asking the program to make a car tends to make the same car over and over. I fear there some overly deterministic reason for this. Determinism is good but not if it sacrifices capability. I hope you understand to consider the implications of this. We want important steps like wiring and mechanical mechanisms to be as deterministic as possible as they are easy to subtly implement wrong. However the creativity of the agent should not be sacrificed when it comes to design direction. Asking for a car causing the same car to be draw over and over doesn't feel like a "prompt to product" system for a user, instead that will be percieved as a tool that just look up premade designs. Some small premade components that can be reused are generally a good idea however. So as you can see this point is hard to get right and will likely require some experimentation.

When making the plan and doing the work, be careful so subagents don't interfere with eachother. Also, note that some steps will require iteration so the plan needs to account for this, don't keep it too strict.

Don't be afraid to redesign some fundamental parts of this system if you think it can make it better, then evaluate and iterate. We may be stuck in a local optima right now so to break out, I think it is a good idea to, as I said, take inspiration from open source tools that do the same thing/similar things.

Hard parts include (not necessarily in any special order):
 1. UI/UX design
 2. Correctness of assembly and electronics/wiring
 3. Creativity of the agent without sacrificing point 2.

Do an initial analysis with all this in mind (make sure to save my instructions so you can refresh you memory with them as needed) and then ask me for clarifications. Once we have settled your uncertainties I will let you and your subagents work autonomously until you consider yourself done.

## Further ideas from Julius (verbatim, same day)

Some more spontaneous ideas/thoughts about how the program can work, you don't have to use them but they may be good for inspiration:
 - Storing some pre-made parts like hinges, wheels and other common mechanical parts. I suspect these can be found online. The agent can then grab parts it needs when they match what it needs and build from that (modify them as needed). That should make it easier for the agent to build things that are mechanically correct.
 - Letting the agent build some sort of graph of its work/work that needs to be done. May make it easier for it to trace how things should be put together (a car could be a car node -> splits into a chassi node and a drive train node -> these continue splitting, etc). This idea I think requires some refining.
 - Using some sort of text-to-image model to give the agent an initial baseline. This model would of course need proper context to be useful.
 - I think it is a good idea to let the agent ask the user for refining questions (such as design direction, color choices, parts they have (Atech only, other parts)). It is safe to assume they have a 3D printer at least

## Decisions

Julius, 2026-12-09, answering the questions after the initial analysis:

1. **Base branch.** Fast-forward `make-it-complete` to `cad-workflow-merge`
   (done, e7a9c07), then recheck what that branch really has and what works,
   and update the plan from that.
2. **Subagents and budget.** Subagents stay on Opus. Use at most about half
   of the weekly usage limit ("I am not sure how well this can be
   controlled"). Live test runs through the `claude` CLI count against the
   same limit.
3. **Commits and pushing.** Committing and pushing branches is allowed.
   Do NOT run GitHub Actions. Windows testing waits until Julius has a
   Windows computer: leave that work for later, but no design decision may
   block the Windows path.
4. **Concept step.** Agreed: a new project may first show two or three
   concepts to pick from, with a skip.
5. **Text-to-image.** Later. Julius doubts agent-drawn silhouettes are
   enough for complex builds and expects a dedicated image model will be
   needed for this to be useful; not part of this round.
6. **Time target.** One hour is the upper limit for a finished product;
   20-30 minutes is the wish.
7. **Other parts.** Focus on Atech: it is the only path that can be tested
   in practice. Exception: wiring has no final "module", so that has to be
   filled in for now.
8. **Hardware facts.** Cables exist but are not production ready; they are
   around 8 cm. Friction holding the modules is mostly fine and may need
   iteration. Default material: not decided.
9. **Signing (Apple, Windows).** Later.
10. **Engines.** Claude Code first-class; Codex and Cursor best effort.
11. **Website.** To be discussed later.

Julius, 2026-12-10, after his second trial (a robot that follows a cat):

12. **Modules and firmware follow Atech's own sources.** "The firmware and
    module selection should follow studio I think. Perhaps via a similar
    vendoring system that is used there. A big problem with the current
    system is that we do not have a PIR sensor so that is just wrong. We
    need a consistent way to bring in module and firmware updates from the
    atech_docs so I think a system similar to how studio does it is a good
    starting point."

Julius, 2026-12-11:

13. **One place for what the app knows about a module.** "We should
    definetily define the information about each module in one place (in a
    reasonable config format such that it can be read programmatically
    where needed). For the most part we should vendor from atech_docs (the
    firmware and md files there is fine to copy over, the SDK and Studio
    already does that, just let me know if you are unsure and we can
    discuss). Usage information like what each module can be useful for can
    be defined here for now and for each such instance we can discuss if it
    should be added to an appropriate place in atech_docs instead."
14. **The models follow studio's.** "There should be a model for the SD
    card reader, there is one used in studio. Double check the models used
    here against the ones in studio (studio uses this repo upstream:
    https://github.com/atechdotdev/atech-module-renders)".
