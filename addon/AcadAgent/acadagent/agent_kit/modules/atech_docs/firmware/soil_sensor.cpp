/**
 * @file soil_sensor.cpp
 * @brief Soil Moisture Sensor implementation for Atech
 *
 * A background FreeRTOS task polls the module's register block every 500 ms.
 * Public methods return cached values for non-blocking access.
 *
 * The measurement chain, end to end:
 *
 *   3V3 --[ 100k ]--+-- CH32V003 ADC
 *                   |
 *               prong ~ soil ~ prong -- GND
 *
 * so raw = FULL * R_soil / (R_soil + 100k), and HIGH means DRY.
 */

#include "soil_sensor.h"
#include <Arduino.h>
#include <math.h>

// Register map — must match firmware/soil/soil_sensor.c
static constexpr uint8_t REG_WHOAMI    = 0x00;
static constexpr uint8_t REG_VERSION   = 0x01;
static constexpr uint8_t REG_STATUS    = 0x02;
static constexpr uint8_t REG_SEQ       = 0x03;
static constexpr uint8_t REG_RAW_LO    = 0x04;
static constexpr uint8_t REG_RAW_HI    = 0x05;
static constexpr uint8_t REG_NOISE     = 0x06;
static constexpr uint8_t REG_SLEW      = 0x07;
static constexpr uint8_t REG_CONFIG    = 0x08;
static constexpr uint8_t REG_PERIOD    = 0x09;
static constexpr uint8_t REG_SETTLE    = 0x0A;
static constexpr uint8_t REG_AVG_SHIFT = 0x0B;
static constexpr uint8_t REG_CAL_DRY   = 0x0C;   // 4 bytes: dry LO/HI, wet LO/HI
static constexpr uint8_t REG_LED_R     = 0x10;
static constexpr uint8_t REG_LED_G     = 0x11;
static constexpr uint8_t REG_LED_B     = 0x12;
static constexpr uint8_t REG_LED_SHOW  = 0x13;
static constexpr uint8_t REG_LED_BRIGHT= 0x14;

static constexpr uint8_t WHOAMI_VALUE  = 0x37;

static constexpr uint8_t STATUS_VALID  = 0x01;
static constexpr uint8_t STATUS_SAT    = 0x02;
static constexpr uint8_t STATUS_OPEN   = 0x04;

static constexpr uint8_t CFG_LED_AUTO  = 0x01;
static constexpr uint8_t CFG_IDLE_CLAMP= 0x02;
static constexpr uint8_t CFG_FORCE     = 0x04;
static constexpr uint8_t CFG_OPEN_WHITE= 0x08;
static constexpr uint8_t CFG_LED_OFF   = 0x10;

static constexpr uint8_t CFG_AUTO_LED_DEFAULT =
    CFG_LED_AUTO | CFG_IDLE_CLAMP | CFG_OPEN_WHITE;

// Defaults, derived from the divider rather than guessed:
//   dry  62000 -> ratio 0.947 -> R_soil ~1.8M   (bone dry / in air)
//   wet   3000 -> ratio 0.046 -> R_soil ~4.8k   (saturated)
// Both are conservative. Calibrate against the soil you actually care about.
static constexpr uint16_t DEFAULT_DRY_RAW = 62000;
static constexpr uint16_t DEFAULT_WET_RAW = 3000;

static void pollTaskTrampoline(void* param) {
    ((SoilSensor*)param)->_pollTaskLoop();
}

SoilSensor::SoilSensor(I2CInterface* i2c, uint8_t address)
    : _i2c(i2c)
    , _address(address)
    , _pollTask(nullptr)
    , _raw(0)
    , _status(0)
    , _noise(0)
    , _valid(false)
    , _dryRaw(DEFAULT_DRY_RAW)
    , _wetRaw(DEFAULT_WET_RAW)
{
}

