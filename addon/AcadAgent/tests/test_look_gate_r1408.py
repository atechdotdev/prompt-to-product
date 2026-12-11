"""R1408: the look check after design level 1 (SPEC-style i, look_gate.py).

Headless against the REAL AgentPanel (offscreen Qt, the FreeCAD stub of
test_ws_chat_panel), with ATECH_LOOK_GATE=1, a fake _send_claude, the
countdown at 15 s and its tick patched to 1 ms. STYLE-4's style_ui is
stubbed per INT-C3 (open_sheet, classify_change, apply_style_colours,
restyle_turn): it is built in the same wave.

Sabotage cases (each must fail the check it guards):
- next_level called before show: the marker goes to 2 under the card;
- the marker check dropped: the person's own message no longer stops the
  countdown, and the ladder is advanced under them;
- the level-1 checkpoint not saved again after a palette change: a later
  rollback would put the old style back.

RUN
    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
        ../../../dist/build/squashfs-root/usr/bin/python -m unittest test_look_gate_r1408 -v
"""
import ast
import json
import os
# R1730: these tests pin the look check on the nine-level ladder ("LEVEL 2
# of 9"); with the three steps it is walked in the real app
# (tools/ui_shots/surfaces/walk.py).
os.environ["ATECH_LADDER"] = "nine"
import subprocess
import sys
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import test_ws_chat_panel as twp   # noqa: E402  (HOME, Qt, FreeCAD stub)
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402
    from acadagent import build, panel, projects_store  # noqa: E402
    from acadagent import settings as cfgmod  # noqa: E402
    from acadagent import look_gate  # noqa: E402
except ImportError as exc:              # no PySide6 here
    twp = None
    _WHY = repr(exc)

KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)
import atech_levels as lv  # noqa: E402
import atech_style as S  # noqa: E402

Base = twp.Case if twp is not None else unittest.TestCase
SECONDS = 15


class StubStyleUI(types.ModuleType):
    """INT-C3's frozen functions, recording their calls."""

    def __init__(self):
        super().__init__("acadagent.style_ui")
        self.UNSET = object()
        self.calls = []
        self.answer = None              # (new style or None, how) or None: cancel
        self.kind = "same"

    def open_sheet(self, parent, current, on_done):
        self.calls.append(("open_sheet", current))
        dlg = QtWidgets.QDialog(parent)
        if self.answer is not None:
            on_done(*self.answer)
        QtCore.QTimer.singleShot(0, dlg.reject)
        return dlg

    def classify_change(self, old, new):
        self.calls.append(("classify_change", old, new))
        return self.kind

    def apply_style_colours(self, panel, d, then=None):
        self.calls.append(("apply_style_colours", panel, d))
        return True

    def restyle_turn(self, panel, old, new):
        self.calls.append(("restyle_turn", old, new))

    def names(self):
        return [c[0] for c in self.calls]


