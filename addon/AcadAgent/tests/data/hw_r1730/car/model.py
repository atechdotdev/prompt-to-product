# R1730 proof (a): "Scout car" - written only with hw.*, cad.* and plan.json.
# Two DC motors plugged into the board drive a wheel each, a domed skid
# under the tail; a distance sensor and two headlights sit in the nose on
# their ribbons. No port number and no cable waypoint is typed here: the
# plan fixes the ports, hw routes the ribbons and measures them.
import Part
import atech_cad as cad
import atech_hw as hw
from FreeCAD import Vector as V

R = 30.0                      # wheel radius: the board rides on the axle
WHEEL_W = 14.0
WHEEL = dict(spokes=5, tread="block", tread_n=26)
WALL = 2.0
PLATE = 2.0                   # chassis plate under everything
RISE = 12.0                   # the board's pedestal over the plate: room
                              # for the ribbons to turn under the nose
SKID_R = 4.0
EYE_Y, LAMP_Y, LAMP_X = 106.0, 86.0, 33.0   # the nose modules' middles
BODY_R = 10.0                 # the body's corners seen from above
COLOURS = {"Chassis": "graphite", "Body": "toy_yellow", "Tyre": "rubber",
           "Rim": "matte_white", "Screw": "chrome"}

# the wheel first: its tread sets the axle height, the axle the board's
AXLE = -cad.wheel(2 * R, WHEEL_W, axis="-X", **WHEEL)["tyre"].BoundBox.ZMin
H = AXLE - 10.14                               # PCB top: the shaft 10.14 above it
board = hw.board(doc, lie="flat", at=(0, 0, H), usb="-Y")
mods = hw.seat_all(doc)
pcb = cad.bound_of(board)
DECK = pcb.ZMin - RISE                         # top of the chassis plate
FLOOR = DECK - PLATE
NOSE_Z = H + 24.0                              # the nose modules' middles: the pins-down
                                               # exits stand clear over the plugs
TOP_IN = NOSE_Z + 9.75 + cad.fit("stop") + 0.6  # the roof's inner face (in the caps)
SIDE_IN = cad.motor_shaft(mods["motor_r"])["tip"].x - 8.8 + 0.3   # side walls' inside
X1 = SIDE_IN + WALL
Y0, Y1 = pcb.YMin - 6.0, EYE_Y + 4.77 + 0.9 + WALL + 1.2 + WALL  # tail .. nose (outer)

# the body's inner volume: the ribbons are routed inside it
inner = cad.rounded_box(2 * SIDE_IN, (Y1 - WALL) - (Y0 + WALL), TOP_IN - DECK,
                        BODY_R - WALL, at=(-SIDE_IN, Y0 + WALL, DECK))
# pins down: each ribbon comes up under its module
eye, _r = hw.mount(doc, "eye", at=(0, EYE_Y, NOSE_Z), face="+Y", cable="-Z", keep_in=inner)
lamp_l, _r = hw.mount(doc, "lamp_l", at=(-LAMP_X, LAMP_Y, NOSE_Z), face="+Y", cable="-Z",
                      keep_in=inner)
lamp_r, _r = hw.mount(doc, "lamp_r", at=(LAMP_X, LAMP_Y, NOSE_Z), face="+Y", cable="-Z",
                      keep_in=inner)

# ---- chassis: plate, the board's cradle on its pedestal, motor saddles,
#      the nose pockets on legs (the ribbons run between them), skid
chassis = cad.rounded_box(2 * SIDE_IN, Y1 - Y0 - 2 * WALL, PLATE, BODY_R - WALL,
                          at=(-SIDE_IN, Y0 + WALL, FLOOR))
cradle = hw.board_cradle(doc)["tray"]
cb = cradle.BoundBox
parts = [cradle, cad.rounded_box(cb.XLength, cb.YLength, cb.ZMin - DECK + 0.5, 4.0,
                                 at=(cb.XMin, cb.YMin, DECK - 0.5))]
for m in ("motor_l", "motor_r"):
    parts.append(hw.motor_saddle(doc, m, depth=H - 0.2 - DECK + 0.5)["saddle"])
caps = []
for mid in ("eye", "lamp_l", "lamp_r"):
    hold = hw.pocket(doc, mid, enters="+Z")
    parts.append(hold["frame"])
    caps.append(hold["cap"])
    fb = hold["frame"].BoundBox
    for x in (fb.XMin, fb.XMax - WALL):
        parts.append(Part.makeBox(WALL, fb.YLength, fb.ZMin - DECK + 1.0, V(x, fb.YMin, DECK - 0.5)))
skid_y = Y0 + 16.0
parts.append(Part.makeSphere(SKID_R, V(0, skid_y, SKID_R)).fuse(
    Part.makeCylinder(SKID_R, FLOOR + 0.5 - SKID_R, V(0, skid_y, SKID_R))))
chassis = cad.fuse_one(chassis, *parts)
chassis = hw.clear(doc, chassis, "chassis")

# ---- body: a shell over everything, open below, shaft slots open below
body = cad.rounded_box(2 * X1, Y1 - Y0, TOP_IN + WALL - DECK, BODY_R, at=(-X1, Y0, DECK))
body = cad.fillet_safe(body, 4.0, cad.faces_at(body, "+Z")[0].Edges)
body = cad.shell(body, WALL, cad.faces_at(body, "-Z"))
shaft = cad.motor_shaft(mods["motor_r"])
SLOT = 4.0
slots = [Part.makeBox(WALL + 2, SLOT, shaft["tip"].z - DECK + 0.5,
                      V(x, shaft["tip"].y - SLOT / 2, DECK - 0.5))
         for x in (-X1 - 1, SIDE_IN - 1)]
slots += [Part.makeCylinder(SLOT / 2, WALL + 2, V(x, shaft["tip"].y, shaft["tip"].z),
                            V(1, 0, 0)) for x in (-X1 - 1, SIDE_IN - 1)]
body = cad.cut(body, slots)
body = cad.fuse_one(body, *caps)
for m in (eye, lamp_l, lamp_r):
    body = cad.opening_for(body, m, axis="+Y")
body = hw.usbc_opening(doc, body)["wall"]
body = hw.clear(doc, body, "body")

# ---- four M2 screws up through the plate into bosses in the body
screws = []
for x, y in ((-X1 + 5.0, Y0 + 7.0), (X1 - 5.0, Y0 + 7.0),
             (-X1 + 5.0, Y1 - 7.0), (X1 - 5.0, Y1 - 7.0)):
    chassis, body = cad.screw_through(chassis, body, (x, y, FLOOR), size="M2", ribs=0)
    screws.append(cad.screw("csk_phillips", "M2", 10, at=(x, y, FLOOR), axis="+Z"))


def wheel_on(motor):
    s = cad.motor_shaft(motor)
    w = cad.wheel(2 * R, WHEEL_W, flat=s["flat"], axis=s["axis"],
                  at=s["tip"] + s["axis"] * 1.33, **WHEEL)
    cap = w["cap"].copy()
    cap.translate(s["axis"] * -0.6)
    return w["tyre"], cad.fuse_one(w["rim"], cap)


tyre_l, rim_l = wheel_on(mods["motor_l"])
tyre_r, rim_r = wheel_on(mods["motor_r"])

out = {"Chassis": chassis, "Body": body, "Tyre_L": tyre_l, "Rim_L": rim_l,
       "Tyre_R": tyre_r, "Rim_R": rim_r}
out.update({"Screw_%d" % (i + 1): s for i, s in enumerate(screws)})
for name, shape in out.items():
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    o.ViewObject.ShapeColor = cad.color(COLOURS[name.split("_")[0]])
