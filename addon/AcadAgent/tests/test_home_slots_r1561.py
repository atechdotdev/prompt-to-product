"""R1561: Home with one primary, the reserved slots, the build mode next to
the prompt, and one prompt at a time (SPEC-ui F.2, F.5), headless.

    Home     HomeSetupSlot above the title (where the all-caps eyebrow
             was), HeroOptions under the prompt box: HomeHardwareSwitch and
             HomeStyleSlot. "Start" is the ONE filled button, even with the
             slots filled by chips and a setup button.
    Sidebar  ComposerStyleSlot above the composer box. While Home shows and
             no document is open, the Welcome is the short "home" kind (no
             "Try asking" examples) and a message sent from the composer
             starts a project through shell.start_from_prompt.
    Welcome  the no-document actions end with "Sample crane".

Each block has a sabotage test: the fix broken on purpose, the check seen
to fail.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      <built python> -m unittest test_home_slots_r1561 -v
"""
import inspect
import os
import sys
import textwrap
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import test_chat_robustness as tcr  # noqa: E402  (sets HOME, Qt, settings)
import test_ws_chat_panel as twp  # noqa: E402

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import acadagent  # noqa: E402
from acadagent import capture, panel, style, ui_slots  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _unregister(slot, key):
    ui_slots.unregister(slot, key)


def _register(test, slot, key, factory):
    ui_slots.register(slot, key, factory)
    test.addCleanup(_unregister, slot, key)


def _close(rgb, want, tol=3):
    return all(abs(a - b) <= tol for a, b in zip(rgb, want))


