#!/usr/bin/env python3
"""Makes the font files the window uses. Only needed to change them.

    npm pack @fontsource/oxanium @fontsource-variable/archivo      (unpack each into DIR/oxanium, DIR/archivo)
    make_fonts.py DIR

Oxanium (headlines) is used as it is. Archivo (labels and text) is one width, 112.5, taken out of the variable font.
All are under the SIL Open Font License 1.1; see the OFL files here. Needs fonttools and brotli.
"""
import pathlib
import sys

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

src, out = pathlib.Path(sys.argv[1]), pathlib.Path(__file__).resolve().parent


def save(f, family, weight, name):
    f.flavor = None
    f['OS/2'].usWeightClass = weight
    f['OS/2'].usWidthClass = 5  # one width in the family, so nothing has to ask for it
    f['OS/2'].fsSelection = f['OS/2'].fsSelection & ~0x61 | (0x20 if weight == 700 else 0x40)
    f['head'].macStyle = 1 if weight == 700 else 0
    # Only name IDs 1 and 2: with 16 and 17 left over, the weights end up in different families.
    for i in (16, 17, 21, 22, 25):
        f['name'].removeNames(nameID=i)
    style = {400: 'Regular', 500: 'Medium', 600: 'SemiBold', 700: 'Bold'}[weight]
    for i, s in ((1, family), (2, style), (3, f'{family} {style} RT95'), (4, f'{family} {style}'), (6, f'{family.replace(" ", "")}-{style}')):
        f['name'].removeNames(nameID=i)
        f['name'].setName(s, i, 3, 1, 0x409)
    f.save(out / name)
    print(name, (out / name).stat().st_size)


for w in (500, 700):
    save(TTFont(src / f'oxanium/files/oxanium-latin-{w}-normal.woff2'), 'Oxanium', w, f'Oxanium-{w}.ttf')
for real, w in ((450, 400), (700, 700)):
    f = instantiateVariableFont(TTFont(src / 'archivo/files/archivo-latin-wdth-normal.woff2'), {'wght': real, 'wdth': 112.5})
    save(f, 'Archivo SemiExpanded', w, f'ArchivoSemiExpanded-{w}.ttf')
