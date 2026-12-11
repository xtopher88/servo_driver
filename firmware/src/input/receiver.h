// The receiver input: auto-detect and the decoders (PLAN.md section 2). No SDK calls: the board code feeds it the
// serial bytes and the channel pins' level durations, and sets the UART to serial_cfg().
//
// Auto-detect: the first input that gives kLockFrames good frames in a row is used (a "frame" is a whole frame for
// S-BUS, i-bus and PPM, and one valid pulse on the same pin for PWM). While searching, the serial pin cycles
// through i-bus, S-BUS inverted and S-BUS non-inverted, kSerialSlotMs each; it stays on a setting while frames
// arrive. PWM and PPM are listened for all the time. After kRestartMs with no good frame the search starts again;
// the last values stay in frame() meanwhile (the loss handling holds them). A fixed mode searches only that input.
#pragma once

#include <cstddef>
#include <cstdint>

#include "input/frame.h"
#include "input/ibus.h"
#include "input/pulse.h"
#include "input/sbus.h"

namespace rc {

enum class InputMode : uint8_t { Auto, Pwm, Ppm, Sbus, Ibus };     // the setting
enum class Source : uint8_t { None, Pwm, Ppm, Sbus, Ibus };        // what is in use
enum class SerialCfg : uint8_t { Ibus, SbusInverted, SbusNormal }; // what the UART must be set to

const char* input_mode_name(InputMode m);   // "auto", "pwm", ...
bool input_mode_from_name(const char* s, InputMode& m);
const char* source_name(Source s);          // "none", "pwm", "ppm", "sbus", "ibus"
const char* serial_cfg_name(SerialCfg c);   // "ibus", "sbus-inverted", "sbus"
unsigned source_led_code(Source s);         // PLAN.md section 6.2: 1 PWM, 2 PPM, 3 S-BUS, 4 i-bus

class Receiver {
public:
    static constexpr int kLockFrames = 3;
    static constexpr uint32_t kSerialSlotMs = 100;
    static constexpr uint32_t kRestartMs = 1000;
    static constexpr unsigned kPwmChannels = 6;

    void set_mode(InputMode mode, uint32_t now_ms);   // restarts the search
    InputMode mode() const { return mode_; }
    Source source() const { return source_; }        // None while searching
    Source last_source() const { return last_source_; }   // where frame() came from; None before any
    SerialCfg serial_cfg() const { return serial_cfg_; }

    void serial_bytes(const uint8_t* data, size_t n, uint32_t now_ms);
    void level(unsigned ch, bool high, uint32_t us, uint32_t now_ms);   // a level that ended on channel pin `ch`
    void tick(uint32_t now_ms);   // call each pass after feeding: serial cycling and restart

    const ChannelFrame& frame() const { return frame_; }
    bool have_frame() const { return last_source_ != Source::None; }
    uint32_t frame_ms() const { return frame_ms_; }   // when the last good frame (or PWM pulse) arrived
    bool link_lost(uint32_t now_ms, uint32_t timeout_ms) const {
        return have_frame() && (now_ms - frame_ms_ > timeout_ms || frame_.failsafe);
    }
    uint32_t updates() const { return updates_; }   // changes to frame() since start (for the report)

    // Counters, for `status`.
    const IbusParser& ibus() const { return ibus_; }
    const SbusParser& sbus() const { return sbus_; }
    uint32_t ppm_frames() const { return ppm_frames_; }
    uint32_t ppm_bad() const { return ppm_bad_; }
    uint32_t pwm_pulses() const { return pwm_pulses_; }
    uint32_t pwm_bad() const { return pwm_bad_; }
    uint32_t locks() const { return locks_; }

    // The last kRecentLevels levels on channel pin `ch`, oldest first, for the `levels` command (diagnosis).
    // Each entry is the length in us with bit 31 set for a high level; 0 = none yet.
    static constexpr int kRecentLevels = 8;
    uint32_t recent_level(unsigned ch, int i) const {
        return recent_[ch][(recent_pos_[ch] + static_cast<unsigned>(i)) % kRecentLevels];
    }

private:
    bool allowed(Source s) const;
    bool serial_searching() const;
    void restart(uint32_t now_ms);
    void next_serial_cfg(uint32_t now_ms);
    bool good(Source s, int& run, uint32_t now_ms);   // a good frame from s; true if it is to be used
    void accepted(uint32_t now_ms);

    InputMode mode_ = InputMode::Auto;
    Source source_ = Source::None;
    Source last_source_ = Source::None;
    SerialCfg serial_cfg_ = SerialCfg::Ibus;
    uint32_t slot_ms_ = 0;          // when the current serial setting started, or last gave a frame
    uint32_t good_ms_ = 0;          // the last good frame from source_

    IbusParser ibus_;
    SbusParser sbus_;
    PpmDecoder ppm_;
    PwmDecoder pwm_[kPwmChannels];
    int serial_run_ = 0;
    int ppm_run_ = 0;
    int pwm_run_[kPwmChannels] = {};

    ChannelFrame frame_{};
    ChannelFrame scratch_{};        // the serial parsers write here first, so a frame from a source not in use
                                    // never touches frame_
    uint32_t frame_ms_ = 0;
    uint32_t updates_ = 0;
    uint32_t ppm_frames_ = 0, ppm_bad_ = 0, pwm_pulses_ = 0, pwm_bad_ = 0, locks_ = 0;
    uint32_t recent_[kPwmChannels][kRecentLevels] = {};
    unsigned recent_pos_[kPwmChannels] = {};
};

}  // namespace rc
