/**
 * @file avi_recorder.h
 * @brief Record a sequence of JPEG frames to a playable .avi on an SD card
 *
 * Motion JPEG in an AVI container. Each frame is stored exactly as the camera
 * produced it — there is no encoding step, because the frames are already
 * compressed. Recording is therefore almost free in CPU terms; the cost is the
 * card write.
 *
 * MJPEG/AVI is the format that fits this hardware. An ESP32-S3 cannot encode
 * H.264 at any useful rate, but it can concatenate JPEGs into a container that
 * VLC, QuickTime and most browsers play directly, and that transcodes cleanly.
 *
 * This class knows nothing about cameras. It takes JPEG bytes from wherever
 * they came from, which keeps it usable for anything that produces frames.
 *
 * ## Why finish() matters
 *
 * An AVI header states the total frame count, and the file carries an index of
 * every frame's offset — neither of which is known until recording stops. So
 * begin() writes a placeholder header, addFrame() appends frames while
 * recording offsets in RAM, and finish() appends the index and patches the
 * header fields (via MicroSDCard::writeAt).
 *
 * If power is lost mid-recording, the file is left with a placeholder header
 * and no index, which most players refuse. repair() rebuilds both by walking
 * the frame chunks already on the card, so a clip is recoverable rather than
 * lost — call it on a file that exists but will not play.
 */

#ifndef AVI_RECORDER_H
#define AVI_RECORDER_H

#include <Arduino.h>
#include "micro_sd_card.h"

class AviRecorder {
public:
    /** Frames one recording can index. 600 is 60 s at 10 fps and costs 2.4 KB
     *  of RAM for the offset table. Recording stops cleanly at the cap rather
     *  than writing a file whose index is short. */
    static const uint16_t MAX_FRAMES = 600;

    AviRecorder();
    ~AviRecorder();

    /**
     * @brief Start a recording
     * @param sd     Mounted card to write to
     * @param path   Absolute path, e.g. "/clip_001.avi". Replaced if it exists.
     * @param width  Frame width in pixels — must match the camera's resolution
     * @param height Frame height in pixels
     * @param fps    Playback rate written into the header. Set it to the rate
     *               you actually capture at, or playback runs fast or slow.
     * @return true if the placeholder header was written
     */
    bool begin(MicroSDCard* sd, const char* path, uint16_t width, uint16_t height, uint8_t fps);

    /**
     * @brief Append one JPEG frame
     * @return false if not recording, the frame is not a JPEG, or the card
     *         write failed. A failed write stops the recording.
     *
     * Blocking, like any card write — tens of milliseconds. Call it from the
     * same place you call capture(), not from an interrupt.
     */
    bool addFrame(const uint8_t* jpeg, size_t length);

    /**
     * @brief Write the index, patch the header, and close the recording
     * @return true if the file is now playable
     */
    bool finish();

    /** @brief True between begin() and finish() */
    bool isRecording() const { return _recording; }

    /** @brief Frames written so far */
    uint16_t frameCount() const { return _frameCount; }

    /** @brief Bytes written so far, header included */
    uint32_t bytesWritten() const { return _movieBytes + HEADER_BYTES; }

    /** @brief Path of the recording in progress, or "" */
    const char* path() const { return _path; }

    /**
     * @brief Rebuild the header and index of a clip cut short by power loss
     * @param sd   Mounted card
     * @param path The damaged .avi
     * @param fps  Playback rate to write into the repaired header
     * @return true if the file is now playable
     *
     * Walks the '00dc' chunks already in the file, so it recovers every frame
     * that reached the card. A file that was never begun by this class, or
     * whose header is unreadable, is left untouched.
     */
    static bool repair(MicroSDCard* sd, const char* path, uint8_t fps = 10);

private:
    /** Size of the RIFF/hdrl/movi preamble this class writes: the 'movi'
     *  FOURCC occupies 220..223, so the first frame chunk starts at 224. Fixed,
     *  which is what lets finish() patch header fields by absolute offset. */
    static const uint32_t HEADER_BYTES = 224;

    MicroSDCard* _sd;
    char     _path[64];
    bool     _recording;
    uint16_t _width, _height;
    uint8_t  _fps;
    uint16_t _frameCount;
    uint32_t _movieBytes;          ///< bytes of frame chunks written so far
    uint32_t* _offsets;            ///< per-frame offset within the movi list
    uint32_t* _sizes;              ///< per-frame JPEG length

    bool _writeHeader();
    bool _writeIndex();
    bool _patchHeader();
};

#endif  // AVI_RECORDER_H
