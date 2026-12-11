"""check - run model.py headless, measure what it built, render check.png.

RUN IT IN THE WORKSPACE, WITH THE BUNDLED freecadcmd (never system python):

    <freecadcmd> check.py

It builds ./model.py in a FRESH, EMPTY document (the same names model.py gets
in Studio: doc, App, FreeCAD), then prints ONE line:

    ATECH_CHECK={"ok": true, "objects": [...], "png": ".../check.png", ...}

  ok            false when model.py raised or added nothing
  error         the traceback; error_lines = [{"line": N, "code": "..."}]
                pointing into model.py (innermost last)
  objects       one entry per END RESULT (objects nothing else consumes):
                label, valid, solids, volume_mm3, bbox_min/max, size (a tight
                optimalBoundingBox - not the loose Shape.BoundBox)
  warnings      things that are legal but usually a mistake (2 solids in one
                object, a body touching nothing else)
  problems      things Studio will send back as a fix: an invalid shape, a
                body with no solid, a stray fragment solid, an overlap
                between bodies not listed in INTENDED_OVERLAPS, a miss
                against intent.json (the same comparison Studio makes), a
                failed Atech port check, and - when there is an Atech board -
                parts or modules below the desk, a module sticking out of
                the case, a board not oriented as intent.json "board" says
  atech         when model.py used the Atech library: the board (placement)
                and every seated module (module, ports, label, seeded=True
                for the user's own) - Studio seats the same ones in the
                document (PRD R92)
  png           check.png: the 3/4 hero view of a passing build (R230;
                the old two-view picture only when numpy/PIL fail). Not
                drawn when the check found problems (S39): the stale
                picture is removed and render_skipped says why.
  review        R230 - drawn on EVERY run that built something, a pass, a
                failed check (FAILED CHECK banner, the problems as notes,
                the parts they name outlined in red) or a model.py that
                raised (PARTIAL BUILD banner, the objects made before the
                error): {"sheet": review.png, "inside": review_inside.png,
                "closeups": {label: review_<label>.png}, "seconds"}. The
                sheet has six views (3/4 hero, front, right, rear 3/4,
                left, top) in the colours Studio shows, one scale for the
                flat views; the cutaway cuts the bodies at the board. One
                "REVIEW <path>" line per picture. See review.py.

intent.json and the user (R151): Studio writes .atech_turn.json when a turn
starts - {"fix": false, "request": <the user's message>} for the user's own
turn, fix=true for Studio's auto-fix turn (atech_geom.start_turn). In the
user's turn the agent may change intent.json (the user's message wins over
it); ./check only fails a model.py that writes intent.json while it runs. In
a fix turn intent.json is frozen as it stood when the fix turn started
("INTENT CHANGED"), except that a value from the user's message is always
accepted. With no .atech_turn.json (an older Studio) the pre-R151 rule
holds: recorded (.intent_first.json, read-only) at the turn's first check,
BEFORE model.py runs, frozen after (S37). A model.py that deletes or
rewrites the record, or the turn file, fails too (they are put back - R135).

intent.json "imported": ["Frame", "Leg_L1"] names parts brought in unchanged
from another design (R830): overlaps, fastening, the desk and what they
cover still count; walls, holes, margins and the other case checks do not
judge them.

intent.json "fitted_after": ["End_Cap_L", "End_Cap_R"] names parts fitted
AFTER the modules (end caps, a lid): the Atech slide-path check ignores
them, so the case can be closed; seated and interference still test them in
their closed position (R137). A name model.py has not built (yet) is a NOTE
and "fitted_after_missing" (S50: the draft names its caps before it builds
them) in the agent's ./check; Studio's own build (ATECH_CHECK_OUT set) still
fails on it, so a turn that never builds the part fails.

intent.json "motion": [{"part": "Lid", "axis": [[x, y, z], [dx, dy, dz]],
"range_deg": [0, 90]}] declares a part that turns (a hinged lid): it is
swept about the axis (right-hand rule, <= 10 deg steps) and the check FAILS
at the first angle it shares more than 0.01 mm3 with another part, naming
it (R202, D77); "motion_problems" carries that verdict for Studio. Each
round channel's wrap angle is printed as a CHANNEL line (S62); a clip or
holder whose channel wraps under 240 deg gets a WARNING (it holds nothing).

The user's objects (ATECH_CHECK_CONTEXT, below) are compared with every
body model.py builds: an overlap with one fails like any other, the user's
object named as such (R128). INTENDED_OVERLAPS never excuses it (R156): a
part that seats on the user's object needs a clearance, not an overlap.

intent.json is compared with the build (atech_geom.intent_problems, the
same comparison Studio makes). An overall size the user's message gives
("80 x 50 x 30 mm") is measured over ALL parts together, however
intent.json splits them per part (R168). A size miss names the axis, where
it runs and the part at each end (S52). Round channels open along their
length (a push-in slot) are reported as channels: counted as the intended
holes they are a NOTE, and intent.json may declare them as "slots" (R170).
A container's mouth (a jar's neck over its wider body) is not a hole
(R183). A target the user's message never states - a hole count when it
names no holes or slots, a size_mm number it never gives, a hole diameter
it never gives when the count is right - is the agent's own: its miss is a
NOTE, never a PROBLEM (S54). The line after an intent miss is Studio's own
(atech_geom.INTENT_RULE == build.INTENT_FIX_RULE, R170): it asks which side
is wrong, never "change model.py until the build meets it".

DESK (R177): when the user's message stands the product on a desk, table,
floor or shelf (or calls it a stand) and nothing hangs or clamps it, a
part reaching below z = 0 by more than a first layer (0.2 mm) is a PROBLEM
naming the part and its z min. With an Atech board the layout check judges
the desk instead.

A hole that goes through more than one wall on its axis (one
`cad.hole(..., through=True)` through a hollow case's front AND back wall)
is a WARNING naming each wall (R181); `through="wall"` stops at the first.

With an Atech board and seated modules, OPEN lines give, per module, the
share of a 13 x 13 grid of rays from its working face that leaves the
product within 200 mm (R152). The working face is the side away from the
board, except for a USB-C module: its socket mouth, measured from the mesh
(R164) - a slot over the module's cover lets no plug in. A light, screen,
button, speaker, sensor or USB-C socket that is 0 % open while the user's
message asks for one is a PROBLEM.

CONTAINER lines (R169): a part named as a container (pot, cup, planter,
mug, bowl...) that no ray into its middle gets half-way into - from above,
nor from any side (a wall planter lying on its side opens to the front) -
is a PROBLEM naming the z range that closes it from above (a WARNING for
an ambiguous name like "box", or when the request says closed).

WALL gives the thinnest wall a sampled, time-capped ray probe measured
(R154): a WARNING below 0.8 mm (2 x a 0.4 mm FDM nozzle), never a failure.
Per part it also gives the side walls' thickness as measured, normal to
the wall (R194: a 14 deg tapered wall offset 1.46 sideways is 1.41 thick),
and a NOTE when that differs from intent.json "wall_mm" - quote it.

Rectangular notches (R191) are declared as "slots": {"count": n, "w_mm":
w} (optional "depth_mm"): measured as two flat walls w apart with air
between and open past the part; a count that does not match is a NOTE
(CANNOT DETERMINE), never a failure. "slots" with "d_mm" stays a round
channel; rectangular notches of that width counted there are a NOTE.

HOLDS (R192): intent.json "holds": {"size_mm": [x, y, z], "enters": "+Z"}
declares a held object (its X, Y, Z as it sits in the part, and the side
it goes in from). Its box is pushed straight in from every side: a seat
it has room in but no side lets it reach is a PROBLEM naming the stop and
the measured mouth; the named side blocked while another is open, or a
way in whose measured mouth is narrower than the object (a snap fit at
best), is a WARNING; a part the probe could not judge is a NOTE (CANNOT
DETERMINE), never a silent pass.

A part named lid / cover / cap filling more than 85 % of its tight box
(and thicker than a plate) is a NOTE: a solid plug, where a lid's lip is
a ring (S58).

With an Atech board, MARGIN lines give each module's (and the board's)
measured outline margin to the part that encloses it, per side (R141):
quote these, never an estimate.

Human-readable OBJECT / MARGIN / OPEN / CONTAINER / WALL / HOLDS / NOTE /
PROBLEM / FLOATING / WARNING lines come first, then the ATECH_CHECK= line, and the LAST line is exactly
`CHECK PASS` or `CHECK FAIL: <reasons>` - or, R1330, `CHECK UNFINISHED: <why>`
(exit 4) when ./check's patience ran out first: the computer was busy, which
is no verdict on model.py (docs/BUSY_COMPUTER.md).

model.py may set  INTENDED_OVERLAPS = ["Label", ("A", "B"), ...]  to declare
bodies that are meant to intersect (a peg in a hole modelled line-on-line):
a single label may overlap anything, a pair only each other.

model.py may set  REVIEW_CLOSEUPS = ["Label", ...]  (at most 4): each part
gets its own close-up, review_<label>.png, with the parts in front of it
cut away (R230). ./check takes no arguments, so this is the way to ask.

Headless there is no 3D view, so obj.ViewObject is None. Direct
`X.ViewObject.attr = value` assignments are RECORDED instead of executed
(objects[i]["view"], so Studio can apply the colours the script chose). Any
other line that touches the GUI and fails is handled by re-running once with
such lines skipped; the result then says headless_patched=true. Every other
error is real. headless_patched=true whenever any GUI line was rewritten
(recorded or skipped); headless_rerun=true only for the re-run.

Environment (all optional; Studio's sandbox uses them):
    ATECH_CHECK_SCRIPT    script to run            (default ./model.py)
    ATECH_CHECK_PNG       render target, '' = none (default: check.png next
                          to the script); review*.png go in its folder, and
                          '' draws none of them (Studio's own build, R230)
    ATECH_CHECK_OUT       directory: write result.json and one <Name>.brep
                          per end result into it
    ATECH_CHECK_TIMEOUT   seconds before the script is stopped (default 60)
    ATECH_CHECK_PATH      extra import dirs (os.pathsep-separated)
    ATECH_CHECK_CONTEXT   JSON list [{"name", "label", "brep"}]: the user's
                          objects, loaded into the fresh document first so
                          model.py sees what it would see in Studio. They are
                          not results; deleting or changing one fails the
                          build (Studio could not carry that over). An item
                          may say "role": "user" (a solid of the user's the
                          build must not run through) or any other role
                          (construction - a boolean's inputs): once any item
                          carries a role, only "user" ones are compared.
                          Untagged, the agent's ./check compares them all,
                          and Studio's build child (ATECH_CHECK_OUT) leaves
                          them to Studio's own user_overlaps (R128). Items
                          {"atech": "board", "placement"} and {"atech":
                          "module", "module", "ports", "label"} re-create the
                          Atech board and the user's seated modules with the
                          library (the board's placement may change).
    ATECH_TURN_T0         R270: epoch second the chat turn started (Studio
                          sets it); the FIRST line is then "TURN CLOCK
                          mm:ss" - plain information (R500: no stage
                          reminders, no instruction to stop: results, not
                          the clock, end a turn)
    ATECH_PROMPT_MODE     "fast" keeps the request-named face rule and the
                          pre-R270 warnings; anything else is quality mode

R270 gates (quality mode): a sealed placed light / ToF / screen / button /
speaker / microphone / USB-C fails, named in the request or not (an
intent.json "covers" entry exempts it), and so does one open below its
floor (screen window < 90 % of the active area, ToF aperture < 10 x 6,
sound < 3 %); a wall confirmed under 0.6 mm; a bore through both walls not
(6 mm or wider) listed nowhere in intent.json "through_holes"; a Screw_* named in fitted_after but
not built; a board no part comes within 0.5 mm of; a screw pilot at or
over the screw's size (R444: cad.screw_boss drills 0.85 d, and a screw's
overlap with the pilot it bites in is the thread - a NOTE, not an OVERLAP).

R440-R443 gates (quality mode, WS4): the ARCHETYPE gates of the user's
request words (atech_geom.ARCHETYPE_GATES - handheld screen region and
grip thickness, robot face window, speaker height and grille, vehicle
length and wheel stance, lamp height and light, clock display, fan guard;
R500: never a PROBLEM - style, not function; R600: never a WARNING
either - one "ARCHETYPE <label>" NOTE line, a design note); housing parts that
meet must be joined - a screw through both, a snap / clip or a pin
(atech_geom.fastening); every CABLED module held within 0.5 mm on two
sides or by a cradle (atech_geom.cable_holders); a sampled overlap on
under 5 % of its points is confirmed by an exact volume (> 0.01 mm3)
before it is reported. NOTE SCORECARD lines count parts, chosen colours,
detail calls, sealed modules, the screen window and the aspect ratio
(BLOCKOUT under 12 parts or 3 colours). The agent's ./check keeps unchanged
pairs' overlap results in .atech_check_cache.json between runs.

Exit code: 0 ok, 1 model.py failed, 3 the checker itself crashed.
"""
import json
import math
import os
import re
import signal
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "ATECH_CHECK="
_GUI_TOKENS = ("ViewObject", "FreeCADGui", "Gui.", "Gui)", "SendMsgToActiveView")


_EMIT_LOCK = threading.Lock()
UNFINISHED_EXIT = 4     # R1330: the computer was too busy to finish in time


# R1705: a report the agent can read. MEASURED on a saved car: ./check
# printed 74.7 KB, one line of it 56 KB; the agent's CLI shows a command's
# output only up to a size, and showed a 2 KB preview without the verdict
# (12 of 41 checks in one saved run ended like that), so the agent read
# the rest with more tool calls or went on without it.
# With $ATECH_CHECK_DIGEST=1 (the agent's ./check sets it; a direct run,
# the tests and Studio's own build do not) every line goes into
# check_report.txt and the result into check_report.json, both in the chat
# folder, and stdout carries a digest: the verdict first and last, every
# problem in full, the warnings, the facts a design decision needs, the
# pictures, and where the rest is.
SHARE_ENV = "ATECH_CHECK_SHARE"
SHARE_KEEP = 3              # builds kept in the shared folder
SHARE_STATE = "state.json"
_SHARE = {"dir": None, "sha": None, "t0": None}


def _share_start(script):
    """R1706: when $ATECH_CHECK_SHARE names a folder (the agent's ./check
    sets it, in the chat folder), this check leaves what it built there -
    one sub-folder per version of model.py, named by the sha1 of its
    bytes: every part as BREP, result.json, and state.json, which says the
    check is running (touched with the heartbeat) and then that it is
    done. Studio's live PREVIEW of the same version shows that instead of
    building the script a second time (sandbox.SharedPreview). The build
    that ends a turn is still Studio's own. Never raises."""
    import hashlib
    import shutil
    root = os.environ.get(SHARE_ENV)
    if not root or os.environ.get("ATECH_CHECK_OUT"):
        return
    try:
        with open(script, "rb") as fh:
            sha = hashlib.sha1(fh.read()).hexdigest()
        if os.path.islink(root) or (os.path.lexists(root) and not os.path.isdir(root)):
            os.unlink(root)
        os.makedirs(root, exist_ok=True)
        mine = os.path.join(root, sha)
        if os.path.islink(mine) or os.path.isfile(mine):
            os.unlink(mine)
        elif os.path.isdir(mine):
            shutil.rmtree(mine, ignore_errors=True)
        os.makedirs(mine)
        old = sorted((n for n in os.listdir(root) if n != sha),
                     key=lambda n: os.lstat(os.path.join(root, n)).st_mtime)
        for name in old[:max(0, len(old) - (SHARE_KEEP - 1))]:
            path = os.path.join(root, name)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.unlink(path)
        _SHARE.update(dir=mine, sha=sha, t0=time.time())
        _share_state(False)
    except Exception:                                   # noqa: BLE001
        _SHARE.update(dir=None, sha=None)


