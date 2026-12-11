/**
 * @file atech_camera.cpp
 * @brief SPI master half of the Atech Camera link
 *
 * The module's ESP32-S3 cannot answer a command inside the transaction that
 * delivers it — its MISO bytes were loaded into a DMA descriptor before the
 * master started clocking. So every reply lags its request by one transaction,
 * and every reply says what it is answering and which chunk it carries.
 *
 * This driver never assumes an ordering because of that: it places payload by
 * the index the payload itself declares, and re-requests anything missing at
 * the end. Pipeline depth is the module's business, not ours.
 */

#include "atech_camera.h"
#include <string.h>
#include "esp_heap_caps.h"

// Gap between transactions, letting the module's link task hand its DMA
// descriptor back to the peripheral.
//
// This is not a safety margin, it is a hard requirement. The slave is unarmed
// from the moment a transaction completes until its task has interpreted the
// command, rebuilt the response and re-queued — and a transaction arriving in
// that window is DROPPED, not delayed: the master clocks out zeros and the
// command is never seen. Measured on real hardware at 200 us, exactly every
// other transaction was lost, which read as "the module answers STATUS forever
// and never sends a chunk".
//
// 1500 us covers the slave's worst observed turnaround. It costs little: the
// transfer itself is 3.3 ms, so the gap is ~30% on top, and a 12 KB frame
// still crosses in about 20 ms.
#define CAM_MASTER_GAP_US 1500

// Starting size of the frame buffer. Grows on demand up to CAM_FRAME_CAP_MAX.
#define CAM_FRAME_INITIAL (64u * 1024u)
#define CAM_FRAME_CAP_MAX (512u * 1024u)

// Extra READ_NEXT transactions beyond the chunk count, covering the pipeline
// lag plus the occasional dropped packet before the re-request pass.
#define CAM_READ_SLACK 8

AtechCamera::AtechCamera(int misoPin, int mosiPin, int sclkPin, int csPin)
    : _misoPin(misoPin)
    , _mosiPin(mosiPin)
    , _sclkPin(sclkPin)
    , _csPin(csPin)
    , _spiHost(FSPI)
    , _resolution(ATECH_CAM_RES_VGA)
    , _spi(nullptr)
    , _ownsSpi(false)
    , _ready(false)
    , _streaming(false)
    , _lastStatus(ATECH_CAM_ST_IDLE)
    , _frame(nullptr)
    , _frameCap(0)
    , _frameLen(0)
    , _frameValid(false)
    , _txBuf(nullptr)
    , _rxBuf(nullptr)
    , _lastCaptureMs(0)
    , _frameCount(0)
    , _retryCount(0)
{
}

AtechCamera::~AtechCamera() {
    if (_frame) heap_caps_free(_frame);
    if (_txBuf) heap_caps_free(_txBuf);
    if (_rxBuf) heap_caps_free(_rxBuf);
    if (_spi && _ownsSpi) {
        _spi->end();
        delete _spi;
    }
}

void AtechCamera::setSpiHost(uint8_t host) {
    _spiHost = host;
}

bool AtechCamera::_ensureFrameCapacity(uint32_t len) {
    if (len > CAM_FRAME_CAP_MAX) return false;
    if (_frame && _frameCap >= len) return true;

    uint32_t want = _frameCap ? _frameCap : CAM_FRAME_INITIAL;
    while (want < len) want *= 2;
    if (want > CAM_FRAME_CAP_MAX) want = CAM_FRAME_CAP_MAX;

    uint8_t* grown = (uint8_t*)heap_caps_malloc(
        want, psramFound() ? MALLOC_CAP_SPIRAM : MALLOC_CAP_8BIT);
    if (!grown) return false;

    if (_frame) heap_caps_free(_frame);
    _frame = grown;
    _frameCap = want;
    return true;
}

