#!/usr/bin/env python3
"""Мекеме паспортын тексеріп, Google Doc-қа салатын HTML мен сурет zip-терін жасайды.

Керегі: Python 3.9+, Pillow (pip install pillow).
1-қадам, суреттерді көзбен қарау:  python3 pasport.py --парақ <мекеме.json> <суреттер қалтасы> <шығатын қалта>
   Нөмірленген суреттер парағы мен «нөмір = атауы» тізімі шығады. Әр суретті атауымен салыстыр.
2-қадам, тексеру және файл жасау:  python3 pasport.py <мекеме.json> <суреттер қалтасы> <шығатын қалта>
3-қадам, серверге жіберу:  INTAKE_URL=<адрес> python3 pasport.py --жіберу <мекеме.json> <суреттер қалтасы>
   Үзіліп қалса, қайта іске қос: түскен суреттер екінші рет жіберілмейді.
ҚАТЕ шықса, файл жасалмайды, ештеңе жіберілмейді: алдымен түзет. ЕСКЕРТУ шықса, оқып, өзің шеш.
"""
import collections, csv, hashlib, html, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
try:
    from PIL import Image, ImageDraw, ImageFont
    Image.MAX_IMAGE_PIXELS = 60_000_000
except ImportError:  # мәтінді тексеруге Pillow керек емес
    Image = None

HALAL = ['Жарамды: ҚМДБ тізімінде бар', 'Жарамды: мейрамхана сертификаты аясында', 'Жарамды сертификаты бар, тауар тізімі жарияланбаған',
         'Мерзімі өткен', 'Сертификат алмаған: ҚМДБ тізімінде жоқ', 'Анықтау керек', 'Тағам емес', 'Құрамында шошқа еті көрсетілген']
PORK = HALAL[7]  # біздің үкім емес: дүкендегі атауында не қаптамасында солай жазылған (Ш-043)
PIG = r'(?<!без )свин(?!к)|шошқа(?! етінсіз| еті жоқ)|\bpork\b'
LIVE = HALAL[:4]  # бұлардың күші сертификаттың мерзіміне байланысты: қай жазбаға қарайтыны (qmdb_id) міндетті
KIND = ['ресми', 'дүкен', 'адам түсірген']
PR = r'ең дәмді|ең үздік|теңдессіз|бірегей|№ ?1|таптырмас|керемет|мінсіз|самы[йе] (вкусн|лучш)|лучш(ий|ая|ие)|уникальн|непревзойд|идеальн|безупречн|номер один'
LIMIT = 6_200_000   # Drive-қа бір файл 7 МБ-тан аспауы керек

def ean_ok(c):
    if not re.fullmatch(r'\d{8}|\d{12,13}', c): return False
    d = [int(x) for x in c.zfill(13)]
    return (10 - sum(v * (3 if i % 2 else 1) for i, v in enumerate(d[:12])) % 10) % 10 == d[12]

def look(im):
    """Суреттің «саусақ ізі»: бірдей суреттерді табуға."""
    im = im.convert('RGBA'); im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im).convert('L')
    box = im.point(lambda v: 255 if v < 240 else 0).getbbox(); im = (im.crop(box) if box else im).resize((17, 16)); p = im.tobytes()
    return [p[r * 17 + c] > p[r * 17 + c + 1] for r in range(16) for c in range(16)]

def broken(im):
    """Жарты түскен сурет: астыңғы жағы тегіс сұр болып қалады."""
    if im.mode in ('RGBA', 'LA', 'P', 'PA'):  # мөлдір фонның астында сұр түс жасырынып тұруы мүмкін: экранда ол көрінбейді
        im = im.convert('RGBA'); im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
    im = im.convert('RGB').resize((64, 64), Image.NEAREST); b = im.tobytes(); n = 0
    for r in range(63, -1, -1):
        row = b[r * 192:r * 192 + 192]
        if max(row) - min(row) > 6 or not 118 <= row[0] <= 138: break
        n += 1
    return n >= 4

