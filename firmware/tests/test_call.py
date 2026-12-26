# SPDX-License-Identifier: MIT
"""The start-up scene and the call sign item. Usage: test_call.py STOCK_DIR BUILD_DIR CONFIGURED.img [SHOTS]"""
import sys, pathlib; H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [str(H / 'tools'), str(H / 'tests')]
from emu import *
new = (pathlib.Path(sys.argv[2]) / 'obj' / 'patched.CDD').read_bytes(); cfg = bytearray(open(sys.argv[3], 'rb').read()[:0x32A0]); shots = pathlib.Path(sys.argv[4]) if len(sys.argv) > 4 else None
fails = 0
def ok(c, what, *info):
    global fails; fails += not c; print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()), flush=True)
UP, DN, PUSH, STAR, FUNC, PTT, REL = 0x33, 0x34, 0x31, 0x26, 0x32, 0x39, 0x3A
scr = lambda h: h.r8(0x20000114); text = lambda h: bytes(h.u.mem_read(0x20000138, 8)); 
def shot(h, n):
    if shots: h.png(shots / (n + '.png'))
def boot(img): h = Head(new, bytes(img)); h.watch_text(); h.run(until=lambda: scr(h) == 8, limit=400000); return h
def with_call(t, **k):
    c = bytearray(cfg); c[0x1980:0x1987] = t.ljust(7).encode()
    for a, v in k.items(): c[int(a[1:], 16)] = v
    return c

print('--- 1. The start-up scene')
h = boot(with_call('N0CALL')); t0 = h.ticks
h.run(until=lambda: bool(h.text(3)), limit=300000)
end = (h.ticks - t0) * 5 / 1000
ok(2.5 < end < 5, 'the channel screen follows after %.1f s' % end); ok(not h.main.keyed and not h.main.eewrites, 'nothing sent, nothing written')
for name, key in (('a key', 1), ('PTT', PTT)):
    h = boot(with_call('N0CALL')); h.run(ticks=60); a = h.ticks; h.event(key, 0, 0); h.run(until=lambda: bool(h.text(3)), limit=30000); ok(h.ticks - a < 60, '%s cuts it short (%d ms)' % (name, (h.ticks - a) * 5))
    if key == PTT: h.run(ticks=60); ok(h.main.keyed or scr(h) == 13, 'and that PTT counts: it transmits, or the guard asks for the second press'); h.event(REL, 0, 40)
for t in ('', 'A', 'W1AW', 'N0ABCDE', '-/ .', '0000000', 'n0call'):
    h = boot(with_call(t)); h.run(until=lambda: bool(h.text(3)), limit=300000); ok(bool(h.text(3)) and scr(h) == 8, 'start-up text %r plays to the end' % t)

for key, l, what, to in ((FUNC, 1, 'FUNC held', 0x12), (FUNC, 0, 'FUNC', None), (PUSH, 1, 'the knob held', None), (3, 0, 'SQL', None)):
    h = boot(with_call('N0CALL')); h.run(ticks=250); h.event(key, l, 200); a = scr(h); f = bytes(h.lcd); h.func(0x08011FE0, 0xFFFFFFFF); h.run(ticks=60)
    ok((to is None or a == to) and f == bytes(h.lcd), '%s during the scene: its screen (%d) is drawn, whole' % (what, a))
h = boot(with_call('N0CALL')); h.run(ticks=250); h.pc_rx.extend(b'PROGRAM'); h.run(ticks=300); ok(scr(h) == 6 and 'PC' in ' '.join(str(t) for t in (h.text(y) for y in sorted(h.rows)) if t), 'a computer that connects during the scene gets its screen', scr(h), [h.text(y) for y in sorted(h.rows)])

print('--- 2. Changing the call sign on the radio')
h = boot(with_call('ABcde')); h.event(1, 0, 60); h.event(1, 0, 60); h.run(ticks=60); w0 = len(h.main.eewrites); set0 = bytes(h.main.set); ee0 = bytes(h.main.ee)
h.event(FUNC, 1, 90)
while scr(h) == 0x12: h.event(PUSH, 0, 90)
ok(scr(h) == 0x13, 'FUNC MENU is open', scr(h)); [h.event(DN, 0, 90) for _ in range(4)]; ok(h.func(0x0800F48D) == 24, 'four steps back from the first item is CALL', h.func(0x0800F48D)); shot(h, '60-call-item')
h.event(PUSH, 0, 60); ok(h.r8(0x20000146) == 1, 'pressing the knob starts the change'); shot(h, '61-call-edit')
CH = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
for i, want in enumerate('N0CALL '):
    have = chr(text(h)[i]).upper(); k = (CH.index(want) - (CH.index(chr(text(h)[i])) if chr(text(h)[i]) in CH else 0)) % 37
    if chr(text(h)[i]) not in CH: h.event(UP, 0, 30); k = (CH.index(want) - CH.index(chr(text(h)[i]))) % 37
    for _ in range(min(k, 37 - k)): h.event(UP if k <= 37 - k else DN, 0, 25)
    if i == 3: shot(h, '62-call-letter')
    ok(chr(text(h)[i]) == want, 'letter %d is %r' % (i + 1, want), text(h)); ok(len(h.main.eewrites) == w0, 'not written yet') if i == 3 else None; h.event(PUSH, 0, 40)
