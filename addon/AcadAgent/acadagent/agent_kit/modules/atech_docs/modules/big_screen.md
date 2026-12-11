---
visibility: internal
id: st7789_tft
category: display
size: 2
status: available
revisions: [V1.1]
---

# Big Screen

A 320×240 full-colour IPS display, with the same drawing API as the small
[Screen](screen.md) and four times the pixels.

## Overview

A 2.0" IPS panel with an ST7789 controller, driven over SPI at 40 MHz with 65 K
colours (RGB565). It is wired exactly like the small Color Display and its
driver has the same API, so code written for one ports to the other by
changing the class name and the layout sizes.

Reach for it when 160 × 80 is too cramped: dashboards with several values,
lists and menus, images from the camera or the microSD card, and games. Reach
for the small screen when one value and a caption are enough. It costs more
RAM (a 150 KB framebuffer) and each full-frame push takes longer.

Named `big_screen` in the docs and `st7789_tft` in the platform, which shows it
as "Big Screen". They are the same module.

## Specifications

| | |
|---|---|
| Panel | HS20HS072RX, ST7789 controller |
| Type | IPS |
| Resolution | 320 × 240 pixels, landscape |
| Size | 2.0" |
| Colour | 65 K (RGB565) |
| Interface | SPI, 40 MHz |
| Ports occupied | 2 (adjacent pair) |
| PCB | 58 × 38 mm, overhangs the board edge |
| Supply | 3.3 V |
| Current | ~40 mA (backlight through a 100 Ω resistor, plus panel logic) |
| Backlight | Always on, no brightness control |

## Ports and pinout

A double module spanning two adjacent ports. The pinout matches the small
screen.

