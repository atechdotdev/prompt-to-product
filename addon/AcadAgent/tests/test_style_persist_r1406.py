"""R1406: the style travels and goes back with the design.

    QT_QPA_PLATFORM=offscreen <bundled python> -m unittest -v test_style_persist_r1406

1. The project file (projects_store, INT-C14): style.json, the mood
   pictures and a look check card entry are packed into the chat and come
   back from it; an existing style.json is never overwritten.
   Sabotage: STYLE taken out of CARRIED loses the style.
2. The checkpoints (panel.py, SPEC-style g.3): a build and a design level
   keep style.json with model.py, so an undo, "Go back to this build" and a
   level rollback put the old style back with the old script. An entry
   kept before R1406 (no "style" key) leaves style.json alone.
   Sabotage: _keep_ckpt without the style copy fails the undo case.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import style_fixtures as F                             # noqa: E402
import atech_style as S                                # noqa: E402
from acadagent import projects_store as ps             # noqa: E402

try:
    import test_chat_robustness as tcr                 # noqa: F401  (HOME, Qt)
    from acadagent import panel
except Exception:                                      # noqa: BLE001
    panel = None

JPEG = b"\xff\xd8\xff\xe0" + b"mood" * 64 + b"\xff\xd9"


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atech-r1406-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def ws(self, name):
        p = os.path.join(self.tmp, name)
        os.makedirs(p, exist_ok=True)
        return p

    def read(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)


# ------------------------------------------------------- project file
class TestProjectFile(Case):
    def source(self):
        ws = self.ws("src")
        for n in ("mood_1.jpg", "mood_2.jpg"):
            with open(os.path.join(ws, n), "wb") as fh:
                fh.write(JPEG + n.encode())
        S.save(ws, dict(F.STYLE_RETRO, mood=["mood_1.jpg", "mood_2.jpg"]))
        with open(os.path.join(ws, "intent.json"), "w") as fh:
            fh.write('{"size": [100, 60, 40]}')
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write("x = 1\n")
        transcript = {"entries": [
            {"kind": "bubble", "text": "make a radio", "role": "user"},
            {"kind": "lookgate", "level": 1, "image": "lookgate_1.png",
             "choice": "go_on", "seconds_left": 0, "critic": None, "redo": 0,
             "widget": "not kept"}]}
        return ws, transcript

    def round_trip(self, path_name="p.FCStd"):
        ws, transcript = self.source()
        members = ps.pack_chat(transcript, ws, "u-1")
        p = os.path.join(self.tmp, path_name)
        import zipfile
        with zipfile.ZipFile(p, "w") as zf:
            zf.writestr("Document.xml", "<Document/>")
            for name, data in members.items():
                zf.writestr(name, data)
        bundle = ps.read_chat(p)
        dst = self.ws("dst")
        kept = ps.unpack_chat(bundle, dst)
        return ws, dst, members, kept

    def test_pack_unpack_round_trip(self):
        ws, dst, members, kept = self.round_trip()
        self.assertIn(ps.CHAT_FILES + "style.json", members)
        self.assertNotIn(ps.CHAT_FILES + "model.py", members)       # never the script
        self.assertEqual(self.read(os.path.join(dst, "style.json")),
                         self.read(os.path.join(ws, "style.json")))
        for n in ("mood_1.jpg", "mood_2.jpg"):
            self.assertEqual(self.read(os.path.join(dst, n)), self.read(os.path.join(ws, n)))
        self.assertEqual(S.load(dst)["mood"], ["mood_1.jpg", "mood_2.jpg"])
        self.assertEqual(S.load(dst)["palette"]["name"], "Walnut")
        gate = [e for e in kept["entries"] if e["kind"] == "lookgate"]
        self.assertEqual(gate, [{"kind": "lookgate", "level": 1, "image": "lookgate_1.png",
                                 "choice": "go_on", "seconds_left": 0, "critic": None,
                                 "redo": 0}])

    def test_sabotage_without_style_in_carried(self):
        self.patch(ps, "CARRIED", (ps.INTENT,))
        ws, dst, members, kept = self.round_trip()
        self.assertNotIn(ps.CHAT_FILES + "style.json", members)
        self.assertFalse(os.path.exists(os.path.join(dst, "style.json")))
        self.assertIsNone(S.load(dst))

    def test_existing_style_is_never_overwritten(self):
        ws, transcript = self.source()
        bundle = {"files": {"style.json": b'{"preset": "toy"}'}, "transcript": transcript}
        dst = self.ws("dst")
        S.save(dst, {"preset": "deco"})
        ps.unpack_chat(bundle, dst)
        self.assertEqual(S.load(dst)["preset"], "deco")
        other = self.ws("other")
        ps.unpack_chat(bundle, other, allow_intent=False)            # not the owner's file
        self.assertFalse(os.path.exists(os.path.join(other, "style.json")))
        ps.unpack_chat(bundle, other)
        self.assertEqual(S.load(other)["preset"], "toy")

    def test_contract_names(self):
        self.assertEqual(ps.STYLE, "style.json")
        self.assertEqual(ps.CARRIED, ("intent.json", "style.json", "setup.json"))
        self.assertEqual(ps._ENTRY_FIELDS["lookgate"],
                         ("level", "image", "choice", "seconds_left", "critic", "redo"))


# -------------------------------------------------------- checkpoints
@unittest.skipIf(panel is None, "panel.py needs the bundled python (PySide6)")
class TestCheckpoints(Case):
    def setUp(self):
        super().setUp()
        self.w = self.ws("chat")

    def model(self, text):
        p = os.path.join(self.w, "model.py")
        if os.path.exists(p):
            os.unlink(p)
        with open(p, "w") as fh:
            fh.write(text)

    def style_bytes(self):
        p = os.path.join(self.w, "style.json")
        return self.read(p) if os.path.exists(p) else None

    def two_builds(self):
        """Build 1 with the Teal palette, build 2 after a palette change to
        Walnut. Returns (data, teal bytes, walnut bytes)."""
        S.save(self.w, S.from_preset("retro", "Teal"))
        self.model("teal = 1\n")
        teal = self.style_bytes()
        self.assertEqual(panel.record_build(self.w, {"r": 1}, 5, "h1",
                                            base={"script": None, "intent": None,
                                                  "record": None}), 1)
        S.save(self.w, S.from_preset("retro", "Walnut"))
        self.model("walnut = 1\n")
        walnut = self.style_bytes()
        self.assertEqual(panel.record_build(self.w, {"r": 2}, 6, "h2"), 2)
        self.assertNotEqual(teal, walnut)
        return panel.load_builds(self.w), teal, walnut

    def test_undo_puts_the_old_style_back(self):
        data, teal, walnut = self.two_builds()
        self.assertIs(data["builds"][-1]["style"], True)
        self.assertNotIn("style", data["builds"][0])       # the base: left alone
        self.assertTrue(panel.restore_build(self.w, panel.find_build(data, 1)))
        self.assertEqual(self.style_bytes(), teal)
        self.assertEqual(self.read(os.path.join(self.w, "model.py")), b"teal = 1\n")
        self.assertEqual(os.stat(os.path.join(self.w, "style.json")).st_mode & 0o777, 0o444)
        self.assertTrue(panel.restore_build(self.w, panel.find_build(data, 2)))   # redo
        self.assertEqual(self.style_bytes(), walnut)

    def test_sabotage_keep_without_the_style_copy(self):
        real = panel._keep_ckpt
        self.patch(panel, "_keep_ckpt",
                   lambda ws, n, code, intent, style=None: real(ws, n, code, intent))
        data, teal, walnut = self.two_builds()
        panel.restore_build(self.w, panel.find_build(data, 1))
        self.assertNotEqual(self.style_bytes(), teal, "sabotage still restored the style")

    def test_build_without_style_removes_it_on_undo(self):
        self.model("plain = 1\n")
        panel.record_build(self.w, None, 1, "h1",
                           base={"script": None, "intent": None, "record": None})
        S.save(self.w, {"preset": "toy"})
        self.model("toy = 1\n")
        panel.record_build(self.w, None, 2, "h2")
        data = panel.load_builds(self.w)
        self.assertIs(panel.find_build(data, 1)["style"], False)
        panel.restore_build(self.w, panel.find_build(data, 1))
        self.assertIsNone(self.style_bytes())

    def test_old_entry_leaves_the_style_alone(self):
        data, teal, walnut = self.two_builds()
        entry = dict(panel.find_build(data, 1))
        entry.pop("style")
        self.assertTrue(panel.restore_build(self.w, entry))
        self.assertEqual(self.style_bytes(), walnut)
        self.assertEqual(self.read(os.path.join(self.w, "model.py")), b"teal = 1\n")

    def test_dropped_builds_drop_their_style(self):
        self.two_builds()
        ck = os.path.join(self.w, panel.BUILD_CKPT_STYLE % 2)
        self.assertTrue(os.path.isfile(ck))
        panel._drop_ckpt(self.w, 2)
        self.assertFalse(os.path.exists(ck))

    def test_level_rollback_puts_the_old_style_back(self):
        S.save(self.w, S.from_preset("retro", "Teal"))
        teal = self.style_bytes()
        self.model("level1 = 1\n")
        self.assertTrue(panel.save_level_checkpoint(self.w, 1))
        S.save(self.w, S.from_preset("retro", "Cherry"))
        self.model("level2 = 1\n")
        self.assertTrue(panel.restore_level_checkpoint(self.w, 1))
        self.assertEqual(self.style_bytes(), teal)
        self.assertEqual(os.stat(os.path.join(self.w, "style.json")).st_mode & 0o777, 0o444)

    def test_level_without_style_removes_it(self):
        self.model("level1 = 1\n")
        panel.save_level_checkpoint(self.w, 1)
        S.save(self.w, {"preset": "toy"})
        panel.restore_level_checkpoint(self.w, 1)
        self.assertIsNone(self.style_bytes())

    def test_old_level_checkpoint_leaves_the_style_alone(self):
        self.model("level1 = 1\n")
        panel.save_level_checkpoint(self.w, 1)
        os.unlink(os.path.join(self.w, panel.LEVEL_CKPT_STYLE % 1))   # kept before R1406
        S.save(self.w, {"preset": "toy"})
        before = self.style_bytes()
        panel.restore_level_checkpoint(self.w, 1)
        self.assertEqual(self.style_bytes(), before)

    def base_then_build(self, base_style, sabotage=False):
        """The workspace before the chat's first build (model.py and
        `base_style`) kept by the panel's own _keep_base, then build 1
        with the Walnut palette. Returns (build 0 entry, walnut bytes)."""
        import types
        if base_style is not None:
            S.save(self.w, base_style)
        self.model("base = 1\n")
        state = types.SimpleNamespace(ws=self.w, prev={"r": 0}, builds=None)
        panel.AgentPanel._keep_base(panel.AgentPanel.__new__(panel.AgentPanel), state)
        base = dict(state.base_ckpt)
        if sabotage:
            base.pop("style", None)          # the base checkpoint before the fix
        S.save(self.w, S.from_preset("retro", "Walnut"))
        self.model("walnut = 1\n")
        walnut = self.style_bytes()
        self.assertEqual(panel.record_build(self.w, {"r": 1}, 5, "h1", base=base), 1)
        return panel.find_build(panel.load_builds(self.w), 0), walnut

    def test_undo_to_the_base_puts_its_style_back(self):
        teal = S.from_preset("retro", "Teal")
        entry, walnut = self.base_then_build(teal)
        self.assertIs(entry["style"], True)
        self.assertTrue(panel.restore_build(self.w, entry))
        self.assertEqual(self.read(os.path.join(self.w, "model.py")), b"base = 1\n")
        self.assertEqual(json.loads(self.style_bytes().decode("utf-8"))["palette"]["name"],
                         "Teal")
        self.assertNotEqual(self.style_bytes(), walnut)

    def test_undo_to_a_base_without_style_removes_it(self):
        entry, _walnut = self.base_then_build(None)
        self.assertIs(entry["style"], False)
        self.assertTrue(panel.restore_build(self.w, entry))
        self.assertIsNone(self.style_bytes())

    def test_sabotage_base_without_the_style_key(self):
        entry, walnut = self.base_then_build(S.from_preset("retro", "Teal"), sabotage=True)
        self.assertNotIn("style", entry)
        panel.restore_build(self.w, entry)
        self.assertEqual(self.style_bytes(), walnut, "a base without the key left it alone")

    def test_builds_file_records_the_style_flag(self):
        self.two_builds()
        with open(os.path.join(self.w, panel.BUILDS_FILE)) as fh:
            saved = json.load(fh)
        self.assertEqual([e.get("style") for e in saved["builds"]], [None, True, True])


if __name__ == "__main__":
    unittest.main()
