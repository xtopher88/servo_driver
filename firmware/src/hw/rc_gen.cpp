#include "hw/rc_gen.h"

#include <cstring>
#include <initializer_list>

#include "hardware/gpio.h"
#include "hardware/uart.h"
#include "input/ibus.h"
#include "input/sbus.h"
#include "pins.h"

namespace rc_gen {

namespace {
uart_inst_t* const kUart = uart1;   // GPIO42 is UART1 TX on the UART_AUX function
static_assert(pins::kEspTx % 4 == 2, "the generator uses a UART_AUX TX pin (GPIO 4n+2)");

Mode g_mode = Mode::Off;
bool g_failsafe = false;
uint32_t g_last_ms = 0;
uint32_t g_sent = 0;

void release_pin() {
    gpio_set_outover(pins::kEspTx, GPIO_OVERRIDE_NORMAL);
    gpio_init(pins::kEspTx);   // input, so J24 pin 3 is quiet
    gpio_disable_pulls(pins::kEspTx);
}
}  // namespace

uint16_t channel_us(int ch, uint32_t now_ms) {
    if (ch == 0) {
        const uint32_t t = now_ms % 2000;   // triangle, 1000..2000..1000 us over 2 s
        return static_cast<uint16_t>(t < 1000 ? 1000 + t : 3000 - t);
    }
    return static_cast<uint16_t>(1000 + 50 * (ch + 1));
}

void set(Mode mode, bool failsafe) {
    g_failsafe = failsafe;
    if (mode == g_mode) return;
    g_mode = mode;
    if (mode == Mode::Off) {
        uart_deinit(kUart);
        release_pin();
        return;
    }
    const bool ibus = mode == Mode::Ibus;
    uart_init(kUart, ibus ? 115200 : 100000);
    uart_set_hw_flow(kUart, false, false);
    if (ibus) {
        uart_set_format(kUart, 8, 1, UART_PARITY_NONE);
    } else {
        uart_set_format(kUart, 8, 2, UART_PARITY_EVEN);
    }
    uart_set_fifo_enabled(kUart, true);
    gpio_set_function(pins::kEspTx, UART_FUNCSEL_NUM(kUart, pins::kEspTx));
    gpio_set_outover(pins::kEspTx, mode == Mode::SbusInverted ? GPIO_OVERRIDE_INVERT : GPIO_OVERRIDE_NORMAL);
    g_last_ms = 0;
}

Mode mode() { return g_mode; }
bool failsafe() { return g_failsafe; }

const char* mode_name(Mode m) {
    switch (m) {
    case Mode::Off: return "off";
    case Mode::Ibus: return "ibus";
    case Mode::SbusInverted: return "sbus-inverted";
    case Mode::SbusNormal: return "sbus";
    }
    return "?";
}

bool mode_from_name(const char* s, Mode& m) {
    for (Mode k : {Mode::Off, Mode::Ibus, Mode::SbusInverted, Mode::SbusNormal}) {
        if (strcmp(s, mode_name(k)) == 0) {
            m = k;
            return true;
        }
    }
    return false;
}

void poll(uint32_t now_ms) {
    if (g_mode == Mode::Off) return;
    const uint32_t period = g_mode == Mode::Ibus ? kIbusPeriodMs : kSbusPeriodMs;
    if (g_last_ms != 0 && now_ms - g_last_ms < period) return;
    if (!(uart_get_hw(kUart)->fr & UART_UARTFR_TXFE_BITS)) return;   // the last frame is still going out
    g_last_ms = now_ms;

    if (g_mode == Mode::Ibus) {
        uint16_t us[rc::IbusParser::kChannels];
        for (int i = 0; i < rc::IbusParser::kChannels; ++i) us[i] = channel_us(i, now_ms);
        uint8_t frame[rc::IbusParser::kFrameSize];
        rc::ibus_encode(us, frame);
        uart_write_blocking(kUart, frame, sizeof frame);   // 32 bytes: fits the empty FIFO, so no wait
    } else {
        uint16_t raw[rc::SbusParser::kChannels];
        for (int i = 0; i < rc::SbusParser::kChannels; ++i) raw[i] = rc::sbus_from_us(channel_us(i, now_ms));
        uint8_t frame[rc::SbusParser::kFrameSize];
        rc::sbus_encode(raw, g_failsafe ? rc::kSbusFlagFailsafe : 0, frame);
        uart_write_blocking(kUart, frame, sizeof frame);
    }
    ++g_sent;
}

uint32_t frames_sent() { return g_sent; }

}  // namespace rc_gen
