---
visibility: internal
id: soil_sensor
category: sensor
size: 1
status: available
revisions: []
---

# Soil Sensor

Measures how wet the soil is, with a status LED that shows it at a glance.

## Overview

A two-prong galvanic soil probe on a 70 mm blade. An on-board CH32V003
co-processor measures the resistance between the prongs, smooths it, and
reports it over I²C. It also drives an addressable status LED that colours
itself from the reading, so a pot can be read without an app.

The driver turns the raw reading into calibrated moisture from 0 to 100 %, and
also exposes the underlying conductance and resistance. A background task polls
the module, so every read is instant and never blocks.

Reach for it for plant monitors, automatic watering, and greenhouse projects —
anything that needs to know whether soil is dry, moist, or waterlogged.

Verified running on hardware on 2026-09-15.

## Specifications

| | |
|---|---|
| Probe | Two-prong galvanic, 70 mm blade |
| Co-processor | CH32V003 — owns the ADC, the divider, and the status LED |
| Measurement | Resistance between the prongs against a 100 kΩ sense resistor |
| Useful band | ~5 kΩ to ~1 MΩ |
| Raw range | 0-65472 (64 × 10-bit oversampled) — **high means dry** |
| Reports | Moisture (%), conductance (µS), resistance (Ω), raw counts |
| Interface | I²C, 100-400 kHz |
| Address | `0x37` |
| Ports occupied | 1 |
| Supply | 3.3 V |
| Peak current | 25 mA |
| Update rate | 250 ms on the module by default (10-2550 ms), polled every 200 ms |
| Status LED | One WS2812 on the module |

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | bidirectional | I²C SDA |
| 6 | Data B | input | I²C SCL |

Both lines have 4.7 kΩ pull-ups on the module.

**This is an I²C module, not an analog one.** The probe's analog signal never
reaches the port — the co-processor digitises it on the module. Calling
`analogRead()` on Line A does not fail loudly: it samples the idle SDA line,
which reads near full scale with the module plugged in and floats low with it
unplugged. The result looks plausible and never tracks the soil. The backend's
`test_soil_sensor.py` pins the interface so this cannot come back.

## Revisions

No revision name has been recorded for this module yet.

## Firmware API

**Class** `SoilSensor` — `soil_sensor.h`

Source: [soil_sensor.h](../../../firmware/esp32/modules/soil_sensor.h) · [soil_sensor.cpp](../../../firmware/esp32/modules/soil_sensor.cpp)

```cpp
SoilSensor soil_sensor_1(&i2c, 0x37);   // address is optional, 0x37 by default
```

Constructed with a pointer to an `I2CInterface`, like the other I²C drivers. A
background task polls the module every 200 ms; getters return the cached value
instantly.

### Lifecycle

| Method | Returns | Description |
|---|---|---|
| `begin()` | `bool` | Check the module's identity, start the poll task, push calibration. `false` if it does not answer |
| `isConnected()` | `bool` | Module is responding on the bus |
| `hasReading()` | `bool` | At least one measurement has landed |

`begin()` waits 500 ms before talking to the module: the co-processor runs an
LED self-test at power-on and is not on the bus for roughly the first 400 ms.

### Readings

| Method | Returns | Description |
|---|---|---|
| `readMoisture()` | `float` | Calibrated moisture, 0-100 %. `0` until the first reading |
| `readRaw()` | `uint16_t` | Raw oversampled reading, 0-65472. **High means dry.** The number to record when calibrating |
| `readResistance()` | `float` | Resistance between the prongs in Ω. Saturates at 10 MΩ |
| `readConductance()` | `float` | Conductance in µS |
| `readNoise()` | `uint8_t` | Spread of the last sample burst in raw counts. Tens or more means a bad contact or noise |
| `isDry()` | `bool` | The probe reads **open** — in air, or not touching soil |
| `isSaturated()` | `bool` | The probe reads shorted — standing water, or a short |

### Calibration

| Method | Returns | Description |
|---|---|---|
| `setCalibration(dryRaw, wetRaw)` | `void` | Set both points from recorded raw values. Ignored unless `dryRaw > wetRaw` |
| `calibrateDry()` | `bool` | Record the current reading as 0 %. Probe in air |
| `calibrateWet()` | `bool` | Record the current reading as 100 %. Prongs in water |
| `dryCalibration()` / `wetCalibration()` | `uint16_t` | The current points |

### Status LED

| Method | Returns | Description |
|---|---|---|
| `setStatusAuto()` | `bool` | Hand the LED back to the module's automatic moisture ramp (default) |
| `setStatusColor(r, g, b)` | `bool` | Take the LED over and set a colour, 0-255 each. Keep values low |
| `setStatusOff()` | `bool` | Dark, whichever mode it was in. `setStatusAuto()` turns it back on |
| `setStatusBrightness(b)` | `bool` | Brightness of the automatic ramp, 0-255. Default 24 |

### Tuning

| Method | Returns | Description |
|---|---|---|
| `setSamplePeriod(ms)` | `bool` | How often the module measures, 10-2550 ms. Default 250 |
| `setSmoothing(shift)` | `bool` | On-module smoothing, 0 (none) to 4 (heaviest) |
| `setSlewThreshold(counts)` | `bool` | Change large enough to bypass smoothing, in raw counts. Default 2048; 0 disables snapping |
| `triggerMeasurement()` | `bool` | Measure now instead of waiting for the timer |

