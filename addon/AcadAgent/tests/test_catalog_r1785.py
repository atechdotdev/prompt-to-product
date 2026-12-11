"""R1785: which Atech modules a design may use, and the step that brings
that in (agent_kit/atech_catalog.py, tools/vendor_atech.py).

Julius, 2026-12-10: "The firmware and module selection should follow
studio ... we do not have a PIR sensor so that is just wrong. We need a
consistent way to bring in module and firmware updates from the
atech_docs."

No network, no atech_docs, no SDK: the vendored files are checked as they
are in the repository, and the vendor step runs against an atech_docs
made here (a git repository with a remote) and a made-up SDK catalog.
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
for p in (KIT, os.path.join(REPO, "tools"), os.path.dirname(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import atech_catalog as C   # noqa: E402
import atech_firmware as fw   # noqa: E402
import vendor_atech as V   # noqa: E402

HELD_NOW = {"pir", "load_cell", "power_jack", "robot_arm", "stepper_motor"}


class Vendored(unittest.TestCase):
    """The files in the repository hang together."""

    def test_the_facts_are_whole_and_of_a_published_commit(self):
        self.assertEqual(C.problems(), [])
        data = C.facts()
        self.assertRegex(data["atech_docs"]["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(sorted(data["modules"]), C.known())
        with open(fw.SNAPSHOT, "rb") as fh:
            raw = fh.read()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), data["sdk"]["catalog_sha256"])
        self.assertEqual(json.loads(raw)["sdk_version"], data["sdk"]["version"])
        self.assertEqual(C.sdk_version(), data["sdk"]["version"])
        self.assertIn("atech_docs %s" % data["atech_docs"]["commit"][:7], C.sources())
        self.assertIn("Atech SDK %s" % data["sdk"]["version"], C.sources())
        # a few words per module (its page is a file of the copy, not text here)
        for row in data["modules"].values():
            self.assertEqual(sorted(row), ["docs", "driver", "firmware", "page", "sdk",
                                           "size", "status"])
            self.assertIn(row["status"], ("available", C.NOT_YET, C.NONE))

    def test_what_is_offered_and_what_is_held(self):
        held = C.held()
        self.assertEqual(set(held), HELD_NOW)
        # MEASURED 2026-12-10: a robot was designed round a motion sensor
        self.assertEqual(held["pir"], "Atech makes no such module")
        self.assertEqual(held["stepper_motor"], "Atech does not sell this module yet")
        for m in ("button", "light", "screen", "big_screen", "dc_motor", "distance_sensor",
                  "camera", "soil_sensor", "usbc"):
            self.assertTrue(C.is_offered(m), m)
        self.assertEqual(sorted(C.offered() + list(held)), C.known())
        cat = fw.catalog()
        self.assertEqual(cat["source"], "snapshot")
        for m in C.offered():
            row = C.facts()["modules"][m]
            self.assertEqual(row["status"], "available", m)
            if m != C.USBC:
                self.assertIn(fw.SDK_ID[m], cat["modules"], m)
                self.assertEqual(row["sdk"], fw.SDK_ID[m])
        # every module of the library has a row, and every row a shape
        self.assertEqual(V.library_modules(REPO), set(C.DOCS_ID))
        self.assertEqual(set(fw.SDK_ID), set(C.DOCS_ID))

    def test_a_hand_edit_is_seen(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        snap = os.path.join(d, "snap.json")
        with open(fw.SNAPSHOT, encoding="utf-8") as fh:
            text = fh.read()
        with open(snap, "w", encoding="utf-8") as fh:
            fh.write(text.replace("Button", "Buton", 1))
        self.assertIn("its hash differs", " ".join(C.problems(snapshot=snap)))
        self.assertIn("missing or unreadable", " ".join(C.problems(snapshot=d + "/none")))
        data = copy.deepcopy(C.facts())
        data["atech_docs"]["commit"] += "+dirty"
        self.assertIn("for a local test only", " ".join(C.problems(data)))
        del data["modules"]["button"]
        self.assertIn("no facts for the module 'button'", " ".join(C.problems(data)))
        self.assertIn("missing or unreadable", C.problems({})[0])


class Rule(unittest.TestCase):
    """Three things have to be true of a module; each failing one is a
    reason a person can read."""

    DATA = {"modules": {
        "button": {"status": "available", "firmware": True},
        "screen": {"status": "available", "firmware": False},
        "robot_arm": {"status": C.NOT_YET, "firmware": True},
        "pir": {"status": C.NONE, "firmware": False},
        "usbc": {"status": "available", "firmware": False},
    }}

    def test_each_reason(self):
        self.assertEqual(C.reasons("button", data=self.DATA), [])
        self.assertEqual(C.reasons("pir", data=self.DATA), [C.WHY["none"]])
        self.assertEqual(C.reasons("robot_arm", data=self.DATA), [C.WHY["not_yet"]])
        self.assertEqual(C.reasons("screen", data=self.DATA), [C.WHY["firmware"]])
        # the power module carries no firmware and needs none
        self.assertEqual(C.reasons("usbc", data=self.DATA), [])
        # no shape in the library here
        self.assertEqual(C.reasons("button", have={"light"}, data=self.DATA),
                         [C.WHY["model"]])
        self.assertEqual(C.reasons("button", have={"button"}, data=self.DATA), [])
        # a name nobody knows
        self.assertEqual(C.reasons("laser", data=self.DATA), [C.WHY["none"]])
        self.assertEqual(C.why("robot_arm", data=self.DATA),
                         "Atech does not sell this module yet")

    def test_a_reason_of_the_apps_own(self):
        old = dict(C.HOLD)
        self.addCleanup(lambda: (C.HOLD.clear(), C.HOLD.update(old)))
        C.HOLD["button"] = "its shape is being redrawn"
        self.assertEqual(C.reasons("button", data=self.DATA), ["its shape is being redrawn"])
        self.assertIn("button", C.held(data=self.DATA))

    def test_without_the_facts_nothing_is_held_for_want_of_one(self):
        self.assertEqual(C.reasons("pir", data={}), [])
        self.assertEqual(C.reasons("laser", data={}), [C.WHY["none"]])


class Gates(unittest.TestCase):
    """A held module is not offered anywhere a design begins."""

    def test_the_planner_is_not_shown_it_and_is_told_so(self):
        import p2p_flow
        table = p2p_flow.module_table()
        # a module's card: its key on a line indented two spaces, what is
        # said of it on the lines under that, indented six
        rows = [ln.split()[0] for ln in table.splitlines()
                if ln.startswith("  ") and not ln.startswith("   ")
                and not ln.strip().startswith("These")]
        self.assertEqual(sorted(rows), sorted(m for m in C.offered() if m != C.USBC))
        self.assertIn("NOT available, whatever an example or a reference shows", table)
        self.assertIn("Motion sensor (Atech makes no such module)", table)

    def test_a_plan_that_names_it_is_sent_back_with_the_reason(self):
        import p2p_plan as P
        plan = {"name": "Cat robot", "summary": "Follows the cat.", "mode": "product",
                "modules": [
                    {"id": "cat_sense", "module": "pir", "link": "cable", "part": "shell"},
                    {"id": "eyes", "module": "distance_sensor", "link": "cable",
                     "part": "shell"},
                    {"id": "power", "module": "usbc", "link": "board", "ports": [8],
                     "part": "shell"}],
                "parts": [{"id": "shell", "name": "Shell", "kind": "printed"}],
                "joints": [{"a": "board", "b": "shell", "type": "slot"}],
                "assembly": ["shell", "board", "eyes", "cat_sense", "power"]}
        probs = P.problems(P.assign_ports(plan)[0])
        bad = [p for p in probs if p["where"] == "cat_sense"]
        self.assertEqual(len(bad), 1, probs)
        self.assertEqual(bad[0]["level"], "error")
        self.assertIn('The module "pir" (cat_sense) cannot be used: Atech makes no such '
                      'module.', bad[0]["text"])
        self.assertIn("distance_sensor", bad[0]["fix"])
        self.assertNotIn("pir", bad[0]["fix"])
        self.assertNotIn("stepper_motor", bad[0]["fix"])
        self.assertFalse([p for p in probs if p["where"] == "eyes" and p["level"] == "error"])
        # ... when it is MADE. A design whose plan was accepted with the
        # module still builds (MEASURED: ./check of the robot that had one
        # failed on its own plan), and ./check says what it keeps
        self.assertTrue(bad[0]["held"])
        self.assertEqual(P.errors(P.assign_ports(plan)[0]), [])
        import p2p_flow
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws, True)
        with open(os.path.join(ws, P.PLAN_FILE), "w") as fh:
            json.dump(plan, fh)
        made = p2p_flow.read_proposal(ws)
        self.assertEqual([e["where"] for e in made["errors"]], ["cat_sense"])
        self.assertIn("cannot be used: Atech makes no such module",
                      p2p_flow.repair_message(made["errors"]))
        notes = P.held_notes(plan)
        self.assertEqual(len(notes), 1)
        self.assertIn('the module "pir" (cat_sense) is not available for a new design '
                      '(Atech makes no such module). This design keeps it', notes[0])
        import atech_hw
        settled = P.assign_ports(plan)[0]
        self.assertEqual(atech_hw._settle(settled, "here")["name"], "Cat robot")
        self.assertNotIn("pir", P.offered_modules())
        self.assertIn("pir", P.known_modules(), "it is still a known name: old designs open")
        self.assertEqual(P.why_held("button"), "")

    def test_the_form_and_the_brief(self):
        import p2p_brief as B
        import p2p_setup as S
        offered = [k for k, _n in S.catalog()]
        self.assertFalse(set(offered) & HELD_NOW)
        self.assertIn("big_screen", offered)
        b = B.brief("A robot that follows my cat with a motion sensor and a distance sensor")
        self.assertEqual([m["module"] for m in b["modules"]], ["distance_sensor", "usbc"])
        self.assertEqual(b["unavailable"],
                         [{"module": "pir", "why": "motion sensor",
                           "reason": "Atech makes no such module"}])
        self.assertIn("a motion sensor (Atech makes no such module)", B.markdown(b))
        # a form filled in before the module was held
        b = {"modules": [{"module": "robot_arm", "count": 1, "why": "the form"},
                         {"module": "button", "count": 1, "why": "the form"}]}
        self.assertEqual(B.hold_back(b), ["robot_arm"])
        self.assertEqual([m["module"] for m in b["modules"]], ["button"])

    def test_the_agents_firmware_reference_says_it(self):
        md = fw.reference_md()
        self.assertIn("NOT available for a new design", md)
        self.assertIn("stepper_motor (Atech does not sell this module yet)", md)


# ----------------------------------------------------------- the vendor step
DOC = """---
visibility: internal
id: %(id)s
category: sensor
size: %(size)s
status: %(status)s
revisions: [V1.0]
---

