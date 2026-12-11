---
visibility: internal
id: rotary_encoder_knob
category: input
size: 2
status: available
revisions: [V1.x, V2.x]
---

# Knob

A rotary encoder with detents, an integrated push button, and a NeoPixel
indicator ring around its circumference.

## Overview

Turn the knob to scroll through options or adjust a value — 15 detents per
revolution give it discrete, tactile clicks rather than a smooth sweep. Press
the knob down to confirm. The LED ring around it shows the current position as a
moving needle, so the knob can act as its own display for a value that has no
screen.

Reach for this when a project needs menu navigation, parameter tuning
(brightness, volume, setpoint), or any single continuous value a user adjusts by
feel. It is a better fit than buttons when the value has more than about four
states, and a better fit than a potentiometer when the value should be relative —
the encoder counts steps, so it never jumps when the program changes the value
itself.

## Specifications

| | |
|---|---|
| Encoder part | EC11J1525492 |
| Detents per revolution | 15 |
| Push button | Yes, integrated (active low, pulled up by default) |
| Ring LEDs | 12 (V2.x) / 6 (V1.x), WS2812B RGB |
| Ports occupied | 2 (adjacent pair) |
| Interface | Digital |
| Supply | 3.3 V |
| Peak current | 125 mA |

The current figure is dominated by the LED ring at full brightness. Budget for it
when several modules share a port bank.

## Ports and pinout

A double module: it spans two adjacent ports. The first carries the encoder, the
second carries the button and the ring.

**Port 1 — encoder**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | output | encoder CLK (channel A) |
| 6 | Data B | output | encoder DT (channel B) |

**Port 2 — button and ring**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 7 | HV | — | not connected |
| 8 | 5V | — | not connected |
| 9 | 3.3V | input | supply |
| 10 | GND | — | ground |
| 11 | Data A | output | button switch, active low |
| 12 | Data B | bidirectional | NeoPixel ring data |

Which port pairs count as adjacent is a property of the board, not of this
module — reserved ports can interrupt an otherwise consecutive run. See the
pinout in your board's doc for the pairs it offers.

## Ring LED order

The ring is a single NeoPixel chain, but the LEDs are **not** wired in physical
order around the circle. Positions are numbered counter-clockwise from 12
o'clock:

| Physical position | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Chain index** | 0 | 7 | 1 | 8 | 2 | 9 | 3 | 10 | 4 | 11 | 5 | 6 |

Even physical positions are the original six LEDs (chain 0-5); odd positions are
the LEDs added between them on V2.x (chain 6-11). This interleaving is what lets
the same chain work on both revisions.

Addressing a chain index directly without applying this mapping produces a needle
that jumps around the ring instead of rotating smoothly. The driver handles the
mapping internally — this table matters only if you drive the ring yourself.

## Revisions

| | V1.x | V2.x |
|---|---|---|
| Ring LEDs | 6 | 12 |
| Ring resolution | every other position | every position |
| Pinout | identical | identical |

The two are software-compatible. On V1.x hardware, writes to chain indices 6-11
go nowhere, so code written for a 12-LED ring runs unmodified on a 6-LED knob at
half the angular resolution. No conditional code is needed.

## Firmware API

**Class** `RotaryEncoder` — `rotary_encoder.h`

Source: [rotary_encoder.h](../../../firmware/esp32/modules/rotary_encoder.h) · [rotary_encoder.cpp](../../../firmware/esp32/modules/rotary_encoder.cpp)

```cpp
RotaryEncoder(int pinClk, int pinDt, int pinSw = -1, int pinRing = -1);
```

`pinClk` = Line A of port 1, `pinDt` = Line B of port 1, `pinSw` = Line A of
port 2, `pinRing` = Line B of port 2. Pass `-1` for the button or ring to
disable it.

| Method | Returns | Description |
|---|---|---|
| `begin()` | `void` | Initialise encoder, button, and ring; claim a PCNT unit |
| `update()` | `void` | Sample encoder, poll button, refresh ring — **call once per loop** |
| `getPosition()` | `int32_t` | Cumulative position, increments/decrements per detent |
| `setPosition(int32_t)` | `void` | Set the counter to a specific value |
| `resetPosition()` | `void` | Set the counter to zero |
| `getDirection()` | `int` | Direction of last rotation: `1` CW, `-1` CCW, `0` none |
| `wasRotatedCW()` | `bool` | Edge-triggered: true once per clockwise step |
| `wasRotatedCCW()` | `bool` | Edge-triggered: true once per counter-clockwise step |
| `isPressed()` | `bool` | Level-triggered: button is currently down |
| `wasPressed()` | `bool` | Edge-triggered: button was just pressed |
| `getGesture()` | `AtechGesture` | Knob push: `GESTURE_TAP`, `GESTURE_DOUBLE_TAP`, `GESTURE_TRIPLE_TAP` or `GESTURE_LONG_PRESS`, once each; otherwise `GESTURE_NONE`. Call every loop |
| `setGestureTiming(uint16_t multiTapMs = 400, uint16_t longPressMs = 700)` | `void` | Change the multi-tap window and long-press time |
| `setAcceleration(bool, int max = 5)` | `void` | Fast spins count for up to `max` steps per detent. On by default |
| `enableRing(bool)` | `void` | Enable/disable the indicator ring. On by default |
| `setRingColor(uint8_t r, uint8_t g, uint8_t b)` | `void` | Ring colour. Default white (255,255,255) |
| `setRingBrightness(uint8_t)` | `void` | Ring brightness 0-255. Default ~50 |
| `setRingPosition(float)` | `void` | Override needle position, 0.0-12.0 CCW from 12 o'clock. Negative re-couples to the knob |

