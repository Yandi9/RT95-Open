#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Makes fw/fonts.h from Barlow Semi Condensed SemiBold (SIL Open Font License 1.1). Usage: fonts.py barlow-semi-condensed-latin-600-normal.woff
Only needed to change the fonts. Needs pillow and fonttools."""
import io, pathlib, sys
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont
SS = 16
ASCII = ''.join(map(chr, range(32, 127)))
UNUSED = '"$%;<=>@[\\]^`{}~'                                    # never in the radio's texts, nor allowed in a channel name: left blank
FONTS = [  # name, cap height, characters, extra spacing
    ('NUM', 21, '0123456789-.', 0.0), ('BIG', 16, ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-./#&+:', 0.0), ('MED', 10, ASCII, 0.3), ('SMALL', 7, ASCII[:65], 0.5)]

# Symbols of our own, in places the radio's texts never use: rows from the top of the capitals down, levels 0 to 3
ICONS = {(7, '"'): ['...333333333', '...3.......3', '...3.......3', '3333.......3', '...3.......3', '...333333333', '.....33333..']}

def glyphs(ttf, cap, chars, track):
    probe = ImageFont.truetype(io.BytesIO(ttf), 1000); size = cap * SS / (-probe.getbbox('H', anchor='ls')[1] / 1000)
    f = ImageFont.truetype(io.BytesIO(ttf), round(size)); digit = max(f.getlength(c) for c in '0123456789')
    up, dn = cap + 6, 8
    for c in chars:
        same = c.isdigit() and cap != 7                        # digits all one width, so numbers do not jump about
        adv = (digit if same else f.getlength(c)) / SS + track; w = max(1, round(adv))
        im = Image.new('L', (w * SS + 8 * SS, (up + dn) * SS), 0)
        x = (w - adv) * SS / 2 + ((digit - f.getlength(c)) / 2 if same else 0) + track * SS / 2
        ImageDraw.Draw(im).text((x, up * SS), c, font=f, fill=255, anchor='ls')
        im = im.crop((0, 0, w * SS, (up + dn) * SS)).resize((w, up + dn), Image.BOX); px = im.load()
        q = [[min(3, int((px[i, j] / 255) ** 0.85 * 3 + .5)) for j in range(up + dn)] for i in range(w)]
        if c in UNUSED and (cap, c) != (10, '%'): q = [[0] * (up + dn)] * w
        if (cap, c) in ICONS:
            rows = ICONS[cap, c]; w = len(rows[0]) + 1; q = [[0] * (up - cap) + [int(r[i:i + 1].replace('.', '0') or 0) for r in rows] + [0] * dn for i in range(w)]
        yield w, q

def boxed(gs):
    """The rows that any character of the font uses, and the pixels of each character in just those"""
    used = [j for _, q in gs for col in q for j, v in enumerate(col) if v]; y0, y1 = min(used), max(used) + 1
    return y0, y1 - y0, [(w, [v for col in q for v in col[y0:y1]]) for w, q in gs]

def coded(g):
    """The pixels of a character as yes/no answers, each with what it is guessed from: is it 0? if not, is it 3? if not, is it 1?"""
    w, q = g; h = len(q) // w; col = [0] * h
    for i in range(w):
        up = over = 0                                       # the pixel above, and the one to the left of that
        for j in range(h):
            v = q[i * h + j]; left = (col[j] + 1) // 2; c = (up * 3 + left) * 3 + over; over = left; up = col[j] = v
            for k, level in enumerate((0, 3, 1)):
                yield c, k, v == level
                if v == level: break

def pack(answers, odds):
    """A range coder. fw/ui.c has the other half. The bytes after the last one may be anything"""
    low, span, n = 0, 1 << 24, 3                            # exact numbers; `n` bytes so far
    for c, k, yes in answers:
        while span < 1 << 24: low <<= 8; span <<= 8; n += 1
        b = (span >> 8) * odds[c][k]
        if yes: span = b
        else: low += b; span -= b
    for m in range(n + 1):                                  # the fewest bytes that end up inside
        s = 256 ** (n - m); v = -(-low // s)
        if (v + 1) * s <= low + span: return v.to_bytes(m, 'big')

GROUP = 8                                                  # characters coded in one go; decoding starts at the first of them

def main():
    t = TTFont(sys.argv[1]); t.flavor = None; b = io.BytesIO(); t.save(b); out = [
        '// SPDX-License-Identifier: OFL-1.1', '// Made by tools/fonts.py from Barlow Semi Condensed SemiBold, Copyright 2017 The Barlow Project Authors.',
        '// A font is the widths of its characters, the length of each group of %d, then the groups: pixels column by column,' % GROUP,
        '// range coded. UP is how far above the baseline its top row is, and ROWS how many there are.']
    boxes = {name: boxed(list(glyphs(b.getvalue(), cap, chars, track))) for name, cap, chars, track in FONTS}; sets = {name: x[2] for name, x in boxes.items()}
    n = [[[0, 0] for _ in range(3)] for _ in range(36)]
    for g in sum(sets.values(), []):
        for c, k, yes in coded(g): n[c][k][yes] += 1
    odds = [[min(255, max(1, round(256 * y / (x + y)))) if x + y else 128 for x, y in r] for r in n]
    out += ['static const u8 ODDS[36][3] = {			// of each answer, in 256ths', '\t' + ','.join('{%d,%d,%d}' % tuple(r) for r in odds) + ' };']; total = 108
    for name, cap, chars, track in FONTS:
        y0, h, gs = boxes[name]; head, data, size = [w for w, _ in gs], [], []; assert max(head) < 32 and h <= 32
        out.append('enum { UP_%s = %d, ROWS_%s = %d };' % (name, cap + 6 - y0, name, h))
        for i in range(0, len(gs), GROUP):
            p = pack([a for g in gs[i:i + GROUP] for a in coded(g)], odds); data += p; size.append(len(p)); assert len(p) < 256
        body = head + size + data; total += len(body)
        out += ['static const u8 F_%s[%d] = {' % (name, len(body))] + ['\t' + ','.join(map(str, body[i:i + 32])) + ',' for i in range(0, len(body), 32)] + ['};']
        if name == 'NUM': continue                              # its characters stand in a row in those of BIG: fw/ui.c takes them from there
        if not ASCII.startswith(chars): out.append('static const char C_%s[] = "%s";' % (name, chars))
    p = pathlib.Path(__file__).resolve().parent.parent / 'fw' / 'fonts.h'; p.write_text('\n'.join(out) + '\n'); print(p, total, 'bytes')
main()
