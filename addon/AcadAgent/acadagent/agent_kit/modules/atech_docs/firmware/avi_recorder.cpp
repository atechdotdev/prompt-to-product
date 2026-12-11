/**
 * @file avi_recorder.cpp
 * @brief MJPEG-in-AVI recording to an SD card
 *
 * The file this writes:
 *
 *   0    'RIFF' size 'AVI '
 *   12   LIST 'hdrl'
 *   24     'avih' 56   main header   (dwTotalFrames at 48, patched at finish)
 *   88     LIST 'strl'
 *   100      'strh' 56 stream header (dwLength at 140, patched at finish)
 *   164      'strf' 40 BITMAPINFOHEADER
 *   212   LIST 'movi'                (size at 216, patched at finish)
 *   224   frame chunks: '00dc' size <jpeg> [pad]
 *   ...  'idx1' size  16 bytes per frame
 *
 * Offsets are fixed because the header layout is fixed, which is what lets
 * finish() patch four fields by absolute position instead of re-reading the
 * structure back off the card.
 *
 * AVI is little-endian and so is the ESP32, so the integer fields go straight
 * out with memcpy.
 */

#include "avi_recorder.h"
#include <string.h>

// Position of the 'movi' FOURCC. Index entries are relative to it.
#define MOVI_FOURCC_OFFSET 220

// Absolute offsets of the fields finish() fills in.
#define OFF_RIFF_SIZE    4
#define OFF_TOTAL_FRAMES 48
#define OFF_STRH_LENGTH  140
#define OFF_MOVI_SIZE    216

static inline void put32(uint8_t* p, uint32_t v) { memcpy(p, &v, 4); }
static inline void put16(uint8_t* p, uint16_t v) { memcpy(p, &v, 2); }
static inline void put4cc(uint8_t* p, const char* s) { memcpy(p, s, 4); }
static inline uint32_t get32(const uint8_t* p) { uint32_t v; memcpy(&v, p, 4); return v; }

AviRecorder::AviRecorder()
    : _sd(nullptr)
    , _recording(false)
    , _width(0), _height(0), _fps(10)
    , _frameCount(0)
    , _movieBytes(0)
    , _offsets(nullptr)
    , _sizes(nullptr)
{
    _path[0] = '\0';
}

AviRecorder::~AviRecorder() {
    if (_recording) finish();
    free(_offsets);
    free(_sizes);
}

bool AviRecorder::_writeHeader() {
    uint8_t h[HEADER_BYTES];
    memset(h, 0, sizeof(h));

    const uint32_t usPerFrame = (_fps > 0) ? (1000000UL / _fps) : 100000UL;
    const uint32_t suggestedBuffer = 65536;

    put4cc(h + 0, "RIFF");
    put32 (h + 4, 0);                 // patched at finish
    put4cc(h + 8, "AVI ");

    put4cc(h + 12, "LIST");
    put32 (h + 16, 192);              // 'hdrl' + avih chunk + strl list
    put4cc(h + 20, "hdrl");

    put4cc(h + 24, "avih");
    put32 (h + 28, 56);
    put32 (h + 32, usPerFrame);       // dwMicroSecPerFrame
    put32 (h + 36, 0);                // dwMaxBytesPerSec
    put32 (h + 40, 0);                // dwPaddingGranularity
    put32 (h + 44, 0x10);             // dwFlags = AVIF_HASINDEX
    put32 (h + 48, 0);                // dwTotalFrames — patched
    put32 (h + 52, 0);                // dwInitialFrames
    put32 (h + 56, 1);                // dwStreams
    put32 (h + 60, suggestedBuffer);
    put32 (h + 64, _width);
    put32 (h + 68, _height);
    // h+72 .. h+87 dwReserved[4], already zero

    put4cc(h + 88, "LIST");
    put32 (h + 92, 116);              // 'strl' + strh chunk + strf chunk
    put4cc(h + 96, "strl");

    put4cc(h + 100, "strh");
    put32 (h + 104, 56);
    put4cc(h + 108, "vids");          // fccType
    put4cc(h + 112, "MJPG");          // fccHandler
    put32 (h + 116, 0);               // dwFlags
    put16 (h + 120, 0);               // wPriority
    put16 (h + 122, 0);               // wLanguage
    put32 (h + 124, 0);               // dwInitialFrames
    put32 (h + 128, 1);               // dwScale
    put32 (h + 132, _fps);            // dwRate  -> fps = dwRate/dwScale
    put32 (h + 136, 0);               // dwStart
    put32 (h + 140, 0);               // dwLength — patched
    put32 (h + 144, suggestedBuffer);
    put32 (h + 148, 0xFFFFFFFF);      // dwQuality = default
    put32 (h + 152, 0);               // dwSampleSize = 0, variable-size frames
    put16 (h + 156, 0);               // rcFrame.left
    put16 (h + 158, 0);               // rcFrame.top
    put16 (h + 160, _width);          // rcFrame.right
    put16 (h + 162, _height);         // rcFrame.bottom

    put4cc(h + 164, "strf");
    put32 (h + 168, 40);
    put32 (h + 172, 40);              // biSize
    put32 (h + 176, _width);
    put32 (h + 180, _height);
    put16 (h + 184, 1);               // biPlanes
    put16 (h + 186, 24);              // biBitCount
    put4cc(h + 188, "MJPG");          // biCompression
    put32 (h + 192, (uint32_t)_width * _height * 3);  // biSizeImage
    // h+196..h+211 the four zero fields, already zero

    put4cc(h + 212, "LIST");
    put32 (h + 216, 4);               // patched at finish
    put4cc(h + 220, "movi");

    return _sd->writeFile(_path, h, HEADER_BYTES);
}

