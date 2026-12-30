# -*- coding: utf-8 -*-
"""Зерттелген мекеме паспорттары (Firestore: orgs, org_products): қосымша чаты мен сканеріне ТАУАР деңгейіндегі жауап.

ҚМДБ базасында мекеменің аты мен мерзімі ғана бар, ал адам нақты тауарды сұрайды. Мұнда әр тауардың өз мәртебесі, суреті, бағасы бар.
  * Тауардың «жарамды» не «мерзімі өткен» екені сақталған жазудан емес, сертификаты тұрған ҚМДБ жазбасының (qmdb_id) БҮГІНГІ мерзімінен шығады.
  * Дерек жадта тұрады. Дайын көшірмесі app_cache ішінде 16 бөлік болып жатыр, тек жаңа жарияланған мекеме ғана қайта оқылады.
  * Бот бұл модульді жүктемейді: тек қосымша сервері (mobile_api).
"""
import datetime
import hashlib
import math
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import packs
from brand_names import _COMMON, _LATIN, _ORDINARY, BrandIndex

SHARDS = 16
REFRESH_S = 600
MAX_CARDS = 10
PHOTO_URL = os.environ.get("ORG_PHOTOS_URL", "https://storage.googleapis.com/momyn-t1-org-photos")

# intake/pasport.py ішіндегі HALAL тізімімен бірдей рет (сынақ салыстырады)
LABELS = ("Жарамды: ҚМДБ тізімінде бар", "Жарамды: мейрамхана сертификаты аясында", "Жарамды сертификаты бар, тауар тізімі жарияланбаған",
          "Мерзімі өткен", "Сертификат алмаған: ҚМДБ тізімінде жоқ", "Анықтау керек", "Тағам емес", "Құрамында шошқа еті көрсетілген")
CODES = ("listed", "restaurant", "unlisted", "expired", "none", "unclear", "nonfood", "pork")

_TEXT = {
    "kz": {"listed": "халал: ҚМДБ сертификатының тізімінде бар, {d} дейін жарамды", "restaurant": "халал: мейрамхананың ҚМДБ сертификаты бар, {d} дейін жарамды",
           "unlisted": "өндірушісінің ҚМДБ сертификаты жарамды ({d} дейін), бірақ қай тауарларға берілгені жарияланбаған, сондықтан дәл осы тауардың халал екенін растай алмаймыз",
           "expired": "сертификатының мерзімі өткен ({d})", "none": "сертификат алмаған: ҚМДБ базасында жоқ", "unclear": "мәртебесі анықталмаған",
           "nonfood": "тағам емес", "pork": "дүкенде атауында не құрамында шошқа еті бар деп жазылған"},
    "ru": {"listed": "халяль: есть в перечне сертификата ДУМК, действует до {d}", "restaurant": "халяль: у ресторана есть сертификат ДУМК, действует до {d}",
           "unlisted": "у производителя действует сертификат ДУМК (до {d}), но не опубликовано, на какие товары он выдан, поэтому подтвердить халяльность именно этого товара мы не можем",
           "expired": "срок сертификата истёк ({d})", "none": "сертификата нет: в базе ДУМК не найдено", "unclear": "статус не установлен",
           "nonfood": "не еда", "pork": "в магазине в названии или составе указана свинина"},
}
_RULE = {
    "kz": "Бұл өзіміз зерттеген тауарлар. Сұралғаны products ішінде тұр: тек соларды айт, мекеменің басқа тауарлары туралы жалпылама сөйлеме. Әр тауардың мәртебесін дәл status өрісіндегідей айт. «Халал» деген сөзді тек status «халал:» деп басталса ғана қолдан. "
          "«Расталмаған» мен «анықталмаған» тауарды халал да, харам да деме. Атауы бірдей тауар бірнеше мекемеде болса, мекемесін атап айт. "
          "Табылғандардың ішінде шошқа еті көрсетілгені болса, оны міндетті түрде бірінші айт. Мәртебелері әртүрлі болса, қайсысы қандай екенін қысқа айт. "
          "Тауарлардың карточкасы мен суреті жауаптың астында өзі шығады: тізімді қайталама, 1-3 сөйлемдік түйін жеткілікті. about пен facts ішінде жоқ нәрсені айтпа.",
    "ru": "Это товары, которые мы изучили сами. Спрошенное находится в products: говори только об этих товарах, не обобщай на другие товары компании. Статус каждого товара называй точно как в поле status. Слово «халяль» используй, только если status начинается с «халяль:». "
          "Неподтверждённый товар не называй ни халяльным, ни харамным. Если товар с таким названием есть у нескольких компаний, назови компанию. "
          "Если среди найденных есть товар с указанной свининой, обязательно скажи об этом первым. Если статусы разные, коротко скажи, у каких какой. "
          "Карточки товаров с фото появятся под ответом сами: список не повторяй, достаточно вывода в 1-3 предложениях. Не говори того, чего нет в about и facts.",
}

