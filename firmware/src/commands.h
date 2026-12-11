// The console commands (as rc_usb: one command per line; "@ok" or "@error <reason>" after each).
#pragma once

#include <cstddef>

#include "core/console.h"

namespace commands {

const rc::Command* list();
size_t count();
void set_console(rc::Console* console);   // for `echo`

}  // namespace commands