bool AviRecorder::begin(MicroSDCard* sd, const char* path,
                        uint16_t width, uint16_t height, uint8_t fps) {
    if (_recording) finish();
    if (!sd || !sd->isMounted() || !path) return false;

    _sd = sd;
    strncpy(_path, path, sizeof(_path) - 1);
    _path[sizeof(_path) - 1] = '\0';
    _width = width;
    _height = height;
    _fps = fps ? fps : 10;
    _frameCount = 0;
    _movieBytes = 0;

    if (!_offsets) _offsets = (uint32_t*)malloc(sizeof(uint32_t) * MAX_FRAMES);
    if (!_sizes)   _sizes   = (uint32_t*)malloc(sizeof(uint32_t) * MAX_FRAMES);
    if (!_offsets || !_sizes) {
        Serial.println("[AVI] offset table alloc failed");
        return false;
    }

    if (!_writeHeader()) {
        Serial.printf("[AVI] could not start %s\n", _path);
        return false;
    }
    _recording = true;
    Serial.printf("[AVI] recording %s (%ux%u @ %u fps)\n", _path, _width, _height, _fps);
    return true;
}

bool AviRecorder::addFrame(const uint8_t* jpeg, size_t length) {
    if (!_recording || !jpeg || length == 0) return false;
    if (_frameCount >= MAX_FRAMES) {
        Serial.println("[AVI] frame cap reached — stopping cleanly");
        finish();
        return false;
    }
    // A frame that is not a JPEG would produce a file no player can open, and
    // the failure would surface only at playback. Reject it here instead.
    if (length < 4 || jpeg[0] != 0xFF || jpeg[1] != 0xD8) {
        Serial.println("[AVI] frame rejected: not a JPEG");
        return false;
    }

    const uint32_t chunkOffset = HEADER_BYTES + _movieBytes;
    const uint8_t pad = (length & 1) ? 1 : 0;   // RIFF chunks are word-aligned

    uint8_t hdr[8];
    put4cc(hdr + 0, "00dc");
    put32 (hdr + 4, (uint32_t)length);

    if (!_sd->appendFile(_path, hdr, 8)) { _recording = false; return false; }
    if (!_sd->appendFile(_path, jpeg, length)) { _recording = false; return false; }
    if (pad) {
        const uint8_t zero = 0;
        if (!_sd->appendFile(_path, &zero, 1)) { _recording = false; return false; }
    }

    _offsets[_frameCount] = chunkOffset;
    _sizes[_frameCount] = (uint32_t)length;
    _frameCount++;
    _movieBytes += 8 + length + pad;
    return true;
}

bool AviRecorder::_writeIndex() {
    // 16 bytes per entry, written in batches so a long clip does not need the
    // whole index in RAM at once on top of the offset table.
    const uint16_t BATCH = 32;
    uint8_t buf[16 * BATCH];

    uint8_t head[8];
    put4cc(head + 0, "idx1");
    put32 (head + 4, (uint32_t)_frameCount * 16);
    if (!_sd->appendFile(_path, head, 8)) return false;

    uint16_t written = 0;
    while (written < _frameCount) {
        uint16_t n = _frameCount - written;
        if (n > BATCH) n = BATCH;
        for (uint16_t i = 0; i < n; i++) {
            uint8_t* e = buf + i * 16;
            put4cc(e + 0, "00dc");
            put32 (e + 4, 0x10);     // AVIIF_KEYFRAME — every MJPEG frame is one
            // Index offsets are relative to the 'movi' FOURCC, not the file.
            put32 (e + 8, _offsets[written + i] - MOVI_FOURCC_OFFSET);
            put32 (e + 12, _sizes[written + i]);
        }
        if (!_sd->appendFile(_path, buf, n * 16)) return false;
        written += n;
    }
    return true;
}

