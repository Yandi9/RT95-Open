# SPDX-License-Identifier: GPL-3.0-or-later
"""The sounds: both menu items, and every transfer sound during a real CHIRP download and upload.
Usage: test_sound.py CHIRP_DIR STOCK_DIR BUILD_DIR CONFIGURED.img [SHOTS or -] [PART]"""
import sys, pathlib; H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [sys.argv[1], str(H / 'tools'), str(H / 'tests')]
from emu import *
from pclink import Clock, Port
from chirp import directory
directory.import_drivers(limit='anytone778uv')
from chirp.drivers import anytone778uv as drv
import build
stock = build.load_stock(sys.argv[2])['.CDD']; new = (pathlib.Path(sys.argv[3]) / 'obj' / 'patched.CDD').read_bytes(); conf = open(sys.argv[4], 'rb').read(); cfg = conf[:0x32A0]; shots = pathlib.Path(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] != '-' else None
fails = 0
def ok(c, what, *info):
    global fails; fails += not c; print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()), flush=True)
UP, DN, PUSH, STAR, FUNC = 0x33, 0x34, 0x31, 0x26, 0x32
def shot(h, n):
    if shots: h.png(shots / (n + '.png'))
def image(beep, opt): c = bytearray(cfg); c[0x3200] = c[0x3200] & 0xF8 | beep; c[0x3203] = opt; return bytes(c)
KINDS = ['SCI-FI', 'BLIPS', 'SCALE', 'PACKETS', 'OFF']

