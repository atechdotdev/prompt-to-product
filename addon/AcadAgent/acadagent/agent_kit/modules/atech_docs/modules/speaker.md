---
visibility: internal
id: speaker
category: audio
size: 2
status: available
revisions: [V2.x]
---

# Speaker

An amplified speaker for tones, melodies, and streamed audio.

## Overview

A MAX98357A Class D amplifier driving an 8 Ω 2 W speaker over I²S. Plays
generated tones and melodies directly, and can play MP3 or WAV files streamed
from a host — the decoding happens on the host, so the device needs no decoder.

Reach for it for feedback sounds, alarms, music, and anything where a visual
indicator is not enough. Pairs naturally with the button and the sensors for
confirmation and alert tones.

## Specifications

| | |
|---|---|
| Amplifier | MAX98357A, Class D |
| Speaker | 8 Ω, 2 W |
| Rated output | 3 W |
| Interface | I²S |
| Streamed audio format | 16 kHz mono, 16-bit PCM |
| Ports occupied | 2 (adjacent pair) |
| Supply | 3.3 V |
| Peak current | 200 mA |

## Ports and pinout

**Port 1**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | input | LRCLK, left/right clock |
| 6 | Data B | input | BCLK, bit clock |

**Port 2**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 7 | HV | — | not connected |
| 8 | 5V | — | not connected |
| 9 | 3.3V | input | supply |
| 10 | GND | — | ground |
| 11 | Data A | — | not connected |
| 12 | Data B | input | DIN, audio data |

## Firmware API

**Class** `Speaker` — `speaker.h`

Source: [speaker.h](../../../firmware/esp32/modules/speaker.h) · [speaker.cpp](../../../firmware/esp32/modules/speaker.cpp)

| Method | Description |
|---|---|
| `begin()` | Initialise |
| `playTone(freq, ms)` | One frequency for `ms`, then auto-stop |
| `playNote(freq, ms)` | One note with a gap after — queues, for melodies |
| `playChord(freqs[], n, ms)` | Up to 6 simultaneous frequencies |
| `playRTTTL(str)` | Play an RTTTL melody string, non-blocking |
| `rest(ms)` | Silence |
| `stop()` | Stop immediately and clear the queue |
| `setVolume(float)` | 0.0-1.0 |
| `writeSamples(buf, n)` | Raw 16-bit mono PCM — for microphone passthrough |
| `playPCM(base64)` | A chunk of streamed PCM from the host |

Note constants `NOTE_C4` … `NOTE_B5` are available as globals, plus
`NOTE_REST` (0).

## Host API

Actions accepted from a connected app: `play_tone`, `play_note`, `play_chord`,
`play_pcm`, `set_volume`, `stop`. No events.

## Usage notes

**Prefer short melodies over bare tones.** Almost every feedback sound — jump,
click, hit, success, error, threshold crossed — should be a 2-4 note sequence
via `playNote()`, not a single `playTone()`. A sustained bare tone is the most
common cause of "annoying high-pitched noise" complaints.

```cpp
// success
speaker.playNote(NOTE_C5, 90);
speaker.playNote(NOTE_E5, 90);
speaker.playNote(NOTE_G5, 120);

// error
speaker.playNote(NOTE_E4, 120);
speaker.playNote(NOTE_C4, 180);
```

**`playNote()` auto-queues, FIFO, depth 16.** Back-to-back calls play as a real
melody with no `vTaskDelay()` between them. Use `NOTE_REST` for a pause.

**`playTone()` is non-blocking and resets on each call.** A duration of 0 or less
means "play until `stop()`" — only for sustained sweeps or held notes, never as
one-shot feedback.

**Stacking `playTone()` calls does not make a chord.** Each overwrites the last,
so only the final frequency is heard. Use `playChord()` for simultaneous notes.

**Stay in `NOTE_C4`-`NOTE_B5`** (roughly 260-990 Hz). Above `NOTE_C6` gets
piercing, and raw frequencies above 2000 Hz should never be passed to
`playTone()`. Pick one scale — C major or A minor — rather than arbitrary Hz
values.

**File playback is host-decoded.** The browser or app decodes the MP3, resamples
to 16 kHz mono, and streams `play_pcm` chunks. Firmware just forwards each chunk
to the I²S output. There is no on-device decoder, so the device cannot play a
file by itself.

## Examples

### Feedback on a button press

```cpp
button.update();

if (button.wasPressed()) {
    speaker.playNote(NOTE_C5, 80);
    speaker.playNote(NOTE_G5, 100);       // queues automatically
}
```

### Threshold alarm

```cpp
static bool alarming = false;

if (!alarming && scd.readCO2() > 1500) {
    alarming = true;
    speaker.playRTTTL("alert:d=8,o=5,b=160:c6,a,c6,a");
} else if (alarming && scd.readCO2() < 1300) {
    alarming = false;                     // hysteresis stops chattering
}
```

### Chord

```cpp
int triad[] = {NOTE_C5, NOTE_E5, NOTE_G5};
speaker.playChord(triad, 3, 400);
```

## CAD

[`cad/speaker.step`](cad/speaker.step) — STEP (AP214), 757 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_Speaker.step`.

## See also

- [microphone.md](microphone.md) — record and play back through `writeSamples()`
- [talking-to-your-device.md](../../../software/talking-to-your-device.md) — streaming audio from a host
- [power.md](../../../concepts/power.md) — 200 mA peak
