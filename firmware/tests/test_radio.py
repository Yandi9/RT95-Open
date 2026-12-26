# SPDX-License-Identifier: MIT
"""Runs the real stock and patched front-panel firmware in the emulator. Usage: test_radio.py STOCK_DIR BUILD_DIR RAW.img CONFIGURED.img [SHOTS]"""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools')); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from emu import *
import build
stock = build.load_stock(sys.argv[1])['.CDD']; new = (pathlib.Path(sys.argv[2]) / 'obj' / 'patched.CDD').read_bytes()
raw, cfg = (open(p, 'rb').read()[:0x32A0] for p in sys.argv[3:5])
shots = pathlib.Path(sys.argv[5]) if len(sys.argv) > 5 else None
if shots: shots.mkdir(parents=True, exist_ok=True)
A, V, M_ON, SQ, SCN, DIR, FUNC_L, UP, DN, PTT, REL = 1, 2, 0x0D, 3, 8, 0x0E, 0x32, 0x33, 0x34, 0x39, 0x3A
side = lambda h: h.r8(0x2000148B) & 1
ch = lambda h: h.r8(0x200000A8 + 2 * side(h)) + 1
tx = lambda h: h.r8(0x20000078) & 1               # the panel's transmit flag; the RF board keys up from it
label = lambda h: h.r8(0x200000EC)
fails = 0
ZN = 0x20004618                                    # the zone name shown in the pop-up
def ok(c, what, *info):
    global fails; fails += not c; print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()))
def shot(h, n):
    if shots: h.png(shots / (n + '.png'))
def bit(m, i): return m[(i - 1) >> 3] >> ((i - 1) & 7) & 1
def zone(n): a = 0x30F0 + 8 + (n - 1) * 33; return cfg[a:a + 8].decode().rstrip(), cfg[a + 8:a + 33]
def start(im, img, settle=420, **k): h = Head(im, img, **k); h.boot(); h.run(ticks=settle); return h
def goto(h, n):                                    # type the channel number on the mic keypad
    h.run(until=lambda: h.r8(0x20000114) == 8, limit=200000)
    for d in '%03d' % n: h.event(0x3D + int(d), 0, 25)
    h.run(ticks=120); assert ch(h) == n and bytes(h.u.mem_read(h.r32(0x200000B4), 4)) == h.main.ee[(n - 1) * 32:(n - 1) * 32 + 4], 'channel change %d %d' % (ch(h), n)
def carrier(h, on): h.main.status[2] = 0x12 if on else 0; h.main.frame(0x9D, h.main.status); h.run(ticks=8)

def crc(d, c=0x5A):
    for x in d:
        c ^= x
        for _ in range(8): c = (c << 1) & 255 ^ (7 if c & 128 else 0)
    return c
def blob(img, **k):                                # change bytes of our settings block
    d = bytearray(img)
    if d[0x3220] != 0x59: d[0x3220:0x3240] = b'Y\x01' + bytes(30)
    for i, v in k.items(): d[0x3220 + int(i[1:])] = v
    d[0x323F] = crc(d[0x3220:0x323F]); return bytes(d)
print('--- 1. Radio not set up: the new screen, but every key and setting works as stock')
a, b = start(stock, raw), start(new, raw); shot(b, '01-unconfigured')
state = lambda: ch(a) == ch(b) and bytes(a.u.mem_read(0x20001480, 32)) == bytes(b.u.mem_read(0x20001480, 32)) and a.r8(0x20000114) == b.r8(0x20000114)
seq = [(UP, 0)] * 3 + [(DN, 0)] * 2 + [(A, 0), (UP, 0), (V, 0), (UP, 0), (V, 0), (SQ, 0), (UP, 0), (DN, 0), (5, 0), (6, 0), (0x0B, 0), (0x0C, 0), (DIR, 0), (DIR, 0), (4, 0), (0x11, 0), (0x11, 0),
       (0x32, 0), (0x32, 0), (0x31, 1), (0x31, 1), (0x32, 1), (UP, 0), (0x31, 0), (UP, 0), (0x26, 0), (0x26, 0), (0x30, 1), (0x3E, 0), (0x42, 0), (0x3D, 0)]
bad = []
for i, (k, l) in enumerate(seq):
    a.event(k, l, 150); b.event(k, l, 150)
    if not state(): bad.append((i, hex(k), l))
