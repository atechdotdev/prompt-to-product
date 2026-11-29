"""R1575 (UI spec H.1 S12, S17, S20, S21, S22): the user-visible fixes of
the remaining modules, headless.

  S20  The parts panel: while FreeCAD's tree + property view is hosted in
       the sidebar, the empty property half is collapsed and a quiet
       "Properties" button (PartsProps) shows it again; on hand-back
       FreeCAD gets its own sizes back. Sabotage: the hosting without the
       collapse leaves the property pane open.
  S21  The bill of materials: the Colour cell is a swatch (Qt.DecorationRole
       holds the part's QColor) and never shows "#rrggbb"; "cm3" is "cm³";
       the last column stretches. Sabotage: without the colour lookup the
       swatch check fails, and a dialog with the old cells fails each check.
  S22  FreeCAD's notification bell (measured in the real app: a QPushButton
       named "notificationArea"; className "Gui::NotificationArea" if a
       FreeCAD gives it a Q_OBJECT) is hidden while the Atech chrome is on
       and shown again when it goes. Sabotage: a chrome that finds no bell
       leaves it showing.
  S12  The Modules page buttons wrap instead of clipping: at 300 px (and
       240 px) every button is at least as wide as its size hint. The page
       and the Measure card buttons draw the components. Sabotage: the old
       one-line header row clips at 240 px.
  S17  The Post dialog's description (and its placeholder) uses the UI
       face, not the app sheet's mono. Sabotage: without the "prose" rule
       the box is mono.
  S13  The Examples gallery in dark mode: the scroll viewport shows the
       window's dark base, not the light palette's white, and its chips
       are the chip component. Sabotage: the old window (no transparent
       scroll rules, a viewport that fills itself) is light.
  dot  The chat's status dot tokens read at 3:1 on the panel in both
       modes ('Checking…' was 'dim'). Sabotage: 'dim' is 2.54:1 in light.

    QT_QPA_PLATFORM=offscreen <bundled python> -m unittest -v test_module_pills_r1575
"""
import os
import sys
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

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

import _shell_fakes as F  # noqa: E402
from test_shell_lifecycle import ShellCase  # noqa: E402


def _real(name):
    """The real acadagent module `name`: _shell_fakes puts stubs for panel
    and modules_page into sys.modules."""
    import importlib
    full = "acadagent." + name
    mod = sys.modules.get(full)
    if mod is None or not hasattr(mod, "__file__"):
        sys.modules.pop(full, None)
        mod = importlib.import_module(full)
    return mod


def clipped(root):
    """Visible buttons with text that are narrower than their size hint, or
    that run past the right edge of `root` (a scroll area with no
    horizontal bar cuts them there)."""
    out = []
    for b in root.findChildren(QtWidgets.QAbstractButton):
        if not (b.isVisible() and b.text()):
            continue
        right = b.mapTo(root, QtCore.QPoint(b.width(), 0)).x()
        if b.width() < b.sizeHint().width() or right > root.width():
            out.append((b.objectName(), b.text(), b.width(), b.sizeHint().width(), right))
    return out


def combo_view(collapsible=False):
    """FreeCAD's Model dock content: a tree over a property view in one
    vertical splitter."""
    w = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    sp = QtWidgets.QSplitter(QtCore.Qt.Vertical)
    tree = QtWidgets.QTreeWidget()
    tree.setObjectName("ModelTree")
    sp.addWidget(tree)
    sp.addWidget(QtWidgets.QTableWidget(4, 2))
    sp.setCollapsible(1, collapsible)
    lay.addWidget(sp)
    return w, sp