@unittest.skipIf(twp is None, "PySide6 missing")
class LookGateBase(Base):

    def setUp(self):
        super().setUp()
        self._gate_env = os.environ.get(look_gate.ENV)
        os.environ[look_gate.ENV] = "1"
        self._cfg = cfgmod.load()
        cfgmod.update(look_gate=True, look_gate_seconds=SECONDS)
        self.patch(look_gate, "TICK_MS", 1)
        self.patch(build, "levels_on", lambda: True)
        self.sent = []
        self.patch(self.p, "_send_claude",
                   lambda text, state=None, fix=False, title=None:
                   self.sent.append((text, state, fix, title)) or True)
        self.patch(self.p, "_send_fix", lambda *a: None)
        self.ui = StubStyleUI()
        self._ui_was = sys.modules.get("acadagent.style_ui")
        sys.modules["acadagent.style_ui"] = self.ui

    def tearDown(self):
        # the panel's 0/60 ms scroll timers run while it is still alive (a
        # leftover one of a deleted panel would raise in the next test's spin)
        self.spin(0.15)
        if self._ui_was is None:
            sys.modules.pop("acadagent.style_ui", None)
        else:
            sys.modules["acadagent.style_ui"] = self._ui_was
        if self._gate_env is None:
            os.environ.pop(look_gate.ENV, None)
        else:
            os.environ[look_gate.ENV] = self._gate_env
        cfgmod.save(self._cfg)
        super().tearDown()

    # ---- helpers
    def level_one(self, key="uid-g1", model=True):
        st = self.turn_state(key=key)
        # the chat on screen is this one (else the document poll would
        # switch the transcript to the active document's and drop the card)
        self.p._shown_key = st.key
        lv.write(st.ws, 1, "toy_car.py")
        if model:
            with open(os.path.join(st.ws, build.SCRIPT), "w") as fh:
                fh.write("x = 1\n")
        return st

    def reply(self):
        self.p._reply("Level 1 done.", None, None)

    def cards(self):
        return [c for c in self.p.findChildren(look_gate.LookGateCard)
                if not c.isHidden()]

    def card(self):
        cs = self.cards()
        self.assertTrue(cs, "no look check card")
        return cs[-1]

    def spin(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            twp.tcr.APP.processEvents(QtCore.QEventLoop.AllEvents, 20)
            time.sleep(0.005)

    def wait(self, cond, timeout=5.0):
        return twp.wait_until(cond, timeout)

    def countdown_time(self):
        """Wall time comfortably above one whole countdown at 1 ms ticks."""
        return 0.6

    def level_twos(self):
        return [t for t in self.sent if t[0].startswith("LEVEL 2 of 9")]


class TestTheCard(LookGateBase):

    def test_card_shown_and_marker_stays_1(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        self.assertEqual(c.objectName(), "LookGate")
        self.assertIs(c.state, st)
        self.assertEqual(c.ws, st.ws)
        self.assertEqual(lv.read(st.ws)["level"], 1)
        self.assertEqual(self.sent, [])
        self.assertEqual(c.title.text(), look_gate.TITLE)
        self.assertEqual(c.summary.text(), look_gate.STYLE_LINE % look_gate.AGENT_CHOICE)
        self.assertTrue(c.status.text().startswith("Going on to the next step in "))
        # R1777: the button itself counts down
        self.assertEqual([b.text() for b in c.buttons],
                         [look_gate.BTN_GO_IN % c.seconds_left, "Change the style",
                          "Tell it what to change", "Wait for me"])
        self.assertRegex(c.go_btn.text(), r"^Go on \(\d+ s\)$")
        self.assertEqual(c.go_btn.property("variant"), "primary")
        self.assertEqual(c.wait_btn.property("variant"), "quiet")
        # the level-1 checkpoint was kept before the card
        self.assertTrue(os.path.isfile(os.path.join(
            st.ws, panel.LEVEL_CKPT_MODEL % 1)))
        # the timer is the card's child: it dies with the card
        self.assertIs(c.timer.parent(), c)
        self.assertTrue(c.timer.isActive())

    def test_sabotage_next_level_before_show_moves_the_marker(self):
        real = look_gate.show

        def early(p, state):
            build.next_level(state.ws)
            return real(p, state)
        self.patch(look_gate, "show", early)
        st = self.level_one()
        self.reply()
        self.assertEqual(lv.read(st.ws)["level"], 2)    # "marker 1" would fail

    def test_the_style_summary_shows(self):
        st = self.level_one()
        S.save(st.ws, S.from_preset("retro", 0))
        self.reply()
        self.assertEqual(self.card().summary.text(), "Style: " + S.summary(S.load(st.ws)))

    def test_go_on_sends_level_2(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        c.go_btn.click()
        self.assertEqual(len(self.sent), 1)
        text, state, fix, title = self.sent[0]
        self.assertTrue(text.startswith("LEVEL 2 of 9"), text[:60])
        self.assertIs(state, st)
        self.assertEqual(lv.read(st.ws)["level"], 2)
        self.assertEqual(c.choice, "go")
        self.assertFalse(any(b.isEnabled() for b in c.buttons))
        self.assertFalse(c.timer.isActive())

    def test_timeout_sends_level_2(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        self.assertTrue(self.wait(lambda: self.sent))
        self.assertEqual(len(self.level_twos()), 1)
        self.assertEqual(c.choice, "timeout")
        self.assertEqual(lv.read(st.ws)["level"], 2)
        self.spin(self.countdown_time())
        self.assertEqual(len(self.sent), 1)             # once only
        # R1777 (Julius, 2026-12-09: "why are the buttons greyed out? I
        # never answered it"): the card says nobody answered, and its
        # buttons are gone, not grey
        self.assertEqual(c.status.text(), look_gate.DONE_LINES["timeout"])
        self.assertIn("Nobody answered", c.status.text())
        self.assertTrue(all(b.isHidden() for b in c.buttons + [c.send_btn]))
        self.assertEqual(c.go_btn.text(), look_gate.BTN_GO)

    def test_wait_for_me_holds(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        c.wait_btn.click()
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])
        self.assertEqual(c.status.text(), look_gate.PAUSED)
        self.assertFalse(c.timer.isActive())
        self.assertTrue(c.go_btn.isEnabled())
        self.assertEqual(c.go_btn.text(), look_gate.BTN_GO)     # R1777: no count when paused
        self.assertFalse(c.go_btn.isHidden())
        self.assertEqual(lv.read(st.ws)["level"], 1)
        c.go_btn.click()                                # buttons stay live
        self.assertEqual(len(self.level_twos()), 1)

    def test_no_picture_of_another_document(self):
        """A turn can end while the 3D view shows another document: its
        view is not this chat's model, so it is not captured."""
        from acadagent import capture
        shots = []
        self.patch(capture, "capture", lambda **k: shots.append(k) or k["path"])
        st = self.level_one()
        self.fc.add(twp._Doc("Other", "uid-other"))     # now the active one
        self.reply()
        c = self.card()
        self.assertEqual(shots, [])
        self.assertEqual(c.image, "")
        self.assertEqual(c.picture.text(), look_gate.NO_PICTURE)
        self.assertIs(c.state, st)

    def test_paused_stays_paused_after_the_words_box(self):
        """Wait for me, then opening and closing "Tell it what to change"
        keeps the card paused: the countdown does not start again."""
        self.level_one()
        self.reply()
        c = self.card()
        c.wait_btn.click()
        c.tell_btn.click()
        self.assertTrue(c.words_box.isVisibleTo(c))
        c.tell_btn.click()                              # closed, nothing sent
        self.assertFalse(c.words_box.isVisibleTo(c))
        self.assertEqual(c.phase, "paused")
        self.assertFalse(c.timer.isActive())
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])

    def test_no_picture_line(self):
        self.level_one()
        self.reply()
        c = self.card()
        self.assertEqual(c.image, "")
        self.assertEqual(c.picture.text(), look_gate.NO_PICTURE)

    def test_picture_from_the_view(self):
        from acadagent import capture

        def fake(path=None, width=0, height=0, view_name=None, fit=True,
                 restore=True, **_k):
            self.assertEqual((width, height, view_name, fit, restore),
                             (960, 720, "Isometric", True, True))
            # R1599: the gate never hands a name in the chat folder to the
            # capture; it asks for a file of the app's own (path None).
            self.assertIsNone(path)
            import tempfile
            fd, path = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            img = QtGui.QImage(width, height, QtGui.QImage.Format_RGB32)
            img.fill(QtGui.QColor(10, 20, 30))
            img.save(path)
            return path
        self.patch(capture, "capture", fake)
        st = self.level_one()
        self.reply()
        c = self.card()
        self.assertEqual(c.image, "lookgate_1.png")
        self.assertTrue(os.path.isfile(os.path.join(st.ws, "lookgate_1.png")))
        self.assertFalse(c.picture.pixmap().isNull())
        self.assertEqual(c.picture.pixmap().width(), look_gate.THUMB_W)

    def test_review_png_only_when_newer_than_model(self):
        st = self.level_one()
        review = os.path.join(st.ws, "review.png")
        with open(review, "wb") as fh:
            fh.write(b"x")
        script = os.path.join(st.ws, build.SCRIPT)
        old = time.time() - 100
        os.utime(script, (old, old))
        self.assertEqual(look_gate.take_picture(st.ws, 1), "review.png")
        os.utime(review, (old - 50, old - 50))
        self.assertEqual(look_gate.take_picture(st.ws, 1), "")


class TestStyleAndWords(LookGateBase):

    def test_palette_change_no_message_and_colours_applied(self):
        st = self.level_one()
        old = S.from_preset("retro", 0)
        S.save(st.ws, old)
        self.reply()
        c = self.card()
        new = S.with_palette(S.load(st.ws), 1)
        self.ui.answer, self.ui.kind = (new, "palette"), "palette"
        c.style_btn.click()
        self.assertIn("apply_style_colours", self.ui.names())
        self.assertNotIn("restyle_turn", self.ui.names())
        call = [x for x in self.ui.calls if x[0] == "apply_style_colours"][0]
        self.assertIs(call[1], self.p)
        self.assertEqual(self.sent, [])
        self.assertEqual(lv.read(st.ws)["level"], 1)
        self.assertEqual(S.load(st.ws)["palette"]["name"], new["palette"]["name"])
        self.assertEqual(c.phase, "showing")
        self.assertEqual(c.choice, "")
        self.assertTrue(c.timer.isActive())             # the countdown restarts
        # the person's new style is in the level-1 checkpoint (rollback)
        with open(os.path.join(st.ws, panel.STYLE_FILE), "rb") as fh:
            now = fh.read()
        with open(os.path.join(st.ws, panel.LEVEL_CKPT_STYLE % 1), "rb") as fh:
            self.assertEqual(fh.read(), now)
        self.assertEqual(c.summary.text(), "Style: " + S.summary(S.load(st.ws)))

    def test_sabotage_no_checkpoint_after_palette_keeps_the_old_style(self):
        self.patch(look_gate, "_panel_mod", lambda: types.SimpleNamespace(
            save_level_checkpoint=lambda ws, level: False))
        st = self.level_one()
        S.save(st.ws, S.from_preset("retro", 0))
        self.reply()
        new = S.with_palette(S.load(st.ws), 1)
        self.ui.answer, self.ui.kind = (new, "palette"), "palette"
        self.card().style_btn.click()
        with open(os.path.join(st.ws, panel.STYLE_FILE), "rb") as fh:
            now = fh.read()
        with open(os.path.join(st.ws, panel.LEVEL_CKPT_STYLE % 1), "rb") as fh:
            self.assertNotEqual(fh.read(), now)         # the guarded check fails

    def test_clear_to_agents_choice_is_free(self):
        st = self.level_one()
        S.save(st.ws, S.from_preset("retro", 0))
        self.reply()
        self.ui.answer, self.ui.kind = (None, "clear"), "clear"
        self.card().style_btn.click()
        self.assertIsNone(S.load(st.ws))
        self.assertIn("apply_style_colours", self.ui.names())
        self.assertEqual(self.sent, [])
        with open(os.path.join(st.ws, panel.LEVEL_CKPT_STYLE % 1), "rb") as fh:
            self.assertEqual(fh.read(), b"")            # rollback keeps "none"

    def test_form_change_redoes_level_1(self):
        st = self.level_one()
        S.save(st.ws, S.from_preset("retro", 0))
        self.reply()
        c = self.card()
        new = S.from_preset("workshop", 0)
        self.ui.answer, self.ui.kind = (new, "form"), "form"
        c.style_btn.click()
        self.assertEqual(len(self.sent), 1)
        text = self.sent[0][0]
        self.assertTrue(text.startswith(look_gate.REDO_NOTE + "\n\n"), text[:40])
        self.assertTrue(text.endswith(lv.TURN_TAIL))
        self.assertTrue(build.is_level_turn(text))
        self.assertIn("Workshop", text)
        self.assertEqual(lv.read(st.ws)["level"], 1)
        self.assertEqual(S.load(st.ws)["preset"], "workshop")
        self.assertNotIn("restyle_turn", self.ui.names())
        self.assertNotIn("apply_style_colours", self.ui.names())
        self.assertEqual(c.choice, "form")
        self.assertEqual(st.look_gate_redo, 1)
        # a redo is a level turn, so the ladder is kept
        state, seed = build.start_levels(st.ws, text, True)
        self.assertEqual(state["level"], 1)

    def test_cancel_goes_back_to_showing(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        self.ui.answer = None
        c.style_btn.click()
        self.assertEqual(c.phase, "sheet")
        self.assertTrue(self.wait(lambda: c.phase == "showing"))
        self.assertEqual(self.sent, [])
        self.assertIsNone(S.load(st.ws))
        self.assertTrue(self.wait(lambda: self.level_twos()))   # it goes on

    def test_paused_stays_paused_after_a_cancelled_sheet(self):
        self.level_one()
        self.reply()
        c = self.card()
        c.wait_btn.click()
        self.ui.answer = (None, "cancel")               # on_done says cancel
        c.style_btn.click()
        self.spin(0.05)
        self.assertEqual(c.phase, "paused")
        self.assertFalse(c.timer.isActive())
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])

    def test_style_not_saved_pauses_with_a_line(self):
        st = self.level_one()
        S.save(st.ws, S.from_preset("retro", 0))
        self.reply()
        c = self.card()
        self.patch(S, "save", lambda *a, **k: False)
        self.ui.answer, self.ui.kind = (S.with_palette(S.load(st.ws), 1),
                                        "palette"), "palette"
        c.style_btn.click()
        self.spin(0.05)
        self.assertEqual(c.status.text(), look_gate.SAVE_FAILED)
        self.assertEqual(c.phase, "paused")
        self.assertNotIn("apply_style_colours", self.ui.names())
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])
        self.assertEqual(c.status.text(), look_gate.SAVE_FAILED)

    def test_no_style_ui_hides_that_path(self):
        sys.modules["acadagent.style_ui"] = None       # import fails
        self.level_one()
        self.reply()
        c = self.card()
        c.style_btn.click()
        self.assertEqual(c.status.text(), look_gate.NO_SHEET)
        self.assertEqual(self.sent, [])

    def test_tell_it_what_to_change_inline(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        c.tell_btn.click()
        self.assertTrue(c.words_box.isVisibleTo(c))
        self.assertFalse(c.timer.isActive())            # holds while typing
        self.spin(self.countdown_time())
        self.assertEqual(self.sent, [])
        c.words.setText("rounder corners and a bigger dial")
        c.send_btn.click()
        self.assertEqual(len(self.sent), 1)
        text = self.sent[0][0]
        self.assertIn("rounder corners and a bigger dial", text)
        self.assertTrue(text.endswith(lv.TURN_TAIL))
        self.assertEqual(lv.read(st.ws)["level"], 1)
        self.assertEqual(c.choice, "words")
        self.assertEqual(self.p.input.toPlainText(), "")  # not the composer

    def test_redo_limit_go_on_only(self):
        st = self.level_one()
        for i in range(3):
            self.reply()
            c = self.card()
            self.assertFalse(c.tell_btn.isHidden(), i)
            c.tell_btn.click()
            c.words.setText("change %d" % i)
            c.send_btn.click()
            self.assertEqual(lv.read(st.ws)["level"], 1)
            self.p._busy = False
        self.assertEqual(len(self.sent), 3)
        self.reply()
        c = self.card()
        self.assertEqual(c.redo, 3)
        self.assertFalse(c.go_btn.isHidden())
        for b in (c.style_btn, c.tell_btn, c.wait_btn):
            self.assertTrue(b.isHidden(), b.text())
        limit = c.findChild(QtWidgets.QLabel, "LookGateLimit")
        self.assertEqual(limit.text(), look_gate.REDO_LIMIT)
        self.assertTrue(c.timer.isActive())             # the countdown still runs
        self.assertTrue(self.wait(lambda: self.level_twos()))
        self.assertEqual(st.look_gate_redo, 0)


class TestTheChecks(LookGateBase):

    def spy_advance(self):
        calls = []
        real = self.p._advance_level
        self.patch(self.p, "_advance_level",
                   lambda lvl: calls.append(lvl) or real(lvl))
        return calls

    def test_own_message_supersedes(self):
        st = self.level_one()
        calls = self.spy_advance()
        self.reply()
        c = self.card()
        lv.clear(st.ws)                                 # what a user turn does
        self.assertTrue(self.wait(lambda: c.choice == "superseded"))
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.level_twos(), [])
        self.assertEqual(calls, [])
        self.assertEqual(c.status.text(), look_gate.DONE_LINES["superseded"])
        self.assertFalse(any(b.isEnabled() for b in c.buttons))

    def test_sabotage_without_the_marker_check_the_ladder_advances(self):
        self.patch(look_gate, "_marker_level", lambda ws: 1)
        st = self.level_one()
        calls = self.spy_advance()
        self.reply()
        c = self.card()
        lv.clear(st.ws)
        self.assertTrue(self.wait(lambda: c.choice))
        self.assertEqual(c.choice, "timeout")           # "superseded" would fail
        self.assertEqual(calls, [1])

    def test_another_chat_holds_and_never_gets_level_2(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        other = panel.ChatState("uid-other", "Other", build.new_workspace())
        lv.write(other.ws, 1, "toy_car.py")
        self.p._cur = other
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])
        self.assertEqual(c.status.text(), look_gate.HOLD_OTHER)
        self.assertEqual(c.choice, "")
        self.assertGreater(c.seconds_left, 0)
        self.assertEqual(lv.read(other.ws)["level"], 1)
        self.p._cur = st
        self.assertTrue(self.wait(lambda: self.sent))
        self.assertEqual(len(self.level_twos()), 1)
        self.assertIs(self.sent[0][1], st)
        self.assertEqual(lv.read(other.ws)["level"], 1)
        self.assertEqual(lv.read(st.ws)["level"], 2)

    def test_busy_holds(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        self.p._busy = True
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])
        self.assertEqual(c.status.text(), look_gate.HOLD_BUSY)
        c.go_btn.click()                                # a button holds too
        self.assertEqual(self.sent, [])
        self.p._busy = False
        self.p._pending = (types.SimpleNamespace(poll=lambda: None),
                           {"t0": time.monotonic(), "files": [build.SCRIPT]})
        self.spin(self.countdown_time())
        self.assertEqual(self.sent, [])
        self.p._pending = None
        self.assertTrue(self.wait(lambda: self.sent))
        self.assertEqual(lv.read(st.ws)["level"], 2)

    def test_doc_closed(self):
        st = self.level_one()
        self.reply()
        c = self.card()
        self.fc.close(self.fc.docs["Part"])
        self.assertTrue(self.wait(lambda: c.choice))
        self.assertEqual(c.choice, "closed")
        self.spin(self.countdown_time())
        self.assertEqual(self.sent, [])
        self.assertEqual(lv.read(st.ws)["level"], 1)

    def test_a_dead_card_does_nothing(self):
        self.level_one()
        self.reply()
        c = self.card()
        self.p._clear_transcript()                      # New chat / a switch
        twp.tcr.APP.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])
        self.assertFalse(look_gate._alive(c))


