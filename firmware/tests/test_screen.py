# SPDX-License-Identifier: GPL-3.0-or-later
"""What the new screen says, against CHIRP and against stock. Usage: test_screen.py CHIRP_DIR STOCK_DIR BUILD_DIR CONFIGURED.img [SHOTS]"""
import sys, pathlib, random, importlib.util
H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [sys.argv[1], str(H / 'tools'), str(H / 'tests')]
from emu import *
import build
from chirp import directory
directory.import_drivers(limit='anytone778uv'); directory.enable_reregistrations()
sp = importlib.util.spec_from_file_location('rt95_open', H / 'chirp' / 'rt95_open.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
stock = build.load_stock(sys.argv[2])['.CDD']; new = (pathlib.Path(sys.argv[3]) / 'obj' / 'patched.CDD').read_bytes()
radio = m.RT95Open(None); radio.load_mmap(sys.argv[4]); cfg = bytes(radio.get_mmap()[0:0x32A0])
shots = pathlib.Path(sys.argv[5]) if len(sys.argv) > 5 else None
fails = 0
def ok(c, what, *info):
    global fails; fails += not c; print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()))
def shot(h, n):
    if shots: h.png(shots / (n + '.png'))
def start(im, img): h = Head(im, img); h.watch_text() if im is new else 0; h.boot(); h.run(ticks=420); return h
side = lambda h: h.r8(0x2000148B) & 1
def goto(h, n):
    h.run(until=lambda: h.r8(0x20000114) == 8, limit=200000)
    for d in '%03d' % n: h.event(0x3D + int(d), 0, 20)
    h.run(ticks=130)
def mhz(hz): s = '%.5f' % (hz / 1e6); return s[:-2] + s[-2:].rstrip('0')

print('--- 1. Every channel: name, frequency, shift, tone, power and width, as CHIRP reads them')
h = start(new, cfg); bad = []; n = 0
for i in range(1, 201):
    c = radio.get_memory(i)
    if c.empty: continue
    n += 1; goto(h, i); o = 2
    shift = {'': '', '+': '+', '-': '-', 'split': 'SPLIT', 'off': 'NO TX'}[c.duplex]
    if shift in ('+', '-'): shift += ('%.5f' % (c.offset / 1e6)).rstrip('0').rstrip('.')
    tone = {'': '', 'Tone': 'T %.1f' % c.rtone, 'TSQL': 'TSQ %.1f' % c.ctone, 'DTCS': 'D%03d%s' % (c.dtcs, 'NI'['R' in c.dtcs_polarity[0]])}.get(c.tmode)
    got = h.text(27 + o), h.text(60 + o, 26, 133), h.text(15 + o, 28, 48), ' '.join(h.text(14 + o, 52, 134).split()), h.text(1 + o, 22, 126).split()[:2]
    r = cfg[(i - 1) * 32:i * 32]
    want = c.name, mhz(c.freq), '%03d' % i, ' '.join((shift + ' ' + (tone or '')).split()), [['LOW', 'MED', 'HIGH'][['Low', 'Medium', 'High'].index(str(c.power))], {2: '25K', 1: '20K', 0: '12.5K'}[r[10] >> 2 & 3]]
    if not c.name: want = ('%.5f' % (c.freq / 1e6))[:-2] + ' ' + ('%.5f' % (c.freq / 1e6))[-2:], '', *want[2:]      # no name: the frequency, large
    if got[:3] != want[:3] or (tone is not None and got[3] != want[3]) or got[4] != want[4]: bad.append((i, got, want))
ok(not bad and n > 150, '%d channels read back from the screen correctly' % n, bad[:4])

