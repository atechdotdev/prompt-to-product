---
visibility: internal
id: vl53l5cx_distance
category: sensor
size: 1
status: available
revisions: [V1.x]
---

# Distance Sensor

A laser time-of-flight sensor that measures distance across a grid of zones, not
just a single point.

## Overview

Measures how far away things are by timing reflected laser light, up to about
4 m. Unlike a simple proximity sensor it can range up to 64 zones at once across
a 120° field of view, so it reports not only *that* something is in front but
*where*.

Reach for it for presence detection, gesture recognition, obstacle avoidance,
and touchless interfaces. The grid resolution is selectable — most projects want
the fastest single-zone mode, not the full 8×8.

## Specifications

| | |
|---|---|
| Sensor | VL53L5CX |
| Method | Laser time-of-flight |
| Range | up to ~4 m |
| Field of view | 120° |
| Zones | 1, 4, 16, or 64 (selectable) |
| Interface | I²C — **hardware bus required** |
| Address | `0x29` |
| Ports occupied | 1 |
| Supply | 3.3 V |
| Peak current | 20 mA |

**This module cannot run on bit-banged software I²C.** Its driver talks to the
hardware I²C peripheral directly, so it must be given one of the board's two
hardware I²C slots. The platform handles this automatically, giving this module
priority over other I²C devices.

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | bidirectional | I²C SDA |
| 6 | Data B | input | I²C SCL |

## Firmware API

**Class** `VL53L5CX_Sensor` — `vl53l5cx.h`

Source: [vl53l5cx.h](../../../firmware/esp32/modules/vl53l5cx.h) · [vl53l5cx.cpp](../../../firmware/esp32/modules/vl53l5cx.cpp)

A background task ranges continuously; getters return the latest frame
instantly.

| Method | Returns | Description |
|---|---|---|
| `begin()` | `bool` | Initialise. `false` if the sensor is not found |
| `setGridMode(mode)` | `void` | Select resolution. Call **once**, in setup |
| `getDistance(zone)` | `int` | Distance for one zone, in mm |
| `getMinDistance()` | `int` | Closest object across all zones, in mm |
| `getMaxDistance()` | `int` | Furthest reading across all zones, in mm |
| `zoneCount()` | `int` | Number of zones in the active grid |
| `gridWidth()` | `int` | Width of the active grid |
| `isReady()` | `bool` | True once data is available |

### Grid modes

| Mode | Zones | Rate | Use for |
|---|---|---|---|
| `GRID_SINGLE` | 1 | fastest | "How far?" / "Is something there?" |
| `GRID_2X2` | 4 | fast | Coarse left/right/near quadrants |
| `GRID_4X4` | 16 | ~2× 8×8 | Middle ground |
| `GRID_8X8` | 64 | ~15 Hz | Heatmaps, gestures, spatial layout |

Constants must be fully qualified: `VL53L5CX_Sensor::GRID_SINGLE`.

**Default to `GRID_SINGLE`** for simple distance and presence work — it is
snappier and simpler. Reserve `GRID_8X8` for cases where spatial layout genuinely
matters. If you never call `setGridMode()`, the default is `GRID_8X8`, the
slowest option.

## Host API

Events emitted to a connected app: `distance`, `min_distance`. No actions.

## Usage notes

**"Nothing in range" returns 32767, not 0 or −1.** This sentinel is deliberately
large, so the natural comparison already reads correctly:

```cpp
if (sensor.getMinDistance() < 300) { /* something within 300 mm */ }
```

That is false when nothing is present, which is what you want. Testing for
`> 0` instead will treat an empty field of view as a valid far reading.

**Loop with `zoneCount()`, not a hard-coded 64.** The active grid depends on the
mode you selected. Size any grid buffer for 64 to be safe.

**Use hysteresis, not a cooldown, for presence.** Entering and leaving at the
same threshold makes the detector chatter when an object hovers at the boundary.
Two thresholds fix it without adding delay:

```cpp
static bool present = false;
int d = sensor.getMinDistance();

if (!present && d < 300) {          // enter
    present = true;
    onArrive();
} else if (present && d > 400) {    // leave — note the wider threshold
    present = false;
    onLeave();
}
```

Avoid multi-second "ready again" timers. They make the device feel broken when
someone approaches, leaves, and returns quickly.

## Examples

### Simple presence trigger

Setup:

```cpp
sensor.begin();
sensor.setGridMode(VL53L5CX_Sensor::GRID_SINGLE);   // fastest
```

Task loop — edge-triggered with hysteresis, as above.

### Which side is the object on

```cpp
sensor.setGridMode(VL53L5CX_Sensor::GRID_2X2);      // 4 zones

int left  = min(sensor.getDistance(0), sensor.getDistance(2));
int right = min(sensor.getDistance(1), sensor.getDistance(3));

if (left < 300 && right >= 300)      turn(LEFT);
else if (right < 300 && left >= 300) turn(RIGHT);
```

Four zones are enough for left/right decisions and range far faster than 64.

## CAD

[`cad/distance_sensor.step`](cad/distance_sensor.step) — STEP (AP214), 326 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Distance_Sensor.step`.

## See also

- [port-contract.md](../../../concepts/port-contract.md) — why hardware I²C is scarce
- [14_port.md](../boards/14_port.md) — hardware I²C availability
- [program-structure.md](../../../software/program-structure.md) — the task loop
