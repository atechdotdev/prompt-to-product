/**
 * @file atech_camera.h
 * @brief Atech Camera module (OV5640 + ESP32-S3 co-processor) over SPI
 *
 * A camera whose sensor bus never reaches this board. The DVP interface needs
 * 12+ pins, which no 2-line Atech port can carry, so the module carries its own
 * ESP32-S3: it drives the sensor, JPEG-encodes every frame, and hands the
 * compressed bytes over a 4-wire SPI link on which this board is the master.
 *
 * That means a frame arrives already encoded — there is no pixel processing,
 * colour conversion, or sensor register work to do here. You ask for a frame
 * and get JPEG bytes.
 *
 * Double module spanning two adjacent ports — see
 * hardware/prototyping_line/modules/camera.md:
 *   Port 1 Line A: MISO  (module -> board, the module's only output)
 *   Port 1 Line B: MOSI  (board -> module)
 *   Port 2 Line A: SCLK  (clock, board -> module)
 *   Port 2 Line B: CS    (chip select, board -> module)
 *
 * Specifications:
 * - Sensor:    OV5640, JPEG output
 * - Interface: SPI, hardware host, 10 MHz
 * - Supply:    3.3 V only (the 12 V and 5 V port pins are not connected)
 *
 * SPI HOSTS. The ESP32-S3 has two hardware SPI hosts, shared through
 * modules/atech_spi_hosts.h. This module needs one (the link cannot
 * bit-bang), and so does the microSD card; a screen can bit-bang. Generated
 * setup() reserves hosts for the camera and the card, so:
 *
 *   camera + SD card                both on hardware hosts
 *   camera + screen                 both on hardware hosts, no configuration
 *   camera + screen + SD card       works: the screen runs software SPI (slower)
 *   two cameras + SD card           does NOT fit — three modules need hardware
 *
 * setSpiHost() is only a preference now; begin() takes whichever host is free.
 *
 * Frames are held in one driver-owned buffer, allocated from PSRAM when the
 * board has it. frameData() stays valid until the next capture().
 */

#ifndef ATECH_CAMERA_MODULE_H
#define ATECH_CAMERA_MODULE_H

#include <Arduino.h>
#include <SPI.h>
#include "atech_cam_link.h"
#include "atech_spi_hosts.h"

class AtechCamera {
public:
    /**
     * @brief Construct the camera module
     * @param misoPin Module -> board data (Line A of the first port)
     * @param mosiPin Board -> module data (Line B of the first port)
     * @param sclkPin Serial clock        (Line A of the second port)
     * @param csPin   Chip select         (Line B of the second port)
     *
     * Parameters are in physical pin order, so they read straight off the
     * board doc's port table: port N Data A, port N Data B, port N+1 Data A,
     * port N+1 Data B.
     */
    AtechCamera(int misoPin, int mosiPin, int sclkPin, int csPin);
    ~AtechCamera();

    // ---- lifecycle ---------------------------------------------------------

    /**
     * @brief Bring up the SPI link and handshake with the module
     * @return true if the module answered and its protocol version matches
     *
     * Safe to call when the module is unplugged: returns false and leaves the
     * object usable, so a later begin() picks it up. Always check the result —
     * every other call returns a failure value until this succeeds.
     */
    bool begin();

    /** @brief Choose the SPI host before begin(). Default FSPI. */
    void setSpiHost(uint8_t host);

    /** @brief True once begin() has handshaken with the module */
    bool isReady() const { return _ready; }

    /**
     * @brief Re-handshake after the module was unplugged or reset
     * @return true if the module is answering again
     */
    bool reconnect();

    // ---- configuration -----------------------------------------------------

    /**
     * @brief Set capture resolution
     * @param res One of ATECH_CAM_RES_QQVGA/QVGA/VGA/SVGA/XGA/HD
     *
     * Takes effect on the next capture. Bigger frames cost time on the wire
     * roughly in proportion to their byte size — see captureMillis().
     */
    bool setResolution(uint8_t res);

