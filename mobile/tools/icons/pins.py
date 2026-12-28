#!/usr/bin/env python3
"""Картадағы белгілер: мәртебе иконкасы өз түсімен, жұмсақ көлеңкесі бар дайын сурет. Ақ жиегі жоқ (Патша, 2026-12-28).
Суреті glyphs.ts-тен, түсі status.ts-тен алынады, сондықтан карточкадағы белгіден айнымайды.

  pip install resvg-py && python tools/icons/pins.py

Жазады: assets/map/pin-<мәртебе>-<light|dark>[-on].png (1–4 еселік). -on — таңдалған мекеме, үлкені."""
import re
from pathlib import Path
import resvg_py

APP = Path(__file__).resolve().parent.parent.parent
OUT = APP / "assets/map"
OUT.mkdir(exist_ok=True)
glyphs = (APP / "src/theme/glyphs.ts").read_text(encoding="utf8")
status = (APP / "src/theme/status.ts").read_text(encoding="utf8")
KINDS = ("active", "soon", "expired", "stopped")
SIGN = {"light": "#ffffff", "dark": "#0e1110"}  # иконканың ішіндегі таңба (✓, !, ×)
#        бейнесі, көлеңкесі (dp)
SIZES = {"": (20, 2.4), "-on": (36, 4)}


def art(kind):
    name = re.search(rf"^  '{kind}': '([\w-]+)',$", glyphs[glyphs.index("STATUS_GLYPH"):], re.M)[1]
    return re.search(rf"^  '{name}': \[\['([^']*)'\]\],$", glyphs, re.M)[1]


def color(theme, kind):
    part = status[status.index(f"  {theme}: {{"):]
    return re.search(rf"{kind}: look\('[^']*', '([^']*)'", part)[1]


def svg(kind, theme, size, blur):
    d, k, pad = art(kind), size / 20, blur * 1.5  # иконка 24-тік тордың 20 бірлігін алады
    w = size + 2 * pad
    return w, (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{w}" viewBox="0 0 {w} {w}">'
               f'<defs><filter id="s" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="{blur / 2 / k:.3f}"/></filter></defs>'
               f'<g transform="translate({w / 2} {w / 2}) scale({k}) translate(-12 -12)">'
               f'<path d="{d}" fill="#000" opacity=".34" filter="url(#s)" transform="translate(0 {0.7 / k:.3f})"/>'
               f'<circle cx="12" cy="12" r="7.5" fill="{SIGN[theme]}"/>'
               f'<path d="{d}" fill="{color(theme, kind)}"/></g></svg>')


def save(name, w, text):
    for x in (1, 2, 3, 4):
        png = resvg_py.svg_to_bytes(svg_string=text, width=round(w * x))
        (OUT / (name + (f"@{x}x" if x > 1 else "") + ".png")).write_bytes(bytes(png))


for theme in SIGN:
    for kind in KINDS:
        for suffix, dims in SIZES.items():
            save(f"pin-{kind}-{theme}{suffix}", *svg(kind, theme, *dims))
# Пайдаланушының көк нүктесінің айналасы: белгілердің арасында өз орны бірден көзге түседі.
save("me", 72, '<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 72 72">'
     '<circle cx="36" cy="36" r="35" fill="#4285f4" fill-opacity=".16"/><circle cx="36" cy="36" r="34.5" fill="none" stroke="#4285f4" stroke-opacity=".45"/></svg>')
print(len(list(OUT.glob("*.png"))), "сурет")
