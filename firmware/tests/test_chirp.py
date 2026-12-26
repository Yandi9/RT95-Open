# SPDX-License-Identifier: GPL-3.0-or-later
"""CHIRP compatibility, with the real CHIRP code. Usage: test_chirp.py CHIRP_DIR IMAGE.img OUT.img"""
import sys, importlib.util, pathlib, tempfile, os, base64, json
sys.path.insert(0, sys.argv[1])
from chirp import directory, chirp_common
from chirp.settings import RadioSetting
directory.import_drivers(limit='anytone778uv')
from chirp.drivers import anytone778uv as stock
H = pathlib.Path(__file__).resolve().parent.parent
directory.enable_reregistrations()
sp = importlib.util.spec_from_file_location('rt95_open', H / 'chirp' / 'rt95_open.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
src = sys.argv[2]
class R(m.RT95Open): pass
def load(cls, f): r = cls(None); r.load_mmap(f); return r
def same(a, b): return all(getattr(a, k) == getattr(b, k) for k in ('freq', 'offset', 'duplex', 'tmode', 'rtone', 'ctone', 'dtcs', 'mode', 'power', 'skip', 'empty'))
s = load(stock.RetevisRT95vox, src); o = load(m.RT95Open, src); raw0 = bytes(s.get_mmap()[0:0x32A0])
n = [s.get_memory(i) for i in range(1, 201)]
used = [x for x in n if not x.empty]; print('channels in the image:', len(used))
assert all(same(a, o.get_memory(a.number)) and a.name == o.get_memory(a.number).name for a in n), 'plain read differs'
assert bytes(o.get_mmap()[0:0x32A0]) == raw0, 'reading must not change the image'
assert not o.names_ok() and not o.zones_ok(), 'a stock image has none of our tables'

# Long names from the comments CHIRP saved with the channels (the call sign, then "near" and the town)
extra = {}
b = open(src, 'rb').read(); i = b.find(b'\x00\xffchirp\xeeimg\x00\x01')
if i >= 0: extra = json.loads(base64.b64decode(b[i + 13:])).get('mem_extra', {})
import unicodedata
def ascii_up(t): return unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().upper()
count = 0
for x in used:
    y = o.get_memory(x.number); c = ascii_up(extra.get('%04i_comment' % x.number, '') or '')
    if ' NEAR ' in c:
        call, rest = c.split(' NEAR ', 1); long = (call + ' ' + rest.split(',')[0])[:14].rstrip()
        if len(long) > 6: y.name = long; o.set_memory(y); count += 1
print('long names set:', count)
zm = o.get_mapping_models()[0]; Z = zm.get_mappings()
for z, nm, sel in ((Z[0], 'GMRS', range(1, 23)), (Z[1], 'MURS', range(23, 28)), (Z[2], 'GMRS RPT', range(30, 57)), (Z[3], 'HAM VHF', [x.number for x in used if 57 <= x.number <= 166 and x.freq < 200e6]),
                   (Z[4], 'HAM UHF', [x.number for x in used if 57 <= x.number <= 166 and x.freq > 200e6]), (Z[5], 'SATS', range(167, 177))):
    z.set_name(nm)
    for k in sel:
        if not o.get_memory(k).empty: zm.add_memory_to_mapping(o.get_memory(k), z)
print('zones:', [(z.get_name(), len(zm.get_mapping_memories(z))) for z in Z])
g = o.get_settings()
def find(grp, name):
    for e in grp:
        if isinstance(e, RadioSetting):
            if e.get_name() == name: return e
        else:
            r = find(e, name)
            if r: return r
find(g, 'rt95open.tx').value = m.TX_POLICY[1]
o.set_settings(g); assert o.style() == 0 and o.peek(0x3203, 1) == b'\0', 'grey unless asked'
# Colours: a preset, one colour by hand, back to a preset, and nonsense refused
find(g, 'rt95open.style').value = 'Teal'; o.set_settings(g); assert o.style() == 2 and not o.cfg()[2] & m.F_COLORS and o.colors() == list(m.PRESETS[2])
g = o.get_settings(); assert str(find(g, 'rt95open.c_accent').value) == '#1FD0B8'
find(g, 'rt95open.c_accent').value = '#FF0000'; o.set_settings(g); assert o.style() == m.CUSTOM and o.colors()[4] == 0xFF0000 and [m.to565(v) for v in o.colors()][:4] == [m.to565(v) for v in m.PRESETS[2]][:4], 'one colour by hand'
o.set_settings(g); assert o.style() == m.CUSTOM
g = o.get_settings(); assert str(find(g, 'rt95open.style').value) == 'Custom' and str(find(g, 'rt95open.c_accent').value) == '#FF0000'
find(g, 'rt95open.style').value = 'Grey'; o.set_settings(g); assert o.style() == 0
g = o.get_settings(); find(g, 'rt95open.c_text').value = '#12345Z'
try: o.set_settings(g); raise SystemExit('a bad colour got through')
except m.errors.InvalidValueError: pass
g = o.get_settings(); b0 = o.cfg(); b0[2] &= ~m.F_COLORS; b0[8:24] = bytes(16); b0[31] = m.crc8(b0[:31]); o.poke(m.A_SET, b0)
import re
c = (H / 'fw' / 'ui.c').read_text(); fw = [[int(x, 16) for x in re.findall(r'RGB\(0x(\w+)\)', l)] for l in c[c.index('PRESET[CUSTOM]'):c.index('// Codes inside')].splitlines() if 'RGB(' in l]
assert fw == [list(p[:6]) for p in m.PRESETS], 'the presets in CHIRP and in the firmware must be the same'
g = o.get_settings(); find(g, 'rt95open.dwell').value = m.DWELL[2][0]; o.set_settings(g); assert o.cfg()[6] == 24; find(g, 'rt95open.dwell').value = m.DWELL[0][0]; o.set_settings(g); assert o.cfg()[6] == 0
q = o.get_memory(59); keep = q.name; q.name = 'AB~C{D} E#1'; o.set_memory(q); assert o.get_memory(59).name == 'AB C D  E#1', o.get_memory(59).name; q.name = keep; o.set_memory(q)
print('colours: all checks passed')
# The sounds share a byte with the colours: a sum, style + 10 x transfer sound + 50 without start-up sound + 100 without key beeps
from itertools import product
old = o.peek(m.A_STYLE, 1); KEYS = ('style', 'transfer_sound', 'start_sound', 'key_beep')
def shown(): return tuple(f(find(g, 'rt95open.' + k).value) for k, f in zip(KEYS, (str, str, bool, bool)))
def parts(): return o.style(), o.transfer_sound(), o.start_sound(), o.key_beep()
def meaning(v): return v % 10, v // 10 % 5, not v // 50 % 2, not v // 100 % 2
def named(p): return (m.STYLES[p[0]], m.TRANSFER[p[1]]) + p[2:]
for st, k, on, key in product(range(10), range(5), (True, False), (True, False)):
    g = o.get_settings(); want = named((st, k, on, key))
    for n1, v in zip(KEYS, want): find(g, 'rt95open.' + n1).value = v
    o.set_settings(g); assert o.peek(m.A_STYLE, 1)[0] == st + 10 * k + (0 if on else 50) + (0 if key else 100), (st, k, on, key, o.peek(m.A_STYLE, 1))
    g = o.get_settings(); assert shown() == want, (shown(), want)
# From any byte, also one that is never written (200 and up): each setting changes alone, and what is written is a proper sum
for v in range(256):
    o.poke(m.A_STYLE, bytes([v])); assert parts() == meaning(v), v
    for i, (put, choices) in enumerate(((o.set_style, range(10)), (o.set_transfer_sound, range(5)), (o.set_start_sound, (True, False)), (o.set_key_beep, (True, False)))):
        for x in choices:
            o.poke(m.A_STYLE, bytes([v])); put(x); want = list(meaning(v)); want[i] = x; assert parts() == tuple(want) and o.peek(m.A_STYLE, 1)[0] < 200, (v, i, x)
# The same on the settings page, one setting at a time
for v, (i, x) in product((0, 5, 0x5D, 199, 0xC8, 0xFF), ((0, 3), (1, 2), (1, 4), (2, True), (2, False), (3, True), (3, False))):
    o.poke(m.A_STYLE, bytes([v])); g = o.get_settings(); assert shown() == named(meaning(v)), v; o.set_settings(g); assert parts() == meaning(v), 'saving without a change'
    want = list(meaning(v)); want[i] = x; find(g, 'rt95open.' + KEYS[i]).value = named(tuple(want))[i]; o.set_settings(g); assert parts() == tuple(want), (v, i, x, parts())
assert meaning(0) == (0, 0, True, True) and all(meaning(v) == (v, 0, True, True) for v in range(10)), 'a radio set up with an older version sounds as the default'
for v in (0x5D, 199, 0xFF):
    q = load(stock.RetevisRT95vox, src); q.get_mmap()[m.A_STYLE] = bytes([v]); q.process_mmap(); q.set_settings(q.get_settings()); assert bytes(q.get_mmap()[m.A_STYLE:m.A_STYLE + 1]) == bytes([v]), 'CHIRP without the module keeps the sound settings'
w = (H / 'fw' / 'ui.c').read_text(); assert '"SCI-FI\\0BLIPS\\0SCALE\\0PACKETS\\0OFF"' in w and [x.upper() for x in m.TRANSFER] == ['SCI-FI', 'BLIPS', 'SCALE', 'PACKETS', 'OFF'], 'same choices, same order in the firmware'
b0 = o.cfg(); b0[2] &= ~m.F_COLORS; b0[8:24] = bytes(16); b0[31] = m.crc8(b0[:31]); o.poke(m.A_SET, b0); o.poke(m.A_STYLE, old); g = o.get_settings()
assert o.peek(m.A_STYLE, 1) == old
print('sounds: all checks passed')
o.set_settings(g)
out = sys.argv[3]; o.save_mmap(out)

# 1. The module reads back what it wrote
r = load(m.RT95Open, out)
assert all(r.get_memory(i).name == o.get_memory(i).name for i in range(1, 201)) and r.cfg()[3] == 1 and r.zones_ok()
# 2. Unmodified CHIRP opens the same bytes: every channel and every setting still valid, nothing lost
t = load(stock.RetevisRT95vox, out)
for a in used:
    q = t.get_memory(a.number); assert same(a, q), a.number
    assert q.name == r.get_memory(a.number).name[:6].rstrip() or q.name == a.name, (a.number, q.name)
t.get_settings()
before = bytes(t.get_mmap()[0:0x32A0])
t.set_settings(t.get_settings())
assert bytes(t.get_mmap()[0x1C80:0x28E0]) == before[0x1C80:0x28E0] and bytes(t.get_mmap()[0x30F0:0x3240]) == before[0x30F0:0x3240], 'stock CHIRP must keep our data'
# 3. A channel edited in unmodified CHIRP drops its old long name instead of showing a wrong one
e = t.get_memory(59); e.name = 'NEWONE'; t.set_memory(e); tmp = tempfile.mktemp('.img'); t.save_mmap(tmp); q = load(m.RT95Open, tmp); os.unlink(tmp)
assert q.get_memory(59).name == 'NEWONE' and q.get_memory(60).name == r.get_memory(60).name
# 4. Deleting a channel in the module clears its name and zones
e = q.get_memory(60); e2 = chirp_common.Memory(60); e2.empty = True; q.set_memory(e2); assert not q.get_mapping_models()[0].get_memory_mappings(e) and q.zones_ok()
# 5. Only the free areas changed, apart from the short names that follow the long ones
base = load(stock.RetevisRT95vox, src); base.set_settings(base.get_settings()); raw0 = bytes(base.get_mmap()[0:0x32A0])   # what stock CHIRP's own save changes
now = bytes(load(stock.RetevisRT95vox, out).get_mmap()[0:0x32A0])
diff = [a for a in range(0x32A0) if now[a] != raw0[a]]
allowed = lambda a: 0x1C80 <= a < 0x28E0 or 0x30F0 <= a < 0x3200 or 0x3220 <= a < 0x3240 or (a < 0x1900 and 24 <= a % 32 < 30)
assert all(allowed(a) for a in diff), [hex(a) for a in diff if not allowed(a)][:8]
print('bytes changed:', len(diff), '- all inside the free areas and the short-name fields'); print('CHIRP: all checks passed')
