"""R1571: the wording pass (UI spec H.1 S1-S4, S15, H.2 W2 W3 W5 W7 W12-W17
W21 and the leading-verb rule).

Mostly pure `ast` scans of acadagent/*.py string constants, plus a few
offscreen menu checks. Every scan has a sabotage fixture it must catch:

  S1   no label of the gear menu or the Atech menu (commands.py MenuText)
       holds a single "&" (a QMenu eats it as a mnemonic)
  S2   "Show in Finder" only on macOS: Files on Linux, Explorer on Windows
  S3   no "⌘" or "Ctrl+" in the text arguments of setToolTip / setText /
       setPlaceholderText / setStatusTip / addAction / the QLabel,
       QPushButton, QToolButton, QAction constructors / style.button /
       the notices (shell.py, panel.py, navbar.py). SHORTCUTS and
       FREECAD_KEYS tables and QKeySequence / setShortcut / key_text
       arguments are not scanned: a nested call is never read.
  S4   no "..." in the label of a QPushButton / QAction / QLabel / setText /
       addAction / style.button (the "…" character instead)
  S15  no all-caps section label (_sheet_section, navbar, panel)
  W2/W5  the Atech menu in sentence case, "Settings…" in both menus
  W3   engine.available says "Settings", not "Agent Settings"
  W7   the shortcut sheet says "Chat" / "Modules"
  W12-W16  no "model.py" / "intent.json" in the card and notice texts of
       panel.py (log calls and the agent's own messages are not scanned)
  W17  "The details are in the Report view." in no notice
  W21  "Prompt To Product" (the old name) in no user text
  Leading verb: "Make" starts only "Make it" and "Make assembly video";
       "Edit" only "Edit shapes" / "Edit part", never a menu title.

PENDING_UI3 lists what the same wave's UI-3 changes in its own regions
(Sidebar, ViewBar, HomeView, Welcome and the start-card notices): those are
skipped here until UI-3 is merged, then the list is emptied.

    cd addon/AcadAgent/tests && QT_QPA_PLATFORM=offscreen \\
      ../../../dist/build/squashfs-root/usr/bin/python \\
      -m unittest test_wording_r1571 -v
"""
import ast
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, "..", "acadagent"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _read(name):
    with open(os.path.join(PKG, name), encoding="utf-8") as fh:
        return fh.read()


def ui_files():
    return sorted(f for f in os.listdir(PKG) if f.endswith(".py"))


# --------------------------------------------------------------- scanner
#: Calls whose text arguments are user text: name -> how many leading
#: positional arguments are text. Keyword arguments `text`, `tip`, `title`,
#: `body` are read too.
TEXT_CALLS = {
    "setToolTip": 1, "setText": 1, "setPlaceholderText": 1,
    "setStatusTip": 1, "addAction": 1, "setWindowTitle": 1,
    "QLabel": 1, "QPushButton": 1, "QToolButton": 1, "QAction": 1,
    "button": 1, "show_notice": 2, "Notice": 2, "_notify": 2,
    "_flash_hint": 1, "say": 1, "QCheckBox": 1, "QRadioButton": 1,
}
TEXT_KEYWORDS = ("text", "tip", "title", "body")
#: Card and notice texts of panel.py (W12-W16).
CARD_CALLS = {"show_notice": 2, "Notice": 2, "ToolCard": 2, "set_status": 1,
              "set_notes": 2, "set_note": 1, "_flash_hint": 1, "setText": 1,
              "append": 1, "set_action": 1, "setToolTip": 1}
CARD_ATTRS = ("NOT_CONFIRMED_LINE", "NOT_CONFIRMED_NOTE", "SLIDE_PROGRESS_LINE",
              "SLIDE_PROGRESS_NOTE", "ROLLBACK_LINE", "MAKE_IT_TITLE",
              "MAKE_IT_BODY")
#: `.append` receivers that are card lines, not plain lists.
CARD_APPEND = ("lines", "card", "target", "c")


def _name(func):
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def strings(node):
    """The string constants of an argument expression: through %, +,
    f-strings, conditionals and tuples, but never into a nested call (a
    QKeySequence("Ctrl+K") or key_text("Ctrl+0") argument is a key, not
    text)."""
    out = []
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        out.append(node.value)
    elif isinstance(node, ast.Call):
        pass
    else:
        for ch in ast.iter_child_nodes(node):
            out += strings(ch)
    return out


