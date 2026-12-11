// BMI270 accelerometer and gyroscope (U4) on SPI0, through Bosch's SensorAPI (lib/bmi270_api, vendored unchanged).
// STATUS.md "The BMI270" has the hardware notes. Bring-up version: data-ready on INT1 at 200 Hz, read by the main
// loop. PLAN.md section 5 (DMA, core 1, the control-loop tick) comes later.
//
// Axes are the sensor's, which are the board's (STATUS.md): seen from the front with USB-C at the top, X right,
// Y up, Z out of the front. Lying flat, front up, the accelerometer reads about +1 g on Z.
#pragma once

#include <cstdint>

#include "core/console.h"

namespace imu {

enum class State : uint8_t { Off, Absent, Loading, Running, Error };

struct Sample {
    uint64_t t_us;       // when it was read
    float ax, ay, az;    // g
    float gx, gy, gz;    // deg/s
};

constexpr float kOdrHz = 200.0f;

void init_bus();                 // SPI0 and the pins; no sensor access
int8_t start();                  // soft reset, chip ID, the 8 KB config, ranges, rates, INT1 data ready; Bosch code
void poll();                     // from the main loop: reads a sample after each data-ready (or every 50 ms)

State state();
const char* state_name(State s);
const char* error_name(int8_t e);
int8_t last_error();             // Bosch code of the last start() or read
uint32_t config_load_ms();
uint8_t internal_status();       // INTERNAL_STATUS (0x21) after start: 0x01 = the config was accepted

bool latest(Sample& s);          // false until a sample has been read
uint32_t samples();              // read since start()
uint32_t read_errors();
uint32_t polled_reads();         // samples read without a data-ready edge (a broken INT1 shows up here)
uint32_t int1_edges();
uint32_t int2_edges();
float rate_hz();                 // measured sample rate, over the last second

// Direct register access, for the commands. Each returns a Bosch code.
int8_t read_chip_id(uint8_t& id);   // works before start(): includes the dummy read that selects SPI
int8_t read_temp_c(float& c);
int8_t map_data_ready(bool int1, bool int2);   // which pins pulse on data ready (to test INT2)
int8_t accel_self_test();        // Bosch's self-test: about 0.5 s, keep the board still. Ends with start() again

// Which axis gravity points along, from a sample: "+Z", "-X", ... or "?" if no axis is clearly vertical.
const char* gravity_axis(const Sample& s);

}  // namespace imu
