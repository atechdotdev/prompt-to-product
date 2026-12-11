"""R1787: what the app knows about a module is in ONE place, most of it
brought in from atech_docs; and the library has the microSD module and
Atech's own CO2 sensor (agent_kit/modules/, agent_kit/atech_catalog.py,
tools/vendor_atech.py, projects/release_stl.py).

Julius, 2026-12-11: "We should definitely define the information about
each module in one place (in a reasonable config format such that it can
be read programmatically where needed). For the most part we should vendor
from atech_docs [...]. Usage information like what each module can be
useful for can be defined here for now [...]. There should be a model for
the SD card reader, there is one used in studio. Double check the models
used here against the ones in studio."

No network, no atech_docs, no SDK. The FreeCAD class needs
$ATECH_FREECADCMD (the dev tree's freecadcmd) and skips without it.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
APP = os.path.join(os.path.dirname(HERE), "acadagent")
KIT = os.path.join(APP, "agent_kit")
MODELS = os.path.join(REPO, "models")
for p in (KIT, os.path.join(REPO, "tools"), os.path.dirname(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import atech_catalog as C   # noqa: E402
import atech_firmware as fw   # noqa: E402
import vendor_atech as V   # noqa: E402

FREECADCMD = os.environ.get("ATECH_FREECADCMD")
#: The modules a `[...]` key literal may still name in the app's code, by
#: file: rules measured for one module, not tables (modules/README.md says
#: which and why). A new table of modules anywhere else fails
#: test_no_file_keeps_a_table_of_its_own.
RULES_THAT_NAME_MODULES = {
    "agent_kit/p2p_manual.py": 2,       # how a behaviour's sentence begins, by trigger
    "agent_kit/atech_fit.py": 1,        # the FIT table's "face_open" shares, by kind
}


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def stl_box(path):
    """(lo, hi) of a binary STL's points, with the standard library only."""
    with open(path, "rb") as fh:
        b = fh.read()
    n = struct.unpack("<I", b[80:84])[0]
    lo, hi = [1e9] * 3, [-1e9] * 3
    for i in range(n):
        v = struct.unpack("<9f", b[84 + 50 * i + 12:84 + 50 * i + 48])
        for k in range(9):
            lo[k % 3] = min(lo[k % 3], v[k])
            hi[k % 3] = max(hi[k % 3], v[k])
    return lo, hi


def presets():
    """{module: display_name} of models/presets.yaml (category: module),
    read without a YAML reader."""
    with open(os.path.join(MODELS, "presets.yaml"), encoding="utf-8") as fh:
        text = fh.read()
    out = {}
    for m in re.finditer(r"(?m)^([a-z_0-9]+):\s*\n((?:[ \t]+.*\n?|\n)*)", text):
        body = m.group(2)
        if re.search(r"(?m)^\s+category:\s*module\s*$", body):
            out[m.group(1)] = re.search(r"(?m)^\s+display_name:\s*(.+?)\s*$", body).group(1)
    return out