def check_text(d):
    """Мәтін бөлігі: дереккөзі, күні, мақтау сөз, мәртебе, штрих-код. -> (қателер, ескертулер)"""
    err, warn = [], []; day = lambda s: re.fullmatch(r'\d{4}-\d{2}-\d{2}|күні көрсетілмеген', s or '')
    for k in ('key', 'title', 'qmdb_ids', 'researched_at', 'researcher', 'desc_kz', 'desc_ru', 'fields', 'products', 'faq', 'conflicts', 'missing', 'photos'):
        if k not in d: err.append(f'«{k}» бөлімі жоқ')
    if err: return err, warn
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,60}', d['key']): err.append('key тек кіші латын әріптері, сан мен сызықша болады')
    if not d['qmdb_ids'] or not all(isinstance(x, int) for x in d['qmdb_ids']): err.append('qmdb_ids: ҚМДБ жазбаларының id-і (сан) жазылмаған')
    for k in ('desc_kz', 'desc_ru'):
        t = ' '.join(d[k])
        if len(t) < 200: warn.append(f'{k}: сипаттама тым қысқа ({len(t)} таңба)')
        for m in re.finditer(PR, t, re.I): err.append(f'{k}: мақтау сөз «{m[0]}»')
    owner = ' '.join(f['value'] for f in d['fields'] if 'аңды' in f['name'])
    for f in d['fields']:
        v, n = f['value'], f"{f['group']} · {f['name']}"
        if not v: err.append(f'{n}: бос. Табылмаса «табылмады» деп жаз')
        elif not v.startswith('табылмады') and not v.startswith('http'):
            if not f['source']: err.append(f'{n}: дереккөзі жоқ')
            if not day(f['date']): err.append(f'{n}: күні жоқ не қате («{f["date"]}»)')
            if f['confidence'] not in ('жоғары', 'орта', 'төмен'): err.append(f'{n}: сенім деңгейі қате')
        if re.search(r'\bЖК\b|\bИП\b', owner) and re.search(r'\b\d{12}\b', v): err.append(f'{n}: жеке кәсіпкердің ЖСН-ін жазуға болмайды')
    for p in d['products']:
        n = p['name'] or '(атауы жоқ тауар)'
        if not p['name']: err.append('тауардың атауы бос')
        if p['halal'] not in HALAL: err.append(f"{n}: халал мәртебесі тізімде жоқ («{p['halal']}»)")
        if re.search(PIG, n, re.I) and p['halal'] != PORK: err.append(f'{n}: атауында шошқа еті жазылған, мәртебесі «{PORK}» болуы керек')
        if p['halal'] in LIVE and not isinstance(p.get('qmdb_id'), int): err.append(f'{n}: qmdb_id жоқ (сертификаты қай ҚМДБ жазбасында)')
        m = re.search(PR, p['note'], re.I)
        if m: err.append(f'{n}: ескертпеде мақтау сөз «{m[0]}»')
        if p['barcode'] and not ean_ok(p['barcode']): err.append(f"{n}: штрих-код қате ({p['barcode']})")
    files = set()
    for p in d['photos']:
        n = os.path.basename(p['file'])
        if n in files: err.append(f'{n}: файл аты қайталанды')
        files.add(n)
        if p['kind'] not in KIND: err.append(f"{n}: түрі қате («{p['kind']}»)")
        if not p['source'] or not p['url']: err.append(f'{n}: дереккөзі не сілтемесі жоқ')
        if not p['use'] and not p['flag']: err.append(f'{n}: жарамайды делінген, себебі жазылмаған')
    links = d.get('photo_links') or []
    low_res = [
        (x.get('url', '') if isinstance(x, dict) else str(x))
        for x in links
        if re.search(r'(?:_w[123]\d\d_h[123]\d\d_|/[123]\d\dx[123]\d\d/|[?&](?:w|width)=[123]\d\d\b)', (x.get('url', '') if isinstance(x, dict) else str(x)), re.I)
    ]
    if low_res:
        warn.append(f'photo_links: төмен ажыратымдылықтағы сілтеме бар ({len(low_res)} дана, мысалы w300/300x300) — мүмкін болса үлкен нұсқасын (w640/600xauto) ал')
    if len(d['products']) >= 5 and len(links) + len(d['photos']) < 3:
        warn.append(f'өнім көп ({len(d["products"])}), бірақ сурет сілтемесі аз ({len(links)}) — дүкендерден (magnum.kz, shop.anvar.kz, kaspi.kz, satu.kz, 2gis) сурет бар-жоғын тексер')
    return err, warn

