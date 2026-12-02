"""R1540 (P0): plain Qt text is readable in both themes.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest test_dark_text_r1540

Measured on rendered pixels, never on the sheet text alone:
- the REAL generated brand/assets/Atech<Mode>.qss as the application sheet:
  a form label and a check box in a QDialog reach >= 4.5:1 against the
  dialog (before R1540: 1.11:1 in dark);
- the application palette (style.apply_palette): a label with no sheet
  reads >= 4.5:1, and a rich-text link is drawn in the accent colour;
- the guard: on FreeCAD Classic (no Atech theme) the palette is left
  alone, leaving an Atech theme puts the saved palette back.
Sabotage cases: the QLabel rule cut out of the render (< 2:1), the palette's
WindowText forced to black (< 2:1), the guard forced on (Classic changes).
Also: the generated files equal qss.render() (a hand edit fails), and the
combo box has its arrow rule.
"""
import os
import sys
import unittest
from collections import Counter
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
BRAND_TOOLS = os.path.join(REPO, "brand", "tools")
for p in (ADDON, BRAND_TOOLS, os.path.join(REPO, "brand")):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from acadagent import style, ui_screen  # noqa: E402

import qss as brand_qss  # noqa: E402  (brand/tools/qss.py)

SHEETS = {m: os.path.join(REPO, "brand", "assets", "Atech%s.qss" % m.capitalize())
          for m in ("light", "dark")}


def lum(c):
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def pixels(w):
    """The pixels of `w`'s box, cut from a grab of its WINDOW (a child's
    own grab paints its palette, not the parent's sheet, behind it)."""
    win = w.window()
    img = win.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    # only the part on screen (a label in a scroll area can reach past it)
    r = text_rect(w).intersected(w.visibleRegion().boundingRect())
    tl = w.mapTo(win, r.topLeft())
    sub = img.copy(QtCore.QRect(tl, r.size())).convertToFormat(QtGui.QImage.Format_RGB32)
    raw, bpl = bytes(sub.constBits())[:sub.sizeInBytes()], sub.bytesPerLine()
    out = []
    for y in range(sub.height()):
        row = raw[y * bpl:y * bpl + 4 * sub.width()]
        out += [(row[i + 2], row[i + 1], row[i]) for i in range(0, len(row), 4)]
    return out


def text_rect(w):
    """The part of `w` that holds its text: a check box's label, not its
    indicator square (the indicator alone would pass any contrast)."""
    if isinstance(w, QtWidgets.QCheckBox):
        opt = QtWidgets.QStyleOptionButton()
        w.initStyleOption(opt)
        return w.style().subElementRect(QtWidgets.QStyle.SE_CheckBoxContents, opt, w)
    return w.rect()


def text_contrast(w):
    """(background, strongest pixel, ratio) inside widget `w`'s box as its
    window draws it: background = the most common colour, the text = the
    pixel farthest from it in luminance (tools/ui_shots/contrast.py's
    rule)."""
    px = pixels(w)
    bg = Counter(px).most_common(1)[0][0]
    fg = max(px, key=lambda p: abs(lum(p) - lum(bg)))
    return bg, fg, ratio(bg, fg)


def hexrgb(h):
    c = QtGui.QColor(h)
    return (c.red(), c.green(), c.blue())


def pump():
    for _ in range(3):
        APP.processEvents()


class Base(unittest.TestCase):
    def setUp(self):
        self.pal0 = QtGui.QPalette(APP.palette())
        self.saved0 = dict(ui_screen._SAVED)
        ui_screen._SAVED.update(palette=None, applied=None)

    def tearDown(self):
        APP.setStyleSheet("")
        APP.setPalette(self.pal0)
        ui_screen._SAVED.clear()
        ui_screen._SAVED.update(self.saved0)
        pump()

    def form(self):
        d = QtWidgets.QDialog()
        f = QtWidgets.QFormLayout(d)
        lab = QtWidgets.QLabel("Projects folder")
        box = QtWidgets.QCheckBox("Show the reported cost")
        f.addRow(lab, QtWidgets.QLineEdit("x"))
        f.addRow(box)
        d.resize(320, 120)
        d.show()
        pump()
        self.addCleanup(d.deleteLater)
        return d, lab, box


