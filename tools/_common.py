import os
import time

import serial

PORT = os.environ.get("VOBOT_PORT", "/dev/ttyACM0")


def open_port(retries=1):
    for i in range(retries):
        try:
            return serial.Serial(PORT, 115200, timeout=0.2, write_timeout=3)
        except serial.SerialException:
            if i == retries - 1:
                raise
            time.sleep(0.5)


def read_until(s, marker, secs):
    end, out = time.time() + secs, b""
    while time.time() < end:
        n = s.in_waiting
        if n:
            out += s.read(n)
            if out.endswith(marker):
                return out
        else:
            time.sleep(0.01)
    return out


def interrupt(s):
    # Ctrl-C stops the dock's app loop and drops to the REPL.
    for _ in range(4):
        s.write(b"\x03")
        time.sleep(0.2)
    s.reset_input_buffer()
    s.write(b"\r")
    if not read_until(s, b">>> ", 3).endswith(b">>> "):
        raise SystemExit("no REPL prompt on " + PORT + " (is Developer Mode on?)")


def run(s, line, secs=10):
    s.write(line.encode() + b"\r")
    out = read_until(s, b"\r\n>>> ", secs).decode(errors="replace")
    if "Traceback" in out:
        raise RuntimeError(line[:80] + "\n" + out)
    return out
