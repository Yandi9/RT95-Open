# SPDX-License-Identifier: MIT
"""Switching off and on again. Usage: test_power.py STOCK_DIR BUILD_DIR CONFIGURED.img [SHOTS]"""
import sys, pathlib; H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [str(H / 'tools'), str(H / 'tests')]
from emu import *
import build
stock = build.load_stock(sys.argv[1])['.CDD']; new = (pathlib.Path(sys.argv[2]) / 'obj' / 'patched.CDD').read_bytes(); cfg = open(sys.argv[3], 'rb').read()[:0x32A0]
fails = 0
def ok(c, what, *info):
    global fails; fails += not c; print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()))
def cycle(im, img, name):
    h = Head(im, img); h.watch_text() if im is new else 0; h.boot(); h.run(ticks=420); h.event(0x33, 0, 100); low = [1 << 32]; seen = []; fr = {}
    def w(u, a, n, _):
        t = h.r32(0x2000031C)
        if t and h.r8(t + 0x32) == 7: low[0] = min(low[0], u.reg_read(UC_ARM_REG_SP))
    for at in (0x0800515C, 0x08006ED2): h.u.hook_add(UC_HOOK_CODE, w, begin=at, end=at)
    before = h.lcd[:]; h.u.mem_write(0x200000E8, b'\1'); h.call_in_task(0x17)
    for i in range(60000):
        h.step(); s = h.r8(0x20000114)
        if not seen or seen[-1] != s: seen.append(s); since = h.ticks
        if s in (0, 4) and h.ticks - since > (20 if s == 4 else 8) and s not in fr:
            fr[s] = [h.text(y) for y in sorted(getattr(h, 'rows', {}))]
            if len(sys.argv) > 4: h.png(pathlib.Path(sys.argv[4]) / ('4%d-%s.png' % (s, name)))
        if s == 8 and 4 in seen and seen.index(4) < len(seen) - 1: break
    h.cut(); h.run(ticks=600); return h, before, seen, fr, low[0]
a, b0, s0, f0, l0 = cycle(stock, cfg, 'stock'); print('stock : screens', s0, 'lowest stack while drawing in the power task', hex(l0))
b, b1, s1, f1, l1 = cycle(new, cfg, 'new'); print('new   : screens', s1, f1, hex(l1))
ok(s1[-3:] == s0[-3:] == [4, 0, 8], 'goes off and comes back through the same screens as stock', s0, s1)
ok(l1 > l0, 'the power task never goes as deep as in stock')
ok(any('CLOSING' in t for t in f1.get(4, [])), 'CLOSING is shown', f1)
ok(b.lcd == b1, 'the channel screen comes back exactly as it was')
ok(bytes(b.u.mem_read(0x20001480, 32)) == bytes(b.main.ee[0x3200:0x3220]), 'settings in memory are right again')
b.event(0x33, 0, 100); ok(b.r8(0x20000114) == 8 and b.lcd != b1, 'and the knob works')
print('POWER: %s' % ('all checks passed' if not fails else '%d failed' % fails)); sys.exit(bool(fails))
