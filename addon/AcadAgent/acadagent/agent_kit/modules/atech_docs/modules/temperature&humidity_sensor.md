---
visibility: internal
id: aht20_sensor
category: sensor
size: 1
status: available
revisions: [V1.x]
---

# Temperature & Humidity Sensor

Measures air temperature and relative humidity.

## Overview

An AHT20 sensor reporting temperature in Celsius and relative humidity as a
percentage. The lowest-power module in the line at 1 mA, so it costs nothing to
include.

Reach for this for environmental monitoring, thermostats, greenhouse and comfort
projects, or any time a reading should be shown against ambient conditions. For
CO₂ or air quality, use the [air quality sensor](co2_sensor.md) — it reports
temperature and humidity too, as calibration byproducts.

## Specifications

| | |
|---|---|
| Sensor | AHT20 |
| Temperature range | −40 to +125 °C |
| Humidity range | 0-100 %RH |
| Interface | I²C |
| Address | `0x38` |
| Ports occupied | 1 |
| Supply | 3.3 V |
| Peak current | 1 mA |
| Update rate | every 2 s (fixed) |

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

**Class** `AHT20` — `aht20.h`

Source: [aht20.h](../../../firmware/esp32/modules/aht20.h) · [aht20.cpp](../../../firmware/esp32/modules/aht20.cpp)

Constructed with an I²C bus reference. A background task takes a measurement
every 2 seconds; both getters return the latest cached value instantly and never
block.

| Method | Returns | Description |
|---|---|---|
| `begin()` | `bool` | Initialise. `false` if the sensor is not found |
| `readTemperature()` | `float` | Temperature in °C |
| `readHumidity()` | `float` | Relative humidity, 0-100 %RH |

## Host API

Events emitted to a connected app: `temperature`, `humidity`. No actions.

## Usage notes

**The sensor updates every 2 seconds and that is fixed.** Polling faster returns
the same cached value repeatedly — it costs nothing, but gains nothing. Do not
poll faster than every 500 ms.

**The first read may return 0.** Values become valid shortly after `begin()`
completes. If the first thing a project does is draw a temperature on screen,
guard against a spurious opening zero:

```cpp
float t = aht.readTemperature();
if (t != 0.0f) showTemperature(t);
```

**Temperature reads slightly high when the module is warm.** Self-heating from
nearby modules — a motor driver, an LED grid at full brightness — biases the
reading. Place it away from heat sources if accuracy matters.

## Examples

### Report on a timer

Inside the task loop:

```cpp
if (millis() - lastPost >= 2000) {
    lastPost = millis();
    wifi.postSensorEvent("temperature", aht.readTemperature(), "aht20_sensor");
    wifi.postSensorEvent("humidity",    aht.readHumidity(),    "aht20_sensor");
}
```

2000 ms matches the sensor's own cadence — faster just repeats values.

### Redraw a display only when the value changes

```cpp
static float lastTemp = -999.0f;
float t = aht.readTemperature();

if (fabsf(t - lastTemp) >= 0.1f) {
    lastTemp = t;
    tft.clear();
    tft.displayText("Temp", 4, 10, 2, ST7735_TFT::COLOR_WHITE);
    tft.displayText(String(t, 1).c_str(), 4, 40, 3, ST7735_TFT::COLOR_WHITE);
    tft.display();
}
```

Redrawing every iteration causes visible flicker and saturates the SPI bus. The
0.1 °C threshold also absorbs sensor noise that would otherwise trigger constant
redraws.

## CAD

[`cad/temperature&humidity_sensor.step`](cad/temperature&humidity_sensor.step) — STEP (AP214), 353 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Temp_Hum.step`.

## See also

- [co2_sensor.md](co2_sensor.md) — also reports temperature and humidity
- [port-contract.md](../../../concepts/port-contract.md) — I²C conventions
- [talking-to-your-device.md](../../../software/talking-to-your-device.md) — posting events
