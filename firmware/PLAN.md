# servo_driver firmware plan

Status: **phase 0, the plan is up for review (started 2026-12-04).** The owner's decisions go in section 14. Bring-up code for
the first board (USB console, BMI270, S.BUS / i-BUS input from rc_usb) was added on 2026-12-10, ahead of the phases below: see
[README.md](README.md).
The hardware is described in [../README.md](../README.md) and [../docs/STATUS.md](../docs/STATUS.md). This plan follows
rc_usb's firmware (`C:\Projects\AI_Design\rc_usb\firmware`, PLAN.md) wherever the two boards overlap: the platform, the
console protocol, the web page over Web Serial and the test approach.

The board drives up to 20 hobby servos for robots and animatronics. It has a BMI270 accelerometer and gyroscope, S.BUS,
an ESP32 header and USB. The firmware's main idea: **the robot's behaviour is a graph of control blocks.** Each block is a
C++ class in the firmware and a box in the web page. The page builds the graph and sends it to the board, which builds and runs it
live, saves it, and loads it again on boot (section 4).

## 1. Use cases

| # | Use case | Servos | What it needs most |
|---|---|---|---|
| U1 | **Animatronic figure** (head, eyes, jaw, hands): plays recorded motions, triggered by an input, a timer or at random (idle "life"). Runs alone at power-up, with no PC | 4..20 | Smooth motion (easing, speed limits), a keyframe editor, starting by itself, gentle start-up (no jump to position) |
| U2 | **RC-driven mechanism or puppet:** transmitter sticks and switches mixed onto servos (pan/tilt, mixing, live puppeteering, triggering U1's motions) | 2..20 | S.BUS, mixing, curves, failsafe on signal loss. Latency is one S.BUS frame |
| U3 | **Hexapod or quadruped:** body speed and turn rate from RC, the ESP32 or a PC. A gait generator, foot paths, leg inverse kinematics, and body levelling from the IMU | 12 or 18 (3 per leg) | Kinematics, gaits, a robot model set up without code, IMU levelling at a few Hz bandwidth |
| U4 | **Biped:** standing balance and walking, 5 or 6 joints per leg, plus arms or a head with the rest | 10..20 | **The lowest latency, IMU to servo:** fast attitude estimate and balance feedback at the ankles and hips. The hardest case and the one that sets the timing design (section 5) |
| U5 | **Stabiliser:** a servo gimbal or a balancing platform held level from the IMU | 2..3 | The same latency path as U4, in its simplest form. The first balancing demo |
| U6 | **Computer control:** Python, ROS or another program streams joint targets or body commands over USB and reads the IMU, battery and timing back | any | A documented protocol and a Python client. Up to about 500 updates a second |
| U7 | **Wireless:** an ESP32 on J24 joins Wi-Fi, serves the same web page, and passes the same protocol to the board. A phone becomes the remote | any | The protocol must not depend on USB |

What every use case shares:
- **Set up without writing code:** channel calibration, the robot's shape, mixing and motions are set in the web page and saved on the board.
- **Safe by default:** servos never jump at power-up, limits can't be exceeded by any setting or graph, low battery and signal loss
  have a defined response, and a bad configuration can't lock the board up (section 7).
- **Advanced users can add behaviour in C++** as a new block, without touching the engine, the page or the storage.

## 2. What the hardware gives the firmware

From `design.py` (the generator in section 11 reads the pins from the design, so none are typed by hand):

| Function | GPIO | Notes |
|---|---|---|
| SERVO1..10 (left column) | 4..13 | PWM slices 2..6, outputs A and B. 330 ohm series resistor at each header |
| SERVO11..20 (right column) | 30..39 | PWM slices 7..11 |
| SERVO_EN_L, SERVO_EN_R | 17, 28 | High turns that side's 5 V regulator on (pulled down when the MCU is off) |
| SERVO_PG_L, SERVO_PG_R | 27, 29 | Power-good. Reads high with no battery too: check the battery voltage as well |
| VBAT_SENSE | 40 (ADC0) | 47k / 10k through Q1: 1.47 V at 8.4 V. Not 5 V tolerant |
| VBUS_SENSE | 2 | USB attached |
| S.BUS | 1 (UART0 RX) | Inverted in the pad (`gpio_set_inover`), 100 000 baud 8E2 |
| ESP32 TX, RX | 42, 43 (UART1, F11) | No inversion. Turn on RX's pull-up so it does not float with no ESP32 |
| BMI270 | SPI0: 20 MISO, 21 CS, 22 SCK, 23 MOSI. INT1 24, INT2 25 | Mode 0 or 3, 10 MHz at most |
| STATUS_LED | 3 | High = on. Green |
| BOOT button | QSPI_SS | Readable while running, with care (rc_usb PLAN.md 6.4) |

Constraints that shape the firmware:
- **Two channels share each PWM slice** (CH1+2, CH3+4, ... CH19+20), so a pair shares a frame rate (50 Hz for analog servos,
  up to about 333 Hz for most digital ones). Each channel has its own pulse width. The compare registers are latched at the end
  of each frame, so a pulse never glitches when the width changes.
- **MCU:** RP2354B, two Cortex-M33 cores at 150 MHz with a single-precision FPU, 520 KB SRAM, 2 MB flash.
- **No user input on the board** apart from BOOT. Setup is from the PC (or the ESP32).
- **Power rules from STATUS.md "The 5 V regulators / Firmware",** built into the output stage (section 7): one regulator at a time and
  wait for power-good; start the servos a few at a time; signals low before a regulator goes off; never turn a regulator on without
  a battery; the low-battery cutoff starting points (6.6 V for 1 s, 6.0 V for 100 ms, back on only at 7.4 V).
- **BMI270 start-up (STATUS.md "The BMI270"):** dummy CHIP_ID read to switch it to SPI, the dummy byte before every read's data, load
  Bosch's 8 KB configuration file and check it.
- Spare GPIOs (0, 14, 15, 16, 18, 19, 26, 41, 44..47) have **no pads**, so they are useful only on a dev board.

## 3. Architecture

```
               core 0 (everything that may wait)                     core 1 (real time, runs from RAM, never waits)
  USB CDC ── console ── commands ──┐                          ┌── tick: BMI270 data-ready (INT1), or a timer
  ESP32 UART ── same protocol ─────┤                          │     1. read the IMU by DMA (about 15 us)
  graph JSON ── parse, check,      │  new graph (pointer)     │     2. drain the S.BUS UART FIFO, take host inputs
               build into spare ───┼─────────────────────────>│     3. run the graph's blocks in order
               arena               │  parameter changes (queue)│     4. output stage: limits, speed, arming
  littlefs (save / load) ──────────┤─────────────────────────>│     5. write the PWM compare registers
  host inputs (PC, ESP32) ─────────┤  latest values (seqlock)  │     6. timing stats, telemetry probes
  telemetry to the PC  <───────────┴── lossy ring buffer <─────┘
  LED, battery, power-good, watchdog feed (only if core 1 is ticking)
```

- **Core 1 does only the control loop.** It shares no lock with core 0: values pass through seqlocks, single-producer queues and
  one pointer swap. It never touches flash.
- **The whole firmware runs from RAM** (`pico_set_binary_type(copy_to_ram)`). Saving to flash stalls flash access, and in rc_usb
  that pauses the joystick for about 50 ms. Here nothing reads flash while it runs, so **a save never stops the control loop**,
  even while a robot is walking. The firmware is well under the 520 KB of SRAM.
- Core 0 runs TinyUSB, the console, graph building, storage, the ESP32 link, the LED and the battery monitor.

## 4. The block graph

### 4.1 The model

A **graph** is a list of blocks and the wires between them. A **block type** is a C++ class (PID, IK leg, servo output, ...).
A **block** is one instance of a type, with an id, parameter values and wired inputs. The web page and the firmware use the
same model. **The firmware is the source of truth for block types:** the `types` command describes every type it has (ports,
parameters, units, limits, help text) as JSON, and the page draws its palette and parameter forms from that. A new block in the
firmware appears in the page with no change to the page.

A graph as the page sends it and the board stores it:

```json
{
  "format": 1,
  "name": "gimbal",
  "tick_hz": 800,
  "blocks": [
    {"id": "imu",   "type": "imu"},
    {"id": "att",   "type": "attitude", "p": {"kp": 0.5}},
    {"id": "level", "type": "const",    "p": {"value": 0}},
    {"id": "pitch", "type": "pid",      "p": {"kp": 1.2, "kd": 0.02, "out_min": -0.8, "out_max": 0.8}},
    {"id": "tilt",  "type": "servo",    "p": {"channel": 1}}
  ],
  "wires": [
    ["imu.gyro", "att.gyro"], ["imu.accel", "att.accel"],
    ["level.out", "pitch.setpoint"], ["att.pitch", "pitch.measure"], ["imu.gyro[1]", "pitch.rate"],
    ["pitch.out", "tilt.angle"]
  ],
  "layout": {"imu": [40, 60], "att": [220, 60], "level": [220, 180], "pitch": [400, 120], "tilt": [580, 120]}
}
```

`layout` is the page's drawing positions: the board stores and returns it, and otherwise ignores it.

### 4.2 A block in C++

```cpp
// src/blocks/control/pid.cpp
class Pid final : public Block {
public:
    static constexpr Port kIn[] = {
        {"setpoint", 1}, {"measure", 1},
        {"rate", 1, Port::kOptional, "measured rate, for derivative without differentiating (gyro)"},
    };
    static constexpr Port kOut[] = {{"out", 1}};
    static constexpr Param kParams[] = {
        F("kp", &Pid::kp_, 1.0f, 0, 1000, Unit::kNone, "proportional gain"),
        F("ki", &Pid::ki_, 0.0f, 0, 1000, Unit::kPerS, "integral gain"),
        F("kd", &Pid::kd_, 0.0f, 0, 100, Unit::kS, "derivative gain"),
        F("d_hz", &Pid::d_hz_, 100.0f, 1, 1000, Unit::kHz, "derivative low-pass"),
        F("out_min", &Pid::out_min_, -1.0f), F("out_max", &Pid::out_max_, 1.0f),
    };

    void reset() override { integral_ = 0; d_filter_.reset(); }
    void configure(const Tick& t) override { d_filter_.set(d_hz_, t.dt); }   // after any parameter change
    void step(const Tick& t) override {
        const float e = in(0) - in(1);
        const float d = connected(2) ? -in(2) : d_filter_.derivative(-in(1));
        integral_ = clamp(integral_ + ki_ * e * t.dt, out_min_, out_max_);   // anti-windup
        out(0) = clamp(kp_ * e + integral_ + kd_ * d, out_min_, out_max_);
    }
    void take_state(const Pid& old) { integral_ = old.integral_; d_filter_ = old.d_filter_; }   // live rebuild (4.5)

private:
    float kp_, ki_, kd_, d_hz_, out_min_, out_max_;   // set from kParams by the engine
    float integral_ = 0;
    LowPass d_filter_;
};
BLOCK(Pid, "pid", "PID controller", Category::kControl);
```

- **One file per block type,** with no change anywhere else: `BLOCK(...)` adds the type to a table that the linker
  collects. The engine, `types`, the page and storage all work from that table.
- **Ports** carry floats of width 1, 3 (a vector) or 4 (a quaternion). A wire must join equal widths. `imu.gyro[1]` takes one
  element of a vector.
- **Parameters** are typed (float, int, bool, choice, servo channel, short float list), with a default, limits, a unit and help.
  The engine checks every value against its limits, so a block never sees one out of range. The page draws the matching control
  (slider, number, switch, list).
- **Units on wires are SI:** radians, metres, seconds, radians per second, volts. The page shows degrees and millimetres, and
  each parameter's unit tells it how to convert.
- `step()` must be bounded: no waiting, no allocation, no flash, no printing. The engine measures each block's time (section 10).
- C++20, no exceptions, no RTTI, **no heap.** Virtual functions are fine.

### 4.3 Building a graph on the board

When a graph arrives (from the page, from `import`, or from flash at boot), core 0:
1. **Parses** the JSON with a small parser that allocates nothing (jsmn-style tokens).
2. **Checks** it: known types, unique ids, parameter names and limits, each wire's two ends and widths, no input with two
   wires, servo channels used at most once, required inputs wired, and the arena size. **Every error names the block or wire**,
   so the page can mark it.
3. **Orders** the blocks so each runs after the blocks it reads from. A loop must pass through a `delay` block (one tick),
   which the sort treats as a source. A loop without one is an error that names the blocks in it.
4. **Builds** the blocks into the spare **arena** (two fixed buffers of about 64 KB in RAM, one running and one spare), using
   placement new. Each input becomes a pointer straight to the output it is wired to, so running the graph copies nothing.
   An unwired optional input points at a constant zero.
5. **Hands** the new graph to core 1, which swaps it in **between two ticks** (section 4.5).

If any step fails, the running graph keeps running and the console replies `@error` with the reason.

### 4.4 Live changes

| Change | How | What the robot does |
|---|---|---|
| A parameter value (a slider in the page) | `p pitch.kp 1.4`: queued to core 1 and applied at the start of the next tick, then `configure()` runs | Nothing else changes. This is how gains are tuned while it runs |
| Anything else (a block, a wire, a type) | The page sends the whole graph, and it is built in the spare arena (4.3) | It swaps at a tick boundary. **Blocks that keep their id and type keep their state** (`take_state`): integrators, filters, the gait phase and the motion player's position, so a walking robot does not stumble. The output stage's speed limits (section 7) smooth any jump |
| Save | `save` writes the running graph to flash on core 0 | Nothing: core 1 never stops (section 3) |
| Load | `load walk` builds a saved graph and swaps it in | As a rebuild. Profiles can also be switched by an input (an RC switch), with a `switch_profile` block |

Unsaved changes are marked in the page and are lost at power-off.

### 4.5 Rates

- **The tick** is the graph's base rate. With an `imu` block in the graph, the BMI270's data-ready signal starts each tick, so every
  tick has a new sample (800 Hz by default, 1600 Hz possible). Without one, a hardware timer sets it (`tick_hz`). If data-ready stops,
  the timer takes over and a fault is raised (section 7).
- **Slower blocks:** every block has a common parameter `every` (default 1). A gait generator might run at 100 Hz with `every: 8`.
  Its outputs hold between runs. Slow blocks are spread across ticks so they do not all land on the same one.
- Each tick gets the time since the last one (`Tick::dt`) and a counter. Blocks use `dt`, never an assumed rate.

### 4.6 Storage and boot

- **littlefs** in the last 512 KB of flash, configured with static buffers (no heap). It survives power loss in the middle of a write
  and spreads the wear. Files:
  `servos.json` (channel calibration, section 7), `robot.json` (the robot model, section 6), `graphs/<name>.json`,
  `motions/<name>.json` (keyframes, section 6.5), `boot.json` (which graph to load and whether to arm by itself).
  **The stored files are the same JSON as the page sends,** so export and import are a plain copy of a file.
- Firmware updates keep the files. A newer firmware reads older `format` numbers. An unknown block type stops that graph loading, with
  an error naming it, and the board starts disarmed.
- **Boot:** load the servo calibration, then the boot graph. If it does not load, or **if the watchdog reset the board twice in a row
  while that graph was running,** start in **safe mode**: no graph, servos off, the LED shows a fault and the page explains why.
  So a graph that crashes or hangs can't lock the board in a reset loop.
- Before anything is saved, the running graph is copied to `graphs/.last_good.json` (a graph that ran 10 s without a fault). `revert`
  loads it.

### 4.7 The first block library

| Category | Blocks |
|---|---|
| Sources | `const`, `sbus` (16 channels as -1..+1, plus failsafe and lost flags), `host` (named values that the PC or ESP32 sets, with a timeout), `imu` (gyro, accel, temperature), `battery`, `time`, `sine`, `step`, `noise` |
| Maths | `gain`, `sum`, `mul`, `clamp`, `deadband`, `curve` (piecewise, expo), `mix` (a matrix, for RC mixing), `switch`, `compare`, `expr` (a formula such as `0.5*a + sin(t)`, compiled once at build, bounded) |
| Filters, dynamics | `lowpass`, `highpass`, `notch`, `rate_limit`, `slew` (ease in and out), `delay`, `integrator`, `derivative` |
| Estimation | `attitude` (Mahony filter: quaternion, roll, pitch, yaw rate; gyro bias learnt at rest), `level_frame` (the IMU's mounting angle) |
| Control | `pid`, `state_feedback` (a gain matrix: LQR and the like), `feedforward` |
| Kinematics (section 6) | `leg_ik` (per leg type), `leg_fk`, `body_ik`, `gait`, `foot_path`, `biped_balance` |
| Animatronics (section 6.5) | `motion` (keyframe player), `trigger` (an input edge, a timer or random, to start motions), `idle` (random small moves), `sequence` |
| Outputs | `servo` (an angle to one channel, through that channel's calibration), `servos` (several), `led`, `probe` (sends any wire to the page's scope), `host_out` (a value the PC can read) |

Each block has unit tests (section 12). `expr` lets users add maths without a firmware build. The `servo` block hands its angle to
the output stage, which applies the limits.

### 4.8 What is not a block

The **output stage, arming, power sequencing, the battery cutoff and the watchdog** are fixed firmware outside the graph
(section 7). A graph can ask for an angle, but it can't exceed a channel's limits or speed, power up a regulator by itself, or
switch off a protection. Building a graph can't make the robot unsafe.

### 4.9 Grouping (later)

The page can group blocks into a **composite** ("left front leg": `foot_path` + `leg_ik` + three `servo`s), saved in the page's
library and placed again as one box. The page flattens composites before sending a graph, so the firmware needs nothing for it.

## 5. Low-latency balancing

### 5.1 Where the time goes (U4, U5)

From a tilt to the servo moving:

| Stage | Time | What the firmware can do |
|---|---|---|
| BMI270 internal filtering | Depends on its filter setting and output rate: to be read in Bosch's datasheet and measured | Choose the filter setting (a parameter of the `imu` block) |
| Data-ready to data in RAM | About 15 us (13 bytes by DMA at 10 MHz) | Start on data-ready, not on a timer |
| Graph | Target under 100 us, under 25 % of the tick in all cases | Measured per block (section 10) |
| Waiting for the next servo frame | **Up to one frame: 20 ms at 50 Hz, 3 ms at 333 Hz** | **Use the fastest frame rate the servos accept.** The pulse width is at most one tick old when the frame starts, because the compare register keeps the newest value |
| The pulse | 0.5..2.5 ms | None |
| The servo's own controller, motor and gears | Typically 5..20 ms or more, and its deadband | **None: the servo is the main limit.** Choose fast digital servos for U4 |

What follows:
1. **The servo frame rate matters more than anything else the firmware controls.** It is set per channel pair (section 2). The page
   warns before 333 Hz is set on a pair, because analog servos can overheat at that rate.
2. **Staggering the 10 slices' frames costs no latency,** because each pulse carries the newest value at its own start. Stagger
   them by a tenth of a frame each, so the servos' current pulses do not all fall together on the 5 V regulators.
3. **Feedback uses the gyro rate directly** for the derivative (the PID's `rate` input), not a differentiated angle, which would
   be noisy and slower.
4. **The tick is faster than the servo frame** (800 Hz against 50..333 Hz), so the estimator and filters run at the full IMU rate
   and the servo always gets the latest result.
5. **Core 1 is never stopped:** no flash access, no lock with core 0, no printing. Telemetry is copied into a lossy ring buffer.

### 5.2 Measuring it

- Every tick records data-ready to the end of the graph, and the time to the start of the next frame for each slice. `status`
  shows the minimum, median and maximum, and the page shows them while it runs. Overruns (a tick that ends after the next one
  should start) are counted and raise a fault if they continue.
- Dev builds toggle a spare GPIO at the start and end of each tick for an oscilloscope.
- A `step_test` command (dev builds, servos limp unless confirmed): a known tilt or setpoint step, recorded through the probes, so
  servo response can be measured and compared between servo models.

### 5.3 The IMU path

- **BMI270 driver:** start-up as in section 2, then 800 or 1600 Hz on both sensors, data-ready on INT1, the read by DMA on SPI0. INT2
  is left for later (motion detection, so an animatronic can wake when moved).
- **Calibration** (in the page): gyro bias held still for 2 s (also learnt continuously at rest), the accelerometer on its six
  faces (optional), and **the mounting angle**: "put the robot in its upright pose, press Set level", stored in `robot.json`.
- **Attitude:** a Mahony filter at the tick rate, which gives a quaternion, roll and pitch. The accelerometer correction is reduced
  automatically while the robot accelerates (as when walking).

## 6. Kinematics, gaits and motions

### 6.1 The robot model (`robot.json`)

Set up in the page's Robot view, with a 3D preview:
- **Body frame:** x forward, y left, z up, origin at the body's centre. The IMU's mounting angle in it.
- **Legs:** each has a type (6.2), its mounting point and angle on the body, its link lengths, and its joints. Each joint names its
  servo channel.
- **Joints to servos:** the angle that each joint's zero means, its direction and its limits. A servo's own calibration (pulse width
  per angle) is part of the servo setup in section 7, so a replaced servo needs only its own calibration redone.

### 6.2 Inverse kinematics

Closed-form solutions per leg type: fast, with a fixed time and no iteration.

| Leg type | Joints | For |
|---|---|---|
| `planar2` | hip pitch, knee | Simple walkers, arms |
| `insect3` | coxa yaw, femur pitch, tibia pitch | Hexapods, quadrupeds (U3) |
| `mammal3` | hip roll, hip pitch, knee | Quadrupeds |
| `biped5`, `biped6` | hip yaw (6 only), hip roll, hip pitch, knee, ankle pitch, ankle roll | Bipeds (U4) |

- A target out of reach is moved to the nearest reachable point, and the block's `reach` output flags it.
- `leg_fk` gives the foot's position from joint angles, for the preview and for tests (forward kinematics of the inverse
  must return the target).
- `body_ik`: the body's pose (x, y, z, roll, pitch, yaw) and the feet's positions on the ground give each leg's foot target in its own
  frame. Body levelling (U3) feeds the IMU's roll and pitch into it.
- A general solver for other leg shapes (damped least squares, a fixed number of iterations) can come later as another block.

### 6.3 Gaits (U3)

- `gait`: speed (vx, vy) and turn rate in, a phase out for each leg. Its parameters are the period, the duty factor (time on the
  ground) and each leg's phase offset. Presets: tripod, ripple and wave (six legs); trot, walk and creep (four legs). Changes in
  speed and gait blend over a step, so they never jump.
- `foot_path`: each leg's phase, the step's length and direction, and the step height give the foot's target: a straight line on the
  ground and a smooth (Bezier) curve through the air.
- At zero speed the gait comes to rest with all feet down, then stops stepping.

### 6.4 Bipeds (U4)

In stages, each a demo in its own right:
1. **Stand and balance:** the ankles and hips correct pitch and roll from the IMU (`biped_balance`: an ankle strategy for small pushes,
   with the hips added for larger ones).
2. **Shift weight:** move the centre of mass over one foot and lift the other, slowly (statically stable).
3. **Walk statically,** keeping the centre of mass over the standing foot.
4. **Walk dynamically** with a preview of the zero-moment point. This needs the most tuning and is the least certain with hobby
   servos and no foot sensors. It is a later stage, not a promise.

### 6.5 Motions for animatronics (U1)

- A **motion** is keyframes on any number of channels: a time, an angle and an easing curve for each. It is stored in
  `motions/<name>.json` and read into RAM when a graph that uses it is built (core 1 never reads flash).
- The `motion` block plays one: start, stop, loop, speed, and blending from wherever the servos are now. `trigger` starts motions from an RC switch,
  a host command, a timer or at random. `idle` adds small random moves so a figure looks alive.
- **Made in the page:** a timeline editor, or "record" (move each servo with its slider or a transmitter, and press Key to store a keyframe).
  Played back live on the board while editing.

## 7. Servo outputs and safety (fixed firmware, section 4.8)

### 7.1 Each channel (`servos.json`, the Servos view)

| Setting | Example | Note |
|---|---|---|
| `enabled`, `name` | true, "left knee" | A disabled channel never pulses |
| `frame_hz` | 50 | Per pair (CH1+2, ...). 50..333 Hz |
| `us_min`, `us_max` | 600, 2400 | Hard limits on the pulse. The page finds them by jogging the servo until it reaches its end stop |
| `us_per_rad`, `us_centre`, `reverse` | 636.6, 1500, false | Angle to pulse. The page can set these from two marked angles |
| `angle_min`, `angle_max` | -1.4, 1.4 | Hard limits on the angle |
| `max_speed` | 6 rad/s | Applied to every move, including a new graph's first output |
| `start_pose` | 0 | Where it goes, slowly, when armed |
| `on_fault` | hold, pose or limp | What it does in a fault (7.3) |

### 7.2 Arming and power

| State | Servo power | Pulses | Moves to |
|---|---|---|---|
| DISARMED (at boot) | Off | None | |
| ARMING | Left regulator on, wait for power-good, then the right | Start a few channels at a time, in pairs | `start_pose`, at a slow speed (configurable) |
| ARMED | On | The graph's output, through the limits | |
| FAULT | As `on_fault`; off for the battery cutoff | Signals low before power off | |

- **Arming** is by a command, the page, an RC switch (a `sbus` channel chosen in `boot.json`), or by itself at boot if `boot.json`
  says so (for an animatronic that must start alone). **Default: disarmed at boot.**
- The same sequence runs in reverse to disarm. Servos are never driven while their side is unpowered.
- Never armed with no battery: power-good alone is not enough (section 2).

### 7.3 Faults

| Fault | Detected by | Response |
|---|---|---|
| Low battery | The cutoff rules in section 2 | Disarm and stay off until the battery is changed or the board restarts |
| A regulator drops out | Power-good goes low while armed | That side's signals low, a fault |
| Input lost | Each source (S.BUS, host, ESP32) has its own timeout. The S.BUS failsafe flag counts | The graph sees the input's `lost` output. Each source's `on_lost` (hold, go to pose, disarm) applies if the graph does not handle it |
| IMU fails | No data-ready, a bad chip ID, or readings stuck | Timer ticks, the `imu` block's `valid` goes false, a fault |
| Graph overruns | Ticks that end late, repeatedly | A fault, then disarm if it continues |
| Hang or crash | Watchdog (fed by core 0 only while core 1 ticks) | Reset, then safe mode the second time (4.6) |

The LED shows the state, as on rc_usb: slow blink when disarmed, on when armed, fast blink on a fault, a pattern for safe mode.

## 8. Inputs and computer control

- **One protocol everywhere.** Text lines as on rc_usb: one command per line, replies end `@ok` or `@error <reason>`. The board
  sends telemetry and events as lines starting `@t` and `@e`, which may arrive between replies. USB and the ESP32 link run the
  same commands, so the page and the Python client work over either.
- **Streaming from a PC (U6):** `set host.vx 0.1 host.yaw 0.2` updates `host` block values (also as one compact line with several
  values). At 500 lines a second this is well within full-speed USB. Each value has a timeout, so a crashed PC script makes the robot
  stop. A binary frame for higher rates can be added later if it is needed.
- **Reading back:** `probe` blocks and `host_out` stream at a chosen rate. Dropped, never queued, if the PC is slow.
- **Python client:** `tools/servodrv.py`, the same pattern as rc_usb's `rcusb.py`: a library (connect, send graph, set, stream,
  read) and a command line (`web`, `save`, `export`, `import`, `test`). A ROS 2 node could be built on it later.
- **ESP32 (U7):** UART1 at 921 600 baud (to be checked on the cable), same protocol. The ESP32 firmware (a separate project, like
  the kiln's ESP32-C6 bridge) serves the web page over Wi-Fi and passes the lines through a WebSocket. The page talks to either
  link through one small class.

## 9. The web page

Like rc_usb: Chrome or Edge, Web Serial, opened from `servodrv.py web` (localhost) or an https host. Nothing to install. It is larger
than rc_usb's, so it is a few files (HTML, JavaScript modules, CSS) with no build step, and libraries copied into the folder (no
CDN, so it works offline and from the ESP32).

Views:

| View | What it does |
|---|---|
| **Board** | Connect, firmware version, battery, power-good, arming, faults, timing (5.2), firmware update (reboot to UF2) |
| **Servos** | 20 channel cards: a slider to jog each one, find the end stops, set the centre and direction, the frame rate per pair, the start pose. Works without a graph (the output stage alone) |
| **Robot** | Choose a template (hexapod, quadruped, biped, arm, gimbal), enter link lengths and assign channels; a 3D stick figure moves with the real joints, so a wrong direction is obvious. IMU calibration and "Set level" |
| **Graph** | The node editor: a palette from `types`, drag blocks, draw wires, a form for each block's parameters with live sliders. Errors from the board mark the block or wire. Click a wire to put it on the scope |
| **Motions** | The keyframe timeline: record poses, edit curves, play on the robot |
| **Tune** | A scope (several traces from `probe`s), step tests, PID gains with live sliders |
| **Files** | Graphs and motions on the board: load, save, rename, delete, choose the boot graph, export and import as files |

**Templates make the graph optional for common robots.** "New hexapod" asks for the leg lengths and channels and creates a working
graph (sources, gait, foot paths, IK, servos). The user can then open the Graph view and change it. Templates are JSON files kept with
the page.

The node editor and 3D view: Drawflow (a small, dependency-free node editor, MIT) and a small canvas stick-figure renderer of our own
are proposed rather than larger frameworks. See D9.

**Later option:** the graph engine and blocks are plain C++ with no SDK calls (they already build on the PC for the unit tests), so they
can also be compiled to WebAssembly and run in the page. A graph could then be tried on the 3D figure before it ever moves a servo.

## 10. Telemetry and debugging

- `probe` blocks and a temporary probe on any wire (`probe add pitch.out 100`) stream to the page at the rate asked for.
- `perf`: each block's time per step (from the cycle counter), the tick's total and the worst case since the last call.
- `graph`: the running graph as JSON, with each block's current outputs. `graph dot` gives a text drawing for debugging without the page.
- Fault and event history in RAM (the last 32), with the time, so a fault seen in the field can be read later.

## 11. Platform and layout

- **Pico SDK 2.3.1, C++20, CMake + Ninja, ARM GCC 15.2,** as rc_usb. `-Wall -Wextra -Werror -Wdouble-promotion` (the FPU is single
  precision: doubles are slow), no exceptions, no RTTI, no heap.
- **copy_to_ram** binary. Core 0 runs USB and the rest; core 1 runs the control loop (section 3).
- **Start from rc_usb's phase 1 skeleton** (console, USB CDC and picotool reset, the build script, the unit test runner, the board
  header pattern) by copying it. Code that both boards end up sharing can move into a common folder later.
