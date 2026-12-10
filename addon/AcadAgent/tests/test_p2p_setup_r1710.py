"""R1710: the New project sheet's form as data (agent_kit/p2p_setup.py),
and where it goes: the brief (p2p_brief, p2p_ws), the project's own build
mode (hw_mode) and the project file (projects_store.CARRIED). Pure
Python: no Qt, no FreeCAD.

    cd addon/AcadAgent/tests && python3 -m unittest test_p2p_setup_r1710 -v

Each block has a sabotage test: the rule broken on purpose, the check
seen to fail.
"""
import ast
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
PKG = os.path.join(ADDON, "acadagent")
KIT = os.path.join(PKG, "agent_kit")
for _p in (ADDON, KIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import p2p_brief as B  # noqa: E402
import p2p_setup as P  # noqa: E402


class Tmp(unittest.TestCase):
    def tmp(self):
        d = tempfile.mkdtemp(prefix="r1710_")
        self.addCleanup(shutil.rmtree, d, True)
        return d


# ------------------------------------------------------------- the form
class TestForm(Tmp):
    def test_default(self):
        d = P.default()
        self.assertEqual(d["v"], 1)
        self.assertEqual(d["mode"], "product")
        self.assertEqual(d["size"], {"kind": "auto", "mm": [0, 0, 0]})
        self.assertEqual(d["modules"], "auto")
        self.assertEqual(d["printer"], "any")
        self.assertEqual(d["material"], "PLA")
        self.assertIs(d["ask_first"], True)
        self.assertEqual(d["references"], [])
        self.assertEqual(P.clean(d), d)
        self.assertEqual(P.problems(d), [])

    def test_clean_never_raises(self):
        bad = [None, 1, "x", [], [1, 2], {"mode": 3}, {"size": "huge"},
               {"size": {"kind": "custom", "mm": "a"}}, {"modules": "all"},
               {"modules": [None, 3, {"module": 5}, {"module": "button", "count": "x"}]},
               {"printer": ["a1"]}, {"material": 7}, {"ask_first": "no"},
               {"references": "a.png"}, {"prompt": {"a": 1}},
               {"size": {"kind": "custom", "mm": [float("nan"), 1e99, -5]}},
               {"modules": [{"module": "button", "count": float("inf")}]}]
        for v in bad:
            out = P.clean(v)
            self.assertEqual(set(out), set(P.default()), v)
            self.assertIn(out["mode"], P.MODES)

    def test_unknown_keys_are_dropped(self):
        out = P.clean({"mode": "cad", "secret": 1, "v": 99})
        self.assertNotIn("secret", out)
        self.assertEqual(out["v"], 1)
        self.assertEqual(out["mode"], "cad")

    def test_modes_and_hw_names(self):
        self.assertEqual(P.clean({"mode": "cad_only"})["mode"], "cad")
        self.assertEqual(P.clean({"mode": "electronics"})["mode"], "product")
        self.assertEqual(P.hw_mode({"mode": "cad"}), "cad_only")
        self.assertEqual(P.hw_mode({}), "electronics")

    def test_sizes(self):
        self.assertIsNone(P.size_mm({}))
        self.assertEqual(P.size_mm({"size": {"kind": "pocket"}}), [120, 75, 30])
        self.assertEqual(P.size_mm({"size": {"kind": "hand"}}),
                         list(B.SIZE_CLASSES["palm"][1]))
        self.assertEqual(P.size_mm({"size": {"kind": "custom", "mm": [150, 0, 80]}}),
                         [150, None, 80])
        c = P.clean({"size": {"kind": "custom", "mm": [3, 5000, 0]}})
        self.assertEqual(c["size"]["mm"], [10, 2000, 0])
        # a custom size with no side is no size: the agent decides
        self.assertEqual(P.clean({"size": {"kind": "custom", "mm": [0, 0, 0]}})["size"]["kind"],
                         "auto")
        self.assertIn("pocket", P.size_words({"size": {"kind": "pocket"}}))
        self.assertEqual(P.size_words({"size": {"kind": "custom", "mm": [150, 0, 80]}}),
                         "at most 150 x any x 80 mm")

    def test_modules(self):
        c = P.clean({"modules": [{"module": "button", "count": 2}, "light",
                                 {"module": "button", "count": 1},
                                 {"module": "usbc", "count": 1},
                                 {"module": "warp_drive", "count": 1},
                                 {"module": "speaker", "count": 0}]})
        self.assertEqual(c["modules"], [{"module": "button", "count": 3},
                                        {"module": "light", "count": 1}])
        self.assertEqual(P.module_count(c), 4)
        self.assertEqual(P.module_name("pir"), "Motion sensor")

    def test_every_offered_module_is_in_the_library(self):
        lib = P.library_modules()
        if lib is None:
            self.skipTest("no models/presets.yaml here")
        # R1785: every module the form names, less the ones that are held
        # back (atech_catalog): Atech makes or sells no such module
        import atech_catalog
        held = set(atech_catalog.held())
        self.assertEqual(held, {"pir", "load_cell", "power_jack", "robot_arm",
                                "stepper_motor"})
        self.assertEqual([k for k, _n in P.catalog()],
                         [k for k, _n in P.MODULE_NAMES if k not in held])
        self.assertNotIn("usbc", [k for k, _n in P.catalog()])
        for k, _n in P.MODULE_NAMES:
            self.assertIn(k, lib)

    def test_catalog_follows_the_library(self):
        d = self.tmp()
        p = os.path.join(d, "presets.yaml")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("button:\n  display_name: Button\n  category: module\n"
                     "n20_wheel:\n  category: wheel\nlight:\n  category: module\n")
        self.assertEqual(P.catalog([p]), [("button", "Button"), ("light", "Light")])
        import atech_catalog
        self.assertEqual(len(P.catalog([os.path.join(d, "none.yaml")])),
                         len([k for k, _n in P.MODULE_NAMES if atech_catalog.is_offered(k)]))

    def test_printers(self):
        keys = P.printer_keys()
        self.assertIn("a1mini", keys)
        self.assertEqual(P.clean({"printer": "a1mini"})["printer"], "a1mini")
        self.assertEqual(P.clean({"printer": "ender3"})["printer"], "any")
        self.assertIsNone(P.printer("any"))
        self.assertEqual(P.printer("a1mini")[1], (180.0, 180.0, 180.0))
        self.assertEqual(P.clean({"material": "petg"})["material"], "PETG")
        self.assertEqual(P.clean({"material": "ABS"})["material"], "PLA")


class TestProblems(Tmp):
    def test_too_many_modules(self):
        d = {"modules": [{"module": "light", "count": 12},
                         {"module": "speaker", "count": 1}]}
        probs = P.problems(d)
        self.assertEqual(len(probs), 1)
        self.assertIn("room for 12 modules", probs[0])
        self.assertIn("you picked 13", probs[0])

    def test_a_button_may_use_the_reset_port(self):
        d = {"modules": [{"module": "light", "count": 12},
                         {"module": "button", "count": 1}]}
        self.assertEqual(P.problems(d), [])

    def test_sabotage_one_more_is_too_many(self):
        d = {"modules": [{"module": "light", "count": 12},
                         {"module": "button", "count": 2}]}
        self.assertTrue(P.problems(d))

    def test_empty_pick_and_cad(self):
        # "I'll pick them" with nothing picked asks for a module or "auto"
        self.assertEqual(P.problems({"modules": []}),
                         ["Pick at least one module, or let the agent choose."])
        self.assertEqual(P.problems({"modules": [{"module": "light", "count": 0}]}),
                         ["Pick at least one module, or let the agent choose."])
        many = [{"module": "light", "count": 12}] * 3
        self.assertEqual(P.problems({"mode": "cad", "modules": many}), [],
                         "a shape only has no modules to fit")
        self.assertEqual(P.problems("garbage"), [])


class TestAgentText(Tmp):
    def test_the_choices_in_words(self):
        d = {"mode": "product", "size": {"kind": "pocket"},
             "modules": [{"module": "button", "count": 2}],
             "printer": "a1mini", "material": "PETG"}
        t = P.agent_text(d)
        self.assertTrue(t.startswith("THE PERSON'S CHOICES"))
        for words in ("working product", "fits in a pocket", "2 x button",
                      "USB-C", "Bambu Lab A1 mini", "180 x 180 x 180", "PETG"):
            self.assertIn(words, t)
        cad = P.agent_text({"mode": "cad"})
        self.assertIn("shape only", cad)
        self.assertNotIn("Atech modules", cad)
        self.assertIn("Size: yours to choose.", P.agent_text({}))

    def test_no_ask_first_instruction_yet(self):
        # only stored: the step that uses it comes later
        self.assertNotIn("ask", P.agent_text({"ask_first": True}).lower().replace(
            "do not ask about them", ""))


class TestFiles(Tmp):
    def test_round_trip(self):
        d = self.tmp()
        form = {"prompt": "a lamp", "mode": "cad", "printer": "p1s",
                "size": {"kind": "custom", "mm": [100, 50, 0]}}
        path = P.save(form, d)
        self.assertEqual(path, os.path.join(d, "setup.json"))
        self.assertEqual(P.load(d), P.clean(form))
        self.assertEqual(os.listdir(d), ["setup.json"], "no temp file left")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["mode"], "cad")

    def test_bad_files(self):
        d = self.tmp()
        self.assertIsNone(P.load(d))
        self.assertIsNone(P.load(None))
        with open(os.path.join(d, "setup.json"), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertIsNone(P.load(d))
        with open(os.path.join(d, "setup.json"), "w", encoding="utf-8") as fh:
            fh.write(" " * (P.MAX_BYTES + 1))
        self.assertIsNone(P.load(d))
        self.assertIsNone(P.loads(b"[1, 2]"))
        self.assertEqual(P.loads(b'{"mode": "cad"}')["mode"], "cad")

    def test_save_where_it_cannot(self):
        d = self.tmp()
        f = os.path.join(d, "file")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("x")
        self.assertIsNone(P.save({}, os.path.join(f, "sub")))


class TestPortable(unittest.TestCase):
    """Nothing that blocks the Windows port: stdlib only, no POSIX-only
    module, every open() text call with an encoding, os.path joins."""
    FILES = (os.path.join(KIT, "p2p_setup.py"), os.path.join(PKG, "newproject_ui.py"))
    POSIX = {"fcntl", "pwd", "grp", "termios", "resource", "pty", "tty", "posix"}

    def scan(self, src):
        tree = ast.parse(src)
        bad = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) \
                    else [node.module or ""]
                bad += ["import %s" % n for n in names if n.split(".")[0] in self.POSIX]
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "open":
                kws = {k.arg for k in node.keywords}
                mode = node.args[1].value if len(node.args) > 1 and \
                    isinstance(node.args[1], ast.Constant) else "r"
                if "b" not in mode and "encoding" not in kws:
                    bad.append("open() without encoding at line %d" % node.lineno)
            if isinstance(node, ast.Attribute) and node.attr in (
                    "getuid", "geteuid", "fork", "setsid", "killpg", "getpgid"):
                bad.append("os.%s at line %d" % (node.attr, node.lineno))
        return bad

    def test_portable(self):
        for f in self.FILES:
            with open(f, encoding="utf-8") as fh:
                self.assertEqual(self.scan(fh.read()), [], f)

    def test_p2p_setup_is_stdlib_only(self):
        with open(self.FILES[0], encoding="utf-8") as fh:
            src = fh.read()
        for mod in ("PySide6", "FreeCAD", "Qt"):
            self.assertNotIn("import %s" % mod, src)

    def test_sabotage_the_scan_sees_a_bare_open(self):
        self.assertTrue(self.scan("open('x')\nimport fcntl\n"))


