// servo_driver rev A pins. Written by hand on 2026-12-10 and checked against pcb/export/servo_driver.net.xml.
// PLAN.md section 11 says this file is to be generated from the netlist (as rc_usb's tools/fw_pins.py): not done yet.
#pragma once

namespace pins {
constexpr unsigned kGpioCount = 48;          // RP2350B

constexpr unsigned kVbusSense = 2;           // VBUS_SENSE: high while USB has power
constexpr unsigned kStatusLed = 3;           // STATUS_LED, green D4, high = on

constexpr unsigned kServoFirstLeft = 4;      // SERVO1..10 = GPIO4..13
constexpr unsigned kServoFirstRight = 30;    // SERVO11..20 = GPIO30..39
constexpr unsigned kServoEnLeft = 17;        // SERVO_EN_L, high turns U5 on (pulled down)
constexpr unsigned kServoEnRight = 28;       // SERVO_EN_R, high turns U6 on (pulled down)
constexpr unsigned kServoPgLeft = 27;        // SERVO_PG_L, U5 power-good (pulled up)
constexpr unsigned kServoPgRight = 29;       // SERVO_PG_R, U6 power-good (pulled up)

constexpr unsigned kVbatSense = 40;          // VBAT_SENSE, ADC0: 47k / 10k through Q1
constexpr unsigned kVbatAdcInput = 0;

constexpr unsigned kRcSerial = 1;            // SBUS: UART0 RX, J3 pin 3 through R16 (1k)

constexpr unsigned kEspTx = 42;              // ESP_TX: UART1 TX (UART_AUX function), J24 pin 3 through R50
constexpr unsigned kEspRx = 43;              // ESP_RX: UART1 RX (UART_AUX function), J24 pin 4 through R51

// BMI270 on SPI0
constexpr unsigned kImuMiso = 20;            // IMU_MISO, U4 SDO
constexpr unsigned kImuCs = 21;              // IMU_CS, U4 CSB
constexpr unsigned kImuSck = 22;             // IMU_SCK, U4 SCx
constexpr unsigned kImuMosi = 23;            // IMU_MOSI, U4 SDx
constexpr unsigned kImuInt1 = 24;            // IMU_INT1, U4 INT1
constexpr unsigned kImuInt2 = 25;            // IMU_INT2, U4 INT2
}  // namespace pins
