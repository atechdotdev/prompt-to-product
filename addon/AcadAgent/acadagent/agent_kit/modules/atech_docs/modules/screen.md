---
visibility: internal
id: st7735_tft
category: display
size: 2
status: available
revisions: [V1.x]
---

# Screen

A 160×80 full-colour TFT display for text, graphics, and animation.

## Overview

A 1.3" colour LCD driven over SPI at up to 40 MHz, with 65 K colours (RGB565).
Fast enough for animation and games, not just static readouts.

Reach for it whenever a project needs to show something richer than an LED — a
sensor readout, a menu, a status screen, a game. It occupies two ports and is
the module most likely to be placed centrally, which on the 14-port board makes
port 7 a natural home.

## Specifications

| | |
|---|---|
| Panel | N096-1608T, ST7735 controller |
| Resolution | 160 × 80 pixels |
| Size | 1.3" |
| Colour | 65 K (RGB565) |
| Interface | SPI, half duplex, up to 40 MHz |
| Ports occupied | 2 (adjacent pair) |
| Supply | 3.3 V |
| Peak current | 25 mA |

## Ports and pinout

A double module spanning two adjacent ports.

**Port 1**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | input | DC, data/command select |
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

## Firmware API

**Class** `ST7735_TFT` — `st7735_tft.h`

Source: [st7735_tft.h](../../../firmware/esp32/modules/st7735_tft.h) · [st7735_tft.cpp](../../../firmware/esp32/modules/st7735_tft.cpp)

### Drawing

| Method | Description |
|---|---|
| `clear()` | Clear to black |
| `fillScreen(color)` | Fill the whole screen |
| `drawPixel(x, y, color)` | Single pixel |
| `drawLine(x0, y0, x1, y1, color)` | Line |
| `drawRect` / `fillRect(x, y, w, h, color)` | Rectangle |
| `drawRoundRect` / `fillRoundRect(x, y, w, h, r, color)` | Rounded rectangle |
| `drawCircle` / `fillCircle(x, y, r, color)` | Circle |
| `drawEllipse` / `fillEllipse(x, y, rx, ry, color)` | Ellipse |
| `drawTriangle` / `fillTriangle(x0,y0, x1,y1, x2,y2, color)` | Triangle |

### Text

| Method | Description |
|---|---|
| `displayText(text, x, y, size, color)` | Draw text at a position |
| `setCursor(x, y)` | Position for `print()` |
| `print(value)` / `println(value)` | Print at the cursor |
| `setTextColor(color)` / `setTextColor(color, bg)` | Text colour |
| `setTextSize(size)` | Scale the bitmap font |
| `setFont(font)` | Use a smooth GFX font |

### Control

| Method | Description |
|---|---|
| `begin()` | Initialise |
| `display()` | **Push the buffer to the screen** |
| `setDirectMode(bool)` | Switch drawing mode |
| `setRotation(r)` | Orientation, 0–3. See usage notes |
| `width()` / `height()` | Dimensions for the current rotation |
| `textWidth(text)` / `lineHeight()` | Measure text in the current font — for layout and wrapping |
| `textBounds(text, x1, y1, w, h)` | Bounds of text drawn at (0, 0); `y1` is negative for smooth fonts |
| `isSoftwareSpi()` | True when no hardware SPI host was free and the screen bit-bangs |

Colour constants are on the class: `ST7735_TFT::COLOR_WHITE` and similar. The
shared `ATECH_*` palette in [atech_ui.h](../../../firmware/esp32/modules/atech_ui.h)
works on this screen and the [Big Screen](big_screen.md) alike; prefer it in
code that might run on either.

### Helpers

Two headers build on the drawing API and work on either screen:

- [atech_ui.h](../../../firmware/esp32/modules/atech_ui.h) — `drawHeader`,
  `drawValueRow`, `drawCard`, `drawProgressBar`, `drawCenteredText`, and
  widgets that size themselves from the screen and font: `drawTitleBar`,
  `drawStatusBar`, `StatusMessage`, `ListView` + `drawList`, `drawCsvTable`,
  `drawWrappedText`, `fitText`.
- [atech_image.h](../../../firmware/esp32/modules/atech_image.h) — `drawJpeg`
  and `drawJpegFile` fit a JPEG from RAM or the [microSD card](micro_sd_card.md)
  into a box, and `streamCameraTo` gives a live [camera](camera.md) preview.

## Host API