bool AviRecorder::_patchHeader() {
    const uint32_t indexBytes = 8 + (uint32_t)_frameCount * 16;
    const uint32_t fileSize = HEADER_BYTES + _movieBytes + indexBytes;

    uint8_t v[4];
    put32(v, fileSize - 8);
    if (!_sd->writeAt(_path, OFF_RIFF_SIZE, v, 4)) return false;

    put32(v, _frameCount);
    if (!_sd->writeAt(_path, OFF_TOTAL_FRAMES, v, 4)) return false;
    if (!_sd->writeAt(_path, OFF_STRH_LENGTH, v, 4)) return false;

    put32(v, 4 + _movieBytes);       // 'movi' FOURCC plus the frame chunks
    if (!_sd->writeAt(_path, OFF_MOVI_SIZE, v, 4)) return false;

    return true;
}

bool AviRecorder::finish() {
    if (!_recording) return false;
    _recording = false;

    if (_frameCount == 0) {
        Serial.printf("[AVI] %s had no frames — removing\n", _path);
        _sd->remove(_path);
        return false;
    }

    bool ok = _writeIndex() && _patchHeader();
    Serial.printf("[AVI] %s %s — %u frames, %lu bytes\n",
                  _path, ok ? "finished" : "FAILED to finalise",
                  _frameCount, (unsigned long)bytesWritten());
    return ok;
}

bool AviRecorder::repair(MicroSDCard* sd, const char* path, uint8_t fps) {
    if (!sd || !sd->isMounted() || !path) return false;

    const uint32_t size = sd->fileSize(path);
    if (size <= HEADER_BYTES) return false;

    // Read back the geometry the original header recorded, so the repaired
    // file keeps the right dimensions.
    uint8_t head[HEADER_BYTES];
    if (sd->readBytes(path, 0, head, HEADER_BYTES) != HEADER_BYTES) return false;
    if (memcmp(head + 0, "RIFF", 4) != 0 || memcmp(head + 220, "movi", 4) != 0) {
        Serial.printf("[AVI] %s is not a recording this class wrote\n", path);
        return false;
    }
    const uint16_t width  = (uint16_t)get32(head + 64);
    const uint16_t height = (uint16_t)get32(head + 68);

    AviRecorder r;
    r._sd = sd;
    strncpy(r._path, path, sizeof(r._path) - 1);
    r._path[sizeof(r._path) - 1] = '\0';
    r._width = width;
    r._height = height;
    r._fps = fps ? fps : 10;
    r._offsets = (uint32_t*)malloc(sizeof(uint32_t) * MAX_FRAMES);
    r._sizes   = (uint32_t*)malloc(sizeof(uint32_t) * MAX_FRAMES);
    if (!r._offsets || !r._sizes) return false;

    // Walk the frame chunks that actually reached the card.
    uint32_t pos = HEADER_BYTES;
    while (pos + 8 <= size && r._frameCount < MAX_FRAMES) {
        uint8_t hdr[8];
        if (sd->readBytes(path, pos, hdr, 8) != 8) break;
        if (memcmp(hdr, "00dc", 4) != 0) break;          // index, or truncation
        const uint32_t len = get32(hdr + 4);
        if (len == 0 || pos + 8 + len > size) break;      // frame cut short

        r._offsets[r._frameCount] = pos;
        r._sizes[r._frameCount] = len;
        r._frameCount++;
        pos += 8 + len + ((len & 1) ? 1 : 0);
    }

    if (r._frameCount == 0) {
        Serial.printf("[AVI] %s has no complete frames\n", path);
        return false;
    }
    r._movieBytes = pos - HEADER_BYTES;

    // Drop anything past the last complete frame (a partial frame, or an index
    // from a previous repair) before appending a fresh index.
    if (pos < size) {
        // The driver cannot truncate, so rewrite the good prefix. Frames are
        // already on the card, so this is a copy through a small window.
        Serial.printf("[AVI] trimming %lu trailing bytes from %s\n",
                      (unsigned long)(size - pos), path);
        char tmp[72];
        snprintf(tmp, sizeof(tmp), "%s.tmp", path);
        sd->remove(tmp);
        uint8_t buf[512];
        uint32_t copied = 0;
        bool ok = true;
        while (copied < pos && ok) {
            uint32_t n = pos - copied;
            if (n > sizeof(buf)) n = sizeof(buf);
            if (sd->readBytes(path, copied, buf, n) != n) { ok = false; break; }
            ok = (copied == 0) ? sd->writeFile(tmp, buf, n) : sd->appendFile(tmp, buf, n);
            copied += n;
        }
        if (!ok) { sd->remove(tmp); return false; }
        sd->remove(path);
        if (!sd->rename(tmp, path)) return false;
    }

    const bool ok = r._writeIndex() && r._patchHeader();
    Serial.printf("[AVI] repair of %s %s — %u frames recovered\n",
                  path, ok ? "succeeded" : "failed", r._frameCount);
    return ok;
}