ok(not bad, '%d key presses and menus: same channel, settings and screen number as stock' % len(seq), bad[:5])
strip = lambda h: [(c, d) for c, d in h.main.log if c != 0xA6 and not (c == 0x8C and d[0] == 0x9D)]
ok(a.main.eewrites == b.main.eewrites, 'same writes to the memory chip (%d)' % len(a.main.eewrites))
def told(h):                                        # apart from the flag that keeps the speaker off during the scene, and the two messages that set and clear it
    out = []
    for c, d in strip(h):
        if c == 0x8C: continue
        if c == 0x9D:
            d = d[:2] + bytes([d[2] & 0xFD]) + d[3:]; last = next((q for p, q in reversed(out) if p == 0x9D), bytes(8))
            if not d[0] and not d[1] and d[2:] == last[2:]: continue      # asks for nothing and says nothing new
        out.append((c, d))
    return out
x, y = told(a), told(b); n = next(i for i, (c, d) in enumerate(y) if c == 0xA2 and d[0] == 3); y = y[:n - 1] + y[n:] if y[n - 1][0] == 0x9D else y     # the first of the two comes right before sound 3
ok(x == y, 'same commands to the RF board, but for the speaker flag during the scene', next(((i, p, q) for i, (p, q) in enumerate(zip(x, y)) if p != q), (len(x), len(y))))
print('      memory reads added at start-up:', sum(c == 0xA6 for c, d in b.main.log))

print('--- 2. Set up: names, zones')
h = start(new, cfg); w0 = len(h.main.eewrites)
NAME60 = bytes(cfg[0x1C90 + 59 * 15:][:14]).decode().rstrip(); FREQ60 = cfg[59 * 32:59 * 32 + 3].hex(); FREQ60 = FREQ60[:3] + '.' + FREQ60[3:]      # channel 60 in the image that is used
ok(bytes(h.u.mem_read(0x20004600, 5)) == b'ZONE\0', 'data loaded from the memory chip'); h.watch_text(); goto(h, 24); goto(h, 60); h.run(ticks=200); shot(h, '02-longname')
ok(h.text(29) == NAME60 and h.text(62, 25, 134) == FREQ60, 'long name and frequency on screen for channel 60', h.text(29), h.text(62, 25, 134))
goto(h, 24); h.run(ticks=200); ok(h.text(29) == cfg[23 * 32 + 24:23 * 32 + 30].decode().rstrip(), 'a channel without a long name shows its stock name', h.text(29))
goto(h, 60); h.run(ticks=200); h.event(A, 0, 300); h.run(ticks=1200); ok(h.text(89, 0, 119) == NAME60, 'the other side shows its long name too', h.text(89, 0, 119)); h.event(A, 0, 300); h.run(ticks=1200)
h.event(DIR, 0, 80); shot(h, '03-zone-all'); ok(ch(h) == 60 and label(h) == 14, 'first press only shows the zone')
seen = []
for n in range(1, 8):
    h.event(DIR, 0, 200); z = bytes(h.u.mem_read(ZN, 9)).split(b'\0')[0].decode(); seen.append((z, ch(h)))
    if n == 3: shot(h, '04-zone-gmrs-rpt')
print('      ', seen)
want = [zone(i)[0] for i in range(1, 7)] + ['ALL']
ok(all(w == x[0] for x, w in zip(seen, want)) and len(seen) == len(want), 'zones come in order, empty ones skipped, then ALL')
ok(all(bit(zone(i + 1)[1], c) for i, (z, c) in enumerate(seen[:6])), 'each zone lands on one of its own channels')
h.event(DN, 0, 200); ok(bytes(h.u.mem_read(ZN, 4)) == b'SATS', 'the knob turns zones backwards in the pop-up')
h.run(ticks=2100); shot(h, '05-in-sats'); got = [ch(h)]
for _ in range(12): h.event(UP, 0, 60); got.append(ch(h))
ok(all(bit(zone(6)[1], c) for c in got) and len(set(got)) == 10, 'the knob stays inside the zone and wraps', got)
got = []
for _ in range(12): h.event(DN, 0, 60); got.append(ch(h))
ok(all(bit(zone(6)[1], c) for c in got), 'and backwards')
sd = side(h); h.event(A, 0, 200); other = ch(h); ok(side(h) != sd, 'A/B still swaps sides'); h.event(A, 0, 200); ok(bit(zone(6)[1], ch(h)), 'the first side kept its zone')
ok(len(h.main.eewrites) == w0 or all(x[0] in (0x3200,) for x in h.main.eewrites[w0:]), 'zones and names write nothing of their own', h.main.eewrites[w0:][:3])

