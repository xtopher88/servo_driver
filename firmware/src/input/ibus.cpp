#include "input/ibus.h"

namespace rc {

namespace {
constexpr uint8_t kHeader0 = 0x20;
constexpr uint8_t kHeader1 = 0x40;

uint16_t checksum(const uint8_t* p) {
    uint16_t sum = 0xFFFF;
    for (size_t i = 0; i < IbusParser::kFrameSize - 2; ++i) sum = static_cast<uint16_t>(sum - p[i]);
    return sum;
}
}  // namespace

bool IbusParser::feed(uint8_t byte, ChannelFrame& out) {
    if (len_ == 0 && byte != kHeader0) return false;
    if (len_ == 1 && byte != kHeader1) {
        len_ = byte == kHeader0 ? 1 : 0;
        return false;
    }
    buf_[len_++] = byte;
    if (len_ < kFrameSize) return false;

    const uint16_t got = static_cast<uint16_t>(buf_[30] | (buf_[31] << 8));
    if (got != checksum(buf_)) {
        ++bad_checksums_;
        resync();
        return false;
    }
    len_ = 0;
    for (int i = 0; i < kChannels; ++i) {
        out.us[i] = static_cast<uint16_t>(buf_[2 + 2 * i] | ((buf_[3 + 2 * i] & 0x0F) << 8));
    }
    for (int i = kChannels; i < kMaxChannels; ++i) out.us[i] = kChannelCentreUs;
    out.count = kChannels;
    out.ch17 = out.ch18 = false;
    out.failsafe = false;
    out.frame_lost = false;
    ++frames_;
    return true;
}

void IbusParser::resync() {
    for (size_t i = 1; i < kFrameSize; ++i) {
        if (buf_[i] == kHeader0 && (i + 1 == kFrameSize || buf_[i + 1] == kHeader1)) {
            len_ = kFrameSize - i;
            for (size_t j = 0; j < len_; ++j) buf_[j] = buf_[i + j];
            return;
        }
    }
    len_ = 0;
}

void ibus_encode(const uint16_t (&us)[IbusParser::kChannels], uint8_t (&frame)[IbusParser::kFrameSize]) {
    frame[0] = kHeader0;
    frame[1] = kHeader1;
    for (int i = 0; i < IbusParser::kChannels; ++i) {
        frame[2 + 2 * i] = static_cast<uint8_t>(us[i] & 0xFF);
        frame[3 + 2 * i] = static_cast<uint8_t>((us[i] >> 8) & 0x0F);
    }
    const uint16_t sum = checksum(frame);
    frame[30] = static_cast<uint8_t>(sum & 0xFF);
    frame[31] = static_cast<uint8_t>(sum >> 8);
}

}  // namespace rc
