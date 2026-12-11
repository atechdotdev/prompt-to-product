---
visibility: internal
id: micro_sd_card
category: storage
size: 2
status: available
revisions: [V2.0]
---

# microSD Card

Removable storage on an SPI bus.

## Overview

A microSD socket wired as an SPI slave. Gives a project persistent, removable
storage measured in gigabytes rather than the board's 8 MB of flash.

The natural fit for data logging, storing audio or images, and any project that
needs to record more than fits in memory or wants data readable on a computer
afterwards.

## Specifications

| | |
|---|---|
| Media | microSD, FAT16 / FAT32 |
| Interface | SPI, hardware host |
| Clock | 20 MHz default, falls back to 10 / 4 / 1 MHz |
| Ports occupied | 2 (adjacent pair) |
| Supply | 3.3 V |
| Current | ~100 mA peak during a write, ~0.5 mA idle |

## Ports and pinout

**Port 1**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | input | CS, chip select |
| 6 | Data B | input | SCLK, serial clock |

**Port 2**

| Pin | Line | Direction | Function |
|---|---|---|---|
| 7 | HV | — | not connected |
| 8 | 5V | — | not connected |
| 9 | 3.3V | input | supply |
| 10 | GND | — | ground |
| 11 | Data A | input | MOSI |
| 12 | Data B | **output** | MISO |

Pin 12 is the only output — the card driving data back to the microcontroller.

## Revisions

**V2.0** — current. The only revision.

## Firmware API

`modules/micro_sd_card.h` — class `MicroSDCard`.

```cpp
MicroSDCard sd_card_1(csPin, sclkPin, mosiPin, misoPin);
```

Pin order is physical port order: first port Data A, first port Data B, second
port Data A, second port Data B — so the arguments read straight off the board
doc's port table.

### Lifecycle

| Method | Does |
|---|---|
| `bool begin(uint32_t frequencyHz = 20000000)` | Start the bus and mount. Retries at 10/4/1 MHz, then with the port pair order reversed, before failing |
| `bool pinsWereReversed()` | True if `begin()` only mounted with the port pairs swapped |
| `void end()` | Flush the logger, unmount, release the bus |
| `bool remount()` | Unmount and mount again — after a card swap |
| `bool isMounted()` | True when the card is ready |
| `void setSpiHost(uint8_t host)` | Preferred host, HSPI by default. Before `begin()`. Only a preference — see the SPI note below |

### Card information

| Method | Returns |
|---|---|
| `const char* cardType()` | `"SD"`, `"SDHC"`, `"MMC"`, `"UNKNOWN"`, or `"NONE"` |
| `uint64_t cardSizeBytes()` | Total capacity |
| `uint64_t usedBytes()` | Space used by files |
| `uint64_t freeBytes()` | Space remaining |

### Reading and writing

| Method | Does |
|---|---|
| `bool writeFile(path, data)` | Write text or `String`, replacing the file |
| `bool writeFile(path, const uint8_t* data, size_t len)` | Write raw bytes |
| `bool writeAt(path, offset, const uint8_t* data, size_t len)` | Overwrite bytes in place in an existing file, without truncating |
| `bool appendFile(path, data)` | Append without a newline |
| `bool appendLine(path, line)` | Append a line plus a newline |
| `String readFile(path)` | Whole file as text — empty if missing |
| `size_t readFile(path, uint8_t* buf, size_t maxLen)` | Whole file into a buffer |
| `size_t readBytes(path, offset, buf, len)` | A window of a large file. Keeps the file open between sequential calls |
| `String readLine(path, lineIndex)` | One 0-based line, terminator stripped |
| `uint32_t countLines(path)` | Lines in a file |

`readFile()` returning an empty `String` means either an empty file or a missing
one. Call `exists()` first where the difference matters.

### Filesystem

`exists(path)`, `remove(path)`, `rename(from, to)`, `fileSize(path)`,
`mkdir(path)`, `rmdir(path)`,
`listDir(path, String* names, int32_t* sizes, int maxEntries)` — sizes are `-1`
for a directory — plus an overload with a `bool* isDir` array before
`maxEntries` that flags folders explicitly, and `listDirJson(path)`, which
returns a directory as a JSON array ready to post to an app.

