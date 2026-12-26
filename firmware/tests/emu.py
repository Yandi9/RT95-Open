# SPDX-License-Identifier: MIT
"""Emulates the RT95 front panel CPU (Nations N32G43x, Cortex-M4) running a real LCD V1.41 image, stock or patched, with a simulated RF
board behind USART3 (its memory chip filled from a CHIRP image), the LCD, the keys and the mic-jack serial line."""
import os, struct, collections, json, pathlib
from unicorn import *
from unicorn.arm_const import *

F, SRAM = 0x08000000, 0x20000000
GPIOB = 0x40010C00
KEYS = {'P1': 4, 'FUNC': 5, 'P4': 6, 'P6': 8, 'PUSH': 14}

# Our own rectangle routine, drawn in one go like the stock one. Without it the emulator only runs slower
_sym = pathlib.Path(os.environ.get('RT95_BUILD', pathlib.Path(__file__).resolve().parent.parent / 'build')) / 'obj' / 'symbols.json'      # of the build that is tested
SYMS = json.loads(_sym.read_text()) if _sym.exists() else {}
PAINT = SYMS.get('x_paint')

class Main:
    """The RF board, as MAIN V1.61 answers on the inter-board link."""
    def __init__(s, img):
        s.ee = bytearray(b'\xff' * 0x8000); s.ee[:len(img)] = img
        s.ident = b'RT95-P\0' + bytes([1, 0x11, 1, 0x11, 1, 0x11, img[0x326D], 0])
        s.ee[0x3B00:0x3B0B] = b'RT95-P\0V100'; s.ee[0x3B0B:0x3B11] = bytes([1, 0x11, 1, 0x11, img[0x326D], 0])
        s.rx = bytearray(); s.out = collections.deque(); s.eewrites = []; s.log = []; s.status = bytearray(8); s.a6 = bytearray(20)
        s.air = None; s.now = lambda: 0; s.flags = bytes(8); s.sounds = []; s.deaf = None; s.keyed = []; s.tuned = s.toned = 0
        s.reload(); s.mute = False
    def reload(s):
        e = s.ee
        s.set = bytearray(e[0x3200:0x3220]); s.mr = [bytearray(e[0x3260:0x3262]), bytearray(e[0x3267:0x3269])]
        s.occ = bytearray(e[0x1940:0x1959]); s.scan = bytearray(e[0x1960:0x1979]); s.ram = [s.rec(0), s.rec(1)]
    def rec(s, side):
        ch, fl = s.mr[side]
        a = 0x1900 + 0x20 * side if fl & 1 else ch * 32
        return bytes(s.ee[a:a + 32]) + b'\0'
    # What the aerial hears, for the sweep tests. air: list of dicts f (10 Hz), level, tone (None, ('ct', index) or ('dcs', code)), on (a
    # function of the tick, or absent). Delays as in MAIN V1.61: strength is measured only with the squelch open or the 'measure' flag
    # set, the squelch decides 40 ms after tuning and three looks 10 ms apart, a tone after five
    def hear(s):
        r = s.ram[s.set[0x0B]]; f = int(r[:4].hex()); t = s.now(); sig = [a for a in s.air if abs(a['f'] - f) < 600 and ('on' not in a or a['on'](t))]
        a = max(sig, key=lambda a: a['level']) if sig else None; since = t - s.tuned; b = 0; lv = 0
        if a and since >= 14 and a['level'] >= 2: b |= 0x02
        if a and r[0x14] == 1 and b and t - max(s.toned, s.tuned) >= 34:
            kind = r[0x0B] >> 2 & 3; code = r[0x0E] | r[0x0F] << 8
            if a['tone'] == (('ct', r[0x0C]) if kind == 1 else ('dcs', code) if kind == 2 else 0): b |= 0x04
        if b & 2 and (r[0x14] != 1 or b & 4): b |= 0x10
        if a and since >= 6 and (s.flags[2] & 1 or b & 2): lv = a['level']
        s.status[2] = s.status[2] & 0xE9 | b; s.status[7] = lv
    def frame(s, cmd, data):
        b = bytes([cmd]) + bytes(data); s.out.append(b'\xee\x01' + b + bytes([(1 + sum(b)) & 255]) + b'\x45\x01\xfe')
    def byte(s, b):
        if s.mute: return
        if not s.rx and b != 0xEE:
            return                                     # 06 / 0A acknowledgements
        s.rx.append(b)
        if len(s.rx) >= 7 and s.rx[-3:] == b'\x45\x01\xfe' and s.rx[1] == 1 and (sum(s.rx[1:-4]) & 255) == s.rx[-4]:
            f = bytes(s.rx[2:-4]); s.rx.clear(); s.handle(f[0], f[1:])
        elif len(s.rx) > 140: s.rx.clear()
    def write(s, a, d): s.eewrites.append((a, bytes(d))); s.ee[a:a + len(d)] = d
    def handle(s, c, d):
        if s.deaf and s.deaf(c): return                 # too busy to answer
        s.log.append((c, d)); ack = b'\x06'; e = s.ee
        if c != 0xA6: s.out.append(ack)
        if c == 0x8C:
            q = d[0]
            if q in (0x89, 0x8A): s.frame(q, s.ram[q - 0x89])
            elif q == 0x8D: s.frame(q, s.set)
            elif q == 0x8E: s.frame(q, e[0x3240:0x3246])
            elif q == 0x8F: s.frame(q, e[0x1980:0x1987])
            elif q == 0x90: s.frame(q, s.mr[0])
            elif q == 0x91: s.frame(q, s.mr[1])
            elif q == 0x92: s.frame(q, s.occ)
            elif q == 0x93: s.frame(q, s.scan)
            elif q == 0x94: s.frame(q, e[0x3250:0x325C])
            elif q == 0x97: s.frame(q, e[0x326E:0x3270])
            elif q == 0x98:
                i = d[1]; a = 0x1A90 + 16 * (i - 16) if i >= 16 else 0x1990 + 16 * i
                s.frame(q, bytes(e[a:a + 16]) + bytes([i]))
            elif q == 0x99: s.frame(q, e[0x1AD0:0x1ADC])
            elif q == 0x9A: s.frame(q, e[0x1C40:0x1C56])
            elif q == 0x9B: s.frame(q, e[0x30E0:0x30ED])
            elif q == 0x9C: s.frame(q, bytes(18))
            elif q == 0x9D: s.hear() if s.air is not None else 0; s.frame(q, s.status)
            elif q == 0xA5: s.frame(q, s.ident)
            elif q == 0xA4: s.frame(q, b'\0')
            elif q == 0xA3: s.frame(q, b'\1')
            elif q in (0x9E, 0xA0): s.frame(q, bytes(19))
            elif q in (0x9F, 0xA1): s.frame(q, bytes(20))
        elif c == 0x8D: s.set[:] = d[:32]; s.write(0x3200, d[:32])
        elif c in (0x89, 0x8A):                        # a record: bit 0 tune, bit 1 do not save, bit 2 tones only
            i = c - 0x89; s.ram[i] = bytes(d[:32]) + b'\0'; fl = d[32]
            if not fl & 2 and s.mr[i][1] & 1: s.write(0x1900 + 0x20 * i, d[:32])
            if fl & 1: s.tuned = s.now()
            if fl & 4: s.toned = s.now()
        elif c == 0x9D:
            s.flags = bytes(d[:8])
            if d[1]: s.keyed.append((s.now(), int(s.ram[s.set[0x0B]][:4].hex())))      # transmitter on
        elif c in (0x90, 0x91):
            i = c - 0x90; same = s.mr[i][0] == d[0] and (s.mr[i][1] ^ d[1]) & 1 == 0; s.mr[i][:] = bytes([d[0], d[1] & 0xFB])
            if not same: s.ram[i] = s.rec(i); s.tuned = s.now(); s.frame(0x89 + i, s.ram[i])       # MAIN ignores a channel it is already on
        elif c == 0x95: s.scan[d[0] >> 3] = d[1]; s.write(0x1960 + (d[0] >> 3), d[1:2])
        elif c == 0x96: s.occ[d[0] >> 3] = d[1]; s.write(0x1940 + (d[0] >> 3), d[1:2])
        elif c == 0xA2: s.sounds.append((s.now(), d[0], s.set[0] & 7))     # which sound, and the volume it is played at
        elif c == 0xA3: pass
        elif c == 0xA4: s.frame(c, b'\x01')
        elif c == 0xA5: s.frame(c, s.ident)
        elif c == 0xA6:
            s.a6[:] = d[:20]; a = d[2] | d[3] << 8; s.out.append(ack)
            if d[0] == 3: s.a6[4:20] = e[a:a + 16]; s.frame(c, s.a6)
            elif d[0] == 4: s.write(a, d[4:20])
            elif d[0] == 1: s.reload()

