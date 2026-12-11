---
visibility: internal
id: icm40608_imu
category: sensor
size: 1
status: available
revisions: [V1.x, V2.x]
---

# Orientation Sensor

A 6-axis inertial measurement unit. Detects tilt, orientation, movement, and
which way is up.

## Overview

Measures linear acceleration along X, Y, and Z, and rotation rate around each of
those axes. Because gravity registers as constant downward acceleration, the
same sensor tells you how the board is tilted when it is sitting still.

Reach for this when a project responds to how it is held or moved — tilt to
steer, shake to reset, detect that something fell over, wake on movement. It is
the right module for "which way up", and the wrong one for position or heading
(it has no magnetometer, and integrating it drifts).

## Specifications

| | |
|---|---|
| Sensor | ICM-40608 or LSM6DSOX (auto-detected) |
| Accelerometer range | ±2 g |
| Gyroscope range | ±250 °/s |
| Also reports | Die temperature |
| Interface | I²C |
| Address | `0x68` (ICM-40608) or `0x6A`/`0x6B` (LSM6DSOX) |
| Ports occupied | 1 |
| Supply | 3.3 V |
| Peak current | 4 mA |
| Sample rate | 100 Hz (background task) |

**Two different chips ship under this module.** The driver probes both addresses
at boot and configures whichever it finds. Your code is identical either way —
you never need to know which one you have.

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | bidirectional | I²C SDA |
| 6 | Data B | input | I²C SCL |

## Revisions

| | V1.x | V2.x |
|---|---|---|
| Sensor | ICM-40608 | LSM6DSOX |
| I²C address | `0x68` | `0x6A` |
| Pinout | identical | identical |
| API | identical | identical |

Software-compatible. The driver auto-detects at boot, so no conditional code is
needed and a project runs unchanged on either revision.

## Firmware API

**Class** `ICM40608` — `icm40608.h`

Source: [icm40608.h](../../../firmware/esp32/modules/icm40608.h) · [icm40608.cpp](../../../firmware/esp32/modules/icm40608.cpp)

Constructed with an I²C bus reference. A background task polls at 100 Hz, so
every getter returns a cached value instantly and never blocks.

### Derived readings — prefer these

Most projects want "tilt", "shake", or "which way is up", not three raw float
streams.

| Method | Returns | Description |
|---|---|---|
| `getPitch()` | `float` | Nose up/down, −90…+90° |
| `getRoll()` | `float` | Left/right tilt, −180…+180° |
| `getTiltAngle()` | `float` | Total tilt from upright. 0 = flat face-up, 180 = face-down |
| `getOrientation()` | `Orientation` | Coarse 6-way enum |
| `getOrientationName()` | `const char*` | `"face_up"`, `"edge_left"`, … |
| `wasShaken()` | `bool` | Edge-triggered, true once per shake |
| `setShakeThreshold(float g)` | `void` | Shake sensitivity. Default 1.8 g |

`Orientation` values: `ORI_FACE_UP`, `ORI_FACE_DOWN`, `ORI_EDGE_RIGHT`,
`ORI_EDGE_LEFT`, `ORI_EDGE_FRONT`, `ORI_EDGE_BACK`, `ORI_UNKNOWN`.

### Raw axes

| Method | Returns | Description |
|---|---|---|
| `readAccelX/Y/Z()` | `float` | Acceleration in g, ±2 g full scale |
| `readGyroX/Y/Z()` | `float` | Rotation rate in °/s, ±250 °/s full scale |
| `readTemperature()` | `float` | Die temperature in °C |

Use these only for custom sensor fusion, scientific logging, or when gyro and
accelerometer values are explicitly what is wanted.

## Host API

Events emitted to a connected app: `accel_x`, `accel_y`, `accel_z`, `gyro_x`,
`gyro_y`, `gyro_z`. No actions — this module is read-only.

The derived values above are **not** exposed as events. To get tilt or
orientation into an app, compute it in firmware and post it yourself with
`postSensorEvent()` or `postStateEvent()`.

## Usage notes

**Pitch and roll come from the accelerometer**, so they are accurate when the
board is roughly still and noisy while it is being accelerated. Fine for
tilt-to-control interfaces; wrong for anything on a moving vehicle.

**At rest, flat and face-up**, `readAccelZ()` ≈ +1.0 and X/Y ≈ 0. That is
gravity, not an error.

**`wasShaken()` clears when read.** Poll it once per loop iteration and act on
the result — reading it twice loses the event.

```cpp
if (imu.wasShaken()) triggerThing();
```

For a deliberate shake *gesture* rather than a single tap, require two or three
events within about 500 ms before reacting.

**`getOrientation()` has built-in hysteresis** — it switches only when one axis
clearly dominates at more than 0.7 g, so it does not flicker when the board sits
near a boundary.

**Do not integrate the gyro to get an angle.** Bias makes it drift without
bound. Use `getPitch()` / `getRoll()`.

## Examples

### Tilt to steer

Inside the task loop:

```cpp
float pitch = imu.getPitch();

if (pitch >  15.0f)      motor.forward(map(pitch,  15, 60, 80, 255));
else if (pitch < -15.0f) motor.reverse(map(-pitch, 15, 60, 80, 255));
else                     motor.stop();
```

The ±15° dead zone stops the motor twitching when the board is roughly level.

### Shake to reset

```cpp
if (imu.wasShaken()) {
    score = 0;
    wifi.postStateEvent("state", "reset");
}
```

### Reporting orientation to an app

```cpp
static const char* lastOri = "";
const char* ori = imu.getOrientationName();

if (strcmp(ori, lastOri) != 0) {     // only on change
    lastOri = ori;
    wifi.postStateEvent("orientation", ori);
}
```

## CAD

[`cad/orientation_sensor.step`](cad/orientation_sensor.step) — STEP (AP214), 316 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Orientation.step`.

## See also

- [port-contract.md](../../../concepts/port-contract.md) — I²C conventions
- [program-structure.md](../../../software/program-structure.md) — the task loop
- [talking-to-your-device.md](../../../software/talking-to-your-device.md) — posting events