ok(h.r8(0x20000146) == 0, 'pressing after the last letter ends it'); h.run(ticks=200); shot(h, '63-call-done')
for _ in range(7): h.event(PUSH, 0, 25)
h.event(DN, 0, 40); shot(h, '65-call-seventh'); h.event(UP, 0, 40); h.event(PUSH, 0, 40); h.run(ticks=100)
w = h.main.eewrites[w0:]; print('      written:', [(hex(a), d.hex()) for a, d in w])
ok(bytes(h.main.ee[0x1980:0x1990]) == b'N0CALL ' + ee0[0x1987:0x1990], 'the memory chip has it, and what follows it is untouched', bytes(h.main.ee[0x1980:0x1990]))
ok([i for i in range(len(ee0)) if ee0[i] != h.main.ee[i] and not 0x1980 <= i < 0x1987] == [] and bytes(h.main.set) == set0, 'nothing else changed')
h.event(STAR, 0, 90); h.event(STAR, 0, 90); h.run(ticks=100); ok(scr(h) == 8, 'back to the channel screen', scr(h)); shot(h, '64-call-back')
i2 = bytearray(cfg); i2[:0x32A0] = h.main.ee[:0x32A0]; h = boot(i2); ok(text(h) == b'N0CALL \0', 'and it is there after switching off and on', text(h))

print('--- 3. Leaving half-way')
h = boot(with_call('N0CALL')); h.event(1, 0, 60); h.event(1, 0, 60); h.event(FUNC, 1, 90)
while scr(h) == 0x12: h.event(PUSH, 0, 90)
[h.event(DN, 0, 90) for _ in range(4)]; h.event(PUSH, 0, 60); h.event(UP, 0, 40); h.event(PUSH, 0, 40); h.event(STAR, 0, 90); h.run(ticks=100)
ok(bytes(h.main.ee[0x1980:0x1987]) == b'O0CALL ', 'the * key ends it, and what was changed is kept', bytes(h.main.ee[0x1980:0x1987])); h.event(PUSH, 0, 60); h.event(DN, 0, 60); ok(text(h)[:1] == b'N', 'the next change starts at the first letter again', text(h))
h.event(DN, 0, 90) ; h.event(PUSH, 0, 40)
print('--- 4. The sound of the start-up scene')
LAST = 6 + sum(2 + sum(4 if e == '-' else 2 for e in m) for m in ('-.', '-----', '-.-.', '.-', '.-..', '.-..')) - 2      # the moment N0CALL is complete
def play(vol, cut=None, deaf=None):
    h = Head(new, bytes(with_call('N0CALL', _3200=vol))); h.watch_text(); h.main.deaf = deaf and deaf(h); at = []; h.u.hook_add(UC_HOOK_CODE, lambda *a: at or at.append(h.ticks), begin=SYMS['x_chime'] & ~1, end=SYMS['x_chime'] & ~1); h.run(until=lambda: scr(h) == 8, limit=600000); t0 = at[0]       # the scene starts there
    if cut: h.run(ticks=cut); h.event(1, 0, 0)
    h.run(until=lambda: bool(h.text(3)), limit=400000); h.run(ticks=60); return h, t0
h, t0 = play(3); s = h.main.sounds; print('      sounds (moment of the scene, number, volume):', [(round((a - t0) / 8), k, v) for a, k, v in s])
ok([(k, v) for _, k, v in s[:1]] == [(3, 0)], 'the chime that starts the receiver is sent, at volume 0'); own = [x for x in s if x[1] == 13]
ok(len(own) == 2 and all(v == 3 for _, _, v in own), 'then the three notes, at the radio\'s own volume', s); gap = own[1][0] - own[0][0]; begin = own[1][0] + 18 + 18
ok(gap < 20, 'sent twice within its first pause (%d ms)' % (gap * 5)); ok(abs(own[1][0] + 36 - (t0 + LAST * 8)) < 14, 'the first note comes %d ms after the last letter' % ((own[1][0] + 36 - t0 - LAST * 8) * 5))
ok(h.main.ee[0x3200] == cfg[0x3200] & 0xF8 | 3 and h.main.set[0] & 7 == 3 and h.r8(0x20001480) & 7 == 3, 'the BEEP setting is what it was, in the radio and in the memory chip')
ok([i for i in range(0x32A0) if h.main.ee[i] != with_call('N0CALL', _3200=3)[i]] == [], 'and nothing else in the memory chip changed')
h, t0 = play(0); ok([k for _, k, _ in h.main.sounds] == [3] and not h.main.eewrites, 'with BEEP off: only the silent start of the receiver, and nothing written', h.main.sounds)
h, t0 = play(3, cut=100); ok([k for _, k, _ in h.main.sounds if k == 13] == [], 'a key that skips the scene skips the sound', h.main.sounds)
def busy(h):                                       # the RF board sets its receiver up for 0.6 s and answers nothing
    return lambda c: any(k == 3 and 0 < h.ticks - a < 120 for a, k, _ in h.main.sounds)
h, t0 = play(4, deaf=busy); ok(h.main.set[0] & 7 == 4 and h.main.ee[0x3200] & 7 == 4 and [v for _, k, v in h.main.sounds if k == 13] == [4, 4], 'an RF board that is slow to answer still gets its volume back', h.main.sounds)
print('CALL:', 'ALL PASSED: 0 failed' if not fails else 'PROBLEMS: %d failed' % fails); sys.exit(bool(fails))