# ------------------------------------------------------------- the brief
class TestBrief(Tmp):
    PROMPT = "a desk buddy with a button that plays a sound"

    def ws(self, form=None):
        d = self.tmp()
        if form is not None:
            P.save(form, d)
        return d

    def test_without_a_setup_nothing_changes(self):
        a = B.brief(self.PROMPT)
        b = B.brief(self.PROMPT, ws=self.ws())
        self.assertEqual(a, b)
        self.assertIn(B.QUESTION_SIZE, a["questions"])
        self.assertNotIn("setup", a)

    def test_a_mode_only_setup_changes_nothing(self):
        # the sidebar switch on an old project writes a setup with the mode
        # only (from_sheet False): the brief stays a reading of the prompt
        b = B.brief(self.PROMPT, ws=self.ws({"mode": "cad", "from_sheet": False}))
        self.assertEqual(b, B.brief(self.PROMPT))

    def test_size_and_modules_are_the_persons_choice(self):
        ws = self.ws({"prompt": self.PROMPT, "size": {"kind": "pocket"},
                      "modules": [{"module": "light", "count": 2}],
                      "printer": "a1mini", "material": "PETG"})
        b = B.brief(self.PROMPT, ws=ws)
        self.assertEqual(b["size"]["max_mm"], [120, 75, 30])
        self.assertIn("the person's choice", b["size"]["words"])
        self.assertEqual([(m["module"], m["count"]) for m in b["modules"]],
                         [("light", 2), ("usbc", 1)])
        self.assertEqual(b["printer"]["key"], "a1mini")
        self.assertEqual(b["material"], "PETG")
        self.assertNotIn(B.QUESTION_SIZE, b["questions"])
        self.assertNotIn(B.QUESTION_MODULES, b["questions"])
        md = B.markdown(b)
        self.assertIn("## The person's choices", md)
        self.assertIn("Bambu Lab A1 mini", md)
        self.assertIn("The person's choice: ", B.agent_text(b))
        self.assertTrue(any(a["kind"] == "size" and a["max_mm"] == [120, 75, 30]
                            for a in b["acceptance"]))

    def test_auto_answers_the_questions_too(self):
        b = B.brief("a gadget", ws=self.ws({"prompt": "a gadget"}))
        self.assertNotIn(B.QUESTION_SIZE, b["questions"])
        self.assertNotIn(B.QUESTION_MODULES, b["questions"])
        self.assertIsNone(b["size"]["max_mm"], "the agent decides the size")

    def test_cad_only_is_a_print(self):
        b = B.brief(self.PROMPT, ws=self.ws({"prompt": self.PROMPT, "mode": "cad"}))
        self.assertTrue(b["print_only"])
        self.assertEqual(b["modules"], [])
        self.assertNotIn(B.QUESTION_POWER, b["questions"])
        self.assertIn("A print: no Atech board or modules.", B.agent_text(b))

    def test_sabotage_without_apply_setup_the_question_stays(self):
        ws = self.ws({"prompt": self.PROMPT, "size": {"kind": "pocket"}})
        with mock.patch.object(B, "apply_setup", lambda b, s: b):
            b = B.brief(self.PROMPT, ws=ws)
        self.assertIn(B.QUESTION_SIZE, b["questions"])

    def test_update_keeps_the_choices(self):
        ws = self.ws({"prompt": self.PROMPT, "size": {"kind": "pocket"}})
        b = B.brief(self.PROMPT, ws=ws)
        nb = B.update(b, "add a light")
        self.assertEqual(nb["setup"], b["setup"])
        self.assertNotIn(B.QUESTION_SIZE, nb["questions"])