class TestSnapshotRestore(LookGateBase):

    def kept(self, st):
        snap = self.p._snapshot(st.key)
        gate = [e for e in snap["entries"] if e.get("kind") == "lookgate"]
        self.assertEqual(len(gate), 1)
        self.p._clear_transcript()
        twp.tcr.APP.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        return snap, gate[0]

    def test_entry_fields_are_the_project_file_fields(self):
        self.level_one()
        self.reply()
        e = self.card().to_entry()
        self.assertEqual(e["kind"], "lookgate")
        self.assertEqual(tuple(k for k in e if k != "kind"),
                         projects_store._ENTRY_FIELDS["lookgate"])
        self.assertEqual(json.loads(json.dumps(e)), e)

    def test_paused_snapshot_restores_live_and_go_on_sends_level_2(self):
        st = self.level_one()
        self.reply()
        self.card().wait_btn.click()
        snap, e = self.kept(st)
        self.assertEqual(e["choice"], "")
        self.assertEqual(self.cards(), [])
        self.p._restore(snap)
        c = self.card()
        self.assertTrue(c.restored)
        self.assertIs(c.state, st)
        self.assertEqual(c.phase, "paused")
        self.assertFalse(c.timer.isActive())
        self.assertTrue(c.go_btn.isEnabled())
        self.spin(self.countdown_time())
        self.assertEqual(self.sent, [])
        c.go_btn.click()
        self.assertEqual(len(self.level_twos()), 1)
        self.assertEqual(lv.read(st.ws)["level"], 2)

    def test_showing_snapshot_restores_paused(self):
        st = self.level_one()
        self.reply()
        snap, e = self.kept(st)
        self.assertEqual(e["choice"], "")
        self.p._restore(snap)
        c = self.card()
        self.assertEqual(c.phase, "paused")
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])

    def test_answered_snapshot_restores_disabled(self):
        st = self.level_one()
        self.reply()
        self.card().go_btn.click()
        snap, e = self.kept(st)
        self.assertEqual(e["choice"], "go")
        self.p._restore(snap)
        c = self.card()
        self.assertFalse(any(b.isEnabled() for b in c.buttons))
        self.assertEqual(c.status.text(), look_gate.DONE_LINES["go"])
        self.assertEqual(len(self.sent), 1)

    def test_reopened_project_without_a_marker_supersedes(self):
        st = self.level_one()
        self.reply()
        snap, e = self.kept(st)
        lv.clear(st.ws)                 # a project file carries no marker
        self.p._restore(snap)
        c = self.card()
        c.go_btn.click()
        self.assertEqual(self.sent, [])
        self.assertEqual(c.choice, "superseded")
        self.assertEqual(c.status.text(), look_gate.REOPENED)

    def test_a_real_chat_switch_and_back(self):
        st = self.level_one()
        self.reply()
        self.assertEqual(len(self.cards()), 1)
        self.fc.add(twp._Doc("Other", "uid-other"))     # another document active
        self.assertTrue(self.p._follow_active_doc(draft=True))
        twp.tcr.APP.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        self.assertEqual(self.cards(), [])              # its timer went with it
        self.spin(2 * self.countdown_time())
        self.assertEqual(self.sent, [])
        self.fc._set("Part")
        self.assertTrue(self.p._follow_active_doc(draft=True))
        c = self.card()
        self.assertIs(c.state, st)
        self.assertEqual(c.phase, "paused")
        c.go_btn.click()
        self.assertEqual(len(self.level_twos()), 1)
        self.assertIs(self.sent[0][1], st)

    def test_restore_through_the_registry(self):
        self.assertIs(panel._entry_kind("lookgate"), look_gate.from_entry)