def find(folder, name):
    """Файл JSON-дағы жолында болмаса, қалтаның ішінен атымен іздейді (Drive-тағы zip ашылғанда жолы өзгереді)."""
    p = os.path.join(folder, name)
    if os.path.isfile(p): return p
    base = os.path.basename(name)
    return next((os.path.join(r, base) for r, _, fs in os.walk(folder) if base in fs), p)

def check(d, folder):
    err, warn = check_text(d)
    if any('бөлімі жоқ' in e for e in err): return err, warn
    seen = []
    for p in d['photos']:
        n = os.path.basename(p['file'])
        try:
            with Image.open(find(folder, p['file'])) as im: im.load(); p['size'] = f'{im.width}×{im.height}'; h = look(im); bad = broken(im)
        except Exception as e: err.append(f'{n}: сурет ашылмайды, қайта жүкте ({type(e).__name__})'); continue
        if bad: err.append(f'{n}: суреттің бір бөлігі түспей қалған, қайта жүкте'); continue
        if min(map(int, p['size'].split('×'))) < 60: warn.append(f"{n}: не екені танылмауы мүмкін, тым ұсақ ({p['size']})")
        twin = next((o for o, g in seen if sum(a != b for a, b in zip(g, h)) <= 6), None)
        if twin and p['use'] and 'қайталанған' not in p['flag']: warn.append(f'{n}: «{twin}» суретімен бірдей сияқты')
        if not twin: seen.append((n, h))
    return err, warn

def table(head, rows):
    e = lambda x: html.escape(str(x if x is not None else ''))
    return '<table border="1" cellpadding="3"><tr>' + ''.join(f'<th>{e(x)}</th>' for x in head) + '</tr>' + ''.join('<tr>' + ''.join(f'<td>{e(c)}</td>' for c in r) + '</tr>' for r in rows) + '</table>'

def page(d):
    e = html.escape; par = lambda L: ''.join(f'<p>{e(x)}</p>' for x in L); lst = lambda L: '<ul>' + ''.join(f'<li>{e(x)}</li>' for x in L) + '</ul>'
    h = f"<h1>Паспорт: {e(d['title'])}</h1><p>Кілт (ҚМДБ id): {e(', '.join(map(str, d['qmdb_ids'])))}. Зерттелген күні: {d['researched_at']}. Зерттеген: {e(d['researcher'])}. Күйі: базаға енгізілген жоқ.</p>"
    h += '<h2>Сипаттама (қазақша)</h2>' + par(d['desc_kz']) + '<h2>Сипаттама (орысша)</h2>' + par(d['desc_ru'])
    for g in dict.fromkeys(f['group'] for f in d['fields']):
        h += f'<h2>{e(g)}</h2>' + table(['Өріс', 'Мәні', 'Дереккөз', 'Дерек күні', 'Сенім'], [[f['name'], f['value'], f['source'], f['date'], f['confidence']] for f in d['fields'] if f['group'] == g])
    if d.get('branches'): h += '<h2>Мекенжайлар</h2>' + table(['Түрі', 'Мекенжайы'], d['branches'])
    c = collections.Counter(p['halal'] for p in d['products'])
    h += f"<h2>Өнімдер ({len(d['products'])})</h2><p>" + '; '.join(f'{e(a)}: {n}' for a, n in c.most_common()) + '</p>' + table(['Атауы', 'Санаты', 'Салмағы', 'Бағасы', 'Штрих-код', 'Халал мәртебесі', 'Ескертпе'], [[p[k] for k in ('name', 'category', 'weight', 'price', 'barcode', 'halal', 'note')] for p in d['products']])
    if d.get('certified_list'): h += f"<h2>ҚМДБ базасындағы сертификатталған өнімдер ({len(d['certified_list'])})</h2>" + table(['Тобы', 'Атауы'], d['certified_list'])
    h += '<h2>Жиі сұрақтар</h2>' + table(['Сұрақ', 'Жауап'], d['faq']) + '<h2>Қарама-қайшылықтар</h2>' + lst(d['conflicts'] or ['жоқ']) + '<h2>Табылмағаны</h2>' + lst(d['missing'] or ['жоқ'])
    good = sum(p['use'] for p in d['photos'])
    h += f"<h2>Суреттер</h2><p>Барлығы {len(d['photos'])}, үйретуге жарайтыны {good}.</p>" + table(['Дереккөз', 'Саны'], collections.Counter(p['source'] for p in d['photos']).most_common())
    return '<html><head><meta charset="utf-8"></head><body>' + h + '</body></html>'