def _share_state(done, ok=None):
    d = _SHARE["dir"]
    if not d:
        return
    rec = {"sha1": _SHARE["sha"], "started": round(_SHARE["t0"] or 0, 2),
           "beat": round(time.time(), 2), "done": bool(done)}
    if ok is not None:
        rec["ok"] = bool(ok)
    try:
        tmp = os.path.join(d, SHARE_STATE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        os.replace(tmp, os.path.join(d, SHARE_STATE))
    except OSError:
        pass


def _share_dir():
    return _SHARE["dir"]


def _share_finish(payload, line):
    """The result of this check for Studio's preview: result.json, then
    state.json "done". An unfinished check leaves nothing to show."""
    d = _SHARE["dir"]
    if not d:
        return
    try:
        if payload.get("unfinished") is None:
            tmp = os.path.join(d, "result.json.tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(line)
            os.replace(tmp, os.path.join(d, "result.json"))
            _share_state(True, ok=payload.get("ok"))
        else:
            _share_state(True, ok=False)
    except OSError:
        pass


DIGEST_ENV = "ATECH_CHECK_DIGEST"
REPORT_TXT = "check_report.txt"
REPORT_JSON = "check_report.json"
DIGEST_MAX = 7000           # characters on stdout, at most
DIGEST_PROBLEM = 900        # one problem's text, at most
DIGEST_WARNING = 400
DIGEST_NOTE = 240
DIGEST_WARNINGS = 8
DIGEST_NOTES = 6
#: Lines that go to the digest whole, in the order they were said.
DIGEST_FACTS = ("TURN CLOCK", "ATECH module", "WIRING", "ELECTRICAL", "BRIEF",
                "TIME ", "FLOATING")
_LINES = []


def _digest_on():
    return os.environ.get(DIGEST_ENV) == "1"


def _cut(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def _kind(line):
    head = line.split(" ", 1)[0]
    return head if head.isupper() else "other"


#: R1768: how much of what model.py itself printed the digest shows
PRINTED_OWN = 10            # lines of the script's own print() calls
PRINTED_HW = 6              # "hw: ..." lines (what the hardware calls measured)
PRINTED_CUT = 170
_KIT_LINE = re.compile(r"^[a-z_]+(?:\.[a-z_]+)?: ")


def printed_lines(stdout):
    """R1768: what model.py printed, for the digest: the last lines of its
    own print() calls, and the last "hw: ..." lines (what the hardware
    calls measured). The kit's other lines ("soften: 2/2 edges rounded")
    are left to the report.

    MEASURED in three runs of a car: the digest showed none of model.py's
    output, so the builder's own print() of a bounding box never reached
    it - it took to writing diag.txt and reading that - and the "hw:"
    lines with each ribbon's length were out of sight."""
    rows = [ln.rstrip() for ln in str(stdout or "").splitlines() if ln.strip()]
    hw = [ln for ln in rows if ln.startswith("hw: ")]
    own = [ln for ln in rows if not _KIT_LINE.match(ln)]
    out = []
    if own:
        more = len(own) - PRINTED_OWN
        out.append("PRINTED by model.py%s:" % (
            " (its last %d lines; %d before them)" % (PRINTED_OWN, more) if more > 0 else ""))
        out += [_cut(ln, PRINTED_CUT) for ln in own[-PRINTED_OWN:]]
    if hw:
        out += [_cut(ln, PRINTED_CUT) for ln in hw[-PRINTED_HW:]]
    return out


def digest_text(payload, lines, reasons, max_chars=DIGEST_MAX):
    """R1705: the digest of one check: a list of lines. Pure: `payload` is
    the result dict, `lines` every report line, `reasons` what fails."""
    unfinished = payload.get("unfinished")
    problems = [str(p) for p in payload.get("problems") or []]
    errors = [ln for ln in lines if ln.startswith("ERROR")]
    warnings = [ln[len("WARNING "):] for ln in lines if ln.startswith("WARNING ")]
    notes = [ln[len("NOTE "):] for ln in lines if ln.startswith("NOTE ")]
    pictures = [ln for ln in lines if ln.startswith(("PNG ", "REVIEW "))]
    if unfinished:
        head = "CHECK UNFINISHED"
    elif reasons:
        n = len(reasons)
        head = "CHECK FAIL - %d thing%s to fix" % (n, "" if n == 1 else "s")
    else:
        head = "CHECK PASS"
    bits = []
    if payload.get("seconds"):
        bits.append("%.0f s" % payload["seconds"])
    if warnings:
        bits.append("%d warning%s" % (len(warnings), "" if len(warnings) == 1 else "s"))
    out = [head + (" (%s)" % ", ".join(bits) if bits else "")]
    out += errors
    if not payload.get("ok") and not errors and payload.get("error"):
        last = [ln for ln in str(payload["error"]).strip().splitlines() if ln.strip()]
        if last:
            out.append("ERROR " + _cut(last[-1], DIGEST_PROBLEM))
    for i, p in enumerate(problems, 1):
        out.append("PROBLEM %d: %s" % (i, _cut(p, DIGEST_PROBLEM)))
    out += printed_lines(payload.get("stdout"))

    def block(n_warn, n_note):
        rows = []
        for w in warnings[:n_warn]:
            rows.append("WARNING " + _cut(w, DIGEST_WARNING))
        if len(warnings) > n_warn:
            rows.append("WARNING (+%d more in %s)" % (len(warnings) - n_warn, REPORT_TXT))
        size = payload.get("whole_size")
        if size and payload.get("objects") is not None:
            rows.append("SIZE %s mm overall, %d part%s" % (
                " x ".join("%g" % round(v, 1) for v in size),
                len(payload["objects"]), "" if len(payload["objects"]) == 1 else "s"))
        first_print = True
        for ln in lines:
            if ln.startswith(DIGEST_FACTS):
                rows.append(_cut(ln, 300))
            elif ln.startswith("PRINT ") and first_print:
                rows.append(_cut(ln, 300))
                first_print = False
        for nt in notes[:n_note]:
            rows.append("NOTE " + _cut(nt, DIGEST_NOTE))
        if len(notes) > n_note:
            rows.append("NOTE (+%d more in %s)" % (len(notes) - n_note, REPORT_TXT))
        for ln in pictures[:6]:
            rows.append(_cut(ln, 170))
        return rows
    counts = {}
    for ln in lines:
        k = _kind(ln)
        counts[k] = counts.get(k, 0) + 1
    listed = ", ".join("%d %s" % (counts[k], k) for k in sorted(counts)
                       if k not in ("other", "PROBLEM", "ERROR"))
    where = ("REPORT %s holds every line of this check%s. Read or Grep it "
             "when you need a number (MARGIN, OPEN, WALL, FIT, PRINT, JOINT); "
             "%s is the same as data." % (
                 REPORT_TXT, " (%s)" % listed if listed else "", REPORT_JSON))
    if unfinished:
        last = "CHECK UNFINISHED: %s" % unfinished
    elif reasons:
        last = "CHECK FAIL: %s" % _cut(reasons[0], 200)
        if len(reasons) > 1:
            last += " (+%d more, listed above)" % (len(reasons) - 1)
    else:
        last = "CHECK PASS"
    for n_warn, n_note in ((DIGEST_WARNINGS, DIGEST_NOTES), (DIGEST_WARNINGS, 2),
                           (4, 0), (2, 0), (0, 0)):
        body = out + block(n_warn, n_note) + [where, last]
        if sum(len(x) + 1 for x in body) <= max_chars:
            return body
    # still too long: the problems themselves are cut shorter
    body = [out[0]] + [_cut(x, 320) for x in out[1:]] + [where, last]
    while sum(len(x) + 1 for x in body) > max_chars and len(body) > 4:
        body.pop(-3)
    return body


def _write_report(ws, name, text):
    """Write a report file in the chat folder. Never through a link (the
    script that was just built could have left one)."""
    try:
        path = os.path.join(ws, name)
        tmp = path + ".tmp"
        for p_ in (path, tmp):
            if os.path.islink(p_):
                os.unlink(p_)
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def _emit_digest(payload, line, reasons, stream):
    script = payload.get("script") or os.environ.get("ATECH_CHECK_SCRIPT") or ""
    ws = os.path.dirname(script) if script else os.getcwd()
    lines = list(_LINES)
    if payload.get("unfinished"):
        verdict = "CHECK UNFINISHED: %s" % payload["unfinished"]
    else:
        verdict = ("CHECK FAIL: %s" % "; ".join(reasons)) if reasons else "CHECK PASS"
    wrote = _write_report(ws, REPORT_TXT, "\n".join(lines + [verdict]) + "\n")
    wrote = _write_report(ws, REPORT_JSON, line + "\n") and wrote
    body = digest_text(payload, lines, reasons)
    if not wrote:
        body.insert(-1, "REPORT could not be written to the chat folder; this "
                        "digest is all there is.")
    stream.write("\n".join(body) + "\n")


def _emit(payload, code):
    """Print the one result line and leave. freecadcmd exits 0 even when a
    script raised, and sys.exit() loses stdout under FreeCAD, hence os._exit.
    R1330: the watchdog and the patience timer emit from their own threads;
    the first to get here speaks, the other waits for the exit.
    payload["unfinished"] (a sentence) makes the last line CHECK UNFINISHED:
    not a verdict on model.py - the check ran out of the agent's patience."""
    _EMIT_LOCK.acquire()
    if payload.get("unfinished") is None:
        _STAGE["stage"] = "done"
    if code and payload.get("error"):
        _drop_results(payload.get("script"))           # R1510/R1500
    try:
        if _BEAT[0] is not None:
            _BEAT[0].write()                            # the last beat
    except Exception:                                   # noqa: BLE001
        pass
    out = os.environ.get("ATECH_CHECK_OUT")
    if _SHARE["sha"]:
        payload["script_sha1"] = _SHARE["sha"]          # R1706
    line = json.dumps(payload, default=str)
    _share_finish(payload, line)
    if out:
        try:
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:
            pass
    # __stdout__: the watchdog thread emits while model.py's print() is still
    # redirected into a buffer, where the line would be lost.
    stream = sys.__stdout__ or sys.stdout
    reasons = _fail_reasons(payload)
    if _digest_on():
        try:
            _emit_digest(payload, line, reasons, stream)        # R1705
        except Exception as exc:                        # noqa: BLE001
            stream.write("CHECK REPORT failed to write (%s)\n" % exc)
            stream.write(("CHECK FAIL: %s\n" % "; ".join(reasons))
                         if reasons else "CHECK PASS\n")
        stream.flush()
        sys.stderr.flush()
        os._exit(code)
    stream.write("\n" + MARK + line + "\n")
    if payload.get("unfinished"):
        stream.write("CHECK UNFINISHED: %s" % payload["unfinished"])
    else:
        stream.write(("CHECK FAIL: %s" % "; ".join(reasons)) if reasons else "CHECK PASS")
    stream.write("\n")
    stream.flush()
    sys.stderr.flush()
    os._exit(code)


def _fail_reasons(payload):
    if payload.get("checker_crash"):
        return ["the checker itself crashed"]
    out = []
    if not payload.get("ok"):
        el = payload.get("error_lines") or []
        where = (" (model.py line %d)" % el[-1]["line"]) if el else ""
        first = (payload.get("error") or "model.py failed").strip().splitlines()
        out.append((first[-1] if first else "model.py failed")[:300] + where)
    out.extend(payload.get("problems") or [])
    return out


def _source_context(code, line, around=2):
    """The failing line of model.py with `around` lines either side."""
    lines = code.splitlines()
    lo, hi = max(1, line - around), min(len(lines), line + around)
    return "\n".join("%s%4d | %s" % (">" if n == line else " ", n, lines[n - 1])
                     for n in range(lo, hi + 1))


# ------------------------------------------------------- busy computer
# R1330 (docs/BUSY_COMPUTER.md): where the check is, written for whoever
# waits for it, and the agent's patience. ./check passes
#   ATECH_CHECK_BEAT      a file: one JSON line, rewritten every BEAT_EVERY_S
#                         (Studio's Job.poll reads it), and <file>.txt, one
#                         sentence (the ./check wrapper prints it when the
#                         check never answered);
#   ATECH_CHECK_ASKED     when ./check was asked (epoch s), and
#   ATECH_CHECK_PATIENCE  how long the agent can wait from then (s): when it
#                         runs out, the check ends with CHECK UNFINISHED and
#                         UNFINISHED_EXIT - never a verdict on model.py.
BEAT_EVERY_S = 2.0
_STAGE = {"stage": "starting", "model_done": False, "model_own0": None,
          "model_own_s": None, "model_limit_s": None}


_STAGE_T = [None]           # (stage, wall time it began)
_STAGE_S = {}               # stage -> wall seconds


def _at(stage):
    """R1330: the stage the check is in (for the heartbeat and UNFINISHED).
    ATECH_R1330_SLOW_STAGE=<stage> (tests only; ./check's env -i never
    passes it) makes that stage take a minute, as a starved computer would."""
    now = time.time()
    if _STAGE_T[0] is not None:
        # R1704: wall seconds per stage, for the report (stage_seconds)
        prev, t0 = _STAGE_T[0]
        _STAGE_S[prev] = round(_STAGE_S.get(prev, 0.0) + now - t0, 2)
    _STAGE_T[0] = (stage, now)
    _STAGE["stage"] = stage
    if os.environ.get("ATECH_R1330_SLOW_STAGE") == stage:
        for _i in range(600):
            time.sleep(0.1)


def _model_own():
    """Seconds of own time model.py has had (so far, or in all)."""
    if _STAGE["model_own_s"] is not None:
        return _STAGE["model_own_s"]
    if _STAGE["model_own0"] is None:
        return 0.0
    import atech_clock
    return atech_clock.now() - _STAGE["model_own0"]


def _beat_text(waited=None):
    """One sentence: where the check is, for a person or the agent."""
    st = _STAGE
    if st["stage"] == "done":
        return "the check has finished"
    if not st["model_done"]:
        if st["model_own0"] is None:
            where = "it had not started model.py yet"
        else:
            where = ("model.py was still running: %d s of its own time so far "
                     "(its limit is %g s)" % (_model_own(), st["model_limit_s"] or 0))
    else:
        where = ("model.py had built in %d s of its own time; the check was at "
                 "\"%s\"" % (_model_own(), st["stage"]))
    if waited is not None:
        where = "after %d s, %s" % (waited, where)
    return where


def unfinished_text(waited):
    """R1330: the CHECK UNFINISHED sentence - the computer was too busy for
    the check to finish while the agent could wait. Never "too heavy"."""
    return ("the computer is busy - %s. This is not a fault in model.py: "
            "run ./check again (nothing needs to change)." % _beat_text(waited))


def _patience():
    """(asked epoch s, patience s) from ./check, or None (Studio: no limit)."""
    try:
        p = float(os.environ.get("ATECH_CHECK_PATIENCE") or 0)
        asked = float(os.environ.get("ATECH_CHECK_ASKED") or 0)
    except ValueError:
        return None
    if p <= 0:
        return None
    now = time.time()
    if not now - p <= asked <= now:
        asked = now                                     # absent or nonsense
    return asked, p


def _unfinished_payload(res, waited):
    """A safe copy for the patience thread (the main thread is still
    filling `res`): the few keys a reader needs."""
    out = {"ok": False, "error": None, "error_lines": [], "problems": [],
           "warnings": [], "objects": [], "timed_out": False}
    for k in ("script", "run_seconds", "headless_patched"):
        try:
            if k in res:
                out[k] = res[k]
        except Exception:                               # noqa: BLE001
            pass
    out.update(unfinished=unfinished_text(waited), stage=_STAGE["stage"],
               model_done=_STAGE["model_done"],
               run_own_seconds=round(_model_own(), 2), waited_seconds=int(waited))
    return out


class _Beat(object):
    """R1330: the heartbeat thread - writes where the check is every
    BEAT_EVERY_S, and ends the check as UNFINISHED when the agent's
    patience runs out. A long OCCT call that holds the GIL delays both;
    the ./check wrapper's hard stop covers that (it prints the last beat)."""

    def __init__(self, res, path=None, patience=None):
        self.res, self.path, self.patience = res, path, patience
        self.t0 = time.time()
        t = threading.Thread(target=self._loop, name="atech-beat")
        t.daemon = True
        t.start()

    def write(self):
        if not self.path:
            if _STAGE["stage"] != "done":
                _share_state(False)                     # R1706
            return
        import atech_clock
        waited = time.time() - (self.patience[0] if self.patience else self.t0)
        rec = {"t": round(time.time(), 2), "stage": _STAGE["stage"],
               "model_done": _STAGE["model_done"],
               "model_own_s": round(_model_own(), 2),
               "model_limit_s": _STAGE["model_limit_s"],
               "own_s": round(atech_clock.now(), 2), "pid": os.getpid()}
        if _STAGE["stage"] != "done":
            _share_state(False)                         # R1706: still running
        for path, text in ((self.path, json.dumps(rec)),
                           (self.path + ".txt", _beat_text(waited))):
            try:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
                os.replace(tmp, path)
            except OSError:
                pass

    def _loop(self):
        while True:
            try:
                self.write()
                if self.patience:
                    waited = time.time() - self.patience[0]
                    if waited >= self.patience[1]:
                        _emit(_unfinished_payload(self.res, waited), UNFINISHED_EXIT)
            except Exception:                           # noqa: BLE001
                pass
            time.sleep(BEAT_EVERY_S)


_BEAT = [None]


def _start_beat(res):
    path = os.environ.get("ATECH_CHECK_BEAT") or None
    patience = _patience()
    if path or patience or _share_dir():
        _BEAT[0] = _Beat(res, path, patience)
    return _BEAT[0]


# ------------------------------------------------------------------ timeout
class ScriptTimeout(BaseException):
    """BaseException, not Exception: a model.py that wraps its loop in
    `try: ... except Exception: pass` must not be able to swallow the stop."""


_WATCHDOG = [None]
_CPU_SOFT = [None]      # the soft RLIMIT_CPU before _arm_timeout lowered it


CPU_CORES_MIN = 8        # R250: OCCT's thread pool, at least this many cores
CPU_SLACK_S = 60         # ... plus this, for the import and the re-run


def cpu_limit(seconds):
    """R250: the CPU-seconds model.py may burn in a `seconds` wall-clock
    budget - every core OCCT can use, for the whole budget, plus slack."""
    return float(seconds) * max(CPU_CORES_MIN, os.cpu_count() or 1) + CPU_SLACK_S


OWN_TIME_NOTE = ("of its own time (the time it waited while other programs "
                 "had the processor does not count)")


class _Watchdog(object):
    """R1310: layer 2 on own time - a thread that wakes when the budget
    could be spent, reads the own clock, and either bites or sleeps on."""

    def __init__(self, used, limit, bite):
        import threading
        self._stop = threading.Event()
        self._used, self._limit, self._bite = used, limit, bite
        self._t = threading.Thread(target=self._watch, name="atech-watchdog")
        self._t.daemon = True
        self._t.start()

    def _watch(self):
        while not self._stop.wait(max(0.5, self._limit - self._used())):
            if self._used() >= self._limit:
                self._bite()
                return

    def cancel(self):
        self._stop.set()


def _arm_timeout(seconds, res=None):
    """Three layers, each catching what the one before cannot:
      1. SIGALRM raises ScriptTimeout in model.py (gives a line number);
      2. a watchdog thread emits a timed-out result and exits `seconds + 10`
         later, for a script that swallows even that (e.g.
         `except BaseException`) or blocks in a sleep - no CPU is used there,
         so the CPU limit would never fire;
      3. RLIMIT_CPU kills the process inside a long OCCT call, where neither
         a signal handler nor another Python thread gets to run.
    The CPU limit counts from the CPU already used, so a second run (the
    headless re-run) gets the full budget again.
    R250: the limit is CPU-seconds summed over every thread, and OCCT runs
    its booleans and fillets on ~8 cores: `seconds + 15` killed a detailed
    car (27.7 s wall, ~200 CPU-s) with NO output, well inside its wall-clock
    budget. Layer 3 only has to stop a runaway that spins every core, so it
    is cpu_limit().
    R1310: layers 1-2 count OWN time (atech_clock: the time model.py had the
    processor), not the wall clock. When the alarm rings and the computer
    was busy, the budget is not spent: the alarm is set again for what is
    left. A busy computer makes model.py slower, never too heavy
    (docs/BUSY_COMPUTER.md)."""
    import atech_clock
    start = atech_clock.now()

    def own_used():
        return atech_clock.now() - start

    def on_alarm(signum, frame):
        left = seconds - own_used()
        if left > 0.5:
            try:
                signal.setitimer(signal.ITIMER_REAL, left)
                return
            except (ValueError, OSError):
                pass
        raise ScriptTimeout("model.py ran longer than %g s %s and was stopped"
                            % (seconds, OWN_TIME_NOTE))
    try:
        signal.signal(signal.SIGALRM, on_alarm)
        signal.setitimer(signal.ITIMER_REAL, seconds)
    except (ValueError, AttributeError, OSError):
        pass
    try:
        def bite():
            payload = dict(res or {})
            payload.update(ok=False, timed_out=True, error=(
                "model.py ran longer than %g s %s, ignored the stop and was "
                "killed (an endless loop that catches every exception?)"
                % (seconds, OWN_TIME_NOTE)))
            _emit(payload, 1)
        _WATCHDOG[0] = _Watchdog(own_used, seconds + 10.0, bite)
    except Exception:                                   # noqa: BLE001
        pass
    try:
        import resource
        ru = resource.getrusage(resource.RUSAGE_SELF)
        used = ru.ru_utime + ru.ru_stime
        soft, hard = resource.getrlimit(resource.RLIMIT_CPU)
        want = int(used + cpu_limit(seconds))
        if hard == resource.RLIM_INFINITY or hard > want:
            if _CPU_SOFT[0] is None:
                _CPU_SOFT[0] = soft
            if sys.platform == "darwin":
                _guard_xcpu(want, seconds)
            resource.setrlimit(resource.RLIMIT_CPU, (want, hard))
    except Exception:                                   # noqa: BLE001
        pass


_CPU_WANT = [None]      # R250: the armed CPU limit (darwin's SIGXCPU guard)


def _guard_xcpu(want, seconds):
    """R250: macOS sends SIGXCPU to a process far below its RLIMIT_CPU now
    and then - MEASURED: a 3 s ./check of the Atech case under a 1 140
    CPU-s limit killed with no output, 1 run in 12 under load, and Studio
    builds in test_build_ws the same (exit -24; the "flaky empty output"
    of earlier rounds). On darwin a SIGXCPU is therefore weighed: below
    the armed limit it is ignored and the limit armed again; at or over
    it, model.py is stopped with ScriptTimeout. (A runaway inside one OCCT
    call is then bounded by the wall clock - the watchdog, the wrapper and
    Studio's backstop - not by this layer.)"""
    import resource
    _CPU_WANT[0] = want

    def on_xcpu(signum, frame):
        limit = _CPU_WANT[0]
        if limit is None:
            return                      # disarmed: the checker's own work
        ru = resource.getrusage(resource.RUSAGE_SELF)
        if ru.ru_utime + ru.ru_stime < limit - 1:
            try:                        # spurious: the budget is not spent
                resource.setrlimit(resource.RLIMIT_CPU, (
                    limit, resource.getrlimit(resource.RLIMIT_CPU)[1]))
            except Exception:                           # noqa: BLE001
                pass
            return
        raise ScriptTimeout("model.py used more than %d CPU-seconds (every core "
                            "for its %g s) and was stopped" % (limit, seconds))
    signal.signal(signal.SIGXCPU, on_xcpu)


def _disarm_timeout():
    try:
        signal.setitimer(signal.ITIMER_REAL, 0)
    except (ValueError, AttributeError, OSError):
        pass
    if _WATCHDOG[0] is not None:
        _WATCHDOG[0].cancel()
        _WATCHDOG[0] = None
    # The CPU limit guards model.py only. Left in place it also killed the
    # checker's own work after it (SIGXCPU, exit 152, NO output - MEASURED
    # on an Atech case whose walls block the modules' slide paths); the
    # wrapper's `timeout` and Studio's backstop still bound the whole run.
    _CPU_WANT[0] = None
    if _CPU_SOFT[0] is not None:
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_CPU, (
                _CPU_SOFT[0], resource.getrlimit(resource.RLIMIT_CPU)[1]))
        except Exception:                               # noqa: BLE001
            pass
        _CPU_SOFT[0] = None


# ------------------------------------------------------------------ running
def _error_lines(tb_text, script_path, code):
    lines = code.splitlines()
    out = []
    pat = r'File "%s", line (\d+)' % re.escape(script_path)
    for m in re.finditer(pat, tb_text):
        n = int(m.group(1))
        src = lines[n - 1].strip() if 1 <= n <= len(lines) else ""
        out.append({"line": n, "code": src})
    return out


def _gui_failure(tb_text, script_path, code):
    el = _error_lines(tb_text, script_path, code)
    if el and any(t in el[-1]["code"] for t in _GUI_TOKENS):
        return True
    return "ActiveDocument" in tb_text and "Gui" in tb_text


def _headless_patch(code):
    """Wrap each simple statement that touches the GUI in try/except: pass.
    (Same idea as tests/eval/fc_build.py; written again here on purpose -
    this file ships to the agent's workspace and must stand alone.)"""
    import ast
    tree = ast.parse(code)
    lines = code.splitlines()

    def touches(node):
        seg = "\n".join(lines[node.lineno - 1:getattr(node, "end_lineno", node.lineno)])
        return any(t in seg for t in _GUI_TOKENS)

    simple = (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Import,
              ast.ImportFrom)

    class T(ast.NodeTransformer):
        def generic_visit(self, node):
            super().generic_visit(node)
            for field in ("body", "orelse", "finalbody"):
                seq = getattr(node, field, None)
                if not isinstance(seq, list):
                    continue
                new = []
                for st in seq:
                    if isinstance(st, simple) and touches(st):
                        h = ast.ExceptHandler(type=ast.Name("Exception", ast.Load()),
                                              name=None, body=[ast.Pass()])
                        st = ast.copy_location(
                            ast.Try(body=[st], handlers=[h], orelse=[], finalbody=[]), st)
                    new.append(st)
                setattr(node, field, new)
            return node

    tree = T().visit(tree)
    import atech_geom
    tree = atech_geom._ViewRewrite().visit(tree)
    ast.fix_missing_locations(tree)
    return tree        # compiled directly: line numbers stay the agent's


def _load_context(App, doc, path):
    """Seed the fresh document with the user's objects (Studio's sandbox
    passes them). Returns {Name: fingerprint} of what was loaded."""
    import Part
    with open(path, encoding="utf-8") as fh:
        items = json.load(fh)
    seeded = {}
    atech = [it for it in items if it.get("atech")]
    tagged = any("role" in it for it in items if not it.get("atech"))
    del _USER_SEEDS[:]
    for it in items:
        if it.get("atech"):
            continue
        shape = Part.Shape()
        shape.read(it["brep"])
        o = doc.addObject("Part::Feature", it.get("name") or "Context")
        o.Shape = shape
        if it.get("label"):
            o.Label = it["label"]
        if (it.get("role") == "user") if tagged else not os.environ.get("ATECH_CHECK_OUT"):
            _USER_SEEDS.append(o.Name)
    if atech:
        _seed_atech(App, doc, atech)
    doc.recompute()
    for o in doc.Objects:
        seeded[o.Name] = _seed_fp(o)
    return seeded


_USER_SEEDS = []    # Names of the seeded objects that are the USER's solids (R128)


def _placement(App, values):
    x, y, z, q0, q1, q2, q3 = [float(v) for v in values]
    return App.Placement(App.Vector(x, y, z), App.Rotation(q0, q1, q2, q3))


def placement_list(pl):
    return [round(float(v), 9) for v in tuple(pl.Base) + tuple(pl.Rotation.Q)]


def _seed_atech(App, doc, items):
    """The Atech board and the user's seated modules, re-created with the
    library itself (meshes have no BREP to pass) - PRD R92. A module the
    user already has on a port the port rules refuse is re-created there
    all the same (ap._seeding): it is the user's, and _atech_port_check
    warns about it instead of failing the build."""
    import contextlib
    import atech_ports as ap
    with getattr(ap, "_seeding", contextlib.nullcontext)():
        _seed_atech_items(App, doc, items, ap)


_SEEDED_MODULES = set()   # Labels of the user's modules re-created by _seed_atech


def _seed_atech_items(App, doc, items, ap):
    for it in items:
        if it["atech"] == "board":
            b = ap.board_object(doc)
            if it.get("label"):
                b.Label = it["label"]
            if it.get("placement"):
                b.Placement = _placement(App, it["placement"])
    for it in items:
        if it["atech"] == "module":
            ports = [int(p) for p in it["ports"]]
            arg = ports[0] if len(ports) == 1 else tuple(ports)
            if it.get("joint") == "cable" and it.get("placement") and \
                    hasattr(ap, "place_cabled"):
                # R511: the user's cabled module stands where they put it
                # (its cables came as ordinary context shapes)
                o = ap.place_cabled(doc, str(it["module"]), arg,
                                    _placement(App, it["placement"]),
                                    label=it.get("label") or None)
            else:
                o = ap.seat(doc, str(it["module"]), arg, label=it.get("label") or None)
            o = o[0] if isinstance(o, tuple) else o
            if o is not None:
                _SEEDED_MODULES.add(o.Label)


def _follow_board(doc, seeded):
    """R511: model.py turned or lifted the board while the USER's modules sit
    on it. They follow the board, re-seated on their own ports where it is
    now (as Studio re-seats them when it replays the board, and as the
    Modules page's Re-seat all does) - unless model.py already did that
    (ap.reseat_all). Returns {Name: fingerprint} of the user's modules that
    now sit exactly where the board puts them; the ownership gate accepts
    those. A module model.py moved anywhere else is not in it."""
    try:
        import atech_ports as ap
    except ImportError:
        return {}
    b = ap.board_object(doc, create=False)
    if b is None or b.Name not in seeded or _seed_fp(b) == seeded[b.Name]:
        return {}
    out = {}
    for n, fp0 in seeded.items():
        o = doc.getObject(n)
        if o is None or getattr(o, "AtechRole", None) != "module" or \
                getattr(o, "AtechJoint", None) == "cable":
            continue                # a cabled module stays where it stands
        ports = tuple(getattr(o, "AtechPorts", ()) or ())
        if not (isinstance(fp0, tuple) and len(fp0) == 4
                and fp0[1] == getattr(o, "AtechModule", None) and fp0[2] == ports):
            continue
        try:
            ns = [int(p) for p in ports]
            want = ap.seated_placement(o.AtechModule, ns if len(ns) > 1 else ns[0],
                                       b.Placement)[0]
            if _seed_fp(o) == fp0:
                ap.reseat(doc, o)   # left where the board was: follow it
            elif not o.Placement.isSame(want, 1e-6):
                continue            # moved somewhere else by model.py
        except Exception:                                  # noqa: BLE001
            continue
        out[n] = _seed_fp(o)
    return out


def _seed_fp(o):
    """What 'unchanged' means for a context object: the shape's fingerprint;
    for a Mesh feature (Atech part) its module, ports and placement."""
    import atech_geom
    if getattr(o, "AtechRole", None) or not hasattr(o, "Shape"):
        return ("mesh", getattr(o, "AtechModule", None),
                tuple(getattr(o, "AtechPorts", ()) or ()), tuple(placement_list(o.Placement)))
    return atech_geom.fingerprint(o.Shape)


# R1704: where model.py's time goes. The kit's public functions are timed
# while model.py runs (only the outermost kit call counts: a call the kit
# makes inside another is part of it), and ./check says which calls cost
# the most. MEASURED before this: a saved car's model.py took 66 s and
# nothing said on what.
KIT_TIMED = (("atech_cad", "cad"), ("atech_form", "form"),
             ("atech_detail", "detail"), ("atech_look", "look"),
             ("atech_style", "style"), ("atech_ports", "ap"),
             ("atech_gears", "gears"), ("atech_mesh", "mesh"),
             ("atech_refs", "refs"), ("atech_fea", "fea"),
             ("atech_hw", "hw"))                       # R1745: the hardware calls
_KIT_TIMES = {}             # "cad.box" -> [seconds, calls]
_KIT_DEPTH = [0]
KIT_TIMES_SHOWN = 6
KIT_TIME_MIN_S = 1.0        # a call under this in all is not worth a word


def _timed(fn, label):
    import functools

    @functools.wraps(fn)
    def run(*args, **kw):
        if _KIT_DEPTH[0]:
            return fn(*args, **kw)
        _KIT_DEPTH[0] = 1
        t = time.time()
        try:
            return fn(*args, **kw)
        finally:
            _KIT_DEPTH[0] = 0
            rec = _KIT_TIMES.setdefault(label, [0.0, 0])
            rec[0] += time.time() - t
            rec[1] += 1
    run._atech_timed = True
    return run


def _time_kit(code):
    """Wrap the public functions of the kit modules `code` names. Never
    raises: a module that cannot be imported here fails in model.py with
    its own message."""
    import types
    _KIT_TIMES.clear()
    _KIT_DEPTH[0] = 0
    text = code if isinstance(code, str) else ""
    for modname, short in KIT_TIMED:
        if modname not in text and modname not in sys.modules:
            continue
        try:
            mod = __import__(modname)
            for name, fn in list(vars(mod).items()):
                if name.startswith("_") or not isinstance(fn, types.FunctionType) \
                        or fn.__module__ != mod.__name__ \
                        or getattr(fn, "_atech_timed", False):
                    continue
                setattr(mod, name, _timed(fn, "%s.%s" % (short, name)))
        except Exception:                               # noqa: BLE001
            continue


def kit_times(run_seconds=None):
    """R1704: {"calls": [{"call", "s", "n"}] slowest first, "kit_s",
    "other_s"} for the model.py that just ran."""
    rows = sorted(({"call": k, "s": round(v[0], 2), "n": v[1]}
                   for k, v in _KIT_TIMES.items()), key=lambda r: -r["s"])
    kit = round(sum(r["s"] for r in rows), 2)
    out = {"calls": rows[:12], "kit_s": kit}
    if run_seconds is not None:
        out["other_s"] = round(max(0.0, float(run_seconds) - kit), 2)
    return out


def _kit_time_line(res):
    kt = res.get("kit_times") or {}
    rows = [r for r in kt.get("calls") or [] if r["s"] >= KIT_TIME_MIN_S]
    run = res.get("run_seconds")
    if not rows or not run:
        return None
    return "TIME model.py ran %.0f s; the kit calls that took most of it: %s" % (
        run, ", ".join("%s %.1f s (%d call%s)" % (
            r["call"], r["s"], r["n"], "" if r["n"] == 1 else "s")
            for r in rows[:KIT_TIMES_SHOWN]))


def _run(App, code_or_tree, script_path, timeout, res=None, context=None):
    """Exec in a fresh document. Returns (doc, error or None, stdout, env,
    {Name: fingerprint} of the seeded context objects, recorded view props)."""
    import io
    import contextlib
    import atech_geom
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    doc = App.newDocument("Check")
    App.setActiveDocument(doc.Name)
    seeded = _load_context(App, doc, context) if context else {}
    view = {}
    env = {"FreeCAD": App, "App": App, "doc": doc, "__name__": "__agent__",
           atech_geom.VIEW_FN: atech_geom.view_recorder(view)}
    buf = io.StringIO()
    err = None
    _reset_details()                                    # R400
    _reset_fea()                                        # R1500
    _arm_timeout(timeout, res)
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code_or_tree, script_path, "exec"), env)   # noqa: S102
            doc.recompute()
    except BaseException:                               # noqa: BLE001
        err = traceback.format_exc()
    finally:
        _disarm_timeout()
    return doc, err, buf.getvalue(), env, seeded, view


