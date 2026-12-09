"""A scripted walk through the plan-first flow in the real app (R1754, G7).

    walk_flow    New project (as the sheet starts one) -> the plan turn ->
                 the plan card -> "Build it" -> Form -> the look check ->
                 Build -> Finish -> "Make it" in the run header
    walk_step_fails   the same, with a Build step whose check never passes:
                 the fixes run out, the work is kept, "Build is not
                 finished" offers Go on, and the run ends well from there

The app is the real one (shell, chat panel, the sandboxed build, the three
stages); only the AI engine is a stand-in: a small program that answers
as the `claude` CLI does and writes plan.json and model.py for a two-part
box. So this walks the app's own code between the turns - the part unit
tests of single functions cannot see - and costs no tokens.

It saves a picture of the window after every step
(walk_<n>_<step>__<theme>_<W>x<H>.png) and walk__<tag>.json: every step
with its time and what was on screen, and "problems": what did not happen
as it should. The surface itself is the window at the end.

    python3 tools/ui_shots/grab_ui.py OUT --only surfaces:walk --sizes 1440x900 --themes light

Nothing is written into the person's profile: grab_ui runs the app with
HOME in OUT.
"""
import json
import os
import stat
import sys
import time

REQUEST = "a small box with a lid for my desk"

FAKE = r'''#!/usr/bin/env python3
"""A stand-in for the claude CLI (tools/ui_shots/surfaces/walk.py)."""
import json, os, sys, time
a = sys.argv[1:]
if a[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "stand-in"})); sys.exit(0)
if a[:1] == ["auth"]:
    print("Usage: claude auth [login|status]"); sys.exit(0)
if "--help" in a:
    print("""Usage: claude [options]
  -p, --print  --output-format <f>  --verbose  --include-partial-messages
  --permission-mode <m>  --strict-mcp-config  --tools <t>  --setting-sources <s>
  --resume <id>  --model <m>  --effort <e>  --append-system-prompt <p>
  --system-prompt <p>  --allowedTools <t>  --disallowedTools <t>
  --max-budget-usd <n>  --add-dir <d>  --disable-slash-commands""")
    sys.exit(0)
if "--version" in a or "-v" in a:
    print("2.1.340 (Claude Code)"); sys.exit(0)
try:
    said = sys.stdin.read()
except Exception:
    said = ""
text = said + "\n" + "\n".join(a)
log = os.environ.get("WALK_FAKE_LOG")
sid = "walk-%d" % os.getpid()
if "--resume" in a:
    sid = a[a.index("--resume") + 1]


def out(o):
    print(json.dumps(o), flush=True)


def write(name, body):
    with open(name, "w", encoding="utf-8") as fh:
        fh.write(body)


MODEL = """import FreeCAD as App
import Part
W, D, H, LID = %(w)s, 50.0, %(h)s, 8.0
base = Part.makeBox(W, D, H)
lid = Part.makeBox(W, D, LID, App.Vector(0, 0, H + 0.2))
%(extra)s
for name, shape in (("Base", base), ("Lid", lid)):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
"""
out({"type": "system", "subtype": "init", "session_id": sid, "tools": []})
time.sleep(1.5)
if @PLAN_TAIL@ in text:
    kind, reply = "plan", "The plan is written: a box and its lid."
    write("plan.json", @PLAN@)
elif "STAGE 3 of 3" in text:
    kind, reply = "finish", "Finished: the lid has its grip."
    write("model.py", MODEL % {"w": "72.0", "h": "22.0", "extra":
          "lid = lid.fuse(Part.makeBox(20, 6, 3, App.Vector(26, 22, H + 0.2 + LID)))"})
elif "STAGE 2 of 3" in text and "Go on with this step where the work stopped" not in text \
        and os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "fail_build")):
    # the walk of a step that does not pass: the lid is drawn into the base
    kind, reply = "build_bad", "Built, I think."
    write("model.py", MODEL % {"w": "72.0", "h": "22.0", "extra":
          "lid = Part.makeBox(W, D, LID, App.Vector(0, 0, H - 5.0))"})
elif "Go on with this step where the work stopped" in text:
    kind, reply = "resume", "Taken up again: the lid sits on the base now."
    write("model.py", MODEL % {"w": "72.0", "h": "22.0", "extra": ""})
elif "STAGE 2 of 3" in text:
    kind, reply = "build", "Built: the box is 72 mm wide now."
    write("model.py", MODEL % {"w": "72.0", "h": "22.0", "extra": ""})
elif "THE DIRECTION THEY PICKED" in text:
    kind, reply = "form", "The shape: a low box with a flat lid."
    write("intent.json", "{}")
    write("model.py", MODEL % {"w": "70.0", "h": "20.0", "extra": ""})
else:
    # something else the app asks its engine (the assembly video's
    # director, a title): answered, nothing written
    kind, reply = "other", "{}"
if log:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": kind, "cwd": os.getcwd(), "argv": a[:40],
                             "said": said[:300]}) + "\n")
out({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}})
out({"type": "result", "subtype": "success", "is_error": False, "result": reply,
     "session_id": sid, "total_cost_usd": 0.0, "duration_ms": 400, "num_turns": 1})
'''

