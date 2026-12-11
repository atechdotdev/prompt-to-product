---
visibility: internal
id: scd40_air_quality
category: sensor
size: 1
status: available
revisions: [V1.0]
---

# Air Quality Sensor (CO₂)

True CO₂ measurement, with temperature and humidity alongside.

## Overview

A Sensirion SCD40 using NDIR — it measures carbon dioxide optically rather than
inferring it from a proxy gas, so the readings are real ppm figures rather than
an index. Temperature and humidity come out as byproducts of the CO₂
calibration, so this module covers both jobs.

Reach for it for indoor air quality, ventilation control, occupancy detection
(CO₂ rises with people in a room), and greenhouse monitoring. If you only need
temperature and humidity, the [temperature & humidity sensor](temperature&humidity_sensor.md)
is cheaper on power at 1 mA against 18 mA.

Named `co2_sensor` in the docs and `scd40_air_quality` in the platform — the
same module.

## Specifications

| | |
|---|---|
| Sensor | Sensirion SCD40 |
| Method | NDIR (true CO₂, not a proxy) |
| CO₂ range | 400-2000 ppm typical |
| Also reports | Temperature (°C), relative humidity (%RH) |
| Interface | I²C |
| Address | `0x62` |
| Max I²C clock | 100 kHz |
| Ports occupied | 1 |
| Supply | 3.3 V |
| Peak current | 18 mA |
| Update rate | every 5 s (fixed) |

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

**Class** `SCD40` — `scd40.h`

Source: [scd40.h](../../../firmware/esp32/modules/scd40.h) · [scd40.cpp](../../../firmware/esp32/modules/scd40.cpp)

Constructed with an I²C bus reference. A background task polls at the sensor's
native 5-second cadence; getters return the latest cached value instantly.

| Method | Returns | Description |
|---|---|---|
| `begin()` | `bool` | Initialise. `false` if the sensor is not found |
| `readCO2()` | `uint16_t` | CO₂ concentration in ppm |
| `readTemperature()` | `float` | Temperature in °C |
| `readHumidity()` | `float` | Relative humidity, 0-100 %RH |
| `isReady()` | `bool` | True once the first measurement has landed |

## Host API

Events emitted to a connected app: `co2`, `temperature`, `humidity`. No actions.

## Usage notes

**`readCO2()` returns 0 for roughly the first 5 seconds after boot**, before the
first measurement lands. Zero ppm is physically impossible, so it is
unambiguous — but a UI that draws it will briefly show a wrong value. Guard with
`isReady()`:

```cpp
if (scd.isReady()) {
    showCO2(scd.readCO2());
} else {
    showMessage("Warming up...");
}
```

**The 5-second cadence is fixed.** Polling faster returns the same value. Do not
poll faster than every 500 ms.

**This module needs an I²C clock of 100 kHz or below**, which the platform
configures automatically. If you wire it by hand, do not run its bus at 400 kHz.

### Interpreting CO₂

| ppm | Meaning |
|---|---|
| < 800 | Fresh |
| 800-1200 | Acceptable |
| > 1500 | Poor — noticeably sleepy, less focused |
| > 2000 | Uncomfortable |

Outdoor air sits around 400 ppm, which is the practical floor for a reading.

## Examples

### Air quality indicator on the LED grid

Inside the task loop:

```cpp
if (!scd.isReady()) continue;        // note: continue, never return

uint16_t ppm = scd.readCO2();

if      (ppm < 800)  grid.setAll(0, 255, 0);     // green
else if (ppm < 1500) grid.setAll(255, 160, 0);   // amber
else                 grid.setAll(255, 0, 0);     // red
grid.show();
```

`continue` rather than `return` — returning from a FreeRTOS task crashes the
board. See [program-structure.md](../../../software/program-structure.md).

### Report all three readings

```cpp
if (millis() - lastPost >= 5000 && scd.isReady()) {
    lastPost = millis();
    wifi.postSensorEventInt("co2",         scd.readCO2(),         "scd40_air_quality");
    wifi.postSensorEvent("temperature",    scd.readTemperature(), "scd40_air_quality");
    wifi.postSensorEvent("humidity",       scd.readHumidity(),    "scd40_air_quality");
}
```

CO₂ uses `postSensorEventInt` because it is a `uint16_t` — sending it as a float
would arrive as `812.0`.

## See also

- [temperature&humidity_sensor.md](temperature&humidity_sensor.md) — lower power, no CO₂
- [port-contract.md](../../../concepts/port-contract.md) — I²C conventions
- [talking-to-your-device.md](../../../software/talking-to-your-device.md) — posting events
