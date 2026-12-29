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
SRC = Path(sys.argv[1]) / "dist" / "data"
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


def layers_of(ref):
    """'санат/ат:стиль' -> [(мөлдірлік, пішін не дайын жол)]"""
    name, style = (ref.split(":") + ["bulk"])[:2]
    cat, icon = name.split("/")
    if cat not in CATS:
        CATS[cat] = json.loads((SRC / f"{cat}.json").read_text(encoding="utf8"))
    out = []
    for raw in re.findall(r"<path\b([^>]*?)/?>", re.sub(r"<defs>.*?</defs>", "", CATS[cat][icon][style], flags=re.S)):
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

# Мәтін ішіндегі белгі: смайликтің өз кодында біздің иконка тұрады, сондықтан мәтін белгіленіп, көшірілгенде «✅» болып қала береді.
BOX, MID = 1120 / 24, 350  # 16 dp мәтінде 18 dp; ортасы бас әріптің ортасында
FONTS = {"MarksCert": {0x2705: "active", 0x26A0: "expired", 0x274C: "stopped", 0x1F52D: "source"}, "MarksFood": {0x2705: "allowed", 0x26A0: "doubt", 0x274C: "haram"}}
for family, chars in FONTS.items():
    glyphs = {".notdef": TTGlyphPen(None).glyph()}
    for code, kind in chars.items():
        pen = TTGlyphPen(None)
        # SVG-де y төмен қарайды: айналдырғанда бағыты да ауысады, TrueType-қа керегі сол.
        for _, p, *_rest in layers_of(SPEC["status"].get(kind) or SPEC["mark"][kind]):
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
print(len(GLYPHS), "иконка")
