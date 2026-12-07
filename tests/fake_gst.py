"""A stand-in for gst-launch-1.0, for test_wayland_pointer.py (0.37.0).

Reads the pipeline's width, height, fd and path from its arguments, checks
the PipeWire descriptor really was handed down, writes its arguments to
$FAKE_GST_LOG, then writes BGRx frames of that size to stdout until it is
stopped: grey, with a white square (the "pointer") at the top left.
"""

import json
import os
import sys
import time

args = sys.argv[1:]
caps = next(a for a in args if a.startswith("video/x-raw"))
fields = dict(part.split("=", 1) for part in caps.split(",")[1:])
width, height = int(fields["width"]), int(fields["height"])
fd = int(next(a for a in args if a.startswith("fd=") and a != "fd=1")[3:])
os.fstat(fd)        # raises (and the test sees no frames) if it was not passed down
with open(os.environ["FAKE_GST_LOG"], "w", encoding="utf-8") as handle:
    json.dump(args, handle)

row_grey = b"\x40\x40\x40\x00" * width
frame = bytearray(row_grey * height)
for y in range(min(16, height)):
    start = y * width * 4
    frame[start:start + 16 * 4] = b"\xff\xff\xff\x00" * 16
out = sys.stdout.buffer
try:
    while True:
        out.write(frame)
        out.flush()
        time.sleep(1 / 30)
except (BrokenPipeError, OSError):
    pass
