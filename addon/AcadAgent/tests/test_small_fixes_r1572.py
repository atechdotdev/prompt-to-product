"""R1572: small fixes (UI spec H.1 S11, S14).

S11  The build card in a 340 px sidebar: a part's line is its name (cut to
     18 characters) and its size, so no line is wider than the card; the
     volume and the solid count are in the body's tooltip. A done card says
     "Built N parts" in its title; its "N built" status is kept as data and
     not drawn twice. Sabotage: the old line format at the same width is
     wider than the card.
S14  The keyboard shortcut sheet at 460 px: the text wraps, the key column
     keeps its width, nothing needs a horizontal scroll bar. Sabotage: an
     unwrapped long row in the same sheet is found.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      ../../../dist/build/squashfs-root/usr/bin/python \\
      -m unittest test_small_fixes_r1572 -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_chat_robustness as tcr  # noqa: E402  (sets HOME, Qt, settings)
import test_ws_chat_panel as twp  # noqa: E402
import test_ws_chat_round6 as tr6  # noqa: E402
import _shell_fakes as F  # noqa: E402
from test_shell_lifecycle import ShellCase  # noqa: E402

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from acadagent import build, panel  # noqa: E402

LONG = "Left motor bracket with cable cl"[:30]          # 30 characters
SIDEBAR_340 = (340, 700)


def _result(label=LONG, vol=12345.6, solids=2, bb=(120.5, 80, 45.25)):
    return build.Result(True, "model.py", created=["Body"], measurements=[
        {"name": "Body", "label": label, "volume_mm3": vol, "solids": solids,
         "bbox_bound": list(bb)}], doc="Part")


def old_line(m):
    """The build line before R1572 (panel.py at af4d5f0)."""
    vol = "{:,.1f}".format(float(m["volume_mm3"])).replace(",", " ")
    dims = " x ".join("%g" % v for v in m["bbox_bound"])
    n = m.get("solids")
    return "%-18s %10s mm³  %s%s" % (m["label"][:18], vol, dims,
                                     "  (%s solids)" % n if n and n > 1 else "")


def too_wide(label, lines):
    """The lines of `lines` that are wider than `label` draws them."""
    fm = QtGui.QFontMetrics(label.font())
    room = label.contentsRect().width()
    return [(ln, fm.horizontalAdvance(ln), room) for ln in lines
            if fm.horizontalAdvance(ln) > room]


class TestS11BuildCard(tr6._Shown):

    def build_once(self, res):
        self.turn_state()
        self.patch(build, "start", twp._now(res))
        self.p._run_build(["model.py"])
        self.settle(0.3)
        return self.cards("Building the model")[-1]

    def test_no_line_wider_than_the_card_at_340(self):
        self.show_at(SIDEBAR_340)
        self.assertEqual(LONG.__len__(), 30)
        card = self.build_once(_result())
        body = card.body
        lines = body.text().split("\n")
        print("\n  [R1572] card %d px, body %d px: %r"
              % (card.width(), body.contentsRect().width(), lines))
        self.assertLessEqual(card.width(), SIDEBAR_340[0])
        self.assertEqual(too_wide(body, lines), [])
        self.assertTrue(lines[0].startswith(LONG[:8]), lines[0])
        self.assertIn("…", lines[0].split("  ")[0], "the name is cut")
        self.assertIn("120.5 x 80 x 45.25 mm", lines[0])
        self.assertIn("12 345.6 mm³", body.toolTip())
        self.assertIn("2 solids", body.toolTip())
        self.assertIn(LONG, body.toolTip(), "the full name is in the tooltip")

    def test_sabotage_the_old_line_is_wider_than_the_card(self):
        self.show_at(SIDEBAR_340)
        card = self.build_once(_result())
        m = _result().measurements[0]
        self.assertNotEqual(too_wide(card.body, [old_line(m)]), [],
                            "the old format fits: the check cannot fail")

    def test_done_title_and_status(self):
        self.show_at(SIDEBAR_340)
        card = self.build_once(_result())
        name = card.findChild(QtWidgets.QLabel, "ToolName")
        self.assertEqual(name.text(), "Built 1 part")
        self.assertEqual(card.status.text(), "1 built")
        self.assertTrue(card.status.isHidden(), "the count is drawn twice")
        self.assertEqual(card.spec[0], "Building the model")
        # a new build in the same card is "Building the model" again
        card.set_status("building", "run")
        self.assertEqual(name.text(), "Building the model")
        self.assertFalse(card.status.isHidden())
        card.set_status("3 built", "ok")
        self.assertEqual(name.text(), "Built 3 parts")
        # other cards never change their title
        other = panel.ToolCard("Claude Code", "")
        other.set_status("2 built", "ok")
        self.assertEqual(other.findChild(QtWidgets.QLabel, "ToolName").text(),
                         "Claude Code")
        self.assertFalse(other.status.isHidden())
        other.deleteLater()

    def test_the_done_title_survives_a_snapshot(self):
        self.show_at(SIDEBAR_340)
        self.build_once(_result())
        kept = self.p._snapshot("uid-t")
        for c in self.p.findChildren(panel.ToolCard):
            c.hide()
            c.deleteLater()
        self.assertEqual(self.p._restore(kept), 1)
        self.settle(0.1)
        back = [c for c in self.p.findChildren(panel.ToolCard)
                if not c.isHidden() and c.spec[0] == "Building the model"]
        self.assertTrue(back)
        self.assertEqual(back[-1].findChild(QtWidgets.QLabel, "ToolName").text(),
                         "Built 1 part")

    def test_elide(self):
        self.assertEqual(panel._elide("Box", 18), "Box")
        self.assertEqual(len(panel._elide(LONG, 18)), 18)
        self.assertEqual(panel.built_title(2), "Built 2 parts")


class TestS14ShortcutSheet(ShellCase):

    def sheet(self):
        dlg = self.shell.open_shortcut_sheet(self.mw)

        def close(d=dlg):
            try:
                d.close()
            except RuntimeError:
                pass                    # went with the main window
        self.addCleanup(close)
        dlg.resize(460, 620)
        F.pump(30)
        return dlg

    def overflow(self, dlg):
        """Labels in the sheet whose right edge is past the viewport."""
        vp = dlg.scroll.viewport()
        out = []
        for lbl in dlg.scroll.widget().findChildren(QtWidgets.QLabel):
            if lbl.isHidden():
                continue
            right = lbl.mapTo(vp, QtCore.QPoint(lbl.width(), 0)).x()
            need = lbl.width() if lbl.wordWrap() else max(
                lbl.width(), lbl.sizeHint().width())
            right = lbl.mapTo(vp, QtCore.QPoint(need, 0)).x()
            if right > vp.width() + 1:
                out.append((lbl.text(), right, vp.width()))
        return out

    def test_no_horizontal_scroll_at_460(self):
        dlg = self.sheet()
        vp = dlg.scroll.viewport()
        inner = dlg.scroll.widget()
        print("\n  [R1572] sheet 460: viewport %d, inner %d (min %d)"
              % (vp.width(), inner.width(), inner.minimumSizeHint().width()))
        self.assertFalse(dlg.scroll.horizontalScrollBar().isVisible())
        self.assertLessEqual(inner.minimumSizeHint().width(), vp.width())
        self.assertEqual(self.overflow(dlg), [])
        # the rows do not sit on each other
        texts = [l for l in inner.findChildren(QtWidgets.QLabel, "SheetText")
                 if not l.isHidden()]
        self.assertTrue(texts)
        for a in texts:
            for b in texts:
                if a is not b and a.x() == b.x():
                    self.assertFalse(a.geometry().intersects(b.geometry()),
                                     (a.text(), b.text()))

    def clipped(self, dlg):
        """Wrapped rows shorter than the height their text needs at their
        width (final review: shortcuts-clipped)."""
        out = []
        for lbl in dlg.scroll.widget().findChildren(QtWidgets.QLabel, "SheetText"):
            if lbl.isHidden():
                continue
            need = lbl.heightForWidth(lbl.width())
            if need > lbl.height() + 1:
                out.append((lbl.text(), lbl.width(), lbl.height(), need))
        return out

    def test_wrapped_rows_are_not_clipped(self):
        """The real app's font wraps three rows at 460 px; this font is
        narrower, so narrower sheets make rows wrap here too."""
        app = QtWidgets.QApplication.instance()
        repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        with open(os.path.join(repo, "brand", "assets", "AtechLight.qss"),
                  encoding="utf-8") as fh:
            app.setStyleSheet(fh.read())      # as in the app: its font, late
        self.addCleanup(app.setStyleSheet, "")
        wrapped = 0
        for w in (300, 360, 460):
            dlg = self.sheet()
            dlg.resize(w, 620)
            F.pump(30)
            self.assertEqual(self.clipped(dlg), [], w)
            line = dlg.fontMetrics().height()
            wrapped += sum(1 for lbl in dlg.scroll.widget().findChildren(
                QtWidgets.QLabel, "SheetText") if lbl.height() > 1.6 * line)
        self.assertGreater(wrapped, 0, "no row wrapped: nothing was tested")

    def test_sabotage_an_unwrapped_long_row_is_found(self):
        dlg = self.sheet()
        inner = dlg.scroll.widget()
        bad = QtWidgets.QLabel("x" * 200, inner)
        inner.layout().insertWidget(0, bad)
        F.pump(30)
        self.assertNotEqual(self.overflow(dlg), [])


if __name__ == "__main__":
    unittest.main()
