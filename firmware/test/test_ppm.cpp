#include <initializer_list>

#include "input/pulse.h"
#include "test.h"
#include "test_signals.h"

using namespace rc;

namespace {

struct Seen {
    int channels = 0;    // Channel results
    int frames = 0;
    int bad = 0;
    int frame_size = 0;  // `index` of the last Frame
    uint16_t us[16] = {};
};

void run(PpmDecoder& d, const test::Levels& lv, Seen& s) {
    for (int i = 0; i < lv.n; ++i) {
        int index = 0;
        uint16_t v = 0;
        switch (d.feed(lv.high[i], lv.us[i], index, v)) {
        case PpmDecoder::Result::Channel:
            ++s.channels;
            if (index < 16) s.us[index] = v;
            break;
        case PpmDecoder::Result::Frame:
            ++s.frames;
            s.frame_size = index;
            break;
        case PpmDecoder::Result::Bad: ++s.bad; break;
        case PpmDecoder::Result::None: break;
        }
    }
}

}  // namespace

RC_TEST(ppm_8_channels_both_polarities) {
    const uint16_t ch[8] = {1000, 1100, 1250, 1500, 1600, 1750, 1900, 2000};
    for (bool pulse_high : {true, false}) {
        static test::Levels lv;
        lv.clear();
        for (int f = 0; f < 3; ++f) test::ppm_frame(lv, ch, 8, pulse_high);
        PpmDecoder d;
        Seen s;
        run(d, lv, s);
        CHECK_EQ(s.frames, 2);   // the first frame only finds the sync
        CHECK_EQ(s.frame_size, 8);
        CHECK_EQ(s.bad, 0);
        CHECK_EQ(d.channels(), 8);
        for (int i = 0; i < 8; ++i) CHECK_EQ(s.us[i], ch[i]);
    }
}

RC_TEST(ppm_4_and_12_channels) {
    const uint16_t ch[12] = {1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000, 1500};
    for (int n : {4, 12}) {
        static test::Levels lv;
        lv.clear();
        for (int f = 0; f < 3; ++f) test::ppm_frame(lv, ch, n, true);
        PpmDecoder d;
        Seen s;
        run(d, lv, s);
        CHECK_EQ(s.frames, 2);
        CHECK_EQ(s.frame_size, n);
        CHECK_EQ(s.us[n - 1], ch[n - 1]);
    }
}

RC_TEST(ppm_channel_given_when_it_ends) {
    const uint16_t ch[6] = {1100, 1200, 1300, 1400, 1500, 1600};
    static test::Levels lv;
    lv.clear();
    test::ppm_frame(lv, ch, 6, true);   // finds the sync
    PpmDecoder d;
    Seen s;
    run(d, lv, s);
    // The next frame's first pulse and space: channel 1 is out at once, before the frame ends.
    int index = -1;
    uint16_t v = 0;
    CHECK(d.feed(true, 400, index, v) == PpmDecoder::Result::None);
    CHECK(d.feed(false, 700, index, v) == PpmDecoder::Result::Channel);
    CHECK_EQ(index, 0);
    CHECK_EQ(v, 1100);
}

RC_TEST(ppm_bad_channel_refused_then_recovers) {
    const uint16_t good[6] = {1100, 1200, 1300, 1400, 1500, 1600};
    const uint16_t bad[6] = {1100, 1200, 2600, 1400, 1500, 1600};   // 2600: too long for a channel, so it reads
                                                                    // as an early sync: two short frames
    static test::Levels lv;
    lv.clear();
    test::ppm_frame(lv, good, 6, true);
    test::ppm_frame(lv, bad, 6, true);
    test::ppm_frame(lv, good, 6, true);
    test::ppm_frame(lv, good, 6, true);
    PpmDecoder d;
    Seen s;
    run(d, lv, s);
    CHECK(s.bad >= 1);
    CHECK(s.frames >= 1);
    CHECK_EQ(s.frame_size, 6);
}

RC_TEST(ppm_ignores_pwm) {
    static test::Levels lv;
    lv.clear();
    for (int f = 0; f < 10; ++f) test::pwm_pulse(lv, 1500, 20000);
    PpmDecoder d;
    Seen s;
    run(d, lv, s);
    CHECK_EQ(s.frames, 0);
    CHECK_EQ(s.channels, 0);
}