class TestSwitchedOff(LookGateBase):

    def test_env_0_sends_level_2_at_once(self):
        os.environ[look_gate.ENV] = "0"
        # a platform that is not "offscreen", so ATECH_LOOK_GATE=0 is the
        # only switch that turns the gate off here (enabled() reads the env)
        qpa = os.environ.get("QT_QPA_PLATFORM")
        os.environ["QT_QPA_PLATFORM"] = "xcb"
        self.addCleanup(os.environ.__setitem__, "QT_QPA_PLATFORM", qpa or "offscreen")
        self.assertFalse(look_gate.enabled(self.p))
        os.environ[look_gate.ENV] = "1"
        self.assertTrue(look_gate.enabled(self.p))
        os.environ[look_gate.ENV] = "0"
        st = self.level_one()
        self.reply()
        self.assertEqual(self.cards(), [])
        self.assertEqual(len(self.level_twos()), 1)
        self.assertEqual(lv.read(st.ws)["level"], 2)

    def test_levels_off_no_card(self):
        self.patch(build, "levels_on", lambda: False)
        st = self.level_one()
        self.reply()
        self.assertEqual(self.cards(), [])
        self.assertEqual(len(self.level_twos()), 1)     # today's behaviour
        self.assertEqual(lv.read(st.ws)["level"], 2)

    def test_setting_off_no_card(self):
        cfgmod.update(look_gate=False)
        self.level_one()
        self.reply()
        self.assertEqual(self.cards(), [])
        self.assertEqual(len(self.level_twos()), 1)

    def test_offscreen_needs_the_env(self):
        os.environ.pop(look_gate.ENV, None)
        self.assertTrue(os.environ.get("QT_QPA_PLATFORM", "").startswith("offscreen"))
        self.assertFalse(look_gate.enabled(self.p))
        os.environ[look_gate.ENV] = "1"
        self.assertTrue(look_gate.enabled(self.p))

    def test_other_levels_have_no_gate(self):
        st = self.level_one()
        lv.write(st.ws, 2, "toy_car.py")
        self.reply()
        self.assertEqual(self.cards(), [])
        self.assertTrue(self.sent[0][0].startswith("LEVEL 3 of 9"))

    def test_show_failing_goes_on_as_today(self):
        self.patch(look_gate, "LookGateCard", None)     # show() cannot draw
        st = self.level_one()
        self.reply()
        self.assertEqual(len(self.level_twos()), 1)
        self.assertEqual(lv.read(st.ws)["level"], 2)


