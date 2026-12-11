---
visibility: internal
id: usbc
category: power
size: 1
status: passive
revisions: [V1.x, V2.1+]
---

# USB-C

Powers the board and carries USB for programming.

## Overview

The module that connects a board to a computer. It takes 5 V from a USB-C cable,
supplies both the 5 V and 3.3 V rails, and passes USB data through so the board
can be flashed and can speak serial.

Almost every project needs one. It plugs into the port marked USB — port 8 on
the 14-port board — whose data lines are reserved for exactly this.

**This module sources power rather than consuming it.** Pins 2 and 3 are
outputs, feeding the board's shared rails through the port it occupies.

## Specifications

| | |
|---|---|
| Connector | USB-C |
| USB version | 2.0 |
| Role | Power sink (5.1 kΩ pull-downs on CC1/CC2) |
| Outputs | 5 V and 3.3 V to the board rails |
| Onboard regulator | 5 V → 3.3 V step-down, up to 500 mA |
| Ports occupied | 1 (a USB-reserved port) |

The 5.1 kΩ pull-downs on the CC lines identify the board as a sink, which is
what makes a USB-C source willing to supply it.

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | **output** | 5 V to the board |
| 3 | 3.3V | **output** | 3.3 V to the board |
| 4 | GND | — | ground |
| 5 | Data A | bidirectional | USB D− |
| 6 | Data B | bidirectional | USB D+ |

## Revisions

V1.x and V2.1+ are electrically identical in pinout, role, and regulator rating.

## Usage notes

**Use a data-capable cable.** Many USB-C cables carry power only. With one of
those the board powers up normally and simply never appears as a serial device —
no error, no indication. This is the most common cause of "the board won't
flash".

**The 3.3 V regulator is rated for 500 mA.** The board's own 3.3 V budget is the
same figure, so a project loading the 3.3 V rail heavily is limited by this
module. Modules drawing from 5 V or HV do not count against it.

**It must go in a USB port.** On the 14-port board that is port 8. A general port
has no USB routing on its data lines, so the module would supply power but no
data connection.

**Powering from USB alone limits total current.** A standard USB-C source
supplies less than the board's 12 V rail can theoretically pass. Projects with a
motor or LED grid at full output may need a separate supply through a converter
module.

## CAD

[`cad/usbc.step`](cad/usbc.step) — STEP (AP214), 342 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node USBC.step`.

## See also

- [compiling-and-uploading.md](../../../software/compiling-and-uploading.md) — flashing over USB
- [connecting-your-device.md](../../../software/connecting-your-device.md) — USB-Serial transport
- [power.md](../../../concepts/power.md) — modules that source power
- [14_port.md](../boards/14_port.md) — which port is the USB port
