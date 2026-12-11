#include "input/pulse.h"

namespace rc {

PwmDecoder::Result PwmDecoder::feed(bool high, uint32_t us, uint16_t& us_out) {
    if (!high) {
        low_us_ = us;
        return Result::None;
    }
    const uint32_t low = low_us_;
    low_us_ = 0;
    const uint32_t period = low + us;
    if (low == 0 || us < kPulseMinUs || us > kPulseMaxUs || period < kPeriodMinUs || period > kPeriodMaxUs) {
        return Result::Bad;
    }
    us_out = static_cast<uint16_t>(us);
    return Result::Pulse;
}

void PpmDecoder::reset() {
    polarity_known_ = false;
    pulse_us_ = 0;
    index_ = -1;
    channels_ = 0;
}

PpmDecoder::Result PpmDecoder::feed(bool high, uint32_t us, int& index, uint16_t& us_out) {
    if (us >= kSyncUs && (!polarity_known_ || high != space_high_)) {
        // A gap: it sets (or changes) which level is the space. Start again from this sync.
        polarity_known_ = true;
        space_high_ = high;
        pulse_us_ = 0;
        index_ = 0;
        return Result::None;
    }
    if (!polarity_known_) return Result::None;

    if (high != space_high_) {   // a pulse
        pulse_us_ = us <= kPulseMaxUs ? us : 0;
        if (pulse_us_ == 0 && index_ > 0) {
            index_ = -1;
            return Result::Bad;
        }
        if (pulse_us_ == 0) index_ = -1;
        return Result::None;
    }

    // A space: pulse + space is one channel, or the sync.
    if (pulse_us_ == 0) {   // no valid pulse before this space: a long one still marks a frame start
        if (us >= kSyncUs) index_ = 0;
        return Result::None;
    }
    const uint32_t interval = pulse_us_ + us;
    pulse_us_ = 0;
    if (interval >= kSyncUs) {
        const int n = index_;
        index_ = 0;
        if (n < 0) return Result::None;   // first sync after an error
        if (n >= kMinChannels && n <= kMaxChannels) {
            channels_ = n;
            index = n;
            return Result::Frame;
        }
        return Result::Bad;
    }
    if (index_ < 0) return Result::None;
    if (interval < kChannelMinUs || interval > kChannelMaxUs || index_ >= kMaxChannels) {
        index_ = -1;
        return Result::Bad;
    }
    index = index_++;
    us_out = static_cast<uint16_t>(interval);
    return Result::Channel;
}

}  // namespace rc