PLAN = {
    "name": "Desk box", "mode": "cad", "size_mm": [72, 50, 31],
    "summary": "A small box with a lift-off lid.",
    "modules": [], "behaviours": [],
    "parts": [{"id": "base", "name": "Base", "kind": "printed"},
              {"id": "lid", "name": "Lid", "kind": "printed"}],
    "joints": [{"a": "lid", "b": "base", "type": "slot", "note": "the lid sits in a rim"}],
    "assembly": ["base", "lid"],
    "questions": [{"id": "what", "ask": "What goes in it?", "default": "Small things",
                   "options": ["Pens", "Small things", "Cables"]}],
    "directions": [
        {"id": "a", "name": "Low and wide", "idea": "A flat tray with a lid.",
         "silhouette": "A low slab.", "proportions": "72 : 50 : 31"},
        {"id": "b", "name": "Tall tin", "idea": "An upright tin.",
         "silhouette": "A tall box.", "proportions": "50 : 50 : 70"},
        {"id": "c", "name": "Round pot", "idea": "A round pot with a cap.",
         "silhouette": "A drum.", "proportions": "60 : 60 : 40"}],
}


def _kit():
    here = os.path.dirname(os.path.abspath(__file__))
    kit = os.path.normpath(os.path.join(here, "..", "..", "..", "addon", "AcadAgent",
                                        "acadagent", "agent_kit"))
    if kit not in sys.path:
        sys.path.append(kit)


def write_fake(folder):
    """The stand-in engine as an executable in `folder`; returns its path."""
    _kit()
    import p2p_flow
    body = FAKE.replace("@PLAN_TAIL@", repr(p2p_flow.PLAN_TAIL)).replace(
        "@PLAN@", repr(json.dumps(PLAN, indent=1)))
    path = os.path.join(folder, "claude")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def build_walk(ctx):
    return _walk(ctx, "walk", fail_build=False)


def build_walk_step_fails(ctx):
    return _walk(ctx, "walkfail", fail_build=True)