def zips(d, folder, out):
    b = io.StringIO(); w = csv.writer(b); w.writerow(['файл', 'өнім (қаптамасы бойынша)', 'дереккөздегі атауы', 'штрих-код', 'түрі', 'дереккөз', 'сілтеме', 'өлшемі', 'үйретуге жарай ма', 'ескертпе', 'алынған күні'])
    where = lambda p: ('жарайды/' if p['use'] else 'жарамайды/') + os.path.basename(p['file'])
    for p in d['photos']: w.writerow([where(p), p['product'], p['seller_name'], p['barcode'], p['kind'], p['source'], p['url'], p['size'], 'иә' if p['use'] else 'жоқ', p['flag'], d['researched_at']])
    table_csv = ('\ufeff' + b.getvalue()).encode(); parts, cur, n = [], [], len(table_csv)
    for p in d['photos']:
        s = os.path.getsize(find(folder, p['file'])) + 300
        if cur and n + s > LIMIT: parts.append(cur); cur, n = [], len(table_csv)
        cur.append(p); n += s
    if cur: parts.append(cur)
    names = []
    for i, part in enumerate(parts, 1):
        name = f"{d['key']}_{i}.zip"; names.append(name)
        with zipfile.ZipFile(os.path.join(out, name), 'w', zipfile.ZIP_STORED) as z:
            for p in part: z.write(find(folder, p['file']), where(p))
            z.writestr('суреттер.csv', table_csv)
    return names

def contact(d, folder, out, cols=6, rows=5, cell=300):
    """Суреттерді нөмірлеп бір параққа жинайды: атауы суретке сай ма, көзбен тексеруге."""
    os.makedirs(out, exist_ok=True); per = cols * rows; font = ImageFont.load_default(28); P = d['photos']
    for s in range(0, len(P), per):
        W = Image.new('RGB', (cols * cell, rows * cell), 'white'); draw = ImageDraw.Draw(W)
        for i, p in enumerate(P[s:s + per]):
            x, y = i % cols * cell, i // cols * cell
            try:
                im = Image.open(find(folder, p['file'])).convert('RGBA'); im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im).convert('RGB'); im.thumbnail((cell - 12, cell - 12)); W.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
            except Exception: draw.text((x + 40, y + 130), 'ERROR', 'red', font)
            draw.rectangle((x, y, x + cell - 1, y + cell - 1), outline='#cccccc'); draw.rectangle((x, y, x + 62, y + 34), fill='red'); draw.text((x + 4, y + 2), str(s + i + 1), 'white', font)
        name = f"{d['key']}_парақ_{s // per + 1}.png"; W.save(os.path.join(out, name)); print('==', name)
        for i, p in enumerate(P[s:s + per], s + 1): print(i, '=', p['product'] or '(атауы жоқ)', '|', p['barcode'], '|', os.path.basename(p['file']))