**Port 1**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | input | DC, data/command select (the panel's RS pin) |
| 6 | Data B | input | CS, chip select |

**Port 2**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 7 | HV | — | not connected |
| 8 | 5V | — | not connected |
| 9 | 3.3V | input | supply |
| 10 | GND | — | ground |
| 11 | Data A | input | MOSI, data in |
| 12 | Data B | input | SCLK, serial clock |

The panel's RST pin is tied high on the module, so the driver resets it with
the software-reset command. The backlight is set by solder jumpers.

## Revisions

**V1.1**: current, and the only revision the driver has been verified on. The
panel quirks are compile-time defaults settled on this revision:
`ST7789_TFT_INVERT=1` (IPS colour inversion) and `ST7789_TFT_BGR=0`. Override
them from `build_flags` only for a different panel batch.

## Firmware API

**Class** `ST7789_TFT` — `st7789_tft.h`

Source: [st7789_tft.h](../../../firmware/esp32/modules/st7789_tft.h) · [st7789_tft.cpp](../../../firmware/esp32/modules/st7789_tft.cpp)

```cpp
ST7789_TFT big_screen_1(sclkPin, csPin, mosiPin, dcPin);
```

The argument order is the same as `ST7735_TFT`: SCLK (Line B, port 2), CS
(Line B, port 1), MOSI (Line A, port 2), DC (Line A, port 1).

### Drawing

| Method | Description |
|---|---|
| `clear()` | Clear to black |
| `fillScreen(color)` | Fill the whole screen |
| `drawPixel(x, y, color)` | Single pixel |
| `drawLine(x0, y0, x1, y1, color)` | Line |
| `drawRect` / `fillRect(x, y, w, h, color)` | Rectangle |
| `drawRoundRect` / `fillRoundRect(x, y, w, h, radius, color)` | Rounded rectangle |
| `drawCircle` / `fillCircle(x, y, r, color)` | Circle |
| `drawEllipse` / `fillEllipse(x, y, rx, ry, color)` | Ellipse, centre and radii |
| `drawTriangle` / `fillTriangle(x0,y0, x1,y1, x2,y2, color)` | Triangle |

### Text

| Method | Description |
|---|---|
| `displayText(text, x, y, size, color)` | Draw text at a position |
| `setCursor(x, y)` | Position for `print()` |
| `print(value)` / `println(value)` | Print at the cursor. `print(float, decimals)` too |
| `setTextColor(color)` / `setTextColor(color, bg)` | Text colour |
| `setTextSize(size)` | Scale the bitmap font |
| `setFont(font)` | Use a smooth GFX font. `nullptr` returns to the built-in font |
| `textWidth(text)` | Width in pixels of text in the current font and size |
| `lineHeight()` | Line spacing for the current font and size |
| `textBounds(text, x1, y1, w, h)` | Bounds of text drawn at (0, 0). `y1` is negative for smooth fonts |

To top-align text at row `T`, use `textBounds()` and then
`setCursor(x, T - y1)`.

### Control

| Method | Description |
|---|---|
| `begin()` | Initialise. Shows the Atech logo |
| `display()` | **Push the canvas to the panel** |
| `setDirectMode(bool)` | Switch drawing mode |
| `isDirectMode()` | True when draws go straight to the panel |
| `setRotation(r)` | Orientation, 0–3. See usage notes |
| `width()` / `height()` | Dimensions for the current rotation |
| `isSoftwareSpi()` | True when no hardware SPI host was free and the screen bit-bangs |

Colour constants are on the class: `ST7789_TFT::COLOR_BLACK`, `COLOR_WHITE`,
`COLOR_RED`, `COLOR_GREEN`, `COLOR_BLUE`, `COLOR_CYAN`, `COLOR_MAGENTA`,
`COLOR_YELLOW`, `COLOR_ORANGE`. Prefer the `ATECH_*` palette from
[atech_ui.h](../../../firmware/esp32/modules/atech_ui.h) (`ATECH_BG`,
`ATECH_FG`, `ATECH_ACCENT`, `ATECH_MUTED`, and the rest). It works on both
screens and compiles when the big screen is the only display, which
`ST7735_TFT::COLOR_*` does not.

### Helpers that work on this screen

Every helper is templated on the display, so it works on either screen:

- [atech_ui.h](../../../firmware/esp32/modules/atech_ui.h) has `renderEvery`,
  `drawHeader`, `drawValueRow`, `drawCard`, `drawProgressBar` and
  `drawCenteredText`, plus these widgets: `drawTitleBar`, `drawStatusBar`,
  `StatusMessage`, `ListView` / `drawList` (with scrollbar and folder marks),
  `drawCsvTable`, `drawWrappedText` and `fitText`. Widths come from
  `d.width()`, so layouts span the full 320 px.
- [atech_image.h](../../../firmware/esp32/modules/atech_image.h) has `drawJpeg`
  (bytes in RAM, such as a camera frame), `drawJpegFile` (from the microSD
  card), `streamCameraTo` (live camera preview), `jpegSize` and
  `jpegSizeFile`. Images are fitted to a box, keeping the aspect ratio.
  Baseline JPEG only.

## Host API

Actions accepted from a connected app: `display_text`, `draw_text`,
`draw_pixel`, `draw_line`, `draw_rect`, `fill_rect`, `draw_circle`,
`fill_circle`, `fill_screen`, `set_rotation`, `clear_screen`. No events.

`set_rotation` takes 0 (portrait), 1 (landscape, upright on a left-side pair),
2 (portrait, flipped) or 3 (landscape, upright on a right-side pair).

## The two drawing modes

The model is the same as on the [small screen](screen.md#the-two-drawing-modes).
It differs in cost and in when each mode fits.

### Canvas mode (default)

Drawing goes to a 150 KB off-screen framebuffer. Nothing appears until
`display()`, which pushes the whole frame in about **31 ms**. Canvas mode tops
out at about 20–25 fps for full redraws, so rate-limit redraws to 33–50 ms.

If `begin()` cannot allocate the framebuffer, the display starts in direct mode
and stays there. `isDirectMode()` tells you which mode it is in. Keep your own
large buffers small.

### Direct mode

Draws go straight to the panel. The choice depends on **how much of the screen
changes per frame**, not on whether the project is a game:

- **Canvas** for any frame that repaints most of the screen: dashboards, sensor
  readouts, and also games that redraw a background every frame (raycasters,
  side-scrollers, full-screen effects).
- **Direct** only for small sprites moving over a background that stays put.
  Redrawing a 20 × 20 sprite costs far less than pushing 320 × 240 pixels.

A full-screen fill in direct mode also takes about 31 ms, and it shows on the
panel before anything drawn over it. Done every frame, that is flicker. The
direct-mode rules on the [small screen](screen.md#direct-mode) apply unchanged:
`fillScreen()` once in setup, and never `fillScreen()`, `clear()` or
`display()` in the loop.

## Usage notes

**Do not call `setRotation(1)` or `setRotation(3)` yourself.** `begin()` sets
rotation 3, which is upright on the board's right-hand column. Generated code
adds `setRotation(1)` for a left-hand pair. Calling either again turns one
side's screen upside down. Rotation 1 on ports 1+2 of the 14-port board is the
orientation verified on hardware. The right-hand side follows from the same
rule but has not been seen on hardware.

**Portrait works, but set it first.** `setRotation(0)` or `(2)` gives
240 × 320, and `width()` / `height()` follow. Switching between landscape and
portrait replaces the canvas. That clears it and resets the font, text colour,
text size and cursor, so do it at the start of setup, before anything else is
drawn.

**The logo stays up until your first frame.** `begin()` draws the Atech logo,
and it stays until the first `display()` (or first direct-mode draw) paints
over it. It does not block. If the rotation changes while the logo is still
showing, the logo is redrawn the right way up.

**Allow up to ~300 ms before the first frame.** The panel shares the 3.3 V rail
with the ESP32 and has no reset line, so after a cold plug-in it powers up at
the same moment the ESP32 boots. The stock ST7789 init waits only 10 ms after
sleep-out, which is too short for a cold panel, and it stayed dark on
re-plugs. `begin()` therefore waits until 300 ms after boot, then repeats
sleep-out with the datasheet's 120 ms. A flash leaves the panel powered, which
is why bench testing never caught this.

**SPI hosts are shared, and the screen yields.** The ESP32-S3 has two hardware
SPI hosts, allocated through one registry in
[atech_spi_hosts.h](../../../firmware/esp32/modules/atech_spi_hosts.h). The
microSD card and the camera need a hardware host, so generated `setup()` calls
`atech::reserveSpiHosts(n)` for them before any `begin()`. A screen takes a
host only if one is left over. Otherwise it runs software SPI, with identical
drawing and slower pushes. In software mode, full-frame pushes go through
[atech_soft_spi.h](../../../firmware/esp32/modules/atech_soft_spi.h), which
writes the GPIO set/clear registers directly. Adafruit's software SPI uses
`digitalWrite()` for each bit and would take over a second per frame.
`isSoftwareSpi()` reports which path is in use. Two screens with no card or
camera both get hardware hosts.

**The default 5×7 font is tiny at this size.** Use a smooth font for anything
read from a distance (`FreeSansBold18pt7b`, or 9/12/24 pt, FreeSans or
FreeSansBold) with `setTextSize(1)`. Scaling the bitmap font up looks blocky.
With a smooth font, Y is the text baseline, not the top-left.

**Lay out for 320 × 240, not 160 × 80.** Rounded cards (`fillRoundRect` with a
radius of 8–12) make dashboards look finished at this size.

## Examples

### Dashboard (canvas mode)

```cpp
#include <Fonts/FreeSansBold18pt7b.h>

ST7789_TFT big_screen_1(8, 4, 9, 5);   // ports 1+2, 14-port board
EveryTimer screenTimer;

void setup() {
    big_screen_1.begin();
}

// in the task loop
atech::renderEvery(screenTimer, 50, big_screen_1, [&]() {
    atech::drawHeader(big_screen_1, "Greenhouse");
    atech::drawCard(big_screen_1, 8, 24, 304, 96);
    big_screen_1.setFont(&FreeSansBold18pt7b);
    big_screen_1.setTextSize(1);
    big_screen_1.setTextColor(ATECH_FG);
    big_screen_1.setCursor(24, 84);          // baseline, not top
    big_screen_1.print(aht20_1.readTemperature(), 1);
    big_screen_1.setFont(nullptr);
});
```

`renderEvery()` clears the canvas, runs the draw and calls `display()`, so
there is no `display()` to forget.

### Show a camera frame

```cpp
if (camera_1.capture()) {
    atech::drawJpeg(big_screen_1, camera_1.frameData(), camera_1.frameLength(),
                    0, 0, big_screen_1.width(), big_screen_1.height());
    big_screen_1.display();                  // canvas mode
}
```

### Moving sprite (direct mode)

```cpp
// setup, once
big_screen_1.setDirectMode(true);
big_screen_1.fillScreen(ATECH_BG);

// in the loop
big_screen_1.fillRect(x, oldY, 20, 20, ATECH_BG);      // erase old
big_screen_1.fillRect(x, y,    20, 20, ATECH_ACCENT);  // draw new
```

## See also

- [screen.md](screen.md): the small 160 × 80 screen, with the same API
- [micro_sd_card.md](micro_sd_card.md): the other SPI module, and a source of images
- [port-contract.md](../../../concepts/port-contract.md): why SPI needs two ports
- [program-structure.md](../../../software/program-structure.md): the task loop
