#include "commands.h"

#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "app.h"
#include "board/board.h"
#include "board/serial_in.h"
#include "hardware/gpio.h"
#include "hardware/structs/pads_bank0.h"
#include "hw/imu.h"
#include "hw/rc_gen.h"
#include "hw/usb_console.h"
#include "pico/time.h"
#include "pico/unique_id.h"
#include "pins.h"
#include "test.h"

namespace commands {

namespace {

using rc::Args;
using rc::Out;

rc::Console* g_console = nullptr;

bool is(const char* a, const char* b) { return strcmp(a, b) == 0; }
double d(float v) { return static_cast<double>(v); }   // printf takes doubles; say so (-Wdouble-promotion)

// Waits, keeping the board running (receiver, generator, IMU, LED).
void wait_ms(uint32_t ms) {
    const uint32_t t0 = app::now_ms();
    while (app::now_ms() - t0 < ms) app::background();
}

// "@result <name> pass|fail <detail>": the same lines as the unit tests (test/test.h).
struct Results {
    Out& out;
    int passed = 0;
    int failed = 0;
    void line(const char* name, bool ok, const char* fmt, ...) __attribute__((format(printf, 4, 5)));
    const char* summary() {
        out.printf("@summary passed=%d failed=%d\r\n", passed, failed);
        return failed ? "tests failed" : nullptr;
    }
};

void Results::line(const char* name, bool ok, const char* fmt, ...) {
    char buf[200];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    out.printf("@result %s %s %s\r\n", name, ok ? "pass" : "fail", buf);
    (ok ? passed : failed)++;
}

// ---------------------------------------------------------------------------------------------------------------
// General

const char* cmd_version(const Args&, Out& out) {
    out.printf("version=%s git=%s board=%s chip=%s tests=yes\r\n", SD_FW_VERSION, SD_GIT, board::name(), board::chip());
    return nullptr;
}

void print_imu_line(Out& out) {
    out.printf("imu=%s error=%d (%s) config_load_ms=%lu samples=%lu rate_hz=%.1f\r\n", imu::state_name(imu::state()),
               imu::last_error(), imu::error_name(imu::last_error()), static_cast<unsigned long>(imu::config_load_ms()),
               static_cast<unsigned long>(imu::samples()), d(imu::rate_hz()));
}

const char* link_name(uint32_t now) {
    if (!app::g.rx.have_frame()) return "none";
    return app::g.link_lost(now) ? "lost" : "ok";
}

void print_detect(Out& out) {
    const rc::Receiver& rx = app::g.rx;
    out.printf("mode=%s source=%s serial=%s locks=%lu link=%s\r\n", rc::input_mode_name(rx.mode()),
               rc::source_name(rx.source()), rc::serial_cfg_name(rx.serial_cfg()),
               static_cast<unsigned long>(rx.locks()), link_name(app::now_ms()));
}

const char* cmd_status(const Args&, Out& out) {
    char id[2 * PICO_UNIQUE_BOARD_ID_SIZE_BYTES + 1];
    pico_get_unique_board_id_string(id, sizeof id);
    out.printf("uptime_ms=%lu id=%s\r\n", static_cast<unsigned long>(app::now_ms()), id);
    out.printf("vbus=%d vbat_v=%.2f vbat_raw=%u pg_left=%d pg_right=%d chip_temp_c=%.1f en_left=%d en_right=%d "
               "reg_cutoff=%d\r\n",
               board::vbus(), d(board::vbat_volts()), board::vbat_raw(), board::power_good_left(),
               board::power_good_right(), d(board::chip_temp_c()), board::servo_reg_on(board::Side::Left),
               board::servo_reg_on(board::Side::Right), app::g.reg_cutoff);
    print_imu_line(out);
    print_detect(out);
    out.printf("generator=%s%s frames_sent=%lu\r\n", rc_gen::mode_name(rc_gen::mode()),
               rc_gen::failsafe() ? " failsafe" : "", static_cast<unsigned long>(rc_gen::frames_sent()));
    out.printf("loop_max_us=%lu\r\n", static_cast<unsigned long>(app::g.loop_max_us));
    app::g.loop_max_clear = true;
    return nullptr;
}

// ---------------------------------------------------------------------------------------------------------------
// 5 V servo regulators (bench testing; the product firmware's output stage owns them, PLAN.md section 7)

constexpr uint32_t kPowerGoodTimeoutUs = 50000;   // soft start is 10 ms (STATUS.md)

bool power_good(board::Side s) { return s == board::Side::Left ? board::power_good_left() : board::power_good_right(); }
const char* side_name(board::Side s) { return s == board::Side::Left ? "left" : "right"; }

void print_reg(Out& out) {
    out.printf("en_left=%d pg_left=%d en_right=%d pg_right=%d vbat_v=%.2f reg_cutoff=%d\r\n",
               board::servo_reg_on(board::Side::Left), board::power_good_left(),
               board::servo_reg_on(board::Side::Right), board::power_good_right(), d(board::vbat_volts()),
               app::g.reg_cutoff);
}

// One regulator on, then wait for power-good. None within kPowerGoodTimeoutUs: off again.
const char* reg_on(board::Side s, Out& out) {
    if (board::servo_reg_on(s)) return nullptr;
    board::servo_reg_set(s, true);
    const uint64_t t0 = time_us_64();
    while (!power_good(s)) {
        if (time_us_64() - t0 > kPowerGoodTimeoutUs) {
            board::servo_reg_set(s, false);
            out.printf("%s: no power-good in %lu ms, turned off again\r\n", side_name(s),
                       static_cast<unsigned long>(kPowerGoodTimeoutUs / 1000));
            return "no power-good";
        }
        app::background();
    }
    out.printf("%s: power-good after %lu us\r\n", side_name(s), static_cast<unsigned long>(time_us_64() - t0));
    return nullptr;
}

// reg | reg on|off | reg left|right on|off. "on" needs app::kRegMinV at the XT60, and with both sides it turns
// the left on and waits for its power-good before the right (STATUS.md: one regulator at a time).
const char* cmd_reg(const Args& a, Out& out) {
    constexpr const char* kUsage = "usage: reg [left|right] [on|off]";
    using board::Side;
    if (a.argc == 1) {
        print_reg(out);
        return nullptr;
    }
    bool left = true;
    bool right = true;
    int i = 1;
    if (is(a.argv[1], "left")) {
        right = false;
        i = 2;
    } else if (is(a.argv[1], "right")) {
        left = false;
        i = 2;
    }
    if (a.argc != i + 1) return kUsage;
    const char* what = a.argv[i];
    if (is(what, "off")) {
        if (right) board::servo_reg_set(Side::Right, false);
        if (left) board::servo_reg_set(Side::Left, false);
        print_reg(out);
        return nullptr;
    }
    if (!is(what, "on")) return kUsage;
    const float v = board::vbat_volts();
    if (v < app::kRegMinV) {
        out.printf("vbat_v=%.2f, needs %.1f V or more\r\n", d(v), d(app::kRegMinV));
        return "battery too low";
    }
    app::g.reg_cutoff = false;
    const char* err = nullptr;
    if (left) err = reg_on(Side::Left, out);
    if (err == nullptr && right) err = reg_on(Side::Right, out);
    print_reg(out);
    return err;
}

// gpio <n>: what the pin is really doing. out is what SIO drives; in is the pad's own reading of the pin.
// func 5 is SIO. iso=1 would hold the pad at its last state whatever the MCU drives (RP2350 pad isolation).
const char* cmd_gpio(const Args& a, Out& out) {
    if (a.argc != 2) return "usage: gpio <n>";
    char* end = nullptr;
    const long n = strtol(a.argv[1], &end, 10);
    if (*end != '\0' || n < 0 || n >= static_cast<long>(pins::kGpioCount)) return "no such GPIO";
    const unsigned g = static_cast<unsigned>(n);
    const uint32_t pad = pads_bank0_hw->io[g];
    auto bit = [pad](uint32_t mask) { return (pad & mask) ? 1 : 0; };
    out.printf("gpio%u func=%u oe=%d out=%d in=%d pad=0x%03lx iso=%d od=%d ie=%d drive=%lu pue=%d pde=%d\r\n", g,
               static_cast<unsigned>(gpio_get_function(g)), gpio_get_dir(g) ? 1 : 0, gpio_get_out_level(g) ? 1 : 0,
               gpio_get(g) ? 1 : 0, static_cast<unsigned long>(pad), bit(PADS_BANK0_GPIO0_ISO_BITS),
               bit(PADS_BANK0_GPIO0_OD_BITS), bit(PADS_BANK0_GPIO0_IE_BITS),
               static_cast<unsigned long>((pad & PADS_BANK0_GPIO0_DRIVE_BITS) >> PADS_BANK0_GPIO0_DRIVE_LSB),
               bit(PADS_BANK0_GPIO0_PUE_BITS), bit(PADS_BANK0_GPIO0_PDE_BITS));
    return nullptr;
}

const char* cmd_led(const Args& a, Out& out) {
    if (a.argc == 2 && is(a.argv[1], "auto")) {
        app::g.led_mode = app::LedMode::Auto;
    } else if (a.argc == 2 && is(a.argv[1], "on")) {
        app::g.led_mode = app::LedMode::On;
    } else if (a.argc == 2 && is(a.argv[1], "off")) {
        app::g.led_mode = app::LedMode::Off;
    } else {
        return "usage: led auto|on|off";
    }
    out.printf("led=%s\r\n", a.argv[1]);
    return nullptr;
}

const char* cmd_echo(const Args& a, Out& out) {
    if (a.argc == 2 && is(a.argv[1], "on")) {
        g_console->set_echo(true);
    } else if (a.argc == 2 && is(a.argv[1], "off")) {
        g_console->set_echo(false);
    } else if (a.argc != 1) {
        return "usage: echo [on|off]";
    }
    out.printf("echo=%s\r\n", g_console->echo() ? "on" : "off");
    return nullptr;
}

const char* cmd_bootsel(const Args&, Out& out) {
    out.print("rebooting into the USB bootloader: copy a .uf2 to the drive that appears\r\n");
    app::g.reset = app::Reset::Bootsel;
    return nullptr;
}

const char* cmd_reboot(const Args&, Out&) {
    app::g.reset = app::Reset::Reboot;
    return nullptr;
}

const char* cmd_test(const Args& a, Out& out) {
    rc::test::Summary s = rc::test::run(a.argc > 1 ? a.argv[1] : nullptr, out);
    if (s.passed + s.failed == 0) return "no test matches";
    return s.failed ? "tests failed" : nullptr;
}

// ---------------------------------------------------------------------------------------------------------------
// Receiver input (S-BUS / i-bus on J3, GPIO1)

const char* cmd_input(const Args& a, Out& out) {
    constexpr const char* kUsage = "usage: input [auto|sbus|ibus]";
    if (a.argc == 2) {
        rc::InputMode m;
        if (!rc::input_mode_from_name(a.argv[1], m) || m == rc::InputMode::Pwm || m == rc::InputMode::Ppm) {
            return kUsage;   // this board has no PWM or PPM input pins
        }
        app::g.rx.set_mode(m, app::now_ms());
    } else if (a.argc != 1) {
        return kUsage;
    }
    print_detect(out);
    return nullptr;
}

const char* cmd_channels(const Args&, Out& out) {
    const uint32_t now = app::now_ms();
    const rc::Receiver& rx = app::g.rx;
    const rc::ChannelFrame& f = rx.frame();
    const unsigned count = rx.have_frame() ? f.count : 0u;
    out.printf("source=%s link=%s count=%u last_frame_ms_ago=%ld\r\n", rc::source_name(rx.last_source()),
               link_name(now), count, rx.have_frame() ? static_cast<long>(now - rx.frame_ms()) : -1L);
    for (unsigned i = 0; i < count; ++i) {
        out.printf("ch%u=%u%s", i + 1, static_cast<unsigned>(f.us[i]), i + 1 < count ? " " : "\r\n");
    }
    if (rx.last_source() == rc::Source::Sbus) {
        out.printf("ch17=%d ch18=%d failsafe=%d frame_lost=%d\r\n", f.ch17, f.ch18, f.failsafe, f.frame_lost);
    }
    return nullptr;
}

const char* cmd_rx(const Args&, Out& out) {
    const rc::Receiver& rx = app::g.rx;
    print_detect(out);
    out.printf("ibus_frames=%lu ibus_bad=%lu sbus_frames=%lu sbus_bad=%lu sbus_lost_flags=%lu\r\n",
               static_cast<unsigned long>(rx.ibus().frames()), static_cast<unsigned long>(rx.ibus().bad_checksums()),
               static_cast<unsigned long>(rx.sbus().frames()), static_cast<unsigned long>(rx.sbus().bad_frames()),
               static_cast<unsigned long>(rx.sbus().lost_flags()));
    out.printf("serial_bytes=%lu serial_errors=%lu serial_overruns=%lu pin_level=%d\r\n",
               static_cast<unsigned long>(serial_in::bytes()), static_cast<unsigned long>(serial_in::errors()),
               static_cast<unsigned long>(serial_in::overruns()), gpio_get(pins::kRcSerial));
    return nullptr;
}

const char* cmd_gen(const Args& a, Out& out) {
    constexpr const char* kUsage = "usage: gen [off|ibus|sbus-inverted|sbus] [failsafe]";
    if (a.argc >= 2) {
        rc_gen::Mode m;
        if (!rc_gen::mode_from_name(a.argv[1], m)) return kUsage;
        const bool fs = a.argc == 3 && is(a.argv[2], "failsafe");
        if (a.argc == 3 && !fs) return kUsage;
        if (a.argc > 3) return kUsage;
        rc_gen::set(m, fs);
    }
    out.printf("generator=%s%s frames_sent=%lu (J24 pin 3 to J3 pin 3 loops it back)\r\n",
               rc_gen::mode_name(rc_gen::mode()), rc_gen::failsafe() ? " failsafe" : "",
               static_cast<unsigned long>(rc_gen::frames_sent()));
    return nullptr;
}

// Times the serial pin's high levels by polling it for 100 ms (holds up the main loop meanwhile), to find out what
// is wired to J3. From rc_usb. With the S-BUS inverted setting the pin reads inverted.
const char* cmd_probe(const Args&, Out& out) {
    constexpr uint64_t kWindowUs = 100000;
    const unsigned pin = pins::kRcSerial;
    uint32_t edges = 0, highs = 0, min_high = 0xFFFFFFFFu, max_high = 0;
    uint64_t sum_high = 0;
    const uint64_t start = time_us_64();
    bool level = gpio_get(pin);
    const bool first = level;
    uint64_t rise = 0;
    bool have_rise = false;
    uint64_t now;
    while ((now = time_us_64()) - start < kWindowUs) {
        const bool v = gpio_get(pin);
        if (v == level) continue;
        ++edges;
        level = v;
        if (v) {
            rise = now;
            have_rise = true;
        } else if (have_rise) {
            const uint32_t w = static_cast<uint32_t>(now - rise);
            ++highs;
            sum_high += w;
            if (w < min_high) min_high = w;
            if (w > max_high) max_high = w;
        }
    }
    out.printf("pin=GPIO%u serial=%s start=%d edges=%lu high_pulses=%lu", pin,
               rc::serial_cfg_name(app::g.rx.serial_cfg()), first, static_cast<unsigned long>(edges),
               static_cast<unsigned long>(highs));
    if (highs) {
        out.printf(" high_us_min=%lu avg=%lu max=%lu", static_cast<unsigned long>(min_high),
                   static_cast<unsigned long>(sum_high / highs), static_cast<unsigned long>(max_high));
    }
    out.print("\r\n");
    return nullptr;
}

// One protocol through the loopback: the generator sends it, the receiver must find it on its own and decode it.
void rxtest_one(Results& r, rc_gen::Mode gen, rc::Source want, rc::SerialCfg want_cfg, const char* name) {
    rc::Receiver& rx = app::g.rx;
    rc_gen::set(gen, false);
    rx.set_mode(rc::InputMode::Auto, app::now_ms());
    const uint32_t t0 = app::now_ms();
    while (app::now_ms() - t0 < 2000 && rx.source() == rc::Source::None) app::background();
    const uint32_t lock_ms = app::now_ms() - t0;
    char tname[40];
    snprintf(tname, sizeof tname, "rx_%s_detect", name);
    const bool locked = rx.source() == want && rx.serial_cfg() == want_cfg;
    r.line(tname, locked, "source=%s serial=%s after %lu ms", rc::source_name(rx.source()),
           rc::serial_cfg_name(rx.serial_cfg()), static_cast<unsigned long>(lock_ms));
    if (!locked) return;

    // Steady state: no damaged frames, every channel as sent.
    const uint32_t bad0 = rx.ibus().bad_checksums() + rx.sbus().bad_frames();
    const uint32_t err0 = serial_in::errors() + serial_in::overruns();
    const uint32_t upd0 = rx.updates();
    wait_ms(500);
    const uint32_t bad = rx.ibus().bad_checksums() + rx.sbus().bad_frames() - bad0;
    const uint32_t err = serial_in::errors() + serial_in::overruns() - err0;
    const uint32_t frames = rx.updates() - upd0;
    const uint32_t period = gen == rc_gen::Mode::Ibus ? rc_gen::kIbusPeriodMs : rc_gen::kSbusPeriodMs;
    const uint32_t expect = 500 / period;
    snprintf(tname, sizeof tname, "rx_%s_frames", name);
    r.line(tname, bad == 0 && err == 0 && frames + 3 >= expect && frames <= expect + 3,
           "frames=%lu (expected about %lu) bad=%lu uart_errors=%lu", static_cast<unsigned long>(frames),
           static_cast<unsigned long>(expect), static_cast<unsigned long>(bad), static_cast<unsigned long>(err));

    const rc::ChannelFrame& f = rx.frame();
    const int want_count = gen == rc_gen::Mode::Ibus ? rc::IbusParser::kChannels : rc::SbusParser::kChannels;
    int wrong = 0, first_wrong = -1;
    for (int ch = 1; ch < want_count; ++ch) {
        if (std::abs(static_cast<int>(f.us[ch]) - static_cast<int>(rc_gen::channel_us(ch, 0))) > 1) {
            if (first_wrong < 0) first_wrong = ch;
            ++wrong;
        }
    }
    const bool ch1_ok = f.us[0] >= 999 && f.us[0] <= 2001;
    snprintf(tname, sizeof tname, "rx_%s_channels", name);
    if (first_wrong >= 0) {
        r.line(tname, false, "count=%u, %d wrong: ch%d=%u, sent %u", f.count, wrong, first_wrong + 1,
               f.us[first_wrong], rc_gen::channel_us(first_wrong, 0));
    } else {
        r.line(tname, f.count == want_count && ch1_ok, "count=%u ch1=%u ch2=%u ch%d=%u", f.count, f.us[0], f.us[1],
               want_count, f.us[want_count - 1]);
    }

    if (want == rc::Source::Sbus) {   // the failsafe flag must come through and count as link lost
        const bool before = f.failsafe;
        rc_gen::set(gen, true);
        wait_ms(60);
        const bool fs = rx.frame().failsafe;
        const bool lost = app::g.link_lost(app::now_ms());
        rc_gen::set(gen, false);
        wait_ms(60);
        const bool after = rx.frame().failsafe;
        snprintf(tname, sizeof tname, "rx_%s_failsafe", name);
        r.line(tname, !before && fs && lost && !after, "flag off=%d, on=%d (link lost=%d), off again=%d", before, fs,
               lost, after);
    }
}

// Loopback test of the receiver input: needs a wire from J24 pin 3 (ESP32 TX) to J3 pin 3 (S), and no ESP32.
const char* cmd_rxtest(const Args&, Out& out) {
    Results r{out};
    out.print("needs a wire from J24 pin 3 (ESP TX) to J3 pin 3 (S.BUS S), and nothing else on J3 or J24\r\n");
    rxtest_one(r, rc_gen::Mode::Ibus, rc::Source::Ibus, rc::SerialCfg::Ibus, "ibus");
    rxtest_one(r, rc_gen::Mode::SbusInverted, rc::Source::Sbus, rc::SerialCfg::SbusInverted, "sbus_inverted");
    rxtest_one(r, rc_gen::Mode::SbusNormal, rc::Source::Sbus, rc::SerialCfg::SbusNormal, "sbus_normal");

    // Signal loss: the generator stops, the link must drop and the search restart.
    rc_gen::set(rc_gen::Mode::Off);
    wait_ms(150);
    const bool lost = app::g.link_lost(app::now_ms());
    wait_ms(rc::Receiver::kRestartMs + 100);
    r.line("rx_signal_loss", lost && app::g.rx.source() == rc::Source::None,
           "link lost after 150 ms=%d, searching again after %lu ms=%d", lost,
           static_cast<unsigned long>(rc::Receiver::kRestartMs + 250), app::g.rx.source() == rc::Source::None);
    if (r.passed == 0) out.print("nothing detected: check the wire from J24 pin 3 to J3 pin 3\r\n");
    return r.summary();
}

// ---------------------------------------------------------------------------------------------------------------
// IMU (BMI270)

void print_sample(Out& out, const imu::Sample& s) {
    const float mag = std::sqrt(s.ax * s.ax + s.ay * s.ay + s.az * s.az);
    out.printf("a_g=%.3f,%.3f,%.3f |a|=%.3f gyro_dps=%.2f,%.2f,%.2f gravity=%s\r\n", d(s.ax), d(s.ay), d(s.az), d(mag),
               d(s.gx), d(s.gy), d(s.gz), imu::gravity_axis(s));
}

const char* imu_status(Out& out) {
    print_imu_line(out);
    out.printf("internal_status=0x%02x int1_edges=%lu int2_edges=%lu polled_reads=%lu read_errors=%lu\r\n",
               imu::internal_status(), static_cast<unsigned long>(imu::int1_edges()),
               static_cast<unsigned long>(imu::int2_edges()), static_cast<unsigned long>(imu::polled_reads()),
               static_cast<unsigned long>(imu::read_errors()));
    float t;
    if (imu::read_temp_c(t) == 0) out.printf("temp_c=%.1f\r\n", d(t));
    imu::Sample s;
    if (imu::latest(s)) print_sample(out, s);
    return nullptr;
}

const char* imu_stream(const Args& a, Out& out) {
    const int secs = a.argc > 2 ? atoi(a.argv[2]) : 5;
    const int hz = a.argc > 3 ? atoi(a.argv[3]) : 20;
    if (secs < 1 || secs > 60 || hz < 1 || hz > 200) return "usage: imu stream [seconds 1..60] [hz 1..200]";
    if (imu::state() != imu::State::Running) return "imu not running";
    out.print("t_ms,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps\r\n");
    const uint32_t t0 = app::now_ms();
    const uint32_t step = 1000u / static_cast<uint32_t>(hz);
    uint32_t next = t0;
    while (app::now_ms() - t0 < static_cast<uint32_t>(secs) * 1000u) {
        app::background();
        const uint32_t now = app::now_ms();
        if (static_cast<int32_t>(now - next) < 0) continue;
        next += step;
        imu::Sample s;
        if (!imu::latest(s)) continue;
        out.printf("%lu,%.4f,%.4f,%.4f,%.3f,%.3f,%.3f\r\n", static_cast<unsigned long>(now - t0), d(s.ax), d(s.ay),
                   d(s.az), d(s.gx), d(s.gy), d(s.gz));
    }
    return nullptr;
}

// Counts the edges on one interrupt line for `ms`, keeping the main loop going.
uint32_t count_edges(bool int2, uint32_t ms, uint32_t& polled) {
    const uint32_t e0 = int2 ? imu::int2_edges() : imu::int1_edges();
    const uint32_t p0 = imu::polled_reads();
    wait_ms(ms);
    polled = imu::polled_reads() - p0;
    return (int2 ? imu::int2_edges() : imu::int1_edges()) - e0;
}

// Automatic checks. Keep the board still while it runs (about 3 s).
const char* imu_test(Out& out) {
    Results r{out};
    out.print("keep the board still\r\n");

    uint8_t id = 0;
    imu::read_chip_id(id);
    r.line("imu_chip_id", id == 0x24, "0x%02x (BMI270 is 0x24)", id);

    if (imu::state() != imu::State::Running) imu::start();
    const bool running = imu::state() == imu::State::Running;
    r.line("imu_config", running && (imu::internal_status() & 0x0F) == 0x01,
           "state=%s error=%s internal_status=0x%02x load_ms=%lu", imu::state_name(imu::state()),
           imu::error_name(imu::last_error()), imu::internal_status(), static_cast<unsigned long>(imu::config_load_ms()));
    if (!running) return r.summary();

    uint32_t polled = 0;
    const uint32_t n1 = count_edges(false, 1000, polled);
    const float lo = imu::kOdrHz * 0.9f, hi = imu::kOdrHz * 1.1f;
    r.line("imu_int1", static_cast<float>(n1) >= lo && static_cast<float>(n1) <= hi && polled == 0,
           "%lu edges in 1 s (expected %.0f +-10%%), %lu reads without an edge", static_cast<unsigned long>(n1),
           d(imu::kOdrHz), static_cast<unsigned long>(polled));

    // INT2: move data ready there for half a second.
    int8_t e = imu::map_data_ready(false, true);
    const uint32_t i1_0 = imu::int1_edges();
    const uint32_t n2 = count_edges(true, 500, polled);
    const uint32_t i1 = imu::int1_edges() - i1_0;
    const int8_t e2 = imu::map_data_ready(true, false);
    r.line("imu_int2", e == 0 && e2 == 0 && static_cast<float>(n2) >= lo / 2 && static_cast<float>(n2) <= hi / 2 &&
                           i1 == 0,
           "%lu edges in 0.5 s (expected %.0f +-10%%); INT1 meanwhile %lu (expected 0)", static_cast<unsigned long>(n2),
           d(imu::kOdrHz / 2), static_cast<unsigned long>(i1));

    // At rest: average 100 samples.
    float sum[6] = {}, sq[6] = {};
    int n = 0;
    uint32_t last = imu::samples();
    const uint32_t t0 = app::now_ms();
    while (n < 100 && app::now_ms() - t0 < 2000) {
        app::background();
        if (imu::samples() == last) continue;
        last = imu::samples();
        imu::Sample s;
        imu::latest(s);
        const float v[6] = {s.ax, s.ay, s.az, s.gx, s.gy, s.gz};
        for (int i = 0; i < 6; ++i) {
            sum[i] += v[i];
            sq[i] += v[i] * v[i];
        }
        ++n;
    }
    float mean[6] = {}, sd[6] = {};
    for (int i = 0; i < 6 && n > 0; ++i) {
        mean[i] = sum[i] / static_cast<float>(n);
        sd[i] = std::sqrt(std::fmax(0.0f, sq[i] / static_cast<float>(n) - mean[i] * mean[i]));
    }
    const float mag = std::sqrt(mean[0] * mean[0] + mean[1] * mean[1] + mean[2] * mean[2]);
    imu::Sample avg{0, mean[0], mean[1], mean[2], mean[3], mean[4], mean[5]};
    r.line("imu_accel_rest", n == 100 && mag > 0.9f && mag < 1.1f,
           "|a|=%.3f g (0.9..1.1) a=%.3f,%.3f,%.3f gravity=%s noise_mg=%.1f,%.1f,%.1f", d(mag), d(mean[0]),
           d(mean[1]), d(mean[2]), imu::gravity_axis(avg), d(sd[0] * 1000), d(sd[1] * 1000), d(sd[2] * 1000));
    const float gmax = std::fmax(std::fabs(mean[3]), std::fmax(std::fabs(mean[4]), std::fabs(mean[5])));
    r.line("imu_gyro_rest", n == 100 && gmax < 3.0f && sd[3] < 1.0f && sd[4] < 1.0f && sd[5] < 1.0f,
           "mean=%.2f,%.2f,%.2f dps (each under 3) noise=%.3f,%.3f,%.3f dps (each under 1)", d(mean[3]), d(mean[4]),
           d(mean[5]), d(sd[3]), d(sd[4]), d(sd[5]));

    float t = 0;
    e = imu::read_temp_c(t);
    r.line("imu_temp", e == 0 && t > 0.0f && t < 70.0f, "%.1f C (%s)", d(t), imu::error_name(e));

    const uint64_t s0 = time_us_64();
    e = imu::accel_self_test();   // ends with a fresh start()
    r.line("imu_selftest", e == 0 && imu::state() == imu::State::Running, "%s, %lu ms; then %s", imu::error_name(e),
           static_cast<unsigned long>((time_us_64() - s0) / 1000), imu::state_name(imu::state()));
    return r.summary();
}

const char* cmd_imu(const Args& a, Out& out) {
    constexpr const char* kUsage = "usage: imu [id|start|read|stream [s] [hz]|test]";
    if (a.argc == 1) return imu_status(out);
    const char* sub = a.argv[1];
    if (is(sub, "id")) {
        uint8_t id = 0;
        imu::read_chip_id(id);
        out.printf("chip_id=0x%02x (BMI270 is 0x24)\r\n", id);
        return id == 0x24 ? nullptr : "wrong chip ID";
    }
    if (is(sub, "start")) {
        const int8_t e = imu::start();
        print_imu_line(out);
        return e == 0 ? nullptr : imu::error_name(e);
    }
    if (is(sub, "read")) {
        if (imu::state() != imu::State::Running) return "imu not running";
        const uint32_t n0 = imu::samples();
        const uint32_t t0 = app::now_ms();
        while (imu::samples() == n0 && app::now_ms() - t0 < 100) app::background();
        imu::Sample s;
        if (imu::samples() == n0 || !imu::latest(s)) return "no new sample in 100 ms";
        print_sample(out, s);
        return nullptr;
    }
    if (is(sub, "stream")) return imu_stream(a, out);
    if (is(sub, "test")) return imu_test(out);
    return kUsage;
}

const rc::Command kCommands[] = {
    {"version", "", "firmware version, git commit, board", cmd_version},
    {"status", "", "uptime, USB, battery, power-good, IMU, receiver, longest loop pass", cmd_status},
    {"imu", "[id|start|read|stream [s] [hz]|test]", "BMI270: status, chip ID, restart, one sample, CSV, self-checks",
     cmd_imu},
    {"rx", "", "receiver auto-detect state and counters", cmd_rx},
    {"input", "[auto|sbus|ibus]", "receiver input: auto-detect (default) or one fixed", cmd_input},
    {"channels", "", "the last receiver frame, in us", cmd_channels},
    {"gen", "[off|ibus|sbus-inverted|sbus] [failsafe]", "test signal on J24 pin 3 (wire it to J3 pin 3)", cmd_gen},
    {"rxtest", "", "receiver loopback test of all three settings (needs the J24-J3 wire)", cmd_rxtest},
    {"probe", "", "time the S.BUS pin's high levels for 100 ms (what is wired to J3?)", cmd_probe},
    {"reg", "[left|right] [on|off]", "5 V servo regulators: state, or on (needs 6 V battery) / off", cmd_reg},
    {"gpio", "<n>", "one pin's function, direction, levels and pad settings", cmd_gpio},
    {"led", "auto|on|off", "status LED: auto shows the state", cmd_led},
    {"echo", "[on|off]", "echo typed characters (for terminals)", cmd_echo},
    {"test", "[filter]", "run the unit tests whose names contain filter", cmd_test},
    {"bootsel", "", "reboot into the USB bootloader (firmware update)", cmd_bootsel},
    {"reboot", "", "restart the firmware", cmd_reboot},
};

}  // namespace

const rc::Command* list() { return kCommands; }
size_t count() { return sizeof kCommands / sizeof kCommands[0]; }
void set_console(rc::Console* console) { g_console = console; }

}  // namespace commands
