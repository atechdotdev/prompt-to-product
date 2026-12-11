"""R1554: every text role is readable on every surface it may sit on
(UI spec A.3, J.2). Pure Python (WCAG 2.x contrast), runs with any python3.

    python3 addon/AcadAgent/tests/test_contrast_roles_r1554.py
"""
import copy
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_style_lint_r1552 as lint  # noqa: E402  (style.py facts without Qt)

AA = 4.5


def _lum(h):
    h = h.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]

    def f(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def tables(facts):
    light = dict(facts["LIGHT"])
    light.update(facts["DERIVED"]["light"])
    dark = dict(facts["DARK"])
    dark.update(facts["DERIVED"]["dark"])
    return {"light": light, "dark": dark}


def failures(facts):
    """[(mode, role, token, surface, ratio)] under 4.5:1."""
    out = []
    for m, t in tables(facts).items():
        for role, (tok, surfaces) in facts["TEXT_ROLES"].items():
            for s in surfaces:
                r = ratio(t[tok], t[s])
                if r < AA:
                    out.append((m, role, tok, s, round(r, 2)))
    return out


class ContrastRoles(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.facts = lint.style_facts()

    def test_every_role_on_every_allowed_surface(self):
        bad = failures(self.facts)
        worst = min(
            (ratio(t[tok], t[s]), m, role, s)
            for m, t in tables(self.facts).items()
            for role, (tok, surfaces) in self.facts["TEXT_ROLES"].items()
            for s in surfaces)
        print("\n  [R1554] lowest role contrast: %.2f (%s %s on %s)" % worst)
        self.assertEqual(bad, [])

    def test_secondary_is_text_2(self):
        roles = self.facts["TEXT_ROLES"]
        self.assertEqual(roles["secondary"][0], "text_2")
        for surf in ("base", "panel", "hover", "composer", "track"):
            self.assertIn(surf, roles["secondary"][1])

    def test_sabotage_text_2_as_dim_fails(self):
        f = copy.deepcopy(self.facts)
        f["DERIVED"]["light"]["text_2"] = "#9ca3af"     # light dim
        bad = failures(f)
        self.assertTrue([b for b in bad if b[1] == "secondary" and b[0] == "light"])

    def test_sabotage_accent_on_hover_fails(self):
        """accent as text is only for panel and card: on hover it is 4.48."""
        f = copy.deepcopy(self.facts)
        tok, surfaces = f["TEXT_ROLES"]["accent"]
        f["TEXT_ROLES"]["accent"] = (tok, surfaces + ("hover",))
        self.assertIn(("light", "accent", "accent", "hover", 4.48), failures(f))

    def test_no_dim_or_muted_text_in_the_migrated_sheets(self):
        """J.2 cross-check with L5: the components and the sheets UI-2
        migrated carry no readable text in {dim} (disabled and placeholder
        rules may), and the components no text in {muted} either."""
        sheets = {"COMPONENTS_QSS": (self.facts["COMPONENTS_QSS"], ("dim", "muted"))}
        pkg = lint.PKG
        for fname, names in (("panel.py", ("PANEL_QSS",)),
                             ("shell.py", ("TOPBAR_QSS", "HINT_QSS", "SHEET_QSS"))):
            import ast
            with open(os.path.join(pkg, fname), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in tree.body:
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                    for t in node.targets:
                        if isinstance(t, ast.Name) and t.id in names:
                            sheets[t.id] = (node.value.value, ("dim",))
        self.assertEqual(len(sheets), 5)
        bad = []
        for name, (text, toks) in sheets.items():
            for sel, body, _ in lint._rules(text):
                if ":disabled" in sel or "placeholder" in sel.lower():
                    continue
                for tok in toks:
                    if re.search(r"(?<![-\w])color\s*:\s*\{%s\}" % tok, body):
                        bad.append((name, sel, tok))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
