/**
 * @file atech_cam_link.h
 * @brief Wire protocol between the Atech motherboard and the atech_cam module.
 *
 * THIS FILE IS SHARED VERBATIM BY BOTH SIDES OF THE LINK. The camera firmware
 * (atech_cam/src/main.cpp) and the motherboard driver (backend
 * src/lib/athera_modules/esp32/modules/camera/atech_camera.{h,cpp}) each keep a
 * copy; they must stay byte-identical. ATECH_CAM_LINK_VERSION is checked at
 * runtime by both sides, so a mismatch is reported rather than silently
 * producing corrupt frames.
 *
 * ---------------------------------------------------------------------------
 * Physical layer
 * ---------------------------------------------------------------------------
 * The camera is a DOUBLE module occupying two adjacent ports. Per the netlist
 * (Netlist_Schematic1_2026-08-28.enet, headers H1/H2), the six-pin ports carry:
 *
 *   H1 (first port)   pin 3 = 3.3V, pin 4 = GND, pin 5 (Data A) = MISO,
 *                                                pin 6 (Data B) = MOSI
 *   H2 (second port)  pin 3 = 3.3V, pin 4 = GND, pin 5 (Data A) = SCLK,
 *                                                pin 6 (Data B) = CS
 *
 * Pins 1 (12V) and 2 (5V) are not connected — the module runs from 3.3V alone.
 *
 * The motherboard is the SPI MASTER. The camera's ESP32-S3 is the SPI SLAVE:
 * it owns the DVP sensor bus (12+ pins, which no 2-line port could carry),
 * captures and JPEG-encodes locally, and ships compressed frames over these
 * four wires.
 *
 * On the camera, those four signals land on the JTAG pins — MOSI=GPIO39,
 * MISO=GPIO40, SCLK=GPIO41, CS=GPIO42. They are not the FSPI IO_MUX pins
 * (GPIO10-13 are already spoken for by the DVP data bus), so the slave routes
 * through the GPIO matrix. That is what caps the clock: see ATECH_CAM_SPI_HZ.
 *
 * ---------------------------------------------------------------------------
 * Transaction model — why every packet is self-describing
 * ---------------------------------------------------------------------------
 * An ESP32 SPI slave cannot answer a command inside the same transaction that
 * delivers it: the bytes it clocks out on MISO were loaded into the DMA
 * descriptor BEFORE the master started clocking. So the response the master
 * receives in transaction N was prepared in response to the command of
 * transaction N-1. The link is pipelined by construction, and no amount of
 * protocol design removes that.
 *
 * Rather than have the master track the pipeline depth, EVERY RESPONSE CARRIES
 * ITS OWN IDENTITY: magic, the command it is answering, the chunk index it
 * holds, its length, and a CRC over the payload. The master therefore never
 * assumes which response it is about to get — it reads the header, and places
 * the payload by the index the payload itself declares. That makes the link
 * self-synchronising: a dropped, stale, or garbage transaction is detected by
 * magic/CRC and simply retried, and pipeline depth becomes an implementation
 * detail of the slave rather than a shared assumption that can drift.
 *
 * Every transaction is exactly ATECH_CAM_PACKET_BYTES long in both directions,
 * which keeps the slave's queued DMA descriptors uniform and lets the master
 * use one fixed buffer.
 */

#ifndef ATECH_CAM_LINK_H
#define ATECH_CAM_LINK_H

#include <stdint.h>
#include <stddef.h>

/** Bumped whenever the wire format changes. Both sides check it. */
#define ATECH_CAM_LINK_VERSION 0x01

/**
 * Bytes per SPI transaction, both directions. 4096 keeps DMA descriptors
 * uniform and costs ~3.3 ms per transaction at ATECH_CAM_SPI_HZ, so a typical
 * 25 KB VGA JPEG moves in about seven transactions.
 */
#define ATECH_CAM_PACKET_BYTES 4096

/** Fixed header on every packet; payload follows immediately after. */
#define ATECH_CAM_HEADER_BYTES 16

/** Payload capacity of one packet. */
#define ATECH_CAM_CHUNK_BYTES (ATECH_CAM_PACKET_BYTES - ATECH_CAM_HEADER_BYTES)

/**
 * Default SPI clock. The slave's pins route through the GPIO matrix rather
 * than IO_MUX, which adds input delay and rules out the 40-80 MHz an IO_MUX
 * slave would manage. 10 MHz (1.25 MB/s) is the reliable ceiling here and is
 * already far more than the sensor can fill.
 */
#define ATECH_CAM_SPI_HZ 10000000

/** Header magic, master -> camera. */
#define ATECH_CAM_MAGIC_CMD 0xA7C0u
/** Header magic, camera -> master. */
#define ATECH_CAM_MAGIC_RSP 0xA7C1u

/** Commands (master -> camera). */
enum {
    ATECH_CAM_CMD_NOP        = 0x00,  ///< Clock the pipeline without side effects
    ATECH_CAM_CMD_PING       = 0x01,  ///< Identify; response carries sensor id in arg0
    ATECH_CAM_CMD_STATUS     = 0x02,  ///< Current state, frame length, sequence
    ATECH_CAM_CMD_CAPTURE    = 0x03,  ///< Grab one frame into the camera's hold buffer
    ATECH_CAM_CMD_READ_AT    = 0x04,  ///< arg0 = chunk index to (re)send
    ATECH_CAM_CMD_READ_NEXT  = 0x05,  ///< Send the next sequential chunk
    ATECH_CAM_CMD_CONFIG     = 0x06,  ///< arg0 = resolution enum, arg1 = JPEG quality
    ATECH_CAM_CMD_STREAM_ON  = 0x07,  ///< Capture continuously into the hold buffer
    ATECH_CAM_CMD_STREAM_OFF = 0x08,  ///< Stop continuous capture
    ATECH_CAM_CMD_RESET      = 0x09,  ///< Re-init the sensor
};

