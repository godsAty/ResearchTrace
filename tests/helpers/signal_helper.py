"""Helper script for signal handling tests.

Installs signal handlers, writes READY, then waits.
The outer test sends a signal after reading READY.
"""
import json
import os
import signal
import sys
import time

received_signal = None


def handler(signum, frame):
    global received_signal
    received_signal = signum
    sys.exit(0)


signal.signal(signal.SIGINT, handler)
signal.signal(signal.SIGTERM, handler)

# Write READY using os.write to bypass buffering
os.write(1, b"READY\n")

# Wait for signal
try:
    time.sleep(60)
except SystemExit:
    pass

# Report what happened
result = {"signal": received_signal, "pid": os.getpid()}
os.write(1, (json.dumps(result) + "\n").encode())
