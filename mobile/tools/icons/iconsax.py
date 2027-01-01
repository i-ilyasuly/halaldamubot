#!/usr/bin/env python3
"""Қосымшаның иконкалары. Дереккөзі: Iconsax-тың ресми пакеті (MIT, https://iconsax.io). Онда жоқ тағамдар Lucide (ISC)
сызбасынан сол Bulk түріне келтіріледі: денесі 40 %, бөлшегі толық бояу. Қай жерге қайсысы: iconsax.json.

  pip install skia-pathops fonttools
  npm pack iconsax@0.1.1 && tar xzf iconsax-0.1.1.tgz
  python tools/icons/iconsax.py package

Жазады: src/theme/glyphs.ts және assets/fonts/Marks*.ttf (мәтін ішіндегі мәртебе белгілері). Қолмен өзгертпеңіз.
Сызықтар алдын ала бояуға айналады: Android жартылай мөлдір жолдың сызығы мен бояуын бөлек салып, шетін қоюлатып жібереді."""
import json, re, sys
from pathlib import Path
import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
SPEC = json.loads((HERE / "iconsax.json").read_text(encoding="utf8"))
LUCIDE = json.loads((HERE / "lucide.json").read_text(encoding="utf8"))
LOCAL_CATALOG = HERE / "catalog"
SRC = (Path(sys.argv[1]) / "dist" / "data") if len(sys.argv) > 1 else LOCAL_CATALOG
CATS = {}
WIDTH = 1.7  # Lucide-тан келтірілгендердің сызығы: Iconsax-тың 1,5-іне көзге тең