def _walk(tree):
    """(node, enclosing names) for every node."""
    stack = [(tree, ())]
    while stack:
        node, where = stack.pop()
        yield node, where
        for ch in ast.iter_child_nodes(node):
            w = where
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                w = where + (ch.name,)
            stack.append((ch, w))


def call_texts(src, calls=TEXT_CALLS, keywords=TEXT_KEYWORDS, receivers=None):
    """[(line, enclosing, call name, text)] of every text argument."""
    out = []
    for node, where in _walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        name = _name(node.func)
        if name not in calls:
            continue
        if name == "append" and receivers is not None:
            recv = node.func.value if isinstance(node.func, ast.Attribute) else None
            rname = _name(recv) if recv is not None else ""
            if rname not in receivers:
                continue
        args = list(node.args[:calls[name]])
        args += [k.value for k in node.keywords if k.arg in keywords]
        for a in args:
            for t in strings(a):
                out.append((node.lineno, ".".join(where), name, t))
    return out


def attr_texts(src, names):
    """[(line, enclosing, name, text)] of `NAME = <string>` assignments."""
    out = []
    for node, where in _walk(ast.parse(src)):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in names for t in node.targets):
            for t in strings(node.value):
                out.append((node.lineno, ".".join(where), node.targets[0].id, t))
    return out


def _pending(where, pending):
    return any(where == p or where.startswith(p + ".") for p in pending)


def find(src, pred, calls=TEXT_CALLS, pending=(), receivers=None):
    return sorted((ln, w, n, t) for ln, w, n, t in call_texts(
        src, calls, receivers=receivers)
        if pred(t) and not _pending(w, pending))


# --------------------------------------------------------------- the rules
def has_key_glyph(t):
    return "⌘" in t or "Ctrl+" in t


def has_three_dots(t):
    return "..." in t


def single_amp(t):
    return bool(re.search(r"(?<!&)&(?!&)", t))


def names_a_file(t):
    return "model.py" in t or "intent.json" in t


def says_report_view(t):
    return "Report view" in t


def all_caps(t):
    letters = re.sub(r"[^A-Za-z]", "", t)
    return len(letters) >= 2 and letters.isupper() and " " in t.strip() + " " \
        and t.strip() not in ACRONYMS


ACRONYMS = ("STEP", "STL", "3MF", "OBJ", "GLB", "CSV", "BOM", "USB", "OK")

#: Words that keep their capital inside a sentence-case label.
NAMES = ("Atech", "Claude", "Code", "FreeCAD", "MakerWorld", "STEP", "STL",
         "3MF", "Prompt2Product", "Bambu", "Lab", "Studio", "Codex", "Cursor")


def not_sentence_case(label):
    words = re.findall(r"[A-Za-z0-9][\w'-]*", label)
    if not words or not words[0][0].isupper():
        return True
    return any(w[0].isupper() and w not in NAMES for w in words[1:])


#: Labels "Make" / "Edit" may start (the leading-verb rule).
MAKE_OK = ("Make it", "Make assembly video")
EDIT_OK = ("Edit shapes", "Edit part")


def bad_leading_verb(label, menu_title=False):
    t = label.strip()
    first = t.split(" ", 1)[0] if t else ""
    if first == "Make":
        return not any(t == ok or t.startswith(ok + "…") or t.startswith(ok + " (")
                       for ok in MAKE_OK)
    if first == "Edit":
        return menu_title or not any(t.startswith(ok) for ok in EDIT_OK)
    return False


#: UI-3 (same wave) rewrites these regions; skipped until it is merged.
PENDING_UI3 = {
    "shell.py": ("Sidebar", "ViewBar", "HomeView", "_open_reference",
                 "_new_document", "_open_file", "_ask_view", "_open_terminal"),
    "panel.py": ("Welcome",),
}
#: shell.py functions whose start-card notices still say "The details are in
#: the Report view." and that no wave-2 work package owns (listed for the
#: next one; a new occurrence anywhere else fails).
REPORT_VIEW_LEFT = {
    "shell.py": ("_new_project", "start_from_prompt", "open_project_path",
                 "open_path", "import_files", "import_model", "show_examples",
                 "open_example", "_watch_example", "_activate_workbench"),
}