class TestAppSheet(Base):
    def test_form_label_and_check_box_read_in_both_modes(self):
        for m in ("dark", "light"):
            with open(SHEETS[m], encoding="utf-8") as fh:
                APP.setStyleSheet(fh.read())
            d, lab, box = self.form()
            for w in (lab, box):
                bg, fg, r = text_contrast(w)
                self.assertEqual(bg, hexrgb(style.tokens(m)["base"]), (m, w.text()))
                self.assertGreaterEqual(r, 4.5, (m, w.text(), bg, fg, r))
            APP.setStyleSheet("")

    def test_sabotage_without_the_label_rule_dark_text_is_black(self):
        """The pixel check above can fail: the render with the new QLabel
        rule cut out draws Qt's default black on #111111 (1.11:1)."""
        sheet = brand_qss.render("dark")
        start = sheet.index("QLabel,\nQCheckBox,")
        end = sheet.index("}", sheet.index("QLabel:disabled")) + 1
        APP.setPalette(APP.style().standardPalette())
        APP.setStyleSheet(sheet[:start] + sheet[end:])
        d, lab, box = self.form()
        for w in (lab, box):
            self.assertLess(text_contrast(w)[2], 2.0, w.text())

    # ---- the unchecked box and round (final review: dark-checkbox-invisible)
    def indicators(self, sheet, m):
        """Window with an unchecked check box and radio button under the
        app palette of mode `m` and `sheet`; returns [(name, ratio)] of the
        strongest indicator pixel against the window's background."""
        APP.setPalette(ui_screen.build_palette(m))
        APP.setStyleSheet(sheet)
        d = QtWidgets.QDialog()
        lay = QtWidgets.QVBoxLayout(d)
        cb = QtWidgets.QCheckBox("Show the reported cost")
        rb = QtWidgets.QRadioButton("Codex")
        lay.addWidget(cb)
        lay.addWidget(rb)
        d.resize(320, 100)
        d.show()
        pump()
        self.addCleanup(d.deleteLater)
        img = d.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
        every = [img.pixelColor(x, y) for x in range(0, img.width(), 3)
                 for y in range(0, img.height(), 3)]
        bg = Counter((c.red(), c.green(), c.blue()) for c in every).most_common(1)[0][0]
        out = []
        for name, w, se in (("box", cb, QtWidgets.QStyle.SE_CheckBoxIndicator),
                            ("round", rb, QtWidgets.QStyle.SE_RadioButtonIndicator)):
            opt = QtWidgets.QStyleOptionButton()
            w.initStyleOption(opt)
            r = w.style().subElementRect(se, opt, w)
            self.assertGreater(r.width(), 6, name)
            tl = w.mapTo(d, r.topLeft())
            px = [img.pixelColor(tl.x() + x, tl.y() + y)
                  for x in range(r.width()) for y in range(r.height())]
            out.append((name, max(ratio(bg, (c.red(), c.green(), c.blue())) for c in px)))
        return out

    def test_unchecked_indicators_are_visible_in_both_modes(self):
        """MEASURED before the fix: 1.08:1 in dark, 1.67:1 in light."""
        for m in ("dark", "light"):
            with open(SHEETS[m], encoding="utf-8") as fh:
                sheet = fh.read()
            for name, r in self.indicators(sheet, m):
                self.assertGreaterEqual(r, 3.0, (m, name, round(r, 2)))
            APP.setStyleSheet("")

    def test_sabotage_without_the_indicator_rule_dark_box_is_invisible(self):
        sheet = brand_qss.render("dark")
        start = sheet.index("QCheckBox::indicator,\nQRadioButton::indicator {")
        end = sheet.index("/* ONE family name")
        for name, r in self.indicators(sheet[:start] + sheet[end:], "dark"):
            self.assertLess(r, 1.2, (name, round(r, 2)))

    def test_checked_indicators_name_a_mark(self):
        """Once ::indicator is styled Qt draws no tick of its own."""
        for m, colour in (("dark", "white"), ("light", "black")):
            text = brand_qss.render(m)
            for sel, img in (("QCheckBox::indicator:checked {", "check-mark-"),
                             ("QRadioButton::indicator:checked {", "radio-mark-")):
                rule = text[text.index(sel):]
                self.assertIn("%s%s.svg" % (img, colour), rule[:rule.index("}")])

    def test_generated_files_are_current(self):
        for m, path in SHEETS.items():
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), brand_qss.render(m),
                                 "%s differs from qss.render(%r): regenerate "
                                 "with bash brand/build.sh" % (path, m))

    def test_combo_box_has_its_arrow(self):
        for m, arrow in (("dark", "arrow-down-lightgray.svg"),
                         ("light", "arrow-down-darkgray.svg")):
            text = brand_qss.render(m)
            self.assertIn("QComboBox::down-arrow", text)
            self.assertIn("QComboBox::drop-down", text)
            rule = text[text.index("QComboBox::down-arrow"):]
            self.assertIn(arrow, rule[:rule.index("}")])

    def test_one_quoted_font_family(self):
        text = brand_qss.render("dark")
        rule = text[text.index("QWidget {"):]
        self.assertIn("font-family: 'Inter';", rule[:rule.index("}")])


