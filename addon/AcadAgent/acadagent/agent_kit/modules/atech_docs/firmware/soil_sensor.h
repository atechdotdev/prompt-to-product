/**
 * @file soil_sensor.h
 * @brief Soil Moisture Sensor module for Atech
 *
 * A two-prong galvanic soil probe with an on-board CH32V003 co-processor that
 * presents itself as an I2C slave. The co-processor owns the analog front end
 * and the status LED; this driver reads its registers and turns them into
 * moisture.
 *
 * Uses a background FreeRTOS task to poll the module and cache results —
 * public getters return cached values instantly and never block.
 *
 * Specifications:
 * - Measurement: soil resistance between two prongs, 100k sense resistor
 * - Useful band: ~5k to ~1M ohms
 * - Interface: I2C (100-400kHz)
 * - Address: 0x37
 * - Update rate: 250 ms on the module, polled every 200 ms here
 *
 * Athera Connector:
 * - Line A: SDA
 * - Line B: SCL
 */

#ifndef SOIL_SENSOR_MODULE_H
#define SOIL_SENSOR_MODULE_H

#include <i2c_interface.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

class SoilSensor {
public:
    static constexpr uint8_t ADDR_DEFAULT = 0x37;

    /** Full scale of the module's oversampled raw reading (64 x 10-bit). */
    static constexpr uint16_t RAW_FULL_SCALE = 65472;

    /** Value of the on-board sense resistor, in ohms. */
    static constexpr float SENSE_RESISTOR = 100000.0f;

    /** readResistance() saturates here rather than returning infinity. */
    static constexpr float RESISTANCE_MAX = 10000000.0f;

    /**
     * @brief Construct the soil sensor
     * @param i2c Pointer to I2C interface
     * @param address I2C address (default 0x37)
     */
    SoilSensor(I2CInterface* i2c, uint8_t address = ADDR_DEFAULT);

    /**
     * @brief Initialise the module and start the background polling task
     * @return true if the module answered with the expected identity
     */
    bool begin();

    /** @brief Check the module is responding on the bus */
    bool isConnected();

    // ---- readings ----------------------------------------------------------

    /**
     * @brief Calibrated moisture, 0-100 %
     *
     * 0 % is the dry calibration point, 100 % the wet one. Mapped on a log
     * scale in conductance, which is what tracks water content — see
     * readConductance(). Returns 0 until the first successful read.
     */
    float readMoisture();

    /**
     * @brief Raw oversampled ADC reading, 0 to RAW_FULL_SCALE
     *
     * HIGH means DRY. This is the number to record when calibrating.
     */
    uint16_t readRaw();

    /**
     * @brief Resistance between the prongs, in ohms
     *
     * Saturates at RESISTANCE_MAX; check isDry() to tell a genuine reading
     * from a pinned one.
     */
    float readResistance();

    /** @brief Conductance between the prongs, in microsiemens */
    float readConductance();

    /** @brief True when the probe reads open — in air, or not in contact */
    bool isDry();

    /** @brief True when the probe reads shorted — standing water, or a short */
    bool isSaturated();

    /**
     * @brief Spread of the last sample burst, in raw counts
     *
     * Near zero is a settled probe. Tens or hundreds means electrical noise or
     * a bad contact, and the reading should not be trusted.
     */
    uint8_t readNoise();

    /** @brief True if the module has completed at least one measurement */
    bool hasReading();

    // ---- calibration -------------------------------------------------------

    /**
     * @brief Set both calibration points from previously recorded raw values
     * @param dryRaw  Raw reading with the probe in air
     * @param wetRaw  Raw reading with the prongs in water
     *
     * Ignored unless dryRaw > wetRaw, since the reading is inverted.
     */
    void setCalibration(uint16_t dryRaw, uint16_t wetRaw);

    /** @brief Record the current reading as the dry (0 %) point */
    bool calibrateDry();

    /** @brief Record the current reading as the wet (100 %) point */
    bool calibrateWet();