bool AtechCamera::begin() {
    // SPI DMA cannot reach PSRAM, so the packet buffers must be internal RAM
    // even on a board that has PSRAM for the frame.
    if (!_txBuf) _txBuf = (uint8_t*)heap_caps_malloc(ATECH_CAM_PACKET_BYTES, MALLOC_CAP_DMA);
    if (!_rxBuf) _rxBuf = (uint8_t*)heap_caps_malloc(ATECH_CAM_PACKET_BYTES, MALLOC_CAP_DMA);
    if (!_txBuf || !_rxBuf) {
        Serial.println("AtechCamera: packet buffer alloc failed");
        return false;
    }
    if (!_ensureFrameCapacity(CAM_FRAME_INITIAL)) {
        Serial.println("AtechCamera: frame buffer alloc failed");
        return false;
    }

    // The camera link needs a hardware SPI host. Take one from the shared
    // registry; setSpiHost() is a preference, honoured when that host is free.
    if (!_hostClaimed) {
        int host = atech::claimSpiHost(_spiHost);
        if (host < 0) {
            Serial.println("AtechCamera: no hardware SPI host free (at most two of "
                           "microSD + camera)");
            return false;
        }
        _spiHost = (uint8_t)host;
        _hostClaimed = true;
    }

    if (!_spi) {
        // FSPI is the same peripheral the global SPI object uses, so reuse that
        // instance rather than constructing a second owner of one bus.
        if (_spiHost == FSPI) {
            _spi = &SPI;
            _ownsSpi = false;
        } else {
            _spi = new SPIClass(_spiHost);
            _ownsSpi = true;
        }
    }

    // CS is driven by hand, not by the SPI peripheral, so pass -1 for ss.
    _spi->begin(_sclkPin, _misoPin, _mosiPin, -1);
    pinMode(_csPin, OUTPUT);
    digitalWrite(_csPin, HIGH);

    return reconnect();
}

bool AtechCamera::reconnect() {
    _ready = false;

    // The module runs its own boot sequence; a few attempts covers the case
    // where the board came up first.
    for (int attempt = 0; attempt < 10; attempt++) {
        atech_cam_rsp_t rsp;
        if (_transfer(ATECH_CAM_CMD_PING, 0, 0, &rsp)) {
            if (rsp.version != ATECH_CAM_LINK_VERSION) {
                Serial.printf("AtechCamera: link version mismatch — board speaks %d, "
                              "module speaks %d. Reflash the module.\n",
                              ATECH_CAM_LINK_VERSION, rsp.version);
                return false;
            }
            _lastStatus = rsp.status;
            _ready = true;
            _streaming = (rsp.flags & ATECH_CAM_FLAG_STREAMING) != 0;
            Serial.printf("AtechCamera: module ready (%s)\n", statusText());
            return true;
        }
        delay(50);
    }
    Serial.println("AtechCamera: no response — check the module is seated in "
                   "both ports and is running camera firmware");
    return false;
}

bool AtechCamera::_transfer(uint8_t cmd, uint32_t arg0, uint32_t arg1, atech_cam_rsp_t* out) {
    memset(_txBuf, 0, ATECH_CAM_PACKET_BYTES);
    atech_cam_cmd_t* c = (atech_cam_cmd_t*)_txBuf;
    c->magic = ATECH_CAM_MAGIC_CMD;
    c->version = ATECH_CAM_LINK_VERSION;
    c->cmd = cmd;
    c->arg0 = arg0;
    c->arg1 = arg1;
    c->crc = atech_cam_crc16(_txBuf, 12);
    c->reserved = 0;

    memset(_rxBuf, 0, ATECH_CAM_PACKET_BYTES);

    _spi->beginTransaction(SPISettings(ATECH_CAM_SPI_HZ, MSBFIRST, SPI_MODE0));
    digitalWrite(_csPin, LOW);
    _spi->transferBytes(_txBuf, _rxBuf, ATECH_CAM_PACKET_BYTES);
    digitalWrite(_csPin, HIGH);
    _spi->endTransaction();

    // Let the module re-arm before the next assertion of CS.
    delayMicroseconds(CAM_MASTER_GAP_US);

    const atech_cam_rsp_t* r = (const atech_cam_rsp_t*)_rxBuf;
    if (r->magic != ATECH_CAM_MAGIC_RSP) return false;
    if (out) memcpy(out, r, sizeof(atech_cam_rsp_t));
    return true;
}

