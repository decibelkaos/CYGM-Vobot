"""Hard-reset the dock over USB and show the app manager's boot messages.

A soft reboot (Ctrl-D) leaves the display uninitialised on firmware 1.2.5,
so always restart with this after using the REPL.
"""
import sys
import time

from _common import open_port

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30
s = open_port()
s.dtr = False
s.rts = True
time.sleep(0.2)
s.rts = False
s.close()
time.sleep(1.5)
s = open_port(retries=20)
end, buf = time.time() + secs, b""
while time.time() < end:
    buf += s.read(4096)
text = buf.decode(errors="replace")
for line in text.splitlines():
    if "APP_MGR" in line or "ui loaded" in line:
        print(line.strip())
if "Traceback" in text:
    print(text[text.index("Traceback"):][:1500])
