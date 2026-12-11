---
visibility: internal
id: ov5640_camera
category: camera
size: 2
status: available
revisions: [unmarked]
---

# Camera

An OV5640 image sensor that hands the board finished JPEG frames.

## Overview

A camera whose sensor never talks to the board directly. The OV5640's parallel
(DVP) interface needs 12 or more pins, which no two-line Atech port can carry,
so the module carries its own ESP32-S3 co-processor. The co-processor drives
the sensor, JPEG-encodes every frame on board, and passes the compressed bytes
over a 4-wire SPI link on which the board is the master.

A frame therefore arrives already encoded. There is no pixel processing, colour
conversion, or sensor register work to do on the board: you ask for a frame and
get JPEG bytes, ready to send to an app, write to a card, or draw on a screen.

Reach for it for photo capture, live video to a dashboard, time-lapse, and
recording clips to a microSD card.

Named `camera` in the docs, `ov5640_camera` in the platform, and `AtechCamera`
in firmware. They are all the same module.

## Specifications

| | |
|---|---|
| Sensor | OV5640, JPEG output |
| Encoding | On the module, by its own ESP32-S3 co-processor |
| Resolutions | 160 × 120 (QQVGA) up to 1280 × 720 (HD) |
| JPEG quality | 0–63, **lower is better**, default 12 |
| Interface | SPI, hardware host, 10 MHz |
| Ports occupied | 2 (adjacent pair) |
| Supply | 3.3 V only |
| Current | ~250 mA while capturing |

## Ports and pinout

A double module spanning two adjacent ports.

**Port 1**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | **output** | MISO: module to board |
| 6 | Data B | input | MOSI: board to module |

**Port 2**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 7 | HV | — | not connected |
| 8 | 5V | — | not connected |
| 9 | 3.3V | input | supply |
| 10 | GND | — | ground |
| 11 | Data A | input | SCLK: serial clock |
| 12 | Data B | input | CS: chip select |

Pin 5 is the only output, carrying the frame data back to the board.

## Revisions

One revision so far. The sources do not record its version marking.

## Firmware API

**Class** `AtechCamera`, in `atech_camera.h`