class TestSettingsRow(LookGateBase):

    def test_seconds_clamped(self):
        for v, want in ((5, 15), (9999, 600), ("x", 90), (None, 90), (42, 42)):
            cfgmod.update(look_gate_seconds=v)
            self.assertEqual(look_gate.seconds(), want, v)

    def test_row_applies_at_once(self):
        w = look_gate.settings_row(QtWidgets.QWidget())
        self.assertEqual(w.objectName(), "LookGateSettings")
        sw = w.findChild(QtWidgets.QCheckBox, "LookGateSwitch")
        spin = w.findChild(QtWidgets.QSpinBox, "LookGateSeconds")
        self.assertEqual(sw.text(), "Look check: pause when the shape is ready")
        self.assertTrue(sw.isChecked())
        self.assertEqual((spin.minimum(), spin.maximum(), spin.value()),
                         (15, 600, SECONDS))
        sw.setChecked(False)
        self.assertIs(cfgmod.load()["look_gate"], False)
        self.assertFalse(spin.isEnabled())
        sw.setChecked(True)
        spin.setValue(120)
        self.assertEqual(cfgmod.load()["look_gate_seconds"], 120)
        self.assertIs(cfgmod.load()["look_gate"], True)
        # final review (settings-apply-caption): an instant row says so
        cap = w.findChild(QtWidgets.QLabel, "LookGateCaption")
        self.assertIsNotNone(cap)
        self.assertEqual(cap.text(), "Changes here apply right away.")