    uint16_t dryCalibration() const { return _dryRaw; }
    uint16_t wetCalibration() const { return _wetRaw; }

    // ---- status LED --------------------------------------------------------

    /**
     * @brief Take over the on-module status LED and set a colour
     *
     * Switches the module out of its automatic moisture gradient — see
     * setStatusAuto(). Values are 0-255; the LED is small and close to the
     * eye, so keep them low.
     */
    bool setStatusColor(uint8_t r, uint8_t g, uint8_t b);

    /**
     * @brief Hand the status LED back to the module
     *
     * In automatic mode the LED is a continuous ramp from the dry calibration
     * point to the wet one:
     *
     *   red -> amber -> green -> cyan -> blue
     *   dry             moist           submerged
     *
     * Green is the midpoint, so a well-watered pot sits green and you can read
     * "drying out" or "getting waterlogged" at a glance without an app.
     *
     * A probe reading fully open — in air, or not in contact — shows dim white
     * instead, which the ramp never produces.
     *
     * The module places the ramp using the calibration this driver pushes to
     * it, so the colour always agrees with readMoisture().
     */
    bool setStatusAuto();

    /**
     * @brief Turn the status LED off
     *
     * Overrides both the automatic ramp and any colour set with
     * setStatusColor(), so it works whichever mode the LED was in.
     * setStatusAuto() turns it back on.
     *
     * The WS2812 still draws its ~1 mA quiescent current — this makes it dark,
     * not unpowered.
     */
    bool setStatusOff();

    /**
     * @brief Brightness of the automatic ramp, 0-255 (default 24)
     *
     * Only affects automatic mode; a colour set with setStatusColor() is used
     * as given. 24 is a comfortable indoor glow — the LED is small and close
     * to the eye, and full scale is genuinely unpleasant to look at. Raise it
     * for daylight or behind a diffuser.
     *
     * 0 also goes dark, but prefer setStatusOff() for that: it survives a
     * later brightness change and reads more clearly at the call site.
     */
    bool setStatusBrightness(uint8_t brightness);

    // ---- tuning ------------------------------------------------------------

    /**
     * @brief How often the module measures, in milliseconds (10-2550)
     *
     * The probe is only energised while measuring, so a longer period means
     * less electrolysis and a longer-lived probe. 250 ms is the default, which
     * is a ~3 % duty cycle — responsive enough to feel live while testing, and
     * still 30x gentler than a permanently energised divider.
     *
     * For a probe that will sit in a pot for months, 1000 ms or slower costs
     * you nothing: soil does not change in a second.
     */
    bool setSamplePeriod(uint16_t ms);

    /**
     * @brief Smoothing applied on the module, 0 (none) to 4 (heaviest)
     *
     * Only applies below the slew threshold — see setSlewThreshold().
     */
    bool setSmoothing(uint8_t shift);

    /**
     * @brief Change big enough to bypass smoothing, in raw counts (default 2048)
     *
     * A jump this large is treated as a real event rather than noise, and the
     * filter snaps straight to it instead of easing over several samples. It is
     * what makes the reading track immediately when the probe goes into water,
     * while small drifts stay smoothed.
     *
     * Lower it for a snappier response, raise it if a noisy probe is producing
     * visible jumps. 0 disables snapping entirely.
     */
    bool setSlewThreshold(uint16_t counts);

    /** @brief Force an immediate measurement rather than waiting for the timer */
    bool triggerMeasurement();

    // Background task function (public for static callback, do not call directly)
    void _pollTaskLoop();

private:
    I2CInterface* _i2c;
    uint8_t       _address;
    TaskHandle_t  _pollTask;

    volatile uint16_t _raw;
    volatile uint8_t  _status;
    volatile uint8_t  _noise;
    volatile bool     _valid;

    uint16_t _dryRaw;
    uint16_t _wetRaw;

    bool _readBlock();
    bool _writeReg(uint8_t reg, uint8_t value);
    bool _pushCalibration();
    static float _conductanceIndex(uint16_t raw);
};

#endif // SOIL_SENSOR_MODULE_H