/** Status codes (camera -> master). */
enum {
    ATECH_CAM_ST_IDLE        = 0x00,  ///< Ready, no frame held
    ATECH_CAM_ST_FRAME_READY = 0x01,  ///< A complete frame is held and readable
    ATECH_CAM_ST_CAPTURING   = 0x02,  ///< Capture in progress
    ATECH_CAM_ST_NO_SENSOR   = 0x03,  ///< Sensor init failed — check the FFC
    ATECH_CAM_ST_ERROR       = 0x04,  ///< Last command failed
    ATECH_CAM_ST_BAD_CMD     = 0x05,  ///< Unknown command or bad CRC on the command
};

/** Resolution enum for ATECH_CAM_CMD_CONFIG arg0. Values are our own, not the
 *  sensor driver's, so the wire format does not move when a library renumbers
 *  its framesize enum. */
enum {
    ATECH_CAM_RES_QQVGA = 0,  ///< 160x120
    ATECH_CAM_RES_QVGA  = 1,  ///< 320x240
    ATECH_CAM_RES_VGA   = 2,  ///< 640x480
    ATECH_CAM_RES_SVGA  = 3,  ///< 800x600
    ATECH_CAM_RES_XGA   = 4,  ///< 1024x768
    ATECH_CAM_RES_HD    = 5,  ///< 1280x720
};

/** Flag bits in the response header's `flags` field. */
#define ATECH_CAM_FLAG_STREAMING 0x01  ///< Continuous capture is running
#define ATECH_CAM_FLAG_LAST_CHUNK 0x02 ///< This payload ends the frame
/**
 * The module is encoding JPEG in software from an uncompressed sensor read,
 * because the sensor's own JPEG output produced no frames.
 *
 * That only happens when a DVP data line is dead: JPEG is delimited by 0xFF
 * marker bytes, so a single stuck bit means no marker is ever recognised and
 * not one frame completes, while uncompressed formats still stream because
 * frame completion depends only on VSYNC/HREF/PCLK. Reading RGB565 and
 * encoding on the module keeps the camera usable, at a lower frame rate and
 * with colour artefacts where the dead bit falls.
 *
 * It is a fallback around broken hardware, never a normal operating mode. A
 * module reporting this flag needs its camera ribbon or its FFC connector
 * looked at, and anything surfacing camera state to a user should say so.
 */
#define ATECH_CAM_FLAG_SOFT_JPEG 0x04

/**
 * Command packet, master -> camera. Little-endian, packed, 16 bytes followed
 * by ATECH_CAM_CHUNK_BYTES of don't-care padding.
 */
typedef struct __attribute__((packed)) {
    uint16_t magic;     ///< ATECH_CAM_MAGIC_CMD
    uint8_t  version;   ///< ATECH_CAM_LINK_VERSION
    uint8_t  cmd;       ///< One of ATECH_CAM_CMD_*
    uint32_t arg0;
    uint32_t arg1;
    uint16_t crc;       ///< CRC-16/CCITT-FALSE over the preceding 12 bytes
    uint16_t reserved;
} atech_cam_cmd_t;

/**
 * Response packet, camera -> master. The payload follows the header.
 *
 * `answering` names the command this response was built for, which is what
 * lets the master tell a fresh answer from a stale one without tracking
 * pipeline depth.
 */
typedef struct __attribute__((packed)) {
    uint16_t magic;        ///< ATECH_CAM_MAGIC_RSP
    uint8_t  version;      ///< ATECH_CAM_LINK_VERSION
    uint8_t  status;       ///< One of ATECH_CAM_ST_*
    uint32_t frame_len;    ///< Total bytes in the held frame (0 if none)
    uint16_t chunk_index;  ///< Index of the chunk in this packet
    uint16_t chunk_len;    ///< Valid payload bytes after the header
    uint16_t payload_crc;  ///< CRC-16/CCITT-FALSE over those payload bytes
    uint8_t  answering;    ///< The ATECH_CAM_CMD_* this answers
    uint8_t  flags;        ///< ATECH_CAM_FLAG_*
} atech_cam_rsp_t;

_Static_assert(sizeof(atech_cam_cmd_t) == ATECH_CAM_HEADER_BYTES,
               "command header must be exactly ATECH_CAM_HEADER_BYTES");
_Static_assert(sizeof(atech_cam_rsp_t) == ATECH_CAM_HEADER_BYTES,
               "response header must be exactly ATECH_CAM_HEADER_BYTES");

/** Chunks needed to carry a frame of `len` bytes. */
static inline uint16_t atech_cam_chunk_count(uint32_t len) {
    return (uint16_t)((len + ATECH_CAM_CHUNK_BYTES - 1) / ATECH_CAM_CHUNK_BYTES);
}

/**
 * CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final xor).
 *
 * Bitwise rather than table-driven on purpose: at 4 KB per packet the cost is
 * irrelevant next to the 3.3 ms the transaction itself takes, and a table in
 * flash on both sides is one more thing that can drift out of sync.
 */
static inline uint16_t atech_cam_crc16(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

#endif  // ATECH_CAM_LINK_H