Constants: `RING_LEDS` = 12, `DETENTS_PER_REV` = 15, `COUNTS_PER_DETENT` = 4,
`PCNT_UNIT_LIMIT` = 4.

## Usage notes

**`update()` must run every loop iteration.** It samples the encoder, polls the
button, and repaints the ring. Nothing advances without it. A loop that reads
`getPosition()` but never calls `update()` returns a frozen value.

**Steps are never missed.** Decoding runs on the ESP32-S3 hardware pulse counter
(PCNT), so edges are counted in silicon regardless of CPU load — a busy loop
pushing a display will not drop counts. Only the *visible* refresh follows your
loop rate.

**Keep the task delay short, 2-5 ms.** The ring renders synchronously inside
`update()`, not on a background task. At the default 20 ms the needle visibly
lags a fast spin. The count stays correct either way; only the ring and any
dependent outputs feel sluggish.

**The number of knobs is limited by the microcontroller's pulse counter units.**
Each knob claims one. On ESP32-S3 there are four, so a fifth knob will not track
— it logs a warning at `begin()`. Check the MCU on your board if you need more.

**Colour and brightness changes are staged**, not immediate. They appear on the
next `update()` call, which is another reason to keep calling it every loop.

**Use `getGesture()` for taps, double taps and long presses on the push
button** — it is the same classifier as the [button](button.md)'s, interrupt
driven, so presses are not missed while the loop is busy. A single tap is
reported 400 ms after release; use `wasPressed()` where the reaction must be
instant.

**Read position by change detection**, not by polling for a specific value:

```cpp
int32_t pos = knob.getPosition();
if (pos != lastPos) {
    lastPos = pos;
    // value changed — act on it
}
```

The ring render is deliberately serialised with other NeoPixel output rather than
run from a background task. Two concurrent `show()` calls on different cores can
wedge the RMT peripheral, so a knob and an LED grid in the same project will not
collide.

## Examples

Work runs in a FreeRTOS task, not in `loop()`. `setup()` initialises the module
and starts the task; `loop()` stays empty. See the conventions doc for the full
program structure.

### Menu selection with press-to-confirm

```cpp
#include <Arduino.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_task_wdt.h"
#include "modules/rotary_encoder.h"

// Pins are the Data A/B lines of the two ports this module occupies.
// Look them up in your board's pinout.
RotaryEncoder knob(PORT_A1, PORT_B1, PORT_A2, PORT_B2);

TaskHandle_t mainTaskHandle = NULL;

const char* items[] = {"Brightness", "Volume", "Colour", "Reset"};
const int NUM_ITEMS = 4;
int32_t lastPos = 0;

void mainTask(void* parameter) {
    esp_task_wdt_add(NULL);

    while (true) {
        esp_task_wdt_reset();
        knob.update();

        int32_t pos = knob.getPosition();
        int idx = ((pos % NUM_ITEMS) + NUM_ITEMS) % NUM_ITEMS;  // wrap negatives

        if (pos != lastPos) {
            lastPos = pos;
            Serial.println(items[idx]);
        }

        if (knob.wasPressed()) {
            Serial.print("selected: ");
            Serial.println(items[idx]);
        }

        vTaskDelay(pdMS_TO_TICKS(3));   // short delay keeps the ring responsive
    }
}

void setup() {
    Serial.begin(115200);
    knob.begin();
    knob.setRingColor(0, 128, 255);

    esp_task_wdt_init(30, true);
    xTaskCreatePinnedToCore(
        mainTask, "MainTask", 16384, NULL, 1, &mainTaskHandle, 1);
}

void loop() {
    vTaskDelay(portMAX_DELAY);   // tasks do all the work
}
```

Note the double-modulo on `pos`. `getPosition()` returns a signed cumulative
count, so turning counter-clockwise past zero gives a negative number, and a
plain `pos % NUM_ITEMS` would index out of bounds.

### Bounded value adjustment

Inside the task loop:

```cpp
knob.update();

if (knob.wasRotatedCW())  brightness = min(brightness + 5, 255);
if (knob.wasRotatedCCW()) brightness = max(brightness - 5, 0);
```

The edge-triggered helpers suit a clamped value better than `getPosition()`,
because the counter keeps climbing past the limit while the value stops.

Never use `return;` to skip an iteration of the task loop — returning from a
FreeRTOS task function crashes the ESP32. Use `continue;`.

## CAD

[`cad/knob.step`](cad/knob.step) — STEP (AP214), 4.0 MB. Models revision **V2**.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Knob_V2.step`.