For browsing folders, the static helpers `pathJoin(base, name, out, outSize)` —
`"/logs"` + `"a.csv"` → `"/logs/a.csv"` — and `pathUp(path)` — `"/logs/2024"` →
`"/logs"`, in place — save hand-written string handling. Both come from
[atech_paths.h](../../../firmware/esp32/modules/atech_paths.h).

`writeAt()` exists for formats that can only fill in a header once the body is
written. The case it was added for is
[avi_recorder.h](../../../firmware/esp32/modules/avi_recorder.h), which records
MJPEG video from the [camera](camera.md) straight to the card.

### Search

| Method | Does |
|---|---|
| `static bool matchGlob(pattern, name)` | Glob match — `*` and `?`, case-insensitive |
| `int find(root, pattern, String* paths, int32_t* sizes, maxResults, maxDepth = 8)` | Recursive name search, collected into arrays |
| `int find(root, pattern, FindCallback cb, ctx, maxResults, maxDepth)` | Same walk, reporting each match to a callback |
| `String findJson(root, pattern, maxResults, maxDepth)` | Matches as a JSON array of `{path, size}` |
| `bool fileContains(path, needle)` | Streaming, binary-safe content check |
| `int grepFile(path, needle, String* lines, maxLines)` | Matching lines of a text file |
| `void setSearchBudget(maxDirs)` | Directories one search may open. Default 256 |
| `bool searchTruncated()` | Last search stopped on a limit — there may be more |

The walk is **breadth-first, holding one directory handle at a time**. A card is
mounted with room for only five open files, so a recursive descent would run out
of handles five levels down. It releases the card lock and yields between
directories, so the logger keeps writing while a search runs, and it feeds the
watchdog if the calling task subscribed to it.

Bounded on three axes — `maxResults`, `maxDepth`, and the directory budget.
Hitting any of them ends the search and sets `searchTruncated()`; treat that as
"narrow the pattern", not "no more matches".

`fileContains()` streams through a 256-byte window carrying the tail of each
chunk into the next, so it matches a needle straddling a chunk boundary and
works on files far larger than RAM. It is binary-safe and case-sensitive —
unlike `matchGlob()`, which is case-insensitive because FAT filenames are.

### Background logging

The pattern this module's usage notes call for: storage gets its own task, so a
40 ms card write never lands in the middle of a control loop.

| Method | Does |
|---|---|
| `bool beginLogger(path, queueDepth = 32, flushIntervalMs = 2000)` | Start the writer task |
| `bool logLine(line)` | Queue a line — never blocks |
| `bool logPrintf(fmt, ...)` | printf-style `logLine()` |
| `bool flushLog()` | Write everything queued now. Blocks |
| `uint32_t droppedLines()` | Lines lost to a full queue — should stay 0 |
| `uint32_t writtenLines()` | Lines committed to the card |
| `void endLogger()` | Stop the task after a final flush |

Lines longer than `LOG_LINE_MAX` (128 bytes) are truncated, not dropped.

## Host API

Events an app receives:

| Key | Type | Meaning |
|---|---|---|
| `sd_file` | string | Contents of the file named by the last `sd_read` |
| `sd_list` | string | Directory listing as a JSON array |
| `sd_status` | state | `ready`, `no_card`, `written`, `write_failed`, `deleted`, `delete_failed`, `not_found`, `bad_request` |
| `sd_find` | string | Search results, JSON array of `{path, size}` |
| `sd_grep` | string | Matching lines, JSON array of strings |
| `sd_free_kb` | int | Free space in KB |
| `sd_used_kb` | int | Used space in KB |
| `sd_card_type` | string | `SD`, `SDHC`, `MMC`, `UNKNOWN`, `NONE` |

Actions an app can send:

| Action | Value | Does |
|---|---|---|
| `sd_write` | `{"path":…,"data":…}` | Replace a file's contents |
| `sd_append` | `{"path":…,"data":…}` | Append a line |
| `sd_read` | path string | Read a file back as `sd_file` |
| `sd_list` | path string | List a directory as `sd_list` |
| `sd_delete` | path string | Delete a file |
| `sd_find` | `{"root":…,"pattern":…,"contains":…}` | Search by name glob, optionally by content |
| `sd_grep` | `{"path":…,"text":…}` | Matching lines of one text file |
| `sd_info` | null | Post card type and space |
| `sd_remount` | null | Remount after a card swap |

## Usage notes

