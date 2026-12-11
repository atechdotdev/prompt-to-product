"""R1407: the Style UI (acadagent/style_ui.py; SPEC-style (h), INT-C1, INT-C3).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest test_style_ui_r1407

Every widget builds and is found by its objectName; ui_slots.fill puts the
chips, the bar and the taste picker in plain containers; a tile paints its
palette's body colour; Home's three-state choice (UNSET / None / a dict);
a palette change rebuilds the same model.py with no agent turn (sabotage:
route "palette" to the turn); a form change is one "Restyle:" turn; the
action button's labels and its busy state; a 4000 px mood picture is kept
at 1600 px; letters the style's font cannot draw are left out; the privacy
sentence; the sheet fits the screen; the taste folder; the UI strings; a
style change mid-ladder survives a level rollback (sabotage: skip it); the
Home hook in shell.start_project (R1710: the New project sheet's start;
it was start_from_prompt) runs before the prompt is sent.
The taste file is always a temp file (ATECH_TASTE_FILE).
"""
import ast
import atexit
import copy
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
for _p in (ADDON, KIT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_TASTE_DIR = tempfile.mkdtemp(prefix="r1407_taste_")
os.environ["ATECH_TASTE_FILE"] = os.path.join(_TASTE_DIR, "taste.json")
atexit.register(shutil.rmtree, _TASTE_DIR, True)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

import atech_style as S  # noqa: E402
import style_fixtures as F  # noqa: E402
from acadagent import style_ui as U  # noqa: E402
from acadagent import ui_slots  # noqa: E402
from acadagent import panel as P  # noqa: E402
from acadagent import build  # noqa: E402

# final review (caption-omits-for-note): "who it is for" and the person's
# words are sent too, and the data notice says so in the same words
PRIVACY = ("The style you pick, the text you ask for on the front, who it is "
           "for, your own words about it and any mood pictures you add are sent "
           "to the AI engine with your request, like the rest of the chat.")


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _later(w):
    """deleteLater, unless the sheet already went (open_sheet deletes it)."""
    try:
        w.deleteLater()
    except RuntimeError:
        pass


def pump(n=3):
    for _ in range(n):
        APP.processEvents()


class FakePanel(object):
    """The AgentPanel surface style_ui uses (each name is checked against
    the real class in test_fake_panel_matches_the_real_one)."""
    METHODS = ("_run_build", "ask", "_send_claude", "show_notice", "_keep_base",
               "_clear_empty", "_remember", "_flash_hint", "_state_for",
               "_active_document", "_ladder_level")
    ATTRS = ("_busy", "_pending", "_cur", "_build_card", "_build_sig",
             "_turn_failed", "_progress_note", "_applied", "_has_messages",
             "_docs", "_shown_key")

    def __init__(self, ws):
        self.state = types.SimpleNamespace(ws=ws, key="k1")
        self._cur = self.state
        self._docs = {}
        self._shown_key = None
        self._busy = False
        self._pending = None
        self._build_card = None
        self.calls = []
        self.then = None
        self.base_style = "unset"

    def _run_build(self, files, preview=False, send_fix=True, then=None):
        self.calls.append(("run_build", list(files), preview, send_fix))
        self.then = then

    def ask(self, text):
        self.calls.append(("ask", text))
        return True

    def _send_claude(self, *a, **k):
        self.calls.append(("send_claude",))

    def show_notice(self, title, body, actions=None, detail=None):
        self.calls.append(("notice", title, body))

    def _keep_base(self, state):
        self.calls.append(("keep_base",))
        if self.base_style == "unset":
            self.base_style = P._read_regular(os.path.join(state.ws, "style.json"))

    def _clear_empty(self):
        pass

    def _remember(self, state):
        self.calls.append(("remember",))

    def _flash_hint(self, text):
        self.calls.append(("hint", text))

    def _state_for(self, doc):
        return self.state

    def _active_document(self):
        return None

    _ladder_level = staticmethod(P.AgentPanel._ladder_level)

    def kinds(self, kind):
        return [c for c in self.calls if c[0] == kind]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r1407_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.taste = os.path.join(self.tmp, "taste.json")
        p = mock.patch.dict(os.environ, {"ATECH_TASTE_FILE": self.taste})
        p.start()
        self.addCleanup(p.stop)
        t = mock.patch.object(tempfile, "tempdir", self.tmp)     # the sheet's scratch
        t.start()
        self.addCleanup(t.stop)
        U.set_home_choice(U.UNSET)
        self.top = QtWidgets.QWidget()
        self.addCleanup(self.top.deleteLater)

    def ws(self, model=True, style=F.STYLE_RETRO):
        ws = tempfile.mkdtemp(dir=self.tmp)
        if model:
            with open(os.path.join(ws, "model.py"), "w") as fh:
                fh.write("print('a model')\n")
        if style is not None:
            self.assertTrue(S.save(ws, style))
        return ws

    def set_taste(self, d=F.STYLE_RETRO, recent=()):
        S.save_taste({"v": 1, "use_default": True, "default": d,
                      "recent": list(recent)})

    def sheet(self, current, panel=None, ws=None):
        dlg = U.StyleSheetDialog(None, current, panel=panel, ws=ws)
        self.addCleanup(dlg.deleteLater)
        return dlg


# ------------------------------------------------------------ INT-C3
class Contract(unittest.TestCase):
    """The frozen interface STYLE-5 and PKG-5 stub (INT-C3)."""

    def test_frozen_signatures(self):
        import inspect

        def params(fn):
            return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]
        E = inspect.Parameter.empty
        self.assertEqual(params(U.TastePicker.__init__),
                         [("self", E), ("parent", None), ("autocommit", False)])
        self.assertEqual(params(U.TastePicker.commit), [("self", E)])
        self.assertIsInstance(U.TastePicker.changed, QtCore.Signal)
        self.assertEqual(params(U.take_home_choice), [])
        self.assertEqual(params(U.on_project_started)[:2], [("panel", E), ("choice", E)])
        self.assertEqual(params(U.on_project_started)[2], ("doc", None))
        self.assertEqual(params(U.open_sheet)[:3],
                         [("parent", E), ("current", E), ("on_done", E)])
        self.assertTrue(all(d is None for _n, d in params(U.open_sheet)[3:]))
        self.assertEqual(params(U.classify_change), [("old", E), ("new", E)])
        self.assertEqual(params(U.set_style), [("panel", E), ("d", E), ("how", E)])
        self.assertEqual(params(U.apply_style_colours),
                         [("panel", E), ("d", E), ("then", None)])
        self.assertEqual(params(U.restyle_turn), [("panel", E), ("old", E), ("new", E)])
        self.assertIsNot(U.UNSET, None)
        self.assertEqual(U.TastePicker(None).objectName(), "StyleTastePicker")