# Қазақша сұрақ пен орысша (не латынша) атау бір түбірге келеді; кілттер _norm-нан өткен күйінде.
_SAME = {}
for _to, _words in {
    "moloko": "milk sut сүт сүті сүтін сүтінің сүттері молоко молочное молочные", "moroj": "icecream балмұздақ балмұздағы балмұздағын балмұздағының балмұздақтар балмұздақтары мороженое мороженого",
    "pelme": "dumplings dumpling тұшпара тұшпарасы тұшпаралары пельмен пельмені пельмендері пельмени", "kolba": "sausage sausages шұжық шұжығы шұжықтары колбаса колбасы колбасный", "maslo": "butter майы масло масла",
    "voda": "water суы вода воды", "chai": "tea шай шайы шайын чай", "hleb": "bread нан наны хлеб", "kuric": "chicken тауық тауығы курица куриный куриная куриные курицей курицы цыплёнок цыпленок цыплёнка цыпленка балапан",
    "govya": "beef сиыр говядина говяжий говяжья говяжьи говядины", "konin": "жылқы конина конины конский конские", "iablok": "алма алмалы яблоко яблочный яблочные яблока", "klubn": "құлпынай құлпынайлы клубника клубничный клубничная",
    "granat": "анар гранат", "grush": "алмұрт груша грушевый грушевые", "persi": "шабдалы персик персиковый", "limon": "лимон лимонный", "vishn": "шие вишня вишневый", "malin": "таңқурай малина малиновый",
    "sgush": "сгущёнка сгущенка сгущёнкой сгущенкой", "smetana": "sour қаймақ қаймағы сметана", "sir": "cheese ірімшік ірімшігі сыр сыры", "airan": "айран айраны ayran", "tort": "cake торт торты торттары",
    "pechen": "cookie cookies печенье печеньесі печеньелері", "limonad": "лимонад лимонады lemonade сусын сусыны напиток газировка soda drink", "iogur": "йогурт йогурты yogurt yoghurt", "mak": "макарон", "testo": "қамыр қамыры тесто", "sosis": "сосиска сосискасы сосиски", "file": "филе филесі", "smes": "ассорти набор",
    "muka": "ұн ұны ұндары flour мука муки мукой мучной", "tosap": "тосап тосабы варенье варенья джем jam", "pirog": "бәліш бәліші бәліштері пирог пироги пирогов pie", "konfe": "кәмпит кәмпиті кәмпиттері конфета конфеты конфет candy",
    "shoko": "шоколад шоколады шоколадтары chocolate", "kimiz": "қымыз қымызы кумыс", "kotle": "котлет котлеті котлеттері котлета котлеты", "naget": "наггетс наггетсі наггетстері наггетсы nugget nuggets", "tvoro": "сүзбе сүзбесі творог творога",
}.items():
    _SAME[_to] = _words
_STOP = """халал халалма халяль харам ба ма ме бе па пе бар жоқ бола болады ма осы мына мынау анау қандай қайсы қалай неге неше қанша тұрады бағасы кім қайда қашан туралы айтшы айтып берші берші маған
сертификаты сертификат сертификатының мерзімі жарамды өткен тауар тауары тауарлары тауарлар өнім өнімі өнімдері өнімдер бренд бренді фирма фирмасы мекеме мекемесі компания компаниясы деген деп дейін және мен пен бен үшін емес еді екен
жеуге ішуге алуға ұсын көрсет суреті сурет құрамы құрамында ли это есть нет какой какая какие какое что где сколько стоит цена товар товары продукт продукты продукция бренд фирмы компания компании сертификат сертификата срок
можно нельзя расскажи про покажи фото или для без под над при так как все всё его она они мне вас ваш наш про из от до за не да по на во со к о об у и в с а но же бы то халяльный халяльная халяльные халяльно халяльное
салыстыр салыстыру салыстырып айырмашылығы айырмашылық жақсы жақсысы дұрыс арзан қымбат дәмді ең керек тексер тексеріп қара қарап айт балаға балаларға сатыла сатылады табыла маған бізге рахмет өтінем просрочен просрочены просроченные
сравни сравнить разница отличается чем лучше лучший вкусный вкусная вкусные проверь подскажи скажи пожалуйста ребенку детям купить дешевле хороший хорошая
the is are of and halal haram""".split()