class TestPalette(Base):
    def label(self, text="Plain label", rich=False):
        w = QtWidgets.QWidget()
        w.setAutoFillBackground(True)
        lay = QtWidgets.QVBoxLayout(w)
        lab = QtWidgets.QLabel(text)
        if rich:
            lab.setTextFormat(QtCore.Qt.RichText)
        lay.addWidget(lab)
        w.resize(260, 60)
        w.show()
        pump()
        self.addCleanup(w.deleteLater)
        return lab

    def test_forced_palette_makes_plain_labels_readable(self):
        for m in ("dark", "light"):
            pal = style.apply_palette(m, force=True)
            self.assertIsNotNone(pal)
            t = style.tokens(m)
            self.assertEqual(APP.palette().color(QtGui.QPalette.Window).name(), t["base"])
            lab = self.label()
            bg, fg, r = text_contrast(lab)
            self.assertEqual(bg, hexrgb(t["base"]))
            self.assertGreaterEqual(r, 4.5, (m, bg, fg, r))

    def test_link_is_drawn_in_the_accent(self):
        """The Link role colours rich-text links (#0000ff on #1a1a1a was
        2.03:1, print_order's "Get it made" link). The underline is a solid
        line in the link colour, so the exact pixel is there."""
        for m in ("dark", "light"):
            style.apply_palette(m, force=True)
            lab = self.label('<a href="https://atech.dev">What a voucher covers</a>',
                             rich=True)
            self.assertIn(hexrgb(style.tokens(m)["accent"]), set(pixels(lab)), m)
            self.assertNotIn((0, 0, 255), set(pixels(lab)), m)

    def test_sabotage_black_window_text_is_unreadable(self):
        dark = dict(style.DARK, text="#000000")
        with mock.patch.dict(style.DARK, dark):
            style.apply_palette("dark", force=True)
        lab = self.label()
        self.assertLess(text_contrast(lab)[2], 2.0)

    def test_guard_classic_unchanged_atech_changes_and_restores(self):
        before = APP.palette().color(QtGui.QPalette.Window).name()
        dark_base = style.DARK["base"]
        self.assertNotEqual(before, dark_base)        # the test can see a change
        with mock.patch.object(style, "_theme_name",
                               lambda: ("freecad classic", "freecad.qss")):
            self.assertFalse(style.atech_theme_active())
            self.assertIsNone(style.apply_palette("dark"))
            self.assertEqual(APP.palette().color(QtGui.QPalette.Window).name(), before)
        with mock.patch.object(style, "_theme_name",
                               lambda: ("prompt2product dark", "atechdark.qss")):
            self.assertTrue(style.atech_theme_active())
            self.assertIsNotNone(style.apply_palette("dark"))
            self.assertEqual(APP.palette().color(QtGui.QPalette.Window).name(), dark_base)
        # the user leaves the Atech theme: the next restyle puts theirs back
        with mock.patch.object(style, "_theme_name",
                               lambda: ("freecad classic", "freecad.qss")):
            self.assertIsNone(style.apply_palette())
            self.assertEqual(APP.palette().color(QtGui.QPalette.Window).name(), before)
            self.assertFalse(style.restore_palette())   # nothing saved any more

    def test_guard_by_sheet_name_or_theme_name(self):
        for theme, sheet, want in (("", "atechlight.qss", True),
                                   ("prompt2product light", "", True),
                                   ("atech atelier dark", "freecad.qss", True),
                                   ("freecad dark", "freecad.qss", False),
                                   ("", "", False),
                                   ("my theme", "mine.qss", False)):
            with mock.patch.object(style, "_theme_name", lambda t=theme, s=sheet: (t, s)):
                self.assertEqual(style.atech_theme_active(), want, (theme, sheet))

    def test_a_palette_changed_by_someone_else_is_not_overwritten(self):
        with mock.patch.object(style, "_theme_name",
                               lambda: ("prompt2product dark", "atechdark.qss")):
            style.apply_palette("dark")
        mine = QtGui.QPalette(APP.palette())
        mine.setColor(QtGui.QPalette.Window, QtGui.QColor("#123456"))
        APP.setPalette(mine)
        with mock.patch.object(style, "_theme_name", lambda: ("", "")):
            style.apply_palette()
        self.assertEqual(APP.palette().color(QtGui.QPalette.Window).name(), "#123456")

    def freecad_replaces_the_palette(self, theme):
        """Our palette on an Atech theme, then a palette of FreeCAD's own
        set over it (what its sheet reload and a theme switch do, MEASURED
        in the app). Returns the Link colour after the event loop ran."""
        ui_screen._KEEP["times"] = []              # no put-backs counted yet
        with mock.patch.object(style, "_theme_name", lambda: theme):
            with mock.patch.object(style, "_theme_name",
                                   lambda: ("prompt2product dark", "atechdark.qss")):
                self.assertIsNotNone(style.apply_palette("dark"))
            theirs = QtGui.QPalette(APP.style().standardPalette())
            theirs.setColor(QtGui.QPalette.Link, QtGui.QColor("#0000ff"))
            APP.setPalette(theirs)
            pump()
            return APP.palette().color(QtGui.QPalette.Link).name()

    def test_freecad_replacing_the_palette_on_an_atech_theme_is_undone(self):
        link = self.freecad_replaces_the_palette(("prompt2product dark", "atechdark.qss"))
        self.assertEqual(link, style.DARK["accent"])

    def test_off_an_atech_theme_their_palette_stays(self):
        link = self.freecad_replaces_the_palette(("freecad classic", "freecad.qss"))
        self.assertEqual(link, "#0000ff")

    def test_no_endless_fight_with_somebody_who_keeps_replacing_it(self):
        """A palette replaced again and again (8 times here) is put back
        5 times (KEEP_MAX) within KEEP_WINDOW seconds, then left alone."""
        theme = ("prompt2product dark", "atechdark.qss")
        links = [self.freecad_replaces_the_palette(theme)]
        with mock.patch.object(style, "_theme_name", lambda: theme):
            for _ in range(7):
                theirs = QtGui.QPalette(APP.style().standardPalette())
                theirs.setColor(QtGui.QPalette.Link, QtGui.QColor("#0000ff"))
                APP.setPalette(theirs)
                pump()
                links.append(APP.palette().color(QtGui.QPalette.Link).name())
        self.assertEqual(links[0], style.DARK["accent"])
        self.assertEqual(links[-1], "#0000ff")
        self.assertEqual(links.count(style.DARK["accent"]), 5)

    def test_sabotage_without_the_watch_the_blue_link_stays(self):
        with mock.patch.object(ui_screen, "_reassert", lambda: None):
            link = self.freecad_replaces_the_palette(
                ("prompt2product dark", "atechdark.qss"))
        self.assertEqual(link, "#0000ff")

    def test_sabotage_guard_forced_on_changes_classic(self):
        before = APP.palette().color(QtGui.QPalette.Window).name()
        with mock.patch.object(style, "_theme_name",
                               lambda: ("freecad classic", "freecad.qss")), \
                mock.patch.object(ui_screen, "atech_theme_active", lambda: True):
            style.apply_palette("dark")
            self.assertNotEqual(APP.palette().color(QtGui.QPalette.Window).name(), before)

    def test_theme_choice_and_restyle_call_it(self):
        """H2 and H3: apply_theme_choice and shell.restyle set the palette
        (read from their source: both run the real call)."""
        import inspect
        from acadagent import shell
        src = inspect.getsource(style.apply_theme_choice)
        self.assertIn("apply_palette(m)", src)
        self.assertLess(src.index("apply_palette(m)"), src.index("Std_ReloadStyleSheet"))
        body = inspect.getsource(shell.restyle).split('"""')[2]
        self.assertEqual(body.strip().splitlines()[0].split("#")[0].strip(),
                         "style.apply_palette()")


if __name__ == "__main__":
    unittest.main()
