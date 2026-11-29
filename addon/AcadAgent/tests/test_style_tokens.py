"""style.py's token tables must equal brand/tokens.py, the brand's source.

The addon ships alone inside the AppImage and cannot import brand/, so it
carries a copy. This test is what keeps the copy honest. Read with ast so it
runs without PySide6 or FreeCAD.
"""
import ast
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STYLE = os.path.join(HERE, "..", "acadagent", "style.py")


def _dicts(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = ast.literal_eval(node.value)
    return out


class TokensMatchBrand(unittest.TestCase):
    def test_modes(self):
        sys.path.insert(0, os.path.join(REPO, "brand"))
        import tokens
        mine = _dicts(STYLE)
        for mode, brand in (("light", tokens.LIGHT), ("dark", tokens.DARK)):
            ours = mine[mode.upper()]
            want = dict(brand)
            want.update(tokens.STATUS[mode])
            for key, value in want.items():
                self.assertEqual(ours.get(key), value,
                                 "%s.%s drifted from brand/tokens.py" % (mode, key))


#: R1550: the scale dicts style.py copies from brand/tokens.py.
SCALES = ("DERIVED", "TYPE", "WEIGHT", "RADIUS", "PILL", "CONTROL_H", "SPACE",
          "FOCUS")


def _literals(text):
    """Every top-level NAME = <literal> of a module's text (dicts, tuples)."""
    tree = ast.parse(text)
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            try:
                val = ast.literal_eval(node.value)
            except ValueError:
                continue
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = val
    return out


def scale_drift(style_text, brand):
    """[(name, why)] for every scale that differs from brand/tokens.py."""
    mine = _literals(style_text)
    bad = []
    for name in SCALES:
        want = getattr(brand, name, None)
        if want is None:
            bad.append((name, "missing in brand/tokens.py"))
        elif name not in mine:
            bad.append((name, "missing in style.py"))
        elif mine[name] != want:
            bad.append((name, "style.py %r != brand %r" % (mine[name], want)))
    return bad


class ScalesMatchBrand(unittest.TestCase):
    """R1550 (UI spec A.1): DERIVED (with text_2) and the scales."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(REPO, "brand"))
        import tokens
        cls.brand = tokens
        with open(STYLE, encoding="utf-8") as fh:
            cls.text = fh.read()

    def test_scales_equal_brand(self):
        self.assertEqual(scale_drift(self.text, self.brand), [])

    def test_sabotage_type_body_14_is_seen(self):
        bad = self.text.replace('"body": 13', '"body": 14', 1)
        self.assertNotEqual(bad, self.text, "anchor gone")
        self.assertEqual([n for n, _ in scale_drift(bad, self.brand)], ["TYPE"])

    def test_sabotage_text_2_is_seen(self):
        bad = self.text.replace('"text_2": "#5f6672"', '"text_2": "#9ca3af"', 1)
        self.assertNotEqual(bad, self.text, "anchor gone")
        self.assertEqual([n for n, _ in scale_drift(bad, self.brand)], ["DERIVED"])

    def test_palette_and_colour_table_unchanged(self):
        """The new dicts stay out of palette() / all_colours(), so the
        generated sheets and the verifier's whitelist do not move."""
        for m in ("light", "dark"):
            self.assertNotIn("text_2", self.brand.palette(m))
        self.assertNotIn("#5f6672", self.brand.all_colours())


if __name__ == "__main__":
    unittest.main()
