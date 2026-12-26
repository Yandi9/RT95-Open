#!/usr/bin/env python3
"""Packs the recorded pictures of the radio's screen, and the times of its start-up sounds, into one small file for the app.

    pack_previews.py RAW_DIR [OUT]          (OUT: assets/previews.bin)

RAW_DIR comes from rt95-open's tools/previews.py: scene_0.raw .. scene_9.raw and pc_1_read.raw, pc_1_write.raw .. pc_6_write.raw, each
a row of pictures of 160 x 128 pixels, RGB565 little endian, row by row, 25 a second; and events.json: {"scene": {"tune":
[[milliseconds, sound number], ...]}}. A tune that is missing or empty is silent.

The file: u32 (little endian) length of the packed header, the header, then the packed recordings one after the other. Each of these is an
LZMA stream (.lzma, FORMAT_ALONE). The header is JSON: {"clips": [[name, packed length, pictures], ...], "events": as above}.
A recording, unpacked: u16 number of colours, then the colours as u16, then numbers of 1 to 3 bytes (7 bits each, the lowest first, bit 7
set when another byte follows) that go through all pixels of all pictures:
  0, n    n pixels are the same as in the picture before (before the first one: colour 0 everywhere)
  x       this pixel's colour number is the one of the picture before, XOR x
src/look.rs reads it.
"""
import json, lzma, pathlib, struct, sys
import numpy as np

W, H = 160, 128
NAMES = ['scene_%d' % i for i in range(10)] + ['pc_%d_%s' % (i, w) for i in range(1, 7) for w in ('read', 'write')]


def squeeze(data):
    size = 1 << max(12, len(data).bit_length())
    return lzma.compress(data, format=lzma.FORMAT_ALONE, filters=[dict(id=lzma.FILTER_LZMA1, preset=9 | lzma.PRESET_EXTREME, dict_size=size, lc=3, lp=0, pb=0, nice_len=273, depth=512)])


def number(n):
    o = bytearray()
    while n > 127:
        o.append(n & 127 | 128)
        n >>= 7
    o.append(n)
    return o


def pack(pictures):
    colours, index, count = np.unique(pictures, return_inverse=True, return_counts=True)
    order = np.argsort(-count, kind='stable')  # the usual colours get the small numbers
    rank = np.empty(len(colours), np.int64)
    rank[order] = np.arange(len(colours))
    flat = rank[index.reshape(-1)]
    change = flat ^ np.concatenate([np.zeros(W * H, np.int64), flat[:-W * H]])
    out = bytearray(struct.pack('<H', len(colours)) + colours[order].astype('<u2').tobytes())
    last = -1
    for i in np.flatnonzero(change).tolist() + [len(change)]:
        if i - last > 1:
            out += b'\0' + number(i - last - 1)
        if i < len(change):
            out += number(int(change[i]))
        last = i
    return squeeze(bytes(out))


def unpack(data):
    """The same as src/look.rs does, to prove that nothing was lost"""
    raw = lzma.decompress(data, format=lzma.FORMAT_ALONE)
    n = struct.unpack_from('<H', raw)[0]
    colours, at, out = np.frombuffer(raw, '<u2', n, 2), 2 + 2 * n, []

    def number():
        nonlocal at
        v = shift = 0
        while True:
            b = raw[at]
            at += 1
            v |= (b & 127) << shift
            shift += 7
            if b < 128:
                return v
    pos, moves = 0, []
    while at < len(raw):
        x = number()
        if x:
            moves.append((pos, x))
        pos += 1 if x else number()
    assert pos % (W * H) == 0
    change = np.zeros(pos, np.int64)
    if moves:
        where, what = zip(*moves)
        change[list(where)] = what
    return colours[np.bitwise_xor.accumulate(change.reshape(-1, W * H), axis=0)]


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    src = pathlib.Path(sys.argv[1])
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'previews.bin'
    missing = [n for n in [x + '.raw' for x in NAMES] + ['events.json'] if not (src / n).exists()]
    if missing:
        sys.exit('missing: ' + ' '.join(missing))
    events = {str(int(s)): {str(int(t)): [[int(a), int(n)] for a, n in e] for t, e in v.items()} for s, v in json.loads((src / 'events.json').read_text()).items()}
    known = json.loads((pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'melodies.json').read_text())
    unknown = {n for v in events.values() for e in v.values() for _, n in e if str(n) not in known}
    if unknown or set(events) - {str(i) for i in range(10)}:
        sys.exit('events.json has a scene or a sound that does not exist: %s' % (unknown or sorted(events)))
    clips, body = [], b''
    for name in NAMES:
        raw = np.fromfile(src / (name + '.raw'), '<u2')
        if not len(raw) or len(raw) % (W * H):
            sys.exit('%s.raw is not a number of whole pictures' % name)
        packed = pack(raw)
        if not np.array_equal(unpack(packed).reshape(-1), raw):
            sys.exit('%s does not come out as it went in: not written' % name)
        clips.append([name, len(packed), len(raw) // (W * H)])
        body += packed
    head = squeeze(json.dumps({'clips': clips, 'events': events}, separators=(',', ':')).encode())
    out.write_bytes(struct.pack('<I', len(head)) + head + body)
    print('%s: %d recordings, %d pictures, %d bytes' % (out, len(clips), sum(c[2] for c in clips), out.stat().st_size))
    print('  ' + ', '.join('%s %d/%d' % (n, k, b) for n, b, k in clips) + ' (pictures/bytes)')
    print('  sounds: ' + ', '.join('%s: %s' % (s, ' '.join(sorted(v))) for s, v in sorted(events.items())) + ' (scene: tunes)')


main()
