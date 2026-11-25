#!/usr/bin/env python3
"""Render a simple typographic cover PNG using the DigitalKhatt font (PIL+raqm)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = str(ROOT / "data" / "digitalkhatt.otf")
OUT = Path(__file__).resolve().parent / "cover.png"

W, H = 1400, 2100
BG = (12, 46, 40)        # deep madinah green
FG = (232, 214, 170)     # warm gold
SUB = (196, 186, 150)

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

# double border frame
m = 60
d.rectangle([m, m, W - m, H - m], outline=FG, width=6)
m2 = m + 28
d.rectangle([m2, m2, W - m2, H - m2], outline=FG, width=2)

def center(text, font, y, fill):
    bbox = d.textbbox((0, 0), text, font=font, direction="rtl", language="ar")
    w = bbox[2] - bbox[0]
    d.text(((W - w) / 2 - bbox[0], y), text, font=font, fill=fill,
           direction="rtl", language="ar")

f_big = ImageFont.truetype(FONT, 190)
f_sub = ImageFont.truetype(FONT, 88)
f_small = ImageFont.truetype(FONT, 54)

center("ٱلْقُرْآنُ ٱلْكَرِيم", f_big, 760, FG)
center("مُصْحَفُ ٱلْمَدِينَةِ ٱلنَّبَوِيَّة", f_sub, 1080, SUB)
center("٦٠٤ صَفْحَةً بِٱلرَّسْمِ ٱلْعُثْمَانِي", f_small, 1260, SUB)
center("بِخَطٍّ رَقْمِيٍّ مُوَلَّدٍ مِنْ خَطِّ ٱلْمَدِينَة", f_small, 1370, SUB)

img.save(OUT)
print("cover saved:", OUT, img.size)
