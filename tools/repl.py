"""Run a line of Python on the dock and print the result.

    python tools/repl.py "import os; print(os.listdir('/apps'))"

This stops the dock's app loop; run tools/reset.py afterwards.
"""
import sys

from _common import interrupt, open_port, run

s = open_port()
interrupt(s)
out = run(s, sys.argv[1])
print(out.split("\r\n", 1)[-1].rsplit(">>> ", 1)[0], end="")
