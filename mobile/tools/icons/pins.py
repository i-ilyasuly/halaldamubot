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
palette = (APP / "src/theme/palette.ts").read_text(encoding="utf8")
KINDS = ("active", "soon", "expired", "stopped")
PALETTE_KEY = {"active": "green", "soon": "yellow", "expired": "amber", "stopped": "red"}
SIGN = {"light": "#ffffff", "dark": "#0d110e"}  # иконканың ішіндегі таңба (✓, !, ×)
SHADOW = {"light": ".34", "dark": ".48"}
# Бейнесі мен көлеңкесі (dp): белсенділер ірі, мерзімі өткендер кішірек (картада көзге бірінші белсенділер түседі).
SIZES = {
    "active":  {"": (22, 2.6), "-on": (36, 4.0)},
    "soon":    {"": (22, 2.6), "-on": (36, 4.0)},
    "expired": {"": (16, 1.8), "-on": (32, 3.6)},
    "stopped": {"": (16, 1.8), "-on": (32, 3.6)},
}


def art(kind):
    name = re.search(rf"^  '{kind}': '([\w-]+)',$", glyphs[glyphs.index("STATUS_GLYPH"):], re.M)[1]
    return re.search(rf"^  '{name}': \[\['([^']*)'\]\],$", glyphs, re.M)[1]


def color(theme, kind):
    part = palette[palette.index(f"  {theme}: {{"):]
    key = PALETTE_KEY[kind]
    return re.search(rf"\b{key}:\s*'([^']*)'", part)[1]


def svg(kind, theme, size, blur):
    d, k, pad = art(kind), size / 20, blur * 1.5  # иконка 24-тік тордың 20 бірлігін алады
    w = size + 2 * pad
    return w, (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{w}" viewBox="0 0 {w} {w}">'
               f'<defs><filter id="s" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="{blur / 2 / k:.3f}"/></filter></defs>'
               f'<g transform="translate({w / 2} {w / 2}) scale({k}) translate(-12 -12)">'
               f'<path d="{d}" fill="#000" opacity="{SHADOW[theme]}" filter="url(#s)" transform="translate(0 {0.7 / k:.3f})"/>'
               f'<circle cx="12" cy="12" r="7.5" fill="{SIGN[theme]}"/>'
               f'<path d="{d}" fill="{color(theme, kind)}"/></g></svg>')


def save(name, w, text):
    for x in (1, 2, 3, 4):
        png = resvg_py.svg_to_bytes(svg_string=text, width=round(w * x))
        (OUT / (name + (f"@{x}x" if x > 1 else "") + ".png")).write_bytes(bytes(png))


for theme in SIGN:
    for kind in KINDS:
        for suffix, dims in SIZES[kind].items():
            save(f"pin-{kind}-{theme}{suffix}", *svg(kind, theme, *dims))
# Пайдаланушының көк нүктесінің айналасы: жинақырақ (50 dp), қасындағы мекемелерді жауып қалмайды.
save("me", 50, '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50" viewBox="0 0 50 50">'
     '<circle cx="25" cy="25" r="24" fill="#4285f4" fill-opacity=".15"/><circle cx="25" cy="25" r="23.5" fill="none" stroke="#4285f4" stroke-opacity=".42"/></svg>')
print(len(list(OUT.glob("*.png"))), "сурет")