ABOUT = re.compile(r"жыл|құрыл|ашылған|иесі|негізін|кімдікі|тарих|туралы|сайт|инстаграм|телеграм|байланыс|қашан|год|основ|владел|истори|расскаж|\bпро\b|когда|instagram", re.I)  # мекеменің өзі туралы сұрақ
PLACE = re.compile(r"қайда|қай жер|мекенжай|филиал|жақын|маңай|адрес|где |рядом|ближайш|наход", re.I)

_LOCK, _BUSY = threading.Lock(), threading.Lock()
_S = {"orgs": {}, "products": {}, "stamp": "", "checked": None, "index": None, "brands": None, "keys": []}


def _norm(s):
    """Кирилл мен латынша жазылуы бір түрге келеді: «Кока-кола» = «Coca-Cola», «Зиги» = «Zigi»."""
    s = str(s or "").lower().replace("ё", "е").translate(_LATIN)
    s = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFKD", s)).replace("ı", "i")  # қаптамадағы «SÜT», «Hanı»
    for a, b in (("zh", "j"), ("ch", "4"), ("ck", "k"), ("c", "k"), ("4", "ch"), ("q", "k"), ("x", "ks"), ("w", "v"), ("y", "i")):
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z0-9]+", " ", s)).split() if not s.isdigit() else [s]


_ALIAS = {w: k for k, words in _SAME.items() for w in _norm(words)}
_IGNORE = set(_norm(" ".join(_STOP)))
_KINDS = {k[:5] for k in _SAME}  # тауардың түрі: «сүт», «пельмен», «құлпынай»


def _stem(w):
    if w in _ALIAS:
        return _ALIAS[w][:5]
    return w[:5] if len(w) > 6 else w[:4] if len(w) > 4 else w


_PLAIN = {_stem(w) for w in _norm(" ".join(sorted(_ORDINARY | _COMMON)))}  # кәдімгі сөз жалғыз тұрып тауардың атауын білдірмейді


def _tokens(s):
    return [_stem(w) for w in _norm(s) if w not in _IGNORE and (len(w) > 1 or w.isdigit())]


# ── Жүктеу ───────────────────────────────────────────────────────────────────

def _shard(key):
    return int(hashlib.sha1(key.encode()).hexdigest()[:4], 16) % SHARDS


# Телефон нөмірі қосымшада ешқашан көрсетілмейді (жобаның ережесі); БСН мен тексерушінің аты да чатқа керек емес.
_PHONE = re.compile(r"(?:\+\s?7|\b8)(?:[\s()-]*\d){10}\b")  # «+7 701 573 11 11», «8 (7212) 75-48-97»
_HIDDEN = re.compile(r"телефон|факс|whatsapp|ватсап|бсн|жсн|бақылаушы|email|пошта", re.I)


def _facts(org):
    """Модельге берілетін деректер: сертификаты бөлек есептеледі, телефоны мен бос өрістері жоқ."""
    return [f"{n}: {v}" for n, v, _, group in org["f"] if group != "Сертификат" and not _HIDDEN.search(n) and not _PHONE.search(v)][:30]


def slim_org(key, d):
    """Чатқа керегі ғана: фото тізімі мен қызметтік өрістерсіз."""
    empty = lambda v: not v or str(v).lower().startswith("табылмады")
    return {"k": key, "t": d.get("title") or key, "ids": [str(i) for i in d.get("qmdb_ids") or []], "at": d.get("approved_at") or "",
            "kz": " ".join(d.get("desc_kz") or [])[:2600], "ru": " ".join(d.get("desc_ru") or [])[:2600],
            "f": [[f.get("name"), str(f.get("value"))[:220], f.get("date") or "", f.get("group") or ""] for f in d.get("fields") or [] if not empty(f.get("value"))][:45]}


def slim_product(pid, d):
    code = CODES[LABELS.index(d["halal"])] if d.get("halal") in LABELS else "unclear"
    return {"i": pid, "o": d.get("org") or "", "n": d.get("name") or "", "w": d.get("weight") or "", "p": d.get("price") or "", "b": d.get("barcode") or "",
            "h": code, "t": str(d.get("note") or "")[:300], "q": str(d.get("qmdb_id") or ""), "f": list(d.get("photos") or [])[:4], "c": d.get("category") or ""}