# %(id)s

## Overview

What the %(id)s is.

Reach for it for tests.

<!-- internal:start -->
SECRET supplier notes that must never leave atech_docs.
<!-- internal:end -->

## Firmware API

`begin()`.
"""

#: A stand-in for atech_docs' own publish filter (scripts/
#: build_public_docs.py): the two names tools/vendor_atech.py takes from it.
FILTER = '''
class BuildError(Exception):
    pass


def strip_internal_blocks(text, rel):
    out, depth, n = [], 0, 0
    for line in text.split("\\n"):
        mark = line.strip()
        if "internal:start" in line or "internal:end" in line:
            if mark not in ("<!-- internal:start -->", "<!-- internal:end -->"):
                raise BuildError("%s: a marker shares its line" % rel)
            if mark.endswith("start -->"):
                if depth:
                    raise BuildError("%s: nested" % rel)
                depth, n = 1, n + 1
            else:
                if not depth:
                    raise BuildError("%s: end without start" % rel)
                depth = 0
            continue
        if not depth:
            out.append(line)
    if depth:
        raise BuildError("%s: unclosed" % rel)
    return "\\n".join(out), n
'''

DOCS = {
    "button.md": ("button_module", 1, "available"),
    "neopixel_grid.md": ("neopixel_grid", 1, "available"),
    "screen.md": ("st7735_tft", 2, "available"),
    "robot_arm.md": ("robot_arm", 1, "driver-only"),
    "usbc.md": ("usbc", 1, "passive"),
    "boost_converter.md": ("boost_converter", 1, "coming-soon"),
}
DOCS_ID = {"button": "button_module", "light": "neopixel_grid", "screen": "st7735_tft",
           "robot_arm": "robot_arm", "usbc": "usbc", "pir": None}
SDK_ID = {"button": "button", "light": "neopixel", "screen": "st7735_tft",
          "robot_arm": "robot_arm", "usbc": None, "pir": "pir"}
PRESETS = "".join("%s:\n  category: module\n" % m for m in DOCS_ID) + \
    "n20_wheel:\n  category: wheel\n"


def git(repo, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True,
                          check=True, env=env).stdout


@unittest.skipUnless(shutil.which("git"), "git")
class Vendor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atech-r1785-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.docs = os.path.join(self.tmp, "atech_docs")
        self.root = os.path.join(self.tmp, "app")
        self.out = os.path.join(self.root, "kit")
        os.makedirs(os.path.join(self.docs, V.DOCS_MODULES))
        os.makedirs(os.path.join(self.docs, V.DOCS_BOARDS))
        os.makedirs(os.path.join(self.docs, V.DOCS_DRIVERS, "modules"))
        os.makedirs(os.path.join(self.docs, V.DOCS_DRIVERS, "drivers"))
        os.makedirs(os.path.join(self.root, "models"))
        os.makedirs(self.out)
        with open(os.path.join(self.root, "models", "presets.yaml"), "w") as fh:
            fh.write(PRESETS)
        for name, (did, size, status) in DOCS.items():
            self.doc(name, did, size, status)
        with open(os.path.join(self.docs, V.DOCS_BOARDS, "14_port.md"), "w") as fh:
            fh.write("---\nid: 14port_board\nstatus: available\n---\n")
        self.drivers = {"button.h": b"class ButtonModule {};\n", "button.cpp": b"// b\n",
                        "neopixel.h": b"// n\n", "st7735_tft.h": b"// s NEW\n",
                        "robot_arm.h": b"// r\n", "i2c_interface.h": b"// i\n"}
        # a driver atech_docs has and the public SDK does not ship
        unreleased = {"voice_assistant.h": b"// UNRELEASED\n"}
        for name, body in dict(self.drivers, **unreleased).items():
            sub = "drivers" if name.startswith("i2c") else "modules"
            with open(os.path.join(self.docs, V.DOCS_DRIVERS, sub, name), "wb") as fh:
                fh.write(body)
        os.makedirs(os.path.join(self.docs, "scripts"))
        with open(os.path.join(self.docs, V.DOCS_FILTER), "w") as fh:
            fh.write(FILTER)
        remote = os.path.join(self.tmp, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", self.docs], check=True)
        git(self.docs, "add", "-A")
        git(self.docs, "commit", "-q", "-m", "docs")
        git(self.docs, "remote", "add", "origin", remote)
        git(self.docs, "push", "-q", "-u", "origin", "main")
        self.head = git(self.docs, "rev-parse", "HEAD").strip()
        sha = lambda b: hashlib.sha256(b).hexdigest()     # noqa: E731
        self.sdk = {
            "sdk_version": "9.9.9", "guide": "the guide",
            "boards": {"14port": {"name": "14", "reserved": [8, 12], "ports": {},
                                  "adjacent": [], "layout": []}},
            "modules": {"button": {"size": 1, "name": "Button"},
                        "neopixel": {"size": 1, "name": "Light"},
                        "st7735_tft": {"size": 2, "name": "Screen"},
                        "robot_arm": {"size": 1, "name": "Arm"},
                        "micro_sd_card": {"size": 2, "name": "microSD"}},
            # the SDK's screen driver is an older file than atech_docs'
            "driver_sha256": dict({n: sha(b) for n, b in self.drivers.items()},
                                  **{"st7735_tft.h": sha(b"// s OLD\n")}),
            "driver_files": {"button": ["button.cpp", "button.h"], "neopixel": ["neopixel.h"],
                             "st7735_tft": ["st7735_tft.h"], "robot_arm": ["robot_arm.h"]},
        }
        self.said = []
        for mod, name, value in ((C, "DOCS_ID", DOCS_ID), (fw, "SDK_ID", SDK_ID)):
            old = getattr(mod, name)
            setattr(mod, name, value)
            self.addCleanup(setattr, mod, name, old)

    def doc(self, name, did, size, status):
        with open(os.path.join(self.docs, V.DOCS_MODULES, name), "w") as fh:
            fh.write(DOC % {"id": did, "size": size, "status": status})

    def run_sdk(self, argv, **_kw):
        class P(object):
            returncode, stderr = 0, ""
            stdout = json.dumps(self.sdk) + "\n"
        self.argv = argv
        return P()

    def vendor(self, **kw):
        kw.setdefault("version", "9.9.9")
        return V.build(self.docs, kw.pop("version"), out_dir=self.out, root=self.root,
                       run=self.run_sdk, say=self.said.append, **kw)

    def read(self):
        with open(os.path.join(self.out, "atech_vendor.json")) as fh:
            return json.load(fh)

    def test_it_writes_the_catalog_and_the_facts(self):
        self.assertEqual(self.vendor(), 0)
        self.assertEqual(self.argv[:2], ["uv", "run"])
        self.assertIn("atech==9.9.9", self.argv)
        data = self.read()
        self.assertEqual(data["atech_docs"]["commit"], self.head)
        self.assertRegex(data["atech_docs"]["date"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(data["sdk"]["version"], "9.9.9")
        rows = data["modules"]
        self.assertEqual(rows["button"], {"docs": "button_module", "status": "available",
                                          "size": 1, "sdk": "button", "firmware": True,
                                          "driver": "same", "page": "modules/button.md"})
        self.assertEqual(rows["screen"]["driver"], "differs")
        self.assertEqual(rows["robot_arm"]["status"], C.NOT_YET)
        self.assertEqual(rows["pir"], {"docs": None, "status": C.NONE, "size": None,
                                       "sdk": None, "firmware": False, "driver": None,
                                       "page": None})
        self.assertEqual(rows["usbc"]["status"], "available")       # passive: sold, no firmware
        # (the driver the SDK does not ship is not one of the six compared)
        self.assertEqual(data["drivers"], {"compared": 6, "differ": ["st7735_tft.h"],
                                           "only_in_sdk": [],
                                           "sdk_sha256": self.sdk["driver_sha256"]})
        self.assertEqual(data["no_shape_here"], ["micro_sd_card"])
        self.assertEqual(data["board"], {"docs": "14port_board", "sdk": "14port",
                                         "status": "available"})
        # the catalog beside it, and its hash
        with open(os.path.join(self.out, "atech_sdk_catalog.json"), "rb") as fh:
            raw = fh.read()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), data["sdk"]["catalog_sha256"])
        self.assertNotIn("driver_sha256", json.loads(raw))
        self.assertEqual(C.problems(data, os.path.join(self.out, "atech_sdk_catalog.json")), [])
        self.assertEqual(C.held(data=data), {"pir": C.WHY["none"],
                                             "robot_arm": C.WHY["not_yet"]})
        said = "\n".join(self.said)
        self.assertIn("held:    pir - Atech makes no such module", said)
        self.assertIn("drivers: 6 compared with atech_docs, 1 differ (st7735_tft.h)", said)
        self.assertIn("no shape for them: micro_sd_card", said)

    def copy(self, *rel):
        return os.path.join(self.out, "atech_docs", *rel)

    def test_what_is_copied_from_atech_docs_and_what_is_left(self):
        """R1787. This repository is public; atech_docs is not. The pages
        and drivers were cleared (Julius, 2026-12-11); three limits keep
        the script from copying more than that."""
        self.assertEqual(self.vendor(), 0)
        self.assertEqual(sorted(os.listdir(self.out)),
                         ["atech_docs", "atech_sdk_catalog.json", "atech_vendor.json"])
        # 1. a page for each module that has a record here AND is available,
        #    and the board: not the arm's (not sold yet), not the converter's
        self.assertEqual(sorted(os.listdir(self.copy("modules"))),
                         ["button.md", "neopixel_grid.md", "screen.md", "usbc.md"])
        self.assertEqual(os.listdir(self.copy("boards")), ["14_port.md"])
        rows = self.read()["modules"]
        self.assertEqual(rows["robot_arm"]["page"], None)
        self.assertEqual(rows["screen"]["page"], "modules/screen.md")
        # 3. a driver only when it is, byte for byte, a file the public SDK
        #    ships: not the one the SDK lacks, not the newer screen driver
        public = sorted(n for n in self.drivers if n != "st7735_tft.h")
        self.assertEqual(sorted(os.listdir(self.copy("firmware"))), public)
        for name in public:
            with open(self.copy("firmware", name), "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(),
                                 self.sdk["driver_sha256"][name], name)
        # 2. ... and no internal block; nor a word of what was left
        seen = 0
        for base, _dirs, names in os.walk(self.out):
            for name in names:
                with open(os.path.join(base, name), encoding="utf-8") as fh:
                    text = fh.read()
                seen += 1
                self.assertNotIn("SECRET", text, name)
                self.assertNotIn("UNRELEASED", text, name)
                self.assertNotIn("NEW", text, name)             # the newer screen driver
                self.assertNotIn("voice_assistant", text, name)  # names of what was left
                self.assertNotIn("boost_converter", text, name)
                self.assertNotIn("driver-only", text, name)
                if name.endswith(".md"):
                    self.assertNotIn("internal:", text, name)
        self.assertEqual(seen, 2 + 1 + 5 + 5)
        with open(self.copy("modules", "button.md"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("Reach for it for tests.", page)
        self.assertIn("## Firmware API", page)
        with open(self.copy("MANIFEST.json"), encoding="utf-8") as fh:
            man = json.load(fh)
        self.assertEqual(man["atech_docs"]["commit"], self.head)
        row = man["files"]["modules/button.md"]
        self.assertEqual(row["from"], "hardware/prototyping_line/modules/button.md")
        self.assertEqual(row["internal_blocks_removed"], 1)
        self.assertEqual(row["sha256"], hashlib.sha256(page.encode("utf-8")).hexdigest())
        self.assertEqual(man["files"]["firmware/i2c_interface.h"]["from"],
                         "firmware/esp32/drivers/i2c_interface.h")
        # what was left is counted; only a file the SDK also has is named
        left = man["not_copied"]
        self.assertEqual((left["pages"], left["firmware_not_in_the_sdk"]), (2, 1))
        self.assertEqual(left["firmware_not_the_sdk_s_file"], ["st7735_tft.h"])
        self.assertEqual(C.mirror_problems(self.copy(), self.read()), [])
        self.assertIn("copied:  5 pages (4 internal blocks taken out), 5 driver files; "
                      "left in atech_docs: 2 pages, 2 driver files (st7735_tft.h: newer "
                      "than the SDK's)", "\n".join(self.said))

    def test_a_marker_the_filter_does_not_know_stops_the_run(self):
        # mistyped, so atech_docs' filter leaves the block in; its own build
        # refuses any output that still says "internal:", and so does this
        with open(os.path.join(self.docs, V.DOCS_MODULES, "button.md"), "a") as fh:
            fh.write("<!-- internal: start -->\nSECRET too\n<!-- internal: end -->\n")
        git(self.docs, "commit", "-q", "-am", "a mistyped marker")
        git(self.docs, "push", "-q")
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("still says 'internal:' after the filter", str(cm.exception))
        self.assertEqual(os.listdir(self.out), [], "a refusal writes nothing")

    def test_the_copy_s_own_check_knows_the_limits(self):
        self.assertEqual(self.vendor(), 0)
        data = self.read()
        # a driver that is not the SDK's file, put into the copy by hand
        with open(self.copy("MANIFEST.json"), encoding="utf-8") as fh:
            man = json.load(fh)
        body = b"// s NEW\n"
        with open(self.copy("firmware", "st7735_tft.h"), "wb") as fh:
            fh.write(body)
        man["files"]["firmware/st7735_tft.h"] = {
            "from": "firmware/esp32/modules/st7735_tft.h", "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest()}
        man["not_copied"]["pages"] = ["boost_converter.md"]      # names, not a count
        with open(self.copy("MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump(man, fh)
        bad = "\n".join(C.mirror_problems(self.copy(), data))
        self.assertIn("atech_docs/firmware/st7735_tft.h is not the file the public SDK "
                      "release ships", bad)
        self.assertIn("the manifest names files that were left in atech_docs", bad)
        # the copy is written into a real folder only
        link = os.path.join(self.tmp, "elsewhere")
        os.makedirs(link)
        with open(os.path.join(link, "precious.txt"), "w") as fh:
            fh.write("x")
        shutil.rmtree(self.copy())
        os.symlink(link, self.copy())
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("is a link", str(cm.exception))
        self.assertTrue(os.path.isfile(os.path.join(link, "precious.txt")))

    def test_a_page_the_filter_refuses_is_not_copied(self):
        with open(os.path.join(self.docs, V.DOCS_MODULES, "button.md"), "a") as fh:
            fh.write("<!-- internal:start -->\nNEVER CLOSED\n")
        git(self.docs, "commit", "-q", "-am", "an unclosed block")
        git(self.docs, "push", "-q")
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("atech_docs' own publish filter refuses this page", str(cm.exception))
        self.assertEqual(os.listdir(self.out), [], "a refusal writes nothing")
        # ... and without the filter itself, nothing is copied either
        git(self.docs, "rm", "-q", V.DOCS_FILTER)
        git(self.docs, "commit", "-q", "-m", "no filter")
        git(self.docs, "push", "-q")
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("It owns the filter", str(cm.exception))

    def test_the_copy_is_never_edited_here(self):
        self.assertEqual(self.vendor(), 0)
        self.assertEqual(self.vendor(version=None, check=True), 0)
        # a copied page edited in this repository
        with open(self.copy("modules", "button.md"), "a") as fh:
            fh.write("a local note\n")
        # ... a file that is not atech_docs' ...
        with open(self.copy("modules", "old_module.md"), "w") as fh:
            fh.write("left over\n")
        # ... and a driver gone
        os.remove(self.copy("firmware", "button.cpp"))
        del self.said[:]
        self.assertEqual(self.vendor(version=None, check=True), 1)
        said = "\n".join(self.said)
        self.assertIn("differs: atech_docs/modules/button.md", said)
        self.assertIn("not atech_docs' any more: atech_docs/modules/old_module.md", said)
        self.assertIn("missing: atech_docs/firmware/button.cpp", said)
        bad = "\n".join(C.mirror_problems(self.copy(), self.read()))
        self.assertIn("atech_docs/modules/button.md was edited here", bad)
        self.assertIn("atech_docs/modules/old_module.md is not a file", bad)
        self.assertIn("atech_docs/firmware/button.cpp is in the manifest and not in the folder",
                      bad)
        # a writing run puts all three right
        self.assertEqual(self.vendor(version=None), 0)
        self.assertEqual(C.mirror_problems(self.copy(), self.read()), [])
        self.assertFalse(os.path.exists(self.copy("modules", "old_module.md")))

    def test_the_release_in_use_is_remembered_and_check_compares(self):
        self.assertEqual(self.vendor(), 0)
        self.assertEqual(self.vendor(version=None, check=True), 0)
        self.assertIn("ok: Atech SDK 9.9.9", self.said[-1])
        # atech_docs moves on: a module is no longer available
        self.doc("screen.md", "st7735_tft", 2, "retired")
        self.assertEqual(self.vendor(version=None, check=True), 1)
        said = "\n".join(self.said)
        self.assertIn("differs: atech_vendor.json", said)
        self.assertIn("modules.screen.status: 'available' here, 'not available yet' upstream",
                      said)
        # ... and the SDK: a module more
        git(self.docs, "checkout", "-q", "--", ".")
        self.sdk["modules"]["camera"] = {"size": 2, "name": "Camera"}
        del self.said[:]
        self.assertEqual(self.vendor(version=None, check=True), 1)
        self.assertIn("differs: atech_sdk_catalog.json", "\n".join(self.said))

    def test_a_first_run_needs_to_be_told_the_release(self):
        with self.assertRaises(V.VendorError) as cm:
            self.vendor(version=None)
        self.assertIn("--sdk", str(cm.exception))
        self.sdk["sdk_version"] = "9.9.8"
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("asked for the Atech SDK 9.9.9, got 9.9.8", str(cm.exception))

    def test_only_a_pushed_clean_commit_is_written(self):
        self.doc("button.md", "button_module", 1, "retired")
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("has changes under the paths this script reads", str(cm.exception))
        self.assertEqual(os.listdir(self.out), [], "a refusal writes nothing")
        git(self.docs, "commit", "-q", "-am", "local only")
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("is on no remote branch", str(cm.exception))
        # --check compares a work in progress without that rule ...
        self.assertEqual(self.vendor(check=True), 1)
        # ... and --dirty writes it, marked, which the facts' own check refuses
        self.assertEqual(self.vendor(dirty=True), 0)
        data = self.read()
        self.assertTrue(data["atech_docs"]["commit"].endswith("+dirty"))
        self.assertEqual(data["modules"]["button"]["status"], C.NOT_YET)
        self.assertIn("for a local test only", " ".join(
            C.problems(data, os.path.join(self.out, "atech_sdk_catalog.json"))))
        self.assertIn("DIRTY", "\n".join(self.said))
        # a change elsewhere in atech_docs is none of this script's business
        git(self.docs, "push", "-q")
        with open(os.path.join(self.docs, "NOTES.md"), "w") as fh:
            fh.write("x")
        self.assertEqual(self.vendor(), 0)

    def test_the_tables_of_this_app_must_match_what_is_there(self):
        C.DOCS_ID = dict(DOCS_ID, light="neopixel_gird")
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("names docs atech_docs does not have: neopixel_gird", str(cm.exception))
        C.DOCS_ID = {k: v for k, v in DOCS_ID.items() if k != "pir"}
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("modules atech_catalog.DOCS_ID does not name: pir", str(cm.exception))
        C.DOCS_ID = DOCS_ID
        # the two sources disagree on how many ports a module takes
        self.sdk["modules"]["st7735_tft"]["size"] = 1
        with self.assertRaises(V.VendorError) as cm:
            self.vendor()
        self.assertIn("screen takes 2 port(s) in atech_docs", str(cm.exception))

    def test_where_atech_docs_is_looked_for(self):
        self.assertEqual(V.find_docs(environ={"ATECH_DOCS": self.docs}), self.docs)
        self.assertIsNone(V.find_docs(environ={"ATECH_DOCS": self.docs + "-none"}))
        # beside the repository, also from a worktree deep inside it
        deep = os.path.join(self.tmp, "app", ".claude", "worktrees", "x")
        os.makedirs(deep)
        self.assertEqual(V.find_docs(deep, environ={}), self.docs)
        self.assertEqual(V.front_matter("---\nid: a\nsize: 2\n---\n# t\n"),
                         {"id": "a", "size": "2"})
        self.assertEqual(V.front_matter("# no front matter\n"), {})
        self.assertEqual(V.front_matter("---\nid: a\nnever closed\n"), {})

    def test_with_an_interpreter_that_has_the_sdk(self):
        self.assertEqual(self.vendor(python="/opt/venv/bin/python"), 0)
        self.assertEqual(self.argv[0], "/opt/venv/bin/python")
        self.assertEqual(self.argv[-1], "--dump")


if __name__ == "__main__":
    unittest.main()