Actions accepted from a connected app: `display_text`, `draw_text`,
`draw_pixel`, `draw_line`, `draw_rect`, `fill_rect`, `draw_circle`,
`fill_circle`, `fill_screen`, `set_rotation`, `clear_display`. No events.

## The two drawing modes

This is the single most important thing about the module.

### Canvas mode (default)

Drawing goes to an **off-screen buffer**. Nothing appears until you call
`display()`.

```cpp
tft.clear();
tft.displayText("Temp", 4, 10, 2, ST7735_TFT::COLOR_WHITE);
tft.display();                 // ← without this the screen stays blank
```

**Every block that draws must end with `display()`.** A `setup()` that draws
"Hello" and never calls `display()` is a silent no-op — the commonest reason a
screen stays black on a board that is otherwise working.

Use canvas mode for dashboards, sensor readouts, and full-screen redraws. It is
flicker-free because the whole frame appears at once.

### Direct mode

```cpp
tft.setDirectMode(true);       // once, in setup
```

Draws go straight to the panel with no buffer and no `display()` call. Use it for
games, animation, anything with moving objects.

Direct mode has rules, and breaking them causes visible flashing:

1. Call `setDirectMode(true)` and `fillScreen()` **once**, in setup.
2. **Never** call `fillScreen()`, `clear()`, or `display()` in the animation
   loop. Each redraws the entire panel and flashes.
3. To move an object: erase its old position with a small `fillRect` in the
   background colour, then draw at the new position.
4. For changing text such as a score, erase just that text's rectangle before
   redrawing.
5. Draw static elements once, not every frame.
6. When switching screens — title to playing, playing to game over — call
   `fillScreen()` once, then draw the new screen.

## Usage notes

**In canvas mode, do not clear-and-redraw every loop iteration.** Redraw only
when a displayed value actually changed. Constant redrawing flickers and
saturates the SPI bus:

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

**Do not scale the bitmap font up for large text.** `setTextSize(4)` gives blocky
output. Use a smooth `FreeSansBold` font via `setFont()` for hero values and
`FreeSans9pt7b` for captions.

**Keep 8 px of padding from every edge.** Text jammed into a corner reads as
broken rather than dense.

**SPI hosts are shared.** The board has two hardware SPI hosts, and the
[microSD card](micro_sd_card.md) and [camera](camera.md) need one each.
Generated `setup()` reserves theirs first; this screen then takes a hardware
host only if one is left, and otherwise runs software SPI — the same drawing,
slower full-frame pushes. `isSoftwareSpi()` tells you which you got. The
host registry is [atech_spi_hosts.h](../../../firmware/esp32/modules/atech_spi_hosts.h).

**The screen is 160 × 80 — wide and short.** Layouts designed for a square
display will not fit. One large value with a small caption underneath suits the
aspect ratio well.

**Portrait works, but set it first.** `begin()` sets rotation 3 (landscape).
`setRotation(0)` or `(2)` gives 80 × 160, and `width()` / `height()` follow.
Switching between landscape and portrait replaces the canvas. That clears it
and resets the font, text colour, text size and cursor, so do it at the start
of setup, straight after `begin()` and before anything else is drawn.

## Examples

### Sensor dashboard (canvas mode)

```cpp
void setup() {
    tft.begin();
    tft.fillScreen(ST7735_TFT::COLOR_BLACK);
    tft.displayText("Starting...", 8, 30, 1, ST7735_TFT::COLOR_WHITE);
    tft.display();                       // required
}
```

Then in the task loop, redraw only on change as shown above.

### Moving object (direct mode)

```cpp
// setup, once
tft.setDirectMode(true);
tft.fillScreen(BG);

// in the loop
int oldY = ballY;
ballY += velocity;

tft.fillRect(ballX, oldY,  8, 8, BG);          // erase old
tft.fillRect(ballX, ballY, 8, 8, BALL_COLOR);  // draw new
```

No `fillScreen()`, no `display()` — only the eight pixels that changed are
touched.

## CAD

[`cad/screen.step`](cad/screen.step) — STEP (AP214), 515 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Screen.step`.

## See also

- [program-structure.md](../../../software/program-structure.md) — the task loop
- [big_screen.md](big_screen.md) — the 320 × 240 display with the same API
- [14_port.md](../boards/14_port.md) — port 7 has no neighbour, good for a central module
- [port-contract.md](../../../concepts/port-contract.md) — why SPI needs two ports
