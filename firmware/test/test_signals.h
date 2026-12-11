// Synthetic receiver signals for the unit tests: PWM and PPM as level durations, the form the board's PIO gives.
// Later the loopback generator makes the same signals on real pins.
#pragma once

#include <cstdint>

namespace rc::test {

struct Levels {
    static constexpr int kMax = 128;
    bool high[kMax];
    uint32_t us[kMax];
    int n = 0;
    void clear() { n = 0; }
    void add(bool h, uint32_t t) {
        if (n < kMax) {
            high[n] = h;
            us[n] = t;
            ++n;
        }
    }
};

constexpr uint32_t kPpmPulseUs = 400;
constexpr uint32_t kPpmFrameUs = 22500;

// One PPM frame: for each channel a short pulse and a space (pulse + space = the channel), then the sync.
// pulse_high: the pulses are high (the line idles low), or low.
inline void ppm_frame(Levels& lv, const uint16_t* ch, int n, bool pulse_high) {
    uint32_t used = 0;
    for (int i = 0; i < n; ++i) {
        lv.add(pulse_high, kPpmPulseUs);
        lv.add(!pulse_high, ch[i] - kPpmPulseUs);
        used += ch[i];
    }
    uint32_t sync = kPpmFrameUs > used + 3000 ? kPpmFrameUs - used : 3000;
    if (n == 12) sync = 3000;   // 12 channels do not fit in 22.5 ms: a longer frame
    lv.add(pulse_high, kPpmPulseUs);
    lv.add(!pulse_high, sync - kPpmPulseUs);
}

// One PWM period: low, then the high pulse (a pulse is reported when it ends, after the low before it).
inline void pwm_pulse(Levels& lv, uint32_t pulse_us, uint32_t period_us) {
    lv.add(false, period_us - pulse_us);
    lv.add(true, pulse_us);
}

}  // namespace rc::test
