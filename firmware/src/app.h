// State shared by the main loop and the console commands.
#pragma once

#include <cstdint>

#include "input/receiver.h"

namespace app {

enum class LedMode : uint8_t { Auto, On, Off };
enum class Reset : uint8_t { None, Bootsel, Reboot };

constexpr uint32_t kLossTimeoutMs = 100;   // no good frame for this long, or the failsafe flag: link lost

// 5 V regulator battery rules for bench testing (STATUS.md "The 5 V regulators / Firmware"): `reg ... on` needs at
// least kRegMinV at the XT60, and the main loop turns both off after kRegCutoffMs below it.
constexpr float kRegMinV = 6.0f;
constexpr uint32_t kRegCutoffMs = 100;

struct State {
    LedMode led_mode = LedMode::Auto;
    Reset reset = Reset::None;         // done by the main loop once the reply has gone out
    uint32_t loop_max_us = 0;          // longest main-loop pass since `status` last read it
    bool loop_max_clear = false;

    bool reg_cutoff = false;           // the battery guard turned the 5 V regulators off (cleared by `reg ... on`)

    rc::Receiver rx;                   // auto-detect and the S-BUS / i-bus decoders; the main loop feeds it

    bool link_lost(uint32_t now_ms) const { return rx.link_lost(now_ms, kLossTimeoutMs); }
};

extern State g;

uint32_t now_ms();

// Everything the main loop does apart from the console: the receiver, the generator, the IMU, the LED.
// Commands that wait (tests, streams) call it so the board keeps running meanwhile.
void background();

}  // namespace app