def _walk(ctx, stem, fail_build):
    from acadagent import build, claude_cli, settings
    out_dir = os.environ.get("ATECH_GUI_OUT") or os.getcwd()
    tag = os.environ.get("GRAB_UI_TAG") or "walk"
    steps, problems = [], []
    pan = ctx.panel
    t0 = time.time()

    def shot(name):
        path = os.path.join(out_dir, "%s_%d_%s__%s.png" % (stem, len(steps) + 1, name, tag))
        try:
            ctx.mw.grab().save(path, "PNG")
        except Exception as exc:                        # noqa: BLE001
            problems.append("no picture of %s: %r" % (name, exc))
        return os.path.basename(path)

    def header():
        h = getattr(pan, "run_header", None)
        if h is None or h.isHidden():
            return None
        return {"steps": [(lab.text(), lab.property("runState")) for lab in h.steps],
                "time": h.time.text(), "pause": not h.pause.isHidden(),
                "make_it": not h.next_row.isHidden(),
                "go_on": not h.stop_row.isHidden(),
                "note": h.note.text() if not h.note.isHidden() else ""}

    def step(name, **facts):
        rec = {"step": name, "t": round(time.time() - t0, 1), "picture": shot(name),
               "header": header(), "busy": bool(pan._busy)}
        rec.update(facts)
        steps.append(rec)
        return rec

    def wait(what, test, seconds):
        end = time.time() + seconds
        while time.time() < end:
            ctx.pump(250)
            try:
                if test():
                    return True
            except Exception as exc:                    # noqa: BLE001
                problems.append("%s: %r" % (what, exc))
                return False
        problems.append("%s did not happen within %d s" % (what, seconds))
        return False

    def finish(widget=None):
        rec = {"steps": steps, "problems": problems,
               "seconds": round(time.time() - t0, 1)}
        try:
            with open(os.path.join(out_dir, "%s__%s.json" % (stem, tag)), "w") as fh:
                json.dump(rec, fh, indent=1)
        except OSError:
            pass
        return widget or ctx.mw

    if pan is None:
        problems.append("the app has no chat panel")
        return finish()
    # ---- the stand-in engine, and what a first run would ask
    fake_dir = os.path.join(out_dir, "_walk_bin")
    os.makedirs(fake_dir, exist_ok=True)
    fake = write_fake(fake_dir)
    flag = os.path.join(fake_dir, "fail_build")
    if fail_build:
        open(flag, "w").close()
    elif os.path.exists(flag):
        os.unlink(flag)
    os.environ["WALK_FAKE_LOG"] = os.path.join(out_dir, "%s_engine__%s.jsonl" % (stem, tag))
    try:
        os.unlink(os.environ["WALK_FAKE_LOG"])
    except OSError:
        pass
    cfg = settings.load()
    cfg["claude_path"] = fake
    settings.save(cfg)
    if claude_cli.find_claude() != fake:
        problems.append("the app does not use the stand-in engine: %r"
                        % (claude_cli.find_claude(),))
        return finish()
    pan._privacy_ok = True
    os.environ.pop("ATECH_LADDER", None)
    # the look check is off on an offscreen display unless asked for
    os.environ["ATECH_LOOK_GATE"] = "1"

    # ---- 1. a new project, as the New project sheet starts one
    _kit()
    import p2p_setup
    setup = p2p_setup.default()
    setup.update(prompt=REQUEST, mode=p2p_setup.CAD)
    doc = ctx.shell.start_project(REQUEST, setup)
    if doc is None:
        problems.append("start_project made no project")
        return finish()
    wait("the plan turn started", lambda: pan._busy or bool(pan._plan_cards), 20)
    ctx.pump(300)
    step("plan_turn")
    h = header()
    if not h or h["steps"][0][1] != "now":
        problems.append("while the plan is made the header does not show Plan in work: %r"
                        % (h,))

    # ---- 2. the plan card
    if not wait("the plan card came", lambda: bool(pan._plan_cards) and not pan._busy, 90):
        step("no_plan_card")
        return finish()
    card = pan._plan_cards[-1]
    ctx.pump(400)
    rec = step("plan_card", directions=[d["name"] for d in card.directions],
               questions=[q["ask"] for q in card.questions])
    if len(card.directions) != 3 or len(card.questions) != 1:
        problems.append("the card does not show the plan's question and directions")
    h = rec["header"]
    if not h or not h["note"]:
        problems.append("the header does not say it is the person's turn: %r" % (h,))
    state = pan._cur
    ws = state.ws
    if os.path.exists(os.path.join(ws, "model.py")):
        problems.append("model.py was written before the person said Build it")

    # ---- 3. Build it -> Form
    card.on_build()
    wait("the first build turn started", lambda: pan._busy, 20)
    step("form_turn")
    h = header()
    if not h or h["steps"][1][1] != "now":
        problems.append("after Build it the header does not show Form in work: %r" % (h,))

    def gate():
        w = getattr(state, "run_wait", None)
        return w if w is not None and type(w).__name__ == "LookGateCard" else None

    def level():
        lv = build._levels().read(ws)
        return lv["level"] if lv else None

    wait("Form was built", lambda: not pan._busy and (gate() is not None or level() != 1),
         180)
    g = gate()
    shown = pan._docs.get(getattr(pan, "_shown_key", None))
    ctx.pump(400)
    rec = step("after_form", look_check=g is not None, level=level(),
               objects=sorted(o.Label for o in doc.Objects),
               same_chat=shown is state, waits=bool(pan._run_waits(state)),
               shown_waits=bool(shown is not None and pan._run_waits(shown)))
    if "Base" not in rec["objects"] or "Lid" not in rec["objects"]:
        problems.append("Form's parts are not in the document: %r" % (rec["objects"],))
    if g is not None:
        h = header()
        if h and h["go_on"]:
            problems.append("the header offers Go on while the look check waits")
        g.on_go()                               # "Looks right, go on"
    if fail_build:
        return _walk_fail(ctx, pan, state, doc, ws, flag, step, wait, header, level,
                          problems, steps, finish)
    # ---- 4. Build
    wait("Build started", lambda: pan._busy and level() == 2, 60)
    step("build_turn")
    h = header()
    if not h or h["steps"][2][1] != "now" or not h["pause"]:
        problems.append("in Build the header does not show Build in work with the pause "
                        "switch: %r" % (h,))
    # pause after this step
    if h and h["pause"]:
        pan.run_header.pause.setChecked(True)
    wait("Build was built", lambda: not pan._busy, 180)
    ctx.pump(600)
    rec = step("paused_after_build", level=level())
    paused = getattr(state, "run_wait", None)
    if paused is None or rec["level"] != 2:
        problems.append("Pause after this step did not hold the run after Build "
                        "(level %r)" % (rec["level"],))
    else:
        h = header()
        if h and h["go_on"]:
            problems.append("the header offers Go on beside the pause notice")
        # the person closes the notice: the header is then the way on
        try:
            paused.hide()
        except Exception as exc:                        # noqa: BLE001
            problems.append("the pause notice could not be closed: %r" % (exc,))
        pan._refresh_run()
        ctx.pump(300)
        rec = step("stopped_after_build")
        h = rec["header"]
        if not h or not h["go_on"]:
            problems.append("with the pause notice closed the header does not offer "
                            "Go on: %r" % (h,))
        elif "is built" not in pan.run_header.stopped.text():
            problems.append("the header does not say Build is built: %r"
                            % (pan.run_header.stopped.text(),))
        pan.run_header.resume.click()           # Go on
    # ---- 5. Finish
    wait("Finish started", lambda: pan._busy and level() == 3, 60)
    step("finish_turn")
    wait("Finish was built", lambda: not pan._busy and level() is None, 180)
    ctx.pump(800)
    pan._refresh_run()
    ctx.pump(300)
    rec = step("done", level=level(), objects=sorted(o.Label for o in doc.Objects))
    h = rec["header"]
    if not h or not all(s == "done" for _t, s in h["steps"]):
        problems.append("at the end the header does not show every step done: %r" % (h,))
    elif not h["make_it"]:
        problems.append("at the end the header does not offer Make it: %r" % (h,))
    # the engine was asked what the app meant to ask
    try:
        with open(os.environ["WALK_FAKE_LOG"], encoding="utf-8") as fh:
            kinds = [json.loads(ln)["kind"] for ln in fh if ln.strip()]
    except OSError:
        kinds = []
    steps.append({"step": "engine", "turns": kinds})
    design = [k for k in kinds if k != "other"]
    if design != ["plan", "form", "build", "finish"]:
        problems.append("the engine was asked %r, not plan, form, build, finish" % (kinds,))
    # nothing else is asked of the engine between the steps
    last = len(kinds) - 1 - kinds[::-1].index("finish") if "finish" in kinds else len(kinds)
    if "other" in kinds[:last]:
        problems.append("the engine was asked something else between the steps: %r"
                        % (kinds,))
    return finish()


