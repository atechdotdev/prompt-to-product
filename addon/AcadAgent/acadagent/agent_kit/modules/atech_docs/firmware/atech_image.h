/**
 * @file atech_image.h
 * @brief Show JPEGs on a screen: from memory, from the microSD card, or live
 *        from the camera.
 *
 *   atech::drawJpeg(screen, data, len, x, y, w, h);          // bytes in RAM (a camera frame)
 *   atech::drawJpegFile(screen, card, "/photos/a.jpg", x, y, w, h);
 *   atech::streamCameraTo(screen, camera, x, y, w, h, 15);   // call every loop
 *   atech::jpegSize(data, len, w, h);  atech::jpegSizeFile(card, path, w, h);
 *
 * The image is fitted into the box keeping its aspect ratio and centred
 * (letterboxed). The decoder shrinks large images while decoding (1/2, 1/4,
 * 1/8), and each decoded pixel is then drawn as the block of screen pixels it
 * maps to, so there are no seams between the decoder's 8/16 px blocks and no
 * per-pixel filtering cost. Draws go through the screen's normal drawing calls:
 * in canvas mode, call display() afterwards as for any other drawing.
 *
 * Baseline JPEGs only, which is what the camera and most cameras and editors
 * write; progressive JPEGs are refused (the functions return false).
 *
 * Templated on the screen, card and camera types (ST7735_TFT / ST7789_TFT,
 * MicroSDCard, AtechCamera), so including this pulls in no module headers.
 */

#pragma once
#include <Arduino.h>
#include "esp_jpg_decode.h"

namespace atech {

namespace _img {

inline uint16_t rgb565(const uint8_t* p) {
    return (uint16_t)(((p[0] & 0xF8) << 8) | ((p[1] & 0xFC) << 3) | (p[2] >> 3));
}

// Walk the JPEG markers to the start-of-frame and read the size. `read`
// returns how many bytes it copied from `offset`.
template <typename ReadFn>
bool sizeFromReader(ReadFn read, uint16_t& w, uint16_t& h) {
    uint8_t b[9];
    if (read(0, b, 2) != 2 || b[0] != 0xFF || b[1] != 0xD8) return false;
    uint32_t off = 2;
    for (int guard = 0; guard < 128; guard++) {
        if (read(off, b, 4) != 4 || b[0] != 0xFF) return false;
        uint8_t marker = b[1];
        if (marker == 0xFF) { off++; continue; }  // fill byte
        uint16_t segLen = ((uint16_t)b[2] << 8) | b[3];
        bool sof = (marker >= 0xC0 && marker <= 0xCF) &&
                   marker != 0xC4 && marker != 0xC8 && marker != 0xCC;
        if (sof) {
            if (read(off + 4, b, 5) != 5) return false;
            h = ((uint16_t)b[1] << 8) | b[2];
            w = ((uint16_t)b[3] << 8) | b[4];
            return w > 0 && h > 0;
        }
        if (marker == 0xD9 || marker == 0xDA || segLen < 2) return false;
        off += 2 + segLen;
    }
    return false;
}

struct MemSource {
    const uint8_t* data;
    size_t len;
    static size_t read(void* arg, size_t index, uint8_t* buf, size_t len) {
        MemSource* s = (MemSource*)arg;
        if (index >= s->len) return 0;
        if (len > s->len - index) len = s->len - index;
        if (buf) memcpy(buf, s->data + index, len);
        return len;
    }
};

template <typename Card>
struct CardSource {
    Card* card;
    const char* path;
    size_t len;
    static size_t read(void* arg, size_t index, uint8_t* buf, size_t len) {
        CardSource* s = (CardSource*)arg;
        if (index >= s->len) return 0;
        if (len > s->len - index) len = s->len - index;
        if (!buf) return len;  // the decoder skipping ahead
        return s->card->readBytes(s->path, (uint32_t)index, buf, len);
    }
};

// Everything the pixel writer needs, plus the source it reads through.
template <typename Display>
struct Job {
    Display* d;
    int16_t boxX, boxY, boxW, boxH;  // where the image may go
    uint16_t srcW, srcH;             // full JPEG size
    uint8_t scalePow;                // decoder shrink: 2^scalePow
    // Filled in when the decoder reports its output size.
    int16_t outX, outY;
    float f;                         // screen pixels per decoded pixel
    void* src;
    size_t (*read)(void*, size_t, uint8_t*, size_t);

    static size_t reader(void* arg, size_t index, uint8_t* buf, size_t len) {
        Job* j = (Job*)arg;
        return j->read(j->src, index, buf, len);
    }

