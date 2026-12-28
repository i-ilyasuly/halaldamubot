#!/usr/bin/env python3
"""Картадағы белгілер: мәртебе иконкасы өз түсімен, ақ (түнде қара) жиегі және жұмсақ көлеңкесі бар дайын сурет (Патша, 2026-12-28).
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
RING = {"light": "#ffffff", "dark": "#0e1110"}
#        бейнесі, жиегі, көлеңкесі (dp)
SIZES = {"": (18, 2, 2), "-on": (34, 3, 4)}


def art(kind):
    name = re.search(rf"^  '{kind}': '([\w-]+)',$", glyphs[glyphs.index("STATUS_GLYPH"):], re.M)[1]
    return re.search(rf"^  '{name}': \[\['([^']*)'\]\],$", glyphs, re.M)[1]


def color(theme, kind):
    part = status[status.index(f"  {theme}: {{"):]
    return re.search(rf"{kind}: look\('[^']*', '([^']*)'", part)[1]


def svg(kind, theme, size, ring, blur):
    d, k, pad = art(kind), size / 20, ring + blur * 1.5  # иконка 24-тік тордың 20 бірлігін алады
    w, edge = size + 2 * pad, f'stroke-width="{2 * ring / k:.3f}" stroke-linejoin="round"'
    return w, (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{w}" viewBox="0 0 {w} {w}">'
               f'<defs><filter id="s" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="{blur / 2 / k:.3f}"/></filter></defs>'
               f'<g transform="translate({w / 2} {w / 2}) scale({k}) translate(-12 -12)">'
               f'<path d="{d}" fill="#000" stroke="#000" {edge} opacity=".28" filter="url(#s)" transform="translate(0 {0.6 / k:.3f})"/>'
               f'<path d="{d}" fill="{RING[theme]}" stroke="{RING[theme]}" {edge}/><circle cx="12" cy="12" r="7.5" fill="{RING[theme]}"/>'
               f'<path d="{d}" fill="{color(theme, kind)}"/></g></svg>')


def save(name, w, text):
    for x in (1, 2, 3, 4):
        png = resvg_py.svg_to_bytes(svg_string=text, width=round(w * x))
        (OUT / (name + (f"@{x}x" if x > 1 else "") + ".png")).write_bytes(bytes(png))


for theme in RING:
    for kind in KINDS:
        for suffix, dims in SIZES.items():
            save(f"pin-{kind}-{theme}{suffix}", *svg(kind, theme, *dims))
# Пайдаланушының көк нүктесінің айналасы: көк мәртебе белгілерінің арасында өз орны бірден көзге түседі.
save("me", 72, '<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 72 72">'
     '<circle cx="36" cy="36" r="35" fill="#4285f4" fill-opacity=".16"/><circle cx="36" cy="36" r="34.5" fill="none" stroke="#4285f4" stroke-opacity=".45"/></svg>')
print(len(list(OUT.glob("*.png"))), "сурет")