**The card needs a hardware SPI host.** Bit-banging SPI at card speeds is too
slow, so this module takes one of the board's two hardware SPI hosts from the
shared registry in [atech_spi_hosts.h](../../../firmware/esp32/modules/atech_spi_hosts.h).
Generated `setup()` calls `atech::reserveSpiHosts(n)` for the card and any
[camera](camera.md) before any screen starts, and a screen that finds no host
left falls back to software SPI — slower, but it draws the same. So a screen,
a camera and a card together work. What does not work is more than two modules
that *require* hardware SPI: two cameras and a card is still a conflict, and
the platform's configurator rejects it.

**One card per board.** The ESP32 Arduino core exposes a single global `SD`
object, so only one filesystem can be mounted. A second `MicroSDCard` instance
refuses to mount and says so, rather than quietly stealing the first one's
filesystem.

**Cards need to be FAT-formatted.** exFAT is not supported by the standard
Arduino SD library, and cards of 64 GB and up usually ship exFAT from the
factory. Reformat as FAT32 before first use.

**Writes are slow and blocking.** A card write can take tens of milliseconds and
occasionally much longer when the card does internal housekeeping. Doing that
inline in a task will stall everything else in it — use `beginLogger()` and
`logLine()` for anything periodic, which is exactly the buffer-and-flush pattern
done for you on a task pinned to core 0.

**The port pair order is probed, not assumed.** Which of the card's two
connectors lands on the lower-numbered board port depends on the module's own
layout. Measured on a 14-port board at ports 3+4, the card mounts on the pins in
the reverse of the order the platform's pin resolver produces, while the camera
matches it. `begin()` therefore tries the pins as given and then reversed; a
card either mounts or it does not, so the probe is unambiguous.
`pinsWereReversed()` reports which order won.

**A missing card is not a boot failure.** `begin()` returns false and leaves the
object usable. Carry on and offer `remount()`; the user may simply not have
inserted a card yet.

**`readFile()` loads the whole file into RAM.** The board has 512 KB and the
card holds gigabytes. Use `readBytes()` past a few tens of KB.

**Mount failures are usually one of three things**, in order of likelihood: the
card is exFAT, the module does not span two adjacent ports, or the card wants a
slower clock — the driver already retries down to 1 MHz for the third, and in
both port orders.

## Examples

**Log a sensor without stalling the loop**

```cpp
MicroSDCard sd_card_1(40, 41, 1, 2);      // ports 9 and 10, 14-port board

void setup() {
    if (sd_card_1.begin()) {
        sd_card_1.writeFile("/log.csv", "millis,temp\n");
        sd_card_1.beginLogger("/log.csv");
    }
}

// in mainTask, every second — queues and returns, never blocks
sd_card_1.logPrintf("%lu,%.1f", millis(), aht20_1.readTemperature());
```

**Find every log on the card**

```cpp
String  paths[16];
int32_t sizes[16];
int n = sd_card_1.find("/", "*.csv", paths, sizes, 16);
for (int i = 0; i < n; i++) Serial.printf("%s (%ld bytes)\n", paths[i].c_str(), sizes[i]);
if (sd_card_1.searchTruncated()) Serial.println("more matches exist — narrow the pattern");
```

**Find recordings that contain a marker**

```cpp
// Two passes: name match first, then content. Checking content inside the walk
// would nest file handles against the mount's budget of five.
int n = sd_card_1.find("/audio", "*.wav", paths, nullptr, 16);
for (int i = 0; i < n; i++) {
    if (sd_card_1.fileContains(paths[i].c_str(), "MARKER")) Serial.println(paths[i]);
}
```

**Read a config file at boot**

```cpp
if (sd_card_1.exists("/config.txt")) {
    String cfg = sd_card_1.readFile("/config.txt");
    Serial.println(cfg);
}
```

**Stream a large file in chunks**

```cpp
uint8_t buf[512];
uint32_t offset = 0;
size_t n;
while ((n = sd_card_1.readBytes("/audio.raw", offset, buf, sizeof(buf))) > 0) {
    speaker_1.playPCM(buf, n);
    offset += n;
}
```

## See also

- [port-contract.md](../../../concepts/port-contract.md) — hardware peripherals are the scarce resource
- [screen.md](screen.md), [big_screen.md](big_screen.md), [camera.md](camera.md) — the other SPI modules
- [program-structure.md](../../../software/program-structure.md) — keeping slow work off the main task
