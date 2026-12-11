#include "hw/usb_console.h"

#include "pico/stdio.h"
#include "pico/stdio_usb.h"
#include "pico/stdlib.h"

namespace usb_console {

void init() { stdio_init_all(); }

bool connected() { return stdio_usb_connected(); }

size_t read(char* buf, size_t max) {
    size_t n = 0;
    while (n < max) {
        const int c = getchar_timeout_us(0);
        if (c == PICO_ERROR_TIMEOUT || c < 0) break;
        buf[n++] = static_cast<char>(c);
    }
    return n;
}

void Out::write(const char* s, size_t n) {
    if (n == 0) return;
    stdio_put_string(s, static_cast<int>(n), false, false);
}

void Out::flush() { stdio_flush(); }

}  // namespace usb_console
