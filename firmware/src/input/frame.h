// What every decoder produces (PLAN.md section 11, phase 2 item 1): up to 16 channels in microseconds, plus the
// receiver's failsafe and frame-lost flags. The rest of the firmware does not know where a channel came from.
// No SDK calls.
#pragma once

#include <cstdint>

namespace rc {

constexpr int kMaxChannels = 16;
constexpr uint16_t kChannelCentreUs = 1500;

struct ChannelFrame {
    uint16_t us[kMaxChannels];   // nominal 1000..2000, centre 1500; channels past `count` are kChannelCentreUs
    uint8_t count;               // channels the receiver sent
    bool ch17, ch18;             // S-BUS's two on/off channels (false for the other protocols)
    bool failsafe;               // receiver says it is in failsafe (S-BUS only; i-bus has no flag)
    bool frame_lost;             // receiver says a radio frame was lost (S-BUS only)
};

inline void frame_centre(ChannelFrame& f, uint8_t count) {
    for (int i = 0; i < kMaxChannels; ++i) f.us[i] = kChannelCentreUs;
    f.count = count;
    f.ch17 = f.ch18 = f.failsafe = f.frame_lost = false;
}

}  // namespace rc