# ------------------------------------------------------------ building
class Widgets(Base):
    def test_each_widget_builds_and_is_found(self):
        panel = FakePanel(self.ws())
        U.StyleChips(self.top)
        U.StyleBar(panel, self.top)
        U.TastePicker(self.top)
        U.PaletteRow(self.top)
        U.PresetTile("retro", self.top)
        dlg = U.StyleSheetDialog(self.top, F.STYLE_RETRO, panel=panel)
        for name in ("HomeStyleChips", "ComposerStyleBar", "StyleTastePicker",
                     "StylePaletteRow", "StyleTile_retro"):
            self.assertIsNotNone(self.top.findChild(QtWidgets.QWidget, name), name)
        for name in ("StyleMoodDrop", "StylePaletteRow", "StyleAction", "StyleText",
                     "StyleMotif", "StyleWords", "StyleMakeTaste", "StylePrivacy"):
            self.assertIsNotNone(dlg.findChild(QtWidgets.QWidget, name), name)
        self.assertEqual(dlg.objectName(), "StyleSheetDialog")
        for pid in S.PRESET_IDS:
            self.assertIsNotNone(dlg.findChild(QtWidgets.QWidget, "StyleTile_" + pid))

    def test_tile_paints_the_palette_body_at_its_centre(self):
        c = U.PresetTile.BODY.center()
        for pid in S.PRESET_IDS:
            for i in range(len(S.PRESETS[pid]["palettes"])):
                tile = U.PresetTile(pid, self.top, palette=i)
                img = tile.grab().toImage()
                got = img.pixelColor(int(c.x()), int(c.y()))
                want = QtGui.QColor(S.palette_hex(tile.style_dict())["body"])
                for a, b in ((got.red(), want.red()), (got.green(), want.green()),
                             (got.blue(), want.blue())):
                    self.assertLessEqual(abs(a - b), 2, "%s/%d: %s vs %s" % (
                        pid, i, got.name(), want.name()))

    def test_bar_hides_without_a_chat_and_follows_style_json(self):
        ws = self.ws()
        panel = FakePanel(ws)
        panel._cur = None
        bar = U.StyleBar(panel, self.top)
        self.assertTrue(bar.isHidden())
        panel._cur = panel.state
        bar.refresh()
        self.assertFalse(bar.isHidden())
        self.assertEqual(bar.summary.text(), S.summary(S.load(ws)))
        self.assertIn("Walnut", bar.summary.text())
        S.clear(ws)
        bar.refresh()
        self.assertEqual(bar.summary.text(), "Agent's choice")
        self.assertTrue(bar.swatches.isHidden())
        # final review (style-words-unexplained): the bar says what it is
        self.assertEqual(bar.label.text(), "Style:")
        self.assertTrue(bar.label.isVisibleTo(bar))
        # the shown chat wins over _cur; a shown chat without a state hides it
        panel._shown_key = "other"
        bar.refresh()
        self.assertTrue(bar.isHidden())
        # the watch timer is made by start_watch (the factory), not before
        self.assertIsNone(bar._timer)
        self.assertEqual(bar.start_watch().interval(), 1000)

    def test_palette_row(self):
        row = U.PaletteRow(self.top)
        row.set_style(S.from_preset("retro"))
        sw = row.swatches()
        self.assertEqual([s.text() for s in sw], ["Teal", "Walnut", "Cherry"])
        self.assertTrue(sw[0].isChecked())
        got = []
        row.paletteChanged.connect(got.append)
        sw[1].click()
        self.assertEqual(got[-1]["name"], "Walnut")
        pal = row.pick_custom("body", "#123456")
        self.assertEqual(pal["body"], "#123456")
        self.assertEqual(got[-1]["name"], "Custom")
        row.set_style(None)
        self.assertEqual(row.swatches(), [])
        self.assertFalse(row.custom.isEnabled())


