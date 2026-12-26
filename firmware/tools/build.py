#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Builds the rt95-open front-panel firmware as a patch over your own copy of Retevis LCD V1.41.

    python3 tools/build.py STOCK_DIR OUT_DIR [--scene N] [--pc N] [--tune N]

STOCK_DIR holds the three stock front-panel files (.CDD, .CDI, .spi), loose or in the zips Retevis serves. The output is
a patch in the `retevis-rt95-firmware` format 1 that Codeplug Studio's flasher reads. No Retevis code is in the patch.
The radio has room for one start-up scene, one PC picture and one start-up tune. SCENES, PCVIEWS and TUNES below list them;
without the options it is the first scene, Waves and the three notes."""
import hashlib, io, json, pathlib, struct, subprocess, sys, zipfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = '0.7.0'
BASE, END = 0x08002000, 0x08020000
STOCK = {'.CDD': ('50c00fc44b3122e54e9e6ea7273519df1b1d05f136d5313120e10d7eb5b03b84', 105628),
         '.CDI': ('a8970f8d6327630569426936465fa40a6734fa0cf91d2f84d21354e7b5ad2b4a', 278),
         '.spi': ('29f97d17af27624d43ed192dc54ed36ed41b852f684a4fc16391e483fbf90164', 10)}
SCENES = ['Morse, waves and satellite', 'Fade', 'Spectrum', 'Scope', 'Sweep line', 'Counter', 'Dial', 'Waves', 'Morse', 'Satellite']
PCVIEWS = {1: 'Cable', 2: 'Waves', 3: 'Memory map', 4: 'Arrows', 5: 'Bits', 6: 'Callsign'}
TUNES = ['Three rising notes', 'Two quick beeps', 'A burst of six', 'A beep for each letter', "The radio's own chime"]
LETTERS = (0, 4, 5, 8, 9)       # the scenes that light the letters one by one: only they can have tune 3
# Call sites: address -> our function. Each is one 4-byte BL in the stock image, checked to call `was` before it is changed
CALLS = [
    (0x08016012, 'x_boot', 0x080142CC), (0x08013E98, 'x_loop', 0x080126F4),
    (0x08003B8E, 'x_step', 0x08016CDC), (0x08003C16, 'x_step', 0x08016CDC), (0x08003C40, 'x_step', 0x08016CDC),
    (0x08003BA2, 'x_scan', 0x080114E4), (0x08003C56, 'x_scan', 0x080114E4),
    (0x08002750, 'x_scankey', 0x08006398), (0x080090F4, 'x_stop', 0x08006398), (0x0801452A, 'x_stop', 0x08006398),
    (0x08002F02, 'x_sweepkey', 0x08005F10), (0x0800368C, 'x_press', 0x08012FA8), (0x0801603A, 'x_chime', 0x08003968), (0x0800343E, 'x_tune', 0x080066B0),
    (0x08002F52, 'x_txcall', 0x08011E24), (0x08009158, 'x_txkey', 0x08011E24), (0x0801458C, 'x_txvox', 0x08011E24),
    (0x08013EF8, 'x_redraw', 0x0800AC90), (0x0800AD0C, 'x_clear', 0x080099E0), (0x080120B0, 'x_off', 0x0800AC90), (0x08012134, 'x_off', 0x0800AC90), (0x0800E4EE, 'x_vchar', 0x0800D8B8),
    (0x0800B368, 'x_arrow', 0x0800DD14), (0x0800B384, 'x_arrow', 0x0800DD14), (0x0800B314, 'x_exit', 0x0800DC08), (0x0800AED4, 'x_splash', 0x0800E314)]
# Stock routines replaced whole: a jump over their first instructions, which our code repeats when the classic look is chosen
JUMPS = [(0x0800D2C4, 'x_fill', '2de9f047'), (0x0800D3D8, 'x_char', '2de9f04f'), (0x08006F20, 'x_width', '70b50246'), (0x08007908, 'x_lead', '10b50346'), (0x08011FE0, 'x_ask', '10b50446'), (0x08003968, 'x_beep', '10b50624')]
# The zone hook needs the direction, which the stock caller keeps in r4: a small thunk moves it to r0
THUNK = (0x08006484, 0x08012D4C)
# String-table entries now pointing at our labels in RAM: (address, stock value, offset in state_t)
WORDS = [(0x0801AECC, 0x0801BA30, 0), (0x0801AE3C, 0x0801BA30, 8), (0x0801AF14, 0x0801B9FC, 12)]
# Other words: FUNC MENU gets five more items
PLAIN = [(0x080173EC, 0x000F1705, 0x000F1C05)]
STATE = 0x20004600
# Byte ranges that the patch format by MM9PDY (Codeplug Studio) does not allow to change (file offsets, end exclusive)
PROTECTED = [(0x0000, 0x0008), (0x2F1C, 0x3018), (0x150EE, 0x150F2), (0x15360, 0x15367), (0x3074, 0x3078), (0x1522D, 0x15234),
             (0x15234, 0x15238), (0x9108, 0x910C), (0x13058, 0x13C20), (0x15216, 0x1521E), (0x11E72, 0x11E76)]

# Inside stock's character routine (0x0800D3D8 to 0x0800D8B8), dead once JUMPS has replaced its first instruction
DEAD = 0x0800D3E0

def bl(src, dst):
    o = dst - (src + 4)
    assert -(1 << 24) <= o < (1 << 24) and not o & 1
    s = (o >> 24) & 1; i1 = (o >> 23) & 1; i2 = (o >> 22) & 1
    return struct.pack('<HH', 0xF000 | s << 10 | (o >> 12) & 0x3FF, 0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | (o >> 1) & 0x7FF)

def bw(src, dst):
    o = dst - (src + 4)
    assert -(1 << 24) <= o < (1 << 24) and not o & 1 and not src & 1
    s = (o >> 24) & 1; i1 = (o >> 23) & 1; i2 = (o >> 22) & 1
    return struct.pack('<HH', 0xF000 | s << 10 | (o >> 12) & 0x3FF, 0x9000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | (o >> 1) & 0x7FF)

def load_stock(d):
    found = {}
    def look(name, b):
        for k, (h, n) in STOCK.items():
            if len(b) == n and hashlib.sha256(b).hexdigest() == h: found[k] = b
    for p in sorted(pathlib.Path(d).iterdir()):
        if not p.is_file() or p.stat().st_size > 20_000_000: continue
        b = p.read_bytes()
        if b[:2] == b'PK':
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                for i in z.infolist():
                    if i.file_size <= 200_000: look(i.filename, z.read(i))
        else: look(p.name, b)
    miss = [k for k in STOCK if k not in found]
    if miss: sys.exit('Not the genuine LCD V1.41 files, or some are missing: ' + ', '.join(miss))
    return found

# Optimizations that make this code larger, off, and equal ends of branches merged from two instructions on
SMALLER = [a for o in ('-disable-machine-licm', '-disable-lsr', '-csuses-threshold=0', '-enable-shrink-wrap-region-split=false', '-disable-block-placement', '-tail-merge-size=2', '-machine-sink-split=false') for a in ('-mllvm', o)]

# Some choices fit only with another set, so these are tried in turn: what to leave out, what to add
OTHERS = [((), ('-tail-merge-size=1',)), ((), ()), (('-machine-sink-split=false',), ()), (('-machine-sink-split=false',), ('-tail-merge-size=1',))]

def compile_core(out, pick=(0, 2, 0), other=0):
    out.mkdir(parents=True, exist_ok=True); fw = ROOT / 'fw'
    cc = ['clang', '--target=thumbv7em-none-eabi', '-mcpu=cortex-m4', '-mfloat-abi=soft', '-Oz', '-flto', '-fomit-frame-pointer', '-ffreestanding', '-fno-builtin',
          '-fno-jump-tables', '-mno-unaligned-access', '-Wall', '-Wextra', '-Werror', '-ffunction-sections'] + ['-D%s=%d' % x for x in zip(('SCENE', 'PCVIEW', 'TUNE'), pick)]
    objs = []
    for f in ('x95.c', 'ui.c', 'sweep.c', 'sound.c', 'head.c'): o = out / (f + '.o'); subprocess.run(cc + ['-c', str(fw / f), '-o', str(o)], check=True); objs.append(str(o))
    less, more = OTHERS[other]; flags = [a for o in [*SMALLER[1::2], *more] if o not in less for a in ('-mllvm', o)]
    names = sorted({c[1] for c in CALLS} | {j[1] for j in JUMPS} | {'x_zone'})
    elf = out / 'head.elf'
    subprocess.run(['ld.lld', '-T', str(fw / 'head.ld'), '-O2', '--gc-sections', *flags] + [a for n in names for a in ('-u', n)] + ['-o', str(elf)] + objs, check=True)
    oc = next(t for t in ('llvm-objcopy', 'llvm-objcopy-18') if subprocess.run(['which', t], capture_output=True).returncode == 0)
    for sec in ('text', 'dead'): subprocess.run([oc, '-O', 'binary', '-j', '.' + sec, str(elf), str(out / (sec + '.bin'))], check=True)
    nm = subprocess.run([oc.replace('objcopy', 'nm'), str(elf)], capture_output=True, text=True, check=True).stdout
    return (out / 'text.bin').read_bytes(), (out / 'dead.bin').read_bytes(), {l.split()[2]: int(l.split()[0], 16) for l in nm.splitlines()}

def build(stock, out, pick=(0, 2, 0)):
    cdd = stock['.CDD']
    for other in range(len(OTHERS)):
        code, dead, sym = compile_core(out / 'obj', pick, other)
        if BASE + len(cdd) + len(code) + 8 <= END: break
    thunk = BASE + len(cdd) + len(code)
    code += struct.pack('<H', 0x4620)                                          # mov r0, r4
    code += bw(thunk + 2, sym['x_zone'])
    code += b'\0' * (-len(code) % 4)
    hooks = []
    for at, name, was in CALLS + [(THUNK[0], None, THUNK[1])]:
        off = at - BASE
        assert cdd[off:off + 4] == bl(at, was), 'call at %#x is not the stock one' % at
        hooks.append((off, cdd[off:off + 4], bl(at, thunk if name is None else sym[name])))
    for at, name, was in JUMPS:
        off = at - BASE
        assert cdd[off:off + 4].hex() == was, 'routine at %#x is not the stock one' % at
        hooks.append((off, cdd[off:off + 4], bw(at, sym[name])))
    for at, was, field in WORDS:
        off = at - BASE
        assert struct.unpack_from('<I', cdd, off)[0] == was, 'table word at %#x' % at
        hooks.append((off, cdd[off:off + 4], struct.pack('<I', STATE + field)))
    for at, was, now in PLAIN:
        off = at - BASE
        assert struct.unpack_from('<I', cdd, off)[0] == was, 'table word at %#x' % at
        hooks.append((off, cdd[off:off + 4], struct.pack('<I', now)))
    for i in range(0, len(dead), 32):                                         # a hook is at most 32 bytes
        off = DEAD - BASE + i; hooks.append((off, cdd[off:off + len(dead[i:i + 32])], dead[i:i + 32]))
    hooks.sort(); assert all(a[0] + len(a[1]) <= b[0] for a, b in zip(hooks, hooks[1:]))
    img = bytearray(cdd)
    for off, old, new in hooks:
        assert not any(off < e and off + len(old) > s for s, e in PROTECTED), 'hook in a protected range'
        img[off:off + len(old)] = new
    img += code
    if len(img) > END - BASE: sys.exit('%d bytes too long' % (len(img) - END + BASE))
    assert sum(len(h[1]) for h in hooks) <= 256
    res = {'.CDD': bytes(img)}
    for k, at in (('.CDI', 0x104), ('.spi', 2)):
        b = bytearray(stock[k]); struct.pack_into('<I', b, at, len(img)); res[k] = bytes(b)
    h = lambda d: {k: {'sha256': hashlib.sha256(b).hexdigest(), 'size': len(b)} for k, b in d.items()}
    patch = {'format': 1, 'name': 'retevis-rt95-firmware', 'version': 'rt95-open-' + VERSION, 'stock': h(stock), 'result': h(res),
             'append': {'offset': len(cdd), 'hex': code.hex()},
             'hooks': [{'offset': o, 'original': a.hex(), 'hex': b.hex()} for o, a, b in hooks]}
    return res, patch, sym

if __name__ == '__main__':
    pick = [0, 2, 0]
    for i, o in enumerate(('--scene', '--pc', '--tune')):
        if o in sys.argv: k = sys.argv.index(o); pick[i] = int(sys.argv[k + 1]); del sys.argv[k:k + 2]
    if len(sys.argv) != 3 or not (0 <= pick[0] < len(SCENES) and pick[1] in PCVIEWS and 0 <= pick[2] < len(TUNES)) or (pick[2] == 3 and pick[0] not in LETTERS): sys.exit(__doc__)
    out = pathlib.Path(sys.argv[2]); stock = load_stock(sys.argv[1])
    res, patch, sym = build(stock, out, tuple(pick))
    p = out / ('rt95-open-%s.patch.json' % VERSION); p.write_text(json.dumps(patch, indent=1) + '\n')
    (out / 'obj' / 'patched.CDD').write_bytes(res['.CDD']); (out / 'obj' / 'symbols.json').write_text(json.dumps(sym))
    print('%s: %d bytes of new code, %d hooks, image %d of %d bytes' % (p, len(res['.CDD']) - len(stock['.CDD']), len(patch['hooks']), len(res['.CDD']), END - BASE))
