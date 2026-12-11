"""zoom.py IN OUT x0 y0 x1 y1 [scale] - crop and enlarge (nearest)."""
import sys
from PIL import Image
a = sys.argv
img = Image.open(a[1]).crop(tuple(int(v) for v in a[3:7]))
k = int(a[7]) if len(a) > 7 else 4
img.resize((img.width * k, img.height * k), Image.NEAREST).save(a[2])