def _reset_details():
    """R400: forget the cad.detail blocks an earlier run skipped (the same
    process may run model.py twice: the headless re-run)."""
    ac = sys.modules.get("atech_cad")
    if ac is not None and hasattr(ac, "reset_details"):
        ac.reset_details()
    # review fix: and the style helpers' refusals (the style NOTE lines)
    for mod, attr in (("atech_style", "REFUSED"), ("atech_look", "_REFUSED")):
        rows = getattr(sys.modules.get(mod), attr, None)
        if isinstance(rows, list):
            del rows[:]


def _reset_fea():
    """R1500: forget the strength cases an earlier run declared (the
    headless re-run runs model.py twice in this process)."""
    m = sys.modules.get("atech_fea")
    if m is not None and hasattr(m, "reset"):
        m.reset()


def _skipped_warnings(res):
    """R400: a WARNING per detail a cad.detail block skipped - the build
    still passes, the detail is still missing."""
    ac = sys.modules.get("atech_cad")
    rows = ac.skipped_details() if ac is not None and \
        hasattr(ac, "skipped_details") else []
    res["skipped_details"] = [{"name": n, "why": w} for n, w in rows]
    for name, why in rows:
        res["warnings"].append(
            "detail skipped: %r: %s - fix it or drop it; a skipped detail is "
            "a missing one" % (name, why))


def _results(created):
    """END results: created objects no other created object consumes;
    sketches and 2D construction are not parts."""
    names = {o.Name for o in created}
    out = []
    for o in created:
        if any(u.Name in names for u in o.InList):
            continue
        if o.TypeId.startswith("Sketcher::") or o.isDerivedFrom("Part::Part2DObject"):
            continue
        sh = getattr(o, "Shape", None)
        if sh is None or sh.isNull():
            continue
        out.append(o)
    return out


#: R830: intent.json "imported" - Labels of parts brought in unchanged from
#: someone else's design (a downloaded STEP: Sesame's frame and legs). Main
#: fills it from the workspace's intent.json.
_IMPORTED = set()


def _designed(o):
    """R222: one of the agent's own bodies, as the case-shaped checks see
    them (intent sizes and holes, margins, walls, containers, one-wall
    holes): not the board or a module, and not a ribbon cable
    atech_ports.cable() made - a 0.6 mm sheet with 6 pin holes is no wall
    and no hole pattern. Cables still count for overlaps, the desk and
    whatever they cover."""
    return not getattr(o, "AtechRole", None) and \
        not getattr(o, "AtechCableModule", None)


def _judged(o):
    """R830: a designed part whose printability ./check judges (walls,
    holes through walls, containers): not one intent.json lists as
    "imported" - it is printed as its author made it - and not a screw
    (atech_geom.SCREW_RE: bought, never printed; a pan head's cross recess
    is no wall). Everything else (overlaps, fastening, threads, the desk
    and the layout) still counts them."""
    import atech_geom
    label = getattr(o, "Label", None) or ""
    return _designed(o) and label not in _IMPORTED \
        and not re.search(atech_geom.SCREW_RE, label, re.I)


def _read_imported(ws):
    """R830: intent.json "imported" -> _IMPORTED (a list of Labels)."""
    import atech_geom
    _IMPORTED.clear()
    intent, _bad = atech_geom.read_intent(ws)
    got = (intent or {}).get("imported") if isinstance(intent, dict) else None
    if isinstance(got, list):
        _IMPORTED.update(str(x) for x in got if isinstance(x, str))


def _tight(shape):
    """R250: atech_geom's cached tight box - the overlap, floating and face
    checks ask for the same boxes (optimalBoundingBox: 70 ms a body on
    toy_car, 139 calls = 9.7 s when each stage measured its own)."""
    try:
        import atech_geom
        return atech_geom.tight(shape)
    except Exception:                                   # noqa: BLE001
        pass
    try:
        return shape.optimalBoundingBox(True, False)
    except Exception:                                   # noqa: BLE001
        return shape.BoundBox


def _facts(o):
    sh = o.Shape
    f = {"name": o.Name, "label": o.Label}
    try:
        bb = _tight(sh)
        f.update(valid=bool(sh.isValid()), solids=len(sh.Solids),
                 volume_mm3=round(sh.Volume, 2), faces=len(sh.Faces),
                 bbox_min=[round(bb.XMin, 3), round(bb.YMin, 3), round(bb.ZMin, 3)],
                 bbox_max=[round(bb.XMax, 3), round(bb.YMax, 3), round(bb.ZMax, 3)],
                 size=[round(bb.XLength, 3), round(bb.YLength, 3), round(bb.ZLength, 3)])
    except Exception as exc:                            # noqa: BLE001
        f.update(valid=False, error="measure failed: %s" % exc)
    return f


# ------------------------------------------------------------------ render
RENDER_LINEAR = 0.004       # mesh deviation, x the body's diagonal
RENDER_ANGULAR = 0.35       # rad; Shape.tessellate() uses a far finer angle


def _triangles(shape):
    """(points Nx3, faces Mx3) of a shape for the picture. MeshPart with an
    angular deflection: MEASURED S39 on the rpi4_case, 13 940 triangles
    where Shape.tessellate() gave 120 104 - the same picture at a ninth of
    the work. tessellate() is the fallback."""
    import numpy as np
    diag = max(shape.BoundBox.DiagonalLength, 1.0)
    try:
        import MeshPart
        m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=diag * RENDER_LINEAR,
                                   AngularDeflection=RENDER_ANGULAR, Relative=False)
        pts, faces = m.Topology
    except Exception:                                   # noqa: BLE001
        pts, faces = shape.tessellate(diag * RENDER_LINEAR)
    if not pts or not faces:
        return None, None
    return (np.array([[p.x, p.y, p.z] for p in pts], dtype=float),
            np.array([list(f) for f in faces], dtype=int))


def render(shapes, path, meshes=()):
    """Two flat-shaded isometric views of `shapes` (and of `meshes`: the
    seated Atech board and modules, in grey) to a PNG. Returns None or the
    reason nothing was drawn.

    Projected and depth-sorted here, drawn as ONE flat 2D collection per
    view: MEASURED S39 (rpi4_case) 16.8 s with matplotlib's 3D axes, 0.35 s
    this way. Painter's order (triangle centres, far to near) - a view to
    judge shape and placement by, not a measuring instrument."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    import numpy as np

    palette = [(0.35, 0.64, 1.0), (0.88, 0.69, 0.32), (0.37, 0.73, 0.55),
               (0.60, 0.42, 1.0), (0.85, 0.40, 0.40)]
    tris, cols = [], []
    for i, sh in enumerate(shapes):
        P, F = _triangles(sh)
        if P is None:
            continue
        tris.append(P[F])
        cols.append(np.tile(palette[i % len(palette)], (len(F), 1)))
    for mesh in meshes:
        pts, faces = mesh.Topology
        if not pts or not faces:
            continue
        P = np.array([[p.x, p.y, p.z] for p in pts], dtype=float)
        F = np.array([list(f) for f in faces], dtype=int)
        tris.append(P[F])
        cols.append(np.tile((0.62, 0.62, 0.62), (len(F), 1)))
    if not tris:
        return "nothing to render"
    T = np.concatenate(tris)
    C = np.concatenate(cols)
    allP = T.reshape(-1, 3)
    T, C = _subdivide(T, C, np.linalg.norm(allP.max(0) - allP.min(0)) / 30.0)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1
    n = n / ln[:, None]
    mn, mx = allP.min(0), allP.max(0)
    fig = plt.figure(figsize=(10, 5), dpi=90)
    for k, (elev, azim) in enumerate(((28, -60), (28, 120))):
        ax = fig.add_subplot(1, 2, k + 1)
        e, a = math.radians(elev), math.radians(azim)
        view = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a),
                         math.sin(e)])                  # toward the viewer
        right = np.array([-math.sin(a), math.cos(a), 0.0])
        up = np.cross(view, right)
        light = view + np.array([0.3, -0.2, 0.6])
        light = light / np.linalg.norm(light)
        shade = 0.35 + 0.65 * np.abs(n @ light)
        order = np.argsort((T @ view).mean(axis=1))    # far first
        xy = np.stack([T @ right, T @ up], axis=-1)[order]
        fc = np.clip(C * shade[:, None], 0, 1)[order]
        ax.add_collection(PolyCollection(xy, facecolors=fc, edgecolors=fc,
                                         linewidths=0.2))
        ax.autoscale_view()
        ax.set_aspect("equal")
        ax.axis("off")
        _triad(ax, right, up)
        # R230: azim -60 puts the camera at +X/-Y (the front and the +X
        # side), azim 120 at -X/+Y - the old "front-left" was wrong
        ax.set_title("from %s" % ("front-right (+X side)" if k == 0
                                  else "back-left (-X side)"), fontsize=8)
    fig.suptitle("size %.1f x %.1f x %.1f mm (X x Y x Z)"
                 % tuple(mx - mn), fontsize=9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return None


def _subdivide(T, C, limit, rounds=12):
    """Halve triangles across their longest edge until no edge is longer
    than `limit`: the painter's order sorts by triangle centre, which puts
    a large flat face (a case wall is two triangles) behind what it hides.
    Bisection, not 4-way splits: the long thin slivers of a vented wall
    need one cut each, not a quadrupling (MEASURED S39: rpi4_case)."""
    import numpy as np
    for _ in range(rounds):
        e = np.stack([np.linalg.norm(T[:, 1] - T[:, 0], axis=1),
                      np.linalg.norm(T[:, 2] - T[:, 1], axis=1),
                      np.linalg.norm(T[:, 0] - T[:, 2], axis=1)], axis=1)
        big = e.max(axis=1) > limit
        if not big.any() or len(T) > 300000:
            break
        B, k = T[big], e[big].argmax(axis=1)
        # rotate each triangle so its longest edge is v0 -> v1
        idx = np.stack([k, (k + 1) % 3, (k + 2) % 3], axis=1)
        R = np.take_along_axis(B, idx[:, :, None], axis=1)
        m = (R[:, 0] + R[:, 1]) / 2
        T = np.concatenate([T[~big], np.stack([R[:, 0], m, R[:, 2]], axis=1),
                            np.stack([m, R[:, 1], R[:, 2]], axis=1)])
        C = np.concatenate([C[~big], C[big], C[big]])
    return T, C


def _triad(ax, right, up):
    """X/Y/Z arrows in the view's lower-left corner (axes fraction)."""
    ox, oy, L = 0.06, 0.08, 0.07
    for vec, name, col in (((1, 0, 0), "X", "#c33"), ((0, 1, 0), "Y", "#3a3"),
                           ((0, 0, 1), "Z", "#36c")):
        dx = float(sum(v * r for v, r in zip(vec, right)))
        dy = float(sum(v * u for v, u in zip(vec, up)))
        ax.annotate("", xy=(ox + L * dx, oy + L * dy), xytext=(ox, oy),
                    xycoords="axes fraction",
                    arrowprops=dict(arrowstyle="->", color=col, lw=1.2))
        ax.text(ox + 1.35 * L * dx, oy + 1.35 * L * dy, name, color=col,
                fontsize=7, transform=ax.transAxes, ha="center", va="center")


# ------------------------------------------------------------------ review
def _review_clear(png):
    """R230: no review picture of an earlier run survives a run that draws
    none (model.py did not compile, added nothing...)."""
    if not png:
        return
    try:
        import review
        review.clear(os.path.dirname(os.path.abspath(png)))
    except Exception:                                   # noqa: BLE001
        pass


def _closeup_labels(value, res):
    """REVIEW_CLOSEUPS = ["Label", ...] from model.py (read like
    INTENDED_OVERLAPS): labels, at most review.MAX_CLOSEUPS."""
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
        res["warnings"].append("REVIEW_CLOSEUPS must be a list of part labels, "
                               "e.g. ['Bumper', 'light_2']")
        return []
    out = []
    for v in value:
        if v and v not in out:
            out.append(v)
    if len(out) > 4:
        res["warnings"].append("REVIEW_CLOSEUPS: only the first 4 are drawn (%d listed)"
                               % len(out))
    return out[:4]


def _problem_labels(problems, labels):
    """The labels a problem line names (whole words), for the red outline."""
    text = "\n".join(problems or ())
    return {lab for lab in labels if lab and re.search(
        r"(?<![\w])%s(?![\w])" % re.escape(lab), text)}


def _review_items(doc, seeded, view, bad):
    """What the sheet draws: the end results in Studio's colours (the
    recorded ShapeColor / DiffuseColor; a cable its own colour; else
    PALETTE in build._colour's order, one body the default grey), the
    seated Atech board and modules, and the user's own solids."""
    import review
    ends = _results([o for o in doc.Objects if o.Name not in seeded])
    items, free = [], 0
    for o in ends:
        rec = view.get(o.Name) or {}
        col = rec.get("ShapeColor")
        dif = rec.get("DiffuseColor")
        if col is None and isinstance(dif, (list, tuple)) and dif:
            col = dif[0] if isinstance(dif[0], (list, tuple)) else dif
        role = getattr(o, "AtechRole", None)
        kind = "body"
        if getattr(o, "AtechCableModule", None):
            kind = "cable"
            col = col or review.CABLE
        elif role:
            kind = "board" if role == "board" else "module"
            col = col or (review.BOARD if role == "board" else review.MODULE)
        if col is None:
            col = review.PALETTE[free % len(review.PALETTE)] if len(ends) > 1 \
                else review.DEFAULT
            free += 1
        try:
            col = tuple(float(c) for c in col)[:3]
            if len(col) < 3:
                raise ValueError
        except Exception:                               # noqa: BLE001
            col = review.DEFAULT
        items.append({"label": o.Label, "shape": o.Shape, "color": col, "kind": kind,
                      "problem": o.Label in bad})
    for o in doc.Objects:
        role = getattr(o, "AtechRole", None)
        if o.TypeId == "Mesh::Feature" and role:
            items.append({"label": o.Label, "mesh": o.Mesh,
                          "kind": "board" if role == "board" else "module",
                          "color": review.BOARD if role == "board" else review.MODULE,
                          "problem": o.Label in bad})
    for u in _user_items(doc, seeded):
        items.append({"label": u["label"], "shape": u["shape"], "kind": "user",
                      "color": review.USER, "problem": u["label"] in bad})
    return items


#: R1780: what _review drew (review.draw's scene), for _look_pictures.
_REVIEW_SCENE = [None]
LOOKS_OFF_ENV = "ATECH_LOOKS_OFF"


def _step_inputs(res, ws, doc, ends, scene):
    """(bodies, order, dirs) for atech_steps.build from this build: every
    drawn part's triangles and kind, a seated module's slide, a cabled
    module's holder and a cable's module; the plan's order of assembly
    with its own names; and the way in ./check measured for each part
    (res["assembly"]). Without a plan the order is guessed."""
    import atech_steps
    bodies, by_label = {}, {}
    for o in doc.Objects:
        by_label.setdefault(o.Label, o)
    for k, lab in enumerate(scene["labels"]):
        kind = scene["kinds"][k]
        if lab in bodies or kind == "user":
            continue
        b = {"T": scene["T"][scene["obj"] == k], "kind": kind}
        o = by_label.get(lab)
        if o is not None and kind == "module":
            ax = getattr(o, "AtechSlideAxis", None)
            if ax is not None and float(getattr(o, "AtechSlideOut", 0.0) or 0.0) > 0:
                b["slide"] = (float(ax.x), float(ax.y), float(ax.z))
            try:
                b["ports"] = [int(p) for p in (getattr(o, "AtechPorts", None) or [])]
            except Exception:                           # noqa: BLE001
                pass
        elif o is not None and kind == "cable":
            m = doc.getObject(str(getattr(o, "AtechCableModule", "") or ""))
            if m is not None:
                b["cable_of"] = m.Label
        bodies[lab] = b
    order, dirs = [], {}
    layout = None
    try:
        layout = _plan_layout(ws, doc, ends)
    except Exception:                                   # noqa: BLE001
        layout = None
    board = next((x for x, b in bodies.items() if b["kind"] == "board"), None)
    for r in res.get("assembly") or []:
        lab = board if r.get("label") == "the board" else r.get("label")
        if lab in bodies and r.get("dir"):
            dirs[lab] = r["dir"]
    if layout is None:
        for lab, h in atech_steps.guess_holders(bodies).items():
            bodies[lab]["holder"] = h
        return bodies, atech_steps.guess_order(bodies), dirs
    import p2p_plan
    plan = layout["plan"]
    # a step is called by the part's name, without what the plan says of
    # it in brackets ("Caster ball (16 mm steel ball)")
    names = {p["id"]: re.sub(r"\s*\(.*?\)", "", p.get("name") or "").strip() or p["id"]
             for p in plan["parts"]}
    recs = {m["id"]: m for m in plan["modules"]}
    for mid, o in layout["modules"].items():
        rec = recs.get(mid) or {}
        held = layout["parts"].get(rec.get("part")) or []
        if rec.get("link") == "cable" and held and o.Label in bodies:
            bodies[o.Label]["holder"] = held[0].Label
    seq = res.get("assembly_order") or []
    if seq:
        # R1789: the order the assembly check settled (atech_assembly:
        # the plan's, where it can be followed), and what is fitted into
        # another part before that part goes on
        def lab_of(text):
            return board if text == "the board" else text
        last = None
        for e in seq:
            lab = lab_of(e["label"])
            if lab not in bodies:
                continue
            if e.get("kind") == "board":
                title, key = "Atech board", ("board",)
            elif e.get("kind") == "module":
                title, key = atech_steps.pretty(e["id"]), ("module", e["id"])
            elif e.get("part"):
                title = atech_steps.pretty(names.get(e["part"], e["part"]))
                key = ("part", e["part"], e.get("into"))
            else:
                title = atech_steps.pretty(atech_steps.stem(lab))
                key = ("late", atech_steps.stem(lab), e.get("into"))
            if e.get("into") and lab_of(e["into"]) in bodies:
                bodies[lab]["holder"] = lab_of(e["into"])
                if e.get("kind") != "module":
                    bodies[lab]["name"] = title
            if order and key == last and key[0] in ("part", "late"):
                order[-1][1].append(lab)
            else:
                order.append((title, [lab]))
            last = key
        return bodies, order, dirs
    for x in layout["order"]:
        if x == p2p_plan.BOARD_ID:
            if layout["board"] is not None:
                order.append(("Atech board", [layout["board"].Label]))
        elif x in layout["modules"]:
            order.append((atech_steps.pretty(x), [layout["modules"][x].Label]))
        else:
            labs = [o.Label for o in layout["parts"].get(x, [])]
            if labs:
                order.append((atech_steps.pretty(names.get(x, x)), labs))
    return bodies, order, dirs


