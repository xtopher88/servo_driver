// S-BUS (PLAN.md section 2): 100000 baud 8E2, usually inverted on the wire; a 25-byte frame every 7 or 14 ms.
//   byte 0      0x0F header
//   bytes 1..22 16 channels of 11 bits, least significant bit first
//   byte 23     flags: bit 0 = CH17, bit 1 = CH18, bit 2 = frame lost, bit 3 = failsafe
//   byte 24     end: 0x00 (S-BUS2 receivers send 0x04, 0x14, 0x24 or 0x34)
// Raw 172..1811 is 988..2012 us (992 = 1500 us, 0.625 us a step). The frame ends on its end byte (PLAN.md section
// 6.5 rule 1). S-BUS has no checksum: the header and end byte are all there is to check. No SDK calls.
#pragma once

#include <cstddef>
#include <cstdint>

#include "input/frame.h"

namespace rc {

class SbusParser {
public:
    static constexpr size_t kFrameSize = 25;
    static constexpr int kChannels = 16;

    bool feed(uint8_t byte, ChannelFrame& out);   // true when `byte` completed a valid frame
    void reset() { len_ = 0; }

    uint32_t frames() const { return frames_; }
    uint32_t bad_frames() const { return bad_frames_; }   // wrong end byte: lost or damaged bytes
    uint32_t lost_flags() const { return lost_flags_; }   // frames with the receiver's frame-lost flag

private:
    void resync();

    uint8_t buf_[kFrameSize] = {};
    size_t len_ = 0;
    uint32_t frames_ = 0;
    uint32_t bad_frames_ = 0;
    uint32_t lost_flags_ = 0;
};

constexpr uint8_t kSbusFlagCh17 = 0x01;
constexpr uint8_t kSbusFlagCh18 = 0x02;
constexpr uint8_t kSbusFlagFrameLost = 0x04;
constexpr uint8_t kSbusFlagFailsafe = 0x08;

uint16_t sbus_to_us(uint16_t raw);
uint16_t sbus_from_us(uint16_t us);   // the inverse, for tests and the loopback generator
void sbus_encode(const uint16_t (&raw)[SbusParser::kChannels], uint8_t flags, uint8_t (&frame)[SbusParser::kFrameSize]);

}  // namespace rc
