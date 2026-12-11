"""R1552: the design-system lint (UI spec J.1, INT-C9). Pure Python.

It reads every addon UI module as text and with `ast` (string constants
with their line numbers) and counts what the design system says should
not be there:

  L1  colour literals (#abc, #aabbcc, #aabbccdd, rgb(, rgba(, QColor(<n>)
  L2  off-scale px values in QSS-like strings (font-size, border-radius,
      min/max-height) and 999px radii, which Qt draws square
  L3  an #ObjectName that opens a rule in two different *_QSS templates
  L4  bare QPushButton / QToolButton rules that set more than min-width
  L5  color: {dim} on readable text (not :disabled, not a placeholder)
  L6  a variant name that style.VARIANTS does not know

Scope: acadagent/*.py and its sub-packages, except style.py (it holds the
scale itself and has its own checks below) and agent_kit/** (model-script
code: model colours, the FEA scale, the style palettes; not UI).

A line that carries "# design-ok: <reason>" is skipped (data that is a
colour by nature, such as drawing-sheet ink).

Ratchet: BASELINE holds the per-file counts measured at the branch point
of UI-2 (af4d5f0, agent_kit/ left out). A count may only go down; when it
does, the test prints the line to lower BASELINE to, so the work package
that migrates a module lowers it in the same commit. A file that is not in
BASELINE has baseline 0: new code starts clean.

Run:  python3 addon/AcadAgent/tests/test_style_lint_r1552.py
      python3 addon/AcadAgent/tests/test_style_lint_r1552.py --measure [ADDON_PKG_DIR]
"""
import ast
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, "..", "acadagent"))
STYLE = os.path.join(PKG, "style.py")

ESCAPE = "design-ok:"


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()
CHECKS = ("L1", "L2", "L3", "L4", "L5", "L6")


# ------------------------------------------------------------ style facts
def style_facts(path=STYLE):
    """The scale, the variants and COMPONENTS_QSS, read from style.py
    WITHOUT importing it (it imports PySide6): the literal assignments and
    the scale_keys() function are compiled on their own and run."""
    src = _read(path)
    tree = ast.parse(src)
    want = {"TYPE", "WEIGHT", "RADIUS", "PILL", "CONTROL_H", "SPACE", "FOCUS",
            "BUTTON_PAD", "VARIANTS", "SIZES", "COMPONENTS_QSS", "LIGHT",
            "DARK", "DERIVED", "TEXT_ROLES", "ARROW_ICON"}
    keep = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in want for t in node.targets):
            keep.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name == "scale_keys":
            keep.append(node)
    ns = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), ns)
    ns["SCALE_KEYS"] = ns["scale_keys"]() if "scale_keys" in ns else {}
    return ns


# ------------------------------------------------------------- the scanner
def scan_files(pkg=PKG):
    out = []
    for dp, dns, fns in os.walk(pkg):
        dns[:] = sorted(d for d in dns
                        if d not in ("agent_kit", "__pycache__", "fonts")
                        and not d.startswith("."))
        for fn in sorted(fns):
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, pkg).replace(os.sep, "/")
            if rel == "style.py":
                continue
            out.append(rel)
    return out


def _strings(tree):
    """(lineno, text, name) for every str constant; name is the module-level
    variable it is assigned to, if any."""
    named = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    named[id(node.value)] = t.id
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value, named.get(id(node))


def _qss_like(text, name):
    if name and name.endswith("_QSS"):
        return True
    if "{" in text and ":" in text and ";" in text:
        return True
    return bool(re.search(r"(font-size|border-radius|min-height|max-height)\s*:", text))


def _lines(lineno, text):
    for i, ln in enumerate(text.split("\n")):
        yield lineno + i, ln


def _rules(text):
    """(selector, body, offset_line) for each rule of a QSS-like string.
    Templates for str.format() double their braces; plain sheets do not."""
    if "{{" in text:
        s = text.replace("{{", "\x01").replace("}}", "\x02")
        opn, cls = "\x01", "\x02"
    else:
        s, opn, cls = text, "{", "}"
    s = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), s, flags=re.S)
    pos = 0
    pat = re.compile(r"([^%s%s]*)%s([^%s]*)%s" % (
        re.escape(opn), re.escape(cls), re.escape(opn), re.escape(cls), re.escape(cls)))
    for m in pat.finditer(s):
        sel = m.group(1)
        line = s.count("\n", 0, m.start(1) + len(sel) - len(sel.lstrip()))
        yield sel.strip(), m.group(2), line
        pos = m.end()


