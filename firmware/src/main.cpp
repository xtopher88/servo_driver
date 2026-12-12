// servo_driver firmware, bring-up stage (README.md): USB console, the BMI270, and the S-BUS / i-bus receiver input
// with rc_usb's auto-detect. The servo outputs are not driven. The 5 V regulators stay off unless the `reg` command
// turns them on, and the battery guard below turns them off again.
#include "app.h"
#include "board/board.h"
#include "board/serial_in.h"
#include "commands.h"
#include "core/console.h"
#include "hardware/watchdog.h"
#include "hw/imu.h"
#include "hw/rc_gen.h"
#include "hw/usb_console.h"
#include "pico/bootrom.h"
#include "pico/time.h"

app::State app::g;

uint32_t app::now_ms() { return to_ms_since_boot(get_absolute_time()); }

namespace {

constexpr uint32_t kResetDelayMs = 50;   // time for the reply to reach the PC before a reset

usb_console::Out g_out;
rc::Console g_console(commands::list(), commands::count(), g_out);

void poll_console() {
    char buf[64];
    size_t n;
    while ((n = usb_console::read(buf, sizeof buf)) > 0) {
        for (size_t i = 0; i < n; ++i) g_console.feed(buf[i]);
    }
    g_out.flush();
}

// Drains the UART into the receiver; a frame is taken the moment its last byte is read (as rc_usb).
void poll_receiver(uint32_t now_ms) {
    static rc::SerialCfg applied = rc::SerialCfg::Ibus;
    rc::Receiver& rx = app::g.rx;
    if (rx.serial_cfg() != applied) {
        applied = rx.serial_cfg();
        serial_in::configure(applied);
    }
    uint8_t buf[32];
    size_t n;
    while ((n = serial_in::read(buf, sizeof buf)) > 0) rx.serial_bytes(buf, n, now_ms);
    rx.tick(now_ms);
}

// Auto: IMU fault = fast blink (5 Hz). Otherwise receiver locked = on, with a short off blink each second;
// link lost = slow double blink; no receiver = a short blink each second (heartbeat).
void update_led(uint32_t now_ms) {
    switch (app::g.led_mode) {
    case app::LedMode::On: board::led_set(true); return;
    case app::LedMode::Off: board::led_set(false); return;
    case app::LedMode::Auto: break;
    }
    const uint32_t t = now_ms % 1000;
    bool on;
    if (imu::state() != imu::State::Running) {
        on = (now_ms % 200) < 100;
    } else if (app::g.rx.source() != rc::Source::None && !app::g.link_lost(now_ms)) {
        on = t >= 50;
    } else if (app::g.rx.have_frame()) {
        on = t < 100 || (t >= 200 && t < 300);
    } else {
        on = t < 50;
    }
    board::led_set(on);
}

// While either 5 V regulator is on, check the battery every 10 ms; below app::kRegMinV for app::kRegCutoffMs, turn
// both off. No servo signals to set low first: this firmware does not drive them.
void poll_reg_guard(uint32_t now_ms) {
    static uint32_t last_check = 0;
    static uint32_t low_since = 0;
    static bool low = false;
    if (!board::servo_reg_on(board::Side::Left) && !board::servo_reg_on(board::Side::Right)) {
        low = false;
        return;
    }
    if (now_ms - last_check < 10) return;
    last_check = now_ms;
    if (board::vbat_volts() >= app::kRegMinV) {
        low = false;
        return;
    }
    if (!low) {
        low = true;
        low_since = now_ms;
    } else if (now_ms - low_since >= app::kRegCutoffMs) {
        board::servo_reg_set(board::Side::Right, false);
        board::servo_reg_set(board::Side::Left, false);
        app::g.reg_cutoff = true;
        low = false;
    }
}

void do_reset_if_asked() {
    if (app::g.reset == app::Reset::None) return;
    g_out.flush();
    sleep_ms(kResetDelayMs);
    if (app::g.reset == app::Reset::Bootsel) {
        reset_usb_boot(0, 0);
    } else {
        watchdog_reboot(0, 0, 0);
    }
    while (true) tight_loop_contents();
}

}  // namespace

void app::background() {
    const uint32_t now = now_ms();
    rc_gen::poll(now);
    poll_receiver(now);
    imu::poll();
    poll_reg_guard(now);
    update_led(now);
}

int main() {
    board::init();
    usb_console::init();
    serial_in::configure(app::g.rx.serial_cfg());
    commands::set_console(&g_console);
    imu::init_bus();
    imu::start();   // about 0.2 s: the 8 KB config upload and Bosch's waits

    uint64_t prev_us = time_us_64();
    while (true) {
        app::background();
        poll_console();
        do_reset_if_asked();

        const uint64_t now_us = time_us_64();
        const uint32_t pass_us = static_cast<uint32_t>(now_us - prev_us);
        if (app::g.loop_max_clear) {
            app::g.loop_max_us = 0;
            app::g.loop_max_clear = false;
        } else if (pass_us > app::g.loop_max_us) {
            app::g.loop_max_us = pass_us;
        }
        prev_us = now_us;
    }
}
