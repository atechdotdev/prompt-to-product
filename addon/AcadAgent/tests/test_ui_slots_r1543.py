"""R1543: acadagent/ui_slots.py, the one registration API (INT-C1).

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \
        <built python> -m unittest test_ui_slots_r1543

register / fill / order / replace; a raising factory is skipped and logged;
an empty slot hides its container; a slot widget that hides or shows itself
hides or shows the container; refresh refills a live container and drops a
deleted one; providers are imported once, never offscreen unless
ATECH_UI_PROVIDERS=1, and a provider that raises does not stop the fill;
actions resolve callable labels, honour `when`, pass `source` through; an
unknown slot raises ValueError; container attributes reach the factory.
Every rule has a case that would fail if the rule were broken.
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from acadagent import ui_slots  # noqa: E402


def pump():
    for _ in range(3):
        APP.processEvents()


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = ({k: dict(v) for k, v in ui_slots._WIDGETS.items()},
                      {k: dict(v) for k, v in ui_slots._ACTIONS.items()},
                      set(ui_slots._TRIED), ui_slots.PROVIDERS)
        for d in list(ui_slots._WIDGETS.values()) + list(ui_slots._ACTIONS.values()):
            d.clear()
        self.logged = []
        p = mock.patch.object(ui_slots, "_log", self.logged.append)
        p.start()
        self.addCleanup(p.stop)
        self.top = QtWidgets.QWidget()
        self.top.resize(300, 200)
        self.box = QtWidgets.QWidget(self.top)
        QtWidgets.QVBoxLayout(self.top).addWidget(self.box)

    def tearDown(self):
        w, a, tried, prov = self.saved
        for k in ui_slots._WIDGETS:
            ui_slots._WIDGETS[k].clear()
            ui_slots._WIDGETS[k].update(w[k])
        for k in ui_slots._ACTIONS:
            ui_slots._ACTIONS[k].clear()
            ui_slots._ACTIONS[k].update(a[k])
        ui_slots._TRIED.clear()
        ui_slots._TRIED.update(tried)
        ui_slots.PROVIDERS = prov
        self.top.deleteLater()
        pump()


def label(text):
    return lambda parent: QtWidgets.QLabel(text, parent)


class TestRegisterFill(Base):
    def test_contract_names(self):
        self.assertEqual(ui_slots.WIDGET_SLOTS, (
            "home.style", "home.setup", "composer.style", "settings.setup",
            "settings.agent", "settings.style", "settings.updates"))
        self.assertEqual(ui_slots.ACTION_SLOTS, (
            "notice.engine_install", "notice.signin", "menu.settings", "palette"))
        self.assertEqual(ui_slots.PROVIDERS,
                         ("acadagent.style_ui", "acadagent.setup_chips"))

    def test_order_replace_and_parent(self):
        ui_slots.register("settings.updates", "b", label("B"), order=50)
        ui_slots.register("settings.updates", "a", label("A"), order=50)
        ui_slots.register("settings.updates", "z", label("Z first"), order=10)
        ui_slots.register("settings.updates", "b", label("B again"), order=50)
        got = ui_slots.fill("settings.updates", self.box)
        self.assertEqual([w.text() for w in got], ["Z first", "A", "B again"])
        lay = self.box.layout()
        self.assertEqual([lay.itemAt(i).widget().text() for i in range(lay.count())],
                         ["Z first", "A", "B again"])
        self.assertTrue(all(w.parentWidget() is self.box for w in got))
        # a second fill replaces, it does not add
        ui_slots.unregister("settings.updates", "a")
        got = ui_slots.fill("settings.updates", self.box)
        self.assertEqual(self.box.layout().count(), 2)
        self.assertEqual([w.text() for w in got], ["Z first", "B again"])

    def test_raising_factory_is_skipped_and_logged(self):
        def boom(parent):
            raise RuntimeError("factory broke")
        ui_slots.register("settings.setup", "bad", boom, order=1)
        ui_slots.register("settings.setup", "good", label("good"), order=2)
        got = ui_slots.fill("settings.setup", self.box)
        self.assertEqual([w.text() for w in got], ["good"])
        self.assertTrue(any("factory broke" in m for m in self.logged), self.logged)
        # not a widget: skipped and logged too
        ui_slots.register("settings.setup", "good", lambda p: "text", order=2)
        self.assertEqual(ui_slots.fill("settings.setup", self.box), [])
        self.assertTrue(any("not a QWidget" in m for m in self.logged))

    def test_empty_slot_hides_the_container(self):
        self.top.show()
        pump()
        self.assertEqual(ui_slots.fill("settings.agent", self.box), [])
        self.assertTrue(self.box.isHidden())
        ui_slots.register("settings.agent", "x", label("x"))
        ui_slots.fill("settings.agent", self.box)
        self.assertFalse(self.box.isHidden())
        # a factory that returns None does not count
        ui_slots.register("settings.agent", "x", lambda p: None)
        ui_slots.fill("settings.agent", self.box)
        self.assertTrue(self.box.isHidden())

    def test_a_widget_that_hides_itself_hides_the_container(self):
        made = []

        def bar(parent):
            w = QtWidgets.QLabel("style bar", parent)
            made.append(w)
            return w
        ui_slots.register("composer.style", "style", bar)
        ui_slots.fill("composer.style", self.box)
        # before the window is on screen (visible-to rule) ...
        self.assertFalse(self.box.isHidden())
        made[0].hide()
        self.assertTrue(self.box.isHidden())
        made[0].show()
        self.assertFalse(self.box.isHidden())
        # ... and while it is
        self.top.show()
        pump()
        self.assertTrue(made[0].isVisible())
        made[0].hide()
        self.assertTrue(self.box.isHidden())
        made[0].show()
        self.assertFalse(self.box.isHidden())
        self.assertTrue(made[0].isVisible())
        # the container hiding with its window is not a slot change
        self.top.hide()
        self.assertFalse(self.box.isHidden())

    def test_sabotage_no_event_filter_keeps_the_container_shown(self):
        """The hide case above can fail: without the filter the
        container stays shown under a hidden widget."""
        made = []
        ui_slots.register("composer.style", "style",
                          lambda p: made.append(QtWidgets.QLabel("bar", p)) or made[-1])
        with mock.patch.object(ui_slots._Watch, "eventFilter", lambda *a: False):
            ui_slots.fill("composer.style", self.box)
            made[0].hide()
            self.assertFalse(self.box.isHidden())

    def test_refresh_refills_live_and_drops_deleted(self):
        texts = ["one"]
        ui_slots.register("home.setup", "setup", lambda p: QtWidgets.QLabel(texts[0], p))
        other = QtWidgets.QWidget(self.top)
        ui_slots.fill("home.setup", self.box)
        ui_slots.fill("home.setup", other)
        self.assertEqual(len(ui_slots.containers("home.setup")), 2)
        texts[0] = "two"
        import shiboken6
        shiboken6.delete(other)
        ui_slots.refresh("home.setup")
        self.assertEqual(ui_slots.containers("home.setup"), [self.box])
        self.assertEqual(self.box.layout().itemAt(0).widget().text(), "two")
        self.assertEqual(self.box.layout().count(), 1)

    def test_container_attributes_reach_the_factory(self):
        seen = {}

        def f(container):
            seen["dialog"] = getattr(container, "dialog", None)
            seen["parent"] = container
            return None
        self.box.dialog = "the dialog"
        ui_slots.register("settings.style", "taste", f)
        ui_slots.fill("settings.style", self.box)
        self.assertEqual(seen["dialog"], "the dialog")
        self.assertIs(seen["parent"], self.box)

    def test_unknown_slot_raises(self):
        with self.assertRaises(ValueError):
            ui_slots.register("settings.nope", "k", label("x"))
        with self.assertRaises(ValueError):
            ui_slots.register_action("menu.nope", "k", "x", lambda s: None)
        with self.assertRaises(ValueError):          # a widget slot is not an action slot
            ui_slots.register_action("settings.style", "k", "x", lambda s: None)
        # fill and actions never raise
        self.assertEqual(ui_slots.fill("settings.nope", self.box), [])
        self.assertEqual(ui_slots.actions("menu.nope"), [])

    def test_restyle_reaches_slot_widgets(self):
        calls = []

        class W(QtWidgets.QLabel):
            def restyle(self):
                calls.append(self.text())
        ui_slots.register("settings.agent", "w", lambda p: W("w", p))
        ui_slots.fill("settings.agent", self.box)
        ui_slots.restyle()
        self.assertEqual(calls, ["w"])


class TestActions(Base):
    def test_labels_when_and_source(self):
        got = []
        state = {"engine": "Claude Code", "offer": True}
        ui_slots.register_action("notice.engine_install", "setup",
                                 lambda: "Install " + state["engine"],
                                 lambda source: got.append(source), order=10)
        ui_slots.register_action("notice.engine_install", "later", "Later",
                                 lambda source: None, order=20,
                                 when=lambda: state["offer"])

        def broken():
            raise RuntimeError("no idea")
        ui_slots.register_action("notice.engine_install", "bad", "Bad",
                                 lambda s: None, order=30, when=broken)
        ui_slots.register_action("notice.engine_install", "badlabel",
                                 lambda: 1 / 0, lambda s: None, order=40)
        acts = ui_slots.actions("notice.engine_install")
        self.assertEqual([t for t, _ in acts], ["Install Claude Code", "Later"])
        acts[0][1]("the notice")
        self.assertEqual(got, ["the notice"])
        state.update(engine="Codex", offer=False)
        self.assertEqual([t for t, _ in ui_slots.actions("notice.engine_install")],
                         ["Install Codex"])
        self.assertTrue(any("no idea" in m for m in self.logged))
        self.assertTrue(any("division" in m for m in self.logged))


class TestProviders(Base):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp(prefix="ui-slots-")
        sys.path.insert(0, self.tmp)
        self.addCleanup(sys.path.remove, self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.count = os.path.join(self.tmp, "count.txt")
        with open(os.path.join(self.tmp, "fake_provider_r1543.py"), "w") as fh:
            fh.write(
                "from acadagent import ui_slots\n"
                "with open(%r, 'a') as fh:\n"
                "    fh.write('x')\n"
                "from PySide6 import QtWidgets\n"
                "ui_slots.register('home.style', 'fake',"
                " lambda p: QtWidgets.QLabel('from provider', p))\n" % self.count)
        with open(os.path.join(self.tmp, "raising_provider_r1543.py"), "w") as fh:
            fh.write("raise RuntimeError('provider broke at import')\n")
        for m in ("fake_provider_r1543", "raising_provider_r1543"):
            sys.modules.pop(m, None)
            self.addCleanup(sys.modules.pop, m, None)
        ui_slots.PROVIDERS = ("raising_provider_r1543", "no_such_provider_r1543",
                              "fake_provider_r1543")
        ui_slots._TRIED.clear()
        env = mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"})
        env.start()
        self.addCleanup(env.stop)

    def imports(self):
        try:
            with open(self.count) as fh:
                return len(fh.read())
        except OSError:
            return 0

    def test_offscreen_without_the_flag_imports_nothing(self):
        os.environ.pop("ATECH_UI_PROVIDERS", None)
        self.assertFalse(ui_slots.providers_enabled())
        self.assertEqual(ui_slots.fill("home.style", self.box), [])
        self.assertEqual(self.imports(), 0)

    def test_flag_imports_once_and_a_raising_provider_does_not_stop_it(self):
        os.environ["ATECH_UI_PROVIDERS"] = "1"
        self.addCleanup(os.environ.pop, "ATECH_UI_PROVIDERS", None)
        got = ui_slots.fill("home.style", self.box)
        self.assertEqual([w.text() for w in got], ["from provider"])
        ui_slots.fill("home.style", self.box)
        ui_slots.actions("palette")
        self.assertEqual(self.imports(), 1)              # once
        self.assertTrue(any("provider broke at import" in m for m in self.logged),
                        self.logged)
        # a provider that is simply not there is not an error
        self.assertFalse(any("no_such_provider_r1543" in m for m in self.logged))

    def test_flag_zero_and_a_real_display(self):
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "xcb"}):
            os.environ.pop("ATECH_UI_PROVIDERS", None)
            self.assertTrue(ui_slots.providers_enabled())
            os.environ["ATECH_UI_PROVIDERS"] = "0"
            self.assertFalse(ui_slots.providers_enabled())
        os.environ.pop("ATECH_UI_PROVIDERS", None)

    def test_sabotage_inverted_rule_fails_one_of_the_two(self):
        """The rule inverted imports offscreen without the flag (or not
        with it): one of the two assertions above sees it."""
        inverted = lambda: not (os.environ.get("ATECH_UI_PROVIDERS") == "1")  # noqa: E731
        with mock.patch.object(ui_slots, "providers_enabled", inverted):
            os.environ.pop("ATECH_UI_PROVIDERS", None)
            ui_slots.fill("home.style", self.box)
            self.assertEqual(self.imports(), 1)          # imported: the guard would fail


if __name__ == "__main__":
    unittest.main()
