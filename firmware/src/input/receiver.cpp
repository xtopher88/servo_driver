#include "input/receiver.h"

#include <cstring>
#include <initializer_list>

namespace rc {

const char* input_mode_name(InputMode m) {
    switch (m) {
    case InputMode::Auto: return "auto";
    case InputMode::Pwm: return "pwm";
    case InputMode::Ppm: return "ppm";
    case InputMode::Sbus: return "sbus";
    case InputMode::Ibus: return "ibus";
    }
    return "?";
}

bool input_mode_from_name(const char* s, InputMode& m) {
    for (InputMode k : {InputMode::Auto, InputMode::Pwm, InputMode::Ppm, InputMode::Sbus, InputMode::Ibus}) {
        if (strcmp(s, input_mode_name(k)) == 0) {
            m = k;
            return true;
        }
    }
    return false;
}

const char* source_name(Source s) {
    switch (s) {
    case Source::None: return "none";
    case Source::Pwm: return "pwm";
    case Source::Ppm: return "ppm";
    case Source::Sbus: return "sbus";
    case Source::Ibus: return "ibus";
    }
    return "?";
}

const char* serial_cfg_name(SerialCfg c) {
    switch (c) {
    case SerialCfg::Ibus: return "ibus";
    case SerialCfg::SbusInverted: return "sbus-inverted";
    case SerialCfg::SbusNormal: return "sbus";
    }
    return "?";
}

unsigned source_led_code(Source s) {
    switch (s) {
    case Source::Pwm: return 1;
    case Source::Ppm: return 2;
    case Source::Sbus: return 3;
    case Source::Ibus: return 4;
    case Source::None: break;
    }
    return 0;
}

bool Receiver::allowed(Source s) const {
    switch (mode_) {
    case InputMode::Auto: return s != Source::None;
    case InputMode::Pwm: return s == Source::Pwm;
    case InputMode::Ppm: return s == Source::Ppm;
    case InputMode::Sbus: return s == Source::Sbus;
    case InputMode::Ibus: return s == Source::Ibus;
    }
    return false;
}

bool Receiver::serial_searching() const {
    return source_ == Source::None && (allowed(Source::Sbus) || allowed(Source::Ibus));
}

void Receiver::set_mode(InputMode mode, uint32_t now_ms) {
    mode_ = mode;
    restart(now_ms);
    const bool cfg_ok = serial_cfg_ == SerialCfg::Ibus ? allowed(Source::Ibus) : allowed(Source::Sbus);
    if (!cfg_ok && serial_searching()) next_serial_cfg(now_ms);
}

void Receiver::restart(uint32_t now_ms) {
    source_ = Source::None;
    ibus_.reset();
    sbus_.reset();
    ppm_.reset();
    for (PwmDecoder& p : pwm_) p.reset();
    serial_run_ = 0;
    ppm_run_ = 0;
    for (int& r : pwm_run_) r = 0;
    slot_ms_ = now_ms;
}

void Receiver::next_serial_cfg(uint32_t now_ms) {
    constexpr SerialCfg kOrder[] = {SerialCfg::Ibus, SerialCfg::SbusInverted, SerialCfg::SbusNormal};
    int cur = 0;
    for (int i = 0; i < 3; ++i) {
        if (kOrder[i] == serial_cfg_) cur = i;
    }
    for (int k = 1; k <= 3; ++k) {
        const SerialCfg c = kOrder[(cur + k) % 3];
        if (c == SerialCfg::Ibus ? allowed(Source::Ibus) : allowed(Source::Sbus)) {
            serial_cfg_ = c;
            break;
        }
    }
    ibus_.reset();
    sbus_.reset();
    serial_run_ = 0;
    slot_ms_ = now_ms;
}

bool Receiver::good(Source s, int& run, uint32_t now_ms) {
    if (source_ == Source::None) {
        if (!allowed(s)) return false;
        if (s == Source::Sbus || s == Source::Ibus) slot_ms_ = now_ms;   // frames here: stay on this setting
        if (++run < kLockFrames) return false;
        source_ = s;
        ++locks_;
        if (last_source_ != s) {   // a different input: start from centred channels and clear the old flags
            frame_centre(frame_, s == Source::Pwm ? kPwmChannels : 0);
            last_source_ = s;
        }
    }
    if (s != source_) return false;
    good_ms_ = now_ms;
    return true;
}

void Receiver::accepted(uint32_t now_ms) {
    frame_ms_ = now_ms;
    ++updates_;
}

void Receiver::serial_bytes(const uint8_t* data, size_t n, uint32_t now_ms) {
    if (source_ == Source::Pwm || source_ == Source::Ppm) return;
    if (!allowed(Source::Sbus) && !allowed(Source::Ibus)) return;
    for (size_t i = 0; i < n; ++i) {
        if (serial_cfg_ == SerialCfg::Ibus) {
            const uint32_t bad = ibus_.bad_checksums();
            if (ibus_.feed(data[i], scratch_)) {
                if (good(Source::Ibus, serial_run_, now_ms)) {
                    frame_ = scratch_;
                    accepted(now_ms);
                }
            } else if (ibus_.bad_checksums() != bad) {
                serial_run_ = 0;
            }
        } else {
            const uint32_t bad = sbus_.bad_frames();
            if (sbus_.feed(data[i], scratch_)) {
                if (good(Source::Sbus, serial_run_, now_ms)) {
                    frame_ = scratch_;
                    accepted(now_ms);
                }
            } else if (sbus_.bad_frames() != bad) {
                serial_run_ = 0;
            }
        }
    }
}

void Receiver::level(unsigned ch, bool high, uint32_t us, uint32_t now_ms) {
    if (ch >= kPwmChannels) return;
    recent_[ch][recent_pos_[ch]] = (us & 0x7FFFFFFFu) | (high ? 0x80000000u : 0u);
    recent_pos_[ch] = (recent_pos_[ch] + 1) % kRecentLevels;

    if (ch == 0 && allowed(Source::Ppm) && (source_ == Source::None || source_ == Source::Ppm)) {
        int index = 0;
        uint16_t v = 0;
        switch (ppm_.feed(high, us, index, v)) {
        case PpmDecoder::Result::Channel:
            if (source_ == Source::Ppm && index < kMaxChannels) {   // published at once (section 6.5 rule 2)
                frame_.us[index] = v;
                if (index >= frame_.count) frame_.count = static_cast<uint8_t>(index + 1);
                ++updates_;
            }
            break;
        case PpmDecoder::Result::Frame:
            ++ppm_frames_;
            if (good(Source::Ppm, ppm_run_, now_ms)) {
                frame_.count = static_cast<uint8_t>(index);
                accepted(now_ms);
            }
            break;
        case PpmDecoder::Result::Bad:
            ++ppm_bad_;
            ppm_run_ = 0;
            break;
        case PpmDecoder::Result::None:
            break;
        }
    }

    if (allowed(Source::Pwm) && (source_ == Source::None || source_ == Source::Pwm)) {
        uint16_t v = 0;
        switch (pwm_[ch].feed(high, us, v)) {
        case PwmDecoder::Result::Pulse:
            ++pwm_pulses_;
            if (good(Source::Pwm, pwm_run_[ch], now_ms)) {
                frame_.us[ch] = v;
                accepted(now_ms);
            }
            break;
        case PwmDecoder::Result::Bad:
            ++pwm_bad_;
            pwm_run_[ch] = 0;
            break;
        case PwmDecoder::Result::None:
            break;
        }
    }
}

void Receiver::tick(uint32_t now_ms) {
    if (source_ != Source::None) {
        if (now_ms - good_ms_ <= kRestartMs) return;
        restart(now_ms);
    }
    if (serial_searching() && now_ms - slot_ms_ >= kSerialSlotMs) next_serial_cfg(now_ms);
}

}  // namespace rc
