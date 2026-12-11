// FlySky i-bus servo protocol (PLAN.md section 2): 115200 baud 8N1, a 32-byte frame every 7 ms.
//   byte 0      0x20 (the frame length)
//   byte 1      0x40 (command: servo data)
//   bytes 2..29 14 channels, little-endian; the low 12 bits are the value in us (AFHDS 3 receivers put extra
//               channels in the top 4 bits; they are ignored)
//   bytes 30,31 checksum, little-endian: 0xFFFF minus the sum of bytes 0..29
// The frame ends on its last byte (PLAN.md section 6.5 rule 1): feed() returns true on that byte, never on a gap.
// No SDK calls.
#pragma once

#include <cstddef>
#include <cstdint>

#include "input/frame.h"

namespace rc {

class IbusParser {
public:
    static constexpr size_t kFrameSize = 32;
    static constexpr int kChannels = 14;

    // One received byte. Returns true when it completed a valid frame, which is then in `out`.
    bool feed(uint8_t byte, ChannelFrame& out);
    void reset() { len_ = 0; }

    uint32_t frames() const { return frames_; }
    uint32_t bad_checksums() const { return bad_checksums_; }

private:
    void resync();   // after a bad checksum: keep any later frame start already in the buffer

    uint8_t buf_[kFrameSize] = {};
    size_t len_ = 0;
    uint32_t frames_ = 0;
    uint32_t bad_checksums_ = 0;
};

// Builds a valid frame from 14 channel values (the unit tests, and later the loopback generator).
void ibus_encode(const uint16_t (&us)[IbusParser::kChannels], uint8_t (&frame)[IbusParser::kFrameSize]);

}  // namespace rc
