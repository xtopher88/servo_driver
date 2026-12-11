// The console port: the SDK's USB CDC stdio (pico_stdio_usb). It also gives the picotool reset interface and the
// 1200-baud reset, so `picotool load -f` and `picotool reboot -f -u` work while the firmware runs.
// rc_usb has its own TinyUSB descriptors because it is also a joystick; this board needs only the CDC port, for now.
#pragma once

#include <cstddef>

#include "core/console.h"

namespace usb_console {

void init();
bool connected();                       // a program has the port open
size_t read(char* buf, size_t max);     // received characters, without waiting

// Console output. Text sent while no program has the port open is dropped (pico_stdio_usb does that).
class Out final : public rc::Out {
public:
    void write(const char* s, size_t n) override;
    void flush();
};

}  // namespace usb_console