def _install(orgs, products):
    """Жадтағы деректі ауыстырады және іздеу индексін құрады."""
    weight, index, keys = {}, {}, []
    for p in products.values():
        named = set(_tokens(p["n"]))
        words = named | set(_tokens(p["w"])) | set(_tokens(p["c"]))
        keys.append((p["i"], words, {_stem(w) for part in re.findall(r"[«\"]([^»\"]+)[»\"]", p["n"]) for w in _norm(part)}, named))
        for w in words:
            weight[w] = weight.get(w, 0) + 1
    total = max(1, len(keys))
    idf = {w: math.log(1 + total / n) for w, n in weight.items()}
    for n, (_, words, _, _) in enumerate(keys):
        for w in words:
            index.setdefault(w, []).append(n)
    titles = sorted(orgs)
    names = lambda o: o["t"] + "," + o["k"].split("-")[0] + "," + ",".join(f[1] for f in o["f"] if f[0] == "Басқа атаулары")  # «Хэппи Кейк», «Айза»
    brands = BrandIndex([{"title": ", ".join(f"«{x.strip()}»" for x in re.split(r"[,;/()«»]", names(orgs[k])) if x.strip())} for k in titles])
    prod_cats = {}
    for p in products.values():
        cat = (p.get("c") or "").strip()
        if cat:
            prod_cats.setdefault(p["o"], set()).add(cat)
    tags = {}
    for k, o in orgs.items():
        parts = []
        for fn, fv, _, _ in o.get("f") or []:
            if fn in ("Не сатады", "Түрі", "Басқа атаулары") and fv and not _PHONE.search(fv):
                parts.append(fv)
        for cat in sorted(prod_cats.get(k) or ())[:8]:
            parts.append(cat)
        tag_str = ", ".join(dict.fromkeys(s.strip() for s in parts if s.strip()))[:220]
        if tag_str:
            for qid in o.get("ids") or []:
                tags[str(qid)] = tag_str
    _S.update(orgs=orgs, products=products, stamp=max([o["at"] for o in orgs.values()] or [""]), index=(index, idf, keys), brands=(titles, brands),
              codes={p["b"]: i for i, p in products.items() if p["b"]}, ids={i: k for k, o in orgs.items() for i in o["ids"]}, tags=tags)


def place_tags(qmdb_id):
    """Карта іздеуі үшін зерттелген паспорттың «Не сатады / Түрі / Санат» кілт сөздері (телефонсыз)."""
    return (_S.get("tags") or {}).get(str(qmdb_id).split("#")[0], "")


def _read_packs(db):
    with ThreadPoolExecutor(8) as ex:
        hits = list(ex.map(lambda n: packs.get(db, f"orgs_{n:02d}"), range(SHARDS)))
    orgs, products = {}, {}
    for hit in hits:
        for o in (hit[1]["o"] if hit else []):
            orgs[o["k"]] = o
        for p in (hit[1]["p"] if hit else []):
            products[p["i"]] = p
    return orgs, products


def _since(stamp):
    """Қай уақыттан бергісі оқылады. approved_at бекіту басталғанда қойылады, ал суреттері көшіп біткенше жазылмайды: қатар бекітілген
    екеудің баяуы соңғы белгіден ескі болып түседі. Сондықтан жаңа жарияланған кезде 15 минут артқа да қаралады."""
    try:
        at = datetime.datetime.fromisoformat(stamp)
        fresh = datetime.datetime.now(datetime.timezone.utc) - at < datetime.timedelta(hours=2)
        return (at - datetime.timedelta(minutes=15)).isoformat() if fresh else stamp
    except (TypeError, ValueError):
        return stamp


def refresh(db, locked=False):
    """Соңғы көшірмеден кейін жарияланған мекемелерді ғана оқиды -> неше мекеме жаңарды."""
    q = db.collection("orgs")
    if _S["stamp"]:
        from google.cloud.firestore_v1.base_query import FieldFilter
        q = q.where(filter=FieldFilter("approved_at", ">", _since(_S["stamp"])))
    changed = {d.id: slim_org(d.id, d.to_dict() or {}) for d in q.stream()}
    changed = {k: o for k, o in changed.items() if (_S["orgs"].get(k) or {}).get("at") != o["at"]}
    if changed:
        from google.cloud.firestore_v1.base_query import FieldFilter
        orgs = {**_S["orgs"], **changed}
        products = {i: p for i, p in _S["products"].items() if p["o"] not in changed}
        for key in changed:
            for d in db.collection("org_products").where(filter=FieldFilter("org", "==", key)).stream():
                v = d.to_dict() or {}
                if not v.get("gone"):
                    products[d.id] = slim_product(d.id, v)
        if locked:
            _install(orgs, products)
        else:
            with _LOCK:
                _install(orgs, products)
        for n in {_shard(k) for k in changed}:
            mine = {k for k in orgs if _shard(k) == n}
            packs.put(db, f"orgs_{n:02d}", max(orgs[k]["at"] for k in mine), {"o": [orgs[k] for k in sorted(mine)], "p": [p for p in products.values() if p["o"] in mine]})
    _S["checked"] = time.monotonic()
    return len(changed)


