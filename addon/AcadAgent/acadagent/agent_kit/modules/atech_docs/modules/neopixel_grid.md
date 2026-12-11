---
visibility: internal
id: neopixel_grid
category: led
size: 1
status: available
revisions: [V1.x, V2.x]
---

# LED Grid

A 3×3 grid of individually addressable RGB LEDs.

## Overview

Nine NeoPixels in a square, each set to any colour independently. Bright enough
to read across a room, and coarse enough that it reads as an indicator rather
than a display.

Reach for it for status at a glance, simple animation, colour-coded readings, or
low-resolution graphics — a level meter, a traffic-light air quality indicator, a
pixel-art face. When you need text or detail, use the [screen](screen.md).

At 540 mA peak this is the heaviest load in the line. That figure is all nine
LEDs at full white; typical use is far lower, and the default brightness cap
holds it well below the peak.

## Specifications

| | |
|---|---|
| LEDs | 9 (3 × 3), WS2812B addressable |
| Colour | RGB, or RGBW on V2.x |
| Ports occupied | 1 |
| Interface | Digital |
| Supply | 3.3 V |
| Peak current | 540 mA |
| Default brightness cap | 51 of 255 (20 %) |

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | output | LED data (V1.x, RGB) |
| 6 | Data B | output | LED data (V2.x, RGBW) |

**The driver writes to both lines every frame.** Whichever revision is plugged
in receives the data on the line it uses, and the other line goes nowhere. Your
code is identical either way.

## Pixel numbering

Indices run row-major, 0 at top-left:

```
   0  1  2
   3  4  5
   6  7  8
```

`setPixelXY(row, col, …)` addresses the same LEDs by coordinate, with row and
col each 0-2.

## Revisions

| | V1.x | V2.x |
|---|---|---|
| LEDs | RGB | RGBW (adds a dedicated white LED) |
| Data line | A | B |
| White channel | Derived from RGB | Driven directly |

Software-compatible. The plain RGB API works on both — on V2.x the driver derives
a sensible white automatically. Reach for the RGBW methods only when someone
explicitly has a V2.x module and wants direct control of the white LED.

## Firmware API

**Class** `NeoPixelGrid` — `neopixel.h`

Source: [neopixel.h](../../../firmware/esp32/modules/neopixel.h) · [neopixel.cpp](../../../firmware/esp32/modules/neopixel.cpp)

Constructed with both data-line pins.

| Method | Description |
|---|---|
| `begin()` | Initialise |
| `setPixel(index, r, g, b)` | One LED by index, 0-8 |
| `setPixelXY(row, col, r, g, b)` | One LED by coordinate |
| `setAll(r, g, b)` | All nine to one colour |
| `setRow(row, r, g, b)` | A whole row, 0-2 |
| `setColumn(col, r, g, b)` | A whole column, 0-2 |
| `clear()` | All off |
| `show()` | **Push changes to the LEDs** |
| `setBrightness(v)` | Global brightness, clamped to the cap |
| `setBrightnessCap(cap)` | Raise or lower the ceiling. Default 51 |
| `getBrightness()` | Current brightness |
| `getPixelColor(index)` | Colour as packed `0x00RRGGBB` |
| `xyToIndex(row, col)` | Coordinate to index |
| `setPixelRGBW(index, r, g, b, w)` | V2.x — explicit white |
| `setAllRGBW(r, g, b, w)` | V2.x — explicit white |

To unpack `getPixelColor()`:

```cpp
uint32_t c = grid.getPixelColor(4);
uint8_t r = (c >> 16) & 0xFF;
uint8_t g = (c >>  8) & 0xFF;
uint8_t b =  c        & 0xFF;
```

## Host API

Actions accepted from a connected app: `set_all`, `set_brightness`, `clear`,
`set_pixel`, `set_pixel_xy`, `set_row`, `set_column`. No events.

## Usage notes

**Nothing appears until you call `show()`.** Every `setPixel`/`setAll`/`clear`
writes to a buffer. This is the same pattern as the screen's `display()`.

```cpp
grid.setAll(0, 255, 0);
grid.show();                  // ← required
```

**Brightness is capped at 51 (20 %) by default.** `setBrightness()` clamps
anything higher, so **scale ramps to 0-51, not 0-255** — a fade written against
0-255 will appear to reach full brightness a fifth of the way through and then
flatten. Raise the ceiling with `setBrightnessCap(255)` only when a brighter
display is explicitly wanted, and scale ramps to the new cap.

The 20 % default exists because the RGBW module at full output is genuinely
uncomfortable to look at.

**`show()` takes about 5 ms.** The driver writes both revisions' data lines every
frame. Two consequences:

- **Only call `show()` when colours actually changed.** Track a dirty flag or
  compare against the previous state. Calling it every iteration of a 5 ms loop
  spends most of the loop pushing identical data.
- **Do not call it on every tick of an input driver.** A knob polled at 2 ms with
  a `show()` each time accumulates visible catch-up lag during a fast spin.

**Animations want 20-50 ms between frames.** Faster is wasted; slower looks
stepped.

**Call `setBrightness()` before `show()`** — it affects the next push, not the
current contents.

## Examples

### Status indicator

```cpp
uint16_t ppm = scd.readCO2();

if      (ppm < 800)  grid.setAll(0, 255, 0);
else if (ppm < 1500) grid.setAll(255, 160, 0);
else                 grid.setAll(255, 0, 0);

grid.show();
```

Better still, only push when the band changes:

```cpp
static int lastBand = -1;
int band = ppm < 800 ? 0 : (ppm < 1500 ? 1 : 2);

if (band != lastBand) {
    lastBand = band;
    switch (band) {
        case 0: grid.setAll(0, 255, 0);   break;
        case 1: grid.setAll(255, 160, 0); break;
        case 2: grid.setAll(255, 0, 0);   break;
    }
    grid.show();
}
```

### Level meter

```cpp
int level = map(soundLevel, 0, 32767, 0, 3);   // 0-3 rows lit

grid.clear();
for (int row = 0; row < level; row++) {
    grid.setRow(2 - row, 0, 200, 255);         // fill from the bottom
}
grid.show();
```

### Fade

Note the ramp is scaled to the cap, not to 255:

```cpp
for (int b = 0; b <= 51; b += 3) {
    grid.setBrightness(b);
    grid.setAll(0, 128, 255);
    grid.show();
    vTaskDelay(pdMS_TO_TICKS(30));
}
```

## CAD

[`cad/neopixel_grid.step`](cad/neopixel_grid.step) — STEP (AP214), 918 KB. Models revision **v4**.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Light.step`.

## See also

- [screen.md](screen.md) — when you need text or detail
- [power.md](../../../concepts/power.md) — this is the heaviest load in the line
- [program-structure.md](../../../software/program-structure.md) — frame timing in the task loop
