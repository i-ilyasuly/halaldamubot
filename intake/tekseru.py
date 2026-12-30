#!/usr/bin/env python3
"""Дайын паспортты тексеретін адамның құралы: ҚМДБ бетімен салыстыру, суреттерді жүктеу, көзбен қарау парағы, соңғы файл.
Паспорттың өзін жазған адам емес, басқа көз тексереді. Керегі: Python 3.9+, Pillow.

  python3 tekseru.py салыстыр <жұмыс қалтасы> <мекеме.json> ...   ҚМДБ беттерін оқып, мерзімін, нөмірін, күйін, тізімін салыстырады
  python3 tekseru.py сурет    <жұмыс қалтасы> <мекеме.json> ...   photo_links суреттерін жүктейді (robots.txt пен аралықты өзі сақтайды)
  python3 tekseru.py qc       <жұмыс қалтасы> <кілт> ...          gemini-decision-2 3-түсті сурет+мәтін сүзгісі (🟢/🟡/🔴 + 5% бақылау)
  python3 tekseru.py парақ    <жұмыс қалтасы> [--бәрі] <кілт> ... суреттерді параққа жинайды (qc бар болса тек 🟡 + 5% бақылауды)
  python3 tekseru.py дайында  <жұмыс қалтасы> <кілт> ...          шешімдер.json-ды қолданып, серверге баратын файлды жазады

Ретімен: салыстыр → сурет → qc (INTAKE_GEMINI_API_KEY барда) → парақ (көзбен қара, шешімдер.json толтыр) → дайында → pasport.py --жіберу <қалта>/дайын/<кілт>.json <қалта>/ph/<кілт>
Жұмыс қалтасы репоның ішінде болмасын: суреттер ашық репоға салынбайды.

шешімдер.json (жұмыс қалтасында): {"кілт": {"сурет_аты": {"use": false, "flag": "сурет сай емес: басқа тауар"},
                                            "сурет_аты2": {"product": "қаптамасындағы дұрыс атауы", "seller_name": "дүкендегі атауы"}}}
"""
import collections, datetime, hashlib, html, io, json, os, re, shutil, sys, time, urllib.parse, urllib.request, urllib.robotparser
import pasport
import qc_decision

UA = {'User-Agent': 'Mozilla/5.0 (compatible; passport-check)'}
WAIT = {'halaldamu.kz': 5}          # сайттың өз талабы; қалғанына robots.txt-тегі Crawl-delay, ол жоқ болса 2 секунд
SHOPS = ('ayanmarket', 'magnumopt', 'wolt', 'kaspi', 'marwin', 'halalguide', 'flip.kz', 's.f.kz', 'satu.kz', 'aptekaplus', 'lavka', 'produktoff', 'firkaan')
last, rules = {}, {}

def robots(host):
    if host not in rules:
        r = urllib.robotparser.RobotFileParser()
        try:
            with urllib.request.urlopen(urllib.request.Request(f'https://{host}/robots.txt', headers=UA), timeout=20) as f: t = f.read().decode('utf-8', 'replace')
        except Exception: t = ''
        r.parse(t.splitlines() if 'ser-agent' in t else []); rules[host] = r
    return rules[host]

def get(url):
    """Бір сұрау: тыйымды тексереді, сол сайттың алдыңғы сұрауынан кейін керек уақытын күтеді."""
    host = urllib.parse.urlparse(url).netloc; r = robots(host)
    if not r.can_fetch('*', url): raise PermissionError('robots.txt тыйған')
    pause = max(WAIT.get(host, 2), float(r.crawl_delay('*') or 0))
    time.sleep(max(0, last.get(host, 0) + pause - time.time()))
    try:
        with urllib.request.urlopen(urllib.request.Request(urllib.parse.quote(url, safe=":/?&=%#()+,;@!$'*~"), headers=UA), timeout=40) as f: return f.read()
    finally: last[host] = time.time()

def cached(path, make):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True); raw = make()
        with open(path + '.tmp', 'wb') as f: f.write(raw)
        os.replace(path + '.tmp', path)
    with open(path, 'rb') as f: return f.read()

