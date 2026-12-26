# SPDX-License-Identifier: MIT
"""Stack room left in each stock task, stock against patched. Usage: test_stack.py STOCK_DIR BUILD_DIR CONFIGURED.img"""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools')); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from emu import *
import build
stock = build.load_stock(sys.argv[1])['.CDD']; new = (pathlib.Path(sys.argv[2]) / 'obj' / 'patched.CDD').read_bytes(); cfg = open(sys.argv[3], 'rb').read()[:0x32A0]
# task priority: (name, stack top, end of the last stock variable below the stack)
T = {1: ('link', 0x20000A8C), 8: ('display', 0x2000147C), 9: ('keys', 0x20000F9C), 10: ('main loop', 0x2000125C)}
# every address the stock image refers to, to find what lies under each stack
lits = sorted({struct.unpack_from('<I', stock, i)[0] for i in range(0, len(stock) - 3, 4)} & set(range(0x20000000, 0x200045E8)))
def deepest(im):
    h = Head(im, cfg); low = {}
    def watch(u, acc, a, size, v, _):
        t = h.r32(0x2000031C)
        if t and not h.active: p = h.r8(t + 0x32); low[p] = min(low.get(p, a), a) if p in T and T[p][1] - 0x500 < a <= T[p][1] + 4 and a >= u.reg_read(UC_ARM_REG_SP) - 128 else low.get(p, T.get(p, (0, a))[1])
    if im is new: h.run(until=lambda: h.r8(0x20000114) == 8, limit=400000); h.run(ticks=900)      # the whole start-up scene
    else: h.boot()
    for p, (n, top) in T.items(): h.u.mem_write(top - 0x1C0, bytes(h.u.mem_read(top - 0x1C0, 0x1C0)))
    h.u.hook_add(UC_HOOK_MEM_WRITE, watch, begin=0x20000A00 - 0x400, end=0x20001480)
    h.run(ticks=420)
    for k, l in [(0x33, 0)] * 4 + [(0x0E, 0)] * 6 + [(0x33, 0), (8, 0)] + [(0x33, 0)] * 2 + [(0x39, 0), (0x3A, 0), (0x39, 0), (0x3A, 0), (0x32, 1), (0x33, 0), (0x31, 0), (0x33, 0), (0x26, 0)]: h.event(k, l, 90)
    h.run(ticks=2200); h.event(8, 0, 1500)                      # a long scan
    h.event(8, 0, 100); h.main.status[3] = 0x40; h.main.frame(0x9D, h.main.status); h.run(ticks=60)     # the RF board reports voice: VOX transmit
    h.main.status[3] = 0; h.main.frame(0x9D, h.main.status); h.run(ticks=60)
    for k, l in [(0x32, 1), (0x31, 0)] + [(0x34, 0)] * 4 + [(0x31, 0), (0x33, 0), (0x33, 0), (0x31, 0), (0x32, 0), (0x33, 0), (0x33, 0), (0x31, 0), (0x32, 0), (0x33, 0), (0x31, 0)] + [(0x32, 0)] * 4: h.event(k, l, 60)        # menus
    h.run(ticks=300)
    if im is new:                                               # the call sign item
        h.run(until=lambda: h.r8(0x20000114) == 8, limit=200000); h.event(0x32, 1, 60); h.event(0x31, 0, 60); [h.event(0x34, 0, 60) for _ in range(4)]
        for k in [0x31, 0x33] + [0x31] * 8: h.event(k, 0, 40)
        assert any(a == 0x1980 for a, _ in h.main.eewrites), 'call sign not saved'; h.event(0x26, 0, 60); h.event(0x26, 0, 60)
    if im is new:                                               # a spectrum, a search, a found signal and its tones
        h.run(until=lambda: h.r8(0x20000114) == 8, limit=200000)
        if not h.r8(0x200000A9 + 2 * (h.r8(0x2000148B) & 1)) & 1: h.event(1, 0, 300); h.run(until=lambda: h.r8(0x20000114) == 8, limit=200000)
        h.event(8, 1, 500); assert h.r8(0x20004B44) == 1, 'no sweep'; h.event(0x33, 0, 40); h.event(8, 0, 300); h.event(0x39, 0, 40); h.event(0x3A, 0, 200); h.event(8, 1, 200); h.event(8, 0, 40); h.main.air = [dict(f=f, level=6, tone=None) for f in range(46000000, 46600000, 500)]; h.run(ticks=1500); assert h.r8(0x20004B44 + 3) == 1, 'nothing found'; h.event(0x31, 0, 200); h.main.air = None
    if im is new:
        m = bytes(h.u.mem_read(0x20004800, 0x280)); junk = bytes((i * 73 + 5) & 255 for i in range(0x218, 0x498)); used = next(i for i in range(0x280) if m[i:i + 4] != junk[i:i + 4])
        m2 = bytes(h.u.mem_read(0x20004A80, 0x580)); j2 = bytes((i * 73 + 5) & 255 for i in range(0x498, 0xA18)); size = 0x4B44 + 232 - 0x4A80        # the screen's and the sweep's state, then the display stack growing down to them
        used2 = next(i for i in range(size, 0x580) if m2[i:i + 4] != j2[i:i + 4]) - size
        print('display stack: %d bytes, %d never touched' % (0x580 - size, used2)); assert used2 > 260
        print('main-loop stack: 640 bytes, %d never touched' % used); assert used > 200 + 60
    return low
a, b = deepest(stock), deepest(new)
for p, (n, top) in T.items():
    sw = 200                                                 # a task switch saves 200 bytes more, at any depth
    below = [x for x in lits if x < top - 64 and x < min(a[p], b[p])]
    print('%-10s top %#x  deepest: stock %3d, patched %3d bytes (+%d for a task switch); nearest stock variable %#x, %d bytes under the top' % (n, top, top - a[p], top - b[p], sw, below[-1], top - below[-1]))
assert T[10][1] - b[10] <= T[10][1] - a[10], 'the main loop must not go deeper than stock'
print('STACK: all checks passed')
