#!/usr/bin/env python3
"""Collects the licences of everything that is inside RT95-Flasher.exe into assets/notices.txt.lzma. Run it when Cargo.lock changes.
Usage: pack_notices.py      (needs cargo and the downloaded sources of the crates)"""
import collections
import json
import lzma
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = 'x86_64-pc-windows-gnu'


def cargo(*a):
    return subprocess.run(['cargo', *a, '--manifest-path', str(ROOT / 'Cargo.toml')], check=True, capture_output=True, text=True).stdout


inside = {tuple(l.split()[:2]) for l in cargo('tree', '--target', TARGET, '-e', 'normal', '--prefix', 'none', '-f', '{p}').splitlines() if l.strip()}
meta = json.loads(cargo('metadata', '--format-version', '1', '--filter-platform', TARGET))
crates = sorted((p for p in meta['packages'] if (p['name'], 'v' + p['version']) in inside and p['source']), key=lambda p: p['name'])
texts, bare = collections.defaultdict(list), []
for p in crates:
    d, name = pathlib.Path(p['manifest_path']).parent, f"{p['name']} {p['version']}"
    files = [f for f in sorted(d.rglob('*')) if f.is_file() and re.match(r'(?i)(licen[cs]e|copying|notice|unlicense|copyright)', f.name) and f.suffix.lower() in ('', '.md', '.txt', '.mit', '.apache', '.zlib', '.bsd') or f.parent.name == 'LICENSES' and f.is_file()]
    got = False
    for f in files:
        t = f.read_text('utf-8', 'replace').replace('\r\n', '\n').strip()
        if t and name not in texts[t]:
            texts[t].append(name)
        got = got or bool(t)
    if not got:
        bare.append(p)
line = '=' * 78
out = ['RT95 Flasher: licences of what is inside', '', 'The app itself: MIT License, below.', '']
out += ['Fonts: Oxanium, Archivo, Barlow (SIL Open Font License 1.1, texts below).',
        'Serial port library: serialport, Mozilla Public License 2.0. Its unchanged source: https://crates.io/crates/serialport',
        'Screens: Slint, under the Slint Royalty-free Desktop, Mobile, and Web Applications License 2.0. https://slint.dev',
        'How to talk to the radio was learned from the published notes of MM9PDY (Codeplug Studio, mm9pdy-firmware). None of their text or code is inside.',
        'RT95-Open 0.7.0, the firmware patch: MIT License, its fonts SIL Open Font License 1.1.',
        'The Rust standard library: MIT or Apache-2.0. The start code of the program: mingw-w64, https://www.mingw-w64.org', '', (ROOT.parent / 'LICENSE').read_text(), '', 'All libraries:']
out += [f"  {p['name']} {p['version']}  {p['license'] or 'see below'}  {p['repository'] or ''}".rstrip() for p in crates]
apache = [p['name'] for p in bare if 'Apache-2.0' in (p['license'] or '')]
rest = [p for p in bare if p['name'] not in apache]
if apache:
    out += ['', 'These came without a licence file. They are used under the Apache License 2.0, whose text is below:', '  ' + ', '.join(apache)]
for p in rest:
    if p['license'] == 'MIT':
        texts[(ROOT.parent / 'LICENSE').read_text().split('MIT License', 1)[1].strip().replace('Copyright (c) 2026 RT95-Open contributors', 'Copyright (c) ' + (', '.join(p['authors']) or 'the authors of ' + p['name']))].append(f"{p['name']} {p['version']} (MIT License; it came without a file, so this is the standard text)")
    else:
        out += ['', f"{p['name']} came without a licence file. It is under {p['license']}: {p['repository']}"]
for f in sorted((ROOT / 'assets').glob('OFL-*.txt')):
    out += ['', line, f'Font: {f.stem[4:]}', line, '', f.read_text().strip()]
for t, names in sorted(texts.items(), key=lambda x: x[1][0].lower()):
    out += ['', line, 'For: ' + ', '.join(names), line, '', t]
text = '\n'.join(out).replace('\n', '\r\n') + '\r\n'
packed = lzma.compress(text.encode(), format=lzma.FORMAT_ALONE, filters=[dict(id=lzma.FILTER_LZMA1, preset=9 | lzma.PRESET_EXTREME, dict_size=1 << 23)])
(ROOT / 'assets/notices.txt.lzma').write_bytes(packed)
print(f'{len(crates)} libraries, {len(texts)} different texts, {len(text)} bytes, {len(packed)} packed; without a text: {[(p["name"], p["license"]) for p in bare]}')
