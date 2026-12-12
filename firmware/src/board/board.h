// Board start-up, the status LED and the simple sense inputs.
#pragma once

#include <cstdint>

namespace board {

// Pins to safe states: both 5 V regulators off, the LED, the ADC.
void init();

void led_set(bool on);

// The 5 V servo regulators (U5 left, U6 right). servo_reg_set drives SERVO_EN_x and checks nothing: callers check
// the battery first (commands.cpp `reg`, and the guard in main.cpp).
enum class Side : uint8_t { Left, Right };
void servo_reg_set(Side side, bool on);
bool servo_reg_on(Side side);        // what the MCU drives on EN; whether the output is up is power_good_*

bool vbus();               // USB has power (VBUS_SENSE)
bool power_good_left();    // U5 power-good. Reads high with no battery too (PLAN.md section 2)
bool power_good_right();   // U6 power-good
uint16_t vbat_raw();       // ADC0, 12 bits
float vbat_volts();        // the battery voltage at the XT60, from the 47k / 10k divider
float chip_temp_c();       // the RP2350's own temperature sensor (about +-5 C)

const char* name();        // "servo_driver"
const char* chip();        // "RP2350B"

}  // namespace board
