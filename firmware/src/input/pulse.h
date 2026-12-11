// PWM and PPM decoding from level durations (PLAN.md section 2). The board's PIO program (src/board/pulse_in.pio)
// times every level on each channel pin and reports it when it ends: "the pin was high for 1500 us". PWM and PPM on
// CH1 are both decoded from that same stream, so auto-detect can listen for both at once. No SDK calls.
#pragma once

#include <cstdint>

namespace rc {

// PWM on one pin: a high pulse of 800..2200 us, repeated at 40..400 Hz. The pulse is taken on its falling edge
// (PLAN.md section 6.5 rule 2), checked against the low time before it for the period.
class PwmDecoder {
public:
    static constexpr uint32_t kPulseMinUs = 800;
    static constexpr uint32_t kPulseMaxUs = 2200;
    static constexpr uint32_t kPeriodMinUs = 2400;    // 400 Hz with margin
    static constexpr uint32_t kPeriodMaxUs = 26000;   // 40 Hz with margin

    enum class Result : uint8_t { None, Pulse, Bad };   // Bad: a high level that is not a valid pulse

    // One level that ended. On Pulse, `us_out` is the pulse width.
    Result feed(bool high, uint32_t us, uint16_t& us_out);
    void reset() { low_us_ = 0; }

private:
    uint32_t low_us_ = 0;   // the low level before the current pulse; 0 = not seen
};

// PPM (CPPM) on CH1: a train of short pulses, each channel being the time from one pulse's start to the next one's,
// then a sync gap. Either polarity: the level of the sync gap is the space level, learnt from the first gap. Each
// channel is given out the moment it ends (PLAN.md section 6.5 rule 2), the frame at the sync.
class PpmDecoder {
public:
    static constexpr uint32_t kSyncUs = 2500;        // a pulse + space this long or longer is the sync gap
    static constexpr uint32_t kChannelMinUs = 750;
    static constexpr uint32_t kChannelMaxUs = 2250;
    static constexpr uint32_t kPulseMaxUs = 1000;    // the short pulse between channels
    static constexpr int kMinChannels = 4;
    static constexpr int kMaxChannels = 12;

    enum class Result : uint8_t { None, Channel, Frame, Bad };

    // One level that ended. Channel: channel `index` is `us`. Frame: a whole valid frame of `index` channels ended.
    // Bad: the frame since the last sync was not valid PPM.
    Result feed(bool high, uint32_t us, int& index, uint16_t& us_out);
    void reset();

    int channels() const { return channels_; }   // learnt from the last valid frame; 0 before

private:
    bool polarity_known_ = false;
    bool space_high_ = false;
    uint32_t pulse_us_ = 0;   // the pulse just before the current space; 0 = none
    int index_ = -1;          // next channel; -1 = waiting for a sync
    int channels_ = 0;
};

}  // namespace rc