SABOTAGE = '''
from PySide6 import QtGui, QtWidgets
def build(b, sc):
    b.setToolTip("Save (Ctrl+S)")
    QtWidgets.QPushButton("Open the script...")
    sc.setKey(QtGui.QKeySequence("Ctrl+K"))
    b.setShortcut("Ctrl+L")
    b.setToolTip("Home (%s)" % key_text("Ctrl+0"))
    m.addAction("A & B")
    p.show_notice("Could not", "The agent left model.py unchanged.")
    p.show_notice("Could not", "The details are in the Report view.")
    lines.append("in progress: not at the intent.json targets yet")
    log.append("model.py is fine here: a plain list")
'''


class TestScannerSabotage(unittest.TestCase):

    def test_each_rule_catches_its_fixture(self):
        self.assertEqual([t for *_x, t in find(SABOTAGE, has_key_glyph)],
                         ["Save (Ctrl+S)"])
        self.assertEqual([t for *_x, t in find(SABOTAGE, has_three_dots)],
                         ["Open the script..."])
        self.assertEqual([t for *_x, t in find(SABOTAGE, single_amp)], ["A & B"])
        self.assertEqual([t for *_x, t in find(SABOTAGE, names_a_file, CARD_CALLS,
                                               receivers=CARD_APPEND)],
                         ["The agent left model.py unchanged.",
                          "in progress: not at the intent.json targets yet"])
        self.assertEqual([t for *_x, t in find(SABOTAGE, says_report_view)],
                         ["The details are in the Report view."])

    def test_key_sequences_are_not_text(self):
        src = 'sc = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+K"), mw)\n'
        self.assertEqual(find(src, has_key_glyph), [])

    def test_word_rules(self):
        self.assertTrue(single_amp("Credits & open-source licences"))
        self.assertFalse(single_amp("Credits && open-source licences"))
        self.assertTrue(not_sentence_case("Open Sample Crane"))
        self.assertFalse(not_sentence_case("Open the sample crane"))
        self.assertFalse(not_sentence_case("Credits and open-source licences"))
        self.assertTrue(all_caps("TRY ASKING"))
        self.assertFalse(all_caps("Try asking"))
        self.assertTrue(bad_leading_verb("Make the product…"))
        self.assertFalse(bad_leading_verb("Make it…"))
        self.assertFalse(bad_leading_verb("Make assembly video"))
        self.assertTrue(bad_leading_verb("Edit ▾", menu_title=True))
        self.assertFalse(bad_leading_verb("Edit part…"))