# ------------------------------------------------------------------ Home
class HomeCase(unittest.TestCase):
    def home(self):
        from acadagent import shell
        self.shell = shell
        h = shell.HomeView()
        self.addCleanup(h.deleteLater)
        return h

    def test_slots_hidden_when_empty(self):
        h = self.home()
        for name in ("HomeSetupSlot", "HomeStyleSlot"):
            c = h.findChild(QtWidgets.QWidget, name)
            self.assertIsNotNone(c, name)
            self.assertTrue(c.isHidden(), name)
            self.assertIs(c.home, h)
        opts = h.findChild(QtWidgets.QWidget, "HeroOptions")
        self.assertIsNotNone(opts)
        self.assertIs(h.style_slot.parentWidget(), opts)
        # R1710: no build-mode switch on Home: the New project sheet asks it
        self.assertIsNone(h.findChild(QtWidgets.QToolButton, "HomeHardwareSwitch"))
        self.assertIsNone(h.home_hw)
        self.assertIsNone(h.findChild(QtWidgets.QLabel, "HeroKicker"))
        texts = [w.text() for w in h.findChildren(QtWidgets.QLabel)]
        self.assertFalse([t for t in texts if "READY TO PRINT" in t])
        self.assertFalse(hasattr(h, "btn_account"))

    def test_slots_show_with_a_factory_that_got_home(self):
        got = {}

        def setup(c):
            got["setup"] = c.home
            return style.button("Finish setup (2 left)", "secondary", "sm", parent=c)

        def chips(c):
            got["style"] = c.home
            return style.button("Retro", "chip", parent=c)
        _register(self, "home.setup", "test", setup)
        _register(self, "home.style", "test", chips)
        h = self.home()
        self.assertIs(got["setup"], h)
        self.assertIs(got["style"], h)
        self.assertFalse(h.setup_slot.isHidden())
        self.assertFalse(h.style_slot.isHidden())
        # above the title, under the prompt box
        lay = h.hero.layout().itemAt(0).layout()
        order = [lay.itemAt(i).widget() for i in range(lay.count())]
        self.assertLess(order.index(h.setup_slot), order.index(h.hero_title))
        box = h.prompt.parentWidget()
        self.assertLess(order.index(box), order.index(h.hero_options))

    # -- one primary -----------------------------------------------------
    def primaries(self, checked_variant):
        def setup(c):
            return style.button("Finish setup (2 left)", "secondary", "sm", parent=c)

        def chips(c):
            row = QtWidgets.QWidget(c)
            lay = QtWidgets.QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            for i, label in enumerate(("Agent's choice", "Retro", "Soft")):
                # the sabotage gives the picked chip a filled look
                b = style.button(label, checked_variant if i == 1 else "chip",
                                 "sm", checkable=True)
                b.setChecked(i == 1)
                lay.addWidget(b)
            return row
        _register(self, "home.setup", "test", setup)
        _register(self, "home.style", "test", chips)
        h = self.home()
        h.prompt.setText("a lamp")            # "Start" is enabled
        h.resize(1280, 720)
        h.restyle()
        h.show()
        for _ in range(5):
            APP.processEvents()
        img = h.grab().toImage()
        want = QtGui.QColor(style.tokens()["btn_bg"])
        want = (want.red(), want.green(), want.blue())
        found = []
        for b in h.findChildren(QtWidgets.QAbstractButton):
            if not b.isVisible() or b.visibleRegion().isEmpty():
                continue
            # a point in the left padding: the fill, not a glyph
            pt = b.mapTo(h, QtCore.QPoint(min(8, b.width() // 2), b.height() // 2))
            if not img.rect().contains(pt):
                continue
            c = img.pixelColor(pt)
            if _close((c.red(), c.green(), c.blue()), want):
                found.append(b.text() or b.objectName())
        h.hide()
        return h, found

    def test_one_primary_with_the_slots_filled(self):
        h, found = self.primaries("chip")
        print("\n  [R1561] filled buttons on Home: %r" % (found,))
        self.assertEqual(found, [h.btn_go.text()])
        self.assertEqual(h.btn_go.text(), "Start")

    def test_sabotage_a_primary_chip_is_found(self):
        _h, found = self.primaries("primary")
        self.assertEqual(len(found), 2, found)


# ----------------------------------------------------------------- panel
class PanelCase(twp.Case):
    def welcome_rows(self):
        return [r for r in self.p._empty.rows if not r.isHidden()] \
            if self.p._empty is not None else []


class TestComposerSlotEmpty(PanelCase):
    def test_hidden_when_empty(self):
        c = self.p.findChild(QtWidgets.QWidget, "ComposerStyleSlot")
        self.assertIsNotNone(c)
        self.assertTrue(c.isHidden())
        self.assertIs(c.panel, self.p)
        # directly above the composer box
        lay = self.p.composer.parentWidget().layout()
        order = [lay.itemAt(i).widget() for i in range(lay.count())]
        self.assertEqual(order.index(c) + 1, order.index(self.p.composer))


class TestComposerSlotFilled(PanelCase):
    def setUp(self):
        self.got = []

        def bar(c):
            self.got.append(c.panel)
            return QtWidgets.QLabel("Style: Retro", c)
        ui_slots.register("composer.style", "test", bar)
        self.addCleanup(_unregister, "composer.style", "test")
        super().setUp()

    def test_shown_and_the_factory_got_the_panel(self):
        self.assertEqual(self.got, [self.p])
        self.assertFalse(self.p.style_slot.isHidden())


class TestNodocActions(unittest.TestCase):
    def test_sample_crane_last(self):
        fake = mock.Mock(_crane_available=lambda: True,
                         _on_new_document=1, _on_open_file=2,
                         _on_getting_started=3, _on_reference=4)
        acts = panel.AgentPanel._nodoc_actions(fake)
        self.assertEqual([a[0] for a in acts],
                         ["New…", "Open file…", "How it works", "Sample crane"])
        fake = mock.Mock(_crane_available=lambda: False,
                         _on_new_document=1, _on_open_file=2,
                         _on_getting_started=3)
        self.assertNotIn("Sample crane",
                         [a[0] for a in panel.AgentPanel._nodoc_actions(fake)])


def _without_guard():
    """AgentPanel._on_send recompiled from its source with the R1561 guard
    removed: the sabotage build."""
    src = textwrap.dedent(inspect.getsource(panel.AgentPanel._on_send))
    old = ("if self._home_shown and self._active_document() is None \\\n"
           "            and self._route_home(text):")
    assert old in src, "sabotage changed nothing"
    ns = {}
    exec(src.replace(old, "if False:"), panel.AgentPanel._on_send.__globals__, ns)   # noqa: S102
    return ns["_on_send"]


class TestHomeRouting(PanelCase):
    def setUp(self):
        super().setUp()
        self.started, self.sent = [], []
        fake = types.ModuleType("acadagent.shell")

        def start_from_prompt(text):
            self.started.append(text)
            return object()                     # a document came back
        fake.start_from_prompt = start_from_prompt
        saved_mod = sys.modules.get("acadagent.shell")
        sys.modules["acadagent.shell"] = fake
        saved_attr = getattr(acadagent, "shell", None)
        acadagent.shell = fake

        def restore():
            if saved_mod is not None:
                sys.modules["acadagent.shell"] = saved_mod
            else:
                sys.modules.pop("acadagent.shell", None)
            if saved_attr is not None:
                acadagent.shell = saved_attr
            elif hasattr(acadagent, "shell"):
                del acadagent.shell
        self.addCleanup(restore)
        self.patch(self.p, "_send_claude",
                   lambda text, *a, **k: self.sent.append(text) or True)

    def type_and_send(self, text="a box"):
        self.p.input.setPlainText(text)
        self.p._on_send()

    def test_home_shown_sends_through_start_from_prompt(self):
        self.assertIsNone(self.fc.mod.ActiveDocument)
        self.assertEqual(self.p._empty_kind, "nodoc", "a standalone panel")
        self.p.set_home_shown(True)
        self.assertEqual(self.p._empty_kind, "home")
        self.assertEqual(self.p._empty.title.text(), "Start on Home")
        self.assertEqual(self.p._empty.rows, [], "no Try asking examples")
        self.assertIsNone(self.p._empty._sec)
        self.type_and_send()
        self.assertEqual(self.started, ["a box"])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.p.input.toPlainText(), "")

    def test_home_not_shown_sends_here(self):
        self.p.set_home_shown(True)
        self.p.set_home_shown(False)
        self.assertEqual(self.p._empty_kind, "nodoc")
        self.type_and_send()
        self.assertEqual(self.started, [])
        self.assertEqual(self.sent, ["a box"])

    def test_no_project_made_sends_here(self):
        sys.modules["acadagent.shell"].start_from_prompt = \
            lambda text: self.started.append(text)       # returns None
        self.p.set_home_shown(True)
        self.type_and_send()
        self.assertEqual(self.started, ["a box"])
        self.assertEqual(self.sent, ["a box"])

    def test_sabotage_without_the_guard_it_reaches_send_claude(self):
        self.p.set_home_shown(True)
        self.patch(self.p, "_on_send", types.MethodType(_without_guard(), self.p))
        self.type_and_send()
        self.assertEqual(self.started, [])
        self.assertEqual(self.sent, ["a box"], "the routing check could not fail")


def setUpModule():
    """As test_ws_chat_panel: keep HOME private for every case here."""
    os.makedirs(os.path.join(tcr._TMP, "home"), exist_ok=True)
    os.environ["HOME"] = os.path.join(tcr._TMP, "home")
    capture.cleanup_session_dir()


def tearDownModule():
    tcr.tearDownModule()


if __name__ == "__main__":
    unittest.main()
