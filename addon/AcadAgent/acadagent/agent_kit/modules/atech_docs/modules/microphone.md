---
visibility: internal
id: microphone
category: audio
size: 2
status: available
revisions: [V1.0, V2.0]
---

# Microphone

A MEMS microphone for sound level detection and audio recording.

## Overview

An ICS-43434 digital MEMS microphone on I²S, sampling 24-bit audio at 16 kHz. It
reports a running sound level for simple "is it loud" logic, and can record up
to about ten seconds into memory for playback.

Reach for it for clap and knock detection, ambient noise monitoring, voice
activity, and record-and-replay projects. Pairs directly with the
[speaker](speaker.md), which can play its recordings back.

## Specifications

| | |
|---|---|
| Microphone | ICS-43434 MEMS |
| Resolution | 24-bit |
| Sample rate | 16 kHz |
| Interface | I²S |
| Max recording | ~10 seconds (heap buffer) |
| Ports occupied | 2 (adjacent pair) |
| Supply | 3.3 V |
| Peak current | 5 mA |

## Ports and pinout

**Port 1**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | input | LR, left/right channel select |
| 6 | Data B | input | WS, word select |

**Port 2**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 7 | HV | — | not connected |
| 8 | 5V | — | not connected |
| 9 | 3.3V | input | supply |
| 10 | GND | — | ground |
| 11 | Data A | input | SCK, serial clock |
| 12 | Data B | input | SD, serial data |

## Firmware API

**Class** `Microphone` — `microphone.h`

Source: [microphone.h](../../../firmware/esp32/modules/microphone.h) · [microphone.cpp](../../../firmware/esp32/modules/microphone.cpp)

| Method | Returns | Description |
|---|---|---|
| `begin()` | `void` | Initialise |
| `getSoundLevel()` | `int` | RMS level, 0-32767 |
| `isSoundDetected(threshold)` | `bool` | Level exceeds threshold. Default 500 |
| `getPeakAmplitude()` | `int` | Peak since last read — **resets on read** |
| `getSamples(buf, n)` | `void` | Copy raw samples into a buffer |
| `startRecording()` | `void` | Begin recording to heap |
| `stopRecording()` | `void` | Stop recording |
| `isRecording()` | `bool` | Currently recording |
| `getRecording()` | `const int16_t*` | Pointer to the recorded buffer |
| `getRecordingLength()` | `size_t` | Number of recorded samples |
| `setChannel(bool right)` | `void` | Select left or right channel |

## Host API

Events emitted to a connected app: `sound_level`, `sound_detected`. No actions.

## Usage notes

**`getRecording()` returns a const pointer.** Assign it as const or it will not
compile:

```cpp
const int16_t* buf = mic.getRecording();     // correct
int16_t* buf = mic.getRecording();           // will not compile
```

**`getPeakAmplitude()` resets when read.** That makes it right for clap and beat
detection — each read gives the peak since the last one — and wrong for a
continuous level display. Use `getSoundLevel()` for that.

**Do not call `getSoundLevel()` in a tight loop.** Sample periodically, every 20
to 50 ms. Polling faster gains nothing and wastes the task.

**Recording is bounded by heap.** About ten seconds at 16 kHz. A project already
using a display buffer and a network stack has less headroom — check
`getRecordingLength()` rather than assuming the full duration was captured.

**Sound level is relative, not calibrated.** The 0-32767 range is raw RMS, not
decibels. Pick thresholds by testing in the environment the device will actually
sit in.

## Examples

### Clap detection

Inside the task loop:

```cpp
if (mic.getPeakAmplitude() > 8000) {
    lightsOn = !lightsOn;
    grid.setAll(lightsOn ? 255 : 0, lightsOn ? 255 : 0, lightsOn ? 255 : 0);
    grid.show();
}
```

`getPeakAmplitude()` rather than `getSoundLevel()` — a clap is a spike, and the
self-resetting peak catches it even between polls.

### Level meter

```cpp
if (millis() - lastSample >= 40) {
    lastSample = millis();

    int level = mic.getSoundLevel();
    int rows  = map(level, 0, 20000, 0, 3);

    grid.clear();
    for (int r = 0; r < rows; r++) grid.setRow(2 - r, 0, 200, 255);
    grid.show();
}
```

### Record and play back

```cpp
button.update();

if (button.wasPressed() && !mic.isRecording()) {
    mic.startRecording();
    recStart = millis();
}

if (mic.isRecording() && millis() - recStart > 3000) {
    mic.stopRecording();
    const int16_t* buf = mic.getRecording();
    speaker.writeSamples(buf, mic.getRecordingLength());
}
```

Both modules are double-width, so this project alone occupies four ports — it
does not fit on the 8-port board alongside much else.

## CAD

[`cad/microphone.step`](cad/microphone.step) — STEP (AP214), 555 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Microphone.step`.

## See also

- [speaker.md](speaker.md) — plays recordings back via `writeSamples()`
- [program-structure.md](../../../software/program-structure.md) — sampling on a timer
- [8_port.md](../boards/8_port.md) — port budget for two double modules