bool SoilSensor::begin() {
    // The co-processor runs a WS2812 self-test before it brings up its I2C
    // slave, so it is not on the bus for the first ~400 ms after power-on.
    vTaskDelay(pdMS_TO_TICKS(500));

    uint8_t whoami = 0;
    if (!_i2c->readRegister(_address, REG_WHOAMI, &whoami)) {
        Serial.println("Soil sensor not responding!");
        return false;
    }
    if (whoami != WHOAMI_VALUE) {
        Serial.printf("Soil sensor bad WHO_AM_I: 0x%02X\n", whoami);
        return false;
    }

    xTaskCreatePinnedToCore(
        pollTaskTrampoline,
        "SoilSensor",
        2560,
        this,
        1,
        &_pollTask,
        0
    );

    // Keep the module's LED gradient in step with our own calibration, so the
    // colour on the board and the number in the app never disagree.
    _pushCalibration();

    Serial.println("Soil sensor initialized");
    return true;
}

bool SoilSensor::isConnected() {
    return _i2c->devicePresent(_address);
}

// ========== Readings ==========

uint16_t SoilSensor::readRaw()   { return _raw; }
uint8_t  SoilSensor::readNoise() { return _noise; }
bool     SoilSensor::hasReading(){ return _valid; }
bool     SoilSensor::isDry()     { return (_status & STATUS_OPEN) != 0; }
bool     SoilSensor::isSaturated(){ return (_status & STATUS_SAT) != 0; }

float SoilSensor::readResistance() {
    uint16_t raw = _raw;
    if (raw == 0) return 0.0f;

    // raw/FULL = R / (R + Rs)  =>  R = Rs * raw / (FULL - raw)
    if (raw >= RAW_FULL_SCALE) return RESISTANCE_MAX;

    float r = SENSE_RESISTOR * (float)raw / (float)(RAW_FULL_SCALE - raw);
    return (r > RESISTANCE_MAX) ? RESISTANCE_MAX : r;
}

float SoilSensor::readConductance() {
    float r = readResistance();
    if (r <= 0.0f) return 0.0f;
    return 1000000.0f / r;          // microsiemens
}

/**
 * Conductance in units of 1/SENSE_RESISTOR, straight from the raw code:
 *
 *     K = (FULL - raw) / raw  =  Rs / R_soil
 *
 * Dimensionless, cheap, and monotonic with water content. Working in K rather
 * than in raw is what makes the calibration curve behave — raw is a hyperbolic
 * function of resistance, so a straight line drawn through it in raw-space
 * squeezes the entire wet half of the range into a few percent.
 */
float SoilSensor::_conductanceIndex(uint16_t raw) {
    if (raw == 0) raw = 1;
    if (raw >= RAW_FULL_SCALE) raw = RAW_FULL_SCALE - 1;
    return (float)(RAW_FULL_SCALE - raw) / (float)raw;
}

float SoilSensor::readMoisture() {
    if (!_valid) return 0.0f;

    float k    = _conductanceIndex(_raw);
    float kDry = _conductanceIndex(_dryRaw);
    float kWet = _conductanceIndex(_wetRaw);

    if (!(kWet > kDry) || kDry <= 0.0f || k <= 0.0f) return 0.0f;

    // Conductance spans nearly three decades between dry and saturated, and
    // soil moisture tracks it far closer to logarithmically than linearly. A
    // linear map here would report single digits for damp soil.
    float pct = 100.0f * logf(k / kDry) / logf(kWet / kDry);

    if (pct < 0.0f)   pct = 0.0f;
    if (pct > 100.0f) pct = 100.0f;
    return pct;
}

// ========== Calibration ==========

void SoilSensor::setCalibration(uint16_t dryRaw, uint16_t wetRaw) {
    // The reading is inverted, so dry must sit above wet. A swapped pair would
    // otherwise produce a silently reversed scale.
    if (dryRaw <= wetRaw) {
        Serial.println("Soil sensor: ignoring calibration, dry must exceed wet");
        return;
    }
    _dryRaw = dryRaw;
    _wetRaw = wetRaw;
    _pushCalibration();
}

bool SoilSensor::calibrateDry() {
    if (!_valid) return false;
    uint16_t raw = _raw;
    if (raw <= _wetRaw) return false;
    _dryRaw = raw;
    _pushCalibration();
    return true;
}