print('--- 2. Receive lights and meters: same as stock in every combination tried')
random.seed(95); a, b = start(stock, cfg), h; goto(a, 60); goto(b, 60); bad = []; lit = [0, 0]
px = lambda q, x, y: q.lcd[(y * 160 + x) * 2] << 8 | q.lcd[(y * 160 + x) * 2 + 1]
def has(q, x0, y0, x1, y1, c): return any(px(q, x, y) == c for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))
force = {}
def pin(q, at): q.u.hook_add(UC_HOOK_CODE, lambda *_: [q.u.mem_write(ad, bytes([x])) for ad, x in force.items()], begin=at & ~1, end=at & ~1)     # the main loop must not change them first
pin(a, 0x0800AC90); pin(b, SYMS['redraw_body'])
for k in range(240):
    v = {0x200000A4: random.getrandbits(1), 0x200000A3: random.getrandbits(1), 0x2000005D: random.getrandbits(1), 0x20001484: random.choice((0, 3, 5)), 0x20001485: random.choice((0, 3, 5)),
         0x2000006C: random.getrandbits(1), 0x2000006B: random.getrandbits(1), 0x20000115: random.randrange(10), 0x20000116: random.randrange(10)}
    mon, res = random.getrandbits(1), []; force.clear(); force.update(v); force[0x2000005C] = a.r8(0x2000005C) & 0xFE | mon
    for q in (a, b):
        for ad, x in v.items(): q.u.mem_write(ad, bytes([x]))
        q.u.mem_write(0x2000005C, bytes([q.r8(0x2000005C) & 0xFE | mon])); q.func(0x08011FE0, 0x3C)
        q.run(until=lambda: q.r32(0x20000110) == 0 and q.r32(0x2000010C) == 0, limit=400); q.run(ticks=1)
    res = [(has(a, 0x14, 4, 0x29, 14, 0xF800), has(a, 0x68, 0x4F, 0x73, 0x59, 0xF800), sum(px(a, 0x19 + 13 * j, 0x14 - (max(j - 1, 0) * 2) + 2) in (0x7E0, 0xF800) for j in range(9)), sum(px(a, 0x5B + 4 * j, 0x66) == 0x7E0 for j in range(9))),
           (px(b, 10, 3) == 0x368F, b.lcd[(100 * 160) * 2:(101 * 160) * 2].find(struct.pack('>H', 0x368F)) >= 0 or has(b, 7, 90, 60, 100, 0x368F), sum(px(b, 5 + 17 * j, 56) in (0x368F, 0xFA49) for j in range(9)), sum(px(b, 109 + 5 * j, 83) in (0x368F, 0xFA49) for j in range(9)))]
    lit[0] += res[0][0]; lit[1] += res[0][1]
    if res[0] != res[1]: bad.append((v, mon, res))
ok(not bad and 40 < lit[0] < 235 and 40 < lit[1] < 235, '240 combinations of signal, squelch, monitor and level (main lit in %d, second in %d)' % tuple(lit), len(bad), bad[:2])

print('--- 3. Transmit frequency with dual watch off')
off = bytearray(cfg); off[0x320C] = 0; h = start(new, bytes(off)); bad = []
for i in (1, 30, 33, 57, 60, 69, 167, 174):
    c = radio.get_memory(i); goto(h, i); t = {'': c.freq, '+': c.freq + c.offset, '-': c.freq - c.offset, 'split': c.offset, 'off': c.freq}[c.duplex]
    if h.text(89, 0, 119) != mhz(t) or h.text(78) != 'TX FREQUENCY': bad.append((i, h.text(89, 0, 119), mhz(t)))
ok(not bad, 'simplex, both shifts and split', bad); shot(h, '20-single')

print('--- 4. COLOR in FUNC MENU')
h = start(new, cfg); w0 = len(h.main.eewrites); UP, DN, PUSH, FUNC = 0x33, 0x34, 0x31, 0x32
def menu(h): h.event(FUNC, 1, 100); h.event(PUSH, 0, 100)
menu(h); ok(h.r8(0x20000114) == 0x13, 'FUNC MENU opens'); [h.event(DN, 0, 100) for _ in range(5)]; shot(h, '21-color-item')
rows = lambda: {y: h.text(y) for y in sorted(h.rows) if h.rows[y]}
at = [t for t in rows().values() if 'COLOR' in t]; ok(at == ['23COLORGREY'], 'five steps back from the first item is COLOR: GREY', rows())
h.event(PUSH, 0, 100); seen = []; pal = []
for k in range(10):
    h.event(UP, 0, 100); seen.append([t for t in rows().values() if 'COLOR' in t] or [str(h.r8(0x20001483))]); pal.append(px(h, 0x98, 60))
    if k in (0, 7): shot(h, '22-color-%d' % k)
