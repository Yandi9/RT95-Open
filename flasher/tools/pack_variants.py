#!/usr/bin/env python3
"""Packs every firmware combination into one small file for the app.

    pack_variants.py BUILDS_DIR [OUT]          (OUT: assets/variants.bin)

BUILDS_DIR has SCENE_PC_TUNE/patch.json, made by rt95-open's tools/build.py. All combinations that the app offers must be there, and
all must be of the same version, for the same stock file and with the same hooks. The app takes its version label from them.

The file is one LZMA stream (.lzma, FORMAT_ALONE). In it, numbers are little endian:
  u32 length of a JSON text, then the text: {"patch": a patch without what differs, "variants": [[scene, pc, tune, length of the new code]]}
  for each variant, in that order: SHA-256 of the finished .CDD, .CDI and .spi; the new bytes of all hooks; the new code
The combinations share most of their code, so each costs about 400 bytes. src/look.rs reads it. A mistake here can only make the app
refuse: it checks each finished firmware against the three SHA-256 before it uses it.
"""
import json, lzma, pathlib, struct, sys

LETTERS = (0, 4, 5, 8, 9)  # scenes that tune 3 goes with: Look::allowed
WANTED = [(s, p, t) for s in range(10) for t in range(5) if t != 3 or s in LETTERS for p in range(1, 7)]
FILES = ('.CDD', '.CDI', '.spi')
FILTER = [dict(id=lzma.FILTER_LZMA1, preset=9 | lzma.PRESET_EXTREME, dict_size=1 << 23, lc=1, lp=1, pb=1, nice_len=273, depth=512)]


def pack(patches):
    first = patches[WANTED[0]]
    common = {k: v for k, v in first.items() if k not in ('result', 'append', 'hooks')}
    common['hooks'] = [{'offset': h['offset'], 'original': h['original']} for h in first['hooks']]
    common['append'] = {'offset': first['append']['offset']}
    index, body = [], b''
    for key in WANTED:
        p = patches[key]
        code = bytes.fromhex(p['append']['hex'])
        index.append([*key, len(code)])
        body += b''.join(bytes.fromhex(p['result'][f]['sha256']) for f in FILES)
        body += b''.join(bytes.fromhex(h['hex']) for h in p['hooks']) + code
    head = json.dumps({'patch': common, 'variants': index}, separators=(',', ':')).encode()
    return lzma.compress(struct.pack('<I', len(head)) + head + body, format=lzma.FORMAT_ALONE, filters=FILTER)


def unpack(data):
    """The same as src/look.rs does, to prove that nothing was lost"""
    raw = lzma.decompress(data, format=lzma.FORMAT_ALONE)
    n = struct.unpack_from('<I', raw)[0]
    head, at, out = json.loads(raw[4:4 + n]), 4 + n, {}

    def take(k):
        nonlocal at
        at += k
        assert at <= len(raw)
        return raw[at - k:at]
    for s, p, t, length in head['variants']:
        c = json.loads(json.dumps(head['patch']))
        sums = [take(32).hex() for _ in FILES]
        for h in c['hooks']:
            h['hex'] = take(len(h['original']) // 2).hex()
        c['append']['hex'] = take(length).hex()
        sizes = (c['append']['offset'] + length, c['stock']['.CDI']['size'], c['stock']['.spi']['size'])
        c['result'] = {f: {'sha256': x, 'size': z} for f, x, z in zip(FILES, sums, sizes)}
        out[s, p, t] = c
    assert at == len(raw)
    return out


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    src = pathlib.Path(sys.argv[1])
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'variants.bin'
    missing = ['%d_%d_%d' % k for k in WANTED if not (src / ('%d_%d_%d' % k) / 'patch.json').exists()]
    if missing:
        sys.exit('%d of %d combinations are missing: %s' % (len(missing), len(WANTED), ' '.join(missing[:20])))
    patches = {k: json.loads((src / ('%d_%d_%d' % k) / 'patch.json').read_text()) for k in WANTED}
    for what, of in (('version', lambda p: p['version']), ('stock file', lambda p: p['stock']), ('hook places', lambda p: [(h['offset'], h['original']) for h in p['hooks']])):
        if len({json.dumps(of(p)) for p in patches.values()}) != 1:
            sys.exit('The combinations do not all have the same %s. Build them all again.' % what)
    data = pack(patches)
    back = unpack(data)
    for k, p in patches.items():
        if back[k] != p:
            sys.exit('%s does not come out as it went in: not written' % (k,))
    out.write_bytes(data)
    print('%s: %d combinations of %s, %d bytes' % (out, len(patches), patches[WANTED[0]]['version'], len(data)))


main()
