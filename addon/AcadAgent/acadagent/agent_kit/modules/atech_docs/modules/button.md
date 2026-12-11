---
visibility: internal
id: button_module
category: input
size: 1
status: available
revisions: [V1.x, V2.0]
---

# Button

A tactile push button with a positive click and a built-in indicator light.

## Overview

One momentary switch, debounced in the driver. Pressing it fully produces an
audible click and lights the button. On V2.0 the light is a full-colour
addressable LED your code controls; on earlier revisions it is a fixed blue LED
wired to the switch.

Reach for it for discrete input — start, stop, confirm, select, mode change. For
a value with more than about four states, use the [knob](knob.md) instead.

## Specifications

| | |
|---|---|
| Switch | Momentary, active low |
| Debouncing | In driver |
| Indicator | Addressable RGB (V2.0) / fixed blue (V1.x) |
| Ports occupied | 1 |
| Interface | Digital |
| Supply | 3.3 V |
| Peak current | 20 mA |

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | output | switch, active low (pressed = LOW) |
| 6 | Data B | input | RGB indicator LED (V2.0 only) |

## Revisions

| | V1.x | V2.0 |
|---|---|---|
| Light | Fixed blue, wired to the switch | Addressable RGB, firmware-controlled |
| Light while pressed | Blue | White by default, any colour you set |
| Data B | not connected | LED data |
| Pinout | otherwise identical | otherwise identical |

**The light API is safe to call on either revision.** On a V1.x button Data B is
unconnected, so every light call is a harmless no-op. You never need to branch on
revision — use `hasLight()` only if you want to skip light logic entirely.

Quick physical check: press a V2.0 and the light is white; press a V1.x and it is
blue.

## Firmware API

**Class** `ButtonModule` — `button.h`

Source: [button.h](../../../firmware/esp32/modules/button.h) · [button.cpp](../../../firmware/esp32/modules/button.cpp)

```cpp
ButtonModule(int pinA, int pinB, bool activeLow = true);
```

`pinA` = switch (Data A), `pinB` = LED (Data B).

| Method | Returns | Description |
|---|---|---|
| `begin()` | `void` | Initialise pins |
| `update()` | `void` | Sample the switch — **call first, every loop** |
| `isPressed()` | `bool` | Level-triggered: button is currently down |
| `wasPressed()` | `bool` | Edge-triggered: true once per press |
| `wasReleased()` | `bool` | Edge-triggered: true once per release |
| `getGesture()` | `AtechGesture` | `GESTURE_TAP`, `GESTURE_DOUBLE_TAP`, `GESTURE_TRIPLE_TAP` or `GESTURE_LONG_PRESS`, once each; otherwise `GESTURE_NONE`. Call every loop |
| `setGestureTiming(uint16_t multiTapMs = 400, uint16_t longPressMs = 700)` | `void` | Change the multi-tap window and long-press time |
| `hasLight()` | `bool` | True on V2.0 hardware |
| `setColor(uint8_t r, uint8_t g, uint8_t b)` | `void` | Set colour and light immediately |
| `on()` | `void` | Light using the last colour set (white if never set) |
| `off()` | `void` | Turn the light off |
| `setBrightness(uint8_t)` | `void` | 0-255, clamped to the cap |
| `setBrightnessCap(uint8_t)` | `void` | Raise the ceiling. Default 51 (20 %) |

## Host API

Events emitted to a connected app: `button_press`, `button_release`. No actions —
the light cannot be driven from an app, only from firmware.

## Usage notes

**`update()` must be the first thing in your loop**, before any `wasPressed()`
check. Without it, edge detection never fires and `wasPressed()` always returns
false. This is the most common reason a button appears dead.

```cpp
button.update();                    // first
if (button.wasPressed()) { ... }
```

**`wasPressed()` is edge-triggered** — true exactly once per press. Never poll it
inside a `while()` loop waiting for something; use `isPressed()` for hold
detection.

**The light applies instantly — there is no `show()`.** Unlike the LED grid,
every light call takes effect immediately. That makes it ideal for press
feedback:

```cpp
if (button.wasPressed()) button.setColor(0, 255, 0);   // flash green
```

**Brightness is capped at 51 (20 %) by default** so the light is never blinding.
`setBrightness()` clamps anything higher. Raise the ceiling with
`setBrightnessCap()` only when a brighter light is explicitly wanted.

**Use `getGesture()` for taps, double taps and long presses — never hand-roll
the timing.** The rules live in
[atech_tap_classifier.h](../../../firmware/esp32/modules/atech_tap_classifier.h)
and presses are caught by a pin-change interrupt
([atech_gestures.h](../../../firmware/esp32/modules/atech_gestures.h)), so taps
are not missed while the loop is busy. The multi-tap window runs from a release
to the next press (400 ms), and a long press fires while the button is still
held (700 ms). A hand-written double-tap timed from release to release splits
relaxed double taps into two singles. The cost: a single `GESTURE_TAP` arrives
400 ms after release, because the driver has to wait to rule out a second tap —
for an instant reaction to a single press, use `wasPressed()`.

**Generated instances are numbered in placement order**, not by port: the first
button placed is `button_1`, whichever port it sits on.

## Examples

### Toggle with colour feedback

Inside the task loop:

```cpp
button.update();

if (button.wasPressed()) {
    running = !running;
    button.setColor(running ? 0 : 255, running ? 255 : 0, 0);   // green / red
    wifi.postStateEvent("running", running ? "yes" : "no");
}
```

### Hold to run

```cpp
button.update();

if (button.isPressed()) motor.forward(200);
else                    motor.stop();
```

`isPressed()` rather than `wasPressed()` — this needs the level, not the edge.

### Tap, double tap, long press

```cpp
switch (button.getGesture()) {
    case GESTURE_TAP:        onTap();       break;
    case GESTURE_DOUBLE_TAP: onDoubleTap(); break;
    case GESTURE_LONG_PRESS: onLongPress(); break;
    default: break;
}
```

## CAD

[`cad/button.step`](cad/button.step) — STEP (AP214), 298 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Button.step`.

## See also

- [knob.md](knob.md) — for values with many states
- [program-structure.md](../../../software/program-structure.md) — the task loop
- [talking-to-your-device.md](../../../software/talking-to-your-device.md) — posting events
