# SPDX-License-Identifier: GPL-3.0-or-later
"""The real CHIRP driver against the emulated radio, through its mic-jack serial line. Usage: test_link.py CHIRP_DIR IMAGE.CDD RADIO.img UPLOAD.img"""
import sys, pathlib, time; sys.path.insert(0, sys.argv[1]); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from emu import *
from pclink import Clock, Port
from chirp import directory
directory.import_drivers(limit='anytone778uv')
from chirp.drivers import anytone778uv as drv
image = open(sys.argv[2], 'rb').read(); a, b = (open(p, 'rb').read()[:0x32A0] for p in sys.argv[3:5])
h = Head(image, a, tick=60000); h.watch_text(); h.boot(); h.run(ticks=300); drv.time = Clock(h); port = Port(h)
seen = {}; plain = h.step
def step():                                         # what the PC screen says while the data goes over
    plain()
    if h.r8(0x20000114) == 6: seen.setdefault(h.text(49), set()).add(h.text(16))
h.step = step
cls = drv.RetevisRT95vox.detect_from_serial(port); print('CHIRP identifies the radio as:', cls.VENDOR, cls.MODEL); assert cls.MODEL == 'RT95 VOX'
r = cls(port); r.status_fn = lambda s: None; r.sync_in(); got = bytes(r.get_mmap()[0:0x32A0]); diff = [i for i in range(0x32A0) if got[i] != h.main.ee[i]]
print('download:', len(got), 'bytes, differences from the memory chip:', len(diff)); assert not diff
h.run(ticks=900); assert h.r8(0x20000114) == 8, 'the radio restarts after a download'
port = Port(h)
u = cls(None); u.load_mmap(sys.argv[4]); u.pipe = port; u.status_fn = lambda s: None; u.sync_out(); up = bytes(u.get_mmap()[0:0x32A0])
bad = [i for i in range(0x32A0) if up[i] != h.main.ee[i] and not 0x3260 <= i < 0x3270 and i != 0x321B]; print('upload: differences afterwards:', len(bad)); assert not bad, [hex(x) for x in bad][:10]
h.run(ticks=1500); assert h.r8(0x20000114) == 8, 'the radio restarts after an upload'
h.run(ticks=500); print('after the upload the radio shows zones:', bytes(h.u.mem_read(0x20004600, 5)) == b'ZONE\0'); assert bytes(h.u.mem_read(0x20004600, 4)) == b'ZONE'; assert h.text(3).startswith('"'), 'no computer symbol after a transfer: ' + h.text(3)
h.run(ticks=3400); h.event(0x33, 0, 60); assert h.text(3) and '"' not in h.text(3), 'the symbol stays'; print('computer symbol: shown after the transfer, gone 15 s later')

for what in ('PC IS READING', 'PC IS WRITING'): n = sorted(int(x[:-1]) for x in seen.get(what, ()) if x[1:] and x[:-1].isdigit() and x[-1] == '%'); print('%s: %d different percentages, up to %d' % (what, len(n), n[-1] if n else -1)); assert len(n) > 60 and n[-1] == 100
print('LINK: all checks passed')
