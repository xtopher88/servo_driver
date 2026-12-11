"""Talk to the servo_driver console over USB (needs pyserial).

    python tools/servodrv.py status                 one command; prints its reply; exit code 1 on @error
    python tools/servodrv.py "imu test" rxtest      several, in order
    python tools/servodrv.py --port COM6 status

Each command's reply ends with "@ok" or "@error <reason>" (src/core/console.h).
"""
import argparse
import sys
import time

import serial
from serial.tools import list_ports

RPI_VID = 0x2E8A


def find_port():
    ports = [p for p in list_ports.comports() if p.vid == RPI_VID]
    if not ports:
        sys.exit("no Raspberry Pi USB serial port found: is the board plugged in and running this firmware?")
    if len(ports) > 1:
        sys.exit("several Raspberry Pi ports: " + ", ".join(p.device for p in ports) + "; use --port")
    return ports[0].device


def run(ser, command, timeout):
    ser.write((command + "\n").encode())
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = ser.readline().decode(errors="replace").rstrip("\r\n")
        if not line:
            continue
        print(line)
        if line == "@ok":
            return True
        if line.startswith("@error"):
            return False
    print(f"@timeout no reply to {command!r} in {timeout} s")
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commands", nargs="+")
    ap.add_argument("--port")
    ap.add_argument("--timeout", type=float, default=90.0, help="seconds to wait for each reply")
    a = ap.parse_args()
    with serial.Serial(a.port or find_port(), 115200, timeout=0.2) as ser:
        ser.dtr = True
        time.sleep(0.1)
        ser.reset_input_buffer()
        ok = True
        for c in a.commands:
            print(f"> {c}")
            ok = run(ser, c, a.timeout) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