class Records(unittest.TestCase):
    """One record per module, sound, and the only place a fact is written."""

    def test_the_records_are_sound(self):
        self.assertEqual(C.record_problems(), [])
        recs = C.records()
        self.assertEqual(set(recs), set(presets()), "one record per module of the library")
        self.assertGreaterEqual(len(recs), 21)
        for name, label in presets().items():
            self.assertEqual(C.get(name, "label"), label, name)
        # every module a new design may use says what it needs of the product
        for m in C.offered():
            self.assertTrue(C.get(m, "use.needs"), m)
        # the orders name every module that has the words
        self.assertEqual(sorted(C.order("sheet") + ["usbc"]), sorted(recs))

    def test_a_mistake_in_a_record_is_seen(self):
        d = tempfile.mkdtemp(prefix="atech-r1787-")
        self.addCleanup(shutil.rmtree, d, True)
        for n in os.listdir(C.MODULES):
            if n.endswith(".toml"):
                shutil.copy(os.path.join(C.MODULES, n), d)
        self.assertEqual(C.record_problems(d), [])

        def edit(name, old, new):
            p = os.path.join(d, name + ".toml")
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn(old, text)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new, 1))
        edit("button", "[words]\nasks = ", "[words]\nask = ")            # a mistyped key
        edit("light", "\nneeds = ", "\nneed = ")                         # ... and a missing fact
        edit("screen", 'instance = "screen"', 'instance = "btn"')        # two modules, one name
        edit("knob", "[atech]", "[atech]\nprice = 12")
        edit("_order", '"robot_arm"', '"robot_arn"')
        bad = "\n".join(C.record_problems(d))
        self.assertIn("button.toml: unknown key words.ask", bad)
        self.assertIn("light.toml: unknown key use.need", bad)
        self.assertIn("light.toml: use.needs is missing", bad)
        self.assertIn("carry the same firmware name 'btn'", bad)
        self.assertIn("knob.toml: unknown key atech.price", bad)
        self.assertIn("names 'robot_arn', which has no record", bad)
        edit("speaker", 'sealed = "a speaker nobody can hear"\n', "")
        self.assertIn("speaker.toml: check.placed_open needs check.open and check.sealed",
                      "\n".join(C.record_problems(d)))
        # a record that is not TOML at all is named, and the others are still read
        with open(os.path.join(d, "button.toml"), "w") as fh:
            fh.write("name = \n")
        import atech_records
        recs, _order, bad = atech_records._load(d)
        self.assertIn("button.toml cannot be read", bad[0])
        self.assertNotIn("button", recs)
        self.assertIn("light", recs)
        self.assertIn("button.toml cannot be read", C.record_problems(d)[0])
        self.assertIn("the module records are missing", C.record_problems(d + "/none")[0])

    def test_the_tables_of_the_app_are_the_records(self):
        import atech_electrical as E
        import atech_geom
        import p2p_accept
        import p2p_brief
        import p2p_manual
        import p2p_plan
        import p2p_qa
        import p2p_setup
        from acadagent import board_look, modules_page, shop, simulate
        col = C.column
        self.assertEqual(C.DOCS_ID["light"], "neopixel_grid")
        self.assertIsNone(C.DOCS_ID["pir"])
        self.assertEqual(fw.SDK_ID["light"], "neopixel")
        self.assertIsNone(fw.SDK_ID["usbc"])
        self.assertEqual(fw.INSTANCE["st7735_tft"], "screen")
        # the words, in the order they are tried
        self.assertEqual(list(p2p_brief.MODULE_WORDS), C.order("asks"))
        self.assertEqual(p2p_brief.MODULE_WORDS["button"][:2], ["push button", "push-button"])
        self.assertEqual(p2p_brief.FALSE_FRIENDS["knob"], ["door knob", "doorknob"])
        self.assertEqual([m for m, _w in p2p_brief.TRIGGERS], C.order("when"))
        self.assertEqual(p2p_brief.TRIGGERS[-1][0], "timer")
        self.assertIn("countdown", p2p_brief.TRIGGERS[-1][1])
        self.assertEqual([m for m, _w in p2p_brief.ACTIONS],
                         ["speaker", "light", "screen", "dc_motor", "stepper_motor"])
        self.assertEqual(p2p_brief.module_label("distance_sensor"), "a distance sensor")
        self.assertEqual([m for m, _n in p2p_setup.MODULE_NAMES], C.order("sheet"))
        self.assertEqual(p2p_setup.module_name("pir"), "Motion sensor")
        self.assertEqual(p2p_setup.module_name("usbc"), "USB-C")
        self.assertEqual(E.FACTS["screen"]["lines"],
                         {"A1": "DC", "B1": "CS", "A2": "MOSI", "B2": "SCLK"})
        self.assertEqual(E.PLANNING_MA["speaker"][0], 700)
        self.assertIn("_board", E.PLANNING_MA)
        self.assertEqual(sorted(E.OWN_SUPPLY), ["robot_arm", "stepper_motor"])
        self.assertEqual(E.NAMES["temp_humidity"], "Temp / Humidity")
        self.assertEqual(p2p_qa.BRINGUP["button"],
                         ("Press the button.", "The firmware sees each press once."))
        self.assertEqual(p2p_manual.MODULE_NOTES["button"], ("Press the button.", None, None))
        self.assertEqual(p2p_plan.SHAFT_MODULES, ("dc_motor", "stepper_motor"))
        self.assertEqual(p2p_plan.EXTRA_SIZE["big_screen"], 2)
        self.assertEqual(atech_geom.OPEN_KINDS["usbc"], "USB-C socket")
        self.assertEqual(set(atech_geom.SEE_THROUGH_MODULES),
                         {"light", "screen", "distance_sensor"})
        for m in atech_geom.PLACED_OPEN:        # each has the words for a sealed one
            self.assertTrue(C.get(m, "check.sealed"), m)
            self.assertIn(m, atech_geom.OPEN_KINDS)
        self.assertEqual(atech_geom.SOUND_MIN_PCT, {"microphone": 3.0, "speaker": 3.0})
        self.assertEqual(shop.SHOP_SLUGS["motherboard_14_port"], "frame-2")
        self.assertEqual(shop.SHOP_SLUGS["light"], "led-grid")
        self.assertEqual(shop.SHOP_NAMES["co2-sensor"], "CO₂ Sensor")
        self.assertEqual(shop.COMING_SOON, {"load-cell"})
        self.assertEqual(board_look.SLUG["scd40_air_quality"], "co2-sensor")
        self.assertEqual(board_look.OFFSETS_MM["speaker"], (20.15, 24.261, 10.101))
        self.assertEqual(board_look.OFFSETS_MM["button"], (10.15, -2.54, 10.0))
        self.assertEqual(board_look.OFFSETS_MM["micro_sd_card"], (20.15, -2.54, 10.0))
        self.assertEqual(modules_page.SPRITE_FOR["light"], "led-grid")
        self.assertEqual(set(simulate.MOTOR_MODULES),
                         {"dc_motor", "stepper_motor", "nema17_stepper"})
        self.assertEqual(set(simulate.SCREEN_MODULES), {"screen", "big_screen"})

    def test_a_module_s_firmware_name_is_one_name(self):
        """Until R1787 the acceptance check had a table of its own, which
        still said the soil sensor, the camera and the big screen had no
        firmware name after the SDK got their drivers."""
        import p2p_accept
        for cad, sid in fw.SDK_ID.items():
            want = fw.INSTANCE.get(sid) if sid else None
            self.assertEqual(p2p_accept.INSTANCE[cad], want, cad)
        self.assertEqual(p2p_accept.INSTANCE["soil_sensor"], "soil")
        self.assertEqual(p2p_accept.INSTANCE["timer"], "millis")
        self.assertIsNone(p2p_accept.INSTANCE["load_cell"])

    def test_no_file_keeps_a_table_of_its_own(self):
        """A `"<module>": ...` key written in the app's code is a second
        place for a fact. The few rules that name modules are counted."""
        names = [n for n in C.records() if "_" in n or n in ("orientation", "microphone")]
        # a key with a value after it (`if mod == "dc_motor":` ends its line)
        key = re.compile(r'"(%s)"\s*:\s*\S' % "|".join(sorted(names)))
        found = {}
        for base, dirs, files in os.walk(APP):
            dirs[:] = [d for d in dirs if d not in ("examples", "starters", "third_party",
                                                    "__pycache__", "modules")]
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(base, f), encoding="utf-8") as fh:
                        n = sum(1 for line in fh if key.search(line))
                    if n:
                        found[os.path.relpath(os.path.join(base, f), APP).replace(os.sep, "/")] = n
        self.assertEqual(found, RULES_THAT_NAME_MODULES)

    def test_a_part_that_only_reads_records_imports_the_reader(self):
        """MEASURED 2026-12-11: the app was open on this tree, in the
        middle of a run, while the reader was being written into
        atech_catalog.py. A part that loads late (the manual, the QA
        sheet) would have loaded its new code beside the OLD atech_catalog
        in memory, which had no column(). So the reader is a file of its
        own (atech_records.py), and a file that only reads records never
        imports atech_catalog while it loads."""
        late = ["agent_kit/p2p_brief.py", "agent_kit/p2p_setup.py", "agent_kit/p2p_qa.py",
                "agent_kit/p2p_manual.py", "agent_kit/p2p_plan.py", "agent_kit/p2p_accept.py",
                "agent_kit/atech_geom.py", "agent_kit/atech_electrical.py",
                "agent_kit/atech_wiring.py", "agent_kit/atech_firmware.py",
                "module_records.py", "shop.py", "board_look.py", "simulate.py",
                "modules_page.py"]
        for rel in late:
            with open(os.path.join(APP, rel), encoding="utf-8") as fh:
                src = fh.read()
            # an import at the left margin, or in the try at the top of the file
            top = re.findall(r"(?m)^(?:    )?(?:import|from \S+ import) .*atech_catalog.*$",
                             src.split("\ndef ")[0])
            self.assertEqual(top, [], rel)
        with open(os.path.join(KIT, "atech_records.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotRegex(src, r"(?m)^\s*(import|from) (atech_|p2p_)", "it imports no kit module")

    def test_one_record_joined(self):
        r = C.record("distance_sensor")
        self.assertEqual(r["module"], "distance_sensor")
        self.assertTrue(r["offered"])
        self.assertEqual(r["why"], "")
        self.assertEqual(r["atech"]["docs"], "vl53l5cx_distance")
        self.assertEqual(r["atech"]["status"], "available")
        self.assertEqual(r["atech"]["page"], "modules/distance_sensor.md")
        self.assertIn("obstacle avoidance", r["says"]["use"])
        self.assertEqual(r["words"]["asks"], C.get("distance_sensor", "words.asks"))
        r["words"]["asks"].append("changed")             # a copy: the records stay
        self.assertNotIn("changed", C.get("distance_sensor", "words.asks"))
        held = C.record("pir")
        self.assertFalse(held["offered"])
        self.assertEqual(held["why"], "Atech makes no such module")
        self.assertIsNone(C.record("laser"))


class Pages(unittest.TestCase):
    """Atech's own pages, copied from atech_docs, say what a module is."""

    def test_the_copy_is_whole_and_unedited(self):
        self.assertEqual(C.mirror_problems(), [])
        man = C.manifest()
        self.assertRegex(man["atech_docs"]["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(man["atech_docs"]["commit"], C.facts()["atech_docs"]["commit"])
        pages = [f for f in man["files"] if f.endswith(".md")]
        rows = C.facts()["modules"]
        # a page for every available module that has a record, and the board
        self.assertEqual(sorted(pages), sorted(
            [r["page"] for r in rows.values() if r["status"] == "available" and r["docs"]]
            + ["boards/14_port.md"]))
        for held in ("robot_arm", "stepper_motor"):          # not sold yet: no page here
            self.assertIsNone(rows[held]["page"])
            self.assertEqual(C.page(held), "")
        for f in pages:
            with open(os.path.join(C.MIRROR, *f.split("/")), encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("internal:", text, f)
            self.assertNotRegex(text, r"(?m)^status: (?!available|passive)", f)
        # every copied driver is, byte for byte, a file of the public SDK release
        public = C.facts()["drivers"]["sdk_sha256"]
        drivers = [f for f in man["files"] if f.startswith("firmware/")]
        self.assertGreater(len(drivers), 40)
        for f in drivers:
            self.assertEqual(sha(os.path.join(C.MIRROR, *f.split("/"))),
                             public[f[len("firmware/"):]], f)
        for name in C.facts()["drivers"]["differ"]:          # atech_docs has moved on
            self.assertNotIn("firmware/" + name, man["files"])
        # what was left in atech_docs is counted, never named
        left = man["not_copied"]
        self.assertIsInstance(left["pages"], int)
        self.assertIsInstance(left["firmware_not_in_the_sdk"], int)
        self.assertEqual(left["firmware_not_the_sdk_s_file"], C.facts()["drivers"]["differ"])

    def test_what_a_planner_is_told_of_each_module(self):
        for m in C.offered():
            said = C.describe(m)
            self.assertTrue(said["what"], m)
            self.assertTrue(said["use"], m)
            self.assertTrue(said["needs"], m)
            self.assertNotIn("](", said["what"] + said["use"], "links are plain words")
            self.assertNotIn("**", said["what"] + said["use"])
        # MEASURED 2026-12-10: a robot that follows a cat got a motion sensor
        self.assertIn("presence detection", C.describe("distance_sensor")["use"])
        self.assertIn("For a value with more than about four states, use the knob instead.",
                      C.describe("button")["use"])
        # the one place this app says it otherwise, and says why
        self.assertEqual(C.describe("screen")["use"], C.get("screen", "use.does"))
        self.assertNotIn("port 7", C.describe("screen")["use"])
        self.assertIn("port 7", " ".join(C.overview("screen")))
        self.assertEqual([m for m in C.records() if C.get(m, "use.does")], ["screen"])
        # a module with no page says only what the record says
        self.assertEqual(C.describe("pir")["what"], "")
        self.assertTrue(C.describe("pir")["needs"])

    def test_plain_words(self):
        self.assertEqual(C.plain("use the [knob](knob.md)\n  **instead**, *not* 2 * 3 * 4"),
                         "use the knob instead, not 2 * 3 * 4")
        self.assertEqual(C.sections("# T\n\nintro\n\n## A\n\none\n\n## B\ntwo\n"),
                         {"A": "one", "B": "two"})

    def test_the_planner_s_cards(self):
        import p2p_flow
        table = p2p_flow.module_table()
        cards = re.split(r"(?m)^  (?=\S)", table)[1:]
        by = {c.split()[0]: c for c in cards if not c.startswith("These")}
        self.assertEqual(sorted(by), sorted(m for m in C.offered() if m != C.USBC))
        for m, card in by.items():
            self.assertIn("\n      It needs: " + C.get(m, "use.needs"), card, m)
            self.assertIn("\n      " + C.describe(m)["what"], card, m)
        self.assertIn("microSD card; 2 ports (a pair)", by["micro_sd_card"])
        self.assertIn("data logging", by["micro_sd_card"])
        self.assertIn("obstacle avoidance", by["distance_sensor"])
        # the plan turn's prompt carries the table
        self.assertIn(table, p2p_flow.plan_system_prompt("/ws"))

    def test_the_page_the_agent_reads(self):
        for m in C.records():
            text = C.agent_page(m)
            if not C.is_offered(m):
                self.assertEqual(text, "", m)
                continue
            self.assertIn("In this product.", text, m)
            self.assertNotIn("visibility:", text, m)
            for gone in C.AGENT_DROP:
                self.assertNotIn("\n## %s\n" % gone, text, m)
            self.assertIn("\n## Overview\n", text, m)
        sd = C.agent_page("micro_sd_card")
        self.assertIn("names the first one `sd`", sd)
        self.assertIn("## Firmware API", sd)
        self.assertIn("beginLogger", sd)
        self.assertNotIn("sd_write", sd, "the Host API of another firmware is left out")
        self.assertIn("sd_write", C.page("micro_sd_card"), "the copy itself is whole")
        # the firmware reference points at the pages
        md = fw.reference_md()
        self.assertIn("MODULE_<CAD name>.md", md)
        self.assertIn("micro_sd_card", md.split("Pages:")[1].split("\n")[0])

    def test_a_workspace_gets_the_pages_read_only(self):
        from acadagent import build
        d = tempfile.mkdtemp(prefix="atech-r1787-ws-")
        self.addCleanup(shutil.rmtree, d, True)
        ref = os.path.join(d, "reference")
        os.makedirs(ref)
        # a link planted where a page goes is replaced, never written through
        victim = os.path.join(d, "victim.txt")
        with open(victim, "w") as fh:
            fh.write("mine")
        os.symlink(victim, os.path.join(ref, "MODULE_button.md"))
        wrote = build._write_module_pages(ref)
        self.assertIn("reference/MODULE_micro_sd_card.md", wrote)
        self.assertEqual(sorted(wrote), sorted(
            "reference/MODULE_%s.md" % m for m in C.offered()))
        # a page of a module no longer offered is taken away, a link too
        with open(os.path.join(ref, "MODULE_pir.md"), "w") as fh:
            fh.write("old")
        os.symlink(victim, os.path.join(ref, "MODULE_robot_arm.md"))
        with open(os.path.join(ref, "ATECH_API.md"), "w") as fh:
            fh.write("kept")
        self.assertEqual(build._write_module_pages(ref), [])
        self.assertFalse(os.path.lexists(os.path.join(ref, "MODULE_pir.md")))
        self.assertFalse(os.path.lexists(os.path.join(ref, "MODULE_robot_arm.md")))
        self.assertTrue(os.path.isfile(os.path.join(ref, "ATECH_API.md")))
        p = os.path.join(ref, "MODULE_button.md")
        self.assertFalse(os.path.islink(p))
        with open(victim) as fh:
            self.assertEqual(fh.read(), "mine")
        with open(p, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), C.agent_page("button"))
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o444)
        self.assertEqual(build._write_module_pages(ref), [], "unchanged: written once")


class Reference(unittest.TestCase):
    """The building agent's mounting table is the records'."""

    def test_the_table_in_the_reference_is_the_records(self):
        self.assertEqual(C.reference_problems(), [])
        rows = C.mount_table()
        self.assertEqual(rows[:2], list(C.MOUNT_HEAD))
        self.assertEqual(len(rows) - 2, len(C.column("mount")))
        with open(C.PRODUCTS_MD, encoding="utf-8") as fh:
            md = fh.read()
        for want in ("| **micro_sd_card** (microSD) | 39.50x9.52x19.72 | 2 (20 apart) |",
                     "| **scd40_air_quality** (CO2) | 19.50x10.44x19.72 | 1 | up |",
                     "| **button** | 19.50x10.04x19.50 | 1 | up |"):
            self.assertIn(want, md)

    def test_a_table_that_drifts_is_seen_and_put_right(self):
        d = tempfile.mkdtemp(prefix="atech-r1787-ref-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "ATECH_PRODUCTS.md")
        with open(C.PRODUCTS_MD, encoding="utf-8") as fh:
            md = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(md.replace("| **button** | 19.50x10.04x19.50 |", "| **button** | 20x10x20 |"))
        self.assertIn("is not what the records say", C.reference_problems(path)[0])
        self.assertTrue(C.write_reference(path))
        self.assertEqual(C.reference_problems(path), [])
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), md, "only the table is written")
        self.assertFalse(C.write_reference(path))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(md.replace(C.MOUNT_END, ""))
        self.assertIn("lost the markers", C.reference_problems(path)[0])
        with self.assertRaises(RuntimeError):
            C.write_reference(path)

    def test_a_measured_size_is_the_mesh_s(self):
        """`mount.size` is row x up x slide of the module's own STL."""
        for m, t in C.column("mount").items():
            lo, hi = stl_box(os.path.join(MODELS, "stl", m + ".stl"))
            got = [hi[k] - lo[k] for k in range(3)]
            want = [float(v) for v in t["size"].split("x")]
            for g, w in zip(got, want):
                # 0.06: the knob's and the usbc's rows were measured on an
                # earlier mesh of the same CAD (38.10 for 38.14, 10.21 for 10.19)
                self.assertAlmostEqual(g, w, delta=0.06, msg="%s %s" % (m, t["size"]))


class Models(unittest.TestCase):
    """The library against the release studio draws."""

    def records(self):
        with open(os.path.join(MODELS, "RELEASE_STL.json"), encoding="utf-8") as fh:
            made = json.load(fh)
        with open(os.path.join(MODELS, "glb", "RELEASE.json"), encoding="utf-8") as fh:
            rel = json.load(fh)
        return made, rel

    def test_the_two_meshes_made_from_the_release(self):
        made, rel = self.records()
        self.assertEqual(sorted(made["modules"]), ["micro_sd_card", "scd40_air_quality"])
        self.assertEqual(rel["release"]["tag"], "v1.17")
        for name, r in made["modules"].items():
            self.assertEqual(sha(os.path.join(MODELS, "stl", r["stl"])), r["stl_sha256"], name)
            # made from the very file that is drawn, which is the release's
            self.assertEqual(r["glb_sha256"], rel["files"][r["slug"]]["sha256"], name)
            self.assertEqual(sha(os.path.join(MODELS, "glb", r["glb"])), r["glb_sha256"], name)
            self.assertEqual(C.get(name, "model.glb"), r["slug"], name)
            self.assertEqual(C.get(name, "model.cells"), r["cells"], name)
            # the header that was swapped is said, cell by cell
            self.assertEqual(r["header"]["donor_sha256"],
                             sha(os.path.join(MODELS, "stl", r["header"]["donor"])), name)
            lo, hi = stl_box(os.path.join(MODELS, "stl", r["stl"]))
            for k in range(3):
                self.assertAlmostEqual(hi[k] - lo[k], r["measured"]["size_mm"][k], delta=0.01)
        sd = made["modules"]["micro_sd_card"]["header"]["fused"][0]
        self.assertEqual((sd["row_off"], sd["tip_short"]), (0.131, 0.229))

    def test_the_co2_sensor_is_atech_s_own_now(self):
        with open(os.path.join(MODELS, "SIMREADY.json"), encoding="utf-8") as fh:
            sim = json.load(fh)
        self.assertNotIn("scd40_air_quality", sim["modules"], "no longer the dataset's stand-in")
        self.assertFalse(os.path.exists(os.path.join(MODELS, "glb", "scd40-air-quality.glb")))
        with open(os.path.join(MODELS, "presets.yaml"), encoding="utf-8") as fh:
            text = fh.read()
        entry = text[text.index("\nscd40_air_quality:"):text.index("\nmicro_sd_card:")]
        self.assertNotIn("derived:", entry)
        self.assertIn("dimensions_mm: {x: 19.5, y: 10.44, z: 19.72}", entry)

    def test_the_microsd_card_is_a_module_a_design_may_use(self):
        self.assertTrue(C.is_offered("micro_sd_card", have=set(presets())))
        self.assertEqual(fw.SDK_ID["micro_sd_card"], "micro_sd_card")
        cat = fw.catalog()
        self.assertEqual(cat["modules"]["micro_sd_card"]["size"], 2)
        self.assertEqual(C.facts()["no_shape_here"], [])
        import p2p_brief
        import p2p_setup
        self.assertIn(("micro_sd_card", "microSD card"), p2p_setup.catalog())
        got, _without = p2p_brief.modules("a weather logger that saves to an sd card")
        self.assertIn("micro_sd_card", [m["module"] for m in got])
        # the SDK's own words for its lines, quoted in the record
        self.assertIn(C.get("micro_sd_card", "electrical.quote"),
                      cat["modules"]["micro_sd_card"]["description"])

    @unittest.skipUnless(FREECADCMD and os.path.isfile(FREECADCMD or ""), "ATECH_FREECADCMD")
    def test_they_seat_on_the_board_as_every_module_does(self):
        d = tempfile.mkdtemp(prefix="atech-r1787-fc-")
        self.addCleanup(shutil.rmtree, d, True)
        script = os.path.join(d, "seat.py")
        out = os.path.join(d, "out.json")
        with open(script, "w") as fh:
            fh.write('''
import json, sys
sys.path.insert(0, %r)
import FreeCAD
import atech_ports as P
doc = FreeCAD.newDocument("t")
P.seat(doc, "usbc", 8)
P.seat(doc, "micro_sd_card", (9, 10))
P.seat(doc, "scd40_air_quality", 1)
P.seat(doc, "button", 2)
doc.recompute()
res = P.check(doc)
got = {k: {c: (v.get(c) or {}).get("verdict") for c in P.CHECKS} for k, v in res.items()}
got["faces"] = {n: [f["word"] for f in P.measure_module(n)["faces"]]
                for n in ("micro_sd_card", "scd40_air_quality")}
json.dump(got, open(%r, "w"))
''' % (os.path.join(REPO, "projects"), out))
        env = dict(os.environ, ATECH_ARTIFACTS=MODELS, QT_QPA_PLATFORM="offscreen",
                   RELEASE_STL_CHECK="1", RELEASE_STL_REPORT=os.path.join(d, "report.txt"))
        subprocess.run([FREECADCMD, script], capture_output=True, text=True, timeout=600,
                       env=env)
        with open(out) as fh:
            got = json.load(fh)
        for label in ("micro_sd_card_p9_10", "scd40_air_quality_p1", "button_p2", "usbc_p8"):
            self.assertEqual(set(got[label].values()), {"PASS"}, (label, got[label]))
        self.assertEqual(got["faces"]["scd40_air_quality"], ["up"])
        # ... and the script that made them finds them as it recorded them
        subprocess.run([FREECADCMD, os.path.join(REPO, "projects", "release_stl.py")],
                       capture_output=True, text=True, timeout=600, env=env)
        with open(os.path.join(d, "report.txt")) as fh:
            self.assertEqual(fh.read().strip(),
                             "RELEASE_STL_OK micro_sd_card, scd40_air_quality")


if __name__ == "__main__":
    unittest.main()
