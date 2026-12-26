# SPDX-License-Identifier: MIT
"""The other start-up scenes, PC pictures and tunes. Usage: RT95_BUILD=BUILD_DIR test_variants.py BUILD_DIR DEFAULT_BUILD_DIR CONFIGURED.img SCENE PC TUNE [SHOTS or -] [full or quick]
Short: the scene plays to its end with its tune, then the same channel screen as the default build shows, pixel for pixel; nothing is sent or
written; and the PC picture shows for a computer that reads and one that writes. With `full`: odd call signs, and keys, PTT and a computer during the scene. With `quick`: only the scene."""
import sys, pathlib; H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [str(H / 'tools'), str(H / 'tests')]
from emu import *
b, d, cf = sys.argv[1:4]; scene, pc, tune = map(int, sys.argv[4:7]); shots = pathlib.Path(sys.argv[7]) if len(sys.argv) > 7 and sys.argv[7] != '-' else None; full = 'full' in sys.argv
new = (pathlib.Path(b) / 'obj' / 'patched.CDD').read_bytes(); cfg = bytearray(open(cf, 'rb').read()[:0x32A0]); fails = 0
def ok(c, what, *info):
    global fails; fails += not c
    if not c or full: print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()), flush=True)
scr = lambda h: h.r8(0x20000114)
def with_call(t, beep=3, opt=0):
    c = bytearray(cfg); c[0x1980:0x1987] = t.ljust(7).encode(); c[0x3200] = c[0x3200] & 0xF8 | beep; c[0x3203] = opt; return bytes(c)
def play(t, **k):                                   # start, and stop when the channel screen is there
    h = Head(new, with_call(t, **k)); h.watch_text(); at = []; h.u.hook_add(UC_HOOK_CODE, lambda *a: at or at.append(h.ticks), begin=SYMS['x_chime'] & ~1, end=SYMS['x_chime'] & ~1)
    h.quiet = []; plain = h.main.handle              # what the RF board gets: is its speaker off when it switches its receiver on, and until when?
    def handle(c, d):
        if c == 0xA2 and d[0] == 3 or c == 0x9D: h.quiet.append((h.ticks, c, bool((d[2] if c == 0x9D else h.main.flags[2]) & 2)))
        plain(c, d)
    h.main.handle = handle
    h.run(until=lambda: bool(at), limit=400000); t0 = at[0]; frames = []
    while not h.text(4) and h.ticks - t0 < 2000: h.run(ticks=8); frames.append(bytes(h.lcd))
    return h, (h.ticks - t0) * 5, frames
h, ms, frames = play('N0CALL'); end = h.ticks; h.run(ticks=100)
first = next(i for i, f in enumerate(frames) if f != frames[0]) * 40; ok(first <= 480, 'the scene moves %d ms after the start-up chime was due (0.6: 600)' % first)
q = h.quiet; ok(q[0][1:] == (0x9D, True) and [x for x in q if x[1] == 0xA2] == [x for x in q if x[1] == 0xA2 and x[2]] and all(x[2] for x in q if x[0] < end - 8) and not q[-1][2], 'the speaker is off before the receiver is switched on, and until the channel screen is there', q)
ok(900 < ms < 5000 and bool(h.text(4)), 'scene %d ends after %d ms' % (scene, ms)); ok(len({f for f in frames}) > 12, 'it moves: %d different pictures' % len(set(frames)))
ok(not h.main.keyed and bytes(h.main.ee[:0x3200]) == with_call('N0CALL')[:0x3200] and bytes(h.main.ee[0x3200:0x32A0]) == with_call('N0CALL')[0x3200:], 'nothing sent, and the memory chip is as it was')
s = [k for _, k, _ in h.main.sounds]; want = {0: [3, 13, 13], 1: [3, 7], 2: [3, 12], 3: [3] + [1] * 6, 4: [3]}[tune]
ok(s == want and (h.main.sounds[0][2] == (3 if tune == 4 else 0)), 'tune %d: sounds %s' % (tune, s), want, h.main.sounds)
ref = pathlib.Path(d) / 'channel.lcd'
if ref.exists(): ok(bytes(h.lcd) == ref.read_bytes(), 'then the same channel screen as the default build')
else: ref.write_bytes(bytes(h.lcd))
if tune:
    h2, _, _ = play('N0CALL', opt=50); s = [(k, v) for _, k, v in h2.main.sounds]; ok(s == [(3, 0)], 'BOOT SND off: silent', s)
