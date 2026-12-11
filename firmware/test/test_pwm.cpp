#include "input/pulse.h"
#include "test.h"

using namespace rc;

RC_TEST(pwm_valid_pulses) {
    PwmDecoder d;
    uint16_t v = 0;
    CHECK(d.feed(false, 18500, v) == PwmDecoder::Result::None);
    CHECK(d.feed(true, 1500, v) == PwmDecoder::Result::Pulse);
    CHECK_EQ(v, 1500);
    CHECK(d.feed(false, 19000, v) == PwmDecoder::Result::None);
    CHECK(d.feed(true, 1000, v) == PwmDecoder::Result::Pulse);
    CHECK_EQ(v, 1000);
    CHECK(d.feed(false, 500, v) == PwmDecoder::Result::None);   // 400 Hz, 2000 us
    CHECK(d.feed(true, 2000, v) == PwmDecoder::Result::Pulse);
}

RC_TEST(pwm_first_pulse_needs_the_low_before_it) {
    PwmDecoder d;
    uint16_t v = 0;
    CHECK(d.feed(true, 1500, v) == PwmDecoder::Result::Bad);
}

RC_TEST(pwm_out_of_range) {
    PwmDecoder d;
    uint16_t v = 0;
    d.feed(false, 18000, v);
    CHECK(d.feed(true, 700, v) == PwmDecoder::Result::Bad);     // too short
    d.feed(false, 18000, v);
    CHECK(d.feed(true, 2300, v) == PwmDecoder::Result::Bad);    // too long
    d.feed(false, 30000, v);
    CHECK(d.feed(true, 1500, v) == PwmDecoder::Result::Bad);    // under 40 Hz
    d.feed(false, 400, v);
    CHECK(d.feed(true, 1500, v) == PwmDecoder::Result::Bad);    // over 400 Hz: looks like PPM, not PWM
}
