"""R1541: every window fits a 1280 x 720 screen (style.fit_to_screen).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest test_fit_screen_r1541

- fit_to_screen itself: clamps to the screen minus the margin on each side,
  None keeps the current size, caps the maximum when the content cannot
  shrink, never raises, applies the asked size without a screen.
- The windows of SPEC-ui S8-S10, built for real on a screen patched to
  1280 x 720: Make it, the Electrical suite, the Examples gallery, Get it
  made (its body scrolls: S9), the Fit test (two rows: S10), the guide, the
  assembly steps. Each opens no larger than 1200 x 640 and its content can
  shrink to that box.
- The other call sites (credits, export, BOM) are pinned by a source scan:
  no fixed resize() left in the files S8 names.
Sabotage: the old plain resize() in place of fit_to_screen gives Make it
its 860 px height back, and the assertion sees it.
"""
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ATECH_SDK_CATALOG"] = "snapshot"
os.environ["ATECH_NO_REVEAL"] = "1"

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from acadagent import style, ui_screen  # noqa: E402

SCREEN = QtCore.QRect(0, 0, 1280, 720)
BOX_W, BOX_H = 1280 - 80, 720 - 80


def pump():
    for _ in range(3):
        APP.processEvents()


class TestHelper(unittest.TestCase):
    def dlg(self, min_w=0, min_h=0):
        d = QtWidgets.QDialog()
        lay = QtWidgets.QVBoxLayout(d)
        inner = QtWidgets.QWidget()
        inner.setMinimumSize(min_w, min_h)
        lay.addWidget(inner)
        self.addCleanup(d.deleteLater)
        return d

    def test_clamps_to_the_screen_minus_the_margin(self):
        d = self.dlg()
        self.assertEqual(style.fit_to_screen(d, 940, 860, avail=SCREEN), (940, 640))
        self.assertEqual((d.width(), d.height()), (940, 640))
        self.assertEqual(style.fit_to_screen(d, 1500, 300, avail=SCREEN), (1200, 300))
        self.assertEqual(style.fit_to_screen(d, 1500, 900, margin=0, avail=SCREEN),
                         (1280, 720))
        self.assertEqual(style.fit_to_screen(d, 400, 300, avail=SCREEN), (400, 300))

    def test_none_keeps_the_current_size_and_clamps_it(self):
        d = self.dlg()
        d.resize(700, 900)
        self.assertEqual(style.fit_to_screen(d, None, None, avail=SCREEN), (700, 640))
        self.assertEqual(style.fit_to_screen(d, 500, None, avail=SCREEN), (500, 640))
        # before the first show (never resized): the size hint
        d2 = self.dlg(300, 200)
        hint = d2.sizeHint().expandedTo(d2.minimumSizeHint())
        self.assertEqual(style.fit_to_screen(d2, avail=SCREEN),
                         (hint.width(), hint.height()))

    def test_caps_the_maximum_when_the_content_cannot_shrink(self):
        d = self.dlg(300, 900)
        self.assertEqual(d.maximumHeight(), 16777215)
        style.fit_to_screen(d, 600, 500, avail=SCREEN)
        self.assertEqual((d.maximumWidth(), d.maximumHeight()), (BOX_W, BOX_H))
        d2 = self.dlg(300, 300)
        style.fit_to_screen(d2, 600, 500, avail=SCREEN)
        self.assertEqual(d2.maximumHeight(), 16777215)    # fits: left alone

    def test_never_raises_and_without_a_screen_applies_the_size(self):
        self.assertEqual(style.fit_to_screen(None, 10, 10), (0, 0))
        d = self.dlg()
        with mock.patch.object(ui_screen, "_available", lambda w: None):
            self.assertEqual(style.fit_to_screen(d, 1500, 1000), (1500, 1000))

    def test_uses_the_widgets_screen(self):
        d = self.dlg()
        avail = d.screen().availableGeometry()
        w, h = style.fit_to_screen(d, 5000, 5000)
        self.assertEqual((w, h), (avail.width() - 80, avail.height() - 80))


