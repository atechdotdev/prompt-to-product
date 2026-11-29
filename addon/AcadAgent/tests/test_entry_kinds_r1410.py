"""R1410: the panel's transcript entry registry (panel.register_entry_kind).

    QT_QPA_PLATFORM=offscreen <bundled python> -m unittest -v test_entry_kinds_r1410

A widget kind outside panel.py (the look check card of look_gate.py) keeps
its place in a document's transcript: its to_entry() goes into _snapshot,
and _restore draws it again through the from_entry registered for its kind.
A kind whose module was never imported is found through _ENTRY_PROVIDERS.
An unknown kind is skipped with a log line, never an exception.

Sabotage: without the _restore hook (the registry is never asked) the
dummy does not come back.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    import test_ws_chat_panel as twp
    from PySide6 import QtWidgets
    from acadagent import panel, projects_store as ps
except Exception:                                      # noqa: BLE001
    twp = panel = None

KIND = "dummy_r1410"


if panel is not None:
    class Dummy(QtWidgets.QLabel):
        def __init__(self, value):
            super().__init__("dummy %s" % value)
            self.value = value

        def to_entry(self):
            return {"kind": KIND, "value": self.value}

    class Broken(QtWidgets.QLabel):
        def to_entry(self):
            raise RuntimeError("broken widget")

    def from_entry(p, e):
        return Dummy(e.get("value"))


@unittest.skipIf(twp is None, "panel tests need the bundled python (PySide6)")
class TestEntryKinds(twp.Case if twp is not None else unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.logged = []
        self.patch(panel, "_log", lambda msg: self.logged.append(msg))
        self.patch(panel, "_ENTRY_KINDS", {})
        self.patch(panel, "_ENTRY_PROVIDERS", dict(panel._ENTRY_PROVIDERS))
        self.patch(panel, "_PROVIDERS_TRIED", set())

    def dummies(self):
        return [w for w in self.p.findChildren(Dummy) if not w.isHidden()]

    def round_trip(self):
        self.p._add(Dummy(7))
        snap = self.p._snapshot("uid-x")
        self.p._clear_transcript()
        QtWidgets.QApplication.processEvents()
        self.assertEqual(self.dummies(), [])
        self.p._restore(snap)
        return snap

    def test_registered_kind_survives_snapshot_and_restore(self):
        self.assertTrue(panel.register_entry_kind(KIND, from_entry))
        snap = self.round_trip()
        self.assertIn({"kind": KIND, "value": 7}, snap["entries"])
        self.assertEqual([w.value for w in self.dummies()], [7])

    def test_sabotage_without_the_restore_hook(self):
        panel.register_entry_kind(KIND, from_entry)
        self.patch(panel, "_entry_widget", lambda p, kind, e: None)
        self.round_trip()
        self.assertEqual(self.dummies(), [], "sabotage still restored the dummy")

    def test_unregistered_widget_is_not_kept(self):
        snap = self.round_trip()
        self.assertEqual([e for e in snap["entries"] if e.get("kind") == KIND], [])
        self.assertTrue(any("Dummy not kept" in m for m in self.logged), self.logged)

    def test_unknown_kind_is_skipped_with_a_log_line(self):
        self.p._restore({"entries": [{"kind": "nobody_knows", "x": 1},
                                         {"kind": None},
                                         {"kind": "bubble", "text": "hi", "role": "user"}]})
        self.assertIn("hi", self.bubbles())
        self.assertTrue(any("nobody_knows" in m for m in self.logged), self.logged)

    def test_from_entry_errors_are_caught(self):
        def bad(p, e):
            raise ValueError("bad entry")
        panel.register_entry_kind(KIND, bad)
        self.p._restore({"entries": [{"kind": KIND}]})
        self.assertTrue(any("not restored" in m for m in self.logged), self.logged)
        self.p._add(Broken("x"))
        snap = self.p._snapshot("uid-x")
        self.assertEqual([e for e in snap["entries"] if e.get("kind") == KIND], [])

    def test_builtin_kinds_cannot_be_replaced(self):
        for k in ("bubble", "card", "notice", "shot", "", None):
            self.assertFalse(panel.register_entry_kind(k, from_entry))
        self.assertFalse(panel.register_entry_kind("x", "not callable"))

    def test_provider_module_is_imported_on_first_use(self):
        d = tempfile.mkdtemp(prefix="atech-r1410-")
        with open(os.path.join(d, "fake_provider_r1410.py"), "w") as fh:
            fh.write("from acadagent import panel\n"
                     "import test_entry_kinds_r1410 as t\n"
                     "panel.register_entry_kind(t.KIND, t.from_entry)\n")
        sys.path.insert(0, d)
        self.addCleanup(sys.path.remove, d)
        self.addCleanup(sys.modules.pop, "fake_provider_r1410", None)
        panel._ENTRY_PROVIDERS[KIND] = "fake_provider_r1410"
        self.p._restore({"entries": [{"kind": KIND, "value": 3}]})
        self.assertEqual([w.value for w in self.dummies()], [3])

    def test_missing_provider_is_no_error(self):
        # look_gate.py arrives in wave 2; until then a lookgate entry is skipped
        panel._ENTRY_PROVIDERS["lookgate"] = "acadagent.no_such_module_r1410"
        self.assertIsNone(panel._entry_kind("lookgate"))
        self.p._restore({"entries": [{"kind": "lookgate", "level": 1}]})
        self.assertTrue(any("lookgate" in m for m in self.logged), self.logged)

    def test_lookgate_fields_travel_in_the_project_file(self):
        out = ps.serialize_transcript({"entries": [
            {"kind": "lookgate", "level": 1, "image": "lookgate_1.png", "choice": None,
             "seconds_left": 42, "critic": None, "redo": 0, "widget": object()},
            {"kind": KIND, "value": 1}]})
        self.assertEqual(out["entries"], [
            {"kind": "lookgate", "level": 1, "image": "lookgate_1.png", "choice": None,
             "seconds_left": 42, "critic": None, "redo": 0}])


if __name__ == "__main__":
    unittest.main()