def menus():
    print('--- 1. KEY BEEP, PC SND and BOOT SND in FUNC MENU')
    h = Head(new, image(3, 2)); h.watch_text(); h.boot(); h.run(ticks=420); w0 = len(h.main.eewrites); ee0 = bytes(h.main.ee)
    h.event(FUNC, 1, 100); h.event(PUSH, 0, 100); ok(h.r8(0x20000114) == 0x13, 'FUNC MENU opens')
    row = lambda name: next((t[2 + len(name):] for t in (h.text(y) for y in sorted(h.rows)) if t and t[2:].startswith(name)), None)
    def item(name, number, value, choices, unit, base, shotname):      # steps back to it, goes once round, one back and one on
        h.event(DN, 0, 100); ok(h.func(0x0800F48D) == number and row(name) == value, '%s is item %d: %s' % (name, number + 1, value), row(name)); shot(h, shotname); h.event(PUSH, 0, 60); n = len(choices); at = choices.index(value); seen = []
        for k in [UP] * n + [DN] * n: h.event(k, 0, 60); seen.append((row(name), h.main.ee[0x3203]))
        want = [(choices[(at + d) % n], base + (at + d) % n * unit) for d in [*range(1, n + 1), *range(n - 1, -1, -1)]]
        ok(seen == want, 'all %d choices, forwards and back, saved each time, nothing else touched' % n, seen[:n]); h.event(PUSH, 0, 60)
    item('KEY BEEP', 27, 'ON', ['ON', 'OFF'], 100, 2, '70-key-beep'); item('PC SND', 26, 'SCI-FI', KINDS, 10, 2, '71-pc-snd'); item('BOOT SND', 25, 'ON', ['ON', 'OFF'], 50, 2, '72-start-snd')
    [h.event(DN, 0, 60) for _ in range(2)]; h.event(PUSH, 0, 60); [h.event(UP, 0, 60) for _ in range(3)]; ok(row('COLOR') == 'ORANGE' and h.main.ee[0x3203] == 5, 'COLOR still works beside them', row('COLOR')); h.event(PUSH, 0, 60)
    for k in range(2): h.event(UP, 0, 60)
    for k in range(2, 5): h.event(PUSH, 0, 60); [h.event(UP, 0, 60) for _ in range(4 if k == 3 else 1)]; h.event(PUSH, 0, 60); h.event(UP, 0, 60)
    ok(h.main.ee[0x3203] == 5 + 40 + 50 + 100, 'all three off, and the colour stays', h.main.ee[0x3203]); h.event(DN, 0, 60); shot(h, '73-all-off')
    h.event(STAR, 0, 90); h.event(STAR, 0, 90); ok(h.r8(0x20000114) == 8, 'back to the channel screen')
    ok(all(ad == 0x3200 and len(d) == 32 for ad, d in h.main.eewrites[w0:]) and [i for i in range(0x32A0) if h.main.ee[i] != ee0[i]] == [0x3203], 'only that one byte of the memory chip changed')
    h = Head(new, image(3, 255)); h.watch_text(); h.boot(); h.run(ticks=420); h.event(FUNC, 1, 100); h.event(PUSH, 0, 100); h.event(DN, 0, 60); h.event(PUSH, 0, 60); h.event(UP, 0, 60); ok(h.main.ee[0x3203] == 155, 'from a byte that was never set (255) only the one setting changes', h.main.ee[0x3203])
    print('--- 2. The start-up sound')
    for v, want in ((50, []), (40, [13, 13]), (190, []), (130, [13, 13]), (100, [13, 13])):
        h = Head(new, image(3, v)); h.watch_text(); h.run(until=lambda: h.r8(0x20000114) == 8, limit=600000); t0 = h.ticks; h.run(until=lambda: bool(h.text(3)), limit=400000); h.run(ticks=60); s = h.main.sounds
        ok([k for _, k, _ in s] == [3] + want and s[0][2] == 0 and (h.ticks - t0) > 500, 'setting %d: %s, and the scene plays to its end' % (v, 'three notes' if want else 'silent'), s)
    print('--- 3. The key beeps')
    def press(im, opt):                             # keys, knob, menus, a refused key, a scan, PTT; the sounds they made
        h = Head(im, image(3, opt)); h.boot(); h.run(ticks=420); h.main.sounds.clear(); out = []
        for k, l, t in [(1, 0, 90), (1, 0, 90), (UP, 0, 90), (0x3D, 0, 60), (0x3E, 0, 60), (0x3D, 0, 200), (3, 0, 90), (2, 0, 90), (4, 0, 90), (5, 0, 90), (6, 0, 90), (7, 0, 90), (STAR, 0, 90), (3, 1, 200), (4, 1, 200), (5, 1, 200), (6, 1, 200), (STAR, 0, 90),
                        (FUNC, 1, 100), (PUSH, 0, 100), (UP, 0, 60), (PUSH, 0, 60), (UP, 0, 60), (DN, 0, 60), (PUSH, 0, 60), (STAR, 0, 90), (STAR, 0, 90), (8, 0, 300), (8, 0, 300), (0x3D, 0, 60), (STAR, 0, 90)]:
            n = len(h.main.sounds); h.event(k, l, t); out.append((hex(k), l, [x for _, x, _ in h.main.sounds[n:]]))
        return out
    a, b, c = press(stock, 0), press(new, 0), press(new, 100); n = sum(len(x[2]) for x in a)
    ok(a == b and n > 15, 'ON: the same %d beeps as stock, for the same keys' % n, [(x, y) for x, y in zip(a, b) if x != y][:5]); print('      numbers:', sorted({s for x in a for s in x[2]}))
    ok(not any(x[2] for x in c), 'OFF: not one', [x for x in c if x[2]][:5])
    def timeout(im, opt):                           # the time-out timer stops a transmission: no key makes that alarm
        c = bytearray(image(3, opt)); c[0x320E] = 1; h = Head(im, bytes(c)); h.boot(); h.run(ticks=420)
        for k in (0x39, 0x3A, 0x39) if im is new else (0x39,): h.event(k, 0, 20)     # the guard wants a second press
        h.main.sounds.clear(); on = h.r8(0x20000078) & 1; h.main.status[2] |= 1; h.main.frame(0x9D, h.main.status); h.run(ticks=20); h.u.mem_write(0x20000154, struct.pack('<H', 5)); h.run(ticks=40)
        h.main.status[2] &= 0xFE; h.main.frame(0x9D, h.main.status); h.run(ticks=60); return on, [k for _, k, _ in h.main.sounds]
    a = timeout(stock, 0), timeout(new, 0), timeout(new, 100); ok(a == ((1, [8]),) * 3, 'the alarm of the time-out timer is heard with stock, ON and OFF', a)
    for opt in (0, 100):                            # the RF board misses the request that sets its receiver up, eight times
        h = Head(new, image(3, opt)); left = [8]
        def deaf(c):
            if c == 0xA2 and left[0]: left[0] -= 1; return True
        h.main.deaf = deaf; h.run(until=lambda: h.r8(0x20000114) == 8, limit=600000); h.run(ticks=400); ok(3 in [k for _, k, _ in h.main.sounds], 'KEY BEEP %s: the start of the receiver is repeated until the RF board has it' % ('OFF' if opt else 'ON'), h.main.sounds)
    for opt, want in ((0, 1), (100, 1)):            # a search finds a signal and its tone
        h = Head(new, image(3, opt)); h.boot(); h.run(ticks=420)
        if not h.r8(0x200000A9 + 2 * (h.r8(0x2000148B) & 1)) & 1: h.event(1, 0, 300); h.run(until=lambda: h.r8(0x20000114) == 8, limit=200000)
        h.event(8, 1, 500); h.event(8, 0, 40); h.main.sounds.clear(); h.main.air = [dict(f=f, level=6, tone=('ct', 4)) for f in range(46000000, 46600000, 500)]; h.run(until=lambda: h.r8(0x20004B44 + 2) == 4, limit=900000); h.run(ticks=60)
        ok([x for _, x, _ in h.main.sounds] == [1], 'KEY BEEP %s: the beep of a search that has found the tone is heard' % ('OFF' if opt else 'ON'), h.main.sounds, h.r8(0x20004B44 + 2))

