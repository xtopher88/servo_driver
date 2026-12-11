// Pin rules shared by every board's pins.h. No SDK calls: also built into the PC unit tests.
#pragma once

namespace pin_rules {

// UART function pins, the same on RP2040 and RP2350 (datasheets, GPIO function tables): TX on GPIO 4n, RX on 4n+1;
// the UART number alternates UART0, UART1, UART1, UART0 every 4 pins (GPIO0 UART0, 4 UART1, 8 UART1, 12 UART0, ...).
constexpr int uart_index(unsigned gpio) { return static_cast<int>(((gpio >> 2) ^ (gpio >> 3)) & 1u); }
constexpr int uart_rx_index(unsigned gpio) { return gpio % 4 == 1 ? uart_index(gpio) : -1; }
constexpr int uart_tx_index(unsigned gpio) { return gpio % 4 == 0 ? uart_index(gpio) : -1; }

static_assert(uart_tx_index(0) == 0 && uart_rx_index(1) == 0, "GPIO0/1 are UART0");
static_assert(uart_rx_index(5) == 1 && uart_rx_index(37) == 1, "GPIO5 and GPIO37 are UART1 RX");
static_assert(uart_tx_index(16) == 0 && uart_rx_index(21) == 1, "GPIO16 UART0 TX, GPIO21 UART1 RX");

}  // namespace pin_rules