class Head:
    def __init__(s, image, img, tick=150000, paint=PAINT):
        s.main = Main(img); s.main.now = lambda: s.ticks; s.tickn = tick
        u = s.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        u.mem_map(0, 0x20000, UC_PROT_READ); u.mem_write(0, b'\xff' * 0x20000)       # flash alias: stock reads it before its pointers are set
        u.mem_map(F, 0x20000); u.mem_map(SRAM, 0x5000); u.mem_map(0x40000000, 0x30000); u.mem_map(0xE000E000, 0x1000); u.mem_map(0x42000000, 0x600000)
        u.hook_add(UC_HOOK_MEM_WRITE, s.bitband, begin=0x42000000, end=0x425FFFFF)
        u.mem_write(F, b'\xff' * 0x20000); u.mem_write(F + 0x2000, bytes(image)); s.vt = F + 0x2000
        # Junk in the memory the stock image never touches: our state must not depend on it being clear
        u.mem_write(0x200045E8, bytes((i * 73 + 5) & 255 for i in range(0x5000 - 0x45E8)))
        s.gpio_in = {0x40010800: 0xFFFF, GPIOB: 0xFFFF, 0x40011000: 0xFFFF, 0x40011400: 0xFFFF}
        s.lcd = bytearray(160 * 128 * 2); s.win = [0, 159, 0, 127]; s.cur = [0, 0]; s.cmd = 0; s.args = []; s.hi = None
        s.pend = set(); s.active = []; s.pc_rx = collections.deque(); s.pc_out = bytearray(); s.uart3 = collections.deque()
        s.ticks = 0; s.err = None; s.flashw = []; s.rx3 = 0; s.rx1 = 0; s.cov = None
        u.hook_add(UC_HOOK_MEM_READ, s.rd, begin=0x40000000, end=0x4002FFFF)
        u.hook_add(UC_HOOK_MEM_WRITE, s.wr, begin=0x40000000, end=0x4002FFFF)
        u.hook_add(UC_HOOK_MEM_READ, s.rd, begin=0xE000E000, end=0xE000EFFF)
        u.hook_add(UC_HOOK_MEM_WRITE, s.wr, begin=0xE000E000, end=0xE000EFFF)
        u.hook_add(UC_HOOK_INTR, s.intr)
        u.hook_add(UC_HOOK_MEM_WRITE, lambda *a: s.flashw.append(a[3]), begin=F, end=F + 0x1FFFF)
        u.hook_add(UC_HOOK_CODE, s.lcdbyte, begin=0x0800515C, end=0x0800515D)
        if image[0xB2C4:0xB2C8] == bytes.fromhex('2de9f047'): u.hook_add(UC_HOOK_CODE, s.fill, begin=0x0800D2C4, end=0x0800D2C5)
        elif paint:
            u.hook_add(UC_HOOK_CODE, s.fill, begin=paint & ~1, end=paint | 1)
        u.hook_add(UC_HOOK_CODE, s.usdelay, begin=0x08017068, end=0x08017069)
        u.hook_add(UC_HOOK_CODE, s.unmask, begin=0x08002278, end=0x08002279)           # end of the stock 'interrupts back on'
        sp, pc = struct.unpack('<II', image[:8])
        u.reg_write(UC_ARM_REG_MSP, sp); u.reg_write(UC_ARM_REG_SP, sp); s.pc = pc | 1
    r32 = lambda s, a: struct.unpack('<I', s.u.mem_read(a, 4))[0]
    r8 = lambda s, a: s.u.mem_read(a, 1)[0]
    # --- peripherals ---
    def rd(s, u, acc, a, size, v, _):
        def put(x): u.mem_write(a & ~3, struct.pack('<I', x & 0xffffffff))
        b = a & ~3
        if b in (0x40010810, 0x40010C10, 0x40011010, 0x40011410): put(s.gpio_in[b - 0x10])
        elif b == 0x40021000: put(s.r32(b) | 0x02020002 | (s.r32(b) & 0x01010001) << 1)     # RCC ready flags
        elif b == 0x40007010: s.pw ^= 2; put(s.r32(b) & ~2 | s.pw | 1)                          # regulator: goes busy, then ready
        elif b == 0x40021004: put(s.r32(b) & ~0xC | (s.r32(b) & 3) << 2)
        elif b == 0x40022000: put(s.r32(b) & ~0x100 | (s.r32(b) & 1) << 8)
        elif b == 0x40021024: put(s.r32(b) | 0xA)
        elif b == 0x40004800: put(0xC0 | (0x20 if s.rx3 else 0))
        elif b == 0x40013800: put(0xC0 | (0x20 if s.rx1 else 0))
        elif b == 0x40004804: put(s.dr3 if s.rx3 else 0); s.rx3 = 0
        elif b == 0x40013804: put(s.dr1 if s.rx1 else 0); s.rx1 = 0
        elif b == 0x40020800: put(0x1A)
        elif b == 0x40020808: put(s.r32(b) & ~0xC)                                          # converter calibrated
        elif b == 0x4002084C: put(0x0900)
        elif 0x40020850 <= b < 0x40020900: put(s.r32(b) | 0x20)                              # converter ready
        elif b == 0x40020000: put(0xFFFFFFF)
        elif b == 0xE000E010: put(s.r32(b) | 0x10000)
    def wr(s, u, acc, a, size, v, _):
        if a == 0x40004804: s.uart3.append(v & 255)
        elif a == 0x40013804: s.pc_out.append(v & 255)
        elif a == GPIOB + 0x18 and v & 4: s.rs = 1
        elif a == GPIOB + 0x28 and v & 4: s.rs = 0
        elif a == 0xE000E010 and not s.r32(a) & 1 and v & 1: s.budget = s.tickn
        elif a == 0xE000ED04 and v & 0x10000000: 
            s.pend.add(14)
            if not u.reg_read(UC_ARM_REG_BASEPRI): s.skip = u.reg_read(UC_ARM_REG_PC) & ~1; u.emu_stop()
    def bitband(s, u, acc, a, size, v, _):              # one word per peripheral bit
        b = 0x40000000 + (a - 0x42000000 >> 7 << 2); k = a >> 2 & 31; x = s.r32(b); x = x | 1 << k if v & 1 else x & ~(1 << k); u.mem_write(b, struct.pack('<I', x))
    def usdelay(s, u, a, n, _): u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)
    def unmask(s, u, a, n, _):
        if s.pend and not s.active and not u.reg_read(UC_ARM_REG_BASEPRI): u.emu_stop()
    # --- display: MIPI commands 2A/2B/2C, data/command line = PB2 ---
    def lcdbyte(s, u, a, n, _):
        b = u.reg_read(UC_ARM_REG_R0) & 255
        s.put(b, s.rs); u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)
    rs = 1
    def put(s, b, data):
        if not data:
            s.cmd = b; s.args = []; s.hi = None
            if b == 0x2C: s.cur = [s.win[0], s.win[2]]
            return
        if s.cmd in (0x2A, 0x2B):
            s.args.append(b)
            if len(s.args) == 2: s.win[2 if s.cmd == 0x2A else 0] = s.args[0] << 8 | s.args[1]     # stock's single pixels set only the start
            if len(s.args) == 4:
                lo, hi = s.args[0] << 8 | s.args[1], s.args[2] << 8 | s.args[3]
                if s.cmd == 0x2A: s.win[2:4] = [lo, hi]           # the panel is mounted sideways: 2A is y, 2B is x
                else: s.win[0:2] = [lo, hi]
        elif s.cmd == 0x2C:
            if s.hi is None: s.hi = b
            else: s.pix(s.hi, b); s.hi = None
    def pix(s, h, l):
        x, y = s.cur
        if x < 160 and y < 128: o = (y * 160 + x) * 2; s.lcd[o] = h; s.lcd[o + 1] = l
        y += 1
        if y > s.win[3]: y = s.win[2]; x += 1
        s.cur = [x, y]
    def fill(s, u, a, n, _):
        x0, y0, x1, y1 = [u.reg_read(r) & 255 for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        c = struct.unpack('<I', u.mem_read(u.reg_read(UC_ARM_REG_SP), 4))[0] & 0xFFFF
        if x0 <= x1 and y0 <= y1:
            for y, r in getattr(s, 'rows', {}).items():
                if y0 <= y <= y1: [r.pop(x) for x in [x for x in r if x0 <= x <= x1]]
            row = struct.pack('>H', c) * (min(x1, 159) - x0 + 1)
            for y in range(y0, min(y1, 127) + 1): o = (y * 160 + x0) * 2; s.lcd[o:o + len(row)] = row
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)
    # --- exceptions ---
    def intr(s, u, no, _):
        s.trap = no; u.emu_stop()
    BASE = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_LR]
    FP = [UC_ARM_REG_S0 + i for i in range(16)]
    def enter(s, exc):
        """Exception entry as the Cortex-M4 does it, with the floating-point frame when the context has used the FPU."""
        u = s.u; ctl = u.reg_read(UC_ARM_REG_CONTROL); psp = not s.active and ctl & 2; fp = ctl & 4
        sp = u.reg_read(UC_ARM_REG_SP); al = sp & 4; size = 104 if fp else 32
        sp -= size + (4 if al else 0)
        x = (u.reg_read(UC_ARM_REG_XPSR) & ~0x3FF) | 0x01000000 | (s.active[-1] if s.active else 0) | (0x200 if al else 0)
        fr = [u.reg_read(r) for r in s.BASE] + [s.pc & ~1, x]
        if fp: fr += [u.reg_read(r) for r in s.FP] + [u.reg_read(UC_ARM_REG_FPSCR), 0]
        u.mem_write(sp, struct.pack('<%dI' % len(fr), *[v & 0xffffffff for v in fr]))
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_CONTROL, ctl & ~6)
        lr = (0xFFFFFFFD if psp else 0xFFFFFFF1 if s.active else 0xFFFFFFF9) & ~(0x10 if fp else 0)
        u.reg_write(UC_ARM_REG_LR, lr); s.active.append(exc); s.pc = s.r32(s.vt + 4 * exc) | 1
        u.reg_write(UC_ARM_REG_XPSR, 0x01000000)
    def leave(s, lr):
        u = s.u; s.active.pop(); fp = not lr & 0x10; ctl = u.reg_read(UC_ARM_REG_CONTROL) & ~6
        u.reg_write(UC_ARM_REG_CONTROL, ctl | (2 if lr & 4 else 0) | (4 if fp else 0))
        sp = u.reg_read(UC_ARM_REG_SP); fr = struct.unpack('<8I', u.mem_read(sp, 32))
        if fp:
            for r, v in zip(s.FP + [UC_ARM_REG_FPSCR], struct.unpack('<17I', u.mem_read(sp + 32, 68))): u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, sp + (104 if fp else 32) + (4 if fr[7] & 0x200 else 0))
        for r, v in zip(s.BASE, fr): u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_XPSR, fr[7] & ~0x3FF); s.pc = fr[6] | 1
    def slice(s, n):
        u = s.u; s.trap = None
        try: u.emu_start(s.pc, 0xFFFFFFFF, count=n)
        except UcError as e:
            pc = u.reg_read(UC_ARM_REG_PC)
            if pc & 0xFFFFFF00 == 0xFFFFFF00: s.leave(pc | 1); return
            raise RuntimeError('fault %s at %#x lr %#x (active %s)' % (e, pc, u.reg_read(UC_ARM_REG_LR), s.active))
        s.pc = u.reg_read(UC_ARM_REG_PC) | 1
        if s.skip == s.pc & ~1: s.pc += 2                                              # the store that asked for the switch is done
        s.skip = None
        while s.trap is None and u.reg_read(UC_ARM_REG_XPSR) & 0x0600FC00:          # never stop inside an IT block
            u.emu_start(s.pc, 0xFFFFFFFF, count=1); s.pc = u.reg_read(UC_ARM_REG_PC) | 1
        if s.trap is not None:
            if s.trap == 2: s.enter(11)
            elif s.trap == 8: s.leave(u.reg_read(UC_ARM_REG_PC) | 1)
            else: raise RuntimeError('trap %d at %#x' % (s.trap, s.pc))
    def step(s):
        u = s.u
        old, s.wire = s.wire, list(s.uart3); s.uart3.clear()           # the RF board hears a byte, and can answer, only after it has gone down the wire
        for b in old: s.main.byte(b)
        if not s.active and not (u.reg_read(UC_ARM_REG_PRIMASK) & 1) and not u.reg_read(UC_ARM_REG_BASEPRI):
            if s.main.out and not s.rx3 and s.irq(39):
                f = s.main.out[0]; s.dr3 = f[0]; s.rx3 = 1
                if len(f) > 1: s.main.out[0] = f[1:]
                else: s.main.out.popleft()
                s.enter(16 + 39); s.slice(3000); return
            if s.pc_rx and not s.rx1 and s.irq(37): s.dr1 = s.pc_rx.popleft(); s.rx1 = 1; s.enter(16 + 37); s.slice(3000); return
            first = s.r8(0x20000316) == 1 and s.r32(0x2000031C) == 0      # the very first task switch comes before any tick
            if s.budget <= 0 and not first and s.r32(0xE000E010) & 3 == 3: s.budget = s.tickn; s.ticks += 1; s.enter(15); s.slice(3000); return
            if 14 in s.pend: s.pend.discard(14); s.enter(14); s.slice(3000); return
        s.slice(5000); s.budget -= 5000
        if not s.active and not s.pend and not s.main.out and not s.pc_rx and not s.uart3 and not s.wire and s.r8(0x20000316) == 1:
            t = s.r32(0x2000031C)
            if t and s.r8(t + 0x32) == 63: s.budget = 0                                 # idle task: go straight to the next tick
    budget = 0; pw = 2; skip = None; wire = ()
    def irq(s, n):
        base = 0x40004800 if n == 39 else 0x40013800
        cr1 = s.r32(base + 0xC); return cr1 & 0x2020 == 0x2020 and cr1 & 4
    def run(s, ticks=None, until=None, limit=3000000):
        t0 = s.ticks
        for _ in range(limit):
            s.step()
            if ticks is not None and s.ticks - t0 >= ticks: return True
            if until and until(): return True
        return False
    # --- test helpers ---
    def watch_text(s):
        """Keep the text our own screen code draws, by row: {top row: {x: character}}"""
        s.rows = {}
        def hit(u, a, n, _):
            x, y = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1); c = struct.unpack('<I', u.mem_read(u.reg_read(UC_ARM_REG_SP) + 4, 4))[0]
            r = s.rows.setdefault(y, {}); [r.pop(k) for k in [k for k in r if k >= x and (k < 120 or x < 120)]]; r[x] = chr(c)
        s.u.hook_add(UC_HOOK_CODE, hit, begin=SYMS['cell'] & ~1, end=SYMS['cell'] & ~1)
    def text(s, y, x0=0, x1=159): return ''.join(c for x, c in sorted(s.rows.get(y, {}).items()) if x0 <= x <= x1)
    def boot(s):
        assert s.run(until=lambda: s.r8(0x20000114) == 8, limit=400000), 'no channel screen: state %d' % s.r8(0x20000114)
        s.cut(); s.run(ticks=60)
    def cut(s):
        """Cut the start-up scene short, as a key would"""
        k = s.r8(0x2000007C); s.run(ticks=8); s.u.mem_write(0x2000007C, bytes([k ^ 0x40])); s.run(ticks=8); s.u.mem_write(0x2000007C, bytes([k]))
    def event(s, key, long=0, ticks=60):
        """Post one key event, as the stock key scanner does: E6 = key, E8 = long, then the mailbox (0x08012000)."""
        s.keyq = (key, long); s.u.mem_write(0x200000E8, bytes([long])); s.call_in_task(key); s.run(ticks=ticks)
    def call_in_task(s, key):
        q = s.r32(0x200000FC); s.run(until=lambda: not s.active and s.r8(0x20000309) == 0, limit=5000)
        s.u.mem_write(0x200000E6, bytes([key])); s.func(0x0800FC28, q, 0x200000E6)
    def func(s, addr, *args):
        """Call a stock routine from whatever thread is running, then put its registers back."""
        u = s.u; R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_XPSR]
        while s.active: s.step()
        save = [u.reg_read(r) for r in R]; pc = s.pc; me = s.r32(0x2000031C); sp = u.reg_read(UC_ARM_REG_SP)
        for r, a in zip(R, args): u.reg_write(r, a)
        u.reg_write(UC_ARM_REG_LR, 0x08001F01); u.mem_write(0x08001F00, b'\xfe\xe7'); s.pc = addr | 1
        for _ in range(200000):
            s.step()
            if not s.active and s.pc & ~1 == 0x08001F00 and s.r32(0x2000031C) == me and u.reg_read(UC_ARM_REG_SP) == sp: break
        else: raise RuntimeError('call did not return')
        res = u.reg_read(UC_ARM_REG_R0)
        for r, v in zip(R, save): u.reg_write(r, v)
        s.pc = pc; return res
    def png(s, path, scale=3):
        from PIL import Image
        im = Image.new('RGB', (160, 128)); px = im.load()
        for y in range(128):
            for x in range(160):
                o = (y * 160 + x) * 2; v = s.lcd[o] << 8 | s.lcd[o + 1]
                px[x, y] = ((v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31)
        im.resize((160 * scale, 128 * scale), 0).save(path)
