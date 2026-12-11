# servo_driver firmware. See PLAN.md (the full plan) and README.md (what exists now: board bring-up).
#
#   tools\build.ps1                                     (Windows; uses the Pico SDK tools in %USERPROFILE%\.pico-sdk)
#   cmake -S . -B build -G Ninja && cmake --build build
cmake_minimum_required(VERSION 3.13)

set(PICO_BOARD servo_driver)
list(APPEND PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
set(PICO_PLATFORM rp2350-arm-s)

# The SDK, toolchain and picotool the VS Code Raspberry Pi Pico extension installed (as rc_usb).
if(WIN32)
    set(USERHOME $ENV{USERPROFILE})
else()
    set(USERHOME $ENV{HOME})
endif()
set(sdkVersion 2.3.1)
set(toolchainVersion 15_2_Rel1)
set(picotoolVersion 2.3.1)
set(picoVscode ${USERHOME}/.pico-sdk/cmake/pico-vscode.cmake)
if(EXISTS ${picoVscode} AND NOT DEFINED ENV{PICO_SDK_PATH})
    include(${picoVscode})
endif()

include(pico_sdk_import.cmake)
project(servo_driver C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 20)
pico_sdk_init()

set(SD_FW_VERSION 0.0.1)
execute_process(COMMAND git describe --always --dirty --abbrev=8
                WORKING_DIRECTORY ${CMAKE_CURRENT_LIST_DIR}
                OUTPUT_VARIABLE SD_GIT OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
if(NOT SD_GIT)
    set(SD_GIT unknown)
endif()

# Bosch's BMI270 SensorAPI (lib/bmi270_api, vendored unchanged; see VENDOR.txt). Its own warnings are not ours.
add_library(bmi270_api STATIC lib/bmi270_api/bmi2.c lib/bmi270_api/bmi270.c)
target_include_directories(bmi270_api PUBLIC lib/bmi270_api)
target_compile_options(bmi270_api PRIVATE -w)
target_link_libraries(bmi270_api PRIVATE pico_stdlib)

add_executable(servo_driver
    # Copied unchanged from rc_usb
    src/core/console.cpp
    src/input/ibus.cpp
    src/input/pulse.cpp
    src/input/receiver.cpp
    src/input/sbus.cpp
    src/board/serial_in.cpp      # the S-BUS / i-bus UART (pins.h gives the pin)
    # New for this board
    src/main.cpp
    src/commands.cpp
    src/board/board.cpp
    src/hw/imu.cpp
    src/hw/rc_gen.cpp
    src/hw/usb_console.cpp
    # Unit tests, run on the board with the `test` command (copied from rc_usb)
    test/test.cpp
    test/test_console.cpp
    test/test_ibus.cpp
    test/test_ppm.cpp
    test/test_pwm.cpp
    test/test_receiver.cpp
    test/test_sbus.cpp
)
target_include_directories(servo_driver PRIVATE
    ${CMAKE_CURRENT_LIST_DIR}/src
    ${CMAKE_CURRENT_LIST_DIR}/src/board/servo_driver   # pins.h
    ${CMAKE_CURRENT_LIST_DIR}/test)
target_compile_definitions(servo_driver PRIVATE
    SD_FW_VERSION="${SD_FW_VERSION}"
    SD_GIT="${SD_GIT}"
    RC_WITH_TESTS=1
    # The console is the SDK's USB CDC stdio. Never wait for a terminal at start-up.
    PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS=0
    PICO_STDIO_DEFAULT_CRLF=0)
target_compile_options(servo_driver PRIVATE
    $<$<COMPILE_LANGUAGE:CXX>:-Wall -Wextra -Werror -Wdouble-promotion -fno-exceptions -fno-rtti>)
target_link_libraries(servo_driver PRIVATE
    pico_stdlib
    pico_unique_id
    hardware_adc
    hardware_spi
    hardware_uart
    hardware_watchdog
    bmi270_api)
pico_enable_stdio_usb(servo_driver 1)    # CDC console, and picotool / 1200-baud reset into BOOTSEL
pico_enable_stdio_uart(servo_driver 0)
pico_set_binary_type(servo_driver copy_to_ram)   # PLAN.md section 3
pico_add_extra_outputs(servo_driver)     # .uf2 for drag-and-drop