def _walk_fail(ctx, pan, state, doc, ws, flag, step, wait, header, level, problems,
               steps, finish):
    """A Build step whose check never passes (the stand-in draws the lid
    into the base, and its fix turns change nothing)."""
    def notice():
        w = getattr(state, "run_wait", None)
        return w if w is not None and type(w).__name__ == "Notice" else None

    wait("Build started", lambda: pan._busy and level() == 2, 60)
    if not wait("the fixes ran out and the step stopped",
                lambda: not pan._busy and notice() is not None, 240):
        step("no_stop_notice", level=level())
        return finish()
    ctx.pump(500)
    with open(os.path.join(ws, "model.py"), encoding="utf-8") as fh:
        kept = "H - 5.0" in fh.read()
    rec = step("build_not_finished", level=level(), work_kept=kept)
    if rec["level"] != 2:
        problems.append("the run left its step (level %r)" % (rec["level"],))
    if not kept:
        problems.append("the step's work was rolled back")
    h = rec["header"]
    if h and h["go_on"]:
        problems.append("the header offers Go on beside the notice")
    if h and h["steps"][2][1] != "now":
        problems.append("the header does not show Build as the step the run stands in")
    try:
        os.unlink(flag)                 # from here the stand-in builds well
    except OSError:
        pass
    pan._run_go_on()                    # the notice's Go on
    wait("the step was taken up again", lambda: pan._busy, 30)
    step("build_again")
    wait("Finish was built", lambda: not pan._busy and level() is None, 240)
    ctx.pump(800)
    pan._refresh_run()
    ctx.pump(300)
    rec = step("done", level=level(), objects=sorted(o.Label for o in doc.Objects))
    h = rec["header"]
    if not h or not all(s == "done" for _t, s in h["steps"]) or not h["make_it"]:
        problems.append("at the end the header does not show every step done with "
                        "Make it: %r" % (h,))
    try:
        with open(os.environ["WALK_FAKE_LOG"], encoding="utf-8") as fh:
            kinds = [json.loads(ln)["kind"] for ln in fh if ln.strip()]
    except OSError:
        kinds = []
    steps.append({"step": "engine", "turns": kinds})
    design = [k for k in kinds if k != "other"]
    if design != ["plan", "form", "build_bad", "resume", "finish"]:
        problems.append("the engine was asked %r" % (kinds,))
    return finish()


SURFACES = [
    ("walk_flow", build_walk),
    ("walk_step_fails", build_walk_step_fails),
]
