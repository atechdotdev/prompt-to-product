# R1730 proof (b): "Lantern lamp" - written only with hw.*, cad.* and plan.json.
# A low base carries the board; a round column rises at its left end with
# the light at the top, shining forward out of a window; the switch is a
# button plugged into the board, pressed through the cover. No port number
# and no cable waypoint is typed here.
import Part
import atech_cad as cad
import atech_hw as hw
from FreeCAD import Vector as V

WALL = 2.0
FLOOR_T = 2.0                  # the base: a floor plate
H = FLOOR_T + 4.5              # PCB top: the board's recess floor on the plate
LIFT = 12.0                    # the cover's top plate over the PCB
COL_X, COL_R = -46.0, 22.0     # the column: its axis x (y on the light) and radius
GLOW_Z = H + 40.0              # the light's middle, at the column's top
R_BASE = 18.0                  # the base's corners seen from above
COLOURS = {"Base": "graphite", "Cover": "matte_white", "Screw": "chrome"}

board = hw.board(doc, lie="flat", at=(0, 0, H), usb="-Y")
mods = hw.seat_all(doc)
pcb = cad.bound_of(board)
r = hw.reach(doc, "glow")                      # where its ribbon leaves the board
COL_Y = r["plug"][1]                           # the column stands beside that port
X0, X1 = COL_X - COL_R - 4.0, pcb.XMax + 11.0  # the base's outline: screws beside the board
Y0, Y1 = pcb.YMin - 8.0, pcb.YMax + 8.0
TOP = H + LIFT + WALL                          # the cover's top
HEAD = GLOW_Z + 9.75 + cad.fit("stop") + 0.6   # the column's roof inside (in the cap)

# the inside the ribbon may use: the cover's hollow and the column's
inner = cad.fuse_one(
    cad.rounded_box(X1 - X0 - 2 * WALL, Y1 - Y0 - 2 * WALL, TOP - WALL - FLOOR_T, R_BASE - WALL,
                    at=(X0 + WALL, Y0 + WALL, FLOOR_T)),
    Part.makeCylinder(COL_R - WALL, HEAD - (TOP - WALL - 1.0), V(COL_X, COL_Y, TOP - WALL - 1.0)))
# facing forward, pins down: the ribbon rises straight up the column
glow, _r = hw.mount(doc, "glow", at=(COL_X, COL_Y, GLOW_Z), face="+Y", cable="-Z", keep_in=inner)

# ---- base: plate, the board's cradle, the light's pocket on two posts at
#      its far side (the ribbon rises from the board's side, 14 mm wide)
base = cad.rounded_box(X1 - X0, Y1 - Y0, FLOOR_T, R_BASE, at=(X0, Y0, 0))
hold = hw.pocket(doc, "glow", enters="+Z")
fb = hold["frame"].BoundBox
legs = [Part.makeBox(WALL + 1.0, WALL + 1.0, fb.ZMin - FLOOR_T + 1.0, V(fb.XMin, y, FLOOR_T - 0.5))
        for y in (fb.YMin, fb.YMax - WALL - 1.0)]
base = cad.fuse_one(base, hw.board_cradle(doc)["tray"], hold["frame"], *legs)
base = hw.clear(doc, base, "base")

# ---- cover: a shell over the base, the column rising out of it
shell = cad.rounded_box(X1 - X0, Y1 - Y0, TOP - FLOOR_T, R_BASE, at=(X0, Y0, FLOOR_T))
shell = cad.fillet_safe(shell, 5.0, cad.faces_at(shell, "+Z")[0].Edges)
column = Part.makeCylinder(COL_R, HEAD + 3 * WALL - TOP + 1.0, V(COL_X, COL_Y, TOP - 1.0))
column = cad.fillet_safe(column, 3.0, cad.faces_at(column, "+Z")[0].Edges)
cover = cad.fuse_one(shell, column)
cover = cad.cut(cover, [cad.rounded_box(X1 - X0 - 2 * WALL, Y1 - Y0 - 2 * WALL,
                                        TOP - WALL - FLOOR_T + 0.5, R_BASE - WALL,
                                        at=(X0 + WALL, Y0 + WALL, FLOOR_T - 0.5)),
                        Part.makeCylinder(COL_R - WALL, HEAD - TOP + 2.0,
                                          V(COL_X, COL_Y, TOP - 2.0))])
cover = cad.fuse_one(cover, hold["cap"])
cover = cad.opening_for(cover, glow, axis="+Y")
cover = cad.opening_for(cover, mods["switch"], axis="+Z")
cover = hw.usbc_opening(doc, cover)["wall"]
cover = hw.clear(doc, cover, "cover")

# ---- four M2 screws up through the base into bosses in the cover
screws = []
for x, y in ((X0 + 9.0, Y0 + 12.0), (X1 - 5.0, Y0 + 12.0), (X0 + 9.0, 10.0),
             (X1 - 5.0, Y1 - 12.0)):
    base, cover = cad.screw_through(base, cover, (x, y, 0), size="M2", ribs=0)
    screws.append(cad.screw("csk_phillips", "M2", 8, at=(x, y, 0), axis="+Z"))

out = {"Base": base, "Cover": cover}
out.update({"Screw_%d" % (i + 1): s for i, s in enumerate(screws)})
for name, shape in out.items():
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    o.ViewObject.ShapeColor = cad.color(COLOURS[name.split("_")[0]])
