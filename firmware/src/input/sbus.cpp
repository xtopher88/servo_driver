#include "input/sbus.h"

namespace rc {

namespace {
constexpr uint8_t kHeader = 0x0F;

bool end_byte_ok(uint8_t b) { return b == 0x00 || (b & 0x0F) == 0x04; }
}  // namespace

uint16_t sbus_to_us(uint16_t raw) {
    const int32_t d = (static_cast<int32_t>(raw) - 992) * 5;   // in 1/8 us
    const int32_t us = 1500 + (d >= 0 ? (d + 4) / 8 : -((-d + 4) / 8));
    return static_cast<uint16_t>(us);
}

uint16_t sbus_from_us(uint16_t us) {
    const int32_t d = (static_cast<int32_t>(us) - 1500) * 8;
    int32_t raw = 992 + (d >= 0 ? (d + 2) / 5 : -((-d + 2) / 5));
    if (raw < 0) raw = 0;
    if (raw > 2047) raw = 2047;
    return static_cast<uint16_t>(raw);
}

bool SbusParser::feed(uint8_t byte, ChannelFrame& out) {
    if (len_ == 0 && byte != kHeader) return false;
    buf_[len_++] = byte;
    if (len_ < kFrameSize) return false;

    if (!end_byte_ok(buf_[kFrameSize - 1])) {
        ++bad_frames_;
        resync();
        return false;
    }
    len_ = 0;
    uint32_t bits = 0;
    int nbits = 0;
    size_t pos = 1;
    for (int ch = 0; ch < kChannels; ++ch) {
        while (nbits < 11) {
            bits |= static_cast<uint32_t>(buf_[pos++]) << nbits;
            nbits += 8;
        }
        out.us[ch] = sbus_to_us(static_cast<uint16_t>(bits & 0x7FF));
        bits >>= 11;
        nbits -= 11;
    }
    const uint8_t flags = buf_[23];
    out.count = kChannels;
    out.ch17 = flags & kSbusFlagCh17;
    out.ch18 = flags & kSbusFlagCh18;
    out.frame_lost = flags & kSbusFlagFrameLost;
    out.failsafe = flags & kSbusFlagFailsafe;
    if (out.frame_lost) ++lost_flags_;
    ++frames_;
    return true;
}

void SbusParser::resync() {
    for (size_t i = 1; i < kFrameSize; ++i) {
        if (buf_[i] == kHeader) {
            len_ = kFrameSize - i;
            for (size_t j = 0; j < len_; ++j) buf_[j] = buf_[i + j];
            return;
        }
    }
    len_ = 0;
}

void sbus_encode(const uint16_t (&raw)[SbusParser::kChannels], uint8_t flags, uint8_t (&frame)[SbusParser::kFrameSize]) {
    for (uint8_t& b : frame) b = 0;
    frame[0] = kHeader;
    uint32_t bits = 0;
    int nbits = 0;
    size_t pos = 1;
    for (int ch = 0; ch < SbusParser::kChannels; ++ch) {
        bits |= static_cast<uint32_t>(raw[ch] & 0x7FF) << nbits;
        nbits += 11;
        while (nbits >= 8) {
            frame[pos++] = static_cast<uint8_t>(bits & 0xFF);
            bits >>= 8;
            nbits -= 8;
        }
    }
    frame[23] = flags;
    frame[24] = 0x00;
}

}  // namespace rc
