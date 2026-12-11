#include "board/serial_in.h"

#include "board/pin_rules.h"
#include "hardware/gpio.h"
#include "hardware/uart.h"
#include "pins.h"

namespace serial_in {

namespace {
constexpr unsigned kIbusBaud = 115200;
constexpr unsigned kSbusBaud = 100000;
constexpr int kUartIndex = pin_rules::uart_rx_index(pins::kRcSerial);
static_assert(kUartIndex >= 0, "the RC serial input must be a UART RX pin");

bool g_init = false;
uint32_t g_bytes = 0;
uint32_t g_errors = 0;
uint32_t g_overruns = 0;

uart_inst_t* uart() { return UART_INSTANCE(kUartIndex); }
}  // namespace

void configure(rc::SerialCfg cfg) {
    const bool ibus = cfg == rc::SerialCfg::Ibus;
    const bool inverted = cfg == rc::SerialCfg::SbusInverted;
    if (!g_init) {
        uart_init(uart(), ibus ? kIbusBaud : kSbusBaud);
        uart_set_hw_flow(uart(), false, false);
        uart_set_fifo_enabled(uart(), true);
        gpio_set_function(pins::kRcSerial, GPIO_FUNC_UART);
        g_init = true;
    } else {
        uart_set_baudrate(uart(), ibus ? kIbusBaud : kSbusBaud);
    }
    if (ibus) {
        uart_set_format(uart(), 8, 1, UART_PARITY_NONE);
    } else {
        uart_set_format(uart(), 8, 2, UART_PARITY_EVEN);
    }
    gpio_set_inover(pins::kRcSerial, inverted ? GPIO_OVERRIDE_INVERT : GPIO_OVERRIDE_NORMAL);
    // Pull to the idle level, so an open input reads idle rather than a break.
    if (inverted) {
        gpio_pull_down(pins::kRcSerial);
    } else {
        gpio_pull_up(pins::kRcSerial);
    }
    uart_hw_t* hw = uart_get_hw(uart());
    while (!(hw->fr & UART_UARTFR_RXFE_BITS)) (void)hw->dr;   // bytes received with the old setting
    hw->rsr = 0;                                              // clear the error flags
}

size_t read(uint8_t* buf, size_t max) {
    uart_hw_t* hw = uart_get_hw(uart());
    size_t n = 0;
    while (n < max && !(hw->fr & UART_UARTFR_RXFE_BITS)) {
        const uint32_t dr = hw->dr;
        if (dr & UART_UARTDR_OE_BITS) ++g_overruns;
        if (dr & (UART_UARTDR_FE_BITS | UART_UARTDR_PE_BITS | UART_UARTDR_BE_BITS)) {
            ++g_errors;
            continue;
        }
        buf[n++] = static_cast<uint8_t>(dr & 0xFF);
        ++g_bytes;
    }
    return n;
}

uint32_t bytes() { return g_bytes; }
uint32_t errors() { return g_errors; }
uint32_t overruns() { return g_overruns; }

}  // namespace serial_in