print('--- 3. Scan')
h.event(SCN, 0, 60); ok(h.r8(0x200002C8) == 1, 'scan starts'); got = set()
for _ in range(60): h.run(ticks=30); got.add(ch(h))
ok(len(got) >= 6 and all(bit(zone(6)[1], c) for c in got), 'scan covers only this zone', sorted(got)); carrier(h, True); h.run(ticks=60); stop = ch(h); h.run(ticks=60)
ok(ch(h) == stop, 'scan stops on a signal'); shot(h, '06-scan-stopped')
h.event(SCN, 1, 60); ok(ch(h) != stop and h.r8(0x200002C8) == 1, 'holding SCN skips that channel and scanning goes on'); carrier(h, False); got = set()
for _ in range(80): h.run(ticks=30); got.add(ch(h))
ok(stop not in got and len(got) >= 6, 'the skipped channel is not visited again', stop, sorted(got))
h.event(SCN, 0, 80); ok(h.r8(0x200002C8) == 0, 'a short press stops the scan')
ok(not [x for x in h.main.eewrites if 0x1940 <= x[0] < 0x1980], 'the scan list in the memory chip is untouched')

print('--- 4. Transmit guard (this image: PTT twice outside the ham bands)')
def press(h, n):
    h.event(PTT, 0, 60); r = tx(h); shot(h, n) if n else 0; h.event(REL, 0, 60); h.main.status[2] = 0; h.run(ticks=120)
    h.u.mem_write(0x20000078, bytes([h.r8(0x20000078) & 0xFC])); h.run(ticks=40); return r
h = start(new, cfg)
goto(h, 60); ok(press(h, None) == 1, 'ham repeater: transmits at once')
goto(h, 1); ok(press(h, '07-ptt-again') == 0, 'GMRS: first press is held back'); ok(press(h, None) == 1, 'GMRS: second press transmits')
goto(h, 2); ok(press(h, None) == 0, 'another channel asks again'); h.run(ticks=1300); ok(press(h, None) == 0, 'and the question expires after 5 seconds')
def tune(img, n, mhz10):
    d = bytearray(img); d[(n - 1) * 32:(n - 1) * 32 + 4] = bytes.fromhex('%08d' % mhz10); return bytes(d)
for f, nm in ((16240000, 'NOAA weather 162.400'), (13650000, 'aircraft band 136.500')):
    q = start(new, tune(cfg, 1, f)); goto(q, 1); ok(press(q, None) == 0 and press(q, '08-tx-locked' if f == 16240000 else None) == 0, nm + ': never transmits')
import importlib
def policy(img, v): return blob(img, _3=v)
q = start(new, policy(cfg, 2)); goto(q, 1); ok(press(q, None) == 0 and press(q, None) == 0, 'ham-only setting: GMRS stays locked'); goto(q, 60); ok(press(q, None) == 1, 'ham-only setting: ham transmits')
q = start(new, policy(cfg, 0)); goto(q, 1); ok(press(q, None) == 1, 'stock setting: transmits as before')

print('--- 5. When things go wrong')
d = bytearray(cfg); d[0x3100] ^= 0x40; q = start(new, bytes(d)); q.event(DIR, 0, 200); ok(q.r8(0x20001491) == 1, 'damaged zone table: ignored, DIR key flips the screen as stock')
d = bytearray(cfg); d[0x3224] ^= 1; q = Head(new, bytes(d)); q.watch_text(); q.boot(); q.run(ticks=420); goto(q, 60); q.run(ticks=200); ok(q.text(29) == bytes(d[59 * 32 + 24:59 * 32 + 30]).decode().rstrip() and q.r8(0x20004600) == ord('D'), 'damaged settings: names and zones off', q.text(29))
d = bytearray(cfg); a0 = (60 - 1) * 32; d[a0 + 24:a0 + 30] = b'EDITED'; q = Head(new, bytes(d)); q.watch_text(); q.boot(); q.run(ticks=420); goto(q, 60); q.run(ticks=200); ok(q.text(29) == 'EDITED', 'channel edited elsewhere: the old long name is not shown')
q = Head(new, cfg); q.boot(); q.main.mute = True; q.run(ticks=1500); q.main.mute = False; q.run(ticks=300); q.event(UP, 0, 120); ok(q.r8(0x20000114) == 8, 'RF board silent for 7 seconds: the panel recovers')
ok(not h.flashw and not q.flashw, 'no write to program memory anywhere')
def low(h):
    r = {}
    for p in (1, 7, 8, 9, 10):
        t = h.r32(0x20001C28 + 4 * p); r[p] = t
    return r
print('%s: %d failed' % ('ALL PASSED' if not fails else 'PROBLEMS', fails)); sys.exit(bool(fails))
