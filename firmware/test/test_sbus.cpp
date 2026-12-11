#include <initializer_list>

#include "input/sbus.h"
#include "test.h"

using namespace rc;

namespace {

uint16_t g_raw[SbusParser::kChannels];
uint8_t g_frame[SbusParser::kFrameSize];

void make(uint8_t flags) {
    for (int i = 0; i < SbusParser::kChannels; ++i) g_raw[i] = static_cast<uint16_t>(172 + i * 109);   // 172..1807
    sbus_encode(g_raw, flags, g_frame);
}

int feed_all(SbusParser& p, const uint8_t* data, size_t n, ChannelFrame& out) {
    int frames = 0;
    for (size_t i = 0; i < n; ++i) {
        if (p.feed(data[i], out)) ++frames;
    }
    return frames;
}

}  // namespace

RC_TEST(sbus_scale) {
    CHECK_EQ(sbus_to_us(992), 1500);
    CHECK_EQ(sbus_to_us(172), 987);    // 987.5, rounded away from the centre
    CHECK_EQ(sbus_to_us(1811), 2012);
    CHECK_EQ(sbus_to_us(1792), 2000);
    CHECK_EQ(sbus_to_us(192), 1000);
    for (uint16_t us = 990; us <= 2010; ++us) {
        const int back = sbus_to_us(sbus_from_us(us));
        CHECK(back >= us - 1 && back <= us + 1);   // within one S-BUS step (0.625 us)
    }
}

RC_TEST(sbus_all_channels_round_trip) {
    make(0);
    SbusParser p;
    ChannelFrame out{};
    for (size_t i = 0; i + 1 < sizeof g_frame; ++i) CHECK(!p.feed(g_frame[i], out));   // not before the end byte
    CHECK(p.feed(g_frame[sizeof g_frame - 1], out));
    CHECK_EQ(out.count, 16);
    for (int i = 0; i < SbusParser::kChannels; ++i) CHECK_EQ(out.us[i], sbus_to_us(g_raw[i]));
    CHECK(!out.ch17 && !out.ch18 && !out.failsafe && !out.frame_lost);
}

RC_TEST(sbus_flags) {
    make(kSbusFlagCh17 | kSbusFlagFailsafe);
    SbusParser p;
    ChannelFrame out{};
    CHECK_EQ(feed_all(p, g_frame, sizeof g_frame, out), 1);
    CHECK(out.ch17);
    CHECK(!out.ch18);
    CHECK(out.failsafe);
    CHECK(!out.frame_lost);
    make(kSbusFlagCh18 | kSbusFlagFrameLost);
    CHECK_EQ(feed_all(p, g_frame, sizeof g_frame, out), 1);
    CHECK(out.ch18 && out.frame_lost && !out.failsafe);
    CHECK_EQ(p.lost_flags(), 1u);
}

RC_TEST(sbus2_end_bytes_accepted) {
    make(0);
    SbusParser p;
    ChannelFrame out{};
    for (uint8_t end : {0x04, 0x14, 0x24, 0x34}) {
        g_frame[24] = end;
        CHECK_EQ(feed_all(p, g_frame, sizeof g_frame, out), 1);
    }
}

RC_TEST(sbus_lost_byte_resyncs) {
    make(0);
    uint8_t buf[3 * SbusParser::kFrameSize];
    size_t n = 0;
    for (size_t i = 0; i < sizeof g_frame; ++i) {
        if (i != 10) buf[n++] = g_frame[i];   // one byte lost (a parity error drops it)
    }
    for (int k = 0; k < 2; ++k) {
        for (uint8_t b : g_frame) buf[n++] = b;
    }
    SbusParser p;
    ChannelFrame out{};
    const int frames = feed_all(p, buf, n, out);
    CHECK(frames >= 1);            // the damaged frame is refused; the parser finds its way back
    CHECK(p.bad_frames() >= 1u);
    CHECK_EQ(out.us[3], sbus_to_us(g_raw[3]));
}

RC_TEST(sbus_back_to_back) {
    make(0);
    SbusParser p;
    ChannelFrame out{};
    int frames = 0;
    for (int k = 0; k < 50; ++k) frames += feed_all(p, g_frame, sizeof g_frame, out);
    CHECK_EQ(frames, 50);
    CHECK_EQ(p.bad_frames(), 0u);
}
