"""R1411: the Style UI wired into the real app (SPEC-style STYLE-6), headless.

What is pinned:
  containers  with ATECH_UI_PROVIDERS=1 the REAL HomeView holds
              HomeStyleChips in HomeStyleSlot and the REAL AgentPanel holds
              ComposerStyleBar in ComposerStyleSlot; each has a size policy
              that fits its row (chips wrap to the width and are only as tall
              as their rows; the bar is one fixed-height line). SABOTAGE: with
              the home.style provider gone the slot stays empty.
  look gate   the look check with the REAL StyleSheetDialog (style_ui.open_sheet,
              no stubs): a palette change saves style.json, keeps it in the
              level-1 checkpoint, rebuilds through panel._run_build with no
              agent message, refreshes the brief's palette row and the card
              counts down again; Cancel never touches style.json (SABOTAGE: a
              sheet that answers Cancel with on_done(None, ...) deletes it, so
              the check can fail); a palette change while a turn runs (a hold)
              saves nothing and starts no build.
  leftovers   (STYLE-5 review) a project's saved transcript sets _shown_key
              BEFORE its entries are restored, so a restored look-check card
              binds to that chat; the look-check redo count goes back to 0
              when the person sends their own message (a level or fix turn
              keeps it); a picked style's scratch folder of mood pictures is
              removed when the pick is not used (replaced on Home, refused
              while busy, cancelled at the gate).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_style_wiring_r1411 -v
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

os.environ["ATECH_UI_PROVIDERS"] = "1"          # the real providers, offscreen
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_TASTE_DIR = tempfile.mkdtemp(prefix="r1411-taste-")
os.environ["ATECH_TASTE_FILE"] = os.path.join(_TASTE_DIR, "taste.json")

try:
    import test_ws_chat_panel as twp   # noqa: E402  (HOME, Qt, FreeCAD stub)
    from PySide6 import QtCore, QtWidgets  # noqa: E402
    from acadagent import build, panel, ui_slots  # noqa: E402
    from acadagent import settings as cfgmod  # noqa: E402
    from acadagent import claude_cli, look_gate, p2p_ws, style_ui  # noqa: E402
except ImportError as exc:              # no PySide6 here
    twp = None
    _WHY = repr(exc)

KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)
import atech_levels as lv  # noqa: E402
import atech_style as S  # noqa: E402

Base = twp.Case if twp is not None else unittest.TestCase
SP = QtWidgets.QSizePolicy if twp is not None else None


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        twp.tcr.APP.processEvents(QtCore.QEventLoop.AllEvents, 20)
        time.sleep(0.005)


# ------------------------------------------------------------ containers
@unittest.skipIf(twp is None, "PySide6 missing")
class Containers(Base):

    def home(self):
        from acadagent import shell
        h = shell.HomeView()
        self.addCleanup(h.deleteLater)
        return h

    def test_home_holds_the_style_chips(self):
        h = self.home()
        slot = h.findChild(QtWidgets.QWidget, "HomeStyleSlot")
        self.assertIsNotNone(slot)
        chips = slot.findChild(QtWidgets.QWidget, "HomeStyleChips")
        self.assertIsNotNone(chips, "HomeStyleSlot has no HomeStyleChips")
        self.assertIsInstance(chips, style_ui.StyleChips)
        self.assertFalse(slot.isHidden(), "a filled slot shows")
        self.assertTrue(chips.isVisibleTo(slot))
        sp = chips.sizePolicy()
        self.assertEqual(sp.horizontalPolicy(), SP.Expanding)
        self.assertEqual(sp.verticalPolicy(), SP.Maximum)
        self.assertTrue(sp.hasHeightForWidth())
        # the chips wrap: a narrow row is taller than a wide one
        self.assertGreater(chips.heightForWidth(220), chips.heightForWidth(900))

    def test_sabotage_no_provider_no_chips(self):
        ui_slots.unregister("home.style", "style")
        self.addCleanup(style_ui._register)
        h = self.home()
        slot = h.findChild(QtWidgets.QWidget, "HomeStyleSlot")
        self.assertIsNone(slot.findChild(QtWidgets.QWidget, "HomeStyleChips"))
        self.assertTrue(slot.isHidden())

    def test_composer_holds_the_style_bar(self):
        slot = self.p.findChild(QtWidgets.QWidget, "ComposerStyleSlot")
        self.assertIsNotNone(slot)
        bar = slot.findChild(QtWidgets.QWidget, "ComposerStyleBar")
        self.assertIsNotNone(bar, "ComposerStyleSlot has no ComposerStyleBar")
        self.assertIsInstance(bar, style_ui.StyleBar)
        self.assertIs(bar.panel, self.p)
        sp = bar.sizePolicy()
        self.assertEqual(sp.horizontalPolicy(), SP.Expanding)
        self.assertEqual(sp.verticalPolicy(), SP.Fixed)


# ------------------------------------------------------------ look gate
@unittest.skipIf(twp is None, "PySide6 missing")
class GateWithTheRealSheet(Base):
    """STYLE-5's card with STYLE-4's real sheet (WAVE2-NOTES: set
    ATECH_LOOK_GATE=1, levels_on True, TICK_MS patched, _shown_key)."""

    def setUp(self):
        super().setUp()
        self._gate_env = os.environ.get(look_gate.ENV)
        os.environ[look_gate.ENV] = "1"
        self._cfg = cfgmod.load()
        cfgmod.update(look_gate=True, look_gate_seconds=600)
        self.patch(look_gate, "TICK_MS", 50)
        self.patch(build, "levels_on", lambda: True)
        self.sent = []
        self.patch(self.p, "_send_claude",
                   lambda text, state=None, fix=False, title=None:
                   self.sent.append((text, state, fix, title)) or True)
        self.patch(self.p, "_send_fix", lambda *a: None)
        self.builds = []
        self.patch(self.p, "_run_build",
                   lambda files, preview=False, send_fix=True, then=None:
                   self.builds.append((list(files), preview, send_fix)))
        self.assertIs(sys.modules.get("acadagent.style_ui"), style_ui, "not the real sheet")

    def tearDown(self):
        for d in list(style_ui._OPEN):
            d.close()
        _spin(0.1)
        if self._gate_env is None:
            os.environ.pop(look_gate.ENV, None)
        else:
            os.environ[look_gate.ENV] = self._gate_env
        cfgmod.save(self._cfg)
        super().tearDown()

    def level_one(self):
        st = self.turn_state(key="uid-r1411")
        self.p._shown_key = st.key
        lv.write(st.ws, 1, "toy_car.py")
        with open(os.path.join(st.ws, build.SCRIPT), "w") as fh:
            fh.write("x = 1\n")
        S.save(st.ws, S.from_preset("retro", 0))
        p2p_ws.on_user_turn(st.ws, "I want a car")        # the brief, palette row
        self.p._reply("Level 1 done.", None, None)
        self.p._busy = False
        cards = [c for c in self.p.findChildren(look_gate.LookGateCard) if not c.isHidden()]
        self.assertTrue(cards, "no look check card")
        return st, cards[-1]

    def sheet(self):
        dlgs = [w for w in self.p.findChildren(style_ui.StyleSheetDialog) if w.isVisible()]
        self.assertTrue(dlgs, "the real style sheet did not open")
        return dlgs[-1]

    def brief_palette(self, ws):
        with open(os.path.join(ws, "brief.json"), encoding="utf-8") as fh:
            return (json.load(fh).get("character") or {}).get("palette") or {}

    def test_palette_change_rebuilds_without_a_message(self):
        st, card = self.level_one()
        self.assertEqual(self.brief_palette(st.ws)["body"], "#2F7F86")
        card.on_change_style()
        dlg = self.sheet()
        walnut = S.with_palette(S.load(st.ws), 1)["palette"]
        dlg.pick_palette(walnut)
        self.assertEqual(dlg.change(), "palette")
        dlg.action.click()
        _spin(0.2)
        self.assertEqual(S.load(st.ws)["palette"]["name"], "Walnut")
        self.assertEqual(len(self.builds), 1, self.builds)
        files, preview, send_fix = self.builds[0]
        self.assertIn(build.SCRIPT, files)
        self.assertFalse(preview)
        self.assertFalse(send_fix, "a recolour never asks the agent")
        self.assertEqual(self.sent, [], "no agent message")
        # the level-1 checkpoint holds the new style (a rollback keeps it)
        ck = os.path.join(st.ws, panel.LEVEL_CKPT_STYLE % 1)
        self.assertIn(b"Walnut", _read(ck))
        # R1411: ./check's BRIEF line and the pack judge the new colours
        self.assertEqual(self.brief_palette(st.ws)["body"],
                         S.palette_hex(S.load(st.ws))["body"])
        self.assertNotEqual(self.brief_palette(st.ws)["body"], "#2F7F86")
        self.assertEqual(card.phase, "showing", "the card counts down again")
        self.assertEqual(lv.read(st.ws)["level"], 1)

    def test_cancel_keeps_style_json(self):
        st, card = self.level_one()
        before = _read(os.path.join(st.ws, "style.json"))
        card.on_change_style()
        dlg = self.sheet()
        dlg.pick_palette(S.with_palette(S.load(st.ws), 2)["palette"])
        dlg.reject()
        _spin(0.2)
        path = os.path.join(st.ws, "style.json")
        self.assertTrue(os.path.isfile(path), "Cancel deleted style.json")
        self.assertEqual(_read(path), before)
        self.assertEqual(self.builds, [])
        self.assertEqual(self.sent, [])
        self.assertEqual(card.phase, "showing")
        self.assertFalse(card.choice)

    def test_sabotage_cancel_answering_none_deletes_style_json(self):
        """The risk WAVE2-NOTES named: a sheet whose Cancel calls
        on_done(None, how) makes the gate clear the style."""
        real = style_ui.open_sheet

        def leaky(parent, current, on_done, **kw):
            dlg = real(parent, current, on_done, **kw)
            dlg.rejected.connect(lambda: on_done(None, "clear"))
            return dlg
        self.patch(style_ui, "open_sheet", leaky)
        st, card = self.level_one()
        card.on_change_style()
        self.sheet().reject()
        _spin(0.2)
        self.assertFalse(os.path.isfile(os.path.join(st.ws, "style.json")))

    def test_hold_saves_nothing(self):
        st, card = self.level_one()
        before = _read(os.path.join(st.ws, "style.json"))
        card.on_change_style()
        dlg = self.sheet()
        dlg.pick_palette(S.with_palette(S.load(st.ws), 1)["palette"])
        self.p._busy = True                       # a turn started meanwhile
        dlg.accept()                              # (the button is disabled while busy)
        dlg.accepted.emit()
        _spin(0.2)
        self.assertEqual(_read(os.path.join(st.ws, "style.json")), before,
                         "style.json changed while busy")
        self.assertEqual(self.builds, [])
        self.assertEqual(card.status.text(), look_gate.NOT_CHANGED)
        self.assertLessEqual(len(look_gate.NOT_CHANGED.split()), 12)
        # review: the card waits for the person; counting down again would
        # send level 2 in the old style once the turn ends
        self.assertEqual(card.phase, "paused")
        self.p._busy = False
        _spin(0.3)
        self.assertEqual(self.sent, [], "level 2 went out in the old style")
        self.assertEqual(card.phase, "paused")
        self.assertFalse(card.choice)


# ------------------------------------------------------------ leftovers
@unittest.skipIf(twp is None, "PySide6 missing")
class Leftovers(Base):

    def test_seeded_transcript_sets_the_key_before_restore(self):
        doc = self.fc.add(twp._Doc("Car", "uid-seed"))
        key = self.p._doc_key(doc)
        seen = []
        kept = {"entries": [{"kind": "user", "text": "I want a car"}]}
        self.patch(self.p, "_file_chat", lambda d, k: {"transcript": kept})
        self.patch(self.p, "_unpack_file_chat", lambda d, k, ws, b: kept)
        self.patch(self.p, "_restore", lambda k: seen.append(self.p._shown_key) or 1)
        ws = tempfile.mkdtemp(prefix="r1411-seed-")
        self.addCleanup(shutil.rmtree, ws, True)
        self.patch(self.p, "_state_for", lambda d: panel.ChatState(key, d.Name, ws))
        self.p._shown_key = None
        self.p._seeded.discard(key)
        self.p._transcripts.pop(key, None)
        try:
            got = self.p._seed_transcript(doc, key)
        except Exception as exc:                  # noqa: BLE001
            got = exc
        self.assertTrue(got, (key, panel.NO_DOC, seen))
        self.assertEqual(seen, [key], "the restore ran before the chat's key was set")

    def redo_after(self, text, fix=False):
        self.patch(claude_cli, "ClaudeRun", twp._NoRun)
        st = self.turn_state(key="uid-redo")
        st.look_gate_redo = 2
        self.p._busy = False
        self.p._send_claude(text, state=st, fix=fix)
        return st.look_gate_redo

    def test_own_message_resets_the_redo_count(self):
        self.assertEqual(self.redo_after("make the wheels bigger"), 0)

    def test_level_and_fix_turns_keep_the_redo_count(self):
        self.assertEqual(self.redo_after("Redo level 1.\n\n" + lv.TURN_TAIL), 2)
        self.assertEqual(self.redo_after("It failed.\n" + build.FIX_TURN_TAIL, fix=True), 2)

    def staged(self):
        src = tempfile.mkdtemp(prefix=style_ui.STAGING_PREFIX)
        with open(os.path.join(src, "mood_1.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8\xff\xd9")
        self.addCleanup(shutil.rmtree, src, True)
        d = dict(S.from_preset("bubbly", 0), mood=["mood_1.jpg"])
        d[style_ui.STAGED] = src
        return d, src

    def test_home_pick_replaced_drops_its_scratch_folder(self):
        d, src = self.staged()
        style_ui.set_home_choice(d)
        self.addCleanup(style_ui.set_home_choice, style_ui.UNSET)
        self.assertTrue(os.path.isdir(src))
        style_ui.set_home_choice(None)
        self.assertFalse(os.path.isdir(src))

    def test_refused_pick_drops_its_scratch_folder(self):
        d, src = self.staged()
        self.turn_state(key="uid-busy")          # busy: a turn is in flight
        self.assertFalse(style_ui.set_style(self.p, d, "form"))
        self.assertFalse(os.path.isdir(src))

    def test_project_start_with_no_folder_drops_its_scratch_folder(self):
        # review: the pick could not be saved (the chat has no folder), so
        # only the finally clause removes the scratch folder
        import types
        d, src = self.staged()
        fake = types.SimpleNamespace(_state_for=lambda doc: types.SimpleNamespace(ws=None))
        style_ui.on_project_started(fake, d, doc=object())
        self.assertFalse(os.path.isdir(src))

    def test_gate_cancel_drops_its_scratch_folder(self):
        d, src = self.staged()
        look_gate._drop_staging(d)
        self.assertFalse(os.path.isdir(src))

    def test_a_folder_it_did_not_make_is_kept(self):
        other = tempfile.mkdtemp(prefix="not-staging-")
        self.addCleanup(shutil.rmtree, other, True)
        style_ui._drop_staging({style_ui.STAGED: other})
        self.assertTrue(os.path.isdir(other))



# --------------------------------------------- final review (real-app wiring)
@unittest.skipIf(twp is None, "PySide6 missing")
class HomeChipsFollowTheTaste(Base):
    """home-chips-stale-taste: a taste set after Home was built (the setup
    window's style step, Settings > Design style) shows on Home's chips,
    so the chip shown is what Start applies."""

    def setUp(self):
        super().setUp()
        path = os.environ["ATECH_TASTE_FILE"]
        self._taste = _read(path) if os.path.isfile(path) else None
        if os.path.isfile(path):
            os.remove(path)
        style_ui.set_home_choice(style_ui.UNSET)
        self.chips = style_ui.StyleChips()
        self.addCleanup(self.chips.deleteLater)
        self.assertEqual(self.chips.checked_key(), "agent")

    def tearDown(self):
        style_ui.set_home_choice(style_ui.UNSET)
        path = os.environ["ATECH_TASTE_FILE"]
        if self._taste is None:
            if os.path.isfile(path):
                os.remove(path)
        else:
            with open(path, "wb") as fh:
                fh.write(self._taste)
        super().tearDown()

    def test_a_taste_set_later_is_the_checked_chip(self):
        picker = style_ui.TastePicker(autocommit=False)     # the setup step
        self.addCleanup(picker.deleteLater)
        picker.pick_preset("retro")
        self.assertTrue(picker.commit())
        self.assertEqual(S.taste_default()["preset"], "retro")
        self.assertIn("taste", self.chips.chips())
        self.assertEqual(self.chips.checked_key(), "taste")
        self.assertIs(style_ui.home_choice(), style_ui.UNSET)

    def test_turning_the_taste_off_leaves_agents_choice(self):
        picker = style_ui.TastePicker(autocommit=False)
        self.addCleanup(picker.deleteLater)
        picker.pick_preset("retro")
        picker.commit()
        self.assertEqual(self.chips.checked_key(), "taste")
        st = style_ui.TastePicker(autocommit=True)          # Settings
        self.addCleanup(st.deleteLater)
        st.use.setChecked(False)
        self.assertIsNone(S.taste_default())
        self.assertNotIn("taste", self.chips.chips())
        self.assertEqual(self.chips.checked_key(), "agent")

    def test_an_explicit_home_pick_stands(self):
        nordic = S.from_preset("nordic")
        style_ui.set_home_choice(nordic)
        self.chips.chips()["preset_nordic"].setChecked(True)
        picker = style_ui.TastePicker(autocommit=False)
        self.addCleanup(picker.deleteLater)
        picker.pick_preset("retro")
        picker.commit()
        self.assertIs(style_ui.home_choice(), nordic)
        self.assertEqual(self.chips.checked_key(), "preset_nordic")

    def test_sabotage_without_the_refresh_the_chips_go_stale(self):
        self.patch(style_ui, "_taste_changed", lambda: None)
        picker = style_ui.TastePicker(autocommit=False)
        self.addCleanup(picker.deleteLater)
        picker.pick_preset("retro")
        picker.commit()
        self.assertEqual(self.chips.checked_key(), "agent")


@unittest.skipIf(twp is None, "PySide6 missing")
class AskKeepsTheDraft(Base):
    """restyle-eats-draft: a hook's turn (a Restyle from the style bar)
    goes out and the person's half-typed message stays in the composer."""

    DRAFT = "make the lid 5 mm taller and add a hinge"

    def setUp(self):
        super().setUp()
        self.sent = []

        def fake_send(text, state=None, fix=False, title=None):
            self.sent.append(text)
            self.p._busy = True
            return True
        self.patch(self.p, "_send_claude", fake_send)

    def test_restyle_keeps_the_draft(self):
        self.p._busy = False
        self.p.input.setPlainText(self.DRAFT)
        style_ui.restyle_turn(self.p, S.from_preset("retro"), S.from_preset("bubbly"))
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0].startswith("Restyle:"), self.sent)
        self.assertNotIn(self.DRAFT, self.sent[0])
        self.assertTrue(self.p._last_text.startswith("Restyle:"))
        self.assertEqual(self.p.input.toPlainText(), self.DRAFT)
        self.assertFalse([b for b in self.bubbles() if self.DRAFT in b])

    def test_empty_composer_stays_empty(self):
        self.p._busy = False
        self.p.input.setPlainText("")
        self.assertTrue(self.p.ask("Restyle: a to b"))
        self.assertEqual(self.p.input.toPlainText(), "")

    def test_with_the_data_notice_the_hook_text_goes_on_continue(self):
        self.p._busy = False
        self.p._privacy_ok = False
        self.patch(cfgmod, "privacy_acknowledged", lambda: False)
        self.patch(cfgmod, "acknowledge_privacy", lambda: True)
        self.p.input.setPlainText(self.DRAFT)
        self.assertFalse(self.p.ask("Restyle: a to b"))
        self.assertEqual(self.sent, [])
        self.assertEqual(self.p.input.toPlainText(), self.DRAFT)
        self.p._on_privacy_ok()
        self.assertEqual(self.sent, ["Restyle: a to b"])
        self.assertEqual(self.p.input.toPlainText(), self.DRAFT)

    def test_sabotage_the_old_hook_loses_the_draft(self):
        p = self.p

        def old_ask(text):
            p.input.setPlainText(text)
            p._on_send()
            return bool(p._busy)
        self.patch(p, "ask", old_ask)
        p._busy = False
        p.input.setPlainText(self.DRAFT)
        style_ui.restyle_turn(p, S.from_preset("retro"), S.from_preset("bubbly"))
        self.assertEqual(p.input.toPlainText(), "")


if __name__ == "__main__":
    unittest.main()
