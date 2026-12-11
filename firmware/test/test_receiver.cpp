// Auto-detect and fixed modes (src/input/receiver.h), with synthetic signals.
#include "input/receiver.h"
#include "test.h"
#include "test_signals.h"

using namespace rc;

namespace {

Receiver g_rx;   // static: the board's main stack is 2 KB
uint8_t g_ibus[IbusParser::kFrameSize];
uint8_t g_sbus[SbusParser::kFrameSize];

Receiver& fresh() {
    g_rx = Receiver();
    return g_rx;
}

void make_ibus(uint16_t ch1) {
    uint16_t v[IbusParser::kChannels];
    for (uint16_t& x : v) x = 1500;
    v[0] = ch1;
    ibus_encode(v, g_ibus);
}

void make_sbus(uint16_t ch1_us, uint8_t flags = 0) {
    uint16_t raw[SbusParser::kChannels];
    for (uint16_t& x : raw) x = 992;
    raw[0] = sbus_from_us(ch1_us);
    sbus_encode(raw, flags, g_sbus);
}

// Sends `frames` frames 7 ms apart from `t`, with tick() after each, as the main loop does. Returns the time after.
uint32_t send_ibus(Receiver& rx, int frames, uint32_t t) {
    for (int k = 0; k < frames; ++k, t += 7) {
        rx.serial_bytes(g_ibus, sizeof g_ibus, t);
        rx.tick(t);
    }
    return t;
}

uint32_t send_sbus(Receiver& rx, int frames, uint32_t t) {
    for (int k = 0; k < frames; ++k, t += 7) {
        rx.serial_bytes(g_sbus, sizeof g_sbus, t);
        rx.tick(t);
    }
    return t;
}

uint32_t send_pwm(Receiver& rx, unsigned ch, uint32_t pulse_us, int pulses, uint32_t t) {
    for (int k = 0; k < pulses; ++k, t += 20) {
        rx.level(ch, false, 20000 - pulse_us, t);
        rx.level(ch, true, pulse_us, t);
        rx.tick(t);
    }
    return t;
}

uint32_t send_ppm(Receiver& rx, const uint16_t* ch, int n, int frames, uint32_t t) {
    static test::Levels lv;
    for (int f = 0; f < frames; ++f, t += 22) {
        lv.clear();
        test::ppm_frame(lv, ch, n, true);
        for (int i = 0; i < lv.n; ++i) rx.level(0, lv.high[i], lv.us[i], t);
        rx.tick(t);
    }
    return t;
}

uint32_t idle(Receiver& rx, uint32_t ms, uint32_t t) {
    for (uint32_t end = t + ms; t < end; ++t) rx.tick(t);
    return t;
}

}  // namespace

RC_TEST(rx_ibus_locks_after_3_frames) {
    Receiver& rx = fresh();
    make_ibus(1234);
    uint32_t t = send_ibus(rx, 2, 0);
    CHECK(rx.source() == Source::None);
    CHECK(!rx.have_frame());
    t = send_ibus(rx, 1, t);
    CHECK(rx.source() == Source::Ibus);
    CHECK(rx.have_frame());
    CHECK_EQ(rx.frame().us[0], 1234);
    CHECK_EQ(rx.frame().count, 14);
    CHECK_EQ(source_led_code(rx.source()), 4u);
}

RC_TEST(rx_serial_cycles_to_sbus) {
    Receiver& rx = fresh();
    CHECK(rx.serial_cfg() == SerialCfg::Ibus);
    uint32_t t = idle(rx, Receiver::kSerialSlotMs + 1, 0);
    CHECK(rx.serial_cfg() == SerialCfg::SbusInverted);
    make_sbus(1800);
    t = send_sbus(rx, 3, t);
    CHECK(rx.source() == Source::Sbus);
    CHECK(rx.serial_cfg() == SerialCfg::SbusInverted);   // stays on the setting that worked
    CHECK_EQ(rx.frame().us[0], 1800);
    CHECK_EQ(rx.frame().count, 16);
    t = idle(rx, 500, t);                                  // locked: no more cycling (lost, but under the restart)
    CHECK(rx.serial_cfg() == SerialCfg::SbusInverted);
}

RC_TEST(rx_serial_cycle_order) {
    Receiver& rx = fresh();
    uint32_t t = idle(rx, Receiver::kSerialSlotMs + 1, 0);
    CHECK(rx.serial_cfg() == SerialCfg::SbusInverted);
    t = idle(rx, Receiver::kSerialSlotMs + 1, t);
    CHECK(rx.serial_cfg() == SerialCfg::SbusNormal);
    t = idle(rx, Receiver::kSerialSlotMs + 1, t);
    CHECK(rx.serial_cfg() == SerialCfg::Ibus);
}

RC_TEST(rx_sbus_bytes_on_ibus_setting_ignored) {
    Receiver& rx = fresh();
    make_sbus(1500);
    send_sbus(rx, 10, 0);   // all within the first i-bus slot: 70 ms
    CHECK(rx.source() == Source::None);
}

RC_TEST(rx_pwm_locks_on_any_pin) {
    Receiver& rx = fresh();
    uint32_t t = send_pwm(rx, 3, 1700, 2, 0);   // two good pulses: one short of a lock
    CHECK(rx.source() == Source::None);
    t = send_pwm(rx, 3, 1700, 2, t);
    CHECK(rx.source() == Source::Pwm);
    CHECK_EQ(rx.frame().count, 6);
    CHECK_EQ(rx.frame().us[3], 1700);
    CHECK_EQ(rx.frame().us[0], 1500);             // not seen yet: centred
    t = send_pwm(rx, 0, 1100, 2, t);
    CHECK_EQ(rx.frame().us[0], 1100);             // once locked, every pin's pulses are used at once
}