# ----------------------------------------------------------- source scans
class TestSourceScans(unittest.TestCase):

    def scan(self, files, pred, calls=TEXT_CALLS, pending=None, receivers=None):
        hits = []
        for f in files:
            pend = (pending or {}).get(f, ())
            hits += ["%s:%d %s %s(%r)" % (f, ln, w, n, t) for ln, w, n, t in
                     find(_read(f), pred, calls, pend, receivers)]
        return hits

    def test_s3_no_literal_shortcut_glyphs(self):
        self.assertEqual(self.scan(("shell.py", "panel.py", "navbar.py"),
                                   has_key_glyph, pending=PENDING_UI3), [])

    def test_s4_one_ellipsis_character(self):
        # export_tools.py is UI-5's in this wave (UI spec H.1 S4)
        files = [f for f in ui_files() if f != "export_tools.py"]
        calls = {k: TEXT_CALLS[k] for k in ("QPushButton", "QAction", "QLabel",
                                            "setText", "addAction", "button")}
        hits = self.scan(files, has_three_dots, calls, pending=PENDING_UI3)
        self.assertEqual(hits, [])

    def test_w12_w16_no_file_names_on_cards_or_notices(self):
        src = _read("panel.py")
        hits = ["panel.py:%d %s %s(%r)" % x for x in
                find(src, names_a_file, CARD_CALLS, receivers=CARD_APPEND)]
        hits += ["panel.py:%d %s %s=%r" % x for x in attr_texts(src, CARD_ATTRS)
                 if names_a_file(x[3])]
        self.assertEqual(hits, [])

    def test_w17_no_report_view_sentence(self):
        files = ("panel.py", "shell.py", "navbar.py", "design_import.py")
        pend = {f: PENDING_UI3.get(f, ()) + REPORT_VIEW_LEFT.get(f, ())
                for f in files}
        self.assertEqual(self.scan(files, says_report_view, pending=pend), [])

    def test_w17_what_is_left_is_listed(self):
        # The allow-list may only shrink: every function in it still holds
        # the sentence (else it is out of date and must be shortened).
        src = _read("shell.py")
        where = {w.split(".")[0] for _l, w, _n, _t in
                 find(src, says_report_view)}
        stale = [f for f in REPORT_VIEW_LEFT["shell.py"] if f not in where]
        self.assertEqual(stale, [], "remove from REPORT_VIEW_LEFT")
        print("\n  [R1571] W17 left for later work packages: %d shell "
              "functions" % len(REPORT_VIEW_LEFT["shell.py"]))

    def test_w21_the_old_name_is_gone(self):
        hits = []
        for f in ui_files():
            for ln, w, n, t in call_texts(_read(f)):
                if "Prompt To Product" in t:
                    hits.append("%s:%d %r" % (f, ln, t))
            for node, _w in _walk(ast.parse(_read(f))):
                if isinstance(node, ast.Tuple):
                    pass
        src = _read("print_plates.py")
        self.assertNotIn("then makes the plates", src.replace(
            "Prompt2Product then makes the plates", ""))
        self.assertEqual(hits, [])

    def test_w15_rollback_note_is_the_agent_s(self):
        # R1571 deviation: rollback_note() names model.py and intent.json on
        # purpose: it is the message that starts the agent's next level
        # (_send_level -> _send_claude), never a card or a notice.
        src = _read("panel.py")
        tree = ast.parse(src)
        fn = [n for n in tree.body if isinstance(n, ast.FunctionDef)
              and n.name == "rollback_note"]
        self.assertTrue(fn)
        self.assertIn("note=rollback_note(", src)

    def test_s15_panel_and_navbar_labels(self):
        files = ("panel.py", "navbar.py")
        self.assertEqual(self.scan(files, all_caps, pending=PENDING_UI3), [])


# ---------------------------------------------------------- commands.py
def menu_texts(src):
    """(MenuText constant strings, MenuText values that are not constants)."""
    consts, other = [], []
    for node, _w in _walk(ast.parse(src)):
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and k.value == "MenuText":
                    if isinstance(v, ast.Constant):
                        consts.append(v.value)
                    else:
                        other.append(ast.dump(v))
    return consts, other


class TestAtechMenu(unittest.TestCase):

    def test_w2_w5_menu_texts(self):
        consts, other = menu_texts(_read("commands.py"))
        self.assertEqual(sorted(consts), sorted([
            "Show chat", "Settings…", "Add view", "Open the sample crane",
            "Spin the view", "Fit the view", "Credits and open-source licences",
            "Open terminal"]))
        self.assertEqual(len(other), 1, "Ask: shell.ASK_TEXT through _ask_text()")
        for t in consts:
            self.assertFalse(single_amp(t), t)
            self.assertFalse(not_sentence_case(t), t)
            self.assertFalse(bad_leading_verb(t), t)

    def test_sabotage_the_old_menu_fails(self):
        old = ('d = {"MenuText": "Send Viewport to Agent"}\n'
               'e = {"MenuText": "Credits & Open-Source Licences"}\n')
        consts, _o = menu_texts(old)
        self.assertTrue(any(not_sentence_case(t) for t in consts))
        self.assertTrue(any(single_amp(t) for t in consts))


