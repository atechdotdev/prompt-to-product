"""R1590: tools/ui_shots/ui_numbers.py, the UI acceptance numbers N1-N7
(UI spec J.3), on fixture manifests and pictures.

    cd addon/AcadAgent/tests && ../../../dist/build/squashfs-root/usr/bin/python \\
        -m unittest test_ui_numbers_r1590 -v

No Qt, no FreeCAD. N2 needs Pillow (the built app's python has it); its
tests skip without it.

- A clean set of four manifests (light/dark x 1280x720/1440x900) PASSes
  every check and exits 0.
- Each check FAILs on its own broken fixture, and the exit code is 1.
- CANNOT DETERMINE: a text box with no text pixels (N2), a null number
  (N4, N5, N6), a missing screen size (N5), an unreadable manifest; exit 2
  when nothing FAILed.
- N2 skips a box that is mostly scrolled out of view (sabotage: with that
  rule off, the same box FAILs). N3 passes a button that elides on purpose
  (sabotage: "shown_text" equal to the text is no excuse).
- No personal path in tools/ui_shots or docs/UI_SYSTEM.md.
"""
import copy
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SHOTS = os.path.join(REPO, "tools", "ui_shots")

try:
    from PIL import Image, ImageDraw
    HAVE_PIL = True
except ImportError:                                    # pragma: no cover
    HAVE_PIL = False