def page(raw):
    """Мекеменің ҚМДБ беті -> күйі, нөмірі, күндері, тауар тізімі."""
    m = re.search(r'<section class="reestr-single".*?</section>', raw, re.S)
    if not m: return None
    b = re.sub(r'<(br|/p|/li|/div|/span|/h\d|/tr)[^>]*>', '\n', re.sub(r'<!--.*?-->', '', m[0], flags=re.S))
    t = '\n'.join(x for x in (re.sub(r'\s+', ' ', l).strip() for l in html.unescape(re.sub(r'<[^>]+>', ' ', b)).split('\n')) if x)
    pick = lambda rx: (re.search(rx, t) or [None, ''])[1].strip()
    more = re.search(r'(?:Кәсіпорынның өнімдері|Перечень продукции)\s*(.*)', t, re.S)
    return {'status': t.split('\n')[0], 'no': pick(r'(?:Тіркеу нөмірі|Регистрационный номер)\s*№\s*([^\n]+)'), 'from': pick(r'(?:Алынған күні|Дата получения)\s*([\d.]+)'),
            'to': pick(r'(?:Аяқталу күні|Дата завершения)\s*([\d.]+)'), 'legal': pick(r'(?:Заңды атауы|Юридическое название)\s*([^\n]+)'), 'products': more[1].strip() if more else ''}

norm = lambda s: re.sub(r'[^\w%]+', ' ', s.lower().replace('ё', 'е')).strip()
stems = lambda s: {w[:5] for w in norm(s).split() if len(w) > 1}

def compare(work, files):
    today = datetime.date.today().isoformat(); total = 0
    for f in files:
        d = json.load(open(f, encoding='utf-8')); k = d['key']; bad = []; txt = json.dumps([d['fields'], d['branches'], d['desc_kz'], d['conflicts']], ensure_ascii=False)
        urls = sorted(set(re.findall(r'https?://(?:www\.)?halaldamu\.kz/[^\s;,»"\\]+', ' '.join(x['value'] + ' ' + x['source'] for x in d['fields']))))
        urls = [u.rstrip('.)') for u in urls if '/company/' in u]
        if not urls: bad.append('ҚМДБ бетінің сілтемесі жазылмаған')
        lists, ends = [], set()
        for u in urls:
            try: q = page(cached(f"{work}/qp/{hashlib.sha1(u.encode()).hexdigest()[:16]}.html", lambda: get(u)).decode('utf-8', 'replace'))
            except Exception as e: bad.append(f'бет ашылмады: {u} ({e})'); continue
            if not q: bad.append(f'бетте мекеме жоқ: {u}'); continue
            for name, key in (('куәлік нөмірі', 'no'), ('берілген күні', 'from'), ('бітетін күні', 'to')):
                if q[key] and q[key] not in txt: bad.append(f'{name} паспортта жоқ: {q[key]} · {u}')
            if re.search('оқтат|останов', q['status']) and 'оқтат' not in txt: bad.append(f"бетте «{q['status']}», паспортта айтылмаған · {u}")
            legal = (re.findall(r'[«"]([^»"]+)[»"]', q['legal']) or [q['legal']])[0]
            if legal and norm(legal) not in norm(txt): bad.append(f"заңды атауы паспортта жоқ: {q['legal']}")
            if q['products']: lists.append(q['products'])
            if q['to']: ends.add('-'.join(q['to'].split('.')[::-1]))
        listed = [p for p in d['products'] if p['halal'] == pasport.HALAL[0]]; whole = norm(' ; '.join(lists))
        live = [p for p in d['products'] if p['halal'] in pasport.HALAL[:3]]
        if live and ends and max(ends) < today: bad.append(f'{len(live)} тауар «жарамды» делінген, бірақ беттердегі соңғы мерзім {max(ends)}')
        if listed and urls and not whole: bad.append(f'{len(listed)} тауар «тізімде бар» делінген, бірақ беттерде тізім жоқ')
        if lists and any(p['halal'] == pasport.HALAL[2] for p in d['products']): bad.append('тізім бар мекемеде «тізімі жарияланбаған» деген мәртебе тұр')
        gone = [c[-1] for c in d.get('certified_list') or [] if whole and norm(c[-1]) not in whole]
        if gone: bad.append(f'certified_list-те бар, бетте жоқ {len(gone)}: {gone[:4]}')
        qmdb_joined = ' ; '.join(lists)
        own = stems(d['title'] + ' ' + k.replace('-', ' ')); items = [(stems(x) - own, x) for x in re.split(r'[\n;]|(?:^|\s)\d+[.)]\s', qmdb_joined) if norm(x)]
        sem_ok = 0
        for p in listed:
            quote = ' '.join(re.findall(r'«(.+?)»', p['note'])); a = stems(p['name'] + ' ' + quote) - own
            if norm(p['name']) in whole or not items: continue
            score, near = max((2 * len(a & t) / max(1, len(a) + len(t)), x) for t, x in items)
            if score < 0.6:
                if qc_decision.is_enabled():
                    sem = qc_decision.match_qmdb_product(p['name'], p.get('note', ''), qmdb_joined)
                    if sem.get('ok') and sem.get('matched'):
                        sem_ok += 1
                        continue
                bad.append(f"тізімде екеніне сенім аз: {p['name']} → {near[:70]}")
        if qc_decision.is_enabled():
            tqc = qc_decision.check_passport_text(d)
            if tqc.get('ok'):
                for w in tqc['warnings']:
                    bad.append(f"[decision-2] {w}")
        total += len(bad)
        extra = f" · decision-2 растады {sem_ok}" if sem_ok else ''
        print(f"{k}: бет {len(urls)}, тауар {len(d['products'])}, «тізімде» {len(listed)}{extra}", '| САЙ' if not bad else '')
        for x in bad: print('   ҚАРА:', x)
        os.makedirs(f'{work}/in', exist_ok=True); shutil.copy(f, f'{work}/in/{k}.json') if os.path.abspath(f) != os.path.abspath(f'{work}/in/{k}.json') else None
    print('Қаралатын жер:', total)