RC_TEST(rx_ppm_locks_and_pwm_does_not) {
    Receiver& rx = fresh();
    const uint16_t ch[8] = {1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800};
    uint32_t t = send_ppm(rx, ch, 8, 3, 0);   // the first only finds the sync
    CHECK(rx.source() == Source::None);
    t = send_ppm(rx, ch, 8, 1, t);
    CHECK(rx.source() == Source::Ppm);
    t = send_ppm(rx, ch, 8, 1, t);
    CHECK_EQ(rx.frame().count, 8);
    for (int i = 0; i < 8; ++i) CHECK_EQ(rx.frame().us[i], ch[i]);
    CHECK_EQ(rx.pwm_pulses(), 0u);
}

RC_TEST(rx_pwm_on_ch1_is_not_ppm) {
    Receiver& rx = fresh();
    send_pwm(rx, 0, 1500, 5, 0);
    CHECK(rx.source() == Source::Pwm);
    CHECK_EQ(rx.ppm_frames(), 0u);
}

RC_TEST(rx_first_seen_wins) {
    Receiver& rx = fresh();
    uint32_t t = send_pwm(rx, 1, 1600, 4, 0);
    CHECK(rx.source() == Source::Pwm);
    make_ibus(1000);
    t = send_ibus(rx, 10, t);   // a serial receiver as well: ignored while PWM keeps coming
    t = send_pwm(rx, 1, 1600, 1, t);
    CHECK(rx.source() == Source::Pwm);
    CHECK_EQ(rx.frame().us[0], 1500);
}

RC_TEST(rx_restart_after_1s_and_holds) {
    Receiver& rx = fresh();
    uint32_t t = send_pwm(rx, 0, 1300, 4, 0);
    CHECK(rx.source() == Source::Pwm);
    t = idle(rx, Receiver::kRestartMs - 100, t);   // the last pulse was 20 ms before t
    CHECK(rx.source() == Source::Pwm);
    CHECK(rx.link_lost(t, 100));
    t = idle(rx, 200, t);
    CHECK(rx.source() == Source::None);           // searching again
    CHECK(rx.have_frame());                       // the last values are kept
    CHECK_EQ(rx.frame().us[0], 1300);
    CHECK(rx.last_source() == Source::Pwm);
    // Now an i-bus receiver: found when the serial cycle reaches i-bus.
    make_ibus(1900);
    for (int k = 0; k < 60 && rx.source() == Source::None; ++k) t = send_ibus(rx, 1, t);
    CHECK(rx.source() == Source::Ibus);
    CHECK_EQ(rx.frame().us[0], 1900);
    CHECK_EQ(rx.frame().count, 14);
    CHECK_EQ(rx.locks(), 2u);
}

RC_TEST(rx_fixed_mode_sbus) {
    Receiver& rx = fresh();
    rx.set_mode(InputMode::Sbus, 0);
    CHECK(rx.serial_cfg() == SerialCfg::SbusInverted);
    uint32_t t = idle(rx, Receiver::kSerialSlotMs + 1, 0);
    CHECK(rx.serial_cfg() == SerialCfg::SbusNormal);
    t = idle(rx, Receiver::kSerialSlotMs, t);
    CHECK(rx.serial_cfg() == SerialCfg::SbusInverted);   // i-bus is skipped
    t = send_pwm(rx, 0, 1500, 5, t);
    CHECK(rx.source() == Source::None);           // PWM is not searched for
    make_sbus(1200);
    send_sbus(rx, 3, t);
    CHECK(rx.source() == Source::Sbus);
}

RC_TEST(rx_fixed_mode_ibus_never_cycles) {
    Receiver& rx = fresh();
    rx.set_mode(InputMode::Ibus, 0);
    idle(rx, 1000, 0);
    CHECK(rx.serial_cfg() == SerialCfg::Ibus);
}

RC_TEST(rx_sbus_failsafe_is_link_lost) {
    Receiver& rx = fresh();
    uint32_t t = idle(rx, Receiver::kSerialSlotMs + 1, 0);
    make_sbus(1500);
    t = send_sbus(rx, 3, t);
    CHECK(!rx.link_lost(t, 100));
    make_sbus(1500, kSbusFlagFailsafe);
    t = send_sbus(rx, 1, t);
    CHECK(rx.link_lost(t, 100));                  // at once, no timeout
    make_sbus(1500);
    t = send_sbus(rx, 1, t);
    CHECK(!rx.link_lost(t, 100));
}

RC_TEST(rx_bad_frames_reset_the_run) {
    Receiver& rx = fresh();
    make_ibus(1500);
    uint8_t bad[IbusParser::kFrameSize];
    for (size_t i = 0; i < sizeof bad; ++i) bad[i] = g_ibus[i];
    bad[30] ^= 0xFF;
    uint32_t t = send_ibus(rx, 2, 0);
    rx.serial_bytes(bad, sizeof bad, t);
    t = send_ibus(rx, 2, t);
    CHECK(rx.source() == Source::None);           // 2, bad, 2: never 3 in a row
    send_ibus(rx, 1, t);
    CHECK(rx.source() == Source::Ibus);
}