    static bool writer(void* arg, uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint8_t* data) {
        Job* j = (Job*)arg;
        if (!data) {
            // Start (w/h = decoded size) and end (all zero) markers.
            if (w && h) {
                j->f = fminf((float)j->boxW / w, (float)j->boxH / h);
                j->outX = j->boxX + (int16_t)((j->boxW - w * j->f) / 2);
                j->outY = j->boxY + (int16_t)((j->boxH - h * j->f) / 2);
            }
            return true;
        }
        for (uint16_t row = 0; row < h; row++) {
            int16_t y0 = j->outY + (int16_t)((y + row) * j->f);
            int16_t y1 = j->outY + (int16_t)((y + row + 1) * j->f);
            if (y1 == y0) continue;  // decoded row maps to no screen row
            const uint8_t* p = data + (size_t)row * w * 3;
            for (uint16_t col = 0; col < w; col++, p += 3) {
                int16_t x0 = j->outX + (int16_t)((x + col) * j->f);
                int16_t x1 = j->outX + (int16_t)((x + col + 1) * j->f);
                if (x1 == x0) continue;
                uint16_t c = rgb565(p);
                if (x1 - x0 == 1 && y1 - y0 == 1) j->d->drawPixel(x0, y0, c);
                else j->d->fillRect(x0, y0, x1 - x0, y1 - y0, c);
            }
        }
        return true;
    }
};

// Pick the decoder shrink so the decoded image is no smaller than the box
// needs: decoding at full size and throwing pixels away is wasted work.
inline uint8_t chooseScale(uint16_t srcW, uint16_t srcH, int16_t boxW, int16_t boxH) {
    float f = fminf((float)boxW / srcW, (float)boxH / srcH);
    uint8_t s = 0;
    while (s < 3 && f * (1 << (s + 1)) <= 1.0f) s++;
    return s;
}

template <typename Display>
bool decode(Display& d, void* src, size_t (*read)(void*, size_t, uint8_t*, size_t),
            size_t len, uint16_t srcW, uint16_t srcH,
            int16_t x, int16_t y, int16_t w, int16_t h) {
    if (w <= 0 || h <= 0 || srcW == 0 || srcH == 0) return false;
    Job<Display> job;
    job.d = &d;
    job.boxX = x; job.boxY = y; job.boxW = w; job.boxH = h;
    job.srcW = srcW; job.srcH = srcH;
    job.scalePow = chooseScale(srcW, srcH, w, h);
    job.outX = x; job.outY = y; job.f = 1.0f;
    job.src = src;
    job.read = read;
    return esp_jpg_decode(len, (jpg_scale_t)job.scalePow, Job<Display>::reader,
                          Job<Display>::writer, &job) == ESP_OK;
}

}  // namespace _img

/** Size of a JPEG held in memory. False if the bytes are not a JPEG. */
inline bool jpegSize(const uint8_t* data, size_t len, uint16_t& w, uint16_t& h) {
    if (!data || len < 4) return false;
    auto read = [&](uint32_t off, uint8_t* buf, size_t n) -> size_t {
        if (off >= len) return 0;
        if (n > len - off) n = len - off;
        memcpy(buf, data + off, n);
        return n;
    };
    return _img::sizeFromReader(read, w, h);
}

/** Size of a JPEG file on the microSD card. */
template <typename Card>
bool jpegSizeFile(Card& card, const char* path, uint16_t& w, uint16_t& h) {
    auto read = [&](uint32_t off, uint8_t* buf, size_t n) -> size_t {
        return card.readBytes(path, off, buf, n);
    };
    return _img::sizeFromReader(read, w, h);
}

/** Draw a JPEG from memory (for example a camera frame) fitted into x, y, w, h. */
template <typename Display>
bool drawJpeg(Display& d, const uint8_t* data, size_t len,
              int16_t x, int16_t y, int16_t w, int16_t h) {
    uint16_t sw, sh;
    if (!jpegSize(data, len, sw, sh)) return false;
    _img::MemSource src{data, len};
    return _img::decode(d, &src, _img::MemSource::read, len, sw, sh, x, y, w, h);
}

/** Draw a JPEG file from the microSD card fitted into x, y, w, h. */
template <typename Display, typename Card>
bool drawJpegFile(Display& d, Card& card, const char* path,
                  int16_t x, int16_t y, int16_t w, int16_t h) {
    uint16_t sw, sh;
    if (!jpegSizeFile(card, path, sw, sh)) return false;
    size_t len = card.fileSize(path);
    if (len == 0) return false;
    _img::CardSource<Card> src{&card, path, len};
    return _img::decode(d, &src, _img::CardSource<Card>::read, len, sw, sh, x, y, w, h);
}

/**
 * Live camera preview. Call every loop: at most `fps` times a second it takes
 * the newest frame, draws it fitted into x, y, w, h and pushes it with
 * display(). Returns true on the calls that drew a frame. Puts the camera in
 * stream mode on first use, so capture() returns the latest frame without
 * waiting for an exposure. Needs only the camera and the screen.
 */
template <typename Display, typename Camera>
bool streamCameraTo(Display& d, Camera& cam, int16_t x, int16_t y, int16_t w, int16_t h,
                    uint16_t fps = 15) {
    static uint32_t lastMs = 0;
    uint32_t period = fps ? 1000u / fps : 0;
    if (millis() - lastMs < period) return false;
    lastMs = millis();
    if (!cam.isStreaming()) cam.startStream();
    if (!cam.capture()) return false;
    if (!drawJpeg(d, cam.frameData(), cam.frameLength(), x, y, w, h)) return false;
    d.display();
    return true;
}

}  // namespace atech