# ---------------------------------------------------------- registration
class Registration(Base):
    def setUp(self):
        super().setUp()
        self.saved = ({k: dict(v) for k, v in ui_slots._WIDGETS.items()},
                      {k: dict(v) for k, v in ui_slots._ACTIONS.items()})
        for d in list(ui_slots._WIDGETS.values()) + list(ui_slots._ACTIONS.values()):
            d.clear()
        U._register()

    def tearDown(self):
        w, a = self.saved
        for k in ui_slots._WIDGETS:
            ui_slots._WIDGETS[k].clear()
            ui_slots._WIDGETS[k].update(w[k])
        for k in ui_slots._ACTIONS:
            ui_slots._ACTIONS[k].clear()
            ui_slots._ACTIONS[k].update(a[k])

    def box(self, panel):
        b = QtWidgets.QWidget(self.top)
        b.home, b.panel, b.dialog = None, panel, None
        return b

    def test_fill_puts_the_widgets_in_plain_containers(self):
        panel = FakePanel(self.ws())
        want = {"home.style": "HomeStyleChips", "composer.style": "ComposerStyleBar",
                "settings.style": "StyleTastePicker"}
        for slot, name in want.items():
            b = self.box(panel)
            made = ui_slots.fill(slot, b)
            self.assertEqual(len(made), 1, slot)
            self.assertIsNotNone(b.findChild(QtWidgets.QWidget, name), slot)
        b = self.box(panel)
        ui_slots.fill("settings.style", b)
        cap = b.findChild(QtWidgets.QLabel, "StyleTasteCaption")
        self.assertEqual(cap.text(), "Changes here apply right away.")
        self.assertEqual(cap.property("textRole"), "caption")
        bar = self.box(panel)
        ui_slots.fill("composer.style", bar)
        self.assertIsNotNone(bar.findChild(U.StyleBar)._timer)

    def test_registered_keys(self):
        self.assertIn("style", ui_slots._WIDGETS["home.style"])
        self.assertIn("style", ui_slots._WIDGETS["composer.style"])
        self.assertIn("taste", ui_slots._WIDGETS["settings.style"])
        self.assertIn("lookgate", ui_slots._WIDGETS["settings.agent"])
        self.assertEqual(ui_slots._ACTIONS["palette"]["style"][1], "Choose a style…")

    def test_bar_factory_needs_a_panel(self):
        b = self.box(None)
        self.assertEqual(ui_slots.fill("composer.style", b), [])
        self.assertTrue(b.isHidden())

    def test_lookgate_row_is_imported_lazily(self):
        name = "acadagent.look_gate"
        old = sys.modules.pop(name, None)
        self.addCleanup(lambda: sys.modules.__setitem__(name, old) if old else
                        sys.modules.pop(name, None))
        b = self.box(None)
        with mock.patch.object(importlib, "import_module",
                               side_effect=ImportError("no look_gate")):
            self.assertIsNone(U._lookgate_factory(b))
        sys.modules[name] = types.ModuleType(name)            # no settings_row
        self.assertIsNone(U._lookgate_factory(b))
        row = QtWidgets.QLabel("Look check")
        sys.modules[name].settings_row = lambda container: row
        self.assertIs(U._lookgate_factory(b), row)
        self.assertEqual(ui_slots.fill("settings.agent", b), [row])

    def test_import_has_no_side_effects(self):
        code = (
            "import sys, threading\n"
            "seen = []\n"
            "def hook(ev, args):\n"
            "    if ev == 'open' and args and isinstance(args[0], str):\n"
            "        seen.append(args[0])\n"
            "sys.addaudithook(hook)\n"
            "from PySide6 import QtCore\n"
            "import acadagent.style_ui as U\n"
            "bad = [p for p in seen if p.endswith(('taste.json', 'style.json'))]\n"
            "print('FILES', bad)\n"
            "print('THREADS', threading.active_count())\n"
            "print('NOAPP', QtCore.QCoreApplication.instance() is None)\n"
            "print('KEYS', sorted(k for s in ('home.style', 'composer.style',"
            " 'settings.style', 'settings.agent') for k in U.ui_slots._WIDGETS[s]))\n")
        env = dict(os.environ, PYTHONPATH=ADDON)
        out = subprocess.run([sys.executable, "-c", code], env=env, cwd=self.tmp,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertIn("FILES []", out.stdout)
        self.assertIn("THREADS 1", out.stdout)
        self.assertIn("NOAPP True", out.stdout)
        self.assertIn("KEYS ['lookgate', 'style', 'style', 'taste']", out.stdout)


# ------------------------------------------------------------- Home
class HomeChoice(Base):
    def test_agents_choice_with_a_taste_writes_no_style(self):
        self.set_taste()
        ws = self.ws(model=False, style=None)
        U.on_project_started(FakePanel(ws), None)
        self.assertFalse(os.path.lexists(os.path.join(ws, "style.json")))

    def test_unset_applies_the_taste(self):
        self.set_taste()
        ws = self.ws(model=False, style=None)
        U.on_project_started(FakePanel(ws), U.UNSET, doc=None)
        s = S.load(ws)
        self.assertEqual(s["set_by"], "taste")
        self.assertEqual(s["preset"], "retro")
        self.assertEqual(s["palette"]["name"], "Walnut")

    def test_unset_without_a_taste_writes_nothing(self):
        ws = self.ws(model=False, style=None)
        U.on_project_started(FakePanel(ws), U.UNSET)
        self.assertFalse(os.path.lexists(os.path.join(ws, "style.json")))

    def test_a_dict_is_saved_and_remembered(self):
        ws = self.ws(model=False, style=None)
        U.on_project_started(FakePanel(ws), S.from_preset("deco", 1))
        self.assertEqual(S.load(ws)["palette"]["name"], "Ivory")
        self.assertEqual(S.load_taste()["recent"][0]["preset"], "deco")

    def test_chips_start_with_my_taste(self):
        self.set_taste()
        chips = U.StyleChips(self.top)
        keys = list(chips.chips())
        self.assertEqual(keys, ["agent", "taste", "preset_bubbly", "preset_retro",
                                "preset_workshop", "preset_nordic", "surprise",
                                "picked", "more"])
        self.assertEqual(chips.checked_key(), "taste")
        self.assertEqual(chips.chips()["taste"].text(), "My taste: Retro radio")
        checked = [b for b in chips.chips().values() if b.isChecked()]
        self.assertEqual(len(checked), 1)
        for b in chips.chips().values():
            self.assertEqual(b.property("variant"), "chip")      # never a 2nd primary
        self.assertIs(U.take_home_choice(), U.UNSET)

    def test_chips_without_a_taste_and_with_recent_looks(self):
        S.save_taste({"v": 1, "use_default": False, "default": None,
                      "recent": [{"preset": "toy"}, {"preset": "deco"}]})
        chips = U.StyleChips(self.top)
        self.assertEqual(chips.checked_key(), "agent")
        self.assertNotIn("taste", chips.chips())
        presets = [k for k in chips.chips() if k.startswith("preset_")]
        self.assertEqual(presets, ["preset_toy", "preset_deco", "preset_bubbly",
                                   "preset_retro"])
        # final review (style-words-unexplained): the two word chips explain
        self.assertEqual(chips.chips()["agent"].toolTip(),
                         "The agent picks a look that suits the product.")
        self.assertEqual(chips.chips()["surprise"].toolTip(),
                         "Pick one of the looks at random.")

    def test_explicit_agents_choice_then_reset(self):
        self.set_taste()
        chips = U.StyleChips(self.top)
        chips.chips()["agent"].click()
        self.assertIsNone(U.home_choice())
        self.assertIsNone(U.take_home_choice())
        self.assertIs(U.take_home_choice(), U.UNSET)
        self.assertEqual(chips.checked_key(), "taste")      # the chips start over

    def test_preset_chip(self):
        chips = U.StyleChips(self.top)
        chips.chips()["preset_workshop"].click()
        self.assertEqual(U.take_home_choice()["preset"], "workshop")

    def test_surprise_shows_its_pick(self):
        chips = U.StyleChips(self.top)
        b = chips.chips()["surprise"]
        for _ in range(2):
            b.click()
            d = U.home_choice()
            self.assertEqual(d["set_by"], "surprise")
            self.assertEqual(b.text(), "Surprise: " + U._short_name(d))
            self.assertIn(" · ", b.text())
            self.assertFalse(b.icon().isNull())
            self.assertEqual(chips.checked_key(), "surprise")

    def test_more_styles_pick_shows_as_a_chip(self):
        chips = U.StyleChips(self.top)
        d = S.from_preset("organic", 2)
        chips.from_sheet(d, "form")
        b = chips.chips()["picked"]
        self.assertFalse(b.isHidden())
        self.assertEqual(b.text(), "From nature · Ocean")
        self.assertEqual(chips.checked_key(), "picked")
        self.assertEqual(U.take_home_choice()["preset"], "organic")
        chips.from_sheet(None, "clear")
        self.assertIsNone(U.home_choice())


# ------------------------------------------------------------- changes
class Changes(Base):
    def test_classify_change(self):
        retro = S.normalize(F.STYLE_RETRO)
        self.assertEqual(U.classify_change(None, None), "same")
        self.assertEqual(U.classify_change(retro, None), "clear")
        self.assertEqual(U.classify_change(None, retro), "form")
        self.assertEqual(U.classify_change(retro, copy.deepcopy(retro)), "same")
        self.assertEqual(U.classify_change(retro, dict(retro, set_by="taste")), "same")
        self.assertEqual(U.classify_change(retro, S.with_palette(retro, "Teal")), "palette")
        self.assertEqual(U.classify_change(retro, S.with_palette(retro, {"body": "#000000"})),
                         "palette")
        self.assertEqual(U.classify_change(retro, S.from_preset("workshop")), "form")
        for change in ({"personal": dict(retro["personal"], text="MAX")},
                       {"personal": dict(retro["personal"], motif="star")},
                       {"note": "a little taller"}, {"edges": "chamfer"},
                       {"surface": "ribs"}, {"mood": ["mood_1.jpg"]},
                       {"words": ["calm"]}):
            self.assertEqual(U.classify_change(retro, dict(retro, **change)), "form", change)

    def palette_change_problems(self):
        """The free recolour, measured: [] when right."""
        ws = self.ws()
        script = os.path.join(ws, "model.py")
        before = _read(script)
        old_style = P._read_regular(os.path.join(ws, "style.json"))
        panel = FakePanel(ws)
        new = S.with_palette(S.load(ws), "Teal")
        how = U.classify_change(S.load(ws), new)
        out = []
        if how != "palette":
            out.append("classified %r" % how)
        if not U.set_style(panel, new, how):
            out.append("set_style refused")
        builds = panel.kinds("run_build")
        if len(builds) != 1:
            out.append("%d builds" % len(builds))
        elif builds[0][3] is not False or "model.py" not in builds[0][1] or builds[0][2]:
            out.append("build %r" % (builds[0],))
        if panel.kinds("ask") or panel.kinds("send_claude"):
            out.append("an agent turn")
        if _read(script) != before:
            out.append("model.py changed")
        if (S.load(ws) or {}).get("palette", {}).get("name") != "Teal":
            out.append("style.json not saved")
        if not [c for c in panel.kinds("notice") if c[1] == "New colours"]:
            out.append("no notice")
        if panel.base_style != old_style:
            out.append("build 0 did not keep the old style")
        return out, panel, ws

    def test_palette_change_rebuilds_with_no_turn(self):
        out, panel, ws = self.palette_change_problems()
        self.assertEqual(out, [])
        notice = panel.kinds("notice")[0]
        self.assertEqual(notice[2], "Rebuilding with the new colours. The agent is not asked. "
                                    "Undo puts the old ones back.")

    def test_sabotage_palette_routed_to_the_turn_fails(self):
        with mock.patch.dict(U.ROUTES, {"palette": "turn"}):
            out, _p, _w = self.palette_change_problems()
        self.assertTrue(out)
        self.assertIn("an agent turn", out)

    def test_off_palette_parts_get_one_line(self):
        ws = self.ws()
        panel = FakePanel(ws)
        got = []
        self.assertTrue(U.apply_style_colours(panel, S.load(ws), then=got.append))
        card = types.SimpleNamespace(lines=[])
        card.append = card.lines.append
        panel._build_card = card
        os.makedirs(os.path.join(ws, ".atech_sandbox"))
        with open(os.path.join(ws, ".atech_sandbox", "result.json"), "w") as fh:
            json.dump(F.canned_res(), fh)
        panel.then(None)
        self.assertEqual(card.lines, ["Some parts keep their own colours: Back."])
        self.assertEqual(got, [True])
        self.assertTrue(panel.kinds("remember"))

    def test_no_result_json_no_line(self):
        ws = self.ws()
        panel = FakePanel(ws)
        U.apply_style_colours(panel, S.load(ws))
        card = types.SimpleNamespace(lines=[])
        card.append = card.lines.append
        panel._build_card = card
        panel.then(None)
        self.assertEqual(card.lines, [])

    def test_colours_refused_while_busy(self):
        ws = self.ws()
        for busy, pending in ((True, None), (False, object())):
            panel = FakePanel(ws)
            panel._busy, panel._pending = busy, pending
            self.assertFalse(U.apply_style_colours(panel, S.load(ws)))
            self.assertFalse(U.set_style(panel, S.from_preset("toy"), "form"))
            self.assertEqual(panel.kinds("run_build") + panel.kinds("ask"), [])

    def test_before_the_first_build_the_style_is_only_saved(self):
        ws = self.ws(model=False, style=None)
        panel = FakePanel(ws)
        self.assertTrue(U.set_style(panel, S.from_preset("toy"), "form"))
        self.assertFalse(U.apply_style_colours(panel, S.from_preset("deco")))
        self.assertEqual(panel.kinds("run_build") + panel.kinds("ask"), [])
        self.assertEqual(S.load(ws)["preset"], "deco")
        self.assertIn(("hint", "Style saved. It is used for your first request."),
                      panel.calls)

    def test_clear_rebuilds_without_style_json(self):
        ws = self.ws()
        panel = FakePanel(ws)
        self.assertTrue(U.set_style(panel, None, "clear"))
        self.assertFalse(os.path.lexists(os.path.join(ws, "style.json")))
        self.assertEqual(len(panel.kinds("run_build")), 1)
        self.assertEqual(panel.kinds("ask"), [])

    def test_form_change_is_one_restyle_turn(self):
        ws = self.ws()
        panel = FakePanel(ws)
        self.assertTrue(U.set_style(panel, S.from_preset("workshop"), "form"))
        asks = panel.kinds("ask")
        self.assertEqual(len(asks), 1)
        self.assertTrue(asks[0][1].startswith("Restyle: Retro radio → Workshop tool. "
                                              "Keep the board"), asks[0][1])
        self.assertEqual(panel.kinds("run_build"), [])
        self.assertEqual(S.load(ws)["preset"], "workshop")

    def test_same_does_nothing(self):
        ws = self.ws()
        panel = FakePanel(ws)
        self.assertTrue(U.set_style(panel, S.load(ws), "same"))
        self.assertEqual(panel.calls, [])

    def test_fake_panel_matches_the_real_one(self):
        """apply_style_colours mirrors apply_dimensions' private names: a
        panel refactor that renames one fails here, not in the app."""
        for name in FakePanel.METHODS:
            self.assertTrue(callable(getattr(P.AgentPanel, name, None)), name)
        import inspect
        src = inspect.getsource(P.AgentPanel)
        for name in FakePanel.ATTRS:
            self.assertIn("self.%s = " % name, src, name)

    def test_style_change_mid_ladder_survives_a_rollback(self):
        out = self.ladder_problems()
        self.assertEqual(out, [])

    def test_sabotage_without_the_ladder_step_the_rollback_undoes_the_style(self):
        with mock.patch.object(U, "keep_style_in_ladder", lambda *a: 0):
            out = self.ladder_problems()
        self.assertTrue(out)

    def ladder_problems(self):
        ws = self.ws()
        build._levels().write(ws, 1)
        self.assertTrue(P.save_level_checkpoint(ws, 1))
        panel = FakePanel(ws)
        U.set_style(panel, S.with_palette(S.load(ws), "Cherry"), "palette")
        now = P._read_regular(os.path.join(ws, "style.json"))
        # level 2 changes the model, then fails: back to level 1
        build._levels().write(ws, 2)
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write("print('level 2')\n")
        out = []
        if not P.restore_level_checkpoint(ws, 1):
            out.append("no rollback")
        if P._read_regular(os.path.join(ws, "style.json")) != now:
            out.append("the rollback put the old style back")
        if _read(os.path.join(ws, "model.py")) != "print('a model')\n":
            out.append("the level-1 model is not back")
        return out

    def test_colours_after_the_caller_saved_the_style_still_fix_the_ladder(self):
        """The look gate's palette path may save style.json first."""
        ws = self.ws()
        build._levels().write(ws, 1)
        P.save_level_checkpoint(ws, 1)
        new = S.with_palette(S.load(ws), "Teal")
        S.save(ws, new)
        self.assertTrue(U.apply_style_colours(FakePanel(ws), new))
        self.assertEqual(P._read_regular(os.path.join(ws, P.LEVEL_CKPT_STYLE % 1)),
                         P._read_regular(os.path.join(ws, "style.json")))

    def test_lower_checkpoint_keeps_its_model_and_gets_the_style(self):
        ws = self.ws()
        build._levels().write(ws, 1)
        P.save_level_checkpoint(ws, 1)
        build._levels().write(ws, 2)
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write("print('level 2')\n")
        P.save_level_checkpoint(ws, 2)
        panel = FakePanel(ws)
        U.set_style(panel, None, "clear")
        for n in (1, 2):
            self.assertEqual(P._read_regular(os.path.join(ws, P.LEVEL_CKPT_STYLE % n)), b"")
        self.assertEqual(P._read_regular(os.path.join(ws, P.LEVEL_CKPT_MODEL % 1)),
                         b"print('a model')\n")


# ----------------------------------------------------------------- sheet
class Sheet(Base):
    def test_action_labels(self):
        for with_build, idx in ((True, 1), (False, 0)):
            ws = self.ws(model=with_build)
            panel = FakePanel(ws)
            cur = S.load(ws)
            cases = (("same", lambda d: None),
                     ("palette", lambda d: d.pick_palette(S.PRESETS["retro"]["palettes"][0])),
                     ("clear", lambda d: d.pick(None)),
                     ("form", lambda d: d.pick_preset("workshop")))
            for change, act in cases:
                dlg = self.sheet(cur, panel, ws)
                act(dlg)
                self.assertEqual(dlg.change(), change)
                self.assertEqual(dlg.action.text(), U.ACTION_LABELS[change][idx],
                                 (with_build, change))
        self.assertEqual(U.ACTION_LABELS, {
            "same": ("Done", "Done"),
            "palette": ("Use this style", "Use these colours (free)"),
            "clear": ("Use Agent's choice", "Use Agent's choice (free)"),
            "form": ("Use this style", "Use this style (one more agent reply)")})

    def test_action_waits_while_the_agent_works(self):
        ws = self.ws()
        panel = FakePanel(ws)
        dlg = self.sheet(S.load(ws), panel, ws)
        self.assertTrue(dlg.action.isEnabled())
        for busy, pending in ((True, None), (False, object())):
            panel._busy, panel._pending = busy, pending
            dlg._sync_action()
            self.assertFalse(dlg.action.isEnabled())
            self.assertTrue(dlg.busy_line.isVisibleTo(dlg))
            self.assertEqual(dlg.busy_line.text(), "Wait for the agent to finish.")
        panel._busy, panel._pending = False, None
        dlg._sync_action()
        self.assertTrue(dlg.action.isEnabled())
        self.assertFalse(dlg.busy_line.isVisibleTo(dlg))

    def test_open_sheet_calls_on_done_with_the_change(self):
        ws = self.ws()
        got = []
        dlg = U.open_sheet(None, S.load(ws), lambda d, how: got.append((d, how)),
                           panel=FakePanel(ws), ws=ws)
        self.addCleanup(_later, dlg)
        dlg.pick_preset("toy")
        dlg.action.click()
        pump()
        self.assertEqual(got[0][1], "form")
        self.assertEqual(got[0][0]["preset"], "toy")
        dlg2 = U.open_sheet(None, None, lambda d, how: got.append((d, how)))
        self.addCleanup(_later, dlg2)
        dlg2.cancel.click()
        pump()
        self.assertEqual(len(got), 1)                         # Cancel calls nothing

    def test_make_this_my_taste(self):
        dlg = self.sheet(None)
        dlg.pick_preset("nordic", 1)
        dlg.make_taste.setChecked(True)
        self.assertTrue(dlg.apply_taste())
        t = S.load_taste()
        self.assertTrue(t["use_default"])
        self.assertEqual(t["default"]["preset"], "nordic")
        self.assertEqual(t["recent"][0]["preset"], "nordic")
        self.assertEqual(S.taste_default()["palette"]["name"], "Fog")

    def test_a_big_mood_picture_is_kept_small(self):
        src = os.path.join(self.tmp, "big.png")
        img = QtGui.QImage(4000, 2500, QtGui.QImage.Format_ARGB32)
        img.fill(QtGui.QColor(200, 120, 40))
        self.assertTrue(img.save(src, "PNG"))
        dlg = self.sheet(S.normalize(F.STYLE_RETRO))
        mime = QtCore.QMimeData()
        mime.setUrls([QtCore.QUrl.fromLocalFile(src)])
        ev = QtGui.QDropEvent(QtCore.QPointF(10, 10), QtCore.Qt.CopyAction, mime,
                              QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
        dlg.mood.dropEvent(ev)
        d = dlg.picked()
        self.assertEqual(d["mood"], ["mood_1.jpg"])
        kept = os.path.join(d[U.STAGED], "mood_1.jpg")
        size = QtGui.QImageReader(kept).size()
        self.assertEqual(max(size.width(), size.height()), 1600)
        self.assertEqual(QtGui.QImageReader(kept).format().data(), b"jpeg")
        self.assertEqual(U.classify_change(S.normalize(F.STYLE_RETRO), d), "form")
        # a new project gets the picture in its folder
        ws = self.ws(model=False, style=None)
        U.on_project_started(FakePanel(ws), d)
        self.assertTrue(os.path.isfile(os.path.join(ws, "mood_1.jpg")))
        self.assertEqual(S.load(ws)["mood"], ["mood_1.jpg"])
        self.assertNotIn(U.STAGED, json.loads(_read(os.path.join(ws, "style.json"))))
        self.assertFalse(os.path.isdir(d[U.STAGED]))           # the scratch folder went

    def test_mood_refuses_what_it_cannot_read(self):
        bad = os.path.join(self.tmp, "notes.png")
        with open(bad, "w") as fh:
            fh.write("not a picture")
        dlg = self.sheet(S.normalize(F.STYLE_RETRO))
        self.assertEqual(dlg.mood.add_files([bad]), [])
        self.assertIn("notes.png", dlg.mood.label.text())
        self.assertEqual(dlg.picked()["mood"], [])

    def test_letters_the_font_cannot_draw_are_left_out(self):
        if U._raw_font("sans") is None:
            self.skipTest("no style font file on this machine")
        dlg = self.sheet(S.normalize(F.STYLE_RETRO))
        dlg.pick(S.from_preset("custom"))           # font "sans"
        dlg.text.setText("MIA美")
        self.assertEqual(dlg.text.text(), "MIA")
        self.assertTrue(dlg.font_line.isVisibleTo(dlg))
        self.assertIn("美", dlg.font_line.text())
        self.assertEqual(dlg.picked()["personal"]["text"], "MIA")
        dlg.text.setText("LEO")
        self.assertFalse(dlg.font_line.isVisibleTo(dlg))

    def test_the_privacy_sentence_is_under_make_it_yours(self):
        dlg = self.sheet(None)
        texts = [w.text() for w in dlg.findChildren(QtWidgets.QLabel)]
        self.assertIn(PRIVACY, texts)
        self.assertEqual(dlg.privacy.text(), PRIVACY)

    def test_the_sheet_fits_the_screen(self):
        dlg = self.sheet(None)
        avail = APP.primaryScreen().availableGeometry()
        self.assertLessEqual(dlg.height(), avail.height())
        self.assertLessEqual(dlg.height(), 720)
        from acadagent import ui_screen
        with mock.patch.object(ui_screen, "_available",
                               return_value=QtCore.QRect(0, 0, 1280, 720)):
            small = self.sheet(None)
        self.assertLessEqual(small.height(), 720 - 80)
        self.assertLessEqual(small.width(), 1280 - 80)
        # the sheet asks for 760 x 680 and is clamped to the screen (a
        # dialog that never calls fit_to_screen stays at Qt's 640 x 480)
        self.assertEqual((small.width(), small.height()), (760, 720 - 80))
        self.assertIsInstance(small.body, QtWidgets.QScrollArea)

    def test_a_closed_sheet_goes_away(self):
        """A sheet parented to the window is deleted when it closes, and
        its busy timer stops (one dead dialog per Change... click before)."""
        import shiboken6
        ws = self.ws()
        win = QtWidgets.QWidget()
        self.addCleanup(win.deleteLater)
        for close in ("cancel", "action"):
            dlg = U.open_sheet(win, S.load(ws), lambda d, how: None,
                               panel=FakePanel(ws), ws=ws)
            timer = dlg._timer
            self.assertTrue(timer.isActive())
            getattr(dlg, close).click()
            self.assertFalse(timer.isActive(), close)
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            self.assertFalse(shiboken6.isValid(dlg), close)
        self.assertEqual(win.findChildren(U.StyleSheetDialog), [])

    def test_the_palette_action_parents_the_sheet_to_the_chat_window(self):
        """The command palette closes after the pick: the sheet must not be
        its child."""
        ws = self.ws()
        win = QtWidgets.QWidget()
        self.addCleanup(win.deleteLater)
        chat = QtWidgets.QWidget(win)
        chat._busy, chat._pending = False, None
        palette = QtWidgets.QDialog(win)
        self.addCleanup(palette.deleteLater)
        st = types.SimpleNamespace(ws=ws, key="k1")
        with mock.patch.object(U, "_palette_target", return_value=(chat, st)):
            dlg = U._open_from_palette(palette)
        self.addCleanup(dlg.reject)
        self.assertIs(dlg.parent(), win)

    def test_words_find_a_style(self):
        dlg = self.sheet(None)
        dlg.words.setText("a cute pastel lamp")
        found = dlg.find_words()
        self.assertEqual(found["preset"], "bubbly")
        self.assertEqual(dlg.picked()["set_by"], "words")
        self.assertTrue(dlg.tiles["bubbly"].isChecked())
        dlg.words.setText("zzz qqq")
        self.assertIsNone(dlg.find_words())
        self.assertIn("No style matches", dlg.words_line.text())

    def test_a_new_look_keeps_the_owners_text(self):
        dlg = self.sheet(S.normalize(F.STYLE_RETRO))
        dlg.pick_preset("toy")
        self.assertEqual(dlg.picked()["personal"]["text"], "LEO")
        self.assertEqual(dlg.picked()["preset"], "toy")


# ----------------------------------------------------------------- taste
class Taste(Base):
    def test_commit_writes_the_taste(self):
        tp = U.TastePicker(self.top)
        got = []
        tp.changed.connect(got.append)
        tp.tiles["deco"].click()
        self.assertFalse(os.path.exists(self.taste))         # no autocommit
        self.assertEqual(got[-1]["preset"], "deco")
        self.assertTrue(tp.use.isChecked())
        self.assertTrue(tp.commit())
        t = S.load_taste()
        self.assertTrue(t["use_default"])
        self.assertEqual(t["default"]["preset"], "deco")
        self.assertEqual(t["recent"][0]["preset"], "deco")

    def test_autocommit(self):
        tp = U.TastePicker(self.top, autocommit=True)
        got = []
        tp.changed.connect(got.append)
        tp.tiles["faceted"].click()
        self.assertEqual(S.taste_default()["preset"], "faceted")
        tp.agent.click()
        self.assertIsNone(got[-1])
        self.assertFalse(S.load_taste()["use_default"])
        self.assertIsNone(S.taste_default())
        tp.tiles["toy"].click()
        tp.use.setChecked(False)
        self.assertIsNone(S.taste_default())

    def test_it_starts_from_the_saved_taste(self):
        self.set_taste(S.from_preset("organic", 1))
        tp = U.TastePicker(self.top)
        self.assertTrue(tp.tiles["organic"].isChecked())
        self.assertTrue(tp.use.isChecked())
        self.assertEqual(tp.picked()["palette"]["name"], "Sand")

    def test_taste_folder_is_settings_config_dir(self):
        from acadagent import settings
        env = dict(os.environ)
        env.pop("ATECH_TASTE_FILE", None)
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(os.path.dirname(S.taste_path()), settings.CONFIG_DIR)


# --------------------------------------------------------------- strings
class Strings(Base):
    def ui_strings(self):
        out = [v for k, v in U.TEXT.items() if k != "restyle_turn"]
        for pair in U.ACTION_LABELS.values():
            out += list(pair)
        out += [lab for lab, _v in U.MOTIF_CHOICES]
        ws = self.ws()
        panel = FakePanel(ws)
        dlg = self.sheet(S.load(ws), panel, ws)
        for root in (dlg, U.StyleChips(self.top), U.StyleBar(panel, self.top),
                     U.TastePicker(self.top)):
            out.append(root.windowTitle())
            for w in [root] + root.findChildren(QtWidgets.QWidget):
                for fn in ("text", "toolTip", "placeholderText", "accessibleName"):
                    v = getattr(w, fn, None)
                    if callable(v):
                        try:
                            out.append(str(v()))
                        except TypeError:
                            pass
                if isinstance(w, QtWidgets.QComboBox):
                    out += [w.itemText(i) for i in range(w.count())]
        return [s for s in out if s]

    def test_no_em_dash_and_restyle_only_in_the_turn(self):
        texts = self.ui_strings()
        self.assertGreater(len(texts), 60)
        for t in texts:
            self.assertNotIn("\u2014", t)
            self.assertNotIn("restyle", t)
            self.assertNotIn("Restyle", t)
        turn = U.TEXT["restyle_turn"]
        self.assertTrue(turn.startswith("Restyle: "))
        self.assertNotIn("\u2014", turn)


# --------------------------------------------------------------- shell hook
class ShellHook(Base):
    HOOK = "style_ui.on_project_started(p, style_ui.take_home_choice(), doc=doc)"

    def send_body(self, src):
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "start_project":
                for sub in ast.walk(node):
                    if isinstance(sub, ast.FunctionDef) and sub.name == "send":
                        return ast.get_source_segment(src, sub)
        return ""

    def hook_before_ask(self, src):
        body = self.send_body(src)
        i, j = body.find(self.HOOK), body.find("ask(text)")
        return 0 <= i < j

    def test_start_from_prompt_runs_the_hook_before_the_prompt(self):
        path = os.path.join(ADDON, "acadagent", "shell.py")
        src = _read(path)
        self.assertTrue(self.hook_before_ask(src))
        # sabotage: without the line the check fails
        self.assertFalse(self.hook_before_ask(src.replace(self.HOOK, "pass")))

    def test_send_saves_the_home_pick_then_asks(self):
        from acadagent import shell, projects_store
        ws = self.ws(model=False, style=None)
        panel = FakePanel(ws)
        seen = []
        panel.ask = lambda text: seen.append(
            (text, os.path.exists(os.path.join(ws, "style.json"))))
        U.set_home_choice(S.from_preset("deco"))
        doc = types.SimpleNamespace(Name="D")
        with mock.patch.object(projects_store, "ensure_projects_dir",
                               return_value=self.tmp), \
                mock.patch.object(projects_store, "create_project", return_value=doc), \
                mock.patch.object(shell, "_leave_home", lambda: None), \
                mock.patch.object(shell, "show_chat", lambda: panel), \
                mock.patch.object(QtCore.QTimer, "singleShot",
                                  lambda _ms, fn: fn()):
            shell.start_project("a lamp")
        self.assertEqual(seen, [("a lamp", True)])
        self.assertEqual(S.load(ws)["preset"], "deco")
        self.assertIs(U.home_choice(), U.UNSET)


if __name__ == "__main__":
    unittest.main()