#: The pictures are left out when the agent's patience has less than this
#: left (s): a passing check must not end UNFINISHED for them.
LOOKS_RESERVE_S = 75.0


def _look_pictures(res, ws, doc, ends, png):
    """R1780: once the build is past the Form and Build stages and passes,
    work out the steps of its assembly (res["steps"]: the assembly video
    follows them) and, in the agent's ./check, draw the build from its six
    sides at full size (look_<side>.png) and the assembly one step to a
    panel (steps_<n>.png). The agent is sent to look at them
    (atech_levels.look_message). Studio's own build (ATECH_CHECK_OUT)
    keeps the steps and draws nothing: nobody reads pictures there. With
    too little of the agent's patience left the pictures are left out and
    the check says so. Never raises."""
    scene, _REVIEW_SCENE[0] = _REVIEW_SCENE[0], None
    if scene is None or os.environ.get(LOOKS_OFF_ENV):
        return
    t = time.time()
    rv = res.setdefault("review", {})
    try:
        import atech_steps
        import p2p_plan
        import review
        if p2p_plan.stage(ws) in ("form", "build"):
            return
        bodies, order, dirs = _step_inputs(res, ws, doc, ends, scene)
        steps = atech_steps.build(bodies, order, dirs)
        views = atech_steps.views(steps, bodies)
        res["steps"] = [dict(s, view=dict(w)) for s, w in zip(steps, views)]
        if os.environ.get("ATECH_CHECK_OUT"):
            return

        def left():
            pat = _patience()
            return None if not pat else pat[0] + pat[1] - time.time()
        out_dir = os.path.dirname(os.path.abspath(png))
        for kind in ("looks", "steps"):
            room = left()
            if room is not None and room < LOOKS_RESERVE_S:
                rv["looks_skipped"] = ("the computer was busy and this check had no time "
                                       "left for them: run ./check again, nothing needs to "
                                       "change")
                break
            if kind == "looks":
                got = review.draw_looks(None, out_dir, scene=scene)
                rv["looks"] = got.get("files") or {}
            else:
                got = review.draw_steps(None, steps, views, out_dir, scene=scene)
                rv["steps"] = got.get("files") or []
                if got.get("left_out"):
                    rv["steps_left_out"] = got["left_out"]
            for e in got.get("errors") or ():
                res["warnings"].append("review: " + e)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("look pictures: %s: %s" % (type(exc).__name__, exc))
    finally:
        rv["looks_seconds"] = round(time.time() - t, 2)


def _review(res, doc, seeded, view, env, png, ws, banner=None, notes=(), hero=False):
    """R230: draw review.png (+ review_inside.png, review_<label>.png, and
    check.png as the hero view when `hero`) next to `png`. Returns True
    when the sheet was drawn; False sends a passing build to the old
    render(). Never raises."""
    t_r = time.time()
    rv = res.setdefault("review", {})
    try:
        import review
        why = review.available()
        if why:
            rv["skipped"] = why
            _review_clear(png)
            return False
        labels = [o.Label for o in doc.Objects]
        bad = _problem_labels(res.get("problems"), labels)
        items = _review_items(doc, seeded, view, bad)
        wanted = _closeup_labels(env.get("REVIEW_CLOSEUPS") if env else None, res)
        title = _turn_request(ws) or os.path.basename(ws.rstrip(os.sep)) or "model.py"
        title = " ".join(str(title).split())
        title = (title[:90] + "...") if len(title) > 90 else title
        out = review.draw(items, os.path.dirname(os.path.abspath(png)), title=title,
                          notes=notes, banner=banner, closeups=wanted,
                          hero_path=png if hero else None)
        _REVIEW_SCENE[:] = [out.pop("scene", None)]     # R1780
    except Exception as exc:                            # noqa: BLE001
        rv["skipped"] = "review failed: %s: %s" % (type(exc).__name__, exc)
        res["warnings"].append("review: " + rv["skipped"])
        rv["seconds"] = round(time.time() - t_r, 2)
        return False
    rv.update(sheet=out.get("sheet"), inside=out.get("inside"),
              closeups=out.get("closeups") or {}, triangles=out.get("triangles"),
              seconds=out.get("seconds"), timings=out.get("timings"),
              banner=out.get("banner"), outlined=out.get("outlined") or [],
              inside_cut=out.get("inside_cut"))
    if out.get("why"):
        rv["skipped"] = out["why"]
    if out.get("inside_skipped"):
        rv["inside_skipped"] = out["inside_skipped"]
    for lab in out.get("missing") or ():
        res["warnings"].append(
            "REVIEW_CLOSEUPS: no part labelled %r (labels: %s)" % (
                lab, ", ".join(sorted({it["label"] for it in items}))[:300]))
    for e in out.get("errors") or ():
        res["warnings"].append("review: " + e)
    if hero and out.get("hero"):
        res["png"] = out["hero"]
    res["render_seconds"] = round(time.time() - t_r, 2)
    return bool(out.get("sheet"))


# -------------------------------------------------------------------- main
def main():
    t0 = time.time()
    sys.dont_write_bytecode = True     # no __pycache__ in the workspace or kit
    for p in [HERE] + [p for p in os.environ.get("ATECH_CHECK_PATH", "").split(os.pathsep) if p]:
        if p not in sys.path:
            sys.path.insert(0, p)
    script = os.environ.get("ATECH_CHECK_SCRIPT") or os.path.join(os.getcwd(), "model.py")
    if not os.path.isfile(script) and not os.environ.get("ATECH_CHECK_SCRIPT"):
        beside = os.path.join(HERE, "model.py")
        if os.path.isfile(beside):
            script = beside
    script = os.path.abspath(script)
    ws = os.path.dirname(script)
    if ws not in sys.path:
        sys.path.insert(0, ws)
    try:
        _read_imported(ws)                              # R830
    except Exception:                                   # noqa: BLE001
        _IMPORTED.clear()
    clock = turn_clock()                                # R270: the first line
    if clock:
        for line in clock:
            _say(line)
    png = os.environ.get("ATECH_CHECK_PNG")
    png = os.path.join(ws, "check.png") if png is None else png
    timeout = float(os.environ.get("ATECH_CHECK_TIMEOUT") or 60)
    out_dir = os.environ.get("ATECH_CHECK_OUT")
    res = {"ok": False, "script": script, "error": None, "error_lines": [],
           "objects": [], "warnings": [], "problems": [], "notes": [], "png": None,
           "headless_patched": False, "stdout": ""}
    _fit_user(res, ws)                                  # R1240
    _share_start(script)                                # R1706
    _start_beat(res)                                    # R1330
    try:
        # utf-8-sig: an editor's byte-order mark is not a syntax error
        # (MEASURED dogfood D45: a BOM at line 1 cost a check round).
        with open(script, encoding="utf-8-sig") as fh:
            code = fh.read()
    except OSError as exc:
        res["error"] = "cannot read %s: %s" % (script, exc)
        _emit(res, 1)

    import FreeCAD as App
    try:
        compile(code, script, "exec")
    except SyntaxError:
        res["error"] = traceback.format_exc(limit=0)
        res["error_lines"] = _error_lines(res["error"], script, code)
        _explain_error(res, code)
        _review_clear(png)
        res["seconds"] = round(time.time() - t0, 2)
        _emit(res, 1)

    import atech_geom
    if clock:
        res["turn_clock"] = clock
    if not out_dir:
        # R270: the agent's ./check keeps unchanged pairs' results between
        # runs (Studio's own build, ATECH_CHECK_OUT, measures everything)
        try:
            atech_geom.use_check_cache(ws)
        except Exception:                               # noqa: BLE001
            pass
    context = os.environ.get("ATECH_CHECK_CONTEXT") or None
    t_run = time.time()
    counts = {}
    tree = atech_geom.record_view(code, counts)
    # headless_patched: some GUI line was rewritten to run headless (view
    # properties recorded, or - after a GUI failure - skipped on a re-run).
    res["view_recorded"] = counts.get("rewritten", 0)
    res["headless_patched"] = bool(res["view_recorded"])
    # S37/R135: the turn's intent record is taken BEFORE model.py runs, so
    # model.py can neither edit intent.json first nor delete the record
    intent_before = atech_geom.intent_record(ws, record=True)
    turn_before = atech_geom._read_regular(os.path.join(ws, atech_geom.TURN))
    import atech_clock
    _STAGE.update(model_own0=atech_clock.now(), model_limit_s=timeout)
    _at("model.py")
    _time_kit(code)                                     # R1704
    doc, err, out, env, seeded, view = _run(App, tree, script, timeout, res, context)
    if err and _gui_failure(err, script, code):
        res["headless_first_error"] = err[-1500:]
        doc, err, out, env, seeded, view = _run(
            App, _headless_patch(code), script, timeout, res, context)
        res["headless_patched"] = True
        res["headless_rerun"] = True
    res["run_seconds"] = round(time.time() - t_run, 2)
    try:
        res["kit_times"] = kit_times(res["run_seconds"])    # R1704
    except Exception:                                   # noqa: BLE001
        pass
    # R1330: model.py's own time (what its limit counts), and it is done
    _STAGE["model_own_s"] = _model_own()
    _STAGE["model_done"] = True
    res["run_own_seconds"] = round(_STAGE["model_own_s"], 2)
    _at("reading what model.py built")
    # R135: whatever model.py did - even when it then raised - the record
    # it deleted or rewrote is put back now, before anything can emit
    touched = atech_geom.intent_guard(ws, intent_before)
    if touched:
        res["problems"].append(touched)
        res["intent_problems"] = [touched]
    turned = _turn_guard(ws, turn_before)
    if turned:
        res["problems"].append(turned)
        res["intent_problems"] = res.get("intent_problems", []) + [turned]
    res["stdout"] = out[-4000:]
    _skipped_warnings(res)                              # R400
    if err:
        res["error"] = err[-6000:]
        res["error_lines"] = _error_lines(err, script, code)
        res["timed_out"] = "ScriptTimeout" in err
        _explain_error(res, code)
        if png:
            _at("review pictures")
            # R230: what model.py built before it raised is still drawn,
            # under a PARTIAL BUILD banner
            last = [ln for ln in err.strip().splitlines() if ln.strip()] or ["error"]
            el = res["error_lines"]
            where = (" (model.py line %d)" % el[-1]["line"]) if el else ""
            _review(res, doc, seeded, view, env, png, ws,
                    banner=("PARTIAL BUILD", "model.py raised%s: %s" % (where, last[-1].strip()[:110])),
                    notes=["PARTIAL BUILD - model.py raised%s: %s" % (where, last[-1].strip()),
                           "Only the objects made before the error are drawn."])
            _say_review(res)
        res["seconds"] = round(time.time() - t0, 2)
        _emit(res, 1)

    # The user's objects (context) are Studio's to change, not model.py's:
    # an edit made here could never be carried over (R16's rule, sandboxed).
    if seeded:
        gone = sorted(n for n in seeded if doc.getObject(n) is None)
        # R511: the user's seated modules follow a board model.py turned or
        # lifted (re-seated on their own ports, as Studio does on replay).
        followed = _follow_board(doc, seeded)
        # The board is a shared fixture model.py may orient (as in Studio's
        # own document); every other context object must stay as it was.
        changed = sorted(n for n in seeded if doc.getObject(n) is not None
                         and getattr(doc.getObject(n), "AtechRole", None) != "board"
                         and _seed_fp(doc.getObject(n)) != seeded[n]
                         and followed.get(n) != _seed_fp(doc.getObject(n)))
        # ...and a user's module that could not follow it (a cabled one
        # stays, and its cable is remade in Studio; any other one would be
        # left hanging where the board was) still forbids the move.
        if not gone and not changed:
            users_mods = [n for n in seeded if getattr(
                doc.getObject(n), "AtechRole", None) == "module"
                and n not in followed
                and getattr(doc.getObject(n), "AtechJoint", None) != "cable"]
            moved = [n for n in seeded if getattr(
                doc.getObject(n), "AtechRole", None) == "board"
                and _seed_fp(doc.getObject(n)) != seeded[n]]
            if users_mods and moved:
                changed = [n + " (the board: the user's modules are seated on "
                           "it, so model.py must not move it)" for n in moved]
        if gone or changed:
            res["error"] = ("model.py %s objects it does not own (the user's): %s. "
                            "Build new objects instead; never delete or edit the "
                            "user's." % ("deleted" if gone else "changed",
                                         ", ".join(gone or changed)))
            res["foreign_objects"] = {"deleted": gone, "changed": changed}
            _review_clear(png)
            res["seconds"] = round(time.time() - t0, 2)
            _emit(res, 1)

    res["intended_overlaps"] = atech_geom.sanitize_intended(
        env.get("INTENDED_OVERLAPS"))
    created = [o for o in doc.Objects if o.Name not in seeded]
    ends = _results(created)
    atech = _atech_report(doc, seeded)
    if atech:
        res["atech"] = atech
        _plan_sync(res, ws)                             # R1749
    if not ends and not (atech and any(not m["seeded"] for m in atech["modules"])):
        res["error"] = ("model.py ran without error but added nothing to the "
                        "document (it added no shape). Add each body with "
                        "doc.addObject('Part::Feature', 'Name').Shape = shape")
        _review_clear(png)
        res["seconds"] = round(time.time() - t0, 2)
        _emit(res, 1)
    problems = res.setdefault("problems", [])
    for o in ends:
        f = _facts(o)
        if o.Name in view:
            f["view"] = view[o.Name]
        if o.Label in _IMPORTED:
            # R930: brought in unchanged (refs/, atech_refs.keep): a broken
            # mesh from its maker is said, never sent back as the agent's.
            f["imported"] = True
        if f.get("valid") is False:
            res["warnings"].append("%s: shape is INVALID" % o.Label)
            if not f.get("imported"):
                problems.append("%s: shape is INVALID" % o.Label)
        elif (f.get("solids") or 0) and (f.get("volume_mm3") or 0) < 0 \
                and not f.get("imported"):
            # R1300: isValid() passes a solid that runs through itself; its
            # volume does not (a ribbon lofted through itself: -272 mm3)
            problems.append(
                "%s: shape is INSIDE OUT (volume %s mm3): its faces cross or "
                "face inward, so its booleans, walls and overlaps cannot be "
                "measured - %s" % (
                    o.Label, f["volume_mm3"],
                    "make it again with ap.cable (an older cable was lofted "
                    "through itself)" if getattr(o, "AtechCableModule", None) else
                    "a loft or sweep through itself, or a face list in the "
                    "wrong order: build it so its volume is positive"))
        if f.get("solids") == 0:
            res["warnings"].append("%s: no solid (a surface or wire only)" % o.Label)
            if not f.get("imported"):
                # R970: an open mesh from its maker (a scan, a game model)
                # is kept as the shell it is
                problems.append("%s: no solid" % o.Label)
        elif (f.get("solids") or 0) > 1:
            res["warnings"].append(
                "%s: %d separate solids in one object - fine for a pair of "
                "parts, a bug if it was meant to be one fused body"
                % (o.Label, f["solids"]))
            frag = None if f.get("imported") else atech_geom.fragments(o.Shape)
            if frag:
                f["fragment"] = frag
                problems.append(
                    "%s: a stray %s mm3 solid beside the %s mm3 body (a fuse that "
                    "did not join?)" % (o.Label, frag["smallest_mm3"], frag["largest_mm3"]))
        if out_dir or _share_dir():
            try:
                to = out_dir or _share_dir()
                os.makedirs(to, exist_ok=True)
                bp = os.path.join(to, "%s.brep" % o.Name)
                o.Shape.exportBrep(bp)
                f["brep"] = bp
            except Exception as exc:                    # noqa: BLE001
                f["brep_error"] = str(exc)
        res["objects"].append(f)

    items = [{"name": o.Name, "label": o.Label, "shape": o.Shape,
              "role": getattr(o, "AtechRole", None) or None} for o in ends]
    items += [{"name": o.Name, "label": o.Label, "mesh": o.Mesh,
               "role": getattr(o, "AtechRole", None),
               "module": str(getattr(o, "AtechModule", "") or "") or None,
               "axes": _axes(App, o)}
              for o in doc.Objects if o.TypeId == "Mesh::Feature"
              and getattr(o, "AtechRole", None)]
    # R620: a product around the board works through its modules - the
    # board with nothing but power is a case, not the product
    mods = {it["module"] for it in items if it.get("role") == "module" and it.get("module")}
    if any(it.get("role") == "board" for it in items) and not mods - {"usbc"}:
        res["warnings"].append(
            "MODULES: the board carries %s - add the Atech modules that make the "
            "product work (eyes, motors, lights, buttons, a screen, a speaker), "
            "seated or cabled with ap.cable to where they belong"
            % ("only the usbc" if mods else "no module"))
    t_g = time.time()
    _at("overlaps")
    hits, note = atech_geom.overlaps(items, res["intended_overlaps"], cap=OVERLAP_CAP)
    if note:
        res["warnings"].append(note)
    hits = _threads(res, ends, hits)                    # R444
    users = _user_items(doc, seeded)
    uhits, unote = _user_overlaps(users, ends, doc, seeded, res["intended_overlaps"])
    if unote:
        res["warnings"].append(unote)
    res["overlaps"] = hits + uhits
    for h in hits:
        if h.get("a") in _IMPORTED and h.get("b") in _IMPORTED:
            # R970: two parts of an imported file touching is how its maker
            # drew them (a part pressed into another), never the agent's
            res["warnings"].append("IMPORTED OVERLAP " + atech_geom.overlap_text(h)
                                   + " - both kept from the imported file")
            continue
        problems.append("OVERLAP " + atech_geom.overlap_text(h))
    for h in uhits:
        problems.append("OVERLAP " + atech_geom.overlap_text(h) + (
            " (%s is the USER's object, already in the document: move your part "
            "clear of it - a part that seats on or around it needs a clearance "
            "(0.1 mm is enough), not an overlap%s)" % (
                h["user"], ". INTENDED_OVERLAPS does not excuse an overlap with "
                "the user's object, so listing the pair there changes nothing"
                if h.get("declared") else "")))
    ulabels = {u["label"] for u in users}
    # R222: a cable hangs between the board and its module (meshes this
    # test does not see): never "floating" for that
    ulabels |= {o.Label for o in ends if getattr(o, "AtechCableModule", None)}
    # R250: the overlap hits are contacts floating() need not measure again;
    # the bodies never reported are not measured as candidates either
    t_f = time.time()
    _at("floating parts")
    res["floating"] = [f for f in atech_geom.floating(
        items + users, cap=OVERLAP_CAP, skip=ulabels,
        contacts=[(h["a"], h["b"]) for h in hits + uhits])
        if f["label"] not in ulabels]
    res["floating_seconds"] = round(time.time() - t_f, 3)
    # R250: what the pairwise checks cost (overlaps + floating), and on how
    # many bodies - OVERLAP_CAP is measured with these
    res["overlap_seconds"] = round(time.time() - t_g, 3)
    res["overlap_bodies"] = len(items)
    _at("intent and layout")
    _intent(res, ws, ends)
    _layout(res, doc, ends, items)
    _desk(res, ends, items, ws)
    _wall_holes(res, ends, ws)
    _face_open(res, ends, items, ws)
    _containers(res, ends, items, ws)
    _lids(res, ends, ws)
    _at("holders and motion")
    _holds(res, ends, ws)
    _motion(res, ends, ws)
    _mates(res, ends, ws)
    _joints(res, ends, ws)
    _at("gears")
    _gears(res, doc, ends)                              # R740
    _channels(res, ends, ws)
    _at("fastening")
    _fasteners(res, ends, ws)                           # R270
    _retention(res, ends, items)                        # R270
    _archetype(res, ends, items, ws)                    # R440
    _fastening(res, ends, code, ws)                     # R441
    _holders(res, ends, items)                          # R442
    res["geometry_seconds"] = round(time.time() - t_g, 3)
    try:
        res["pair_times"] = atech_geom.pair_times()     # R1703
        if atech_geom.PAIR_HELPERS:
            res["pair_helpers"] = dict(atech_geom.PAIR_HELPERS)
        seen = set()
        for la, lb, n_in, n_t in atech_geom.SAMPLED_PAIRS:
            if (la, lb) in seen:
                continue
            seen.add((la, lb))
            res["notes"].append(
                "overlap of %s and %s judged on %d sampled points (%d inside): "
                "their exact intersection took too long to compute, which "
                "happens when faces of the two lie exactly on each other"
                % (la, lb, n_t, n_in))
    except Exception:                                   # noqa: BLE001
        pass
    _at("walls")
    _walls(res, ends, ws)
    _at("printability")
    _printability(res, ends)                            # R1250
    _at("shaft fits")
    _shaft_fits(res, doc, ends)                         # R1260
    _measure_marks(res, code)                           # R1295
    _at("ports and cables")
    res["_ends"] = ends                                 # for the plan's layout
    try:
        _atech_port_check(doc, res)
    finally:
        res.pop("_ends", None)
    _plan(res, ws, ends)                                # R1721
    _at("assembly")
    _assembly(res, ws, doc, ends)                       # R1740
    _at("firmware and wiring")
    _firmware(res, ws)
    _wiring(res)                                        # R960
    _vehicle(res, doc, ends, ws)                       # R1510
    _plan_gates(res, ws)                                # R1743
    try:
        res["check_cache"] = atech_geom.check_cache_stats()   # R270
        hits = atech_geom.save_check_cache()
        if hits:
            res["cache_hits"] = hits
    except Exception:                                   # noqa: BLE001
        pass
    try:
        import Part
        if ends:
            # R250: the union of the bodies' cached boxes (the same tight
            # box as the compound's, without measuring every body again)
            bb = _tight(ends[0].Shape)
            for o in ends[1:]:
                bb.add(_tight(o.Shape))
            res["whole_size"] = [round(bb.XLength, 3), round(bb.YLength, 3),
                                 round(bb.ZLength, 3)]
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("whole bbox: %s" % exc)
    _form_stage(res, ws)                                # R1741
    _style_facts(res, doc, view, ends)   # R1403
    _at("scorecard")
    _scorecard(res, doc, seeded, view, ends, code)      # R270
    _at("review pictures")
    res["ok"] = True
    # R230: the review sheet is drawn on EVERY check - a failed one too,
    # with the problems as notes and the guilty parts outlined in red.
    failed = bool(res.get("problems"))
    if png:
        n_p = len(res["problems"])
        drew = _review(res, doc, seeded, view, env, png, ws,
                       banner=("FAILED CHECK", "%d problem%s - the parts outlined in red; "
                               "fix them, then look again" % (n_p, "" if n_p == 1 else "s"))
                       if failed else None,
                       notes=["PROBLEM " + p for p in res["problems"]], hero=not failed)
    if png and drew and not failed:
        _at("look pictures")
        _look_pictures(res, ws, doc, ends, png)         # R1780
    _REVIEW_SCENE[0] = None
    if png and failed:
        # S39: check.png (the old picture) stays a passing build's only, and
        # no stale one from an earlier run is left to be mistaken for it.
        res["render_skipped"] = ("the check failed: fix the problems first "
                                 "(review.png shows this failed build)")
        try:
            if os.path.isfile(png) and not os.path.islink(png):
                os.unlink(png)
        except OSError:
            pass
    elif png and not drew:
        # R230: numpy/PIL missing or the review renderer failed - the old
        # two-view matplotlib picture
        t_r = time.time()
        try:
            why = render([o.Shape for o in ends], png,
                         [it["mesh"] for it in items if it.get("mesh") is not None])
            res["png"] = None if why else os.path.abspath(png)
            if why:
                res["warnings"].append("render: " + why)
        except Exception as exc:                        # noqa: BLE001
            res["warnings"].append("render failed: %s" % exc)
        res["render_seconds"] = round(time.time() - t_r, 2)
    _at("strength")
    _strength(res, doc, ws)                            # R1500
    _at("writing the report")
    res["stage_seconds"] = dict(_STAGE_S)               # R1704
    res["seconds"] = round(time.time() - t0, 2)
    _say_summary(res)
    _emit(res, 0)


