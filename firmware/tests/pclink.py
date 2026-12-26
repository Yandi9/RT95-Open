# SPDX-License-Identifier: GPL-3.0-or-later
"""The PC end of the programming cable, for the real CHIRP driver, in the emulated radio's time"""
class Clock:                                        # the driver's 0.5 s timeouts, on emulated time
    def __init__(s, h): s.h = h
    def time(s): return s.h.ticks * 0.005
    sleep = lambda s, t: s.h.run(ticks=int(t * 200) + 1)
class Port:
    def __init__(s, h): s.h = h; s.buf = bytearray(); s.seen = len(h.pc_out)    # a freshly opened port is empty
    def write(s, d): s.buf += d; s.h.pc_rx.extend(d)          # single wire: everything sent is echoed
    def flush(s): pass
    def pull(s): s.buf += s.h.pc_out[s.seen:]; s.seen = len(s.h.pc_out)
    def inWaiting(s):
        s.pull()
        if not s.buf:
            for _ in range(4): s.h.step()
            s.pull()
        return len(s.buf)
    def read(s, n=1): r = bytes(s.buf[:n]); del s.buf[:n]; return r
