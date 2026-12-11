"""contrast.py IMG x0 y0 x1 y1 [label] ... - WCAG contrast of a text box.

Within the box: background = the most common colour, foreground = the
pixel farthest (in luminance) from it. Prints both and the ratio.
Run with any python that has Pillow (the AppImage's usr/bin/python has it).
"""
import sys
from collections import Counter
from PIL import Image


def lum(c):
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def measure(img, box):
    px = list(img.crop(box).convert("RGB").getdata())
    bg = Counter(px).most_common(1)[0][0]
    fg = max(px, key=lambda p: abs(lum(p) - lum(bg)))
    return bg, fg, ratio(bg, fg)


if __name__ == "__main__":
    img = Image.open(sys.argv[1])
    args = sys.argv[2:]
    while args:
        box = tuple(int(v) for v in args[:4])
        label = args[4] if len(args) > 4 and not args[4].lstrip("-").isdigit() else ""
        args = args[5:] if label else args[4:]
        bg, fg, r = measure(img, box)
        print("%-28s bg=#%02x%02x%02x fg=#%02x%02x%02x ratio=%.2f%s" % (
            label, *bg, *fg, r, "  FAIL<4.5" if r < 4.5 else ""))