## Host API

Events an app receives:

| Key | Type | Meaning |
|---|---|---|
| `moisture` | float, % | Calibrated moisture, 0-100 |
| `conductance` | float, µS | Conductance between the prongs — the uncalibrated physical measurement |
| `soil_raw` | int, counts | Raw reading, 0-65472. High means dry |
| `soil` | state | `warming up`, `probe open`, `saturated`, or `ok` |

Actions an app can send:

| Action | Value | Does |
|---|---|---|
| `calibrate_dry` | null | Record the current reading as 0 % — probe held in air |
| `calibrate_wet` | null | Record the current reading as 100 % — prongs in water |
| `read_now` | null | Force an immediate measurement |
| `set_status_color` | `"r,g,b"` string | Set the LED; leaves the automatic ramp until `set_status_auto` |
| `set_status_auto` | null | Return the LED to the automatic ramp |
| `set_status_off` | null | Turn the LED off |
| `set_status_brightness` | int, 0-255 | Brightness of the automatic ramp |

## Usage notes

**The raw reading is inverted.** The probe is the bottom leg of a divider
against 100 kΩ, so `readRaw()` is **high when dry and low when wet**. Never
treat a rising raw value as rising moisture. `readMoisture()` is already the
right way round — 0 % dry, 100 % wet — so prefer it.

**Moisture means nothing until calibrated.** The defaults (dry 62000, wet 3000)
are conservative placeholders derived from the divider, not measurements of
your soil. Record the two points once — `calibrateDry()` with the probe in air,
`calibrateWet()` with the prongs in water — and then either expose those as app
actions or hard-code the recorded values with `setCalibration(dryRaw, wetRaw)`
in `setup()`. The co-processor holds calibration in RAM only; the driver pushes
it again on every `begin()`.

Moisture is mapped on a log scale in conductance, not linearly in raw counts.
Conductance spans nearly three decades between dry and saturated, and a linear
map would report single digits for damp soil.

**Guard the first reads with `hasReading()`.** `readMoisture()` returns 0 until
the first measurement lands, about 1.5 s after `begin()`. Without a guard, a UI
briefly shows 0 %.

**`isDry()` means the probe reads open, not "the plant needs water".** It is
true when the probe is in air or the prongs are not touching soil. Check it
before reporting a moisture figure, or a probe lying on a bench reports 0 % as
though the pot were parched.

**Do not add host-side averaging.** The module already smooths, and snaps
straight through any change larger than the slew threshold, so it responds
within one sample to anything real. A second filter on the host is what makes
these sensors feel sluggish. To make it snappier, lower `setSlewThreshold()` or
`setSmoothing()`.

**Polling faster than the sample period repeats the same value.** Post every
2 s or more.

**Slow the sample period for long-term use.** The probe is only energised while
measuring. The default 250 ms is a ~3 % duty cycle — responsive enough to feel
live while testing, and still about 30× gentler than a permanently energised
divider. For a probe that will sit in soil for months, `setSamplePeriod(1000)`
or slower costs nothing — soil does not change in a second — and the lower duty
cycle keeps the electrodes from corroding.

**The status LED already shows moisture.** In automatic mode it is a continuous
ramp anchored to the calibration points:

```
red -> amber -> green -> cyan -> blue
dry             moist           submerged
```

Green is the midpoint, so a well-watered pot sits green. A probe reading open
shows dim white, which the ramp never produces. Because the ramp uses the same
calibration as `readMoisture()`, `setCalibration()` keeps the colour and the
number in step with nothing else needed.

Do not write code that drives the LED to indicate moisture — the module already
does that, and doing it again from the host just fights it. Only call
`setStatusColor()` when the LED is wanted for something different, and note
that it keeps the LED until `setStatusAuto()`. `setStatusOff()` makes it dark
but not unpowered; the WS2812 still draws about 1 mA.

## Examples

### Report moisture to an app

Inside the task loop:

```cpp
if (millis() - lastPost >= 2000) {
    lastPost = millis();
    if (!soil_sensor_1.hasReading()) {
        wifi.postStateEvent("soil", "warming up");
    } else if (soil_sensor_1.isDry()) {
        wifi.postStateEvent("soil", "probe open");      // not a 0 % reading
    } else {
        wifi.postStateEvent("soil", "ok");
        wifi.postSensorEvent("moisture", soil_sensor_1.readMoisture(), "soil_sensor");
    }
}
```

### Fixed calibration for a long-lived planter

```cpp
void setup() {
    if (soil_sensor_1.begin()) {
        soil_sensor_1.setCalibration(58400, 4200);   // values recorded for this soil
        soil_sensor_1.setSamplePeriod(1000);         // gentler on the electrodes
    }
}
```

The two values here are illustrative — record your own with `readRaw()` with
the probe in air and in water.

## See also

- [port-contract.md](../../../concepts/port-contract.md) — I²C conventions, Data A is SDA
- [temperature&humidity_sensor.md](temperature&humidity_sensor.md) — air conditions alongside soil
- [talking-to-your-device.md](../../../software/talking-to-your-device.md) — posting events