class Windows(unittest.TestCase):
    """The real windows, on a 1280 x 720 screen."""

    def setUp(self):
        from acadagent import sdk_tools, export_tools, product_view, settings
        self.tmp = tempfile.TemporaryDirectory()
        p = [mock.patch.object(ui_screen, "_available", lambda w: SCREEN),
             mock.patch.object(sdk_tools, "PRODUCTS_DIR", self.tmp.name),
             mock.patch.object(export_tools, "bom", lambda doc, *a, **k: {
                 "printed": [{"part": "Body", "count": 1, "names": ["Body"],
                              "volume_cm3": 40, "mass_g": 49.6, "colour": "orange"}],
                 "hardware": [{"kind": "Board", "name": "Atech board", "ports": "",
                               "length_mm": None, "label": "b"}]}),
             mock.patch.object(product_view, "built", lambda doc: True),
             mock.patch.object(settings, "CONFIG_DIR", os.path.join(self.tmp.name, "cfg")),
             mock.patch.object(settings, "CONFIG_PATH",
                               os.path.join(self.tmp.name, "cfg", "settings.json"))]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        self.addCleanup(self.tmp.cleanup)

    def check(self, w, name, max_min_w=BOX_W, max_min_h=BOX_H):
        self.addCleanup(w.deleteLater)
        w.show()
        pump()
        self.assertLessEqual(w.width(), BOX_W, name)
        self.assertLessEqual(w.height(), BOX_H, name)
        m = w.minimumSizeHint()
        self.assertLessEqual(m.width(), max_min_w, (name, m))
        self.assertLessEqual(m.height(), max_min_h, (name, m))
        w.hide()
        return w

    def doc(self):
        import test_electrical_suite_r1002 as tes
        return tes.Doc()

    def test_make_it_and_assembly(self):
        from acadagent import product_view
        w = self.check(product_view.MakeIt(self.doc()), "Make it")
        self.assertEqual((w.width(), w.height()), (940, 640))
        d = w.act("assembly")
        self.check(d, "assembly steps")
        w.close()

    def test_electrical_suite(self):
        from acadagent import electrical_suite
        w = self.check(electrical_suite.ElectricalSuite(self.doc()), "Electrical suite")
        self.assertEqual(w.height(), 640)
        w.close()

    def test_examples_gallery(self):
        from acadagent import examples_gallery as eg
        self.check(eg.ExamplesDialog(on_start=lambda r: None), "Examples")

    def test_order_dialog_scrolls(self):
        """S9: the voucher table and the form scroll; the window's
        minimum height is no longer 767 px."""
        from acadagent import print_order
        import test_print_order_r850 as tpo
        with mock.patch.object(print_order, "order", lambda d: tpo.TestDialog.ORDER), \
                mock.patch.object(print_order, "_stored_email", lambda: "maker@example.com"):
            d = print_order.OrderDialog(None, lambda: types.SimpleNamespace(Label="Rocket"),
                                        opener=lambda u: None, background=False,
                                        quoter=lambda u: None)
        self.check(d, "Get it made", max_min_h=640)
        self.assertIsInstance(d.scroll, QtWidgets.QScrollArea)
        self.assertTrue(d.scroll.isAncestorOf(d.table))
        self.assertTrue(d.scroll.isAncestorOf(d.send))

    def test_fit_test_two_rows(self):
        """S10: one row of four controls needed 953 px."""
        from acadagent import fit_view
        with mock.patch.object(fit_view, "loaded_filament", lambda: ("", "")):
            d = fit_view.FitDialog(home=self.tmp.name)
        self.check(d, "Fit test", max_min_w=720)

    def test_guide(self):
        from acadagent import onboarding
        d = onboarding.open_guide(0)
        self.check(d, "Getting started")
        d.close()

    def test_sabotage_plain_resize_gives_make_it_its_height_back(self):
        from acadagent import product_view
        old = lambda w, width=None, height=None, *a, **k: (  # noqa: E731
            w.resize(width, height), (width, height))[1]
        with mock.patch.object(style, "fit_to_screen", old):
            w = product_view.MakeIt(self.doc())
        self.addCleanup(w.deleteLater)
        self.assertGreater(w.height(), BOX_H)            # the check above would fail
        w.close()


class SourceScan(unittest.TestCase):
    """Every call site of S8 asks fit_to_screen; no fixed resize() that is
    larger than the 1280 x 720 box is left (a small one, like the 360 x
    150 explode slider, fits anyway)."""
    FILES = ("product_view.py", "electrical_suite.py", "examples_gallery.py",
             "print_order.py", "fit_view.py", "onboarding.py", "credits.py",
             "export_tools.py", "settings.py")
    FIXED = re.compile(r"\.resize\(\s*(\d+)\s*,\s*(\d+)\s*\)")

    def scan(self, text):
        return [m.group(0) for m in self.FIXED.finditer(text)
                if int(m.group(1)) > BOX_W or int(m.group(2)) > BOX_H]

    def test_no_fixed_window_sizes(self):
        for name in self.FILES:
            with open(os.path.join(ADDON, "acadagent", name), encoding="utf-8") as fh:
                text = fh.read()
            self.assertEqual(self.scan(text), [], name)
            self.assertIn("fit_to_screen(", text, name)

    def test_sabotage_the_scan_finds_a_fixed_size(self):
        self.assertEqual(len(self.scan("        self.resize(940, 860)\n")), 1)
        self.assertEqual(self.scan("    d.resize(360, 150)\n"), [])


if __name__ == "__main__":
    unittest.main()