def num(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def shape(d, evenodd=False):
    p = pathops.Path(fillType=pathops.FillType.EVEN_ODD if evenodd else pathops.FillType.WINDING)
    parse_path(d, p.getPen(glyphSet=None))
    return p


def stroked(d, width):
    p = shape(d)
    p.stroke(width, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 10)
    p.convertConicsToQuads(0.01)
    return p


def union(paths):
    out = pathops.Path()
    for p in paths:
        out = pathops.op(out, p, pathops.PathOp.UNION, fix_winding=False)
        out.convertConicsToQuads(0.01)
    return pathops.simplify(out, fix_winding=True)


def svg(path):
    pen = SVGPathPen(None, ntos=num)
    path.draw(pen)
    return pen.getCommands()


def tidy(d):
    return re.sub(r"-?\d*\.\d+", lambda m: num(float(m[0])), d)


def _cat_data(cat):
    if cat not in CATS:
        CATS[cat] = json.loads((SRC / f"{cat}.json").read_text(encoding="utf8"))
    return CATS[cat]


def _svg_for(cat, icon, style):
    entry = _cat_data(cat)[icon]
    if isinstance(entry, str):
        return entry
    return entry[style]


def layers_of(ref):
    """'санат/ат:стиль' -> [(мөлдірлік, пішін не дайын жол)]"""
    name, style = (ref.split(":") + ["bulk"])[:2]
    cat, icon = name.split("/")
    out = []
    for raw in re.findall(r"<path\b([^>]*?)/?>", re.sub(r"<defs>.*?</defs>", "", _svg_for(cat, icon, style), flags=re.S)):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', raw))
        o = round(float(a.get("opacity", 1)), 2)
        if "stroke" in a:
            parts = [stroked(a["d"], float(a.get("stroke-width", 1)))] + ([shape(a["d"])] if a.get("fill", "none") != "none" else [])
            out.append((o, union(parts)))
        else:
            out.append((o, shape(a["d"], a.get("fill-rule") == "evenodd"), None if a.get("fill-rule") == "evenodd" else tidy(a["d"])))
    return out


def bulk(name):
    s, p = SPEC["bulk"][name], LUCIDE.get(name) or SPEC["bulk"][name]["paths"]
    both = lambda d: union([shape(d), stroked(d, WIDTH)])
    body = [both(p[i]) for i in s.get("b", [])]
    top = [both(p[i]) for i in s.get("s", [])] + [stroked(p[i], WIDTH) for i in s.get("l", [])]
    top += [shape(d) if kind == "fill" else both(d) if kind == "both" else stroked(d, WIDTH) for kind, d in s.get("extra", [])]
    return [(0.4, union(body))] + ([(1.0, union(top))] if top else [])


GLYPHS = {}


def add(name, layers):
    # Қатар тұрған бірдей мөлдірліктегі қабаттар қосылмайды: Iconsax қабаттасқан жерін әдейі қоюлатады.
    GLYPHS.setdefault(name, [(o, rest[0] if rest and rest[0] else svg(p)) for o, p, *rest in layers])
    return name


def use(ref):
    if "/" not in ref:
        return add(ref, bulk(ref))
    name, style = (ref.split(":") + ["bulk"])[:2]
    return add(name.split("/")[1] + ("" if style == "bulk" else "-" + style), layers_of(ref))


ui = {k: use(v) for k, v in SPEC["ui"].items()}
row = {k: use(v) for k, v in SPEC["row"].items()}
topics = {k: use(SPEC["topic"].get(k, k)) for k in LUCIDE}
tab = {k: {s: use(f"{v}:{s}") for s in ("linear", "bulk", "bold")} for k, v in SPEC["tab"].items()}
status = {k: use(v) for k, v in SPEC["status"].items()}
think = {k: use(v) for k, v in SPEC["think"].items()}

q = lambda s: "'" + s + "'"
rows = [f"  {q(k)}: [{', '.join('[' + q(d) + ('' if o == 1 else f', {num(o)}') + ']' for o, d in v)}]," for k, v in GLYPHS.items()]
table = lambda name, m: f"export const {name} = {{\n" + "\n".join(f"  {q(k)}: {q(v)}," for k, v in m.items()) + "\n} as const;\n"
tabs = "export const TAB_GLYPH = {\n" + "\n".join(f"  {k}: {{ " + ", ".join(f"{s}: {q(n)}" for s, n in v.items()) + " }," for k, v in tab.items()) + "\n} as const;\n"
(APP / "src/theme/glyphs.ts").write_text(
    "// Iconsax 0.1.1 (MIT, https://iconsax.io) және Lucide 1.96.0 (ISC). Файлды tools/icons/iconsax.py жазады, қолмен өзгертпеңіз.\n"
    "// Әр иконка — 24×24 қабаттар: [жол, мөлдірлігі]. Аты стильсіз болса, Bulk.\n"
    "export type Layer = readonly [d: string, opacity?: number];\n"
    "const all = {\n" + "\n".join(rows) + "\n} as const;\n"
    "export type GlyphName = keyof typeof all;\n"
    "export const GLYPHS: Record<GlyphName, readonly Layer[]> = all;\n\n"
    + table("UI_GLYPH", ui) + "\n" + table("ROW_GLYPH", row) + "\n" + table("TOPIC_GLYPH", topics) + "\n" + tabs + "\n" + table("STATUS_GLYPH", status) + "\n" + table("THINK_GLYPH", think)
    + "\nexport type RowIcon = keyof typeof ROW_GLYPH;\nexport type TopicIconName = keyof typeof TOPIC_GLYPH;\nexport type StatusKind = keyof typeof STATUS_GLYPH;\nexport type ThinkKind = keyof typeof THINK_GLYPH;\n", encoding="utf8")


def _ttf_path_for(ref):
    """TTF қарпінде 1 түсті таза контур алу (bold болса — bold, Lucide болса — сызық/пішін жиынтығы)."""
    if "/" not in ref:
        s, p = SPEC["bulk"][ref], LUCIDE.get(ref) or SPEC["bulk"][ref]["paths"]
        all_lines = [stroked(d, 1.85) for d in p]
        extra = [shape(d) if kind == "fill" else stroked(d, 1.85) for kind, d in s.get("extra", [])]
        return [union(all_lines + extra)]
    name, style = (ref.split(":") + ["bold"])[:2]
    cat, icon = name.split("/")
    entry = _cat_data(cat)[icon]
    if isinstance(entry, dict) and style in entry:
        return [p for _, p, *_ in layers_of(f"{name}:{style}")]
    if isinstance(entry, dict) and "bold" in entry:
        return [p for _, p, *_ in layers_of(f"{name}:bold")]
    return [p for _, p, *_ in layers_of(f"{name}:bulk")]


# Мәтін ішіндегі белгі: смайликтің өз кодында біздің иконка тұрады, сондықтан мәтін белгіленіп, көшірілгенде смайлик болып қала береді.
BOX, MID = 1120 / 24, 350  # 16 dp мәтінде 18 dp; ортасы бас әріптің ортасында
RICH_CHARS = {
    0x1F4CD: "location/location:bold",           # 📍
    0x1F552: "time/clock:bold",                  # 🕒
    0x23F0:  "time/clock:bold",                  # ⏰
    0x1F4C5: "time/calendar:bold",               # 📅
    0x1F4DC: "content-edit/document-text-2:bold",# 📜
    0x1F4C4: "content-edit/document-text-2:bold",# 📄
    0x1F52C: "microscope",                       # 🔬
    0x1F9EA: "design-tools/glass:bold",          # 🧪
    0x1F4D6: "school-learning/book-open:bold",   # 📖
    0x1F4DA: "school-learning/book-open:bold",   # 📚
    0x1F6E1: "security/shield-tick:bold",        # 🛡
    0x1F4A1: "notifications/lamp-on:bold",       # 💡
    0x2696:  "essential/judge:bold",             # ⚖
    0x1F4DE: "call/call:bold",                   # 📞
    0x1F310: "location/global:bold",             # 🌐
    0x1F50D: "search/search-status-1:bold",      # 🔍
    0x2139:  "essential/info-circle:bold",       # ℹ
    0x1F4A7: "weather/drop:bold",                # 💧
    0x1F3EA: "shop/shop:bold",                   # 🏪
    0x1F3ED: "building/building-5:bold",         # 🏭
    0x1F37D: "essential/reserve:bold",           # 🍽
    0x2615:  "essential/coffee:bold",            # ☕
    0x1F95B: "essential/milk:bold",              # 🥛
    0x1F969: "beef",                             # 🥩
    0x1F357: "drumstick",                        # 🍗
    0x1F41F: "fish",                             # 🐟
    0x1F370: "essential/cake:bold",              # 🍰
    0x1F35E: "croissant",                        # 🍞
    0x1F354: "hamburger",                        # 🍔
    0x1F4E6: "delivery/box:bold",                # 📦
    0x1F69A: "delivery/truck:bold",              # 🚚
    0x1F3F7: "shop/barcode:bold",                # 🏷
    0x1F48A: "pill",                             # 💊
}
FONTS = {
    "MarksCert": {0x2705: "active", 0x26A0: "expired", 0x274C: "stopped", 0x1F52D: "source"},
    "MarksFood": {0x2705: "allowed", 0x26A0: "doubt", 0x274C: "haram"},
    "MarksRich": RICH_CHARS,
}
for family, chars in FONTS.items():
    glyphs = {".notdef": TTGlyphPen(None).glyph()}
    for code, kind in chars.items():
        pen = TTGlyphPen(None)
        ref = SPEC["status"].get(kind) or SPEC["mark"].get(kind) or kind
        # SVG-де y төмен қарайды: айналдырғанда бағыты да ауысады, TrueType-қа керегі сол.
        for p in _ttf_path_for(ref):
            pathops.simplify(p, fix_winding=True).draw(TransformPen(Cu2QuPen(pen, 1.0), (BOX, 0, 0, -BOX, 20, MID + 12 * BOX)))
        glyphs[f"u{code:04X}"] = pen.glyph()
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(list(glyphs))
    fb.setupCharacterMap({c: f"u{c:04X}" for c in chars})
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({g: (1160 if g != ".notdef" else 500, fb.font["glyf"][g].xMin if g != ".notdef" else 0) for g in glyphs})
    fb.setupHorizontalHeader(ascent=966, descent=-286)
    fb.setupNameTable({"familyName": family, "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=966, sTypoDescender=-286, usWinAscent=966, usWinDescent=286)
    fb.setupPost()
    fb.font["head"].created = fb.font["head"].modified = 3900000000  # қайта жасалғанда файл өзгермесін
    fb.font.recalcTimestamp = False
    fb.save(APP / f"assets/fonts/{family}.ttf")
print(len(GLYPHS), "иконка,", len(RICH_CHARS), "MarksRich таңбасы")
