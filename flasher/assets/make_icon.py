#!/usr/bin/env python3
"""Draws icon.png and icon.ico: the radio's screen with an antenna, over a yellow strip. Needs pillow."""
import math
import pathlib

from PIL import Image, ImageDraw

INK, PALE, YELLOW = (38, 40, 42, 255), (236, 236, 237, 255), (220, 154, 0, 255)
OUT = pathlib.Path(__file__).resolve().parent


def icon(n):
    k = 8  # drawn larger, then made smaller
    im = Image.new('RGBA', (n * k, n * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    px = lambda v: round(v * n) * k  # whole pixels, so the edges stay sharp
    split = px(0.76)
    d.rectangle((0, 0, n * k - 1, n * k - 1), fill=INK)
    d.rectangle((0, split, n * k - 1, n * k - 1), fill=YELLOW)
    # Antenna and waves
    cx, cy = n * k / 2, split * 0.74
    line = max(k, round(n * k * 0.055))
    d.rectangle((cx - line / 2, cy, cx + line / 2 - 1, split - 1), fill=PALE)
    dot = line * 1.15
    d.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=PALE)
    for r in ((0.235, 0.405) if n >= 24 else (0.36,)):
        r *= n * k
        w = line if n >= 24 else k * 1.5
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(205, 336)]
        for x, y in pts:
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=PALE)
    return im.resize((n, n), Image.LANCZOS)


sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
all_ = [icon(n) for n in sizes]
all_[sizes.index(128)].save(OUT / 'icon.png', optimize=True)
all_[-1].save(OUT / 'icon.ico', sizes=[(n, n) for n in sizes], append_images=all_[:-1])
