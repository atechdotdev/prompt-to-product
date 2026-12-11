---
visibility: internal
id: 14port_board
mcu: ESP32-S3
ports: 14
usable_ports: 12
status: available
revisions: [V2.x]
---

# 14-port board

The larger prototyping-line board. Runs your firmware and carries up to twelve
modules.

## Overview

An ESP32-S3 with fourteen numbered ports arranged in three columns. Twelve are
available for modules; two are reserved for USB and reset. Programming happens
over USB through a USB-C module.

Choose this over the 8-port when a project needs more than six modules, more
than two double modules, or physical spread — four corner ports suit a vehicle
with a motor at each wheel.

## Specifications

| | |
|---|---|
| Microcontroller | ESP32-S3-WROOM-1 (N8R2) |
| Flash | 8 MB |
| PSRAM | 2 MB (quad SPI) |
| RAM | 512 KB |
| Total ports | 14 |
| Usable ports | 12 (8 and 12 reserved) |
| Wireless | WiFi, Bluetooth 5.0 LE |
| USB | USB OTG |

PSRAM is only switched on when the firmware is built with:

```ini
board = esp32-s3-devkitc-1
board_build.arduino.memory_type = qio_qspi
build_flags = -DBOARD_HAS_PSRAM ...
```

### Power

| Rail | Voltage | Max current |
|---|---|---|
| HV | 12 V | 2000 mA |
| 5 V | 5 V | 1000 mA |
| 3.3 V | 3.3 V | 500 mA |

Rails are shared across all ports. Budget the total draw of everything placed —
see [power.md](../../../concepts/power.md).

## Port arrangement

The board is portrait. Port 7 is top-middle, port 8 (USB-C) is bottom-middle.

```
              ▲ top
   [ 1 ]   [ 7 ]   [  9 ]
   [ 2 ]           [ 10 ]
   [ 3 ]           [ 11 ]
   [ 4 ]           [ 12 ]  ← Reset (reserved)
   [ 5 ]           [ 13 ]
   [ 6 ]   [ 8 ]   [ 14 ]
           USB-C
        (reserved)
```

Module bodies extend outward from the board edge: left-column modules stick out
left, right-column modules right, port 7 upward.

| Position | Ports |
|---|---|
| Left column, top→bottom | 1, 2, 3, 4, 5, 6 |
| Middle column | 7 (top), 8 (bottom, reserved) |
| Right column, top→bottom | 9, 10, 11, 12 (reserved), 13, 14 |
| Top edge | 1, 7, 9 |
| Bottom edge | 6, 14 |
| Corners | top-left 1, top-right 9, bottom-left 6, bottom-right 14 |

**Port 7 has no adjacent slot.** It sits alone in the middle column, which makes
it the natural home for a single central component — a main display, a primary
sensor, an IMU.

## Pinout

Every port carries the standard six pins. Pins 1-4 are identical on every port:
HV, 5 V, 3.3 V, ground. Only the data lines differ.

| Port | Data A | Data B | Interfaces |
|---|---|---|---|
| 1 | GPIO 9 | GPIO 8 | I²C, digital, GPIO, analog |
| 2 | GPIO 5 | GPIO 4 | I²C, digital, GPIO, analog |
| 3 | GPIO 17 | GPIO 18 | I²C, digital, GPIO, UART |
| 4 | GPIO 16 | GPIO 15 | I²C, digital, GPIO, UART |
| 5 | GPIO 11 | GPIO 10 | I²C, digital, GPIO, analog |
| 6 | GPIO 13 | GPIO 12 | I²C, digital, GPIO, analog |
| 7 | GPIO 6 | GPIO 7 | I²C, digital, GPIO, analog |
| 8 | *reserved — USB* | *reserved — USB* | power only |
| 9 | GPIO 40 | GPIO 41 | I²C, digital, GPIO |
| 10 | GPIO 1 | GPIO 2 | I²C, digital, GPIO, analog |
| 11 | GPIO 43 | GPIO 44 | I²C, digital, GPIO |
| 12 | *reserved — Enable / Boot* | *reserved* | power only |
| 13 | GPIO 39 | GPIO 38 | I²C, digital, GPIO |
| 14 | GPIO 36 | GPIO 35 | I²C, digital, GPIO |

## Reserved ports

**Port 8 — USB.** Data lines carry USB. This is where the USB-C module goes, and
how the board is programmed.

**Port 12 — Reset.** Data line A is Enable, data line B is Boot.

Both keep working power pins, so a power-only module can occupy either safely.
Neither can host a module that needs data.

## Adjacent port pairs

Multi-port modules must span physically adjacent ports. On this board:

| Span | Valid combinations |
|---|---|
| Two ports | `[1,2] [2,3] [3,4] [4,5] [5,6]` · `[9,10] [10,11]` · `[13,14]` |
| Three ports | `[1,2,3] [2,3,4] [3,4,5] [4,5,6]` · `[9,10,11]` |

Two things to note. **Port 12 breaks the right column** — 11 and 13 are not
adjacent despite the consecutive numbering. **Port 7 pairs with nothing**, being
alone in its column.

Up to five non-overlapping double modules fit.

## Onboard features

**Rail monitoring.** Both supply rails can be checked in firmware through
resistor dividers. High means present, low means absent.

| Rail | GPIO |
|---|---|
| 5 V status | 48 |
| 12 V status | 47 |

Useful for detecting an undersized or disconnected supply before a brownout
corrupts something.

**Status LED.** A single NeoPixel on GPIO 42.

**External storage.** An HX24LC512 64 KB persistent EEPROM on a dedicated I²C
bus — SCL on GPIO 14, SDA on GPIO 21, address `0x50`. Independent of the ports,
so it costs no module slot.

## Constraints

**One module per port.** No sharing, no splitting.

**Port 11 shares GPIO 43/44 with UART0 TX/RX.** Prefer other ports where
possible. Digital only — no ADC.

**Hardware I²C is limited.** The ESP32-S3 has two I²C controllers against twelve
usable ports, so most I²C modules run bit-banged software I²C. That is fine at
sensor speeds. Reserve the hardware controllers for modules that need
throughput. See [port-contract.md](../../../concepts/port-contract.md).

**UART is available on ports 3 and 4 only.**

**Analog input is not universal.** Ports 9, 11, 13, and 14 are digital only.

## CAD

[`cad/14_port.step`](cad/14_port.step) — STEP (AP214), 14.4 MB.

The full board with connectors. Use it to check module clearances, plan an enclosure, or verify that a module's body has room to extend past the board edge. Exported from the source CAD as `Motherboard_14_Pos.step`.

## See also

- [8_port.md](8_port.md) — the smaller board
- [port-contract.md](../../../concepts/port-contract.md) — what the six pins mean
- [power.md](../../../concepts/power.md) — budgeting the rails
- [../../../INDEX.md](../../../INDEX.md) — modules that plug into this