def _refresh_later(db):
    if not _BUSY.acquire(blocking=False):
        return
    def work():
        try:
            refresh(db)
        except Exception as e:
            _S["checked"] = time.monotonic()  # 10 минуттан кейін қайта көреді
            print(f"[org_catalog] жаңарту іркілісі: {type(e).__name__}: {str(e)[:160]}")
        finally:
            _BUSY.release()
    threading.Thread(target=work, daemon=True).start()


def wait(seconds=20):
    """Артта жаңарып жатса, аяқталуын күтеді: сұрау біткен соң сервер баяулайды."""
    if _BUSY.acquire(timeout=seconds):
        _BUSY.release()


def ready(db=None):
    """Дерек бар ма. Бірінші рет дайын көшірмеден ашады, ескірсе артта жаңартады; пайдаланушыны күттірмейді."""
    try:
        if db is None:
            from db_core import db
        if _S["checked"] is None:
            with _LOCK:
                if _S["checked"] is None:
                    _install(*_read_packs(db))
                    _S["checked"] = 0.0
                    if not _S["products"]:
                        refresh(db, locked=True)  # көшірме әлі жоқ (бірінші рет қана): Cloud Run-да артқы ағын сұрау біткен соң тоқтап қалады
        if time.monotonic() - _S["checked"] > REFRESH_S or not _S["checked"]:
            _refresh_later(db)
    except Exception as e:
        print(f"[org_catalog] ашылмады: {type(e).__name__}: {str(e)[:160]}")
    return bool(_S["products"])


# ── Мәртебе ──────────────────────────────────────────────────────────────────

def _company(qmdb_id):
    from db_core import CACHE
    return (CACHE.get("companies_by_id") or {}).get(str(qmdb_id)) if qmdb_id else None


def live_status(p, today=None, company=None):
    """-> (код, күні ДД.АА.ЖЖЖЖ). Сақталған мәртебе емес, сертификаттың бүгінгі күйі шешеді."""
    code = p["h"]
    if code not in ("listed", "restaurant", "unlisted", "expired"):
        return code, ""
    c = company if company is not None else _company(p["q"])
    if not c:
        return "unclear", ""  # сертификат жазбасы базада жоқ: растай алмаймыз
    end = str(c.get("certificate_expires_iso") or "")[:10]
    dmy = ".".join(reversed(end.split("-"))) if end else ""
    alive = bool(end) and end >= (today or datetime.date.today().isoformat()) and not c.get("is_stopped") and str(c.get("status") or "") not in ("stopped", "revoked")
    if not alive:
        return "expired", dmy
    return ("unlisted" if code == "expired" else code), dmy  # сертификат ұзарған, бірақ тізімі қайта қаралмаған: асыра айтпаймыз


def status_text(code, date, lang="kz"):
    s = _TEXT["ru" if lang == "ru" else "kz"][code].format(d=date)
    return s.replace(" ()", "").replace(" (до )", "").replace(" ( дейін)", "").replace(",  дейін жарамды", "").replace(", действует до ", ", действует до " if date else "") if not date else s


# Ескертпеде қызметтік сөздер де бар («Ayan-да қоймада жоқ», «суреті ЖИ-мен салынған»): экранға тек тауардың өзі туралысы шығады.
_FOR_READER = re.compile(r"^(Құрам|Компания|Каталогта шошқа|Сайтында:|Мәзірдегі сипаттамасы|Басқа өндіруші|Кім жасағаны|Пастерленген|Тауық еті)")


def reader_note(note):
    return " ".join(s for s in re.split(r"(?<=\.)\s+(?=[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ])", note or "") if _FOR_READER.match(s))


def card(p, today=None):
    """Қосымша көрсететін тауар карточкасы."""
    code, date = live_status(p, today)
    org = _S["orgs"].get(p["o"]) or {}
    return {"id": p["i"], "name": p["n"], "weight": "" if p["w"].lower() in p["n"].lower() else p["w"], "price": p["p"], "barcode": p["b"], "org": p["o"], "org_title": org.get("t", ""),
            "status": code, "until": date, "note": reader_note(p["t"]), "photos": [f"{PHOTO_URL}/{p['o']}/{i}" for i in p["f"]]}  # соңына _320.webp не _1080.webp жалғанады