bool AtechCamera::setResolution(uint8_t res) {
    if (!_ready) return false;
    _resolution = res;
    atech_cam_rsp_t rsp;
    bool ok = _transfer(ATECH_CAM_CMD_CONFIG, res, 0, &rsp);
    // The module drops two frames while the sensor settles into the new mode.
    if (ok) delay(120);
    return ok;
}

bool AtechCamera::setQuality(uint8_t quality) {
    if (!_ready) return false;
    atech_cam_rsp_t rsp;
    // Send the resolution we are actually on, not a hardcoded one: CONFIG sets
    // both fields, so passing VGA here would undo the caller's setResolution().
    bool ok = _transfer(ATECH_CAM_CMD_CONFIG, _resolution, quality, &rsp);
    if (ok) delay(120);
    return ok;
}

bool AtechCamera::startStream() {
    if (!_ready) return false;
    atech_cam_rsp_t rsp;
    if (!_transfer(ATECH_CAM_CMD_STREAM_ON, 0, 0, &rsp)) return false;
    _streaming = true;
    return true;
}

bool AtechCamera::stopStream() {
    if (!_ready) return false;
    atech_cam_rsp_t rsp;
    if (!_transfer(ATECH_CAM_CMD_STREAM_OFF, 0, 0, &rsp)) return false;
    _streaming = false;
    return true;
}

bool AtechCamera::_waitForFrame(uint32_t timeoutMs, uint32_t* frameLenOut) {
    uint32_t start = millis();
    while (millis() - start < timeoutMs) {
        atech_cam_rsp_t rsp;
        if (_transfer(ATECH_CAM_CMD_STATUS, 0, 0, &rsp)) {
            _lastStatus = rsp.status;
            _streaming = (rsp.flags & ATECH_CAM_FLAG_STREAMING) != 0;

            if (rsp.status == ATECH_CAM_ST_NO_SENSOR) return false;
            if (rsp.status == ATECH_CAM_ST_FRAME_READY && rsp.frame_len > 0) {
                *frameLenOut = rsp.frame_len;
                return true;
            }
        }
        delay(5);
    }
    return false;
}