def _intent(res, ws, ends):
    """intent.json vs this build: the SAME comparison Studio makes after the
    build (atech_geom.intent_problems), so ./check and Studio cannot
    disagree about it (PRD S30). The user's message (Studio's turn file)
    goes with it: an overall size it gives is measured over all parts
    together, whatever intent.json splits (R168). Round channels counted
    as the intended holes are a NOTE (R170), and so is a miss on a target
    the message never states (S54, R183)."""
    import atech_geom
    intent, bad = atech_geom.read_intent(ws)
    ends = [o for o in ends if _designed(o)]
    notes = []
    bad = bad + atech_geom.intent_problems(
        intent, [o.Shape for o in ends], request=_turn_request(ws),
        labels=[o.Label for o in ends], notes=notes)
    res.setdefault("notes", []).extend(notes)
    moved = atech_geom.intent_changed(ws, record=True)       # S37
    if moved:
        bad = [moved] + bad
    if bad:
        res["intent_problems"] = res.get("intent_problems", []) + bad
        res.setdefault("problems", []).extend(bad)
        res["warnings"].append(atech_geom.INTENT_RULE)


def _layout(res, doc, ends, items):
    """S36: with an Atech board in the document, the agent's parts against
    the board and the seated modules (atech_geom.atech_layout)."""
    import atech_geom
    board = next(({"label": it["label"], "mesh": it["mesh"]} for it in items
                  if it.get("role") == "board" and it.get("mesh") is not None), None)
    if board is None:
        return
    # R250: the library module and its world X, Y, Z go with each module
    # (atech_geom._module_meta / enclosure read them): without them
    # atech_geom fell back to FreeCAD.ActiveDocument, which need not be
    # the document checked here
    mods = [{"label": it["label"], "name": it["name"], "mesh": it["mesh"],
             "module": it.get("module"), "axes": it.get("axes")}
            for it in items if it.get("role") == "module" and it.get("mesh") is not None]
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _designed(o)]
    intent, _bad = atech_geom.read_intent(os.path.dirname(res["script"]))
    try:
        bad, facts = atech_geom.atech_layout(parts, board, mods, intent,
                                             res.get("intended_overlaps"))
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("Atech layout check could not run: %s" % exc)
        return
    res["atech_layout"] = facts
    if bad:
        res["layout_problems"] = bad
        res.setdefault("problems", []).extend(bad)


def _desk(res, ends, items, ws):
    """R177: a request that stands the product on a desk / table / floor -
    no part the agent built may reach below z = 0 (atech_geom.below_desk).
    With an Atech board the layout check already judges the desk (R126)."""
    import atech_geom
    if any(it.get("role") == "board" for it in items):
        return
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends
             if not getattr(o, "AtechRole", None)]
    try:
        bad, facts = atech_geom.below_desk(parts, _turn_request(ws))
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("desk check could not run: %s" % exc)
        return
    if facts:
        res["desk"] = facts
    if bad:
        res["desk_problems"] = bad
        res.setdefault("problems", []).extend(bad)


def _wall_holes(res, ends, ws):
    """R181 (D69): a hole that goes through more than one wall (a hollow
    case's front AND back wall) - a WARNING naming each wall. R270: in
    quality mode a PROBLEM when 6 mm or wider and not listed in intent.json
    "through_holes" (atech_geom.through_is_problem: a pin or axle bore under
    that stays a warning; the request saying "through both walls" still
    exempts it inside wall_crossings)."""
    import atech_geom
    request = _turn_request(ws)
    quality = _quality()
    intent, _bad = atech_geom.read_intent(ws) if quality else (None, [])
    rows = []
    for o in ends:
        if not _judged(o):
            continue
        try:
            found = atech_geom.wall_crossings(o.Shape, request)
        except Exception as exc:                        # noqa: BLE001
            res["warnings"].append("wall-crossing probe could not run on %s: %s"
                                   % (o.Label, exc))
            continue
        for b in found:
            b = dict(b, label=o.Label)
            rows.append(b)
            if quality and atech_geom.through_is_problem(intent, o.Label, b["d_mm"]):
                # R270: an unintended bore through both walls fails
                b["problem"] = True
                res.setdefault("problems", []).append(
                    atech_geom.through_problem_text(o.Label, b))
            else:
                res["warnings"].append(atech_geom.wall_crossing_text(o.Label, b))
    if rows:
        res["wall_crossings"] = rows


# ------------------------------------------------------------ R270 gates
TURN_T0_ENV = "ATECH_TURN_T0"       # epoch second the chat turn started (WS5)
# R500 (the user: "it's about results, not how long it takes"): no
# clock-based stage nudges - the clock line is information only
TURN_STAGES = ()


def turn_clock(now=None, environ=None):
    """R270: ["TURN CLOCK mm:ss"] from $ATECH_TURN_T0 (the turn's start, set
    by Studio for the agent's shell), or [] when it is not set or not a
    number. R500: the elapsed time only - no stage reminder under it."""
    env = os.environ if environ is None else environ
    raw = (env.get(TURN_T0_ENV) or "").strip()
    if not raw:
        return []
    try:
        t0 = float(raw)
    except ValueError:
        return []
    el = max(0, int((time.time() if now is None else now) - t0))
    return ["TURN CLOCK %02d:%02d" % (el // 60, el % 60)]


def _quality():
    """R270: quality mode (the default; $ATECH_PROMPT_MODE=fast is not)."""
    import atech_geom
    try:
        return atech_geom.quality_mode()
    except Exception:                                   # noqa: BLE001
        return True


_KIT_PILOT = [None]


def _kit_pilot_ok():
    """R270: does the kit's own cad.screw_boss drill a thread-forming pilot
    (under the screw's size)? MEASURED once per run on a 20 mm test box.
    While it still drills the nominal size (a tapped-hole pilot), a pilot
    of d is the kit's doing and only a WARNING; once the kit drills
    undersize, the same pilot is a PROBLEM. None: could not tell."""
    if _KIT_PILOT[0] is None:
        try:
            import Part
            import FreeCAD as App
            import atech_cad as cad
            import atech_geom
            V = App.Vector
            case = Part.makeBox(20, 20, 12).cut(Part.makeBox(16, 16, 12, V(2, 2, 2)))
            boss = cad.screw_boss(case, (10, 10, 9), "-Z", "M2.5", ribs=0)
            screw = Part.makeCylinder(1.2, 6, V(10, 10, 3.5))
            screw = screw.fuse(Part.makeCylinder(2.5, 1, V(10, 10, 9.5)))
            rows = atech_geom.screw_pilots([{"label": "Screw_probe", "shape": screw},
                                            {"label": "Boss", "shape": boss}])
            pd = rows[0].get("pilot_mm") if rows else None
            _KIT_PILOT[0] = "unknown" if pd is None else bool(pd < 2.5 - 0.02)
        except Exception:                               # noqa: BLE001
            _KIT_PILOT[0] = "unknown"
    return None if _KIT_PILOT[0] == "unknown" else _KIT_PILOT[0]


def _fasteners(res, ends, ws):
    """R270: each screw part's pilot (atech_geom.screw_pilots): one at or
    over the screw's nominal size cannot bite - a PROBLEM in quality mode,
    a WARNING in fast mode (R444: the kit's screw_boss drills 0.85 d, so
    _kit_pilot_ok's probe no longer decides it)."""
    import atech_geom
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _designed(o)]
    if not any(re.search(atech_geom.SCREW_RE, p["label"], re.I) for p in parts):
        return
    try:
        rows = atech_geom.screw_pilots(parts)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("screw pilot probe could not run: %s" % exc)
        return
    if not rows:
        return
    res["screw_pilots"] = rows
    bad = [r for r in rows if r["verdict"] == "no bite"]
    if not bad:
        return
    # R444: cad.screw_boss drills the thread-forming pilot (0.85 d) now, so
    # a pilot of d or over is the model's own - a PROBLEM in quality mode
    for r in bad:
        line = atech_geom.pilot_text(r)
        if _quality():
            res.setdefault("problems", []).append(line)
        else:
            res["warnings"].append(line)


def _threads(res, ends, hits):
    """R444: a screw's overlap with the part its thread-forming pilot
    bites in, no bigger than the thread's annulus, is the thread cutting
    - a NOTE, not an OVERLAP (atech_geom.thread_engagement)."""
    import atech_geom
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _designed(o)]
    try:
        kept, excused = atech_geom.thread_engagement(hits, parts)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("thread-engagement probe could not run: %s" % exc)
        return hits
    if excused:
        res["thread_engagement"] = excused
        res.setdefault("notes", []).append(
            "thread engagement (not an overlap): %s" % "; ".join(
                "%s / %s: the thread in a %.1f mm pilot (%.3f mm3 <= the thread's %.2f)" % (
                    e["a"], e["b"], e["pilot_mm"], e["volume_mm3"], e["thread_cap_mm3"])
                for e in excused))
    return kept


def _archetype(res, ends, items, ws):
    """R440: the archetype gates for the user's request
    (atech_geom.archetype_problems): one "ARCHETYPE <label>" NOTE line
    (R500: style, never a PROBLEM; R600: never a WARNING - a design note
    that does not pull the agent toward the numbers). No request (a bare
    ./check outside Studio's turn): not judged."""
    import atech_geom
    req = _turn_request(ws)
    if not req:
        return
    views = {f["name"]: f["view"] for f in res.get("objects") or ()
             if isinstance(f, dict) and f.get("view")}
    parts = [{"label": o.Label, "name": o.Name, "shape": o.Shape, "view": views.get(o.Name),
              "cable": bool(getattr(o, "AtechCableModule", None))} for o in ends
             if not getattr(o, "AtechRole", None)]
    mods = [{"label": it["label"], "name": it["name"], "mesh": it["mesh"],
             "module": it.get("module"), "axes": it.get("axes"), "role": it.get("role")}
            for it in items if it.get("mesh") is not None]
    t = time.time()
    try:
        r = atech_geom.archetype_problems(parts, mods, req, mode="quality" if _quality() else "fast")
    except Exception as exc:                            # noqa: BLE001
        res.setdefault("notes", []).append("archetype probe could not run: %s" % exc)
        return
    res["archetype_seconds"] = round(time.time() - t, 3)
    if r.get("archetype") is None:
        return
    res["archetype"] = {"label": r["archetype"], "facts": r["facts"]}
    # R500/R600: style, not function - NOTE lines only, never a WARNING or
    # a PROBLEM
    res.setdefault("notes", []).extend(r["notes"])


def _fastening(res, ends, code, ws=None):
    """R441: housing parts that meet must be joined (a screw through both,
    a snap or clip, a pin) - atech_geom.fastening. A PROBLEM in quality
    mode, a WARNING in fast mode."""
    import atech_geom
    views = {f["name"]: f["view"] for f in res.get("objects") or ()
             if isinstance(f, dict) and f.get("view")}
    parts = [{"label": o.Label, "name": o.Name, "shape": o.Shape, "view": views.get(o.Name),
              "cable": bool(getattr(o, "AtechCableModule", None))} for o in ends
             if not getattr(o, "AtechRole", None)]
    if len(parts) < 2:
        return
    # R505: a hinge declared in intent.json "motion" joins its pair
    motions = []
    try:
        intent, _bad = atech_geom.read_intent(ws or os.getcwd())
        if isinstance(intent, dict):
            motions = atech_geom.read_motion(intent)
    except Exception:                                   # noqa: BLE001
        motions = []
    t = time.time()
    try:
        r = atech_geom.fastening(parts, code, motions=motions)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("fastening probe could not run: %s" % exc)
        return
    res["fastening_seconds"] = round(time.time() - t, 3)
    if len(r["housing"]) < 2:
        return
    res["fastening"] = r
    for row in r["loose"]:
        line = atech_geom.fastening_text(row)
        if row["part"] in _IMPORTED and all(m in _IMPORTED for m in row["meets"]):
            # R970: two parts of an imported file: joined as its maker meant
            res["warnings"].append("IMPORTED " + line)
            continue
        (res.setdefault("problems", []) if _quality() else res["warnings"]).append(line)


def _holders(res, ends, items):
    """R442: every CABLED module needs material within 0.5 mm on two sides
    or a cradle (atech_geom.cable_holders) - the board holds a seated one.
    A PROBLEM in quality mode, a WARNING in fast mode."""
    import atech_geom
    cabled = {str(getattr(o, "AtechCableModule", "") or "") for o in ends}
    cabled.discard("")
    if not cabled:
        return
    parts = [{"label": o.Label, "shape": o.Shape,
              "cable": bool(getattr(o, "AtechCableModule", None))} for o in ends
             if not getattr(o, "AtechRole", None)]
    mods = [{"label": it["label"], "name": it["name"], "mesh": it["mesh"], "axes": it.get("axes")}
            for it in items if it.get("role") == "module" and it.get("mesh") is not None]
    t = time.time()
    try:
        rows = atech_geom.cable_holders(parts, mods, cabled)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("cabled-module holder probe could not run: %s" % exc)
        return
    res["holders_seconds"] = round(time.time() - t, 3)
    res["holders"] = rows
    for row in rows:
        if not row["held"]:
            line = atech_geom.holder_text(row)
            (res.setdefault("problems", []) if _quality() else res["warnings"]).append(line)


def _retention(res, ends, items):
    """R270: with an Atech board, some part must hold it - within
    atech_geom.RETAIN_MM above it or under it (a ledge). A PROBLEM in
    quality mode when nothing does."""
    import atech_geom
    board = next(({"label": it["label"], "mesh": it["mesh"]} for it in items
                  if it.get("role") == "board" and it.get("mesh") is not None), None)
    if board is None or not _quality():
        return
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _designed(o)]
    if not parts:
        return
    try:
        r = atech_geom.board_retention(parts, board)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("board retention probe could not run: %s" % exc)
        return
    res["board_retention"] = r
    if r.get("retained") is False:
        res.setdefault("problems", []).append(atech_geom.retention_text(board["label"]))


#: R1403: style_edges' limits - edges looked at per body, own seconds for
#: all bodies (over it the key is left out: CANNOT DETERMINE), the shortest
#: edge counted (mm), the normal turn that is still "round" (degrees)
STYLE_EDGES_MAX = 400
STYLE_EDGES_BUDGET_S = 3.0
STYLE_EDGE_MIN_MM = 2.0
STYLE_ROUND_DEG = 20.0


def _rgb_of(rec):
    """The recorded colour of a part: ShapeColor, else the first
    DiffuseColor entry; 0..1 floats, or None."""
    for key in ("ShapeColor", "DiffuseColor"):
        v = rec.get(key)
        if key == "DiffuseColor" and isinstance(v, list) and v and isinstance(v[0], list):
            v = v[0]
        if isinstance(v, list) and len(v) >= 3:
            try:
                c = [float(x) for x in v[:3]]
            except (TypeError, ValueError):
                continue
            if max(c) > 1.0:
                c = [x / 255.0 for x in c]
            return [round(x, 4) for x in c]
    return None


#: review fix: an edge whose faces turn by more than STYLE_ROUND_DEG and
#: up to this is a chamfer's (a 45 degree chamfer turns 45 on each side);
#: more is a plain sharp edge
STYLE_CHAMFER_DEG = 60.0
#: mm the decor boxes (lettering, surface patterns) are grown by
STYLE_DECOR_GROW = 1.0


def _decor_boxes():
    """The world boxes of the lettering and surface patterns model.py made
    (atech_detail._TEXTS, atech_look._PATTERNS): their edges are details the
    style asks for, not the main forms' edges."""
    out = []
    for mod, attr in (("atech_detail", "_TEXTS"), ("atech_look", "_PATTERNS")):
        for e in list(getattr(sys.modules.get(mod), attr, None) or []):
            try:
                b = [float(q) for q in e["box"]]
            except (TypeError, ValueError, KeyError):
                continue
            if len(b) == 6:
                out.append(b)
    return out


def _in_boxes(p, boxes):
    g = STYLE_DECOR_GROW
    return any(b[0] - g <= p.x <= b[3] + g and b[1] - g <= p.y <= b[4] + g and
               b[2] - g <= p.z <= b[5] + g for b in boxes)


def _convex(e, f1, n1, n2, p):
    """True when the material angle at edge e is under 180 degrees (an
    outer edge, not the floor of a groove or a letter): the direction in
    f1 away from the edge points against f2's normal."""
    t = e.tangentAt(0.5 * (e.FirstParameter + e.LastParameter))
    d = n1.cross(t)
    if d.Length < 1e-9:
        return True
    d.normalize()
    step = min(0.2, 0.05 * e.Length)
    u, v = f1.Surface.parameter(p + d * step)
    if not f1.isPartOfDomain(u, v):
        d = d * -1
    return n2.dot(d) < 1e-6


def _edge_counts(shape, deadline, now, boxes=()):
    """{"round", "sharp", "chamfer", "facet"} (counts) and the same keys
    with "_mm" (lengths) over the main forms' outer edges >=
    STYLE_EDGE_MIN_MM long: convex edges only, and none inside the decor
    `boxes`. By the turn of the two faces' normals at the edge's middle:
    at most STYLE_ROUND_DEG is "round" (a fillet's tangent boundary), or
    "facet" when both faces are flat; up to STYLE_CHAMFER_DEG "chamfer";
    more "sharp". None past the deadline."""
    import Part
    edges = []
    for so in shape.Solids:
        edges += [e for e in so.OuterShell.Edges if e.Length >= STYLE_EDGE_MIN_MM]
    if len(edges) > STYLE_EDGES_MAX:
        step = len(edges) / float(STYLE_EDGES_MAX)
        edges = [edges[int(i * step)] for i in range(STYLE_EDGES_MAX)]
    keys = ("round", "sharp", "chamfer", "facet")
    out = dict([(k, 0) for k in keys] + [(k + "_mm", 0.0) for k in keys])
    lim = math.cos(math.radians(STYLE_ROUND_DEG))
    lim_ch = math.cos(math.radians(STYLE_CHAMFER_DEG))
    for e in edges:
        if now() > deadline:
            return None
        try:
            p = e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
            if boxes and _in_boxes(p, boxes):
                continue                                # lettering, a pattern
            faces = []
            for f in shape.ancestorsOfType(e, Part.Face):
                if not any(f.isSame(g) for g in faces):
                    faces.append(f)
            if len(faces) < 2:
                continue                                # a seam
            n = [f.normalAt(*f.Surface.parameter(p)) for f in faces[:2]]
            cos = n[0].dot(n[1])
            if cos < lim and not _convex(e, faces[0], n[0], n[1], p):
                continue                                # a groove's floor
            if cos >= lim:
                flat = all("Plane" in type(f.Surface).__name__ for f in faces[:2])
                k = "facet" if flat else "round"
            else:
                k = "chamfer" if cos >= lim_ch else "sharp"
            out[k] += 1
            out[k + "_mm"] += float(e.Length)
        except Exception:                               # noqa: BLE001
            continue
    for k in keys:
        out[k + "_mm"] = round(out[k + "_mm"], 1)
    return out


def _style_facts(res, doc, view, ends):
    """R1403 (INT-C6): the measured facts the STYLE note reads - the
    designed parts' recorded colours, the lettering record, each body's
    round and sharp outer edges, the style roles model.py asked for.
    Facts only: never a problem or a warning; a key that cannot be
    measured is left out (CANNOT DETERMINE)."""
    parts = [o for o in ends if _designed(o)]
    try:
        cols = []
        for o in parts:
            rgb = _rgb_of(view.get(o.Name) or {})
            if rgb is not None:
                cols.append({"label": o.Label, "rgb": rgb,
                             "area_mm2": round(float(o.Shape.Area), 1)})
        res["part_colours"] = cols
    except Exception:                                   # noqa: BLE001
        res.pop("part_colours", None)
    det = sys.modules.get("atech_detail")
    texts = getattr(det, "_TEXTS", None)
    if isinstance(texts, list):
        res["texts"] = [{"text": str(t.get("text", "")), "label": t.get("label"),
                         "missing": list(t.get("missing") or [])}
                        for t in texts if isinstance(t, dict)]
    try:
        import atech_clock
        now = atech_clock.now
    except Exception:                                   # noqa: BLE001
        now = time.time
    st = sys.modules.get("atech_style")
    if st is None:
        try:
            import atech_style as st
        except Exception:                               # noqa: BLE001
            st = None
    try:
        # review fix: only the STYLE note reads the edges - no style.json,
        # no measure (it took up to 3 s on every check)
        ws = os.path.dirname(res.get("script") or "") or None
        styled = st is not None and st.load(ws) is not None
    except Exception:                                   # noqa: BLE001
        styled = True
    try:
        deadline = now() + STYLE_EDGES_BUDGET_S
        edges = {} if styled else None
        boxes = _decor_boxes() if styled else []
        for o in parts if styled else []:
            got = _edge_counts(o.Shape, deadline, now, boxes)
            if got is None:
                edges = None
                break
            edges[o.Label] = got
        if edges is not None:
            res["style_edges"] = edges
    except Exception:                                   # noqa: BLE001
        res.pop("style_edges", None)
    used = getattr(st, "USED", None)
    if used is not None:
        try:
            res["style_used"] = sorted(str(x) for x in used)
            res["style_unknown"] = sorted(str(x) for x in getattr(st, "UNKNOWN", ()))
        except Exception:                               # noqa: BLE001
            pass


def _scorecard(res, doc, seeded, view, ends, code):
    """R270: the PRODUCT SCORECARD NOTE lines (review.scorecard) - never a
    failure."""
    try:
        import review
        items = _review_items(doc, seeded, view, set())
        card = review.scorecard(items, view_colored={
            o.Label for o in ends if (view.get(o.Name) or {}).get("ShapeColor")
            is not None or (view.get(o.Name) or {}).get("DiffuseColor")},
            face_open=res.get("face_open"), whole=res.get("whole_size"), code=code)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("scorecard could not run: %s" % exc)
        _style_note(res)                                # R1405
        return
    res["scorecard"] = card["facts"]
    res.setdefault("notes", []).extend(card["lines"])
    _style_note(res)                                    # R1405


def _style_note(res):
    """R1405: the STYLE note (atech_style.check_lines: palette, edges, the
    owner's text, the roles model.py used) against the workspace's
    style.json, after the scorecard lines. Advisory, never a gate: it
    adds NOTE lines only, never a problem or a warning. No style.json, no
    atech_style module or any error: no lines."""
    try:
        import atech_style
        ws = os.path.dirname(res.get("script") or "") or None
        lines = atech_style.check_lines(res, ws)
    except Exception:                                   # noqa: BLE001
        return
    if lines:
        res.setdefault("notes", []).extend(str(x) for x in lines)
    _style_refusals(res)


