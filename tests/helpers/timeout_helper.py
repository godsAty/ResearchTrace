"""Helper script for timeout tests.

Writes output immediately, then sleeps.
Timeout should fire during the sleep.
"""
import sys
import time

sys.stdout.write("OUTPUT_BEFORE_TIMEOUT\n")
sys.stdout.flush()
time.sleep(60)