# ── Іздеу ────────────────────────────────────────────────────────────────────

def by_barcode(code):
    """Штрихкодтың дәл өзі ғана; 12 таңбалы UPC мен алдына 0 қосылған EAN-13 — бір код."""
    code = str(code or "")
    codes = _S.get("codes") or {}
    return _S["products"].get(codes.get(code) or codes.get("0" + code if len(code) == 12 else code.lstrip("0").zfill(12)) or "")


def org_of(qmdb_id):
    """ҚМДБ жазбасы зерттелген мекеменікі ме -> кілт не ""."""
    ids, one = _S.get("ids") or {}, re.sub(r"^c_|#.*$", "", str(qmdb_id or ""))  # телефон көшірмесінде «c_18907», филиалда «18907#b2»
    return ids.get(one) or next((ids[str(i)] for i in (_company(one) or {}).get("source_ids") or [] if str(i) in ids), "") if ids and one else ""


def verdict(products, today=None):
    """Бір брендтің тауарлары бірдей ме -> ok | unlisted | expired | none | unclear | pork | mixed | "". Сканер брендке қарап бүкіл тауарын «халал» демеуі үшін."""
    codes = {live_status(p, today)[0] for p in products} - {"nonfood"}
    if "pork" in codes:
        return "pork"
    if "restaurant" in codes:
        codes -= {"none", "unclear"}  # мейрамханадағы бөтен сусын мейрамхананың өз асына әсер етпейді
    if not codes:
        return ""
    if codes <= {"listed", "restaurant"}:
        return "ok"
    if codes <= {"listed", "restaurant", "unlisted"}:
        return "unlisted"
    return codes.pop() if len(codes) == 1 else "mixed"


def careful_brands(today=None):
    """Бренді базада бар, бірақ тауарының бәрі бірдей расталмаған мекемелер -> {ҚМДБ жазбасы: verdict}. Сканер ашылғанда бір рет алады."""
    mine, out = {}, {}
    for p in _S["products"].values():
        mine.setdefault(p["o"], []).append(p)
    for key, products in mine.items():
        v = verdict(products, today)
        if v not in ("ok", "unlisted", ""):
            for i in _S["orgs"][key]["ids"]:
                out[i] = out[str((_company(i) or {}).get("id") or i)] = v
    # «Алтын дала» пельменінде шошқа еті көрсетілген, ал базада дәл сондай атпен БАСҚА, сертификаты бар мекеме тұр: телефон атын оқып, «халал» деп қоймасын.
    pork = [p["n"] for p in _S["products"].values() if p["h"] == "pork"]
    if pork:
        from agent_core import _brand_index
        from db_core import CACHE
        companies = CACHE.get("companies") or []
        for name in pork:
            for n in _brand_index().asked(name):
                out[str(companies[n].get("id") or "")] = "pork"
    return out


def brand_aliases():
    """Паспорттардағы «Басқа атаулары» -> {ҚМДБ id: [алиас, ...]}. Сканердің офлайн OCR индексін кеңейтеді (телефонсыз)."""
    out = {}
    for o in (_S.get("orgs") or {}).values():
        raw = [fv for fn, fv, _, _ in (o.get("f") or []) if fn == "Басқа атаулары" and fv and not _PHONE.search(fv)]
        parts = [s.strip() for chunk in raw for s in re.split(r"[,;/()«»]+", chunk) if len(s.strip()) >= 3]
        if not parts:
            continue
        uniq = list(dict.fromkeys(parts))[:8]
        for qid in o.get("ids") or []:
            key = str(qid)
            out[key] = list(dict.fromkeys((out.get(key) or []) + uniq))[:8]
    return out


def barcode_pack(today=None):
    """Зерттелген штрих-кодтардың ықшам пакеті -> {code: ApiProduct}. Дүкен ішінде интернетсіз 0 мс тексеру үшін."""
    out = {}
    products = _S.get("products") or {}
    for code, pid in (_S.get("codes") or {}).items():
        p = products.get(pid)
        if not p:
            continue
        c = card(p, today)
        c["photos"] = c["photos"][:1]
        out[code] = c
    return out


