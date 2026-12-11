// The receiver's serial input: the UART on pins::kRcSerial (UART1 RX on every board). Read on every main-loop pass,
// so a frame is handled as soon as its last byte arrives (PLAN.md section 6.5 rule 1); the 32-byte hardware FIFO
// holds 2.8 ms of i-bus or 3.5 ms of S-BUS, far longer than a loop pass.
#pragma once

#include <cstddef>
#include <cstdint>

#include "input/receiver.h"

namespace serial_in {

// i-bus: 115200 8N1. S-BUS: 100000 8E2, inverted with the pin's input override or not. Empties the FIFO.
void configure(rc::SerialCfg cfg);

// Moves received bytes into buf; returns how many. Bytes with a framing, parity or break error are dropped.
size_t read(uint8_t* buf, size_t max);

uint32_t bytes();        // good bytes received since start
uint32_t errors();       // bytes dropped for framing, parity or break errors
uint32_t overruns();     // times the FIFO overflowed (the loop did not read it in time)

}  // namespace serial_in