# ------------------------------------------------------ offscreen checks
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except ImportError:                                    # pragma: no cover
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestMenus(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._home = tempfile.mkdtemp(prefix="atech-r1571-")
        os.environ["HOME"] = cls._home
        import _shell_fakes as F
        cls.F = F
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.mw = F.build_main_window()
        F.install_fakes(cls.mw)
        F.install_panel_stubs()
        from acadagent import shell
        cls.shell = shell

    def gear(self):
        return [a.text() for a in self.shell.settings_menu().actions()
                if not a.isSeparator()]

    def test_s1_gear_labels(self):
        texts = self.gear()
        self.assertEqual(texts[:4], ["Settings…", "Appearance and navigation…",
                                     "Keyboard shortcuts", "Getting started…"])
        self.assertIn("Credits and open-source licences", texts)
        for t in texts:
            self.assertFalse(single_amp(t), t)
            self.assertFalse(bad_leading_verb(t, menu_title=True), t)

    def test_h6_menu_settings_actions_follow_getting_started(self):
        from acadagent import ui_slots
        got = []
        ui_slots.register_action("menu.settings", "t1571",
                                 "Set up Prompt2Product…", got.append)
        self.addCleanup(ui_slots.unregister, "menu.settings", "t1571")
        menu = self.shell.settings_menu()
        acts = [a for a in menu.actions() if not a.isSeparator()]
        texts = [a.text() for a in acts]
        i = texts.index("Getting started…")
        self.assertEqual(texts[i + 1], "Set up Prompt2Product…")
        acts[i + 1].trigger()
        self.assertEqual(got, [self.shell._mw_or_none()])

    def test_appearance_opens_settings_on_its_page(self):
        calls = []
        with mock.patch.object(self.shell, "_open_settings",
                               lambda page=None: calls.append(page)):
            menu = self.shell.settings_menu()
            [a for a in menu.actions()
             if a.text() == "Appearance and navigation…"][0].trigger()
            [a for a in menu.actions() if a.text() == "Settings…"][0].trigger()
        self.assertEqual(calls, ["SettingsPageAppearance", None])

    def test_open_settings_passes_the_page(self):
        from acadagent import settings
        seen = []
        with mock.patch.object(settings, "open_dialog",
                               lambda *a, **k: seen.append(k.get("page"))):
            self.shell._open_settings(page="SettingsPageEngine")
            self.shell._open_settings(False)        # clicked(checked)
        self.assertEqual(seen, ["SettingsPageEngine", None])

    def test_s2_reveal_label_by_platform(self):
        from acadagent import navbar
        for plat, want in (("darwin", "Show in Finder"), ("linux", "Show in Files"),
                           ("win32", "Show in Explorer")):
            with mock.patch.object(sys, "platform", plat):
                self.assertEqual(navbar.reveal_label(), want)
                acts = dict((k, t) for k, t, _on in navbar.project_actions(True, True))
                self.assertEqual(acts["reveal"], want)
                card = self.shell.ProjectCard({"path": "/p/Rover.FCStd",
                                               "name": "Rover", "mtime": 0})
                texts = [a.text() for a in card.menu().actions()
                         if not a.isSeparator()]
                card.deleteLater()
                self.assertIn(want, texts)
                if plat != "darwin":
                    self.assertNotIn("Show in Finder", texts)

    def test_w7_s15_shortcut_sheet(self):
        texts = {sid: t for sid, _k, t, _s in self.shell.SHORTCUTS}
        self.assertEqual((texts["tab_cad"], texts["tab_modules"]), ("Chat", "Modules"))
        lay = QtWidgets.QVBoxLayout()
        lbl = self.shell._sheet_section(lay, "Navigation style")
        self.assertEqual(lbl.text(), "Navigation style")
        self.assertEqual(lbl.property("textRole"), "section")
        self.assertFalse(all_caps(lbl.text()))

    def test_leading_verb_over_every_entry_point(self):
        from acadagent import command_palette
        labels = [(t, True) for t in self.gear()]
        labels += [(e.label, False) for e in command_palette.entries()]
        labels += [(t, False) for t in menu_texts(_read("commands.py"))[0]]
        for name in ("TOOL_MENUS",):                 # UI-3's menus, when there
            for title, *_rest in getattr(self.shell, name, ()) or ():
                labels.append((str(title), True))
        bad = [t for t, title in labels if bad_leading_verb(t, title)]
        self.assertEqual(bad, [])
        # sabotage: the same check finds a wrong "Make" entry
        self.assertEqual([t for t in ("Make the product…", "Make it")
                          if bad_leading_verb(t)], ["Make the product…"])


class TestEngineWords(unittest.TestCase):

    def test_w3_engine_says_settings(self):
        src = _read("engine.py")
        self.assertNotIn("Agent Settings", src)
        self.assertIn("in Settings", src)


if __name__ == "__main__":
    unittest.main()