Source: [atech_camera.h](../../../firmware/esp32/modules/atech_camera.h) ·
[atech_camera.cpp](../../../firmware/esp32/modules/atech_camera.cpp) ·
[atech_cam_link.h](../../../firmware/esp32/modules/atech_cam_link.h) (the SPI
link protocol shared with the module's co-processor)

```cpp
AtechCamera camera_1(misoPin, mosiPin, sclkPin, csPin);
```

The arguments follow physical port order: first port Data A, first port Data B,
second port Data A, second port Data B. You can read them straight off the board
doc's port table.

### Lifecycle

| Method | Does |
|---|---|
| `bool begin()` | Start the SPI link and handshake. False if the module does not answer or its protocol version differs |
| `bool reconnect()` | Handshake again after the module was unplugged or reset |
| `bool isReady()` | True once `begin()` has handshaken |
| `void setSpiHost(uint8_t host)` | A preference only. `begin()` takes whichever hardware host is free |

`begin()` is safe with the module unplugged. It returns false and leaves the
object usable. Every other call returns a failure value until a handshake
succeeds.

### Configuration

| Method | Does |
|---|---|
| `bool setResolution(uint8_t res)` | One of the `ATECH_CAM_RES_*` constants below. Takes effect on the next capture |
| `bool setQuality(uint8_t quality)` | JPEG quality 0–63, **lower is better**. Default 12 |

| Constant | Size |
|---|---|
| `ATECH_CAM_RES_QQVGA` | 160 × 120 |
| `ATECH_CAM_RES_QVGA` | 320 × 240 |
| `ATECH_CAM_RES_VGA` | 640 × 480 |
| `ATECH_CAM_RES_SVGA` | 800 × 600 |
| `ATECH_CAM_RES_XGA` | 1024 × 768 |
| `ATECH_CAM_RES_HD` | 1280 × 720 |

### Capture

| Method | Returns |
|---|---|
| `bool capture(uint32_t timeoutMs = 2000)` | True when a complete, CRC-checked frame is in the buffer. **Blocking** |
| `const uint8_t* frameData()` | JPEG bytes of the last capture, `nullptr` if none. Valid until the next `capture()` |
| `uint32_t frameLength()` | Size of the last capture in bytes, 0 if none |
| `uint32_t captureMillis()` | How long the last `capture()` took, wire time included |
| `uint32_t frameCount()` | Frames captured since `begin()` |

### Continuous capture

| Method | Does |
|---|---|
| `bool startStream()` | Module keeps refreshing its held frame, so `capture()` skips the exposure wait |
| `bool stopStream()` | Stop continuous capture |
| `bool isStreaming()` | True while the module reports streaming |

### Diagnostics

| Method | Returns |
|---|---|
| `const char* statusText()` | `idle`, `frame_ready`, `capturing`, `no_sensor`, `error`, `bad_command`, or `unknown` |
| `uint8_t lastStatus()` | The same, as an `ATECH_CAM_ST_*` code |
| `uint32_t retryCount()` | Chunks that failed CRC and were re-requested since `begin()` |

There is no `cameraStatus()`. The state string comes from `statusText()`.

### Sending frames to an app

Both transports have the same call, so generated code is identical on either:

```cpp
wifi.sendCameraFrame(camera_1.frameData(), camera_1.frameLength(), seq);
```

- **Over WiFi**, the frame goes out as a binary WebSocket message behind a
  16-byte `ATCV` envelope, which holds the version, the frame sequence and the
  device's `millis()`. No base64 is involved.
- **Over USB-Serial**, the frame is base64-encoded into an ordinary
  `camera_frame` event, ready for an `<img src="data:image/jpeg;base64,…">`.
  Base64 adds a third to the size, and at 115200 baud a QVGA frame takes
  roughly a second. That is fine for stills and slow refreshes. Anything
  resembling live video needs WiFi.

Never put frame bytes into a plain event value. The transports own the wire
format.

### Showing frames on a screen

[`atech_image.h`](../../../firmware/esp32/modules/atech_image.h) draws JPEGs on
either screen. Never decode them by hand.

| Function | Does |
|---|---|
| `atech::drawJpeg(screen, data, len, x, y, w, h)` | Fit a JPEG in a box, keeping aspect ratio, centred |
| `atech::streamCameraTo(screen, camera, x, y, w, h, fps = 15)` | Live preview. Call every loop: starts streaming, captures, draws, and calls `display()`, rate-limited to `fps` |
| `atech::jpegSize(data, len, w, h)` | Read a JPEG's dimensions without decoding it |

The functions accept baseline JPEGs only, which is what the camera writes, and
they return false for progressive files. In canvas mode, call `display()` after
`drawJpeg()` as you would after any other drawing.

### Recording video to the microSD card

[`avi_recorder.h`](../../../firmware/esp32/modules/avi_recorder.h), class
`AviRecorder`, stores frames as Motion JPEG in an `.avi` that VLC, QuickTime and
most browsers play directly. Frames are written exactly as the camera produced
them, so recording costs almost no CPU and the only real cost is the card
write.

| Method | Does |
|---|---|
| `bool begin(sd, path, width, height, fps)` | Write a placeholder header. `width`/`height` must match the resolution, and `fps` the real capture rate |
| `bool addFrame(jpeg, length)` | Append one frame. Blocking, like any card write |
| `bool finish()` | Write the index and patch the header. **The file is not playable until this runs** |
| `static bool repair(sd, path, fps = 10)` | Rebuild header and index for a clip cut off by power loss |
| `isRecording()`, `frameCount()`, `bytesWritten()` | State |

One recording holds at most `AviRecorder::MAX_FRAMES` (600) frames, which is 60 s
at 10 fps. At that cap it stops cleanly.

## Host API

Events an app receives:

| Key | Type | Meaning |
|---|---|---|
| `camera_frame` | string | One JPEG frame. Over WiFi it arrives as a binary `ATCV` message, over USB-Serial as base64 |
| `camera_frame_bytes` | int | Size of the frame just sent, for a bitrate readout |
| `camera_status` | state | `ready`, `streaming`, `no_module`, `no_sensor`, `capturing`, `error` |

Actions an app can send:

| Action | Value | Does |
|---|---|---|
| `camera_capture` | null | Capture one frame and send it |
| `camera_stream_on` | null | Start continuous capture |
| `camera_stream_off` | null | Stop continuous capture |
| `camera_resolution` | `qqvga` … `hd` | Set resolution |
| `camera_quality` | int 0–63 | Set JPEG quality, lower is better |

Map the app's string to a constant before calling `setResolution()`. For
example, `"vga"` becomes `ATECH_CAM_RES_VGA`. The method never takes a string.

## Usage notes

**The camera needs a hardware SPI host, and the board has two.** The microSD
card needs one too, but a screen can fall back to software SPI. Hosts are
shared through [`atech_spi_hosts.h`](../../../firmware/esp32/modules/atech_spi_hosts.h),
and generated `setup()` calls `atech::reserveSpiHosts(n)`, where `n` is the
number of cameras plus cards, before any module starts:

| Combination | Result |
|---|---|
| camera + microSD | Both on hardware hosts |
| camera + screen | Both on hardware hosts, no configuration |
| camera + screen + microSD | Works. The screen runs software SPI, slower but identical |
| two cameras + microSD | **Does not fit.** Three modules need hardware hosts |

A hand-written sketch without that reservation hands out hosts in `begin()`
order. If it has a screen, call `atech::reserveSpiHosts()` before the screen's
`begin()`, or the screen may take the host the camera needs.

**`capture()` blocks.** A VGA frame takes roughly 60–120 ms end to end: the
sensor's exposure plus about 25 KB over the 10 MHz link. Larger resolutions take
longer, roughly in proportion to the frame's byte size. Drive it from a button,
a timer, an app action, or its own task, and never from a tight control loop.

**`startStream()` does not push frames at you.** It keeps the module's held
frame fresh so that `capture()` returns without waiting for an exposure. You
still call `capture()` for each frame. Use it for live views and call
`stopStream()` afterwards, because it costs power for one-shot stills.

**`setQuality()` uses the sensor's scale.** Passing 90 thinking it is a
percentage gives the worst quality available. Below about 8 the frames get large
enough to slow the link.

**`frameData()` is overwritten by the next `capture()`.** Copy the bytes, or
finish sending or writing them, before capturing again. The buffer is owned by
the driver and comes from PSRAM when the board has it.

**`no_sensor` means an unseated ribbon.** The module is alive and answering on
the link, but its sensor did not initialise. On this hardware that almost always
means the camera's flat flex cable is not seated in its connector, which the
user can fix. Report it as it is rather than as a dead module. `no_module`
(host API) or a false `begin()` means nothing answered on the link at all.

**A false `begin()` is not fatal.** Keep the rest of the program running and
offer `reconnect()`.

**Watch `retryCount()`.** It should stay at or near zero. A climbing count means
a marginal connection between the module and the board.

**The module must span two adjacent ports.** Consecutive numbers are not always
adjacent. On the 14-port board, port 12 is reserved and breaks 11 from 13.
Check the board doc's adjacent-pair table.

## Examples

**Capture on request and send to the app**

```cpp
AtechCamera camera_1(5, 4, 9, 8);          // ports 1 and 2, 14-port board

void setup() {
    if (!camera_1.begin()) Serial.println("[Camera] not answering");
    camera_1.setResolution(ATECH_CAM_RES_VGA);
}

// in the action handler
if (action == "camera_capture" && camera_1.capture()) {
    wifi.sendCameraFrame(camera_1.frameData(), camera_1.frameLength(),
                         camera_1.frameCount());
}
```

**Live preview on the Big Screen**

```cpp
// setup: camera and screen both get hardware hosts, no configuration
camera_1.setResolution(ATECH_CAM_RES_QVGA);

// every loop: rate-limited, draws, and calls display() itself
atech::streamCameraTo(screen_1, camera_1, 0, 0, screen_1.width(), screen_1.height(), 15);
```

**Record a ten-second clip to the card**

```cpp
AviRecorder rec;

camera_1.setResolution(ATECH_CAM_RES_QVGA);
camera_1.startStream();
rec.begin(&sd_card_1, "/clip_001.avi", 320, 240, 10);

uint32_t t0 = millis();
while (millis() - t0 < 10000) {
    uint32_t frameStart = millis();
    if (camera_1.capture()) rec.addFrame(camera_1.frameData(), camera_1.frameLength());
    int32_t wait = 100 - (int32_t)(millis() - frameStart);   // hold 10 fps
    if (wait > 0) vTaskDelay(pdMS_TO_TICKS(wait));
}

rec.finish();                              // without this the file will not play
camera_1.stopStream();
```

## See also

- [micro_sd_card.md](micro_sd_card.md): storage for stills and clips, and the other hardware-SPI module
- [screen.md](screen.md): the screens that can show frames
- [port-contract.md](../../../concepts/port-contract.md): why SPI needs two ports
- [talking-to-your-device.md](../../../software/talking-to-your-device.md): the event and action protocol
- [program-structure.md](../../../software/program-structure.md): keeping blocking work off the main task