class TestWorkspaceTurn(Tmp):
    def setUp(self):
        from acadagent import p2p_ws
        self.W = p2p_ws

    def test_a_short_prompt_from_the_sheet_gets_a_brief(self):
        ws = self.tmp()
        self.assertIsNone(self.W.on_user_turn(ws, "a vase"), "two words: no brief")
        P.save({"prompt": "a vase", "size": {"kind": "hand"}}, ws)
        b = self.W.on_user_turn(ws, 'a vase\n\nReference files: "/tmp/x.png"')
        self.assertIsNotNone(b)
        self.assertEqual(b["prompt"], "a vase", "the paths are not read as words")
        self.assertTrue(os.path.isfile(os.path.join(ws, "BRIEF.md")))
        with open(os.path.join(ws, "BRIEF.md"), encoding="utf-8") as fh:
            self.assertIn("fits in a hand", fh.read())

    def test_sabotage_another_message_is_not_the_sheets(self):
        ws = self.tmp()
        P.save({"prompt": "a lamp"}, ws)
        self.assertIsNone(self.W.sheet_prompt(ws, "hi"))
        self.assertIsNone(self.W.on_user_turn(ws, "hi there"))


# ------------------------------------------------------ the project's mode
class TestHwMode(unittest.TestCase):
    def setUp(self):
        from acadagent import hw_mode
        self.hw = hw_mode
        self._env = os.environ.pop(hw_mode.ENV, None)
        self.addCleanup(hw_mode.set_project_source, None)

    def tearDown(self):
        os.environ.pop(self.hw.ENV, None)
        if self._env is not None:
            os.environ[self.hw.ENV] = self._env

    def test_order(self):
        hw = self.hw
        cfg = {hw.KEY: "electronics"}
        self.assertEqual(hw.get(cfg), "electronics")
        hw.set_project_source(lambda: "cad_only")
        self.assertEqual(hw.get(cfg), "cad_only", "the project's own mode wins")
        self.assertFalse(hw.electronics(cfg))
        self.assertEqual(hw.get(cfg, project=False), "electronics")
        os.environ[hw.ENV] = "electronics"
        self.assertEqual(hw.get(cfg), "electronics", "the environment wins over all")

    def test_old_projects_follow_the_setting(self):
        hw = self.hw
        hw.set_project_source(lambda: None)
        self.assertEqual(hw.get({hw.KEY: "cad_only"}), "cad_only")
        hw.set_project_source(lambda: 1 / 0)
        self.assertEqual(hw.get({hw.KEY: "cad_only"}), "cad_only", "a failing source")
        hw.set_project_source(lambda: "both")
        self.assertEqual(hw.get({}), "electronics")

    def test_board_default_follows_the_project(self):
        from acadagent import build
        with mock.patch.object(build, "library_available", lambda: True):
            self.hw.set_project_source(lambda: "cad_only")
            self.assertFalse(build.board_default())
            self.hw.set_project_source(lambda: "electronics")
            self.assertTrue(build.board_default())