ok(h.r8(0x20001483) == 0 and [s[0][7:] for s in seen[:9]] == ['BLUE', 'TEAL', 'GREEN', 'VIOLET', 'ORANGE', 'PINK', 'NIGHT', 'DAY', 'CUSTOM'], 'ten steps go through every choice and back to grey', seen)
h.event(UP, 0, 60); h.event(UP, 0, 60); h.event(PUSH, 0, 60); h.event(FUNC, 0, 60); h.event(FUNC, 0, 200); w = h.main.eewrites[w0:]
ok(w and all(ad == 0x3200 and len(d) == 32 for ad, d in w) and h.main.ee[0x3203] == 2, 'saved by stock\'s own settings command, nowhere else', [hex(x[0]) for x in w][:5])
same = [i for i in range(32) if h.main.ee[0x3200 + i] != cfg[0x3200 + i]]; ok(same == [3], 'and no other setting changed', same)
q = start(new, bytes(h.main.ee[:0x32A0])); goto(q, 60); ok(px(q, 0, 21) == m.to565(m.PRESETS[2][4]), 'still there after switching off and on'); shot(q, '23-teal')
names = lambda im: [h2 for h2 in [walk(im)]][0]
def walk(im):                                      # every item of the menu in order: name and value as saved in the settings block
    q = Head(im, cfg); q.boot(); q.run(ticks=420); out = []; menu(q)
    for k in range(22): q.event(PUSH, 0, 40) if k != 21 else 0; b0 = bytes(q.u.mem_read(0x20001480, 32)); q.event(UP, 0, 40) if k != 21 else 0; b1 = bytes(q.u.mem_read(0x20001480, 32)); q.event(PUSH, 0, 40) if k != 21 else 0; out.append([(i, b0[i], b1[i]) for i in range(32) if b0[i] != b1[i]]); q.event(UP, 0, 40)
    return out
x, y = walk(stock), walk(new); ok(x == y and sum(bool(i) for i in x) >= 18, 'the 22 stock items still change the settings they did', [(i, p, q) for i, (p, q) in enumerate(zip(x, y)) if p != q][:3])
def mic(q, on): q.main.status[3] = q.main.status[3] & 0xEF | on << 4; q.main.frame(0x9D, q.main.status); q.run(ticks=20)
rowsof = lambda q: [t for t in (q.text(y) for y in sorted(q.rows)) if t]
q = Head(new, cfg); q.watch_text(); q.boot(); mic(q, 1); q.run(ticks=420); menu(q); q.event(DN, 0, 60); r0 = rowsof(q); q.event(PUSH, 0, 60); q.event(UP, 0, 60); e1 = q.main.ee[0x3203]; q.event(UP, 0, 60); q.event(PUSH, 0, 60); [q.event(DN, 0, 60) for _ in range(5)]; r = rowsof(q)
ok(any(t.startswith('28KEY BEEP') for t in r0) and e1 == 100 + cfg[0x3203] and any(t.startswith('24COLOR') for t in r) and any('WIHD' in t for t in r), 'with a radio microphone: WIHD is 23, COLOR is 24, KEY BEEP is 28', r0, r)
[q.event(UP, 0, 60) for _ in range(5)]; ok('28KEY BEEPON' in rowsof(q), 'and back to the last item'); mic(q, 0); q.func(0x08011FE0, 0xFFFFFFFF); q.run(ticks=60); e0 = bytes(q.main.ee[:0x32A0]); q.event(PUSH, 0, 60); q.event(UP, 0, 60); q.event(PUSH, 0, 60); same = bytes(q.main.ee[:0x32A0]) == e0; q.event(UP, 0, 60); q.event(UP, 0, 60); q.event(0x26, 0, 90); q.event(0x26, 0, 90)
ok(q.r8(0x20000114) == 8 and same, 'that microphone unplugged while on the last item: nothing breaks, nothing changes', q.r8(0x20000114), same)

print('--- 5. Every colour set'); k = m.RT95Open(None); k.load_mmap(sys.argv[4])
k.set_colors([0x102040, 0x203060, 0xA0B0C0, 0xFFFF00, 0x00FFFF, 0xFF00FF, 0x00FF00, 0xFF0000])
for st in range(10):
    k.poke(0x3203, bytes([st])); q = start(new, bytes(k.get_mmap()[0:0x32A0])); goto(q, 60); q.run(ticks=60); shot(q, '3%x-%s' % (st, m.STYLES[st].split()[0].lower()))
    want = k.colors()[4]
    if px(q, 0, 21) != m.to565(want): ok(False, 'style %s' % m.STYLES[st], hex(px(q, 0, 21)), hex(want))
k.poke(0x3203, bytes([9])); q = start(new, bytes(k.get_mmap()[0:0x32A0])); goto(q, 60); ok(px(q, 80, 28) == m.to565(0x102040) and px(q, 0, 21) == m.to565(0x00FFFF), 'custom colours from CHIRP reach the screen')
k.poke(0x3203, bytes([250])); q = start(new, bytes(k.get_mmap()[0:0x32A0])); goto(q, 60); ok(px(q, 0, 21) == m.to565(m.PRESETS[0][4]), 'the sound settings beside it do not touch the colour')
ok(not h.flashw and not q.flashw, 'no write to program memory')
print('%s: %d failed' % ('SCREEN: ALL PASSED' if not fails else 'PROBLEMS', fails)); sys.exit(bool(fails))
