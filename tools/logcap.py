"""Save the dock's serial log to a file, read-only.

    python tools/logcap.py 300 dock.log
"""
import sys
import time

from _common import open_port

secs, path = float(sys.argv[1]), sys.argv[2]
s = open_port()
end = time.time() + secs
with open(path, "wb") as f:
    while time.time() < end:
        b = s.read(4096)
        if b:
            f.write(b)
            f.flush()