# What each block of 16 bytes should sound like: docs/hardware.md
LOW, G, GS, B, HI, REST = 2, 12, 1, 7, 5, 13
def note(kind, n, d, write):
    p = n % ((16 if write else 24) if kind == 3 else 4 if write else 6)
    if kind == 4: return None
    if n > 0x326: return GS
    if kind == 3: return ((GS, LOW, GS, LOW, LOW) if write else (GS, HI, GS, B, LOW))[p] if p < 5 else None
    if kind == 0:
        if n % 2: return REST
        v = n * 37 + 11
        for x in d: v = v * 31 + x & 0xFFFF
        return (LOW, GS, B, HI)[v >> 7 & 3] if v >> 5 & 3 else REST
    if p: return REST if p % 2 else None
    k = 4 if kind == 1 else n * 5 // 0x32B
    return (LOW, G, GS, B, HI)[4 - k if write else k]

def transfer(kind, beep=3):
    name = KINDS[kind] + ('' if beep else ', BEEP 0'); radio = image(beep, kind * 10 + 152); up = bytearray(image(beep, kind * 10 + 152)); up[24:30] = b'NEW 1 '; up = bytes(up)
    h = Head(new, radio, tick=60000); h.watch_text(); h.boot(); h.run(ticks=300); drv.time = Clock(h); h.main.sounds.clear(); done = []; order = []
    def block(u, a, size, _):                       # in the task that handles the PC, with the block it has just finished
        if u.reg_read(UC_ARM_REG_R0) == 2 and h.r8(0x20000114) == 6: done.append(((h.r32(0x2000044C) >> 20), bytes(u.mem_read(0x20000450, 16)), h.r8(0x2000044C) == 4)); order.append((len(h.main.sounds), h.r8(h.r32(0x2000031C) + 0x32)))
    h.u.hook_add(UC_HOOK_CODE, block, begin=SYMS['x_ask'] & ~1, end=SYMS['x_ask'] & ~1)
    port = Port(h); r = drv.RetevisRT95vox.detect_from_serial(port)(port); r.status_fn = lambda s: None; r.sync_in(); got = bytes(r.get_mmap()[0:0x32A0]); ok(got == bytes(h.main.ee[:0x32A0]) == radio, '%s: CHIRP reads every byte right' % name)
    h.run(ticks=900); rd, rs = done[:], h.main.sounds[:]; done.clear(); h.main.sounds.clear()
    t = drv.RetevisRT95vox(None)
    import tempfile, os; f = tempfile.mktemp('.img'); open(f, 'wb').write(up + conf[0x32A0:]); t.load_mmap(f); os.unlink(f)
    t.pipe = Port(h); t.status_fn = lambda s: None; t.sync_out(); bad = [i for i in range(0x32A0) if up[i] != h.main.ee[i] and not 0x3260 <= i < 0x3270 and i != 0x321B]
    ok(not bad and bytes(h.main.ee[24:30]) == b'NEW 1 ', '%s: CHIRP writes every byte right' % name, bad[:8]); h.run(ticks=900); wr, ws = done, h.main.sounds
    for what, blocks, sounds, w in (('read', rd, rs, False), ('write', wr, ws, True)):
        ok(len(blocks) > 780 and [n for n, _, x in blocks if x != w] in ([], [945]), '%s, %s: %d blocks seen' % (name, what, len(blocks)), [(n, x) for n, _, x in blocks if x != w])       # 945: which radio is it?
        want = [k for k in (note(kind, n, d, x) for n, d, x in blocks) if k] if beep else []; last = [(3, 0 if kind == 4 else beep)]
        have = [(k, v) for _, k, v in sounds]
        ok(have == [(k, beep) for k in want] + last, '%s, %s: %d sounds, each the right one at the right block, then the chime %s' % (name, what, len(want), 'heard' if last[0][1] else 'silent'), have[:12] if have != [(k, beep) for k in want] + last else '')
        ts = [t for t, _, _ in sounds[:-1]]; ts and print('      %.1f s, at most %.2f s from one to the next' % ((ts[-1] - ts[0]) * .005, max((b - a) * .005 for a, b in zip(ts, ts[1:]))))
    ok(len({p for _, p in order}) == 1, '%s: all of them asked for by the one task that handles the PC' % name, {p for _, p in order})

part = sys.argv[6] if len(sys.argv) > 6 else 'all'                 # menus, or some transfers: digits, q for BEEP 0
if part in ('all', 'menus'): menus()
for k in '01234q' if part == 'all' else part if part != 'menus' else '': transfer(0, 0) if k == 'q' else transfer(int(k))
print('SOUND:', 'ALL PASSED: 0 failed' if not fails else 'PROBLEMS: %d failed' % fails); sys.exit(bool(fails))