def brand_check(qmdb_id="", names="", product="", today=None):
    """Сканер қаптаманы оқыды: names — көрінген атаулар (бренд, өндіруші), product — тауар түрі -> {org, title, named, verdict, total, products} не None.

    named — мекеменің өз аты қаптамада жазылған: сонда ҚМДБ базасындағы аттас басқа мекеме емес, осы мекеме дұрыс.
    """
    named = orgs_in(names)
    key = (named or [org_of(qmdb_id)])[0]
    near = (find(f"{names} {product}", [key], 5) or find(names, [key], 5) or find(product, [key], 5)) if key else find(f"{names} {product}", (), 5) or find(names, (), 5)
    if not key and not near:
        return None
    key = key or near[0]["o"]
    mine = [p for p in _S["products"].values() if p["o"] == key]
    return {"org": key, "title": _S["orgs"][key]["t"], "named": bool(named), "verdict": verdict(near or mine, today), "total": len(mine),
            "products": [card(p, today) for p in near], "qmdb_id": next((p["q"] for p in near + mine if p["q"]), "")}


def orgs_in(text, qmdb_ids=()):
    """Сұрақта аталған зерттелген мекемелер -> [кілт]; qmdb_ids — ҚМДБ базасынан табылған жазбалар."""
    if not _S["brands"]:
        return []
    titles, brands = _S["brands"]
    out = [titles[n] for n in brands.asked(text)]
    out += [k for k in map(org_of, qmdb_ids) if k]
    return list(dict.fromkeys(out))


def find(text, orgs=(), limit=MAX_CARDS):
    """Сұралған тауарлар, дәлінен бастап -> [тауар]. Күмәнді ұқсастық қайтарылмайды: жоқ болса, бос."""
    if not _S["index"]:
        return []
    index, idf, keys = _S["index"]
    asked = list(dict.fromkeys(_tokens(text)))
    if orgs:
        # Атауының сөзі («Zigi») мекеменің барлық тауарында тұр, ештеңені ажыратпайды; ал «Cola» тек бірнешеуінде: ол қалады.
        name, main = _org_words(orgs), {w for k in orgs for w in _tokens(k.replace("-", " "))}
        mine = {n for n, k in enumerate(keys) if _S["products"][k[0]]["o"] in orgs}
        asked = [w for w in asked if w not in main and (w not in name or w in _KINDS or 0 < len(mine.intersection(index.get(w, ()))) < len(mine) * 0.5)]
    known = [w for w in asked if w in index]
    if not known:
        return []
    rare = max(idf.values()) + 1
    # Түрін білдіретін сөз («балмұздағы», «сусыны») тауардың атауында жазылмауы мүмкін: табылмаса да, көп кемітпейді.
    whole = sum(idf[w] if w in index else rare for w in asked if w not in _KINDS) + sum(idf.get(w, rare) for w in asked if w in _KINDS and w in index)
    kinds = [w for w in asked if w in _KINDS]
    score = {}
    for w in known:
        for n in index[w]:
            pid = keys[n][0]
            if orgs and _S["products"][pid]["o"] not in orgs:
                continue
            score[n] = score.get(n, 0) + idf[w]
    out = []
    for n, s in score.items():
        _, words, quoted, named = keys[n]
        hit = [w for w in known if w in words]
        full = whole - sum(idf[w] * 0.8 for w in kinds if w in index and w not in words)
        if orgs:
            good = s / full >= 0.45
        else:  # мекемесі аталмаса, талап қатаң: сұрақтың барлық сөзі дерлік сол тауарда болуы керек
            sure = [w for w in hit if w not in kinds and w not in _PLAIN]
            good = s / full >= 0.8 and (len(hit) >= 2 and bool(set(hit) - set(kinds)) or bool(sure) and sure[0] in quoted and len(index[sure[0]]) <= 25)
        if good:
            p = _S["products"][keys[n][0]]
            out.append((-round(s, 3), -len(named.intersection(hit)), not p["f"], len([w for w in words if w not in hit]), len(p["n"]), p["i"]))
    out.sort()
    top = {}  # әр мекеменің ең дәл тауары; мекемесі аталмаса, бәріне ортақ біреу
    owner = lambda x: _S["products"][x[-1]]["o"] if orgs else ""
    for x in out:
        top.setdefault(owner(x), x[0])
    best = [x for x in out if -x[0] >= -top[owner(x)] * 0.75]
    found, turn = [_S["products"][x[-1]] for x in best], {}
    if len(orgs) > 1:  # «Natige мен Эмиль сүті»: әр мекемеден кезекпен, біреуі тізімді толтырып алмайды
        order = {}
        for p in found:
            turn[p["o"]] = order[p["i"]] = turn.get(p["o"], 0) + 1
        found.sort(key=lambda p: order[p["i"]])
    return sorted(found, key=lambda p: p["h"] != "pork")[:limit]  # шошқа еті көрсетілгені «Тағы N» астында қалып қоймайды