bool AtechCamera::_readFrame(uint32_t frameLen, uint32_t deadlineMs) {
    const uint16_t total = atech_cam_chunk_count(frameLen);
    if (total == 0) return false;

    // One bit per chunk. A 512 KB frame is 129 chunks, so 32 bytes covers the
    // largest frame the module will hand over.
    uint8_t have[(CAM_FRAME_CAP_MAX / ATECH_CAM_CHUNK_BYTES / 8) + 2];
    memset(have, 0, sizeof(have));
    uint16_t received = 0;

    // Position the module's cursor. Its answer to READ_AT already carries the
    // chunk, so the sequential run starts from this transaction.
    atech_cam_rsp_t rsp;
    _transfer(ATECH_CAM_CMD_READ_AT, 0, 0, &rsp);

    const uint32_t budget = (uint32_t)total + CAM_READ_SLACK;
    for (uint32_t i = 0; i < budget && received < total; i++) {
        if (millis() > deadlineMs) return false;
        if (!_transfer(ATECH_CAM_CMD_READ_NEXT, 0, 0, &rsp)) continue;

        if (rsp.chunk_len == 0 || rsp.chunk_index >= total) continue;
        if (rsp.chunk_len > ATECH_CAM_CHUNK_BYTES) continue;
        if (have[rsp.chunk_index >> 3] & (1 << (rsp.chunk_index & 7))) continue;

        const uint8_t* payload = _rxBuf + ATECH_CAM_HEADER_BYTES;
        if (atech_cam_crc16(payload, rsp.chunk_len) != rsp.payload_crc) {
            _retryCount++;
            continue;
        }

        uint32_t offset = (uint32_t)rsp.chunk_index * ATECH_CAM_CHUNK_BYTES;
        if (offset + rsp.chunk_len > frameLen) continue;

        memcpy(_frame + offset, payload, rsp.chunk_len);
        have[rsp.chunk_index >> 3] |= (1 << (rsp.chunk_index & 7));
        received++;
    }

    // Re-request whatever the sequential pass missed. Each gap costs two
    // transactions: one to move the cursor, one to collect the answer.
    for (uint16_t idx = 0; idx < total && received < total; idx++) {
        if (have[idx >> 3] & (1 << (idx & 7))) continue;
        if (millis() > deadlineMs) return false;

        _retryCount++;
        if (!_transfer(ATECH_CAM_CMD_READ_AT, idx, 0, &rsp)) continue;
        if (!_transfer(ATECH_CAM_CMD_READ_NEXT, 0, 0, &rsp)) continue;

        if (rsp.chunk_index != idx || rsp.chunk_len == 0) continue;
        if (rsp.chunk_len > ATECH_CAM_CHUNK_BYTES) continue;

        const uint8_t* payload = _rxBuf + ATECH_CAM_HEADER_BYTES;
        if (atech_cam_crc16(payload, rsp.chunk_len) != rsp.payload_crc) continue;

        uint32_t offset = (uint32_t)idx * ATECH_CAM_CHUNK_BYTES;
        if (offset + rsp.chunk_len > frameLen) continue;

        memcpy(_frame + offset, payload, rsp.chunk_len);
        have[idx >> 3] |= (1 << (idx & 7));
        received++;
    }

    if (received != total) {
        Serial.printf("AtechCamera: frame incomplete - %u/%u chunks, frame_len=%lu, retries=%lu\n",
                      (unsigned)received, (unsigned)total,
                      (unsigned long)frameLen, (unsigned long)_retryCount);
    }
    return received == total;
}

bool AtechCamera::capture(uint32_t timeoutMs) {
    if (!_ready) return false;

    const uint32_t start = millis();
    const uint32_t deadline = start + timeoutMs;
    _frameValid = false;

    atech_cam_rsp_t rsp;
    if (!_transfer(ATECH_CAM_CMD_CAPTURE, 0, 0, &rsp)) return false;

    uint32_t frameLen = 0;
    if (!_waitForFrame(timeoutMs, &frameLen)) return false;
    if (!_ensureFrameCapacity(frameLen)) {
        Serial.printf("AtechCamera: frame of %lu bytes exceeds the buffer cap\n",
                      (unsigned long)frameLen);
        return false;
    }

    if (!_readFrame(frameLen, deadline)) return false;

    // A JPEG the module encoded must start FFD8 and end FFD9. Checking here
    // turns a subtly corrupt frame into a clean failure rather than a file
    // that no decoder will open three steps later.
    if (frameLen < 4 || _frame[0] != 0xFF || _frame[1] != 0xD8 ||
        _frame[frameLen - 2] != 0xFF || _frame[frameLen - 1] != 0xD9) {
        Serial.println("AtechCamera: frame failed its JPEG marker check");
        return false;
    }

    _frameLen = frameLen;
    _frameValid = true;
    _frameCount++;
    _lastCaptureMs = millis() - start;
    return true;
}

const char* AtechCamera::statusText() const {
    switch (_lastStatus) {
        case ATECH_CAM_ST_IDLE:        return "idle";
        case ATECH_CAM_ST_FRAME_READY: return "frame_ready";
        case ATECH_CAM_ST_CAPTURING:   return "capturing";
        case ATECH_CAM_ST_NO_SENSOR:   return "no_sensor";
        case ATECH_CAM_ST_ERROR:       return "error";
        case ATECH_CAM_ST_BAD_CMD:     return "bad_command";
        default:                       return "unknown";
    }
}