class Scanner:
    def __init__(self, pkg=PKG, facts=None):
        self.pkg = pkg
        self.facts = facts or style_facts()
        f = self.facts
        self.type_ok = set(f["TYPE"].values())
        self.radius_ok = set(f["RADIUS"].values()) | set(f["PILL"].values()) | {0}
        h = set(f["CONTROL_H"].values())
        self.height_ok = h | {v - 2 for v in h} | {v - 4 for v in h} | {0, 1}
        self.variants = set(f["VARIANTS"])

    # -- per check
    def l1(self, rel, src, tree, lines):
        out = []
        hexre = re.compile(r"(?<![\w&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
        for lineno, text, _name in _strings(tree):
            for ln, piece in _lines(lineno, text):
                if hexre.search(piece) or re.search(r"\brgba?\(", piece):
                    out.append((rel, ln, piece.strip()[:80]))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                nm = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if nm == "QColor" and node.args and isinstance(node.args[0], ast.Constant) \
                        and isinstance(node.args[0].value, (int, float)):
                    out.append((rel, node.lineno, "QColor(%r, ...)" % node.args[0].value))
        return out

    def l2(self, rel, src, tree, lines):
        out = []
        for lineno, text, name in _strings(tree):
            if not _qss_like(text, name):
                continue
            for ln, piece in _lines(lineno, text):
                for m in re.finditer(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", piece):
                    if float(m.group(1)) not in self.type_ok:
                        out.append((rel, ln, m.group(0)))
                for m in re.finditer(r"border(?:-[a-z]+)*-radius\s*:\s*(\d+(?:\.\d+)?)px", piece):
                    v = float(m.group(1))
                    if v == 999 or v not in self.radius_ok:
                        out.append((rel, ln, m.group(0)))
                for m in re.finditer(r"(?<![-\w])(?:min|max)-height\s*:\s*(\d+(?:\.\d+)?)px", piece):
                    if float(m.group(1)) not in self.height_ok:
                        out.append((rel, ln, m.group(0)))
                if "999px" in piece and not re.search(r"border(?:-[a-z]+)*-radius", piece):
                    out.append((rel, ln, "999px"))
        return out

    def templates(self, rel, tree):
        """{template name: set of #ids that open a rule}."""
        out = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id.endswith("_QSS"):
                        ids = set()
                        for sel, _b, _l in _rules(node.value.value):
                            ids.update(re.findall(r"#([A-Za-z_]\w*)", sel))
                        out[(rel, t.id, node.lineno)] = ids
        return out

    def l4(self, rel, src, tree, lines):
        out = []
        for lineno, text, name in _strings(tree):
            if not _qss_like(text, name) or name == "STATUS_BTN_QSS":
                continue
            for sel, body, off in _rules(text):
                items = [s.strip() for s in sel.split(",")]
                if not any(s in ("QPushButton", "QToolButton") for s in items):
                    continue
                props = [p.split(":")[0].strip() for p in body.split(";") if ":" in p]
                if any(p != "min-width" for p in props):
                    out.append((rel, lineno + off, sel[:80]))
        return out

    def l5(self, rel, src, tree, lines):
        out = []
        for lineno, text, name in _strings(tree):
            if not _qss_like(text, name):
                continue
            for sel, body, off in _rules(text):
                if not re.search(r"(?<![-\w])color\s*:\s*\{dim\}", body):
                    continue
                if ":disabled" in sel or "placeholder" in sel.lower():
                    continue
                out.append((rel, lineno + off, sel[:80]))
        return out

    def l6(self, rel, src, tree, lines):
        out = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            nm = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            val = None
            if nm == "setProperty" and len(node.args) >= 2 \
                    and isinstance(node.args[0], ast.Constant) and node.args[0].value == "variant":
                val = node.args[1]
            elif nm in ("button", "set_variant"):
                for kw in node.keywords:
                    if kw.arg == "variant":
                        val = kw.value
                if val is None and len(node.args) >= 2:
                    val = node.args[1]
            if isinstance(val, ast.Constant) and isinstance(val.value, str) \
                    and val.value not in self.variants:
                out.append((rel, node.lineno, "variant=%r" % val.value))
        return out

    # -- driver
    def read(self, rel):
        p = os.path.join(self.pkg, rel)
        src = _read(p)
        return src, ast.parse(src), src.split("\n")

    @staticmethod
    def _escaped(lines, ln):
        return 0 < ln <= len(lines) and ESCAPE in lines[ln - 1]

    def findings(self, files=None, sources=None):
        """{check: [(file, line, text), ...]}. `sources` maps rel -> text
        (sabotage cases scan a changed copy without touching the file)."""
        files = list(files or scan_files(self.pkg))
        res = {c: [] for c in CHECKS}
        tmpl = {}
        parsed = {}
        for rel in files:
            if sources and rel in sources:
                src = sources[rel]
                parsed[rel] = (src, ast.parse(src), src.split("\n"))
            else:
                parsed[rel] = self.read(rel)
        for rel, (src, tree, lines) in parsed.items():
            for c, fn in (("L1", self.l1), ("L2", self.l2), ("L4", self.l4),
                          ("L5", self.l5), ("L6", self.l6)):
                for f in fn(rel, src, tree, lines):
                    if not self._escaped(lines, f[1]):
                        res[c].append(f)
            tmpl.update(self.templates(rel, tree))
        owners = {}
        for key, ids in tmpl.items():
            for i in ids:
                owners.setdefault(i, set()).add(key)
        for i, keys in sorted(owners.items()):
            if len(keys) > 1:
                for (rel, name, ln) in sorted(keys):
                    res["L3"].append((rel, ln, "#%s (in %s; also in %s)" % (
                        i, name, ", ".join(sorted("%s:%s" % (r, n) for r, n, _ in keys
                                                  if (r, n) != (rel, name))))))
        return res

    def counts(self, files=None, sources=None):
        res = self.findings(files, sources)
        out = {}
        for c, fs in res.items():
            per = {}
            for f in fs:
                per[f[0]] = per.get(f[0], 0) + 1
            out[c] = dict(sorted(per.items()))
        return out


# MEASURED at the branch point af4d5f0 (agent_kit/ and style.py left out;
# theme.py dropped because UI-2 deletes it), then lowered by UI-2 for the
# files it migrated. Lower a number when you migrate a module; never raise.
BASELINE = {
    'L1': {
        'account.py': 8,
        'measure.py': 1,
        'modules_page.py': 9,
        'navbar.py': 1,
        'panel.py': 5,
        'product.py': 6,
        'share.py': 13,
        'shell.py': 3,
        'wiring_view.py': 1,
    },
    'L2': {
        'account.py': 3,
        'measure.py': 2,
        'panel.py': 9,
        'product.py': 4,
        'share.py': 2,
        'shell.py': 14,
    },
    'L3': {
        'shell.py': 12,
    },
    'L4': {
    },
    'L5': {
    },
    'L6': {
    },
}


def compare(counts, baseline=None):
    """(over, lower): counts above the baseline, and baselines that can
    come down."""
    baseline = BASELINE if baseline is None else baseline
    over, lower = [], []
    for c in CHECKS:
        cur = counts.get(c, {})
        base = baseline.get(c, {})
        for f, n in sorted(cur.items()):
            b = base.get(f, 0)
            if n > b:
                over.append("%s %s: %d > baseline %d" % (c, f, n, b))
            elif n < b:
                lower.append("lower BASELINE[%r][%r] to %d" % (c, f, n))
        for f, b in sorted(base.items()):
            if f not in cur and b:
                lower.append("lower BASELINE[%r][%r] to 0" % (c, f))
    return over, lower


class LintRatchet(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.sc = Scanner()

    def test_no_count_above_the_baseline(self):
        counts = self.sc.counts()
        over, lower = compare(counts)
        if lower:
            print("\n  [R1552] counts went down:\n    " + "\n    ".join(lower))
        if over:
            res = self.sc.findings()
            detail = []
            for line in over:
                c, f = line.split()[0], line.split()[1].rstrip(":")
                detail += ["      %s:%d %s" % x for x in res[c] if x[0] == f][:8]
            self.fail("design lint went UP (use tokens and the scale, or mark "
                      "data with '# design-ok: <reason>'):\n  "
                      + "\n  ".join(over) + "\n" + "\n".join(detail))

    def test_scope_leaves_out_style_and_agent_kit(self):
        files = scan_files()
        self.assertIn("panel.py", files)
        self.assertIn("shell.py", files)
        self.assertNotIn("style.py", files)
        self.assertFalse([f for f in files if f.startswith("agent_kit/")])
        self.assertFalse(os.path.exists(os.path.join(PKG, "theme.py")),
                         "theme.py is deleted (R1550)")

    # R1575 (lead): the files wave 1 added are in the scan, at count 0
    NEW_FILES = ("distro.py", "doctor.py", "drawing.py", "ext_terminal.py",
                 "integrate.py", "proc_util.py", "setup_check.py", "ui_screen.py",
                 "ui_slots.py", "updates.py")

    def new_file_problems(self, files, counts):
        out = ["%s not scanned" % f for f in self.NEW_FILES if f not in files]
        out += ["%s %s=%d" % (f, c, n) for c in counts for f, n in counts[c].items()
                if f in self.NEW_FILES and n]
        return out

    def test_new_wave1_files_are_scanned_at_zero(self):
        files = set(scan_files())
        self.assertEqual(self.new_file_problems(files, Scanner().counts()), [])

    def test_sabotage_a_scope_without_drawing_is_caught(self):
        files = set(scan_files()) - {"drawing.py"}
        self.assertEqual(self.new_file_problems(files, {"L1": {"ui_slots.py": 1}}),
                         ["drawing.py not scanned", "ui_slots.py L1=1"])

    def test_baseline_files_exist(self):
        files = set(scan_files())
        for c, per in BASELINE.items():
            for f in per:
                self.assertIn(f, files, "BASELINE[%r] names a file that is gone: %s" % (c, f))


class LintSabotage(unittest.TestCase):
    """Every check must be able to fail: inject the fault into a COPY of
    panel.py's text and require a finding the clean text does not have."""

    @classmethod
    def setUpClass(cls):
        cls.sc = Scanner()
        cls.src = _read(os.path.join(PKG, "panel.py"))
        cls.clean = cls.sc.counts(["panel.py"])

    def inject(self, check, extra, into_panel_qss=True):
        if into_panel_qss:
            anchor = 'PANEL_QSS = """\n'
            self.assertIn(anchor, self.src)
            src = self.src.replace(anchor, anchor + extra + "\n", 1)
        else:
            src = self.src + "\n" + extra + "\n"
        got = self.sc.counts(["panel.py"], {"panel.py": src})
        before = self.clean[check].get("panel.py", 0)
        after = got[check].get("panel.py", 0)
        self.assertGreater(after, before, "%s did not see: %s" % (check, extra))
        return after - before

    def test_l1_hex(self):
        self.inject("L1", "#Foo {{ color: #123456; }}")

    def test_l1_rgb_and_qcolor(self):
        self.inject("L1", "#Foo {{ background: rgba(0, 0, 0, 40); }}")
        self.inject("L1", "_C = QtGui.QColor(0, 0, 0)", into_panel_qss=False)

    def test_l1_escape(self):
        src = self.src + '\nINK = "#123456"  # design-ok: drawing sheet ink\n'
        got = self.sc.counts(["panel.py"], {"panel.py": src})
        self.assertEqual(got["L1"].get("panel.py", 0), self.clean["L1"].get("panel.py", 0))

    def test_l2_off_scale(self):
        self.inject("L2", "#Foo {{ font-size: 14px; }}")
        self.inject("L2", "#Foo {{ border-radius: 999px; }}")
        self.inject("L2", "#Foo {{ min-height: 27px; }}")

    def test_l2_on_scale_and_placeholders_pass(self):
        src = self.src.replace('PANEL_QSS = """\n', 'PANEL_QSS = """\n'
                               "#Foo {{ font-size: 13px; border-radius: 16px; "
                               "min-height: 30px; font-size: {fs_body}px; }}\n", 1)
        got = self.sc.counts(["panel.py"], {"panel.py": src})
        self.assertEqual(got["L2"].get("panel.py", 0), self.clean["L2"].get("panel.py", 0))

    def test_l3_duplicate_selector(self):
        src = self.src + '\nOTHER_QSS = """\n#NoticeTitle {{ color: {text}; }}\n"""\n'
        got = self.sc.counts(["panel.py"], {"panel.py": src})
        self.assertGreater(got["L3"].get("panel.py", 0), self.clean["L3"].get("panel.py", 0))

    def test_l4_bare_button(self):
        self.inject("L4", "QPushButton {{ background: red; }}")

    def test_l4_reset_is_allowed(self):
        src = self.src.replace('PANEL_QSS = """\n', 'PANEL_QSS = """\n'
                               "QPushButton {{ min-width: 0px; }}\n", 1)
        got = self.sc.counts(["panel.py"], {"panel.py": src})
        self.assertEqual(got["L4"].get("panel.py", 0), self.clean["L4"].get("panel.py", 0))

    def test_l5_dim_text(self):
        self.inject("L5", "#Foo {{ color: {dim}; }}")

    def test_l5_disabled_is_allowed(self):
        src = self.src.replace('PANEL_QSS = """\n', 'PANEL_QSS = """\n'
                               "#Foo:disabled {{ color: {dim}; }}\n", 1)
        got = self.sc.counts(["panel.py"], {"panel.py": src})
        self.assertEqual(got["L5"].get("panel.py", 0), self.clean["L5"].get("panel.py", 0))

    def test_l6_unknown_variant(self):
        self.inject("L6", 'b = style.button("Go", variant="primery")', into_panel_qss=False)
        self.inject("L6", 'b.setProperty("variant", "primery")', into_panel_qss=False)

    def test_ratchet_compare_can_fail(self):
        over, _lower = compare({"L1": {"panel.py": 5}}, {"L1": {"panel.py": 4}})
        self.assertTrue(over)
        over, lower = compare({"L1": {"panel.py": 3}}, {"L1": {"panel.py": 4}})
        self.assertFalse(over)
        self.assertTrue(lower)
        over, _lower = compare({"L1": {"new_file.py": 1}}, {})
        self.assertTrue(over, "a new file starts at baseline 0")


class StyleOwnChecks(unittest.TestCase):
    """style.py is out of the scan; its components sheet is checked here."""

    @classmethod
    def setUpClass(cls):
        cls.f = style_facts()

    def test_components_placeholders_exist(self):
        f = self.f
        names = set(f["LIGHT"]) | set(f["DERIVED"]["light"]) | set(f["SCALE_KEYS"]) \
            | {"UI", "MONO", "arrow_icon"}
        dark = set(f["DARK"]) | set(f["DERIVED"]["dark"]) | set(f["SCALE_KEYS"]) \
            | {"UI", "MONO", "arrow_icon"}
        text = f["COMPONENTS_QSS"].replace("{{", "").replace("}}", "")
        used = set(re.findall(r"\{(\w+)\}", text))
        self.assertTrue(used)
        self.assertFalse(used - names, "unknown placeholders (light): %s" % (used - names))
        self.assertFalse(used - dark, "unknown placeholders (dark): %s" % (used - dark))

    def test_components_literal_px_are_the_allowed_ones(self):
        text = self.f["COMPONENTS_QSS"]
        lits = {int(m) for m in re.findall(r"(?<![\w{])(\d+)px", text)}
        self.assertLessEqual(lits, {0, 1, 2, 6, 10, 24}, lits)
        self.assertNotIn("999px", text)

    def test_variants_and_sizes_match_the_selectors(self):
        text = self.f["COMPONENTS_QSS"]
        sel_v = set(re.findall(r'\[variant="(\w+)"\]', text))
        sel_s = set(re.findall(r'\[controlSize="(\w+)"\]', text))
        self.assertEqual(sel_v, set(self.f["VARIANTS"]))
        self.assertEqual(sel_s | {"md"}, set(self.f["SIZES"]))
        self.assertNotIn('[size=', text, "size is a QWidget property (B.3)")
        self.assertNotIn('[icon=', text, "icon is a QWidget property (B.3)")

    def test_no_dim_text_in_components(self):
        text = self.f["COMPONENTS_QSS"]
        bad = [sel for sel, body, _ in _rules(text)
               if re.search(r"(?<![-\w])color\s*:\s*\{(dim|muted)\}", body)
               and ":disabled" not in sel]
        self.assertFalse(bad)

    def test_disabled_primary_rule_is_one_line(self):
        """test_ws_chat_round10 R203 removes it with a line filter."""
        lines = [ln for ln in self.f["COMPONENTS_QSS"].split("\n")
                 if '[variant="primary"]:disabled' in ln]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("{line_strong}", lines[0])
        self.assertIn("}}", lines[0])


def _measure(pkg):
    sc = Scanner(pkg=pkg)
    counts = sc.counts()
    print("BASELINE = {")
    for c in CHECKS:
        per = counts.get(c, {})
        print("    %r: {" % c)
        for f, n in per.items():
            print("        %r: %d," % (f, n))
        print("    },")
    print("}")
    tot = {c: sum(v.values()) for c, v in counts.items()}
    print("# totals: %s" % tot)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--measure":
        _measure(os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else PKG)
    else:
        unittest.main()