def _style_refusals(res):
    """Review fix: one NOTE line per style or look helper that left its
    shape unchanged (S.edges, S.surface, S.feet, S.motif; cad.skin_pattern,
    cad.facet, ... called directly), kept in res["style_refused"]. The
    helpers never raise, so without this the agent never learnt why.
    Never a problem or a warning; with or without a style.json."""
    rows = []
    try:
        for mod, attr in (("atech_style", "REFUSED"), ("atech_look", "_REFUSED")):
            for r in list(getattr(sys.modules.get(mod), attr, None) or []):
                helper, why = str(r[0]), " ".join(str(r[1]).split())
                # a look helper inside S.surface / S.edges is said once
                if mod == "atech_look" and any(why.split(" - ")[0] in w
                                               for _h, w in rows):
                    continue
                if (helper, why) not in rows:
                    rows.append((helper, why))
    except Exception:                                   # noqa: BLE001
        return
    if not rows:
        return
    res["style_refused"] = [{"helper": h, "why": w} for h, w in rows]
    notes = res.setdefault("notes", [])
    for h, w in rows[:12]:
        notes.append("style: %s did not do its job: %s" % (h, w[:300]))
    if len(rows) > 12:
        notes.append("style: %d more helper calls did not do their job" % (len(rows) - 12))


def _turn_guard(ws, before):
    """R151 + R135: model.py must not delete, plant or rewrite Studio's turn
    file (.atech_turn.json) - it decides whether intent.json may change.
    Put back as it was before the run; a problem when it moved."""
    import atech_geom
    path = os.path.join(ws, atech_geom.TURN)
    now = atech_geom._read_regular(path)
    if now == before and (before is not None or not os.path.lexists(path)):
        return None
    try:
        if os.path.lexists(path):
            if os.path.isdir(path) and not os.path.islink(path):
                import shutil
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.unlink(path)
        if before is not None:
            atech_geom._write_record(path, before)
    except OSError:
        pass
    return ("%s: model.py %s %s, Prompt2Product's turn file (put back). model.py builds "
            "the part; it must not touch intent.json or its records"
            % (atech_geom.INTENT_CHANGED,
               "planted" if before is None else "deleted" if now is None
               else "rewrote", atech_geom.TURN))


USER_MAX = 30       # user objects compared with the build, at most
# R250: bodies (parts + board + modules) the overlap and floating checks
# compare. atech_geom's MAX_PAIRS_OBJECTS (30) left the last 10+ parts of a
# 40-part product unchecked; boxes are compared first (O(n^2) on boxes,
# booleans only on touching pairs) - MEASURED on examples/toy_car.py: see
# test_agent_kit.Check.test_R250_overlap_cap.
OVERLAP_CAP = 120


def _user_items(doc, seeded):
    """R128: the seeded context objects that are the user's solids, as
    overlap items. A body exported twice (a PartDesign Body and its tip
    feature have one shape) is compared once."""
    import atech_geom
    out, seen = [], set()
    for name in _USER_SEEDS:
        o = doc.getObject(name)
        sh = getattr(o, "Shape", None) if o is not None else None
        try:
            if sh is None or sh.isNull() or not sh.Solids:
                continue
        except Exception:                               # noqa: BLE001
            continue
        fp = seeded.get(name)
        if fp is not None and fp in seen:
            continue
        seen.add(fp)
        out.append({"name": o.Name, "label": o.Label, "shape": sh, "role": None})
    return out


def _user_overlaps(users, ends, doc, seeded, intended):
    """R128: every body model.py built (and every module it seated) against
    each of the user's solids - pair by pair, never user against user (the
    user's own arrangement is not the agent's to judge). The same rule as
    Studio's build.user_overlaps. Returns (hits, note); a hit carries
    "user": the user object's label, and "declared": True when
    INTENDED_OVERLAPS names the pair - which never excuses it (R156)."""
    import atech_geom
    if not users:
        return [], None
    note = None
    if len(users) > USER_MAX:
        note = "overlap check against your objects limited to %d of %d" % (
            USER_MAX, len(users))
        users = users[:USER_MAX]
    mine = [{"name": o.Name, "label": o.Label, "shape": o.Shape, "role": None}
            for o in ends if not getattr(o, "AtechRole", None)]
    mine += [{"name": o.Name, "label": o.Label, "mesh": o.Mesh, "role": None}
             for o in doc.Objects if o.TypeId == "Mesh::Feature"
             and getattr(o, "AtechRole", None) == "module" and o.Name not in seeded]
    hits = []
    for u in users:
        for a in mine:
            # R156: never silenced by INTENDED_OVERLAPS - the agent declared
            # Desk_Stand/Clock_Enclosure and passed ./check on a 36,970 mm3
            # overlap with the user's clock (eval r6). Studio's own gate
            # (build.user_overlaps) refuses such a declaration too.
            found, _n = atech_geom.overlaps([a, u], ())
            for h in found:
                h["user"] = u["label"]
                if atech_geom.declared(a, u, intended or ()):
                    h["declared"] = True
                hits.append(h)
    return hits, note


def _turn_request(ws):
    """The user's message of this turn (Studio's turn file), or None."""
    import atech_geom
    turn = atech_geom.read_turn(ws)
    return None if turn is None else turn["request"]


def _face_open(res, ends, items, ws):
    """R152: per seated module, how much of its working face can see out
    of the product (atech_geom.face_open)."""
    import atech_geom
    board = next(({"label": it["label"], "mesh": it["mesh"]} for it in items
                  if it.get("role") == "board" and it.get("mesh") is not None), None)
    mods = [it for it in items if it.get("role") == "module" and it.get("mesh") is not None]
    # R250: each part's recorded view props (obj.ViewObject.Transparency =
    # ... in model.py, recorded headless) go with it: a see-through lens
    # lets a light's rays out (atech_geom.part_transparency)
    views = {f["name"]: f["view"] for f in res.get("objects") or ()
             if isinstance(f, dict) and f.get("view")}
    parts = [{"label": o.Label, "name": o.Name, "shape": o.Shape,
              "view": views.get(o.Name),
              # R270: a ribbon cable is never a module's cover
              "cable": bool(getattr(o, "AtechCableModule", None))} for o in ends
             if not getattr(o, "AtechRole", None)]
    if board is None or not mods or not parts:
        return
    doc_mods = [{"label": it["label"], "name": it["name"], "mesh": it["mesh"],
                 "module": it.get("module"), "axes": it.get("axes")} for it in mods]
    t = time.time()
    try:
        rows = atech_geom.face_open(parts, board, doc_mods)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("face-open probe could not run: %s" % exc)
        return
    res["face_open"] = rows
    res["face_open_seconds"] = round(time.time() - t, 3)
    skipped = sorted({u for r in rows for u in r.get("unmeasured") or ()})
    if skipped:
        res["warnings"].append(
            "face-open probe: %s left out (a face with too many holes to "
            "tessellate quickly) - rays pass through it as if it were not there, "
            "so an opening in it was not judged" % ", ".join(skipped))
    bad, warn = atech_geom.face_open_problems(rows, _turn_request(ws))
    if bad:
        res["face_open_problems"] = bad
    res.setdefault("problems", []).extend(bad)
    res["warnings"].extend(warn)


def _containers(res, ends, items, ws):
    """R169: a part named as a container (pot, cup, planter...) must be open
    from above (atech_geom.containers)."""
    import atech_geom
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _judged(o)]
    if not parts:
        return
    intent, _bad = atech_geom.read_intent(ws)
    atech = any(it.get("role") == "board" for it in items)
    t = time.time()
    try:
        rows, bad, warn = atech_geom.containers(parts, intent, _turn_request(ws), atech)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("container probe could not run: %s" % exc)
        return
    if not rows:
        return
    res["containers"] = rows
    res["containers_seconds"] = round(time.time() - t, 3)
    res.setdefault("problems", []).extend(bad)
    res["warnings"].extend(warn)


def _axes(App, o):
    """A seated module's own X, Y, Z in world (its Placement), for the
    socket-mouth probe (R164)."""
    try:
        r = o.Placement.Rotation
        return [[round(c, 6) for c in r.multVec(App.Vector(*e))]
                for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    except Exception:                                   # noqa: BLE001
        return None


def _lids(res, ends, ws):
    """S58: a part named lid / cover / cap that is a solid plug - a NOTE
    (atech_geom.solid_lids)."""
    import atech_geom
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends
             if not getattr(o, "AtechRole", None)]
    intent, _bad = atech_geom.read_intent(ws)
    try:
        rows, notes = atech_geom.solid_lids(parts, (intent or {}).get("wall_mm"))
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("lid probe could not run: %s" % exc)
        return
    if rows:
        res["lids"] = rows
    res.setdefault("notes", []).extend(notes)


def _holds(res, ends, ws):
    """R192 (D73): the held object intent.json "holds" declares must be able
    to reach its seat (atech_geom.hold_probe) - a PROBLEM only when no side
    lets it in and the measured mouth is narrower than the object."""
    import atech_geom
    intent, _bad = atech_geom.read_intent(ws)
    if not isinstance(intent, dict) or intent.get("holds") is None:
        return
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends
             if not getattr(o, "AtechRole", None)]
    try:
        row, bad, warn, notes = atech_geom.hold_probe(parts, intent)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("way-in probe could not run: %s" % exc)
        return
    if row is not None:
        res["holds"] = row
    res.setdefault("problems", []).extend(bad)
    res["warnings"].extend(warn)
    res.setdefault("notes", []).extend(notes)


def _motion(res, ends, ws):
    """R202 (D77): each part intent.json "motion" declares is swept about
    its axis through its range (atech_geom.motion_probe) - a PROBLEM at
    the first angle it hits another part. "motion_problems" is what
    Studio's build takes as the verdict (build._child_motion)."""
    import atech_geom
    intent, _bad = atech_geom.read_intent(ws)
    if not isinstance(intent, dict) or intent.get(atech_geom.MOTION) is None:
        return
    parts = [{"name": o.Name, "label": o.Label, "shape": o.Shape} for o in ends
             if not getattr(o, "AtechRole", None)]
    try:
        row, bad, warn, notes = atech_geom.motion_probe(
            parts, intent, res.get("intended_overlaps") or ())
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("motion sweep could not run: %s" % exc)
        return
    if row is not None:
        res["motion"] = row
    if os.environ.get("ATECH_CHECK_OUT"):
        # Studio's own build: a declared part that was never built fails
        # the turn (as fitted_after, S50); in ./check it is a NOTE while
        # the draft is still adding it
        bad = bad + [n for n in notes if n.startswith("motion: no part labelled")]
        notes = [n for n in notes if not n.startswith("motion: no part labelled")]
    res["motion_problems"] = list(bad)
    res.setdefault("problems", []).extend(bad)
    res["warnings"].extend(warn)
    res.setdefault("notes", []).extend(notes)


def _mates(res, ends, ws):
    """R213 (D79): the reference object intent.json "mates" declares (a
    pegboard: thickness, hole grid, where its front face is) is built and
    every part tested against it (atech_geom.mates_probe) - a PROBLEM for
    any volume shared with it beyond the pegs in their holes, named with
    its volume, depth and place. "mates_problems" is the verdict list for
    Studio's build."""
    import atech_geom
    intent, _bad = atech_geom.read_intent(ws)
    if not isinstance(intent, dict) or intent.get(atech_geom.MATES) is None:
        return
    parts = [{"name": o.Name, "label": o.Label, "shape": o.Shape} for o in ends
             if not getattr(o, "AtechRole", None)]
    t = time.time()
    try:
        rows, bad, notes = atech_geom.mates_probe(parts, intent)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("mates check could not run: %s" % exc)
        return
    res["mates"] = rows
    res["mates_seconds"] = round(time.time() - t, 3)
    res["mates_problems"] = list(bad)
    res.setdefault("problems", []).extend(bad)
    res.setdefault("notes", []).extend(notes)


def _joints(res, ends, ws):
    """R212 (D78): a part whose every contact with the other parts is a
    face touch - 0 mm apart, nothing shared, no lip / plug / hook reaching
    into the other - falls off (atech_geom.joint_probe): a PROBLEM naming
    the part and saying it only touches. "joint_problems" is the verdict
    list for Studio's build."""
    import atech_geom
    parts = [{"name": o.Name, "label": o.Label, "shape": o.Shape} for o in ends
             if not getattr(o, "AtechRole", None)]
    if len(parts) < 2:
        return
    t = time.time()
    try:
        rows, bad, notes = atech_geom.joint_probe(parts, _turn_request(ws))
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("joint-engagement probe could not run: %s" % exc)
        return
    if rows:
        res["joints"] = rows
    res["joints_seconds"] = round(time.time() - t, 3)
    res["joint_problems"] = list(bad)
    res.setdefault("problems", []).extend(bad)
    res.setdefault("notes", []).extend(notes)


def _gears(res, doc, ends):
    """R740: every gear, found by its teeth, must really mesh
    (atech_gears.gear_probe): a pair at its centre distance turning clear,
    a rack or toothed belt at its pitch, no teeth against a smooth
    surface, nothing in an empty bore. The Atech modules (meshes: a
    motor's shaft) count as shafts. "gear_problems" goes with the motion
    verdict Studio's build takes."""
    import atech_gears
    parts = [{"label": o.Label, "shape": o.Shape, "atech": bool(getattr(o, "AtechRole", None))}
             for o in ends]
    parts += [{"label": o.Label, "shape": None, "mesh": o.Mesh, "atech": True}
              for o in doc.Objects if getattr(o, "AtechRole", None) and hasattr(o, "Mesh")]
    t = time.time()
    try:
        rows, bad, notes = atech_gears.gear_probe(parts)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("gear check could not run: %s" % exc)
        return
    if rows:
        res["gears"] = rows
    res["gears_seconds"] = round(time.time() - t, 3)
    res["gear_problems"] = list(bad)
    res.setdefault("motion_problems", []).extend(bad)
    res.setdefault("problems", []).extend(bad)
    res.setdefault("notes", []).extend(n for n in notes if not n.startswith("gears: "))


def _channels(res, ends, ws):
    """S62: each round channel's wrap angle (atech_geom.channel_wraps, summed
    as the benchmark sums it). A CHANNEL line each; a WARNING for one under
    CHANNEL_HOLD_DEG when the request or a label names a clip, holder,
    cable... - a trough that wraps half way round holds nothing."""
    import atech_geom
    rows = []
    request = _turn_request(ws)
    labels = [o.Label for o in ends if not getattr(o, "AtechRole", None)]
    holding = atech_geom.holds_something(request, labels)
    for o in ends:
        if getattr(o, "AtechRole", None) or o.Label in _IMPORTED:     # R830
            continue
        try:
            found = atech_geom.channel_wraps(o.Shape)
        except Exception as exc:                        # noqa: BLE001
            res["warnings"].append("channel probe could not run on %s: %s"
                                   % (o.Label, exc))
            continue
        for c in found:
            rows.append(dict(c, label=o.Label))
            # a notch through a thin wall (a cable EXIT, span < d/2) is not
            # a channel meant to grip: its line is printed, never warned
            gripping = (c["span"][1] - c["span"][0]) >= 0.5 * c["d_mm"]
            if holding and gripping and c["wrap_deg"] < atech_geom.CHANNEL_HOLD_DEG:
                res["warnings"].append(
                    "%s - under %g deg, so a cable or rod pressed in is not held: "
                    "make the entry slot NARROWER than the %g mm channel (at most "
                    "0.8 x d) so it wraps >= %g deg" % (
                        atech_geom.channel_text(o.Label, c),
                        atech_geom.CHANNEL_HOLD_DEG, c["d_mm"],
                        atech_geom.CHANNEL_HOLD_DEG))
    if rows:
        res["channels"] = rows


WALL_BUDGET_QUALITY_S = 20.0    # R270: the wall probe's time cap in quality mode


def _walls_cached(parts):
    """R270: thin_walls in quality mode - every part probed to the end
    (its verdict fails the check now, so it must not depend on how loaded
    the machine is: MEASURED, the round-1 toy car's 0.27 mm spot was found
    or missed with the 0.5-4 s cap depending on load), each part with its
    own seed and a fixed sample count, and an unchanged part's row taken
    from the workspace cache."""
    import atech_geom
    t0 = time.time()
    per = max(50, int(atech_geom.WALL_SAMPLES / max(1, len(parts))))
    store = atech_geom._pair_store()
    keys, rows, todo = {}, {}, []
    for i, p in enumerate(parts):
        fp = atech_geom.cache_fingerprint(p["shape"]) if store is not None else None
        if fp is not None:
            keys[i] = atech_geom._pair_key("wall", p["label"], fp, "", None, per)
            hit = store["data"].get(keys[i])
            if isinstance(hit, dict):
                store["hits"] += 1
                rows[i] = hit
                continue
        todo.append(i)
    w = atech_geom.thin_walls([parts[i] for i in todo], budget_s=WALL_BUDGET_QUALITY_S,
                              samples=per * max(1, len(todo)), per_part_seed=True) \
        if todo else {"parts": [], "samples": 0, "complete": True}
    got = {r["label"]: r for r in w["parts"]}
    for i in todo:
        r = got.get(parts[i]["label"])
        if r is None:
            continue
        rows[i] = r
        if i in keys and not r.get("partial") and not r.get("skipped"):
            store["data"][keys[i]] = r
            store["dirty"] = True
            store["miss"] = store.get("miss", 0) + 1
    out = [rows[i] for i in range(len(parts)) if i in rows]
    found = [r for r in out if r.get("mm") is not None]
    return {"parts": out, "min": min(found, key=lambda r: r["mm"]) if found else None,
            "samples": sum(r.get("samples") or 0 for r in out),
            "seconds": round(time.time() - t0, 3),
            "complete": bool(w.get("complete")) and len(out) == len(parts),
            "cached": len(parts) - len(todo)}


def _fit_user(res, ws):
    """R1240: put the person's own print results (fit_user.json beside
    model.py, copied there by Studio) in place of the fit table's values
    BEFORE model.py runs, so cad.fit(), cad.d_bore() and
    cad.wheel(flat=True) build with them. res["fit_user"] says which."""
    try:
        import atech_fit
        used = atech_fit.load_user(os.path.join(ws, "fit_user.json"))
        if used:
            res["fit_user"] = {k: {"value": atech_fit.USER[k]["value"],
                                   "profile": atech_fit.USER[k]["profile"]}
                               for k in used}
        else:
            # R1295: results there are, but none for the filament loaded
            try:
                with open(os.path.join(ws, "fit_user.json"), encoding="utf-8") as fh:
                    why = json.load(fh).get("unused")
                if isinstance(why, str) and why:
                    res["fit_user_unused"] = why[:300]
            except (OSError, ValueError, AttributeError):
                pass
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("your print results could not be read: %s" % exc)


def _fit_user_line(res):
    """R1240: one FIT line naming the values that came from the person's
    own prints, or None."""
    fu = res.get("fit_user") or {}
    if not fu and res.get("fit_user_unused"):
        return "FIT " + res["fit_user_unused"]
    if not fu:
        return None
    try:
        import atech_fit
        prof = sorted({v.get("profile") or "" for v in fu.values()})
        return "FIT your own print results are in use (%s): %s" % (
            ", ".join(p for p in prof if p) or "your printer",
            "; ".join("%s %s" % (k, atech_fit.text(k)) for k in sorted(fu)))
    except Exception:                                   # noqa: BLE001
        return None


#: R1250: the time the print check may take over all parts (seconds)
PRINT_BUDGET_S = 6.0


def _printability(res, ends):
    """R1250: how each printed part lies on the bed (atech_print): the side
    that goes down, its first layer, the faces that hang over air. One
    PRINT line per part; a first layer that will not hold (a knife edge,
    no flat side) is a WARNING. Never a problem: the numbers are measured,
    the verdict is the person's. Rows go in res["printability"] for the
    print papers."""
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _judged(o)]
    if not parts:
        return
    try:
        import atech_print
        rows = atech_print.reports(parts, budget_s=PRINT_BUDGET_S)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("print check could not run: %s" % exc)
        return
    res["printability"] = rows
    for r in rows:
        for level, text in r.get("flags") or []:
            if level == "warning":
                res["warnings"].append("%s: %s" % (r["label"], text))


def _motor_shafts(doc):
    """R1260: [{"label", "tip", "axis"}] of every dc_motor in the document:
    the shaft's tip (the middle of the mesh points furthest along its
    working face) and its direction out of the gearbox, in the world."""
    out = []
    try:
        import atech_cad
    except Exception:                                   # noqa: BLE001
        return out
    for o in doc.Objects:
        if getattr(o, "AtechModule", None) != "dc_motor":
            continue
        try:
            s = atech_cad.motor_shaft(o)                # the kit's own measurement
            out.append({"label": o.Label, "tip": tuple(s["tip"]), "axis": tuple(s["axis"]),
                        "flat": tuple(s["flat"])})
        except Exception:                               # noqa: BLE001
            continue
    return out


def _shaft_fits(res, doc, ends):
    """R1260: the fit of every shaft in a bore (atech_fitcheck): each DC
    motor's D-shaft in the printed bore it sits in, and each printed pin in
    a printed hole, with the clearance left once the hole has shrunk in
    printing and the class that is. FIT lines; a ROUND bore gripping a
    motor's shaft is a WARNING (no key: friction only). Never a problem."""
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _judged(o)]
    if not parts:
        return
    try:
        import atech_fitcheck
        motors = _motor_shafts(doc)
        mrows = atech_fitcheck.motor_fits(parts, motors) if motors else []
        prows = atech_fitcheck.pin_fits(parts)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("fit check could not run: %s" % exc)
        return
    if not mrows and not prows:
        return
    res["fits"] = {"motors": mrows, "pins": prows}
    for r in mrows:
        if r["level"] == "warning":
            res["warnings"].append(r["text"])
        elif r["level"] == "note":
            res.setdefault("notes", []).append(r["text"])


#: R1295: the most assumed sizes the MEASURE line names
MEASURE_MAX = 6


def _measure_marks(res, code):
    """R1295 (TRAPS R41, Gustav's rule "a dimension you have not measured
    is not a dimension"): the sizes model.py itself marks as assumed, in a
    comment `# MEASURE: <what>, assumed <value>`. res["measure"] lists
    them; ./check prints one MEASURE line so the reply cannot forget them.
    Never a problem."""
    import io
    import re
    import tokenize
    found = []
    try:
        # real comments only: a "#" inside a string is not one
        comments = [(t.string, t.line) for t in
                    tokenize.generate_tokens(io.StringIO(code or "").readline)
                    if t.type == tokenize.COMMENT]
    except (tokenize.TokenError, SyntaxError, IndentationError):
        comments = []
    for text, src in comments:
        # MEASURE in capitals, or "measure:" with its colon in any case
        m = re.search(r"\bMEASURE\b\s*:?\s*(.*)|\b[Mm]easure\s*:\s*(.*)", text)
        if m:
            said = " ".join((m.group(1) or m.group(2) or "").split())[:90] \
                or src.split("#", 1)[0].strip()[:90]
            if said and said not in found:
                found.append(said)
    if found:
        res["measure"] = found