def call(method, path, body=None, ctype='application/json', **query):
    """Қабылдау терезесіне бір сұрау. Кілтті орта өзі қосады (желі құпиясы) не INTAKE_KEY айнымалысынан алынады."""
    url = os.environ['INTAKE_URL'].rstrip('/') + path + ('?' + urllib.parse.urlencode(query) if query else '')
    head = {'Content-Type': ctype, 'X-Intake-Key': os.environ.get('INTAKE_KEY') or 'set-by-network'}
    for turn in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method, headers=head), timeout=120) as r: return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or turn == 3:
                try: return e.code, json.load(e)
                except ValueError: return e.code, {'error': str(e)}
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if turn == 3: return 0, {'error': str(e)}
        time.sleep(2 ** turn * 2)

def send(d, folder):
    ok = lambda s, r, what: s == 200 or sys.exit(f'ТОҚТАДЫ, {what}: {s} {json.dumps(r, ensure_ascii=False)[:1500]}')
    s, r = call('POST', '/passport', json.dumps(d, ensure_ascii=False).encode()); ok(s, r, 'паспорт')
    have, new = r['have'], 0
    for p in d['photos']:
        raw = open(find(folder, p['file']), 'rb').read()
        name = os.path.basename(p['file'])
        if have.get(name) == hashlib.sha256(raw).hexdigest()[:16]: continue
        s, r = call('POST', '/photo', raw, 'application/octet-stream', org=d['key'], file=name); ok(s, r, p['file']); new += 1
    s, r = call('POST', '/finish', b'', org=d['key']); ok(s, r, 'аяқтау')
    print('ЖІБЕРІЛДІ:', d['key'], '· жаңа сурет', new, '· барлығы', r['photos'], '· күйі', r['status'])

if __name__ == '__main__':
    A = sys.argv[1:]; load = lambda p: json.load(open(p, encoding='utf-8'))
    if len(A) == 4 and A[0] == '--парақ': contact(load(A[1]), A[2], A[3]); sys.exit()
    force_qc = '--qc' in A
    A = [x for x in A if x != '--qc']
    text_only = len(A) == 2 and A[0] == '--мәтін'
    sending = len(A) == 3 and A[0] == '--жіберу'
    if not text_only and not sending and len(A) != 3: sys.exit(__doc__)
    src = A[1] if (text_only or sending) else A[0]
    folder = None if text_only else (A[2] if sending else A[1])
    d = load(src)
    err, warn = check_text(d) if text_only else check(d, folder)
    try:
        import qc_decision
        if force_qc or qc_decision.is_enabled():
            tqc = qc_decision.check_passport_text(d)
            if tqc.get('ok'):
                warn += [f'[decision-2] {w}' for w in tqc['warnings']]
    except Exception:
        pass
    for x in warn: print('ЕСКЕРТУ:', x)
    for x in err: print('ҚАТЕ:', x)
    if err: sys.exit(f'{len(err)} қате. Файл жасалған жоқ, ештеңе жіберілген жоқ.')
    if text_only:
        print('МӘТІН ТАЗА:', d['key'], '· өріс', len(d['fields']), '· өнім', len(d['products']), '· photo_links', len(d.get('photo_links') or []))
        sys.exit()
    if sending: send(d, folder); sys.exit()
    out = A[2]; os.makedirs(out, exist_ok=True); open(os.path.join(out, d['key'] + '.html'), 'w', encoding='utf-8').write(page(d))
    print('ДАЙЫН:', d['key'] + '.html', *zips(d, folder, out)); print('өріс', len(d['fields']), '· өнім', len(d['products']), '· сурет', len(d['photos']), '· жарайды', sum(p['use'] for p in d['photos']))