class TestTexts(unittest.TestCase):

    def test_user_lines_are_short_and_plain(self):
        if twp is None:
            self.skipTest(_WHY)
        lines = [look_gate.TITLE, look_gate.AGENT_CHOICE, look_gate.COUNTDOWN,
                 look_gate.STYLE_LINE, look_gate.SETTING_CAPTION,
                 look_gate.PAUSED, look_gate.NO_PICTURE, look_gate.HOLD_OTHER,
                 look_gate.HOLD_BUSY, look_gate.HOLD_SHEET, look_gate.HOLD_TYPING,
                 look_gate.REDO_LIMIT, look_gate.NO_SHEET, look_gate.SAVE_FAILED,
                 look_gate.SETTING_SWITCH, look_gate.SETTING_SECONDS,
                 look_gate.BTN_GO, look_gate.BTN_GO_IN, look_gate.BTN_STYLE, look_gate.BTN_TELL,
                 look_gate.BTN_WAIT, look_gate.BTN_SEND] + \
            list(look_gate.DONE_LINES.values())
        for s in lines:
            self.assertLessEqual(len(s.split()), 12, s)
            self.assertNotIn("—", s)
            self.assertNotIn(".py", s)
        for sentence in look_gate.REOPENED.split(". "):
            self.assertLessEqual(len(sentence.split()), 12)


class TestRunEval(unittest.TestCase):

    def test_run_eval_never_imports_look_gate(self):
        src = os.path.join(HERE, "eval", "run_eval.py")
        with open(src, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module or "")
                names.update(a.name for a in node.names)
        self.assertFalse([n for n in names if "look_gate" in (n or "")], names)
        code = ("import sys; sys.path.insert(0, %r); import run_eval; "
                "print('LOOKGATE=%%s' %% any('look_gate' in m for m in sys.modules))"
                % os.path.join(HERE, "eval"))
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                             text=True, timeout=120, env=env, cwd=HERE)
        self.assertIn("LOOKGATE=False", out.stdout, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