def _strength(res, doc, ws):
    """R1500: the strength cases model.py declared (atech_fea.case), the
    last stage: after the port check, the scorecard and the picture.
    Never a problem or a warning - one NOTE STRENGTH line per case, in
    the agent's ./check only. res["strength"]: the result dicts.

    Studio's build (ATECH_CHECK_OUT): the cache only, no line, but
    .atech_strength/strength.json is rewritten so the pack never shows
    numbers of another shape. A failed check: "not measured: fix the
    problems first", nothing started, strength.json left as it was (a
    build that did not finish never gets here: _emit drops the results).
    Otherwise run within the agent's patience less atech_fea.RESERVE_S."""
    try:
        import atech_fea
    except ImportError:
        return
    try:
        declared = atech_fea.cases()
    except Exception:                                   # noqa: BLE001
        return
    if not declared:
        return
    t0 = time.time()
    res["strength_started"] = round(t0, 3)
    try:
        downs = {r.get("label"): r.get("down") for r in res.get("printability") or []
                 if isinstance(r, dict) and r.get("down")}
        if os.environ.get("ATECH_CHECK_OUT"):
            res["strength"] = atech_fea.run_cases(doc, ws, studio=True, downs=downs)
            return
        if res.get("problems"):
            got = [atech_fea._not_measured(c, "problems") for c in declared]
        else:
            pat = _patience()
            deadline = (pat[0] + pat[1] - atech_fea.RESERVE_S) if pat else None
            got = atech_fea.run_cases(doc, ws, deadline=deadline, downs=downs)
        res["strength"] = got
        for r in got:
            res["notes"].append(atech_fea.line(r))
    except Exception as exc:                            # noqa: BLE001
        res["notes"].append("STRENGTH: CANNOT DETERMINE. The strength check itself "
                            "failed: %s" % (str(exc).strip()[:200] or type(exc).__name__))
    finally:
        res["strength_seconds"] = round(time.time() - t0, 2)


def _measure_line(res):
    """The MEASURE line, or None."""
    got = res.get("measure") or []
    if not got:
        return None
    more = len(got) - MEASURE_MAX
    return ("MEASURE %d size%s in model.py %s assumed, not measured - say so in the "
            "reply: %s%s" % (len(got), "" if len(got) == 1 else "s",
                             "is" if len(got) == 1 else "are",
                             "; ".join(got[:MEASURE_MAX]),
                             " (and %d more)" % more if more > 0 else ""))


def _fit_lines(res):
    """R1260: the FIT lines (a row already said as a WARNING or a NOTE is
    not said twice), or []."""
    fits = res.get("fits") or {}
    try:
        import atech_fitcheck
        return atech_fitcheck.lines(
            [r for r in fits.get("motors") or [] if r.get("level") == "info"],
            fits.get("pins") or [])
    except Exception:                                   # noqa: BLE001
        return []


def _print_part_lines(res):
    """R1250: the PRINT line of each part, or []."""
    try:
        import atech_print
        return [atech_print.line(r) for r in res.get("printability") or []]
    except Exception:                                   # noqa: BLE001
        return []


def _walls(res, ends, ws=None):
    """R154: the thinnest wall the sampled probe measured; a WARNING below
    atech_geom.WALL_FLOOR_MM, never a failure (it is an estimate). R194:
    each part's side walls as measured (normal to the wall), next to
    intent.json "wall_mm" - a NOTE when they differ, so the reply quotes
    the measured number."""
    import atech_geom
    parts = [{"label": o.Label, "shape": o.Shape} for o in ends if _judged(o)]
    if not parts:
        return
    try:
        # R270: a PROBLEM now, so the sampled probe gets the time to finish
        # (0.5 s hit its cap on every round-1 shell: which part was probed,
        # and so the verdict, changed with the machine's load)
        w = _walls_cached(parts) if _quality() else atech_geom.thin_walls(parts)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("wall probe could not run: %s" % exc)
        return
    res["walls"] = w
    intent, _bad = atech_geom.read_intent(ws) if ws else (None, [])
    want = (intent or {}).get("wall_mm") if isinstance(intent, dict) else None
    try:
        want = None if want is None or isinstance(want, bool) else float(want)
    except (TypeError, ValueError):
        want = None
    if want is not None:
        w["wall_mm"] = want
        for p in w.get("parts") or []:
            sd = p.get("side")
            if sd and abs(sd["mm"] - want) > max(0.1, 0.05 * want):
                res.setdefault("notes", []).append(
                    "%s: its side walls measure %.2f mm (%.2f .. %.2f, normal to the "
                    "wall), not the %g mm intent.json wall_mm - a NOTE, not a failure: "
                    "in your reply give the measured thickness, not %g" % (
                        p["label"], sd["mm"], sd["lo"], sd["hi"], want, want))
    m = w.get("min")
    bad = []
    if _quality():
        # R270: a confirmed spot under WALL_PROBLEM_MM fails
        try:
            bad, thin = atech_geom.thin_wall_problems(
                w, {o.Label: o.Shape for o in ends if _judged(o)})
        except Exception as exc:                        # noqa: BLE001
            res["warnings"].append("exact wall re-measure could not run: %s" % exc)
            bad, thin = [], []
        if thin:
            w["thin"] = thin
        res.setdefault("problems", []).extend(bad)
    if m is not None and m["mm"] < atech_geom.WALL_FLOOR_MM and not bad:
        res["warnings"].append(
            "%s: a wall only %.2f mm thick near (%s) - below %.1f mm (2 x a 0.4 mm "
            "FDM nozzle), it prints weak or not at all; thicken it or move the "
            "cut that thins it" % (m["label"], m["mm"],
                                   ", ".join("%.1f" % v for v in m["at"]),
                                   atech_geom.WALL_FLOOR_MM))


def _atech_report(doc, seeded):
    """The Atech board and seated modules as data Studio can replay with the
    library in its own document (PRD R92): meshes have no BREP."""
    board = None
    mods = []
    for o in doc.Objects:
        role = getattr(o, "AtechRole", None)
        if role == "board" and board is None:
            board = {"label": o.Label, "name": o.Name, "seeded": o.Name in seeded,
                     "placement": placement_list(o.Placement)}
        elif role == "module":
            m = {"module": str(getattr(o, "AtechModule", "")),
                 "ports": [int(p) for p in (getattr(o, "AtechPorts", ()) or ())],
                 "label": o.Label, "name": o.Name,
                 "seeded": o.Name in seeded}
            if getattr(o, "AtechJoint", None) == "cable":
                # R222: placed, not seated - Studio replays it where it
                # stands and marks its cables (results, by label) again
                m["joint"] = "cable"
                m["placement"] = placement_list(o.Placement)
                m["cables"] = [{"label": q.Label, "port": int(q.AtechCablePort),
                                "length": float(q.AtechCableLength)}
                               for q in doc.Objects
                               if getattr(q, "AtechCableModule", None) == o.Name]
            mods.append(m)
    if board is None and not mods:
        return None
    return {"board": board, "modules": mods}


def _explain_error(res, code):
    """The failing model.py line with context, for the agent (PRD S13)."""
    el = res.get("error_lines") or []
    if el:
        res["error_context"] = _source_context(code, el[-1]["line"])
        _say("ERROR model.py line %d: %s" % (el[-1]["line"], el[-1]["code"]))
        _say(res["error_context"])
    err = (res.get("error") or "").strip().splitlines()
    if err:
        _say("ERROR " + err[-1])


def _plan_layout(ws, doc, ends):
    """R1740: the plan's things as the objects model.py built:
    {"plan", "order" (ids), "parts": {plan part id: [objects]}, "modules":
    {plan module id: object}, "board": object or None, "extra": [objects
    the plan does not list]}; None without a plan.json."""
    try:
        import p2p_plan
        plan = p2p_plan.load(ws)
    except ImportError:
        return None
    if plan is None:
        return None
    plan = p2p_plan.with_power(plan)
    designed = [o for o in ends if _designed(o)]
    parts, used = {}, set()
    by_label = {}
    for o in designed:
        by_label.setdefault(o.Label, []).append(o)
    # R1789: which body is which part is p2p_plan's to say (a bought part
    # is often labelled by its id: "Caster_Ball" for "Caster ball (16 mm
    # steel ball)")
    for pid, labels in p2p_plan.bodies_of_parts(plan, list(by_label)).items():
        hit = [o for lab in labels for o in by_label[lab]]
        used.update(o.Name for o in hit)
        parts[pid] = hit
    board, mods, taken = None, {}, set()
    doc_mods = []
    for o in doc.Objects:
        role = getattr(o, "AtechRole", None)
        if role == "board" and board is None:
            board = o
        elif role == "module":
            doc_mods.append(o)
    # the object labelled with the module's id is that module (the hw.*
    # calls label what they place); else the one of its kind on its ports
    for by_label in (True, False):
        for m in plan["modules"]:
            if m["id"] in mods:
                continue
            for o in doc_mods:
                if o.Name in taken or str(getattr(o, "AtechModule", "")) != m["module"]:
                    continue
                ports = sorted(int(x) for x in (getattr(o, "AtechPorts", ()) or ()))
                if (o.Label == m["id"]) if by_label else (ports == sorted(m["ports"])):
                    mods[m["id"]] = o
                    taken.add(o.Name)
                    break
    return {"plan": plan, "order": p2p_plan.full_order(plan), "parts": parts,
            "modules": mods, "board": board,
            "extra": [o for o in designed if o.Name not in used]}


def _plan_fitted_after(layout):
    """R1740: {module object Name: [labels fitted after it]} from the plan's
    order of assembly: the parts that come after the module, and the bodies
    the plan does not list (a grille, a lens, the screws: added last). This
    takes the place of intent.json's "fitted_after", which the agent wrote
    itself: a part is out of a module's way only when the plan fits it
    later - and then atech_assembly asks whether it can still go on."""
    order = layout["order"]
    pos = {x: i for i, x in enumerate(order)}
    out = {}
    for mid, o in layout["modules"].items():
        after = []
        for pid, objs in layout["parts"].items():
            if pos.get(pid, 10 ** 6) > pos.get(mid, -1):
                after += [x.Label for x in objs]
        after += [x.Label for x in layout["extra"]]
        out[o.Name] = sorted(set(after))
    return out


ASSEMBLY_OFF_ENV = "ATECH_ASSEMBLY_OFF"


def _assembly(res, ws, doc, ends):
    """R1740: can the product be put together in the plan's order
    (atech_assembly.check_order)? Each printed part and the board need a
    straight direction to come in from, clear of what is already in place.
    A part with no way in is a PROBLEM; one that was not checked (out of
    time, a joint that is not a straight move) is a NOTE and never a pass.
    Not in the form stage (the bodies are still solid) and not without a
    plan. res["assembly"]: the rows."""
    if os.environ.get(ASSEMBLY_OFF_ENV):
        return
    try:
        import atech_assembly
        import atech_geom
        import p2p_plan
    except ImportError:
        return
    t = time.time()
    try:
        layout = _plan_layout(ws, doc, ends)
        if layout is None or p2p_plan.stage(ws) == "form":
            return
        plan = layout["plan"]

        def tris(o):
            try:
                if o.TypeId == "Mesh::Feature":
                    return atech_geom._mesh_triangles(o.Mesh)
                return atech_geom._tess(o.Shape)[1]
            except Exception:                           # noqa: BLE001
                return None
        bodies, order = {}, []
        for x in layout["order"]:
            if x == p2p_plan.BOARD_ID:
                if layout["board"] is not None:
                    bodies[x] = {"label": "the board", "T": tris(layout["board"]),
                                 "kind": "board", "move": True}
                    order.append(x)
            elif x in layout["modules"]:
                o = layout["modules"][x]
                rec = next((m for m in plan["modules"] if m["id"] == x), {})
                bodies[x] = {"label": o.Label, "T": tris(o), "kind": "module",
                             "move": False,
                             # R1762: a cabled module sits in the part that
                             # holds it and comes in with that part
                             "with": rec.get("part") if rec.get("link") == "cable"
                             else None}
                ax = getattr(o, "AtechSlideAxis", None)
                if ax is not None and float(getattr(o, "AtechSlideOut", 0.0) or 0.0) > 0:
                    bodies[x]["slide"] = (float(ax.x), float(ax.y), float(ax.z))
                order.append(x)
            else:
                for k, o in enumerate(layout["parts"].get(x, [])):
                    bid = x if k == 0 else "%s#%d" % (x, k + 1)
                    bodies[bid] = {"label": o.Label, "T": tris(o), "kind": "part",
                                   "move": True, "plan_id": x}
                    order.append(bid)
        # R1789: what the plan does not place is put where it can go on
        # (a lens, a ball in its socket); the fasteners go in last, along
        # their own length (atech_steps)
        for o in layout["extra"]:
            if not atech_assembly.FASTENER.search(o.Label):
                bodies["+" + o.Label] = {"label": o.Label, "T": tris(o), "kind": "part",
                                         "move": True, "late": True}
        joints = []
        for a, b, kind in p2p_plan.edges(plan):
            for ia in [i for i in order if bodies[i].get("plan_id", i) == a]:
                for ib in [i for i in order if bodies[i].get("plan_id", i) == b]:
                    joints.append((ia, ib, kind))
        got = atech_assembly.resolve(bodies, order, joints)
        rows = got["rows"]
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("the assembly check could not run: %s" % exc)
        return
    res["assembly"] = [{k: v for k, v in r.items() if k != "all"} for r in rows]
    res["assembly_order"] = [
        dict(e, kind=bodies[e["id"]]["kind"], part=bodies[e["id"]].get("plan_id"),
             late=bool(bodies[e["id"]].get("late"))) for e in got["seq"]]
    res["assembly_seconds"] = round(time.time() - t, 2)
    for r in rows:
        if r.get("late"):
            continue                    # a detail the plan does not place never fails it
        if r.get("ok") is False:
            res["problems"].append(atech_assembly.sentence(r))
        elif r.get("ok") is None:
            res["notes"].append(atech_assembly.sentence(r))
    try:
        _plan_order_sync(res, ws, plan, layout["order"], rows)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("plan.json could not follow the order of assembly: %s" % exc)


def _plan_order_sync(res, ws, plan, was, rows):
    """R1789: plan.json's order of assembly follows the one the build can
    be put together in (atech_assembly.settle), as its ports follow the
    cables (_plan_sync). The papers, the step pictures and the video read
    the order from the plan or from this check; a plan that still said
    the cap goes on before the shell it is held in would have the papers
    say one thing and the video another. Only when a part was moved, every
    part has its way in, and the plan stays sound; and only the parts
    that were moved change their place in it.
    res["plan_order"]: the ids as they are now, when the plan was written."""
    import p2p_plan
    listed = [r for r in rows if not r.get("late")]     # a detail fails nothing
    moved = [r for r in listed if r.get("moved")]
    if not moved or any(r.get("ok") is False or (
            r.get("ok") is None and "not checked" in (r.get("why") or "")) for r in listed):
        return                          # (an order that ran out of time is not one to keep)
    # the plan's order with only what was moved in another place: each
    # moved part just before what follows it in the settled order. (The
    # settled order also lists a module on a cable with the part it sits
    # in, wherever the plan has it; that is how the steps show it, and
    # no reason to rewrite the plan. model.py cuts a part for the modules
    # the plan fits after it - hw.clear - so the less the order changes,
    # the less the next build does.)
    settled, pid_of = [], {}
    for e in res.get("assembly_order") or []:
        pid = e.get("part") or (None if e.get("late") else e["id"])
        pid_of[e["id"]] = pid
        if pid and pid not in settled:
            settled.append(pid)
    went = []
    for r in moved:
        pid = pid_of.get(r["id"])
        if pid and pid in was and pid not in went:
            went.append(pid)
    new = [x for x in was if x not in went]
    for pid in sorted(went, key=settled.index, reverse=True):
        after = settled[settled.index(pid) + 1:]
        nxt = next((y for y in after if y in new), None)
        new.insert(new.index(nxt) if nxt is not None else len(new), pid)
    if new == list(was):
        return
    stored = p2p_plan.load(ws)
    if stored is None:
        return
    # the list keeps its members: what the plan left to be implied (the
    # USB-C module, also when the plan names it as a module) stays unlisted
    had = list(stored["assembly"])
    changed = dict(stored, assembly=[x for x in new if x in had])
    if sorted(changed["assembly"]) != sorted(had) or changed["assembly"] == had \
            or p2p_plan.errors(p2p_plan.with_power(changed)):
        return
    p2p_plan.save(changed, ws)
    res["plan_order"] = list(changed["assembly"])
    res["notes"].append(
        "PLAN: plan.json's order of assembly now has %s where the build lets "
        "%s go on (the ASSEMBLY lines say why)." % (
            ", ".join(sorted({r["label"] for r in moved})),
            "it" if len(moved) == 1 else "them"))


#: R1741: what stays a problem in the FORM stage. The bodies are still solid
#: there and nothing is hollowed, split, opened or fastened yet, so the board
#: lies inside material, every sensor is sealed in and no part is held: those
#: findings are the next stage's work, said as notes. What must already be
#: right: the script runs, the plan's hardware is in place on its ports, each
#: cable reaches, the user's numbers, and sound solids.
FORM_KEEPS = ("PLAN:", "CABLE:", "ELECTRICAL:")
FORM_KEEPS_WORDS = ("port_rule FAIL", "shape is INVALID", "shape is INSIDE OUT",
                    ": no solid")
FORM_LATER = "NEXT STAGE (not a fault of the form): "


def _form_stage(res, ws):
    """R1741: in the form stage, the findings that belong to the next stage
    leave the problems and are said as notes (res["later"] lists them)."""
    try:
        import p2p_plan
        if p2p_plan.stage(ws) != "form":
            return
    except ImportError:
        return
    intent = set(res.get("intent_problems") or [])
    keep, later = [], []
    for p in res.get("problems") or []:
        if p in intent or p.startswith(FORM_KEEPS) or \
                any(w in p for w in FORM_KEEPS_WORDS):
            keep.append(p)
        else:
            later.append(p)
    if not later:
        return
    res["problems"] = keep
    res["later"] = later
    res["notes"].append(
        "FORM STAGE: %d finding%s about the shell, the openings and what holds "
        "the hardware %s left for the next stage (the bodies are still solid): "
        "they do not fail this stage. check_report.txt lists them."
        % (len(later), "" if len(later) == 1 else "s",
           "is" if len(later) == 1 else "are"))
    res["notes"].extend(FORM_LATER + p for p in later)


def _plan_gates(res, ws):
    """R1743: for a product with a plan, two findings that were warnings
    are problems, because the product then does not work as planned:

    - a part on a motor's D-shaft whose bore is round, has two flats, or
      has its flat turned away from the shaft's: it slips or does not go on
      (atech_fitcheck's rows; measured before on the examples: 9 round
      bores on motor shafts, all true);
    - an error of the electrical rules (atech_electrical.rules): nothing
      powers the board, a port used twice, a module the firmware cannot
      drive there.

    Without a plan.json nothing changes (an older chat, a shipped
    example). In the form stage the shaft fits are left to the next stage
    (no bore is cut yet); the electrical errors hold from the start.
    res["plan_gates"]: the problems added."""
    try:
        import p2p_plan
        plan = p2p_plan.load(ws)
    except ImportError:
        return
    if plan is None or plan.get("mode") != "product":
        return
    added = []
    try:
        if p2p_plan.stage(ws) != "form":
            for r in ((res.get("fits") or {}).get("motors") or []):
                kind, level = r.get("kind"), r.get("level")
                bad = (kind == "round" and level == "warning") or kind == "flats" or \
                    (kind == "dbore" and level == "note" and r.get("flat_off_deg") is not None
                     and "turned" in (r.get("text") or ""))
                if bad:
                    text = "SHAFT: " + r["text"]
                    added.append(text)
                    # said once: as the problem, not also as a warning or note
                    for box in ("warnings", "notes"):
                        res[box] = [x for x in res.get(box) or [] if x != r["text"]]
        at = res.get("atech") or {}
        if at.get("modules"):
            import atech_electrical
            report = atech_electrical.analyse(at, firmware=res.get("firmware"))
            for rule in report.get("rules") or []:
                if rule.get("level") == "error":
                    fix = (rule.get("fix") or "").strip()
                    added.append("ELECTRICAL: %s%s" % (
                        (rule.get("text") or "").strip(), " " + fix if fix else ""))
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("the plan's gates could not run: %s" % exc)
        return
    if added:
        res["plan_gates"] = added
        res["problems"].extend(added)


def _plan_sync(res, ws):
    """R1749: plan.json follows the ports model.py cabled its modules
    from. hw.mount takes the free port a ribbon reaches best, which the
    plan could not know when it gave each module a port; everything that
    reads the plan after this (the order of assembly, the papers, the
    firmware's modules) then says what is built. Only cabled modules
    move, and only when the plan stays sound; a plugged-in module on
    another port than planned is left for compare to fail.
    res["plan_ports"]: [(id, planned, built)] when the plan was written."""
    try:
        import p2p_plan
        plan = p2p_plan.load(ws)
        if plan is None or plan.get("mode") != "product":
            return
        built = {"modules": [m for m in (res.get("atech") or {}).get("modules") or []
                             if not m.get("seeded")]}
        new, changes = p2p_plan.sync_ports(plan, built)
        if not changes or p2p_plan.errors(p2p_plan.with_power(new)):
            return
        p2p_plan.save(new, ws)
        res["plan_ports"] = [list(c) for c in changes]
        res["notes"].append(
            "PLAN: plan.json now has %s (where model.py cabled %s; hw.mount takes the "
            "free port a ribbon reaches best)." % (
                ", ".join("%s on port %s" % (i, "+".join(map(str, b)))
                          for i, _a, b in changes),
                "it" if len(changes) == 1 else "them"))
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("plan.json could not follow the build's ports: %s" % exc)


def _plan(res, ws, ends):
    """R1721: the build against the product plan (plan.json in the chat
    folder, p2p_plan.compare): a planned module that is missing or on
    other ports, a module the plan does not have, a planned printed part
    with no body, and a ribbon longer than the stock cable reaches are
    PROBLEMS. In the first stage of a design (p2p_plan.stage == "form")
    the printed parts are still to come: a missing one is a NOTE there.
    No plan.json: nothing is compared (an older chat, a hand-made
    project). res["plan"]: {"problems", "notes", "stage"}."""
    try:
        import p2p_plan
    except ImportError:
        return
    try:
        plan = p2p_plan.load(ws)
        if plan is None:
            return
        plan = p2p_plan.with_power(plan)        # the USB-C module is implied
        st = p2p_plan.stage(ws)
        # a plan the agent rewrote must still be a sound plan
        bad = ["PLAN: %s%s" % (e["text"], " " + e["fix"] if e["fix"] else "")
               for e in p2p_plan.errors(plan)]
        built = {"modules": [m for m in (res.get("atech") or {}).get("modules") or []
                             if not m.get("seeded")],
                 "parts": [o.Label for o in ends if _designed(o)]}
        probs, notes = p2p_plan.compare(plan, built, parts_to_come=(st == "form"))
        probs = bad + probs
        notes = list(notes) + p2p_plan.held_notes(plan)     # R1785
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("the plan could not be compared: %s" % exc)
        return
    res["plan"] = {"problems": probs, "notes": notes, "stage": st}
    res["problems"].extend(probs)
    res["notes"].extend(notes)