def look(text, lang="kz", qmdb_ids=(), today=None):
    """Чат сұрағына зерттелген деректен табылғаны -> (модельге берілетін нәтиже не None, карточкалар)."""
    ru = lang == "ru"
    code = re.search(r"(?<!\d)\d{8,14}(?!\d)", text or "")
    orgs = orgs_in(text, qmdb_ids)[:3]
    # «Bahandi бургері қайда?» — орын сұралып тұр: тауар тізбесі кедергі болмасын.
    products = [p for p in [by_barcode(code[0])] if p] if code else [] if PLACE.search(text or "") else find(text, orgs)
    if not products and not orgs:
        return None, []
    cards = [card(p, today) for p in products]
    notes = {p["i"]: p["t"] for p in products}
    say = lambda c: {k: v for k, v in {"name": f"{c['name']} {c['weight']}".strip(), "company": c["org_title"], "status": status_text(c["status"], c["until"], lang),
                                       "price": c["price"], "note": notes[c["id"]]}.items() if v}
    res = {"rule": _RULE["ru" if ru else "kz"]}
    if cards:
        res["products"] = [say(c) for c in cards]
        counts = {}
        for c in cards:
            s = status_text(c["status"], c["until"], lang)
            counts[s] = counts.get(s, 0) + 1
        res["products_by_status"] = counts
    # «Бижан халал ма?»: сертификаты бар, бірақ алты шұжығында шошқа еті жазылған. Қай тауары сұралса да, бұл айтылмай қалмауы керек (2026-12-28).
    for k in orgs:
        pork = [p["n"] for p in _S["products"].values() if p["o"] == k and p["h"] == "pork"]
        if pork:
            title, names = _S["orgs"][k]["t"], "; ".join(pork[:3])
            res.setdefault("warning", []).append(
                f"У «{title}» есть товары, в названии или составе которых указана свинина ({len(pork)}: {names}). Обязательно скажи об этом одним предложением и посоветуй проверить упаковку." if ru else
                f"«{title}» тауарларының арасында атауында не құрамында шошқа еті жазылғаны бар ({len(pork)}: {names}). Мұны жауапта бір сөйлеммен міндетті түрде айт, қаптамасын қарауды ескерт.")
    # Тауар табылса, мекеменің жалпы санақтары берілмейді: сұралған сүттің бәрінің мерзімі өтіп тұрғанда модель «бір бөлігі халал» деп жалпылаған (2026-12-28).
    for k in orgs if orgs and (not cards or ABOUT.search(text)) else []:
        o, mine = _S["orgs"][k], [p for p in _S["products"].values() if p["o"] == k]
        counts = {}
        for p in mine:
            s = status_text(*live_status(p, today), lang)
            counts[s] = counts.get(s, 0) + 1
        entry = {"company": o["t"], "products_total": len(mine), "products_by_status": counts, "certificates": _certificates(o, lang, today)}
        entry["about"] = _PHONE.sub("", o["ru"] if ru and o["ru"] else o["kz"])[:1500]
        entry["facts"] = _facts(o)
        res.setdefault("companies", []).append(entry)
    if orgs and not cards and not PLACE.search(text) and _asks_product(text, orgs):
        res["not_found"] = "Сұралған тауар біздің зерттеуде табылмады" if not ru else "Спрошенный товар в нашем исследовании не найден"
    return res, cards


def _certificates(org, lang, today):
    """Мекеменің ҚМДБ-дағы әр сертификаты, бүгінгі күйімен."""
    out = []
    for i in org["ids"][:6]:
        c = _company(i)
        if c:
            code, date = live_status({"h": "unlisted", "q": i}, today, c)
            live = code != "expired"
            out.append(f"{c.get('title') or org['t']}: " + ((f"действует до {date}" if live else f"срок истёк {date}") if lang == "ru" else (f"{date} дейін жарамды" if live else f"мерзімі {date} өткен")))
    return list(dict.fromkeys(out))  # бір сертификат қазақша және орысша екі рет тіркелген


def short_name(key):
    """ҚМДБ базасынан іздеуге жарайтын атау: «Hani (Hani Cakes & Coffee), Қарағанды» -> «Hani»."""
    return re.split(r"[,(]", _S["orgs"][key]["t"])[0].strip()


def _org_words(orgs):
    return {w for k in orgs for f in [_S["orgs"][k]["t"], k.replace("-", " ")] + [f[1] for f in _S["orgs"][k]["f"] if f[0] == "Басқа атаулары"] for w in _tokens(f)}


def _asks_product(text, orgs):
    name = _org_words(orgs)
    return bool([w for w in _tokens(text) if w not in name and w in (_S["index"] or ({},))[0]])
