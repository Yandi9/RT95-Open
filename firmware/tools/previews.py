# SPDX-License-Identifier: MIT
"""Records the start-up scenes and PC pictures from the emulated radio, for the flashing app's previews.
Usage: previews.py BUILDS_DIR CONFIGURED.img OUT_DIR   (BUILDS_DIR has SCENE_PC_TUNE/obj/patched.CDD)
Writes scene_N.raw and pc_N_read.raw / pc_N_write.raw: pictures of 160 x 128 RGB565 (little endian), row by row, 25 a second,
and events.json: {"scene": {"tune": [[milliseconds, sound number], ...]}}."""
import sys, pathlib, json, os, subprocess
if len(sys.argv) == 6:                              # one build, in a process of its own: the emulator loads the symbols once
    H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [str(H / 'tests')]
    from emu import *
    b, cf, out, what = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4]; k = b.name.split('_')
    cfg = bytearray(open(cf, 'rb').read()[:0x32A0]); cfg[0x1980:0x1987] = b'N0CALL '; cfg[0x3200] = cfg[0x3200] & 0xF8 | 3; cfg[0x3203] = 0
    h = Head((b / 'obj' / 'patched.CDD').read_bytes(), bytes(cfg)); scr = lambda: h.r8(0x20000114)
    grab = lambda: b"".join(bytes((h.lcd[i + 1], h.lcd[i])) for i in range(0, len(h.lcd), 2))
    if what == 'scene':
        t = []; h.u.hook_add(UC_HOOK_CODE, lambda *a: t or t.append(h.ticks), begin=SYMS['x_chime'] & ~1, end=SYMS['x_chime'] & ~1)
        h.watch_text(); h.run(until=lambda: bool(t), limit=400000); frames = []
        while not h.text(4) and len(frames) < 300: h.run(ticks=8); frames.append(grab())
        frames.pop()                                # that one is the channel screen already
        if k[2] == '0': (out / ('scene_%s.raw' % k[0])).write_bytes(b''.join(frames))
        ev = [[(a - t[0]) * 5, n] for a, n, v in h.main.sounds if v]; print(json.dumps(ev))
    else:
        h.boot(); h.run(ticks=420); ee = bytes(h.main.ee)
        def talk(m, n): p = len(h.pc_out); h.pc_rx.extend(m); h.run(until=lambda: len(h.pc_out) - p >= n, limit=16000); return bytes(h.pc_out[p:p + n])
        talk(b'PROGRAM', 3); talk(b'\x02', 16)
        for w in ('read', 'write'):                 # 5 seconds for the whole memory: 125 pictures, every sixth or so block
            frames = []
            for i in range(125):
                at = i * 0x3290 // 124 // 16 * 16
                if w == 'read': talk(struct.pack('>BHB', 0x52, at, 16), 22)
                else: body = struct.pack('>HB', at, 16) + ee[at:at + 16]; talk(b'\x57' + body + bytes([sum(body) & 255, 6]), 1)
                h.run(ticks=14); frames.append(grab())
            (out / ('pc_%s_%s.raw' % (k[1], w))).write_bytes(b''.join(frames))
    sys.exit()
if len(sys.argv) != 4: sys.exit(__doc__)
from concurrent.futures import ThreadPoolExecutor
B, C, O = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3]); O.mkdir(parents=True, exist_ok=True)
def one(j): name, what = j; r = subprocess.run([sys.executable, __file__, str(B / name), C, str(O), what, '-'], capture_output=True, text=True, env={**os.environ, 'RT95_BUILD': str(B / name)}); assert r.returncode == 0, r.stderr[-900:]; return j, r.stdout
jobs = [(p.name, 'scene') for p in sorted(B.glob('*_2_*')) if p.is_dir()] + [('0_%d_0' % i, 'pc') for i in range(1, 7)]; ev = {}
with ThreadPoolExecutor(2) as ex:
    for (name, what), o in ex.map(one, jobs):
        if what == 'scene': s, _, t = name.split('_'); ev.setdefault(s, {})[t] = json.loads(o)
(O / 'events.json').write_text(json.dumps(ev)); print({s: {t: len(x) for t, x in v.items()} for s, v in ev.items()})
