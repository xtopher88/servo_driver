/*
 * servo_driver rev A (RP2354B: RP2350B with 2 MB flash in the package, 12 MHz crystal). Based on rc_usb's board
 * header, which is based on the SDK's pico2.h. Pins the firmware uses are in src/board/servo_driver/pins.h, not here.
 */

// -----------------------------------------------------
// NOTE: THIS HEADER IS ALSO INCLUDED BY ASSEMBLER SO
//       SHOULD ONLY CONSIST OF PREPROCESSOR DIRECTIVES
// -----------------------------------------------------

#ifndef _BOARDS_SERVO_DRIVER_H
#define _BOARDS_SERVO_DRIVER_H

pico_board_cmake_set(PICO_PLATFORM, rp2350)

#define SERVO_DRIVER_BOARD

// RP2350B: the 80-pin package, GPIO0..47
#define PICO_RP2350A 0

// No debug UART is brought out; the USB CDC port is the console.
#define PICO_DEFAULT_LED_PIN 3

// Flash is inside the package; the same clock divider as the Pico 2.
#ifndef PICO_FLASH_SPI_CLKDIV
#define PICO_FLASH_SPI_CLKDIV 2
#endif

pico_board_cmake_set_default(PICO_FLASH_SIZE_BYTES, (2 * 1024 * 1024))
#ifndef PICO_FLASH_SIZE_BYTES
#define PICO_FLASH_SIZE_BYTES (2 * 1024 * 1024)
#endif

// 12 MHz crystal. Longer start-up allowance than the default, as many third-party boards use.
#ifndef PICO_XOSC_STARTUP_DELAY_MULTIPLIER
#define PICO_XOSC_STARTUP_DELAY_MULTIPLIER 64
#endif

pico_board_cmake_set_default(PICO_RP2350_A2_SUPPORTED, 1)
#ifndef PICO_RP2350_A2_SUPPORTED
#define PICO_RP2350_A2_SUPPORTED 1
#endif

#endif