def load_numbers():
    spec = importlib.util.spec_from_file_location("ui_numbers_r1590",
                                                  os.path.join(SHOTS, "ui_numbers.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


UN = load_numbers()

#: one picture per grab: 200x60, white, dark "text" bars under Title and
#: Go, a light-grey one under Off
PIC = "dlg_test__%s.png"


def _picture(path, ink="#111111", grey="#d0d0d0", blank=False):
    img = Image.new("RGB", (200, 60), "#ffffff")
    if not blank:
        d = ImageDraw.Draw(img)
        d.rectangle((10, 14, 100, 26), fill=ink)
        d.rectangle((130, 14, 170, 26), fill=ink)
        d.rectangle((10, 40, 100, 50), fill=grey)
    img.save(path)


def _manifest(tag, w, h):
    return {
        "tag": tag, "screen": [w, h], "errors": [], "unexpected_modals": [],
        "fonts": {"ui": "'Inter'", "mono": "'Geist Mono'"},
        "sidebar_head_height": 134, "viewbar_controls": 11,
        "viewbar_ask_text": "Add screenshot to context",
        "grabs": [{
            "name": "dlg_test", "file": PIC % tag, "ok": True, "window": True,
            "size": [200, 60], "fits_screen": True,
            "texts": [
                {"cls": "QLabel", "name": "Title", "text": "Readable",
                 "box": [5, 8, 110, 24], "width": 110, "height": 24,
                 "enabled": True, "sizeHint_width": 90, "button": False},
                {"cls": "QPushButton", "name": "Go", "text": "Go",
                 "box": [120, 8, 60, 24], "width": 60, "height": 24,
                 "enabled": True, "sizeHint_width": 60, "button": True},
                # light grey on white, but disabled: not measured
                {"cls": "QLabel", "name": "Off", "text": "Disabled",
                 "box": [5, 36, 110, 20], "width": 110, "height": 20,
                 "enabled": False, "sizeHint_width": 90, "button": False},
            ]}],
    }


TAGS = (("light_1280x720", 1280, 720), ("dark_1280x720", 1280, 720),
        ("light_1440x900", 1440, 900), ("dark_1440x900", 1440, 900))


class Fixture(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ui_numbers_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.mans = {t: _manifest(t, w, h) for t, w, h in TAGS}

    def write(self, blank=()):
        for tag, m in self.mans.items():
            with open(os.path.join(self.dir, "manifest_%s.json" % tag), "w") as fh:
                json.dump(m, fh)
            if HAVE_PIL:
                _picture(os.path.join(self.dir, PIC % tag), blank=tag in blank)
        return self.dir

    def checks(self, blank=(), skip_n2=not HAVE_PIL):
        self.write(blank)
        if skip_n2:                     # no Pillow: every check but N2
            mans = UN.load(self.dir)
            res = [UN.n1(mans), UN.n3(mans), UN.n4(mans), UN.n5(mans),
                   UN.n6(mans), UN.n7(mans)]
            return {c.key: c for c in res}
        return {c.key: c for c in UN.evaluate(self.dir)}

    def first(self, tag="light_1280x720"):
        return self.mans[tag]["grabs"][0]

    def text(self, name, tag="light_1280x720"):
        return [t for t in self.first(tag)["texts"] if t["name"] == name][0]


class TestPass(Fixture):

    def test_clean_set_passes_everything(self):
        res = self.checks()
        for key, c in sorted(res.items()):
            self.assertEqual(c.verdict, UN.PASS, "%s: %s" % (key, c.lines))
        self.assertEqual(UN.exit_code(list(res.values())), 0)

    @unittest.skipUnless(HAVE_PIL, "N2 needs Pillow")
    def test_main_prints_one_line_per_check_and_exits_0(self):
        self.write()
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = UN.main([self.dir, "--json", os.path.join(self.dir, "out.json")])
        self.assertEqual(code, 0, buf.getvalue())
        out = buf.getvalue()
        for key in ("N1", "N2", "N3", "N4", "N5", "N6", "N7"):
            self.assertRegex(out, r"(?m)^%s .* PASS$" % key)
        with open(os.path.join(self.dir, "out.json")) as fh:
            self.assertEqual(json.load(fh)["exit"], 0)


class TestFail(Fixture):

    def assertFails(self, key, res=None):
        res = res or self.checks()
        self.assertEqual(res[key].verdict, UN.FAIL, res[key].lines)
        self.assertEqual(UN.exit_code(list(res.values())), 1)
        return res[key]

    def test_n1_a_window_larger_than_the_screen(self):
        g = self.first()
        g["fits_screen"], g["size"] = False, [1400, 800]
        c = self.assertFails("N1")
        self.assertTrue(any("1400x800" in ln for ln in c.lines), c.lines)

    def test_n1_ignores_a_whole_page_grab(self):
        page = copy.deepcopy(self.first())
        page.update(name="home_view_fullpage", fits_screen=False, window=False,
                    size=[887, 2424], texts=[])
        self.mans["light_1280x720"]["grabs"].append(page)
        self.assertEqual(self.checks()["N1"].verdict, UN.PASS)
        # ... and a manifest with no window grab at all cannot tell
        self.mans["light_1280x720"]["grabs"] = [page]
        self.assertEqual(self.checks()["N1"].verdict, UN.CD)

    @unittest.skipUnless(HAVE_PIL, "N2 needs Pillow")
    def test_n2_light_grey_text_fails(self):
        self.text("Off")["enabled"] = True
        c = self.assertFails("N2")
        self.assertTrue(any("'Disabled'" in ln for ln in c.lines), c.lines)

    @unittest.skipUnless(HAVE_PIL, "N2 needs Pillow")
    def test_n2_skips_a_box_mostly_scrolled_out(self):
        off = self.text("Off")
        off["enabled"] = True
        off["height"] = 60            # only 20 of 60 px visible
        self.assertEqual(self.checks()["N2"].verdict, UN.PASS)
        self.assertEqual(self.checks()["N2"].counts["skipped_partly_hidden"], 1)

    @unittest.skipUnless(HAVE_PIL, "N2 needs Pillow")
    def test_n2_sabotage_without_the_skip_the_box_fails(self):
        off = self.text("Off")
        off["enabled"] = True
        off["height"] = 60
        old = UN.MIN_VISIBLE
        UN.MIN_VISIBLE = 0.0
        self.addCleanup(setattr, UN, "MIN_VISIBLE", old)
        self.assertFails("N2")

    def test_n3_a_clipped_button(self):
        self.text("Go")["width"] = 40
        c = self.assertFails("N3")
        self.assertTrue(any("shows 40 px, needs 60" in ln for ln in c.lines), c.lines)

    def test_n3_a_button_its_parent_cuts(self):
        # R1590 after-shots: the Home style chips were 112 px wide each in
        # a chip row squeezed to 32 px
        self.text("Go")["box"][2] = 32
        c = self.assertFails("N3")
        self.assertTrue(any("shows 32 px, needs 60" in ln for ln in c.lines), c.lines)

    def test_n3_sabotage_without_the_parent_rule_it_passes(self):
        self.text("Go")["box"][2] = 32
        old = UN.CUT_SLACK_PX
        UN.CUT_SLACK_PX = 1000
        self.addCleanup(setattr, UN, "CUT_SLACK_PX", old)
        self.assertEqual(self.checks()["N3"].verdict, UN.PASS)

    def test_n3_a_button_scrolled_half_out_is_not_cut(self):
        self.text("Go")["box"] = [120, 8, 30, 10]     # 10 of 24 px tall shows
        self.assertEqual(self.checks()["N3"].verdict, UN.PASS)

    def test_n3_a_button_that_elides_on_purpose_passes(self):
        go = self.text("Go")
        go["width"], go["shown_text"] = 40, "G…"
        res = self.checks()
        self.assertEqual(res["N3"].verdict, UN.PASS, res["N3"].lines)
        self.assertEqual(res["N3"].counts["elided_on_purpose"], 1)

    def test_n3_sabotage_shown_text_equal_to_text_is_no_excuse(self):
        go = self.text("Go")
        go["width"], go["shown_text"] = 40, "Go"
        self.assertFails("N3")

    def test_n3_reads_the_button_flag_not_the_class_name(self):
        # a QToolButton subclass named ProjectPicker is still a button
        go = self.text("Go")
        go["cls"], go["width"] = "ProjectPicker", 40
        self.assertFails("N3")

    def test_n4_a_tall_sidebar_head(self):
        self.mans["dark_1280x720"]["sidebar_head_height"] = 186
        self.assertFails("N4")

    def test_n5_too_many_view_bar_controls(self):
        self.mans["light_1440x900"]["viewbar_controls"] = 23
        self.assertFails("N5")

    def test_n5_the_main_action_lost_its_label(self):
        self.mans["light_1280x720"]["viewbar_ask_text"] = ""
        self.assertFails("N5")

    def test_n6_a_fallback_font(self):
        self.mans["dark_1440x900"]["fonts"]["ui"] = "'Cantarell'"
        self.assertFails("N6")

    def test_n7_an_error(self):
        self.mans["light_1280x720"]["errors"] = [{"step": "home", "error": "AttributeError()"}]
        self.assertFails("N7")

    def test_n7_an_unexpected_modal(self):
        self.mans["dark_1280x720"]["unexpected_modals"] = [{"title": "Save changes?"}]
        self.assertFails("N7")


class TestCannotDetermine(Fixture):

    def assertCannot(self, key, res=None):
        res = res or self.checks()
        self.assertEqual(res[key].verdict, UN.CD, res[key].lines)
        self.assertEqual(UN.exit_code(list(res.values())), 2)
        return res[key]

    @unittest.skipUnless(HAVE_PIL, "N2 needs Pillow")
    def test_n2_a_box_with_no_text_pixels(self):
        c = self.assertCannot("N2", self.checks(blank=("dark_1440x900",)))
        self.assertTrue(any("no text pixels" in ln for ln in c.lines), c.lines)

    @unittest.skipUnless(HAVE_PIL, "N2 needs Pillow")
    def test_n2_a_missing_picture(self):
        self.write()
        os.remove(os.path.join(self.dir, PIC % "light_1440x900"))
        res = {c.key: c for c in UN.evaluate(self.dir)}
        self.assertCannot("N2", res)

    def test_n4_null_head_height(self):
        self.mans["light_1280x720"]["sidebar_head_height"] = None
        self.assertCannot("N4")

    def test_n5_null_controls_and_no_large_screen(self):
        self.mans["light_1440x900"]["viewbar_controls"] = None
        self.assertCannot("N5")
        del self.mans["light_1440x900"], self.mans["dark_1440x900"]
        shutil.rmtree(self.dir)
        os.makedirs(self.dir)
        c = self.assertCannot("N5")
        self.assertTrue(any("no 1440x900 manifest" in ln for ln in c.lines), c.lines)

    def test_n6_null_fonts(self):
        self.mans["dark_1280x720"]["fonts"] = None
        self.assertCannot("N6")

    def test_an_unreadable_manifest(self):
        self.write()
        with open(os.path.join(self.dir, "manifest_light_1280x720.json"), "w") as fh:
            fh.write("{not json")
        mans = UN.load(self.dir)
        self.assertEqual(UN.n7(mans).verdict, UN.CD)
        self.assertEqual(UN.n4(mans).verdict, UN.CD)

    def test_fail_outranks_cannot_determine(self):
        self.mans["light_1280x720"]["sidebar_head_height"] = None
        self.mans["dark_1280x720"]["sidebar_head_height"] = 200
        res = self.checks()
        self.assertEqual(res["N4"].verdict, UN.FAIL)
        self.assertEqual(UN.exit_code(list(res.values())), 1)

    def test_an_empty_folder(self):
        res = {c.key: c for c in UN.evaluate(self.dir)}
        for key, c in res.items():
            self.assertEqual(c.verdict, UN.CD, key)
        self.assertEqual(UN.exit_code(list(res.values())), 2)


class TestNoPersonalPaths(unittest.TestCase):

    def test_no_home_paths(self):
        files = [os.path.join(SHOTS, f) for f in os.listdir(SHOTS)
                 if f.endswith((".py", ".md"))]
        files += [os.path.join(SHOTS, "surfaces", f)
                  for f in os.listdir(os.path.join(SHOTS, "surfaces"))
                  if f.endswith((".py", ".md"))]
        files.append(os.path.join(REPO, "docs", "UI_SYSTEM.md"))
        for path in files:
            with open(path, encoding="utf-8") as fh:
                self.assertNotIn("/home/", fh.read(), path)

    def test_sabotage_the_scan_sees_a_home_path(self):
        self.assertIn("/home/", "APP=/home/someone/app")


if __name__ == "__main__":
    unittest.main()