- Pins are generated from the servo_driver netlist into `src/board/servo_driver/pins.h`, with a check that fails if they differ (as
  rc_usb's `fw_pins.py`).
- littlefs (BSD licence) as a git submodule or a copied folder (D4).

```
firmware/
  PLAN.md  README.md  CMakeLists.txt  pico_sdk_import.cmake
  boards/servo_driver.h
  src/
    main.cpp                 core 0 loop; starts core 1
    board/                   pins (generated), dev-board pins, LED
    hw/                      pwm_out, bmi270, sbus_uart, esp_uart, adc, flash/littlefs glue          (SDK)
    rt/                      core 1 loop, tick source, timing stats, the core 0 / core 1 queues        (SDK)
    graph/                   block, ports, params, registry, json parser, builder, engine, arena       (no SDK)
    blocks/                  sources/ math/ filters/ estimation/ control/ kinematics/ motion/ outputs/  (no SDK)
    safety/                  output stage, arming, power sequence, battery cutoff, faults             (no SDK, apart from a thin hw layer)
    store/                   files, boot, safe mode, last good graph
    console/ usb/            from rc_usb; commands.cpp
  test/                      unit tests: run on the board now, on the PC as well (no SDK in graph/ blocks/ safety/)
  tools/
    build.ps1  fw_pins.py  servodrv.py
    web/                     index.html, js/, css/, vendor/ (Drawflow), templates/
```

## 12. Testing

- **Unit tests** (plain C++, on the board and on the PC): every block (golden inputs and outputs; the PID's anti-windup; filters'
  step responses; IK then FK returns the target for every leg type across its reach; gait phase continuity when the speed changes);
  the graph builder (each error case, loops, widths, arena full); live rebuild keeps state; parameter limits; the JSON parser with bad
  input; storage (power cut during a save, an old format, an unknown block).
- **Output stage tests:** limits and speed can't be exceeded by any graph; arming order; a fault drops the signals before power;
  low-battery cutoff timing (with a simulated battery).
- **On the dev board:** a PIO program on spare pins measures the servo pulses the board itself makes (loopback jumpers, as on rc_usb),
  so `servodrv.py test` checks widths, frame rates, stagger and the arming sequence without an oscilloscope.
- **Timing:** tick time and latency from `status` stay within target with the page's scope running and a save in progress.
- **On real robots:** a gimbal (U5) first, then a hexapod or quadruped (U3), then a biped (U4).

## 13. Development phases

| Phase | Content | Done when |
|---|---|---|
| 0 | This plan reviewed; decisions in section 14 | The owner agrees |
| 1 | Skeleton from rc_usb: build for servo_driver and the dev board, generated pins, LED, USB (CDC, picotool reset), console, `version`, `status` (battery, VBUS, power-good) | Builds; the console works on the dev board |
| 2 | Output stage: PWM on all 20 channels, staggered frames, per-pair frame rate, `servos.json`, arming and power sequencing, battery cutoff, `servo` jog commands, littlefs, watchdog | Loopback measures the pulses; servos move from commands; settings survive a restart |
| 3 | Graph engine: block, registry, `types`, JSON parser, builder, core 1 loop, live rebuild and parameters, save, load, boot, safe mode. First blocks: sources, maths, `servo`, `sbus`, `host` | An RC mixer graph built from the console runs, survives a restart, and a crashing test graph ends in safe mode |
| 4 | Web page v1: Board, Servos, Graph and Files views; scope and probes; `servodrv.py` | The owner sets up the servos and builds the RC mixer in the page |
| 5 | IMU: BMI270 driver, DMA, data-ready ticks, calibration, `attitude`, `pid`, timing measurement (5.2) | **The gimbal (U5) holds level;** latency measured and recorded |
| 6 | Kinematics: robot model, IK and FK blocks, `body_ik`, `gait`, `foot_path`; Robot view with 3D figure; hexapod/quadruped template | A multi-legged robot walks from RC and from the page, with body levelling |
| 7 | Animatronics: `motion`, `trigger`, `idle`; Motions view; auto-arm at boot | A figure plays motions from a switch and idles by itself after power-up |
| 8 | Biped stages 1..3 (6.4) | Stands and recovers from a push; walks statically |
| 9 | ESP32 Wi-Fi: the ESP32 firmware and the page over WebSocket | The page works from a phone |
| 10 | Bring-up on servo_driver boards (as soon as they exist, in parallel) | Phases 1..5 checks pass on the real board |

Phases 1..5 can run on a dev board before servo_driver boards exist (D8).

## 14. Decisions for the owner

| # | Question | Proposal |
|---|---|---|
| D1 | Platform | Pico SDK 2.3.1 in C++, as rc_usb (not Arduino or MicroPython, which can't give core 1 a guaranteed loop) |
| D2 | Behaviour as a graph of blocks (section 4), with the firmware as the source of truth for block types, the whole graph sent on structural changes, and parameters changed one at a time | As proposed |
| D3 | Units on wires | SI (radians, metres); the page shows degrees and millimetres |
| D4 | Storage | littlefs in the last 512 KB of flash, files as JSON |
| D5 | Boot | Disarmed by default; a per-graph "arm at boot" for animatronics |
| D6 | Tick rate | 800 Hz from the BMI270's data-ready, 1600 Hz as an option |
| D7 | Servo frame rate | 50 Hz by default, per pair up to 333 Hz, with a warning |
| D8 | Dev hardware until boards arrive | **A Raspberry Pi Pico 2 (RP2350A, same cores and FPU) with a BMI270 breakout on SPI and a few servos.** The RP2040-Zero lacks the FPU and is not enough for the kinematics work. What does the owner have? |
| D9 | Page libraries | Drawflow for the node editor and our own canvas stick figure, both copied in (works offline and from the ESP32); three.js only if the stick figure is not enough |
| D10 | Who adds blocks | C++ blocks in the firmware, plus the `expr` formula block for maths without a rebuild. No scripting language on the board |
| D11 | Serial bus servos (Feetech STS/SCS, Dynamixel) with position feedback, through PIO half-duplex on a servo header's signal pin | Not in the first version. Worth deciding before phase 6 if a biped is the target, because feedback would help balance. They also need more than 5 V (a side on BAT) |
| D12 | The ESP32 | Which module (S3 or C6) and when (phase 9 proposed) |
| D13 | Sharing code with rc_usb | Copy rc_usb's skeleton now; move shared code to a common folder later if both keep growing |
| D14 | The first robot to aim at after the gimbal | Hexapod/quadruped (U3) proposed before the biped (U4), because it is statically stable and tests the kinematics without the balance problem |