bool SoilSensor::calibrateWet() {
    if (!_valid) return false;
    uint16_t raw = _raw;
    if (raw >= _dryRaw) return false;
    _wetRaw = raw;
    _pushCalibration();
    return true;
}

// ========== Status LED ==========

bool SoilSensor::setStatusColor(uint8_t r, uint8_t g, uint8_t b) {
    // Clears both LED_AUTO and LED_OFF — the host is driving it now.
    if (!_writeReg(REG_CONFIG, CFG_IDLE_CLAMP)) return false;

    uint8_t rgb[3] = { r, g, b };
    if (!_i2c->writeRegister(_address, REG_LED_R, rgb, sizeof(rgb))) return false;
    return _writeReg(REG_LED_SHOW, 1);
}

bool SoilSensor::setStatusAuto() {
    return _writeReg(REG_CONFIG, CFG_AUTO_LED_DEFAULT);
}

bool SoilSensor::setStatusOff() {
    // LED_OFF wins over both the ramp and any host colour, so this works
    // whichever mode the LED was in, and setStatusAuto() undoes it.
    return _writeReg(REG_CONFIG, CFG_AUTO_LED_DEFAULT | CFG_LED_OFF);
}

bool SoilSensor::setStatusBrightness(uint8_t brightness) {
    return _writeReg(REG_LED_BRIGHT, brightness);
}

// ========== Tuning ==========

bool SoilSensor::setSamplePeriod(uint16_t ms) {
    uint16_t units = ms / 10;
    if (units < 1)   units = 1;
    if (units > 255) units = 255;
    return _writeReg(REG_PERIOD, (uint8_t)units);
}

bool SoilSensor::setSmoothing(uint8_t shift) {
    if (shift > 4) shift = 4;
    return _writeReg(REG_AVG_SHIFT, shift);
}

bool SoilSensor::setSlewThreshold(uint16_t counts) {
    uint16_t units = counts >> 8;
    if (units > 255) units = 255;
    return _writeReg(REG_SLEW, (uint8_t)units);
}

bool SoilSensor::triggerMeasurement() {
    uint8_t config = 0;
    if (!_i2c->readRegister(_address, REG_CONFIG, &config)) return false;
    return _writeReg(REG_CONFIG, config | CFG_FORCE);
}

// ========== Background task ==========

void SoilSensor::_pollTaskLoop() {
    while (true) {
        _readBlock();
        // The module measures every 250 ms by default. Polling slightly faster
        // than that keeps the cache within one measurement of the truth without
        // the two rates beating against each other.
        vTaskDelay(pdMS_TO_TICKS(200));
    }
}

// ========== Private ==========

bool SoilSensor::_readBlock() {
    uint8_t buf[7];   // 0x00 WHOAMI .. 0x06 NOISE

    if (_i2c->readRegister(_address, REG_WHOAMI, buf, sizeof(buf)) != sizeof(buf)) {
        return false;
    }
    if (buf[REG_WHOAMI] != WHOAMI_VALUE) return false;

    // The co-processor publishes these four bytes with interrupts masked, so
    // this pair is always from one measurement — no need to re-read on SEQ.
    _status = buf[REG_STATUS];
    _raw    = (uint16_t)buf[REG_RAW_LO] | ((uint16_t)buf[REG_RAW_HI] << 8);
    _noise  = buf[REG_NOISE];
    _valid  = (_status & STATUS_VALID) != 0;

    return true;
}

bool SoilSensor::_writeReg(uint8_t reg, uint8_t value) {
    return _i2c->writeRegister(_address, reg, value);
}

// The module needs the two calibration points to place the LED gradient. It
// holds them in RAM only, so they go down again on every begin().
bool SoilSensor::_pushCalibration() {
    uint8_t buf[4] = {
        (uint8_t)(_dryRaw & 0xFF), (uint8_t)(_dryRaw >> 8),
        (uint8_t)(_wetRaw & 0xFF), (uint8_t)(_wetRaw >> 8)
    };
    return _i2c->writeRegister(_address, REG_CAL_DRY, buf, sizeof(buf));
}