    /**
     * @brief Set JPEG quality
     * @param quality 0-63, LOWER IS BETTER (this is the sensor's scale, not a
     *                percentage). 12 is the default and a good balance; below
     *                about 8 the frames get large enough to slow the link.
     */
    bool setQuality(uint8_t quality);

    // ---- capture -----------------------------------------------------------

    /**
     * @brief Capture one frame and pull it across the link
     * @param timeoutMs Give up after this long
     * @return true if a complete, CRC-checked frame is now in the buffer
     *
     * Blocking: a VGA frame takes roughly 60-120 ms end to end (sensor
     * exposure plus about 25 KB over a 10 MHz link). Do not call it from a
     * tight control loop — drive it from a button, a timer, or its own task.
     */
    bool capture(uint32_t timeoutMs = 2000);

    /** @brief Pointer to the JPEG bytes of the last successful capture.
     *         Valid until the next capture(). nullptr if there is no frame. */
    const uint8_t* frameData() const { return _frameValid ? _frame : nullptr; }

    /** @brief Size in bytes of the last successful capture, 0 if none */
    uint32_t frameLength() const { return _frameValid ? _frameLen : 0; }

    /** @brief Milliseconds the last capture() took, wire time included */
    uint32_t captureMillis() const { return _lastCaptureMs; }

    /** @brief Frames successfully captured since begin() */
    uint32_t frameCount() const { return _frameCount; }

    // ---- continuous capture ------------------------------------------------

    /**
     * @brief Ask the module to keep capturing in the background
     *
     * The module refreshes its held frame continuously, so a following
     * capture() returns the newest frame without waiting for an exposure.
     * Use it for live streaming; leave it off for one-shot stills, where it
     * only wastes power.
     */
    bool startStream();

    /** @brief Stop continuous capture */
    bool stopStream();

    /** @brief True while the module reports continuous capture running */
    bool isStreaming() const { return _streaming; }

    // ---- diagnostics -------------------------------------------------------

    /**
     * @brief Last status byte the module reported
     * @return One of ATECH_CAM_ST_* — ATECH_CAM_ST_NO_SENSOR specifically
     *         means the module is alive but its sensor did not initialise,
     *         which on this hardware almost always means the FFC is not seated.
     */
    uint8_t lastStatus() const { return _lastStatus; }

    /** @brief Human-readable form of lastStatus(), for logs and events */
    const char* statusText() const;

    /** @brief Chunks that failed CRC and had to be re-requested since begin().
     *         Should stay at or near 0; a climbing count means a marginal
     *         connection or too high a clock. */
    uint32_t retryCount() const { return _retryCount; }

private:
    int _misoPin, _mosiPin, _sclkPin, _csPin;
    uint8_t  _spiHost;
    // The CONFIG command carries resolution and quality together, so the
    // driver has to remember the resolution — otherwise setQuality() would
    // silently reset it (it did, to VGA, until this was tracked).
    uint8_t  _resolution;
    SPIClass* _spi;
    bool _ownsSpi;
    bool _hostClaimed = false;  // hardware host taken from atech_spi_hosts

    bool _ready;
    bool _streaming;
    uint8_t _lastStatus;

    uint8_t* _frame;        ///< frame hold buffer (PSRAM when available)
    uint32_t _frameCap;
    uint32_t _frameLen;
    bool     _frameValid;

    uint8_t* _txBuf;        ///< one packet out
    uint8_t* _rxBuf;        ///< one packet in

    uint32_t _lastCaptureMs;
    uint32_t _frameCount;
    uint32_t _retryCount;

    /** One full-duplex packet. Returns true if the reply framed and versioned
     *  correctly; the caller still has to decide whether it answers the right
     *  command. */
    bool _transfer(uint8_t cmd, uint32_t arg0, uint32_t arg1, atech_cam_rsp_t* out);

    /** Poll STATUS until the module reports a readable frame. */
    bool _waitForFrame(uint32_t timeoutMs, uint32_t* frameLenOut);

    /** Pull frameLen bytes across, placing each chunk by the index it declares. */
    bool _readFrame(uint32_t frameLen, uint32_t deadlineMs);

    bool _ensureFrameCapacity(uint32_t len);
};

#endif  // ATECH_CAMERA_MODULE_H
