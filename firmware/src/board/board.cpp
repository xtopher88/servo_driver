#include "board/board.h"

#include <initializer_list>

#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "pins.h"

namespace board {

namespace {
constexpr float kAdcRef = 3.3f;
constexpr float kAdcFull = 4095.0f;
constexpr float kVbatDivider = (47.0f + 10.0f) / 10.0f;   // R9 47k over R10 10k; Q1 only isolates
constexpr unsigned kTempAdcInput = ADC_TEMPERATURE_CHANNEL_NUM;   // 8 on the RP2350B

uint16_t adc_read_input(unsigned input) {
    adc_select_input(input);
    (void)adc_read();   // the first conversion after switching input settles the sample capacitor
    uint32_t sum = 0;
    for (int i = 0; i < 8; ++i) sum += adc_read();
    return static_cast<uint16_t>(sum / 8);
}
}  // namespace

void init() {
    // Both 5 V regulators off. The board pulls the enables down too; drive them low as well. Only `reg` turns them
    // on, and only with a battery (STATUS.md "The 5 V regulators / Firmware").
    for (unsigned en : {pins::kServoEnLeft, pins::kServoEnRight}) {
        gpio_init(en);
        gpio_put(en, false);
        gpio_set_dir(en, GPIO_OUT);
    }
    for (unsigned in : {pins::kServoPgLeft, pins::kServoPgRight, pins::kVbusSense}) {
        gpio_init(in);
        gpio_set_dir(in, GPIO_IN);
        gpio_disable_pulls(in);   // all three have resistors on the board
    }
    gpio_init(pins::kStatusLed);
    gpio_set_dir(pins::kStatusLed, GPIO_OUT);
    gpio_put(pins::kStatusLed, false);

    adc_init();
    adc_gpio_init(pins::kVbatSense);
    adc_set_temp_sensor_enabled(true);
}

void led_set(bool on) { gpio_put(pins::kStatusLed, on); }

static unsigned en_pin(Side side) { return side == Side::Left ? pins::kServoEnLeft : pins::kServoEnRight; }
void servo_reg_set(Side side, bool on) { gpio_put(en_pin(side), on); }
bool servo_reg_on(Side side) { return gpio_get_out_level(en_pin(side)); }

bool vbus() { return gpio_get(pins::kVbusSense); }
bool power_good_left() { return gpio_get(pins::kServoPgLeft); }
bool power_good_right() { return gpio_get(pins::kServoPgRight); }

uint16_t vbat_raw() { return adc_read_input(pins::kVbatAdcInput); }

float vbat_volts() { return static_cast<float>(vbat_raw()) * (kAdcRef / kAdcFull) * kVbatDivider; }

float chip_temp_c() {
    const float v = static_cast<float>(adc_read_input(kTempAdcInput)) * (kAdcRef / kAdcFull);
    return 27.0f - (v - 0.706f) / 0.001721f;   // RP2350 datasheet, section 12.4.6
}

const char* name() { return "servo_driver"; }
const char* chip() { return "RP2350B"; }

}  // namespace board