class TestProjectFile(Tmp):
    def test_the_file_carries_the_setup(self):
        from acadagent import projects_store as ps
        self.assertIn("setup.json", ps.CARRIED)
        d = self.tmp()
        f = os.path.join(d, "p.FCStd")
        with zipfile.ZipFile(f, "w") as zf:
            zf.writestr("Document.xml", "<x/>")
            zf.writestr(ps.CHAT_FILES + "setup.json", json.dumps({"mode": "cad"}))
            zf.writestr(ps.CHAT_FILES + "big.png", b"0" * 10)
        self.assertEqual(json.loads(ps.read_carried(f, "setup.json"))["mode"], "cad")
        self.assertIsNone(ps.read_carried(f, "big.png"), "only carried files")
        self.assertIsNone(ps.read_carried(os.path.join(d, "none.FCStd"), "setup.json"))
        self.assertIsNone(ps.read_carried(f, "setup.json", limit=3))
        bundle = ps.read_chat(f)
        self.assertIsNone(bundle, "no chat.json: no chat")
        ws = self.tmp()
        ps.unpack_chat({"files": {"setup.json": b'{"mode": "cad"}'}, "transcript": {}}, ws)
        self.assertEqual(P.load(ws)["mode"], "cad")


if __name__ == "__main__":
    unittest.main()
