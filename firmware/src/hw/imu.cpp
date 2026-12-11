#include "hw/imu.h"

#include <cmath>
#include <initializer_list>

#include "bmi2.h"
#include "bmi270.h"
#include "hardware/gpio.h"
#include "hardware/spi.h"
#include "pico/time.h"
#include "pins.h"

namespace imu {

namespace {

constexpr unsigned kSpiHz = 8'000'000;        // the BMI270 allows 10 MHz
constexpr uint32_t kPollUs = 50'000;          // read anyway after this long without a data-ready edge
constexpr float kAccRangeG = BMI2_ACC_RANGE_8G_VAL;
constexpr float kGyrRangeDps = BMI2_GYR_RANGE_2000_VAL;

spi_inst_t* const kSpi = spi0;

bmi2_dev g_dev = {};
State g_state = State::Off;
int8_t g_err = BMI2_OK;
uint32_t g_load_ms = 0;
uint8_t g_internal_status = 0;

Sample g_sample = {};
bool g_have = false;
uint32_t g_samples = 0, g_read_errors = 0, g_polled = 0;
uint64_t g_last_read_us = 0;

uint64_t g_rate_start_us = 0;
uint32_t g_rate_count = 0;
float g_rate_hz = 0.0f;

volatile uint32_t g_int1 = 0;   // edge counts, written by the GPIO interrupt only
volatile uint32_t g_int2 = 0;
volatile bool g_ready = false;  // a data-ready edge since the last read

void on_gpio(uint gpio, uint32_t events) {
    if (!(events & GPIO_IRQ_EDGE_RISE)) return;
    if (gpio == pins::kImuInt1) {
        g_int1 = g_int1 + 1;   // only this interrupt writes it
        g_ready = true;
    } else if (gpio == pins::kImuInt2) {
        g_int2 = g_int2 + 1;
        g_ready = true;
    }
}

// ---- Bosch SensorAPI interface. The API sets bit 7 of reg for reads and asks for one extra (dummy) byte. ----

BMI2_INTF_RETURN_TYPE bmi_read(uint8_t reg, uint8_t* data, uint32_t len, void*) {
    gpio_put(pins::kImuCs, false);
    spi_write_blocking(kSpi, &reg, 1);
    spi_read_blocking(kSpi, 0x00, data, len);
    gpio_put(pins::kImuCs, true);
    return BMI2_INTF_RET_SUCCESS;
}

BMI2_INTF_RETURN_TYPE bmi_write(uint8_t reg, const uint8_t* data, uint32_t len, void*) {
    gpio_put(pins::kImuCs, false);
    spi_write_blocking(kSpi, &reg, 1);
    spi_write_blocking(kSpi, data, len);
    gpio_put(pins::kImuCs, true);
    return BMI2_INTF_RET_SUCCESS;
}

void bmi_delay(uint32_t us, void*) { sleep_us(us); }

float acc_g(int16_t v) { return static_cast<float>(v) * (kAccRangeG / 32768.0f); }
float gyr_dps(int16_t v) { return static_cast<float>(v) * (kGyrRangeDps / 32768.0f); }

int8_t configure() {
    g_dev = {};
    g_dev.intf = BMI2_SPI_INTF;
    g_dev.read = bmi_read;
    g_dev.write = bmi_write;
    g_dev.delay_us = bmi_delay;
    g_dev.intf_ptr = nullptr;
    // Burst size for the 8 KB config upload. Must be even and divide 8192, and every read must fit Bosch's 128-byte
    // buffer with the dummy byte (bmi2_get_regs has no bounds check).
    g_dev.read_write_len = 64;
    g_dev.config_file_ptr = nullptr;   // Bosch's file in bmi270.c

    const uint64_t t0 = time_us_64();
    int8_t r = bmi270_init(&g_dev);    // soft reset, dummy read (SPI), chip ID, config upload and its check
    g_load_ms = static_cast<uint32_t>((time_us_64() - t0) / 1000);
    (void)bmi2_get_regs(BMI2_INTERNAL_STATUS_ADDR, &g_internal_status, 1, &g_dev);
    if (r != BMI2_OK) return r;

    bmi2_sens_config cfg[2] = {};
    cfg[0].type = BMI2_ACCEL;
    cfg[1].type = BMI2_GYRO;
    r = bmi2_get_sensor_config(cfg, 2, &g_dev);
    if (r != BMI2_OK) return r;
    cfg[0].cfg.acc.odr = BMI2_ACC_ODR_200HZ;
    cfg[0].cfg.acc.range = BMI2_ACC_RANGE_8G;
    cfg[0].cfg.acc.bwp = BMI2_ACC_NORMAL_AVG4;
    cfg[0].cfg.acc.filter_perf = BMI2_PERF_OPT_MODE;
    cfg[1].cfg.gyr.odr = BMI2_GYR_ODR_200HZ;
    cfg[1].cfg.gyr.range = BMI2_GYR_RANGE_2000;
    cfg[1].cfg.gyr.bwp = BMI2_GYR_NORMAL_MODE;
    cfg[1].cfg.gyr.noise_perf = BMI2_PERF_OPT_MODE;
    cfg[1].cfg.gyr.filter_perf = BMI2_PERF_OPT_MODE;

    // Both interrupt pins: push-pull, active high, not latched. Data ready goes to INT1; INT2 only for its test.
    bmi2_int_pin_config pin = {};
    r = bmi2_get_int_pin_config(&pin, &g_dev);
    if (r != BMI2_OK) return r;
    pin.pin_type = BMI2_INT_BOTH;
    for (auto& p : pin.pin_cfg) {
        p.input_en = BMI2_INT_INPUT_DISABLE;
        p.lvl = BMI2_INT_ACTIVE_HIGH;
        p.od = BMI2_INT_PUSH_PULL;
        p.output_en = BMI2_INT_OUTPUT_ENABLE;
    }
    pin.int_latch = BMI2_INT_NON_LATCH;
    r = bmi2_set_int_pin_config(&pin, &g_dev);
    if (r != BMI2_OK) return r;
    r = bmi2_map_data_int(BMI2_DRDY_INT, BMI2_INT1, &g_dev);
    if (r != BMI2_OK) return r;

    r = bmi2_set_sensor_config(cfg, 2, &g_dev);
    if (r != BMI2_OK) return r;
    const uint8_t sensors[2] = {BMI2_ACCEL, BMI2_GYRO};
    r = bmi2_sensor_enable(sensors, 2, &g_dev);   // after the configuration (Bosch's note)
    if (r != BMI2_OK) return r;
    return bmi2_set_adv_power_save(BMI2_DISABLE, &g_dev);
}

}  // namespace

void init_bus() {
    spi_init(kSpi, kSpiHz);
    spi_set_format(kSpi, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);   // mode 0
    gpio_set_function(pins::kImuMiso, GPIO_FUNC_SPI);
    gpio_set_function(pins::kImuSck, GPIO_FUNC_SPI);
    gpio_set_function(pins::kImuMosi, GPIO_FUNC_SPI);
    gpio_init(pins::kImuCs);   // CS by hand: it must stay low across the register byte and the data
    gpio_put(pins::kImuCs, true);
    gpio_set_dir(pins::kImuCs, GPIO_OUT);

    for (unsigned p : {pins::kImuInt1, pins::kImuInt2}) {
        gpio_init(p);
        gpio_set_dir(p, GPIO_IN);
        gpio_pull_down(p);   // the BMI270's outputs are off until configured
    }
    gpio_set_irq_enabled_with_callback(pins::kImuInt1, GPIO_IRQ_EDGE_RISE, true, on_gpio);
    gpio_set_irq_enabled(pins::kImuInt2, GPIO_IRQ_EDGE_RISE, true);
}

int8_t start() {
    g_state = State::Loading;
    g_have = false;
    g_samples = g_read_errors = g_polled = 0;
    g_rate_hz = 0.0f;
    g_rate_count = 0;
    g_rate_start_us = time_us_64();
    g_last_read_us = time_us_64();
    g_err = configure();
    if (g_err == BMI2_E_DEV_NOT_FOUND || g_err == BMI2_E_COM_FAIL) {
        g_state = State::Absent;
    } else {
        g_state = g_err == BMI2_OK ? State::Running : State::Error;
    }
    return g_err;
}

void poll() {
    if (g_state != State::Running) return;
    const uint64_t now = time_us_64();
    const bool edge = g_ready;
    if (!edge && now - g_last_read_us < kPollUs) return;
    g_ready = false;
    g_last_read_us = now;

    bmi2_sens_data d = {};
    const int8_t r = bmi2_get_sensor_data(&d, &g_dev);
    if (r != BMI2_OK) {
        ++g_read_errors;
        g_err = r;
        return;
    }
    if (!edge) ++g_polled;
    if (!(d.status & BMI2_DRDY_ACC)) return;   // nothing new
    g_sample = {now, acc_g(d.acc.x), acc_g(d.acc.y), acc_g(d.acc.z), gyr_dps(d.gyr.x), gyr_dps(d.gyr.y),
                gyr_dps(d.gyr.z)};
    g_have = true;
    ++g_samples;

    ++g_rate_count;
    const uint64_t span = now - g_rate_start_us;
    if (span >= 1'000'000) {
        g_rate_hz = static_cast<float>(g_rate_count) * 1e6f / static_cast<float>(span);
        g_rate_count = 0;
        g_rate_start_us = now;
    }
}

State state() { return g_state; }

const char* state_name(State s) {
    switch (s) {
    case State::Off: return "off";
    case State::Absent: return "absent";
    case State::Loading: return "loading";
    case State::Running: return "running";
    case State::Error: return "error";
    }
    return "?";
}

const char* error_name(int8_t e) {
    switch (e) {
    case BMI2_OK: return "ok";
    case BMI2_E_NULL_PTR: return "null pointer";
    case BMI2_E_COM_FAIL: return "SPI communication failed";
    case BMI2_E_DEV_NOT_FOUND: return "device not found (wrong chip ID)";
    case BMI2_E_OUT_OF_RANGE: return "out of range";
    case BMI2_E_ACC_INVALID_CFG: return "invalid accel config";
    case BMI2_E_GYRO_INVALID_CFG: return "invalid gyro config";
    case BMI2_E_ACC_GYR_INVALID_CFG: return "invalid accel/gyro config";
    case BMI2_E_CONFIG_LOAD: return "config file load failed";
    case BMI2_E_SELF_TEST_FAIL: return "self-test failed";
    case BMI2_E_INVALID_INT_PIN: return "invalid interrupt pin";
    default: return "BMI2 error";
    }
}

int8_t last_error() { return g_err; }
uint32_t config_load_ms() { return g_load_ms; }
uint8_t internal_status() { return g_internal_status; }

bool latest(Sample& s) {
    s = g_sample;
    return g_have;
}

uint32_t samples() { return g_samples; }
uint32_t read_errors() { return g_read_errors; }
uint32_t polled_reads() { return g_polled; }
uint32_t int1_edges() { return g_int1; }
uint32_t int2_edges() { return g_int2; }
float rate_hz() { return g_rate_hz; }

int8_t read_chip_id(uint8_t& id) {
    // Straight to the registers, so it works before start(). After power-up the BMI270 is in I2C mode: a CS edge
    // (the first read) switches it to SPI, and that read returns nothing useful.
    uint8_t buf[2] = {};
    const uint8_t reg = BMI2_CHIP_ID_ADDR | BMI2_SPI_RD_MASK;
    bmi_read(reg, buf, 2, nullptr);
    sleep_us(250);   // 200 us for the switch to SPI
    bmi_read(reg, buf, 2, nullptr);
    id = buf[1];     // buf[0] is the dummy byte
    return BMI2_OK;
}

int8_t read_temp_c(float& c) {
    if (g_state != State::Running) return BMI2_E_COM_FAIL;
    int16_t raw = 0;
    const int8_t r = bmi2_get_temperature_data(&raw, &g_dev);
    if (r != BMI2_OK) return r;
    if (static_cast<uint16_t>(raw) == 0x8000u) return BMI2_E_OUT_OF_RANGE;   // no valid value yet
    c = 23.0f + static_cast<float>(raw) / 512.0f;
    return BMI2_OK;
}

int8_t map_data_ready(bool int1, bool int2) {
    if (g_state != State::Running) return BMI2_E_COM_FAIL;
    bmi2_hw_int_pin p = BMI2_INT_NONE;
    if (int1 && int2) {
        p = BMI2_INT_BOTH;
    } else if (int1) {
        p = BMI2_INT1;
    } else if (int2) {
        p = BMI2_INT2;
    }
    // Bosch's call only adds a mapping (it ORs the bits in), apart from BMI2_INT_NONE: clear both pins first.
    const int8_t r = bmi2_map_data_int(BMI2_DRDY_INT, BMI2_INT_NONE, &g_dev);
    if (r != BMI2_OK || p == BMI2_INT_NONE) return r;
    return bmi2_map_data_int(BMI2_DRDY_INT, p, &g_dev);
}

int8_t accel_self_test() {
    if (g_state != State::Running) return BMI2_E_COM_FAIL;
    const int8_t st = bmi2_perform_accel_self_test(&g_dev);   // ends with a soft reset: the config is gone
    const int8_t re = start();
    return st != BMI2_OK ? st : re;
}

const char* gravity_axis(const Sample& s) {
    const float a[3] = {s.ax, s.ay, s.az};
    static const char* const kNames[3][2] = {{"+X", "-X"}, {"+Y", "-Y"}, {"+Z", "-Z"}};
    int best = 0;
    for (int i = 1; i < 3; ++i) {
        if (std::fabs(a[i]) > std::fabs(a[best])) best = i;
    }
    // Clearly vertical: that axis carries most of 1 g and the others little (within about 25 degrees).
    const float m = std::fabs(a[best]);
    if (m < 0.8f || m > 1.2f) return "?";
    for (int i = 0; i < 3; ++i) {
        if (i != best && std::fabs(a[i]) > 0.45f) return "?";
    }
    return kNames[best][a[best] > 0 ? 0 : 1];
}

}  // namespace imu
