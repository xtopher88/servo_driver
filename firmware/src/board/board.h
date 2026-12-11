// Board start-up, the status LED and the simple sense inputs.
#pragma once

#include <cstdint>

namespace board {

// Pins to safe states: both 5 V regulators held off (this firmware never turns them on), the LED, the ADC.
void init();

void led_set(bool on);

bool vbus();               // USB has power (VBUS_SENSE)
bool power_good_left();    // U5 power-good. Reads high with no battery too (PLAN.md section 2)
bool power_good_right();   // U6 power-good
uint16_t vbat_raw();       // ADC0, 12 bits
float vbat_volts();        // the battery voltage at the XT60, from the 47k / 10k divider
float chip_temp_c();       // the RP2350's own temperature sensor (about +-5 C)

const char* name();        // "servo_driver"
const char* chip();        // "RP2350B"

}  // namespace board
