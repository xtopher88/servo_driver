#include "input/ibus.h"
#include "test.h"

using namespace rc;

namespace {

constexpr uint16_t kValues[IbusParser::kChannels] = {1000, 1100, 1200, 1300, 1400, 1500, 1600,
                                                    1700, 1800, 1900, 2000, 1234, 1500, 1999};

// Feeds bytes; returns how many frames completed. The last completed frame is in `out`.
int feed_all(IbusParser& p, const uint8_t* data, size_t n, ChannelFrame& out) {
    int frames = 0;
    for (size_t i = 0; i < n; ++i) {
        if (p.feed(data[i], out)) ++frames;
    }
    return frames;
}

}  // namespace

RC_TEST(ibus_valid_frame) {
    uint8_t f[IbusParser::kFrameSize];
    ibus_encode(kValues, f);
    IbusParser p;
    ChannelFrame out{};
    for (size_t i = 0; i + 1 < sizeof f; ++i) CHECK(!p.feed(f[i], out));   // not before the last byte
    CHECK(p.feed(f[sizeof f - 1], out));
    CHECK_EQ(out.count, IbusParser::kChannels);
    for (int i = 0; i < IbusParser::kChannels; ++i) CHECK_EQ(out.us[i], kValues[i]);
    CHECK_EQ(out.us[14], kChannelCentreUs);
    CHECK_EQ(out.us[15], kChannelCentreUs);
    CHECK(!out.failsafe);
    CHECK_EQ(p.frames(), 1u);
}

RC_TEST(ibus_typical_frame) {
    // Hand-written in the layout a FlySky receiver sends (not a capture): sticks centred at 1499/1500, throttle
    // (CH3) and two switches low. The checksum is filled in below. Replace with a real capture when one is taken.
    const uint8_t f[] = {0x20, 0x40, 0xDB, 0x05, 0xDC, 0x05, 0xE8, 0x03, 0xDC, 0x05, 0xE8, 0x03, 0xE8,
                         0x03, 0xDC, 0x05, 0xDC, 0x05, 0xDC, 0x05, 0xDC, 0x05, 0xDC, 0x05, 0xDC, 0x05,
                         0xDC, 0x05, 0xDC, 0x05, 0x00, 0x00};
    uint8_t g[sizeof f];
    for (size_t i = 0; i < sizeof f; ++i) g[i] = f[i];
    uint16_t sum = 0xFFFF;
    for (size_t i = 0; i < 30; ++i) sum = static_cast<uint16_t>(sum - g[i]);
    g[30] = static_cast<uint8_t>(sum & 0xFF);
    g[31] = static_cast<uint8_t>(sum >> 8);
    IbusParser p;
    ChannelFrame out{};
    CHECK_EQ(feed_all(p, g, sizeof g, out), 1);
    CHECK_EQ(out.us[0], 1499);
    CHECK_EQ(out.us[2], 1000);
}

RC_TEST(ibus_bad_checksum_ignored) {
    uint8_t f[IbusParser::kFrameSize];
    ibus_encode(kValues, f);
    f[30] ^= 0x01;
    IbusParser p;
    ChannelFrame out{};
    CHECK_EQ(feed_all(p, f, sizeof f, out), 0);
    CHECK_EQ(p.bad_checksums(), 1u);
    ibus_encode(kValues, f);   // the next good frame is taken
    CHECK_EQ(feed_all(p, f, sizeof f, out), 1);
}

RC_TEST(ibus_garbage_before_frame) {
    uint8_t buf[7 + IbusParser::kFrameSize];
    const uint8_t junk[7] = {0x00, 0xFF, 0x20, 0x13, 0x40, 0x20, 0x20};
    for (size_t i = 0; i < sizeof junk; ++i) buf[i] = junk[i];
    uint8_t f[IbusParser::kFrameSize];
    ibus_encode(kValues, f);
    for (size_t i = 0; i < sizeof f; ++i) buf[sizeof junk + i] = f[i];
    IbusParser p;
    ChannelFrame out{};
    CHECK_EQ(feed_all(p, buf, sizeof buf, out), 1);
    CHECK_EQ(out.us[13], kValues[13]);
}

RC_TEST(ibus_resync_inside_bad_frame) {
    // A frame cut short (bytes lost) runs into the next one: the bad "frame" contains the next frame's start.
    uint8_t f[IbusParser::kFrameSize];
    ibus_encode(kValues, f);
    uint8_t buf[10 + 2 * IbusParser::kFrameSize];
    size_t n = 0;
    for (size_t i = 0; i < 10; ++i) buf[n++] = f[i];   // the first 10 bytes of a frame, then the rest is lost
    for (int k = 0; k < 2; ++k) {
        for (size_t i = 0; i < sizeof f; ++i) buf[n++] = f[i];
    }
    IbusParser p;
    ChannelFrame out{};
    CHECK_EQ(feed_all(p, buf, n, out), 2);   // both whole frames, despite the broken one
    CHECK_EQ(p.bad_checksums(), 1u);
}

RC_TEST(ibus_frames_back_to_back) {
    uint8_t f[IbusParser::kFrameSize];
    ibus_encode(kValues, f);
    IbusParser p;
    ChannelFrame out{};
    int frames = 0;
    for (int k = 0; k < 100; ++k) frames += feed_all(p, f, sizeof f, out);
    CHECK_EQ(frames, 100);
    CHECK_EQ(p.bad_checksums(), 0u);
}

RC_TEST(ibus_top_nibble_ignored) {
    uint8_t f[IbusParser::kFrameSize];
    ibus_encode(kValues, f);
    f[3] = static_cast<uint8_t>(f[3] | 0xA0);   // AFHDS 3 extra-channel bits on CH1
    uint16_t sum = 0xFFFF;
    for (size_t i = 0; i < 30; ++i) sum = static_cast<uint16_t>(sum - f[i]);
    f[30] = static_cast<uint8_t>(sum & 0xFF);
    f[31] = static_cast<uint8_t>(sum >> 8);
    IbusParser p;
    ChannelFrame out{};
    CHECK_EQ(feed_all(p, f, sizeof f, out), 1);
    CHECK_EQ(out.us[0], kValues[0]);
}
