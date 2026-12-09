# R1730 proof (c): "Desk buddy" - written only with hw.*, cad.* and plan.json.
# The board stands upright behind the face, its long side across: the
# screen (two ports) plugged in at its top edge, the speaker (two ports) at
# its bottom edge, both looking at the user; USB-C in the right side. No
# port number is typed here.
import atech_cad as cad
import atech_hw as hw
from FreeCAD import Vector as V

WALL = 2.0
MID_Z = 57.0                  # the board's middle (height): the speaker clears the floor
AIR = cad.fit("air_speaker")  # air in front of the speaker
COLOURS = {"Back": "graphite", "Front": "matte_white", "Screw": "chrome"}

board = hw.board(doc, lie="landscape", at=(0, 0, MID_Z))      # faces -Y, USB-C to +X
mods = hw.seat_all(doc)
hw_box = cad.bound_of(board, *mods.values())
spk = cad.bound_of(mods["voice"])
scr = cad.bound_of(mods["display"])

# the outline: the hardware plus the screws' corners round the board
X1 = cad.bound_of(board).XMax + 9.0          # the screws clear of the cradle's rim
Z0, Z1 = 0.0, scr.ZMax + cad.fit("stop") + 0.6        # the top wall holds the screen's stop
Y_FRONT = spk.YMin - AIR - WALL                        # the front wall's outside
cradle = hw.board_cradle(doc)["tray"]
Y_BACK = cradle.BoundBox.YMax                          # the back plate's inside
Y_SEAM = cradle.BoundBox.YMin                          # back and front meet at the
                                                       # cradle's face, under the modules

# ---- back: a tray behind the board, the board's cradle in it
back = cad.rounded_box(2 * X1, Y_BACK + WALL - Y_SEAM, Z1 + WALL - Z0, 8.0,
                       at=(-X1, Y_SEAM, Z0), edges="y")
back = cad.shell(back, WALL, cad.faces_at(back, "-Y"))
back = cad.fuse_one(back, cradle)
back = hw.clear(doc, back, "back")

# ---- front: a shell over the face, open at the back
front = cad.rounded_box(2 * X1, Y_SEAM - Y_FRONT, Z1 + WALL - Z0, 8.0, at=(-X1, Y_FRONT, Z0),
                        edges="y")
front = cad.fillet_safe(front, 3.0, cad.faces_at(front, "-Y")[0].Edges)
front = cad.shell(front, WALL, cad.faces_at(front, "+Y"))
front = cad.fuse_one(front, hw.stop_wall(doc, "display", part="front")["wall"])
front = cad.opening_for(front, mods["display"], axis="-Y")
c = V((spk.XMin + spk.XMax) / 2, Y_FRONT, (spk.ZMin + spk.ZMax) / 2)    # on the outside
front = cad.speaker_grille(front, c, (0, -1, 0), min(spk.XLength, spk.ZLength) - 6.0)
front = hw.usbc_opening(doc, front)["wall"]
front = hw.clear(doc, front, "front")

# ---- four M2 screws in through the back into bosses in the front
screws = []
for x, z in ((-X1 + 4.5, Z0 + 7.0), (X1 - 4.5, Z0 + 7.0), (-X1 + 4.5, Z1 - 5.0),
             (X1 - 4.5, Z1 - 5.0)):
    at = (x, Y_BACK + WALL, z)
    back, front = cad.screw_through(back, front, at, size="M2", ribs=0)
    screws.append(cad.screw("csk_phillips", "M2", 8, at=at, axis="-Y"))

out = {"Back": back, "Front": front}
out.update({"Screw_%d" % (i + 1): s for i, s in enumerate(screws)})
for name, shape in out.items():
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    o.ViewObject.ShapeColor = cad.color(COLOURS[name.split("_")[0]])