# ------------------------------------------------------------------ S20
class TestPartsPanel(ShellCase):
    def setUp(self):
        super().setUp()
        self.fc.listDocuments = lambda: {"Crane": object()}
        self.md = self.mw.findChild(QtWidgets.QDockWidget, "Model")
        self.combo, self.sp = combo_view(collapsible=False)
        self.md.setWidget(self.combo)
        F.pump(30)
        self.sp.setSizes([400, 400])
        F.pump(30)
        self.before = self.sp.sizes()

    def host(self):
        self.shell.install()
        F.pump(50)
        body = self.shell._S["body"]
        body.show_page(body.PAGE_MODEL)
        F.pump(50)
        return body

    def test_property_pane_collapsed_toggled_and_restored(self):
        self.assertGreater(self.before[1], 0)
        body = self.host()
        props = body.findChild(QtWidgets.QPushButton, "PartsProps")
        self.assertIsNotNone(props, "no Properties button")
        self.assertEqual(self.sp.sizes()[1], 0, "the property pane is not collapsed")
        self.assertGreater(self.sp.sizes()[0], 0)
        self.assertFalse(props.isChecked())
        self.assertTrue(props.isVisible())
        self.assertTrue(props.isCheckable())
        self.assertEqual(props.property("variant"), "quiet")
        self.assertEqual(props.property("controlSize"), "sm")
        props.setChecked(True)
        F.pump(30)
        self.assertGreater(self.sp.sizes()[1], 0, "Properties did not open the pane")
        props.setChecked(False)
        F.pump(30)
        self.assertEqual(self.sp.sizes()[1], 0)
        self.shell.uninstall()
        F.pump(50)
        self.assertIs(self.md.widget(), self.combo, "not handed back")
        back = self.sp.sizes()
        self.assertAlmostEqual(back[0] / float(sum(back)),
                               self.before[0] / float(sum(self.before)), delta=0.02)
        self.assertFalse(self.sp.isCollapsible(1), "FreeCAD's collapsible flag not restored")
        self.assertFalse(props.isVisible())

    def test_button_hidden_without_a_document(self):
        self.fc.listDocuments = lambda: {}
        body = self.host()
        props = body.findChild(QtWidgets.QPushButton, "PartsProps")
        self.assertFalse(props.isVisible(), "Properties shown over the 'no document' hint")

    def test_no_button_without_a_property_pane(self):
        """A model widget with no tree/property splitter has nothing to
        show: the button stays hidden, also when the widget is shown again
        after the 'no document' hint (review fix)."""
        plain = QtWidgets.QWidget()
        QtWidgets.QVBoxLayout(plain).addWidget(QtWidgets.QTreeWidget())
        self.md.setWidget(plain)
        F.pump(30)
        body = self.host()
        props = body.findChild(QtWidgets.QPushButton, "PartsProps")
        self.assertIsNone(body._model_split)
        self.assertFalse(props.isVisible())
        plain.hide()
        F.pump(10)
        plain.show()                   # what sync_model_hint does on a new document
        F.pump(10)
        self.assertFalse(props.isVisible(), "Properties shown with no pane to open")

    def test_sabotage_without_the_collapse_the_pane_stays_open(self):
        Sidebar = self.shell.Sidebar
        real = Sidebar.set_model_widget

        def no_collapse(self_, w):
            real(self_, w)
            sp = self_._model_split[0]
            total = sum(sp.sizes()) or 780
            sp.setSizes([total * 2 // 3, total - total * 2 // 3])
        with mock.patch.object(Sidebar, "set_model_widget", no_collapse):
            self.host()
            self.assertGreater(self.sp.sizes()[1], 0,
                               "the collapse check cannot fail")


# ------------------------------------------------------------------ S21
OFF_PALETTE = (0.123, 0.456, 0.789)


def bom_problems(d):
    """What S21 forbids in a BomDialog, as a list of short texts."""
    from acadagent import export_tools as et
    out = []
    t = d.table
    for r in range(t.rowCount()):
        for c in range(t.columnCount()):
            it = t.item(r, c)
            if it is not None and "cm3" in it.text():
                out.append("cm3 in cell %d,%d" % (r, c))
    for i, row in enumerate(d.bom["printed"]):
        it = t.item(i, 4)
        if "#" in (it.text() if it else ""):
            out.append("hex text in row %d" % i)
        deco = it.data(QtCore.Qt.DecorationRole) if it else None
        want = et.bom_colour(row["colour"]) if row["colour"] else None
        if row["colour"] and not isinstance(deco, QtGui.QColor):
            out.append("no swatch in row %d" % i)
        elif row["colour"] and want is not None and deco.name() != want.name():
            out.append("wrong swatch in row %d" % i)
    if not t.horizontalHeader().stretchLastSection():
        out.append("last section does not stretch")
    return out


class TestBom(unittest.TestCase):
    def setUp(self):
        import test_export_tools as tx
        from acadagent import export_tools as et
        self.et = et
        objs = tx.bom_doc().Objects + [
            tx.FakeObj("Lid", color=OFF_PALETTE, shape=tx.FakeShape(5000.0, 2100.0))]
        self.doc = tx.FakeDoc(objs)

    def test_swatch_units_and_header(self):
        d = self.et.BomDialog(None, lambda: self.doc)
        self.assertEqual(bom_problems(d), [])
        rows = {r["part"]: i for i, r in enumerate(d.bom["printed"])}
        # the off-palette colour: a swatch of exactly that colour, no text
        lid = d.table.item(rows["Lid"], 4)
        deco = lid.data(QtCore.Qt.DecorationRole)
        self.assertIsInstance(deco, QtGui.QColor)
        self.assertEqual(deco.name(), self.et.hex_colour(OFF_PALETTE))
        self.assertNotIn("#", lid.text())
        self.assertEqual(lid.toolTip(), self.et.hex_colour(OFF_PALETTE))
        # a palette colour keeps its name as the text
        tyre = d.table.item(rows["Tyre"], 4)
        self.assertEqual(tyre.text(), "Rubber")
        self.assertIsInstance(tyre.data(QtCore.Qt.DecorationRole), QtGui.QColor)
        self.assertIn("cm³", d.table.item(0, 2).text())
        note = [lab.text() for lab in d.findChildren(QtWidgets.QLabel) if "g of PLA" in lab.text()]
        self.assertTrue(note and "cm³" in note[0] and "cm3" not in note[0], note)
        # the CSV is a file format: it keeps cm3
        self.assertIn("Volume (cm3)", self.et.bom_csv(d.bom))

    def test_sabotage_no_colour_lookup_no_swatch(self):
        with mock.patch.object(self.et, "bom_colour", lambda v: None):
            d = self.et.BomDialog(None, lambda: self.doc)
        self.assertTrue([p for p in bom_problems(d) if p.startswith("no swatch")])

    def test_sabotage_old_cells_fail_each_check(self):
        d = self.et.BomDialog(None, lambda: self.doc)
        rows = {r["part"]: i for i, r in enumerate(d.bom["printed"])}
        lid = d.table.item(rows["Lid"], 4)
        lid.setText(self.et.hex_colour(OFF_PALETTE))
        d.table.item(0, 2).setText("1.00 cm3")
        d.table.horizontalHeader().setStretchLastSection(False)
        got = " | ".join(bom_problems(d))
        for word in ("cm3 in cell", "hex text", "does not stretch"):
            self.assertIn(word, got)


# ------------------------------------------------------------------ S22
class NotificationArea(QtWidgets.QPushButton):
    """A Q_OBJECT-style bell: metaObject().className() is "NotificationArea"."""


class TestStatusBell(ShellCase):
    def setUp(self):
        super().setUp()
        sb = self.mw.statusBar()
        self.bell = QtWidgets.QPushButton("4")             # what FreeCAD 1.1.3 has
        self.bell.setObjectName("notificationArea")
        sb.addPermanentWidget(self.bell)
        self.qbell = NotificationArea("2")
        sb.addPermanentWidget(self.qbell)
        self.other = QtWidgets.QPushButton("Gesture")
        self.other.setObjectName("NavigationIndicator")
        sb.addPermanentWidget(self.other)
        F.pump(20)

    def tearDown(self):
        self.chrome.restore_toolbars()
        super().tearDown()

    def test_bell_hidden_with_the_chrome_and_shown_after(self):
        self.assertTrue(self.bell.isVisible() and self.qbell.isVisible())
        self.assertEqual(self.qbell.metaObject().className(), "NotificationArea")
        self.chrome.hide_toolbars()
        F.pump(20)
        self.assertFalse(self.bell.isVisible(), "FreeCAD's bell still shows")
        self.assertFalse(self.qbell.isVisible())
        self.assertTrue(self.other.isVisible(), "a status widget that is not the bell went")
        self.chrome.restore_toolbars()
        F.pump(20)
        self.assertTrue(self.bell.isVisible(), "the bell did not come back")
        self.assertTrue(self.qbell.isVisible())

    def test_the_shell_install_hook_hides_it(self):
        self.shell.install()
        F.pump(50)
        self.assertFalse(self.bell.isVisible())
        self.shell.uninstall()
        F.pump(50)
        self.assertTrue(self.bell.isVisible())

    def test_a_bell_the_user_hid_stays_hidden(self):
        self.bell.hide()
        self.chrome.hide_toolbars()
        self.chrome.restore_toolbars()
        F.pump(20)
        self.assertFalse(self.bell.isVisible())

    def test_sabotage_a_chrome_that_finds_no_bell(self):
        with mock.patch.object(self.chrome, "notification_widgets", lambda mw: []):
            self.chrome.hide_toolbars()
            F.pump(20)
            self.assertTrue(self.bell.isVisible(), "the hide check cannot fail")


# ------------------------------------------------------------------ S12
class TestModulePills(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.modules.pop("FreeCAD", None)            # no document observer
        cls.mp = _real("modules_page")
        cls.measure = _real("measure")
        from acadagent import shell, style
        cls.shell, cls.style = shell, style

    def page(self, width):
        p = self.mp.ModulesPage()
        p.restyle()
        p.resize(width, 900)
        p.show()
        F.pump(30)
        # every header pill on, as with a design that has modules (no
        # module library here: the page would hide Check all and Wiring)
        p._show_unavailable(None)
        for b in (p.btn_check, p.btn_buy, p.btn_wiring, p.btn_electrical, p.btn_make):
            b.show()
        F.pump(30)
        self.addCleanup(p.deleteLater)
        return p

    def test_no_clipped_button_at_300_and_240_px(self):
        for width in (300, 240):
            p = self.page(width)
            self.assertEqual(clipped(p), [], "at %d px" % width)

    def test_page_buttons_draw_the_components(self):
        p = self.page(300)
        want = {"btn_check": "secondary", "btn_buy": "secondary", "btn_wiring": "secondary",
                "btn_electrical": "secondary", "btn_make": "secondary",
                "btn_reseat": "primary", "btn_undo": "quiet", "btn_shop": "quiet"}
        for attr, variant in want.items():
            b = getattr(p, attr)
            self.assertEqual(b.property("variant"), variant, attr)
            self.assertEqual(b.property("controlSize"), "sm", attr)
        sheet = p.styleSheet()
        for gone in ("#MPrimary", "#MGhost", "#MLink"):
            self.assertNotIn(gone, sheet, "old look rule %s beats the variant" % gone)

    def test_sabotage_old_header_row_clips(self):
        with mock.patch.object(self.shell, "FlowRow",
                               lambda spacing=6: QtWidgets.QHBoxLayout()):
            p = self.page(240)
        self.assertTrue(clipped(p), "the clipping check cannot fail")

    def test_measure_card_chips_fit(self):
        host = QtWidgets.QWidget()
        host.resize(900, 900)
        host.show()
        self.addCleanup(host.deleteLater)
        card = self.measure.MeasurePanel(host, gui=False)
        card.open_card()
        F.pump(30)
        self.assertEqual(clipped(card), [])
        chips = [b for b in card.findChildren(QtWidgets.QPushButton) if b.objectName() == "MChip"]
        self.assertTrue(chips)
        self.assertEqual({b.property("variant") for b in chips}, {"chip"})
        self.assertEqual(card.btn_run.property("variant"), "primary")
        self.assertEqual(card.btn_keep.property("variant"), "secondary")


class TestSuiteWiringPills(unittest.TestCase):
    """The Wiring page of the Electrical suite hosts the same WiringPanel as
    the Modules page: its MGhost buttons draw the secondary component there
    too (review fix: they were plain buttons in the suite)."""

    def setUp(self):
        os.environ["ATECH_SDK_CATALOG"] = "snapshot"
        os.environ["ATECH_NO_REVEAL"] = "1"
        import tempfile
        import test_electrical_suite_r1002 as te
        from acadagent import electrical_suite, sdk_tools
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = sdk_tools.PRODUCTS_DIR
        sdk_tools.PRODUCTS_DIR = tmp.name
        self.addCleanup(setattr, sdk_tools, "PRODUCTS_DIR", old)
        self.ES, self.Doc = electrical_suite, te.Doc

    def ghosts(self):
        """The suite's pages are built when it opens."""
        self.w = self.ES.ElectricalSuite(self.Doc())
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)
        self.assertTrue(self.w.show_page("wiring"))
        F.pump(10)
        p = getattr(self.w, "wiring_panel", None)
        self.assertIsNotNone(p, "no wiring panel on the Wiring page")
        found = [b for b in p.findChildren(QtWidgets.QPushButton) if b.objectName() == "MGhost"]
        self.assertTrue(found)
        return found

    def test_wiring_buttons_are_secondary_pills(self):
        self.assertEqual({b.property("variant") for b in self.ghosts()}, {"secondary"})

    def test_sabotage_without_the_variants_they_are_plain(self):
        from acadagent import measure
        with mock.patch.object(measure, "pill_variants", lambda root: 0):
            self.assertEqual({b.property("variant") for b in self.ghosts()}, {None})


# ------------------------------------------------------------------ S17
class TestPostFont(unittest.TestCase):
    MONO = "DejaVu Sans Mono"

    def setUp(self):
        import test_post_r861 as tp
        from acadagent import post, style
        self.style = style
        self.old = APP.styleSheet()
        # the app sheet's rule (brand/tools/qss.py): every text box is mono
        APP.setStyleSheet("QPlainTextEdit, QTextEdit { font-family: '%s'; }" % self.MONO)
        self.addCleanup(APP.setStyleSheet, self.old)
        self.d = post.PostDialog(None, lambda: types.SimpleNamespace(Label="Rover"),
                                 acct=tp.FakeAccount(), opener=lambda u: None,
                                 background=False, share_fn=lambda doc: None,
                                 video_fn=lambda label: None)
        self.d.show()
        F.pump(30)
        self.addCleanup(self.d.close)
        self.ui = style._pick(style.UI_FAMILIES).strip("'")

    def test_description_is_in_the_ui_face(self):
        self.assertNotEqual(self.ui, self.MONO)
        self.assertEqual(self.d.text.font().family(), self.ui)
        self.assertEqual(self.d.text.document().defaultFont().family(), self.ui)

    def test_sabotage_without_the_prose_rule_it_is_mono(self):
        t = self.d.text
        t.setProperty("prose", "false")
        t.style().unpolish(t)
        t.style().polish(t)
        F.pump(10)
        self.assertEqual(t.font().family(), self.MONO, "the font check cannot fail")


# ------------------------------------------------------------------ S13
class TestGalleryDark(unittest.TestCase):
    def open(self, fill=False):
        from acadagent import examples_gallery as eg, style
        self.style = style
        APP.setPalette(APP.style().standardPalette())        # a light Qt palette
        sheet = eg.GALLERY_QSS
        if fill:        # the window as it was: no transparent scroll rules
            sheet = "\n".join(ln for ln in sheet.splitlines()
                               if "GalleryScroll" not in ln and "GalleryGrid" not in ln)
        with mock.patch.object(style, "mode", return_value="dark"), \
                mock.patch.object(eg, "GALLERY_QSS", sheet):
            d = eg.ExamplesDialog(rows=[], on_start=lambda r: None)
        if fill:
            d.scroll.viewport().setAutoFillBackground(True)
        d.resize(900, 600)
        d.show()
        F.pump(30)
        self.addCleanup(d.close)
        vp = d.scroll.viewport()
        at = vp.mapTo(d, QtCore.QPoint(vp.width() // 2, vp.height() // 2))
        img = d.grab().toImage()                 # what the window shows there
        ratio = img.devicePixelRatio() or 1
        return d, img.pixelColor(int(at.x() * ratio), int(at.y() * ratio)).name()

    def test_viewport_is_the_dark_base(self):
        d, px = self.open()
        self.assertEqual(px, self.style.tokens("dark")["base"].lower())
        self.assertTrue(d.chips)
        self.assertEqual({b.property("variant") for b in d.chips}, {"chip"})

    def test_sabotage_a_filled_viewport_is_light(self):
        _d, px = self.open(fill=True)
        self.assertGreater(QtGui.QColor(px).lightness(), 200, px)


# ------------------------------------------------------------------ lead (a)
def backend_states():
    """panel.BACKEND_STATES read from the source (the shell fakes stub the
    panel module, and the panel is heavy to import)."""
    import ast
    src = open(os.path.join(ADDON, "acadagent", "panel.py"), encoding="utf-8").read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "BACKEND_STATES":
            return ast.literal_eval(node.value)
    raise AssertionError("no BACKEND_STATES in panel.py")


class TestStatusDot(unittest.TestCase):
    """The chat's status dot ('Checking…' and the rest) is drawn from code
    with a token: each one reads at 3:1 on the panel in both modes (the
    'dim' token did not: 2.54:1 in light)."""

    def low(self, states):
        from acadagent import style
        from test_contrast_roles_r1554 import ratio
        out = []
        for m in ("light", "dark"):
            t = style.tokens(m)
            for state, (_label, tok) in states.items():
                r = ratio(t[tok], t["panel"])
                if r < 3.0:
                    out.append((m, state, tok, round(r, 2)))
        return out

    def test_every_state_dot_reads(self):
        states = backend_states()
        self.assertEqual(states["checking"][1], "text_2")
        self.assertEqual(self.low(states), [])

    def test_sabotage_the_dim_dot_is_too_faint(self):
        states = dict(backend_states(), checking=("Checking…", "dim"))
        self.assertIn(("light", "checking", "dim", 2.54), self.low(states))


if __name__ == "__main__":
    unittest.main()