if shots:
    import pickle; pickle.dump(frames, open(shots / ('scene%d.pkl' % scene), 'wb'))
if 'quick' in sys.argv: print('%s  scene %d, PC %d, tune %d: %s' % ('FAIL' if fails else 'ok  ', scene, pc, tune, '%d ms' % ms), flush=True); sys.exit(bool(fails))
# a computer: blocks of 16 bytes, first read, then written back as they were
h = Head(new, with_call('N0CALL')); h.boot(); h.run(ticks=420); ee = bytes(h.main.ee)
def talk(m, n, limit=400):
    k = len(h.pc_out); h.pc_rx.extend(m); h.run(until=lambda: len(h.pc_out) - k >= n, limit=limit * 40); return bytes(h.pc_out[k:k + n])
ok(talk(b'PROGRAM', 3) == b'QX\x06' and talk(b'\x02', 16)[1:7] == b'RT95-P', 'a computer connects')
pics = {}
for what in ('read', 'write'):
    for at in range(0, 0x3280, 0x320) if not full else range(0, 0x3280, 0xC0):
        q = struct.pack('>BHB', 0x52 if what == 'read' else 0x57, at, 16)
        if what == 'read': r = talk(q, 22); good = r[4:20] == ee[at:at + 16] and r[21] == 6
        else: body = q[1:] + ee[at:at + 16]; r = talk(q[:1] + body + bytes([sum(body) & 255, 6]), 1); good = r == b'\x06'
        h.run(ticks=14); pics[what, at] = bytes(h.lcd)
        if not good: ok(False, '%s of %#x' % (what, at), r)
    ok(len({v for (w, _), v in pics.items() if w == what}) >= 14, '%s: the picture moves (%d different)' % (what, len({v for (w, _), v in pics.items() if w == what})))
ok(bytes(h.main.ee) == ee, 'the memory chip is as it was')
if shots: import pickle; pickle.dump(pics, open(shots / ('pc%d.pkl' % pc), 'wb'))
h.pc_rx.extend(b'END'); h.run(ticks=1500); h.cut(); h.run(until=lambda: scr(h) == 8, limit=200000); h.run(ticks=300); ok(scr(h) == 8, 'and the radio comes back', scr(h))
if full:
    for t in ('', 'A', 'W1AW', 'N0ABCDE', '-/ .', '0000000', 'n0call', 'MWMWMWM', '       '):
        h, ms, _ = play(t); ok(bool(h.text(4)) and scr(h) == 8 and ms < 8000, 'call sign %r plays to the end (%d ms)' % (t, ms))
    for name, key in (('a key', 1), ('PTT', 0x39)):
        h = Head(new, with_call('N0CALL')); h.watch_text(); h.run(until=lambda: scr(h) == 8, limit=400000); h.run(ticks=30); a = h.ticks; c = h.r8(0x20000114); early = h.text(4); h.event(key, 0, 0); h.run(until=lambda: bool(h.text(4)), limit=30000); ok(not early and h.ticks - a < 60, '%s cuts it short (%d ms)' % (name, (h.ticks - a) * 5)); h.event(0x3A, 0, 60); ok(not h.main.flags[2] & 2, 'and then what is received is heard')
    for key, l, what, to in ((0x32, 1, 'FUNC held', 0x12), (0x32, 0, 'FUNC', None), (0x31, 1, 'the knob held', None), (3, 0, 'SQL', None)):
        h = Head(new, with_call('N0CALL')); h.run(until=lambda: scr(h) == 8, limit=400000); h.run(ticks=90); h.event(key, l, 200); a = scr(h); f = bytes(h.lcd); h.func(0x08011FE0, 0xFFFFFFFF); h.run(ticks=60)
        ok((to is None or a == to) and f == bytes(h.lcd), '%s during the scene: its screen (%d) is drawn, whole' % (what, a))
    h = Head(new, with_call('N0CALL')); h.watch_text(); h.run(until=lambda: scr(h) == 8, limit=400000); h.run(ticks=90); h.pc_rx.extend(b'PROGRAM'); h.run(ticks=300); ok(scr(h) == 6, 'a computer that connects during the scene gets its screen', scr(h)); h.pc_rx.extend(b'END'); h.run(ticks=1800); ok(scr(h) == 8 and not h.main.flags[2] & 2, 'and when it is done, what is received is heard')
print('%s  scene %d, PC %d, tune %d: %s' % ('FAIL' if fails else 'ok  ', scene, pc, tune, '%d failed' % fails if fails else '%d ms' % ms), flush=True); sys.exit(bool(fails))
