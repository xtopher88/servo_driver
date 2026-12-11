// Receiver signal generator, for testing the S-BUS / i-bus input with no receiver and no battery.
// It sends frames from the ESP32 header's TX pin (J24 pin 3, UART1 TX on GPIO42). One jumper wire from J24 pin 3 to
// J3 pin 3 (S) loops them into the receiver input. Do not use it with an ESP32 plugged into J24.
//
// Channel values (the same for every protocol, so a test can check them):
//   CH1 sweeps 1000..2000..1000 us over 2 s; CHn (n >= 2) = 1000 + 50 * n us (CH2 1100, CH3 1150, ... CH16 1800).
#pragma once

#include <cstdint>

namespace rc_gen {

enum class Mode : uint8_t { Off, Ibus, SbusInverted, SbusNormal };

void set(Mode mode, bool failsafe = false);   // failsafe: S-BUS frames carry the failsafe flag
Mode mode();
bool failsafe();
const char* mode_name(Mode m);                // "off", "ibus", "sbus-inverted", "sbus"
bool mode_from_name(const char* s, Mode& m);
void poll(uint32_t now_ms);                   // from the main loop: sends a frame when one is due
uint32_t frames_sent();

uint16_t channel_us(int ch, uint32_t now_ms); // ch counts from 0
constexpr uint32_t kIbusPeriodMs = 7;
constexpr uint32_t kSbusPeriodMs = 14;

}  // namespace rc_gen
