"""Ойлану жазуының әріп ендерін қаріп файлынан алып, src/thinking/metrics.ts жазады. Қаріп ауысса, қайта жүргізіледі.
Керегі: python3, fonttools.   python3 tools/thinking/widths.py assets/fonts/GoogleSans_500Medium.ttf"""
import os, sys
from fontTools.ttLib import TTFont

CHARS = ''.join(map(chr, range(0x20, 0x7f))) + 'АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюяӘҒҚҢӨҰҮҺІәғқңөұүһі«»–—…'
f = TTFont(sys.argv[1]); em = f['head'].unitsPerEm; cmap = f.getBestCmap(); hmtx = f['hmtx']; h = f['hhea']
missing = [c for c in CHARS if ord(c) not in cmap]
assert not missing, missing
table = {}
for c in CHARS:
    table.setdefault(round(hmtx[cmap[ord(c)]][0] * 1000 / em), []).append(c)
rows, line = [], ''
for w in sorted(table):
    item = "%d: '%s', " % (w, ''.join(table[w]).replace('\\', '\\\\').replace("'", "\\'"))
    if len(line) + len(item) > 150:
        rows.append(line); line = ''
    line += item
rows.append(line)
name = os.path.basename(sys.argv[1]).split('.')[0]
out = """// %s әріптерінің ені (1/1000 em). Файлды tools/thinking/widths.py жазады, қолмен өзгертпеңіз.
// Жазу белгісі әріптерді өзі орналастырады: тесік маска мен сәуленің жарығы дәл бір жерге түсуі керек.
const WIDTHS: Record<number, string> = {
%s
};

/** Қаріптің жазу сызығынан жоғары және төмен биіктігі, em. */
export const ASCENT = %.4f, DESCENT = %.4f;

const ADVANCE = new Map<string, number>();
for (const w of Object.keys(WIDTHS)) for (const ch of WIDTHS[Number(w)]) ADVANCE.set(ch, Number(w) / 1000);

/** Әріп ені, em. Кестеде жоқ таңбаға орташа ен, ал «№», «✅» сияқты кең белгілерге 1,3 em беріледі. */
export const advance = (ch: string) => ADVANCE.get(ch) ?? (ch >= '\\u2100' ? 1.3 : 0.6);
""" % (name, '\n'.join('  ' + r.rstrip() for r in rows), h.ascent / em, -h.descent / em)
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'thinking', 'metrics.ts'), 'w').write(out)
print(name, len(CHARS), 'таңба, бәрі бар')