def _atech_port_check(doc, res):
    """When model.py seated Atech modules, run the library's own check once
    (it is slow, so it lives here and in Studio, not in model.py - PRD S22)."""
    ap = sys.modules.get("atech_ports")
    if ap is None:
        return
    mods = [o for o in doc.Objects if getattr(o, "AtechRole", None) == "module"]
    if not mods:
        return
    t = time.time()
    fitted = _fitted_after(doc, res)
    layout = None
    try:
        ends = res.get("_ends") or []
        layout = _plan_layout(os.path.dirname(res["script"]), doc, ends)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("the plan's order could not be read: %s" % exc)
    kw = {}
    if fitted and layout is None:
        import inspect
        try:
            takes = "fitted_after" in inspect.signature(ap.check).parameters
        except (TypeError, ValueError):
            takes = False
        if takes:
            kw["fitted_after"] = fitted
        else:
            res["warnings"].append(
                "intent.json fitted_after is not known to this Atech library: "
                "the slide paths were checked with those parts in place")
    try:
        if layout is not None:
            # R1740: with a plan, what is out of a module's way is what the
            # plan fits after it - per module, not one list the agent wrote
            per = _plan_fitted_after(layout)
            res["fitted_after_plan"] = {
                (doc.getObject(n).Label if doc.getObject(n) is not None else n): v
                for n, v in per.items()}
            verdicts = {}
            planned = set(per)
            for name, after in per.items():
                verdicts.update(ap.check(doc, only=[name], fitted_after=after))
            rest = [o.Name for o in mods if o.Name not in planned]
            if rest:
                verdicts.update(ap.check(doc, only=rest))
        else:
            verdicts = ap.check(doc, **kw)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("Atech port check could not run: %s" % exc)
        return
    res["atech_check"] = {}
    for name, checks in verdicts.items():
        o = doc.getObject(name)
        label = o.Label if o is not None else name
        res["atech_check"][label] = {k: v.get("verdict") for k, v in checks.items()}
        for k, v in checks.items():
            if v.get("verdict") == getattr(ap, "FAIL", "FAIL"):
                # R222: the reason when the library gives one ("the board
                # or the module moved after its cable was made")
                why = v.get("why") if isinstance(v.get("why"), str) else ""
                if k == "port_rule" and label in _SEEDED_MODULES:
                    # the user's own module, which the build may not move:
                    # say it, but it is not this build's failure
                    res["warnings"].append(
                        "Atech %s (the user's module): %s - only the user can "
                        "move it (Atech modules); say so in the reply" % (label, why))
                    continue
                res.setdefault("problems", []).append(
                    "Atech %s: %s FAIL%s" % (label, k, ": " + why if why else ""))
    res["atech_check_seconds"] = round(time.time() - t, 2)


def _firmware(res, ws):
    """The firmware half of an Atech build (atech_firmware, the Atech SDK's
    catalog): the project.yaml modules block of what model.py placed, every
    port the SDK would refuse, and ws/project.yaml against the build.
    Warnings, never problems: a port the SDK refuses is also a port_rule
    FAIL of the Atech port check when the port rules forbid it (8, 12);
    the rest is firmware advice the agent can act on."""
    mods = (res.get("atech") or {}).get("modules") or []
    if not mods:
        return
    try:
        import atech_firmware
        fw = atech_firmware.report(mods, ws)
    except Exception as exc:                            # noqa: BLE001
        res["warnings"].append("firmware check could not run: %s" % exc)
        return
    if not fw:
        return
    res["firmware"] = fw
    for line in fw["issues"]:
        res["warnings"].append("FIRMWARE %s" % line)
    for line in fw["project"]:
        res["warnings"].append("FIRMWARE %s" % line)
    if not fw["project_found"]:
        res["warnings"].append(
            "FIRMWARE no project.yaml: write %s with the modules block "
            "./check prints and a code: block that makes the product work "
            "(reference/%s)" % (atech_firmware.PROJECT, atech_firmware.REFERENCE))


def _wiring_mod():
    """atech_wiring (R960), or None when it cannot be imported: the ATECH
    lines then print as before."""
    try:
        import atech_wiring
        return atech_wiring
    except Exception:                                   # noqa: BLE001
        return None


def _wiring(res):
    """R960: the wiring notes of an Atech build (a robot arm's 12 V rail, a
    stepper's own supply): NOTES, never warnings or problems - the agent
    cannot settle them, the user can. Adds nothing else to res."""
    at = res.get("atech") or {}
    if not at.get("modules"):
        return
    w = _wiring_mod()
    if w is None:
        return
    try:
        res.setdefault("notes", []).extend(w.notes(at))
    except Exception as exc:                            # noqa: BLE001
        res.setdefault("notes", []).append("wiring could not be worked out: %s" % exc)


#: the files of .atech_strength/ that describe ONE build (the cache/ folder
#: is keyed by the shape and stays)
RESULT_FILES = ("strength.json", "vehicle.json")


def _drop_results(script):
    """A build that did not finish (model.py raised or timed out, built
    nothing, touched the user's objects, could not be read): the strength
    and vehicle results of an earlier build are removed, with the strength
    pictures, so the product pack never shows numbers of an older shape.
    Never through a link; never raises."""
    try:
        if not script:
            return
        d = os.path.join(os.path.dirname(os.path.abspath(script)), ".atech_strength")
        if os.path.islink(d) or not os.path.isdir(d):
            return
        for n in os.listdir(d):
            if n in RESULT_FILES or n.endswith(".png"):
                p = os.path.join(d, n)
                if os.path.islink(p) or os.path.isfile(p):
                    os.unlink(p)
    except Exception:                                   # noqa: BLE001
        pass


def _vehicle(res, doc, ends, ws):
    """R1510: a product on driven wheels (a DC motor's shaft in a printed
    wheel that stands on the ground): its speed, the slopes it tips over
    on, its climb (atech_mech.vehicle_from). One VEHICLE note (the agent's
    ./check; Studio shows no notes), res["vehicle"], and
    .atech_strength/vehicle.json for the pack, written on every build and
    removed when the build is no vehicle. Never a problem or a warning."""
    v, t_v = None, time.time()
    try:
        motors = _motor_shafts(doc)
        rows = ((res.get("fits") or {}).get("motors") or []) if motors else []
        if rows:
            import atech_geom
            import atech_mech
            import p2p_print
            wheel_parts = {}
            for r in rows:
                wheel_parts.setdefault(r["motor"], []).append(r["part"])
            shapes = {o.Label: o.Shape for o in ends}
            shapes.update({o.Label: o.Mesh for o in doc.Objects
                           if o.TypeId == "Mesh::Feature" and getattr(o, "AtechRole", None)})
            vols = {f.get("label"): f.get("volume_mm3") for f in res.get("objects") or ()}
            grams = {o.Label: p2p_print.print_grams(
                (vols.get(o.Label) if vols.get(o.Label) is not None else o.Shape.Volume)
                / 1000.0, o.Shape.Area) for o in ends if _judged(o)}   # the pack's rule

            def points(s):
                if not hasattr(s, "tessellate"):
                    return [(p.x, p.y, p.z) for p in s.Points]
                try:
                    return atech_geom._tess(s)[0]          # cached by the other checks
                except Exception:                       # noqa: BLE001
                    # R129: a face of hundreds of holes takes seconds: its corners
                    return [(x.X, x.Y, x.Z) for x in s.Vertexes]
            v = atech_mech.vehicle_from(shapes, motors, grams, wheel_parts, points=points)
        if v is not None:
            res["vehicle"] = v
            res["vehicle_seconds"] = round(time.time() - t_v, 3)
            res.setdefault("notes", []).append(atech_mech.vehicle_line(v))
    except Exception as exc:                            # noqa: BLE001
        res.setdefault("notes", []).append("VEHICLE: could not be worked out: %s" % exc)
        v = None
    try:
        # never through a link planted in the workspace (build._unlink_link):
        # the folder must be a real one, the temp file is made O_NOFOLLOW,
        # and a link at vehicle.json is replaced, not followed
        d = os.path.join(ws, ".atech_strength")
        p = os.path.join(d, "vehicle.json")
        if os.path.islink(d) or (os.path.lexists(d) and not os.path.isdir(d)):
            return
        if v is None:
            if os.path.lexists(p) and not os.path.isdir(p):
                os.unlink(p)
            return
        data = json.dumps({"version": 1, "vehicle": v}, indent=1)
        os.makedirs(d, exist_ok=True)
        tmp = p + ".tmp"
        if os.path.lexists(tmp):
            os.unlink(tmp)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0), 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, p)
    except Exception:                                   # noqa: BLE001
        pass                                            # never stops the build


def _electrical_line(at, fw=None):
    """R1006: one ELECTRICAL line (atech_electrical's rule-check counts and
    the 5 V budget). Information only: it changes no verdict."""
    try:
        import atech_electrical
        return atech_electrical.check_line(atech_electrical.analyse(at, firmware=fw))
    except Exception:                                   # noqa: BLE001
        return None


def _brief_lines(res, at):
    """R1110: BRIEF lines - the workspace's brief.json (the user's request
    read into acceptance criteria, p2p_brief) against this build.
    Information only: it changes no verdict. No brief: no lines."""
    try:
        ws = os.path.dirname(res.get("script") or "") or os.getcwd()
        import p2p_brief
        b = p2p_brief.load(ws)
        if not b:
            return []
        import p2p_accept
        errors = None
        if at.get("modules"):
            try:
                import atech_electrical
                r = atech_electrical.analyse(at, firmware=res.get("firmware"))
                errors = sum(x["level"] == "error" for x in r["rules"])
            except Exception:                           # noqa: BLE001
                errors = None
        else:
            errors = 0
        facts = p2p_accept.facts_from_check(res, ws, errors)
        return p2p_accept.lines(p2p_accept.check(b, facts))
    except Exception:                                   # noqa: BLE001
        return []


def _print_line(res):
    """R1120: one PRINT line - which Bambu printers take every part laid
    flat, plates, rough grams and time (p2p_print). Information only."""
    try:
        import p2p_print
        import p2p_brief
        ws = os.path.dirname(res.get("script") or "") or os.getcwd()
        plan = p2p_print.plan(p2p_print.parts_from_check(res), p2p_brief.load(ws))
        return p2p_print.check_line(plan)
    except Exception:                                   # noqa: BLE001
        return None


def _fitted_after(doc, res):
    """R137: intent.json "fitted_after" -> the Labels of model.py's parts it
    names (end caps, a lid fitted after the modules). S50: a name model.py
    has not built is a NOTE while there is no such part - the draft writes
    intent.json with the caps it will add next (4/4 Atech first checks
    failed on that) - and "fitted_after_missing". In Studio's own build
    (ATECH_CHECK_OUT) it stays a problem, so the turn fails if the part
    never appears. Never silently dropped."""
    import atech_geom
    intent, _bad = atech_geom.read_intent(os.path.dirname(res["script"]))
    want = (intent or {}).get("fitted_after")
    if want is None:
        return []
    if isinstance(want, str):
        want = [want]
    if not isinstance(want, list) or not all(isinstance(x, str) for x in want):
        res.setdefault("problems", []).append(
            'intent.json fitted_after must be a list of part labels, e.g. '
            '["End_Cap_L", "End_Cap_R"]')
        return []
    parts = {}
    for o in doc.Objects:
        if getattr(o, "AtechRole", None) or not hasattr(o, "Shape"):
            continue
        parts[o.Name] = o.Label
        parts.setdefault(o.Label, o.Label)
    out, missing = [], []
    for name in want:
        if name in parts:
            if parts[name] not in out:
                out.append(parts[name])
        else:
            missing.append(name)
    screws = [n for n in missing if re.match(r"screw", n, re.I)]
    if screws:
        # R270: a screw named in fitted_after but never built is a missing
        # fastener, not a part still to come - it fails in ./check too
        res.setdefault("problems", []).append(
            "intent.json fitted_after names %s, but model.py builds no such part: the "
            "product is missing %s fastener%s. Build %s (cad.screw(..) at each "
            "boss, a Part::Feature named exactly so), or take %s out of "
            "fitted_after if the design has no screws there" % (
                ", ".join(screws), "that" if len(screws) == 1 else "those",
                "" if len(screws) == 1 else "s", "it" if len(screws) == 1 else "them",
                "it" if len(screws) == 1 else "them"))
        res["fitted_after_missing_screws"] = screws
    if missing:
        res["fitted_after_missing"] = missing
        res.setdefault("notes", []).append(
            "intent.json fitted_after names %s: model.py has not built %s yet (the "
            "parts are: %s). Fine while you are still adding %s; Prompt2Product fails the "
            "turn if %s still missing at the end" % (
                ", ".join(missing), "it" if len(missing) == 1 else "them",
                ", ".join(sorted(set(parts.values()))) or "none",
                "it" if len(missing) == 1 else "them",
                "it is" if len(missing) == 1 else "they are"))
        if os.environ.get("ATECH_CHECK_OUT"):
            # Studio's own build (the sandboxed child) is the one that must
            # still FAIL on it: a build.py that does not read
            # fitted_after_missing yet would otherwise pass a turn that
            # never built the part (before S50 this line failed it here)
            res.setdefault("problems", []).append(
                "intent.json fitted_after names %s: not a part model.py built "
                "(the parts are: %s)" % (", ".join(missing), ", ".join(sorted(
                    set(parts.values()))) or "none"))
    res["fitted_after"] = out
    return out


def _say(line):
    if _digest_on():
        _LINES.append(line)             # R1705: said in the report file
        return
    stream = sys.__stdout__ or sys.stdout
    stream.write(line + "\n")


def atech_geom_margin_text(mm):
    import atech_geom
    return atech_geom.margin_text(mm)


def atech_geom_normal_text(n):
    import atech_geom
    return atech_geom.normal_text(n)


def atech_geom_face_text(row):
    import atech_geom
    return atech_geom.face_text(row)


def atech_geom_hold_text(row):
    import atech_geom
    return atech_geom.hold_text(row)


def atech_geom_channel_text(c):
    import atech_geom
    return atech_geom.channel_text(c["label"], c)


def atech_geom_motion_text(m):
    import atech_geom
    return atech_geom.motion_text(m)


def atech_geom_mates_text(row):
    import atech_geom
    return atech_geom.mates_text(row)


def atech_gears_text(row):
    import atech_gears
    return atech_gears.probe_text(row)


def atech_geom_wall_probe():
    import atech_geom
    return atech_geom.WALL_PROBE_MM


def _say_summary(res):
    for f in res["objects"]:
        if f.get("error"):
            _say("OBJECT %s: %s" % (f.get("label"), f["error"]))
            continue
        _say("OBJECT %s: valid=%s solids=%s volume=%s mm3 size=%s mm" % (
            f.get("label"), f.get("valid"), f.get("solids"), f.get("volume_mm3"),
            " x ".join("%g" % v for v in f.get("size") or [])))
    at = res.get("atech") or {}
    wiring = _wiring_mod()
    for m in at.get("modules") or []:
        # R960: how it connects, inside the one parenthesis
        how = []
        if m.get("seeded"):
            how.append("the user's")
        if wiring is not None:
            how.append(wiring.connection_words(m))
        _say("ATECH module %s on port(s) %s%s" % (
            m["label"], ",".join(str(p) for p in m["ports"]),
            " (%s)" % ", ".join(how) if how else ""))
    if wiring is not None and at.get("modules"):
        line = wiring.power_line(at)
        if line:
            _say(line)
    if at.get("modules"):
        line = _electrical_line(at, res.get("firmware"))
        if line:
            _say(line)
    for line in _brief_lines(res, at):                  # R1110
        _say(line)
    line = _kit_time_line(res)                          # R1704
    if line:
        _say(line)
    line = _print_line(res)                             # R1120
    if line:
        _say(line)
    for line in _print_part_lines(res):                 # R1250
        _say(line)
    for line in _fit_lines(res):                        # R1260
        _say(line)
    line = _fit_user_line(res)                          # R1240
    if line:
        _say(line)
    line = _measure_line(res)                           # R1295
    if line:
        _say(line)
    fw = res.get("firmware") or {}
    if fw:
        _say("FIRMWARE %s, project.yaml %s; the modules block of this build:"
             % (fw["sdk"], "found" if fw.get("project_found") else "missing"))
        for e in fw["modules"]:
            if e.get("id"):
                _say("FIRMWARE   - {id: %s, instance: %s, %s}" % (
                    e["id"], e["instance"],
                    "port: %d" % e["ports"][0] if len(e["ports"]) == 1
                    else "ports: [%s]" % ", ".join(str(p) for p in e["ports"])))
    lay = res.get("atech_layout") or {}
    if lay.get("board_tilt_from_vertical_deg") is not None:
        _say("ATECH board plane %.0f deg from vertical (0 = upright, 90 = flat)"
             % lay["board_tilt_from_vertical_deg"])
    for m in lay.get("margins") or []:
        _say("MARGIN %s inside %s's outline: %s mm (measured box to box; "
             "negative = sticks out)" % (m["label"], m["part"],
                                         atech_geom_margin_text(m["mm"])))
    for m in lay.get("margins_all") or []:
        _say("MARGIN board + modules together inside %s's outline: %s mm"
             % (m["part"], atech_geom_margin_text(m["mm"])))
    if res.get("fitted_after"):
        _say("ATECH fitted after the modules (slide paths ignore them): %s"
             % ", ".join(res["fitted_after"]))
    for r in res.get("face_open") or []:
        _say("OPEN %s%s: %d of %d rays from its %s get out of the "
             "product (%g %%)%s" % (
                 r["label"], " (a %s)" % r["kind"] if r["kind"] else "", r["open"],
                 r["rays"], atech_geom_face_text(r), r["open_pct"],
                 "" if r["open"] or not r["blocked_by"]
                 else "; %s is in the way" % r["blocked_by"]))
    for c in res.get("containers") or []:
        if c.get("open") is None:
            _say("CONTAINER %s: not probed (%s)" % (c["label"], c.get("skipped")))
        elif c["open"]:
            _say("CONTAINER %s: open from %s - a ray into its middle gets %.2f "
                 "of its %.2f mm deep" % (
                     c["label"], "above" if c["side"] == "+Z" else "the %s side" % c["side"],
                     c["depth_mm"], c["height_mm"]))
        else:
            _say("CONTAINER %s: CLOSED on every side - from above, solid at z "
                 "%.2f .. %.2f mm" % (c["label"], c["blocked_z"][0], c["blocked_z"][1]))
    w = res.get("walls") or {}
    if w.get("min"):
        m = w["min"]
        _say("WALL thinnest measured: %s %.2f mm near (%s) (%d sampled rays, %.2f s%s; "
             "a sampled probe, not every wall)" % (
                 m["label"], m["mm"], ", ".join("%.1f" % v for v in m["at"]),
                 w["samples"], w["seconds"], "" if w["complete"] else ", time cap hit"))
    elif w.get("parts"):
        _say("WALL no wall under %g mm found (%d sampled rays, %.2f s%s)" % (
            atech_geom_wall_probe(), w["samples"], w["seconds"],
            "" if w["complete"] else ", time cap hit"))
    for p in (w.get("parts") or [])[:6]:
        if p.get("skipped"):
            _say("WALL %s not probed: %s" % (p["label"], p["skipped"]))
        elif p.get("side"):
            sd = p["side"]
            _say("WALL %s side walls: %.2f mm (%.2f .. %.2f, %d%% of the side-wall rays), "
                 "measured normal to the wall%s - the number to quote" % (p["label"], sd["mm"], sd["lo"], sd["hi"],
                               int(round(100 * sd["share"])),
                               "; intent.json wall_mm %g" % w["wall_mm"]
                               if w.get("wall_mm") is not None else ""))
    hd = res.get("holds") or {}
    if hd.get("verdict") == "PASS":
        _say("HOLDS " + atech_geom_hold_text(hd))
    elif hd.get("verdict"):
        _say("HOLDS %s: %s (see below)" % (hd.get("label") or "held object", hd["verdict"]))
    for c in (res.get("channels") or [])[:8]:
        _say("CHANNEL " + atech_geom_channel_text(c))
    for m in (res.get("motion") or {}).get("parts") or []:
        if m.get("verdict") == "PASS":
            _say("MOTION " + atech_geom_motion_text(m))
        elif m.get("verdict"):
            _say("MOTION %s: %s (see below)" % (m["part"], m["verdict"]))
    for g in res.get("gears") or []:
        _say("GEAR " + atech_gears_text(g))
    for r in res.get("mates") or []:
        if r.get("parts") and all(x.get("verdict") == "PASS" for x in r["parts"]):
            _say("MATES " + atech_geom_mates_text(r))
    for r in res.get("assembly") or []:                 # R1740
        if r.get("ok") and (not r.get("late") or r.get("moved")):
            try:
                import atech_assembly
                _say(atech_assembly.sentence(r))
            except Exception:                           # noqa: BLE001
                pass
    for j in res.get("joints") or []:
        if j.get("engaged") and j.get("fastened"):
            _say("JOINT %s fastened to %s: %s" % (j["part"], j["engaged"], j["fastened"]))
        elif j.get("engaged") and j.get("depth_mm") is not None:
            _say("JOINT %s reaches %.2f mm into %s (engaged, not just touching)"
                 % (j["part"], j["depth_mm"], j["engaged"]))
    for n in res.get("notes") or []:
        _say("NOTE " + n)
    for p in res.get("problems") or []:
        _say("PROBLEM " + p)
    for fl in res.get("floating") or []:
        _say("FLOATING %s: %s%s mm from every other body (fine for separate "
             "parts, wrong for one assembly)" % (
                 fl["label"], "" if fl["exact"] else ">= ", fl["gap_mm"]))
    for w in res.get("warnings") or []:
        _say("WARNING " + w)
    if res.get("png"):
        _say("PNG %s  <- the hero view alone" % res["png"]
             if res.get("review", {}).get("sheet") else
             "PNG %s  <- Read it and look at it" % res["png"])
    elif res.get("render_skipped"):
        _say("PNG not drawn: %s" % res["render_skipped"])
    _say_review(res)


def _say_review(res):
    """R230: the REVIEW lines - the pictures to Read."""
    rv = res.get("review") or {}
    if rv.get("sheet"):
        _say("REVIEW %s  <- six views (3/4 hero, front, right, rear 3/4, left, "
             "top), real colours, one scale: Read it and judge it as an "
             "industrial designer would" % rv["sheet"])
    if rv.get("inside"):
        _say("REVIEW %s  <- cutaway at the board: how the electronics sit in "
             "the body" % rv["inside"] if rv.get("inside_cut") == "board" else
             "REVIEW %s  <- cutaway through the middle (front half off): walls "
             "and what is inside" % rv["inside"])
    for lab, p in sorted((rv.get("closeups") or {}).items()):
        _say("REVIEW %s  <- close-up of %s (REVIEW_CLOSEUPS)" % (p, lab))
    looks = rv.get("looks") or {}
    if looks:                                           # R1780
        _say("LOOK %s  <- the six sides, each a full-size picture: what "
             "sticks out, floats or does not meet shows here" % " ".join(
                 os.path.basename(looks[k]) for k in
                 ("front", "back", "left", "right", "top", "bottom") if k in looks))
    if rv.get("steps"):
        n = len(res.get("steps") or ())
        _say("STEPS %s  <- the assembly, one step to a panel (%s): the "
             "part a step puts on is orange, pale where it comes from" % (
                 " ".join(os.path.basename(p) for p in rv["steps"]),
                 "%d steps" % n if not rv.get("steps_left_out") else
                 "the first %d of %d steps" % (n - rv["steps_left_out"], n)))
    if rv.get("looks_skipped"):
        _say("LOOK not drawn: %s" % rv["looks_skipped"])
    if rv.get("skipped"):
        _say("REVIEW not drawn: %s" % rv["skipped"])


if __name__ in ("__main__", "check"):
    try:
        main()
    except BaseException:                               # noqa: BLE001
        sys.stdout.write("\n" + MARK + json.dumps(
            {"ok": False, "checker_crash": True, "error": traceback.format_exc()[-4000:]})
            + "\nCHECK FAIL: the checker itself crashed\n")
        sys.stdout.flush()
        os._exit(3)