def photos(work, files):
    from PIL import Image
    seen_path = f'{work}/суреттер.json'; R = json.load(open(seen_path, encoding='utf-8')) if os.path.exists(seen_path) else {}
    queue = collections.defaultdict(list)
    for f in files:
        d = json.load(open(f, encoding='utf-8')); os.makedirs(f'{work}/in', exist_ok=True)
        if os.path.abspath(f) != os.path.abspath(f"{work}/in/{d['key']}.json"): shutil.copy(f, f"{work}/in/{d['key']}.json")
        for l in d.get('photo_links') or []:
            u = l.get('url') or ''
            if u and 'file' not in R.get(u, {}) and u not in queue[urllib.parse.urlparse(u).netloc]: queue[urllib.parse.urlparse(u).netloc].append(u)
    os.makedirs(f'{work}/img', exist_ok=True); fails = collections.Counter()
    for turn in range(max(map(len, queue.values()), default=0)):   # сайттар кезектесіп жүреді: бірінің аралығын күткенде екіншісі жүктеледі
        for host in list(queue):
            if turn >= len(queue[host]) or fails[host] >= 4: continue
            u = queue[host][turn]
            try:
                raw = get(u)
                with Image.open(io.BytesIO(raw)) as im: im.load(); w, h, kind = im.width, im.height, im.format
                name = f"{re.sub('[^a-z0-9]+', '-', host.replace('www.', ''))}_{hashlib.sha1(u.encode()).hexdigest()[:10]}.{ {'JPEG': 'jpg'}.get(kind, kind.lower()) }"
                open(f'{work}/img/{name}', 'wb').write(raw); R[u] = {'file': name, 'w': w, 'h': h, 'bytes': len(raw)}; fails[host] = 0
            except Exception as e:
                R[u] = {'err': f'{type(e).__name__}: {e}'[:140]}; fails[host] += '404' not in str(e) and 'robots' not in str(e)
                if fails[host] == 4: print('ТОҚТАДЫМ:', host, 'қатарынан 4 рет бермеді:', R[u]['err'])
        json.dump(R, open(seen_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('Жүктелгені', sum('file' in v for v in R.values()), '· ашылмағаны', sum('err' in v for v in R.values()))

HIDE = re.compile(r'тауар емес|логотип|санат суреті|топтың жалпы суреті|макеті|ЖИ|жасанды интеллект|chatgpt|gemini', re.I)

def build(work, k):
    """in/<кілт>.json + жүктелген суреттер + шешімдер -> photos тізімі бар толық паспорт."""
    from PIL import Image
    d = json.load(open(f'{work}/in/{k}.json', encoding='utf-8')); R = json.load(open(f'{work}/суреттер.json', encoding='utf-8')) if d.get('photo_links') else {}
    sp = f'{work}/шешімдер.json'; own = (json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}).get(k, {})
    by, out, lost, used = {}, [], [], set(); folder = f'{work}/ph/{k}'; os.makedirs(folder, exist_ok=True)
    for p in d['products']:
        by.setdefault(p['name'].strip().lower(), p)
        if p['barcode']: by['#' + p['barcode']] = p
    for l in d.get('photo_links') or []:
        u = l.get('url') or ''; got = R.get(u, {})
        if not u or 'file' not in got: lost.append(f"{l['product']}: {got.get('err', 'сілтемесі бос' if not u else 'әлі жүктелмеген')}"); continue
        if u in used: continue
        used.add(u); flag = l.get('flag') or ''; p = by.get('#' + (l.get('barcode') or '-')) or by.get(l['product'].strip().lower())
        name = got['file']; src, dst = f'{work}/img/{name}', f'{folder}/{name}'
        if got['bytes'] > 400_000:   # үлкен түпнұсқа 2000 нүктеге дейін кішірейтіледі
            name = name.rsplit('.', 1)[0] + '.webp'; dst = f'{folder}/{name}'
            if not os.path.exists(dst):
                with Image.open(src) as im: im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB'); im.thumbnail((2000, 2000)); im.save(dst, 'WEBP', quality=90)
        elif not os.path.exists(dst): shutil.copy(src, dst)
        host = urllib.parse.urlparse(u).netloc.replace('www.', '')
        kind = 'адам түсірген' if 'openfoodfacts' in host else 'дүкен' if any(s in host for s in SHOPS) else 'ресми'
        o = dict(file=name, product=p['name'] if p else '', seller_name='' if p and l['product'] == p['name'] else l['product'], barcode=p['barcode'] if p else '', kind=kind, source=host, url=u,
                 use=bool(p) and not HIDE.search(flag), flag=flag or ('' if p else 'тауарлар тізімінде мұндай атау жоқ'))
        o.update(own.get(name.rsplit('.', 1)[0], own.get(name, {})))
        with Image.open(dst) as im: print_ = pasport.look(im)
        twin = next((x for x, g in out if g is not None and sum(a != b for a, b in zip(g, print_)) <= 6 and x['use']), None)
        if twin and o['use'] and twin['product'] == o['product']: o.update(use=False, flag='; '.join(x for x in (o['flag'], 'қайталанған: осы тауардың дәл сондай суреті бар') if x))
        elif twin and o['use']: o['flag'] = '; '.join(x for x in (o['flag'], f"қайталанған: «{twin['product']}» суретімен бірдей") if x)
        out.append((o, print_))
    d['photos'] = [o for o, _ in out]
    print(f"{k}: сурет {len(out)}, көрсетілетіні {sum(o['use'] for o, _ in out)}, жүктелмегені {len(lost)}")
    for x in lost[:6]: print('   ', x)
    return d, folder

def qc(work, keys):
    return qc_decision.qc_org_photos(work, keys, build)

def sheet(work, keys):
    all_mode = '--бәрі' in keys
    keys = [k for k in keys if k != '--бәрі']
    qc_path = f'{work}/qc_нәтиже.json'
    qc_db = json.load(open(qc_path, encoding='utf-8')) if (not all_mode and os.path.exists(qc_path)) else {}
    for k in keys:
        d, folder = build(work, k)
        org_qc = qc_db.get(k)
        if org_qc and 'review_files' in org_qc:
            review_set = set(org_qc['review_files'])
            spot_set = set(org_qc.get('spot_check_files') or [])
            photos_meta = org_qc.get('photos') or {}
            d['photos'] = [p for p in d['photos'] if os.path.basename(p['file']) in review_set]
            if not d['photos']:
                print(f'{k}: барлық сурет decision-2 сүзгісінен таза өтті (парақ қажет емес)')
                continue
            pasport.contact(d, folder, f'{work}/парақ')
            for i, p in enumerate(d['photos'], 1):
                fn = os.path.basename(p['file'])
                tag = '🔍 5% бақылау' if fn in spot_set else f"🟡 {(photos_meta.get(fn) or {}).get('reason') or 'күмәнді'}"
                print(f'   #{i} [{tag}] {fn}')
        elif d['photos']:
            pasport.contact(d, folder, f'{work}/парақ')

def ready(work, keys, who='Antigravity'):
    os.makedirs(f'{work}/дайын', exist_ok=True)
    for k in keys:
        d, _ = build(work, k); d.pop('photo_links', None); d['reviewer'] = os.environ.get('REVIEWER', who); d['reviewed_at'] = datetime.date.today().isoformat()
        for w in ('айдан кейін бітеді', 'жақын арада', 'жақында', 'скоро', 'через месяц'):
            if w in json.dumps([d['desc_kz'], d['desc_ru']], ensure_ascii=False): print('   ҚАРА: ескіретін сөз, нақты күнін жазу керек:', w)
        json.dump(d, open(f'{work}/дайын/{k}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'Жазылды: {work}/дайын')

if __name__ == '__main__':
    A = sys.argv[1:]; steps = {'салыстыр': compare, 'сурет': photos, 'qc': qc, 'парақ': sheet, 'дайында': ready}
    if len(A) < 3 or A[0] not in steps: sys.exit(__doc__)
    if os.path.exists(os.path.join(A[1], '.git')): sys.exit('Жұмыс қалтасын репоның сыртынан таңдаңыз: суреттер ашық репоға салынбайды.')
    steps[A[0]](A[1], A[2:])
