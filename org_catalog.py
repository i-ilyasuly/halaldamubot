# -*- coding: utf-8 -*-
"""Зерттелген мекеме паспорттары (Firestore: orgs, org_products): қосымша чаты мен сканеріне ТАУАР деңгейіндегі жауап.

ҚМДБ базасында мекеменің аты мен мерзімі ғана бар, ал адам нақты тауарды сұрайды. Мұнда әр тауардың өз мәртебесі, суреті, бағасы бар.
  * Тауардың «жарамды» не «мерзімі өткен» екені сақталған жазудан емес, сертификаты тұрған ҚМДБ жазбасының (qmdb_id) БҮГІНГІ мерзімінен шығады.
  * Дерек жадта тұрады. Дайын көшірмесі app_cache ішінде 16 бөлік болып жатыр, тек жаңа жарияланған мекеме ғана қайта оқылады.
  * Бот бұл модульді жүктемейді: тек қосымша сервері (mobile_api).
"""
import datetime
import difflib
import hashlib
import math
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import packs
from brand_names import _ALONE, _COMMON, _LATIN, _ORDINARY, BrandIndex, _key

try:
    from rapidfuzz import fuzz as _rfuzz
except Exception:
    _rfuzz = None
try:
    from thefuzz import fuzz as _tfuzz
except Exception:
    _tfuzz = None


def _fuzzy_ratio(a: str, b: str) -> float:
    """Тіл ережесіз таңбалық ұқсастық (0..100): Озурт ↔ Ozyurt, қате терілген брендтер мен өнімдер үшін."""
    if not a or not b:
        return 0.0
    if a == b:
        return 100.0
    if _rfuzz is not None:
        return float(_rfuzz.ratio(a, b))
    if _tfuzz is not None:
        return float(_tfuzz.ratio(a, b))
    return difflib.SequenceMatcher(None, a, b).ratio() * 100.0

SHARDS = 16
REFRESH_S = 600
MAX_CARDS = 12
PHOTO_URL = os.environ.get("ORG_PHOTOS_URL", "https://storage.googleapis.com/momyn-t1-org-photos")

# intake/pasport.py ішіндегі HALAL тізімімен бірдей рет (сынақ салыстырады)
LABELS = ("Жарамды: ҚМДБ тізімінде бар", "Жарамды: мейрамхана сертификаты аясында", "Жарамды сертификаты бар, тауар тізімі жарияланбаған",
          "Мерзімі өткен", "Сертификат алмаған: ҚМДБ тізімінде жоқ", "Анықтау керек", "Тағам емес", "Құрамында шошқа еті көрсетілген")
CODES = ("listed", "restaurant", "unlisted", "expired", "none", "unclear", "nonfood", "pork")

_TEXT = {
    "kz": {"listed": "халал: ҚМДБ сертификатының тізімінде бар, {d} дейін жарамды", "restaurant": "халал: мейрамхананың ҚМДБ сертификаты бар, {d} дейін жарамды",
           "unlisted": "өндірушісінің ҚМДБ сертификаты жарамды ({d} дейін), бірақ қай тауарларға берілгені жарияланбаған, сондықтан дәл осы тауардың халал екенін растай алмаймыз",
           "expired": "сертификатының мерзімі өткен ({d})", "none": "сертификат алмаған: ҚМДБ базасында жоқ", "unclear": "мәртебесі анықталмаған",
           "nonfood": "тағам емес", "water": "кәдімгі ауыз су (қоспасыз): ҚМДБ ұстанымы бойынша қарапайым суға халал сертификаты берілмейді және талап етілмейді",
           "pork": "дүкенде атауында не құрамында шошқа еті бар деп жазылған"},
    "ru": {"listed": "халяль: есть в перечне сертификата ДУМК, действует до {d}", "restaurant": "халяль: у ресторана есть сертификат ДУМК, действует до {d}",
           "unlisted": "у производителя действует сертификат ДУМК (до {d}), но не опубликовано, на какие товары он выдан, поэтому подтвердить халяльность именно этого товара мы не можем",
           "expired": "срок сертификата истёк ({d})", "none": "сертификата нет: в базе ДУМК не найдено", "unclear": "статус не установлен",
           "nonfood": "не еда", "water": "обычная питьевая вода (без добавок): по позиции ДУМК на обычную воду халяль-сертификат не выдаётся и не требуется",
           "pork": "в магазине в названии или составе указана свинина"},
}
_RULE = {
    "kz": "Бұл өзіміз зерттеген тауарлар. Сұралғаны products ішінде тұр: тек соларды айт, мекеменің басқа тауарлары туралы жалпылама сөйлеме. Әр тауардың мәртебесін дәл status өрісіндегідей айт. «Халал» деген сөзді тек status «халал:» деп басталса ғана қолдан. "
          "Егер тауар мәртебесі «кәдімгі ауыз су» болса, ҚМДБ ұстанымы бойынша қоспасыз қарапайым суға сертификат берілмейтінін және талап етілмейтінін анық түсіндір — «сертификат алмаған» деп күмән тудырма. "
          "«Расталмаған» мен «анықталмаған» тауарды халал да, харам да деме. Атауы бірдей тауар бірнеше мекемеде болса, мекемесін атап айт. "
          "Табылғандардың ішінде шошқа еті көрсетілгені болса, оны міндетті түрде бірінші айт. Мәртебелері әртүрлі болса, қайсысы қандай екенін қысқа айт. "
          "Тауарлардың карточкасы мен суреті жауаптың астында өзі шығады: тізімді қайталама, 1-3 сөйлемдік түйін жеткілікті. about пен facts ішінде жоқ нәрсені айтпа.",
    "ru": "Это товары, которые мы изучили сами. Спрошенное находится в products: говори только об этих товарах, не обобщай на другие товары компании. Статус каждого товара называй точно как в поле status. Слово «халяль» используй, только если status начинается с «халяль:». "
          "Если статус товара «обычная питьевая вода», ясно объясни, что по позиции ДУМК на обычную воду без добавок сертификат не выдаётся и не требуется — не создавай сомнений словами «без сертификата». "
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
    "kapsu": "капсула капсулы капсул капсулах капсулада capsule capsules", "table": "таблетка таблетки таблеток таблетках tablet tablets", "poros": "порошок порошка порошке порошки powder",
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


_ALIAS_FIELDS = frozenset({"Басқа атаулары", "Сауда маркасы", "Бренд / атауы"})
_LEGAL_WRAP_RE = re.compile(
    r"^(?:ЖШС|ТОО|АО|ИП|ЖК|ПК|ООО|ОсОО|ОАО|ЗАО)\s+|\s+(?:ЖШС|ТОО|АО|ИП|ЖК|ПК|ООО|ОсОО|ОАО|ЗАО)$",
    re.I,
)


def _org_alias_values(org):
    """Әртүрлі зерттеу топтары жазған бренд баламаларын («Басқа атаулары», «Сауда маркасы», «Бренд / атауы») таза күйде қайтарады."""
    vals = []
    for entry in (org or {}).get("f") or []:
        if not entry or entry[0] not in _ALIAS_FIELDS or not entry[1]:
            continue
        fv = str(entry[1]).strip()
        if not fv or fv.lower().startswith("табылмады") or _PHONE.search(fv):
            continue
        for part in re.split(r"[,;/()«»\"“”]+", fv):
            clean = _LEGAL_WRAP_RE.sub("", part.strip()).strip()
            if 2 <= len(clean) <= 60 and not clean.isdigit() and clean not in vals:
                vals.append(clean)
    return vals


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
    names = lambda o: o["t"] + "," + o["k"].split("-")[0] + "," + ",".join(_org_alias_values(o))  # «Хэппи Кейк», «Айза», «ALL OFF BURGER»
    brands = BrandIndex([{"title": ", ".join(f"«{x.strip()}»" for x in re.split(r"[,;/()«»]", names(orgs[k])) if x.strip())} for k in titles])
    short_orgs = {}
    for k, o in orgs.items():
        cands = [clean_brand_title(o["t"]), o["k"].split("-")[0]] + _org_alias_values(o)
        for raw in cands:
            for part in re.split(r"[,;/()«»]", str(raw or "")):
                ws = re.findall(r"[a-z0-9]+", _key(part))
                if len(ws) == 1 and len(ws[0]) == 3 and ws[0] not in _COMMON and ws[0] not in _ORDINARY and ws[0] not in _ALONE and ws[0] not in _IGNORE:
                    short_orgs.setdefault(ws[0], [])
                    if k not in short_orgs[ws[0]]:
                        short_orgs[ws[0]].append(k)
    prod_cats = {}
    prod_word_counts = {}
    prod_org_totals = {}
    for p in products.values():
        if _is_hidden_product(p):
            continue
        org_k = p["o"]
        prod_org_totals[org_k] = prod_org_totals.get(org_k, 0) + 1
        cat = (p.get("c") or "").strip()
        if cat:
            prod_cats.setdefault(org_k, set()).add(cat)
        name = (p.get("n") or "").strip()
        if name:
            counts = prod_word_counts.setdefault(org_k, {})
            for w in set(re.findall(r"[a-zа-яёәғқңөұүһі]{3,}", name.lower())):
                counts[w] = counts.get(w, 0) + 1
    tags = {}
    search_blobs = {}
    for k, o in orgs.items():
        parts = []
        for fn, fv, _, _ in o.get("f") or []:
            if (fn in ("Не сатады", "Түрі", "Қызмет түрі") or fn in _ALIAS_FIELDS) and fv and not _PHONE.search(fv):
                parts.append(fv)
        for cat in sorted(prod_cats.get(k) or ())[:8]:
            parts.append(cat)
        tag_str = ", ".join(dict.fromkeys(s.strip() for s in parts if s.strip()))[:220]
        total_p = prod_org_totals.get(k, 0)
        min_hits = 1 if total_p <= 5 else 2
        recurring_words = [
            w for w, cnt in sorted((prod_word_counts.get(k) or {}).items(), key=lambda x: (-x[1], x[0]))
            if cnt >= min_hits
        ][:120]
        blob_parts = [clean_brand_title(o["t"]), o["t"], k.replace("-", " "), tag_str]
        blob_parts.extend(sorted(prod_cats.get(k) or ()))
        blob_parts.extend(recurring_words)
        blob_str = " ".join(s for s in blob_parts if s).lower()[:1600]
        for qid in o.get("ids") or []:
            sqid = str(qid)
            if tag_str:
                tags[sqid] = tag_str
            if blob_str:
                search_blobs[sqid] = blob_str
    org_names_idx = []
    for k, o in orgs.items():
        cands_raw = [clean_brand_title(o["t"]), o["t"], k.replace("-", " ")] + _org_alias_values(o)
        norm_names = []
        for raw in cands_raw:
            for part in re.split(r"[,;/()«»]+", str(raw or "")):
                nk = re.sub(r"[^a-z0-9]+", " ", _key(part)).strip()
                if len(nk) >= 3 and nk not in norm_names:
                    norm_names.append(nk)
        if norm_names:
            org_names_idx.append((k, norm_names))
    _S.update(orgs=orgs, products=products, stamp=max([o["at"] for o in orgs.values()] or [""]), index=(index, idf, keys), brands=(titles, brands),
              short_orgs=short_orgs, org_counts=prod_org_totals, org_names_idx=org_names_idx,
              codes={p["b"]: i for i, p in products.items() if p["b"]}, ids={i: k for k, o in orgs.items() for i in o["ids"]},
              tags=tags, search_blobs=search_blobs)


def place_tags(qmdb_id):
    """Карта іздеуі үшін зерттелген паспорттың «Не сатады / Түрі / Санат» және VLM визуалды кілт сөздері (телефонсыз)."""
    bare = str(qmdb_id).split("#")[0]
    base = (_S.get("tags") or {}).get(bare, "")
    extra_parts = []
    try:
        ok = org_of(bare)
        if ok:
            import semantic_index
            summary = semantic_index.get_org_visual_summaries().get(ok) or {}
            for tc in (summary.get("top_categories") or [])[:6]:
                if isinstance(tc, dict):
                    for k in ("cat_kz", "cat_ru"):
                        v = str(tc.get(k) or "").strip()
                        if v:
                            extra_parts.append(v)
                elif isinstance(tc, str) and tc.strip():
                    extra_parts.append(tc.strip())
            for syn in (summary.get("top_synonyms") or [])[:8]:
                s = str(syn or "").strip()
                if s:
                    extra_parts.append(s)
    except Exception:
        pass
    if not extra_parts:
        return base
    return (f"{base}, " if base else "") + ", ".join(dict.fromkeys(extra_parts))


def org_search_blob(qmdb_id):
    """Санат/тағам іздеуі үшін зерттелген паспорт өрістері + мәзір/тауар сөздері (RAM-нан <0.01 мс)."""
    return (_S.get("search_blobs") or {}).get(str(qmdb_id or "").split("#")[0], "")


def has_passport(qmdb_id):
    """Бұл ҚМДБ мекемесінің зерттелген паспорты бар ма -> bool."""
    return bool(org_of(str(qmdb_id or "").split("#")[0]))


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


# ҚМДБ «Халал Даму» ұстанымы: табиғи, қоспасыз қарапайым ауыз суға сертификат берілмейді және талап етілмейді.
_WATER_CAT_RE = re.compile(r"^(?:су|вода|ауыз\s+су|питьев(?:ая|ой)?\s+вод[аы]|минеральн(?:ая|ой)?\s+вод[аы]|минералды\s+су|water)$", re.I)
_WATER_NAME_RE = re.compile(
    r"(?:^|[\s«\"'(,-])(?:вода|воды|су|суы|su|water|bonaqua|бонаква|tassay|тассай|turan|туран|asu|асу|"
    r"samal|самал|сарыағаш|сарыагаш|ессентуки|боржоми|borjomi|aqualife|аквалайф|calipso|калипсо|arzu|арзу)(?:$|[\s»\"'),.-])",
    re.I,
)
_WATER_QUERY_RE = re.compile(
    r"(?:^|[\s«\"'(,-])(?:bonaqua|бонаква|tassay|тассай|turan|туран|samal|самал|сарыағаш|сарыагаш|ессентуки|боржоми|borjomi|zigi\s+su)(?:$|[\s»\"'),.-])|"
    r"(?:ауыз\s+су|қара\s+су|қарапайым\s+су|таза\s+су|газдал(?:ма)?ған\s+су|минералды\s+су|"
    r"питьев(?:ая|ой|ую)?\s+вод|минеральн(?:ая|ой|ую)?\s+вод|обычн(?:ая|ой|ую)?\s+вод|прост(?:ая|ой|ую)?\s+вод|"
    r"(?:не)?газированн(?:ая|ой|ую)?\s+вод|вод[аы]\s+(?:без\s+газа|с\s+газом)|(?:asu|асу)\s+(?:су|суы|вода|воды))",
    re.I,
)
_WATER_FLAVOR_RE = re.compile(
    r"клубник|құлпынай|лайм|лимон|мят|жалбыз|манго|маракуй|персик|шабдалы|апельсин|яблок|алма|груш|алмұрт|"
    r"малин|таңқурай|вишн|шие|гранат|анар|арбуз|қарбыз|дын|қауын|банан|ананас|кокос|ягод|жидек|цитрус|"
    r"грейпфрут|клюкв|брусник|облепих|смородин|барбарис|дюшес|тархун|буратино|крем-сода|мохито|имбир|"
    r"ромашк|түймедақ|жасмин|каркаде|лесн|мультифрукт|тропик|экзотик|со\s+вкусом|дәмімен|ароматиз|хош\s+иіс|"
    r"сироп|сок|шырын|нектар|морс|компот|лимонад|кола|cola|квас|чай|шай|tea|кофе|coffee|энергет|тонизир|"
    r"тоник|tonic|витамин|vitamin|изотоник|швепс|schweppes|фанта|fanta|спрайт|sprite|пепси|pepsi|айран|"
    r"кефир|сүт|молок|йогурт|сывороточ|сахар|қант|подсластит|тәтті|сладк|карамел|шоколад|ванил|коктейл|"
    r"смузи|кисел|соус|кетчуп|майонез|суп|сорпа|плов|шашлык|бургер|пицц|мяс|ет\b|колбас|шұжық|рыб|балық|куриц|тауық",
    re.I,
)
_WATER_NOTE_BAD_RE = re.compile(r"ароматиз|хош\s+иіс|красител|бояғыш|консервант|подсластит|қант|сахар|шошқ|свин|\bE\d{3}\b", re.I)


def is_plain_water(p):
    """Қоспасыз кәдімгі ауыз су (газдалған/газдалмаған/минералды) ма -> bool. Хош иістендірілген сусындар кірмейді."""
    if not isinstance(p, dict):
        return False
    name = str(p.get("n") or p.get("name") or "").strip()
    cat = str(p.get("c") or p.get("category") or "").strip()
    note = str(p.get("t") or p.get("note") or "").strip()
    if not name:
        return False
    if _WATER_FLAVOR_RE.search(name) or _WATER_FLAVOR_RE.search(cat) or _WATER_NOTE_BAD_RE.search(note):
        return False
    return bool(_WATER_CAT_RE.match(cat) or _WATER_NAME_RE.search(name))


def is_plain_water_query(text):
    """Чат сұрауы қоспасыз кәдімгі ауыз су туралы ма -> bool."""
    s = str(text or "").strip()
    if not s or _WATER_FLAVOR_RE.search(s):
        return False
    return bool(_WATER_QUERY_RE.search(s))


def _org_is_place(org_key):
    o = (_S.get("orgs") or {}).get(org_key) or {}
    for qid in o.get("ids") or []:
        c = _company(qid)
        if c and c.get("category_type") in ("restaurant", "store"):
            return True
    type_text = " ".join(fv for fn, fv, _, _ in (o.get("f") or []) if fn in ("Түрі", "Қызмет түрі"))
    return bool(_REST_RE.search(type_text)) and not bool(_MANUF_RE.search(type_text))


def _active_org_cert(org_key, today=None):
    """Мекеменің ҚМДБ сертификаты бүгін белсенді ме -> (True/False, 'ДД.АА.ЖЖЖЖ', is_place)."""
    o = (_S.get("orgs") or {}).get(org_key) if org_key else None
    if not o:
        return False, "", False
    today_iso = today or datetime.date.today().isoformat()
    best_end, best_dmy = "", ""
    for qid in o.get("ids") or []:
        c = _company(qid)
        if not c:
            continue
        if c.get("is_stopped") or str(c.get("status") or "") in ("stopped", "revoked"):
            continue
        end = str(c.get("certificate_expires_iso") or "")[:10]
        if end and end >= today_iso:
            if end > best_end:
                best_end = end
                best_dmy = ".".join(reversed(end.split("-")))
        elif not end and c.get("is_active_live"):
            if not best_end:
                best_end = "9999-12-31"
    if best_end:
        return True, best_dmy, _org_is_place(org_key)
    return False, "", _org_is_place(org_key)


# Мейрамхана/дәмхана бетінен алынып тасталатын бөтен зауыттық алып-сату тауарлары (Патша, А нұсқасы):
# ҚМДБ сертификаты мекеменің өз асына, соустарына (Heinz сияқты жабық соустарды қоса) және өз сусындарына беріледі,
# бірақ бөтен зауыттардың жабық сусындары (Coca-Cola, Fanta, Pepsi, Fuse Tea, Piko, Red Bull, BonAqua), снектері мен
# бір реттік ыдыстары мекеменің «Халал» каталогынан жасырылады (бастапқы дерек ішкі аудитте сақталады).
_MENU_CAT_RE = re.compile(r"wolt|glovo|яндекс|yandex|мәзір|меню|сусын|напит", re.I)
_SAUCE_KEEP_RE = re.compile(
    r"(?:соус|тұздық|кетчуп|майонез|горчиц|аджик|васаби|тартар|тар-тар|песто|терияки|унаги|"
    r"heinz|хайнц|хейнц|calve|кальве|kikkoman|киккоман|tabasco|табаско|sriracha|шрирач|махеев|astoria|астория)",
    re.I,
)
_HOUSE_DISH_RE = re.compile(
    r"(?:\+|бургер|донер|дөнер|шаурм|шашлык|пицц|суши|ролл|\bсет\b|комбо|combo|ланч|обед|завтрак|"
    r"суп|сорпа|плов|палау|лагман|манты|самс|хачапур|хинкал|кебаб|стейк|крылышк|наггетс|стрипс|\bфри\b|картоф|"
    r"салат|паста|вок|\bwok\b|рамен|удон|том\s*ям|хот[\s-]?дог|сэндвич|сендвич|круассан|торт|пирог|пирожн|"
    r"чизкейк|маффин|капкейк|эклер|пончик|донат|десерт|блин|вафл|панкейк|сырник|милкшейк|milkshake|"
    r"фраппучино|frappuccino|молочн\w*\s+ча[йя]|ча[йя]\s+с\s+|бабл|bubble|сироп|"
    r"коктейл|смузи|фреш|латте|капучино|\bраф\b|американо|эспрессо|матча|какао|компот|морс|мохито|"
    r"куриц|говядин|телятин|баранин|лосос|креветк|рыб|тауық|сиыр|қой\s+ет|филе|крылья|ножк|бедро|котлет|бифштекс|"
    r"гарнир|\bрис\b|лапша|пюре|хлеб|лепешк|\bнан\b|бауырсак)",
    re.I,
)
_OWN_CERT_BRAND_RE = re.compile(r"\b(?:zigi|зиги|айс|эмиль|natige|натиже|фудмастер|foodmaster)\b", re.I)
_THIRD_PARTY_DRINK_RE = re.compile(
    r"(?:\bcoca[\s-]?cola\b|кока[\s-]?кола|\bкола\b|\bcola\b|\bfanta\b|\bфанта\b|\bsprite\b|\bспрайт\b|"
    r"\bpepsi\b|\bпепси\b|\bmirinda\b|\bмиринда\b|\b7[\s-]?up\b|севен[\s-]?ап|\bschweppes\b|\bшвепс\b|"
    r"mountain\s*dew|маунтин\s*дью|dr\.?\s*pepper|доктор\s*пеппер|"
    r"\bfuse[\s-]?tea\b|\bфьюз(?:\s*ти|\s*чай)?\b|\blipton\b|\bлиптон\b|\bmaxi[\s-]?tea\b|макси[\s-]?чай|"
    r"\bpiko\b|\bпико\b|\bda[\s-]?da\b|\bдада\b|\bgracio\b|\bграцио\b|\bj7\b|\bдобрый\b|\brich\b|\bрич\b|\bpulpy\b|\bпалпи\b|сады\s+придонья|"
    r"\bred[\s-]?bull\b|ред[\s-]?булл|\bgorilla\b|\bгорилла\b|\bburn\b|\bберн\b|\bmonster(?:\s+energy)?\b|\badrenaline\b|\bадреналин\b|\bflash[\s-]?up\b|\bdizzy\b|\bдиззи\b|энергетик|"
    r"\bbonaqua\b|\bбонаква\b|\btassay\b|\bтассай\b|\bturan\b|\bтуран\b|\bsamal\b|\bсамал\b|\basu\b|\bасу\b|"
    r"\bborjomi\b|\bборжоми\b|\bsaryagash\b|сарыа[гғ]аш|әсем[\s-]?ай|асем[\s-]?ай|\bcalypso\b|набеглави|ессентуки|нарзан|"
    r"\bвода\b|ауыз\s*су|минеральн\w*\s+вод|газ(?:ирован|далғ|далмағ)\w*\s+(?:вод|су))",
    re.I,
)
_THIRD_PARTY_SNACK_RE = re.compile(
    r"(?:\bsnickers\b|\bсникерс\b|\btwix\b|\bтвикс\b|\bmars\b|\bмарс\b|\bbounty\b|\bбаунти\b|"
    r"\bkit[\s-]?kat\b|кит[\s-]?кат|\boreo\b|\bорео\b|\blay['’]?s\b|\bлейс\b|\bpringles\b|\bпринглс\b|"
    r"\borbit\b|\bорбит\b|\bdirol\b|\bдирол\b|alpen\s*gold|raffaello|рафаэлло|ferrero|kinder|киндер|chupa\s*chups|чупа[\s-]?чупс|m&m)",
    re.I,
)
_NONFOOD_MENU_RE = re.compile(
    r"(?:одноразов\w*\s+(?:ложк|вилк|нож|прибор|посуд|контейнер|стакан)|"
    r"^\s*(?:приборы|ложка|вилка|нож|салфетки?|зубочистки?|трубочк[аи]|свечк[аи]|свечи|палочки(?:\s+для\s+суши)?|пакет(?:\s+(?:майка|фирм|бумаж|крафт|полиэт|больш|мален|\d))?)\b|"
    r"\bвлажные\s+салфетки\b|\bтермопакет\b)",
    re.I,
)
_VOL_ML_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:мл|ml)\b", re.I)
_GENERIC_ORG_WORDS = {
    "cafe", "кафе", "coffee", "кофе", "doner", "донер", "дөнер", "burger", "бургер", "pizza", "пицца",
    "sushi", "суши", "house", "food", "kitchen", "market", "маркет", "shop", "store", "restaurant",
    "ресторан", "мейрамхана", "асхана", "halal", "халал", "almaty", "алматы", "astana", "астана",
    "shymkent", "шымкент", "karaganda", "karagandy", "қарағанды", "aktobe", "ақтөбе", "atyrau", "атырау",
}


def _matches_own_org_label(p):
    """Тауар атауында мекеменің өз бренд аты тұрса (мыс. Salam Bro → Salam Cola) — бөтен емес, өз жеке өнімі."""
    org_key = str(p.get("o") or "")
    if not org_key:
        return False
    o = (_S.get("orgs") or {}).get(org_key) or {}
    raw = f"{o.get('t') or ''} {org_key.replace('-', ' ')}"
    name_low = str(p.get("n") or "").lower()
    for w in re.findall(r"[a-zа-яёәғқңөұүһі]{4,}", raw.lower()):
        if w in _GENERIC_ORG_WORDS:
            continue
        if re.search(rf"(?<![a-zа-яёәғқңөұүһі]){re.escape(w)}(?![a-zа-яёәғқңөұүһі])", name_low):
            return True
    return False


def is_third_party_resale(p, is_place=None):
    """Мейрамхана/дәмхана бетіндегі бөтен зауыттық сусын, снек, қара су не бір реттік зат па -> bool.

    Ереже тек тамақтану орындарына/дүкендерге (өндірушілерге ЕМЕС) қолданылады.
    Барлық соустар (Heinz т.б. қоса), комболар, мекеме асханасында жасалған тағамдар мен сусындар САҚТАЛАДЫ.
    """
    if not isinstance(p, dict):
        return False
    if is_place is None:
        is_place = _org_is_place(p.get("o")) or p.get("h") == "restaurant" or bool(_MENU_CAT_RE.search(str(p.get("c") or "")))
    if not is_place:
        return False
    name = str(p.get("n") or "").strip()
    if not name:
        return False
    # 1. Азық-түлік емес ұсақ заттар (бір реттік қасық, шанышқы, пакет, салфетка)
    if p.get("h") == "nonfood" or _NONFOOD_MENU_RE.search(name):
        return True
    # 2. Барлық соустар (соның ішінде Heinz, Calve, Kikkoman сияқты жабық брендті соустар) ҚАЛАДЫ
    if _SAUCE_KEEP_RE.search(name) and not re.search(r"\b(?:сок|шырын|нектар)\b", name, re.I):
        return False
    # 3. Комбо тағамдар, негізгі ас және дәмханада дайындалатын сусындар (милкшейк, фраппучино, компот, морс т.б.) ҚАЛАДЫ
    if _HOUSE_DISH_RE.search(name):
        return False
    # 4. Мекеменің өз брендтік тауары немесе ҚМДБ сертификаты бар отандық сусын/сүт брендтері ҚАЛАДЫ
    if _OWN_CERT_BRAND_RE.search(name) or _matches_own_org_label(p):
        return False
    # 5. Бөтен зауыттық сусындар, шырындар, энергетиктер, бөтелкедегі қара сулар
    if _THIRD_PARTY_DRINK_RE.search(name):
        return True
    # 6. Бөтен қапталған тәтті/снектер (тек мл көлемді кофе/сусын болмаса, мыс. «Баунти 300 мл» — кофе сусыны)
    if _THIRD_PARTY_SNACK_RE.search(name) and not _VOL_ML_RE.search(name):
        return True
    return False


def _is_hidden_product(p, is_place=None):
    """Қосымша беті мен іздеуден жасырылатын тауар ма (pork немесе мейрамханадағы бөтен зауыт тауары)."""
    if not isinstance(p, dict):
        return True
    if p.get("h") == "pork":
        return True
    return is_third_party_resale(p, is_place=is_place)


def visible_product_count():
    """Қосымша беттерінде көрінетін (жасырылмаған) зерттелген тауарлар саны (жадта кэштеледі)."""
    prods = _S.get("products") or {}
    if not prods:
        return 0
    key = (_S.get("stamp", ""), len(prods))
    cached = _S.get("vis_count")
    if cached and cached[0] == key:
        return cached[1]
    cnt = sum(1 for p in prods.values() if not _is_hidden_product(p))
    _S["vis_count"] = (key, cnt)
    return cnt


def hidden_audit_products(org_key=None, statuses=("pork",), include_resale=False):
    """Қосымша беттерінен жасырылған, бірақ базада/жадта бастапқы статусы сақталған тауарларды ішкі аудит үшін қайтарады."""
    wanted = set(statuses or ())
    out = []
    for p in (_S.get("products") or {}).values():
        if org_key and p.get("o") != org_key:
            continue
        is_pork_match = bool(wanted and p.get("h") in wanted)
        is_resale_match = bool(include_resale and is_third_party_resale(p))
        if not is_pork_match and not is_resale_match:
            continue
        out.append({
            "id": p.get("i", ""),
            "org": p.get("o", ""),
            "name": p.get("n", ""),
            "category": p.get("c", ""),
            "weight": p.get("w", ""),
            "barcode": p.get("b", ""),
            "original_status": p.get("h", ""),
            "hidden_reason": "pork" if is_pork_match else "third_party_resale",
            "note": p.get("t", ""),
        })
    return out


def live_status(p, today=None, company=None):
    """-> (код, күні ДД.АА.ЖЖЖЖ). ҚМДБ сертификаты бүтін мекемеге беріледі; бөтен зауыттық сусындарға мейрамхана сертификаты таралмайды."""
    code = p["h"]
    if code == "nonfood":
        return "nonfood", ""
    if code == "pork":
        return "pork", ""
    if is_third_party_resale(p):
        if _NONFOOD_MENU_RE.search(str(p.get("n") or "")):
            return "nonfood", ""
        if is_plain_water(p):
            return "water", ""
        return "none", ""
    if code in ("none", "unclear") and is_plain_water(p):
        return "water", ""
    today_iso = today or datetime.date.today().isoformat()
    if company is not None or p.get("q"):
        c = company if company is not None else _company(p.get("q"))
        if not c:
            return ("unclear", "") if code in ("listed", "restaurant", "unlisted", "expired") else (code, "")
        end = str(c.get("certificate_expires_iso") or "")[:10]
        dmy = ".".join(reversed(end.split("-"))) if end else ""
        alive = bool(end) and end >= today_iso and not c.get("is_stopped") and str(c.get("status") or "") not in ("stopped", "revoked")
        if alive:
            is_place = (c.get("category_type") == "restaurant") or (code == "restaurant")
            return ("restaurant" if is_place else "listed"), dmy
        return "expired", dmy
    # ҚМДБ бүтін мекемеге береді: мекеменің белсенді ҚМДБ сертификаты бар болса, оның өз азық-түлік тауарлары мен соустары халал!
    org_alive, org_dmy, is_place = _active_org_cert(p.get("o"), today_iso)
    if org_alive:
        return ("restaurant" if is_place else "listed"), org_dmy
    if code not in ("listed", "restaurant", "unlisted", "expired"):
        return code, ""
    return "unclear", ""


def status_text(code, date, lang="kz"):
    s = _TEXT["ru" if lang == "ru" else "kz"][code].format(d=date)
    return s.replace(" ()", "").replace(" (до )", "").replace(" ( дейін)", "").replace(",  дейін жарамды", "").replace(", действует до ", ", действует до " if date else "") if not date else s


# Ескертпеде қызметтік сөздер де бар («Ayan-да қоймада жоқ», «суреті ЖИ-мен салынған»): экранға тек тауардың өзі туралысы шығады.
_FOR_READER = re.compile(r"^(Құрам|Компания|Каталогта шошқа|Сайтында:|Мәзірдегі сипаттамасы|Басқа өндіруші|Кім жасағаны|Пастерленген|Тауық еті)")


def reader_note(note):
    return " ".join(s for s in re.split(r"(?<=\.)\s+(?=[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ])", note or "") if _FOR_READER.match(s))


_BRAND_CITIES = re.compile(
    r"^(?:Алматы|Астана|Шымкент|Қарағанды|Караганда|Ақтөбе|Актобе|Атырау|Ақтау|Актау|"
    r"Тараз|Түркістан|Туркестан|Павлодар|Семей|Өскемен|Орал|Уральск|Қостанай|Костанай|"
    r"Қызылорда|Кызылорда|Петропавл|Петропавловск|Көкшетау|Кокшетау|Талдықорған|Талдыкорган|"
    r"Жезқазған|Жезказган|Есік|Қаскелең|Қордай|Сарыағаш|Екібастұз|Теміртау|Рудный|"
    r"Қонаев|Конаев|Қапшағай|Капчагай|Талғар|Талгар|Балқаш|Балхаш|Жаңаөзен|Жанаозен|"
    r"Құлсары|Кульсары|Сәтбаев|Сатпаев|Степногорск|Риддер|Ақсу|Аксу|Шу|Арыс|Жетісай|Жетысай|"
    r"Меркі|Мерке|Аягөз|Аягоз|Зайсан|Байқоңыр|Байконур|Ақсай|Аксай|Кентау|Ленгер|Шардара|"
    r"Жаркент|Текелі|Текели|Үшарал|Ушарал|Арал|Қазалы|Казалы|Хромтау|Қандыағаш|Кандыагаш|"
    r"Шалқар|Шалкар|Лисаковск|Арқалық|Аркалык|Щучинск|Бурабай|Атбасар|Шахтинск|Саран|"
    r"Бішкек|Бишкек|Ош|Жалал-Абад|Чүй|Чуй|Токмок|Қарақол|Каракол|"
    r"Ташкент|Самарқанд|Самарканд|Бұхара|Бухара|Ферғана|Фергана|Наманган|Андижан|"
    r"Мәскеу|Москва|Санкт-Петербург|Новосибирск|Омбы|Омск|Барнаул|Екатеринбург|Челябинск|"
    r"Қазан|Казань|Уфа|Самара|Краснодар|Красноярск|Тюмень|Томск|Пермь|Белгород|Воронеж|"
    r"Ростов|Саратов|Волгоград|Орынбор|Оренбург|Астрахань|Ставрополь|Минск|Гродно|Брест|"
    r"Ыстамбұл|Стамбул|Анкара|Дубай|Баку|Тбилиси|Киев|"
    r"Қазақстан|Казахстан|Беларусь|Ресей|Россия|Өзбекстан|Узбекистан|Түркия|Турция|"
    r"Қырғызстан|Кыргызстан|БАӘ|ОАЭ|Қытай|Китай|Германия|Польша|Украина|РФ|КР|ҚР|РК)(?:\s+облысы|\s+обл\.?|\s+қ\.|\s+қаласы)?$",
    re.I,
)
_BRAND_LOC_MARKER = re.compile(r"(?:\bоблысы\b|\bобл\.?|\bауданы\b|\bқаласы\b|\bқ\.|\bг\.|\bгород\b|\bрайон\b|\bр-н\b)", re.I)
_BRAND_CO_MARKER = re.compile(r"(?:\bЖШС\b|\bТОО\b|\bАО\b|\bИП\b|\bЖК\b|\bПК\b|\bООО\b|\bОсОО\b|\bОАО\b|\bЗАО\b|\bLTD\b|\bLLC\b|bottlers|group|foods|factory|holding|company|зауыт|завод|комбинат|фабрик)", re.I)


def clean_brand_title(title):
    """Брендтің ресми негізгі атауы: тауар тізімдері мен қала/заңды жақшаларын алып тастайды («Zigi-Zagi, Zigi-Чай, Zigi Cola» → «Zigi-Zagi»)."""
    s = re.sub(r"\s+", " ", str(title or "")).strip()
    if not s:
        return ""
    # 1. Заңды тұлға префиксімен келген атау: «ИП «Пудинов С.Л.» (BELSTAR KZ)» → «BELSTAR KZ»,
    #    бірақ жақшада қала/ел тұрса («ОсОО «Ал-Халал» (Бішкек)») → «Ал-Халал»!
    m_legal = re.match(
        r"^(?:ИП|ТОО|АО|ЖК|ЖШС|КХ|ФХ|ШҚ|ПК|ТМ|СПК|ООО|ОсОО|ОАО|ЗАО)\s+[«\"“]([^«»\"“”]+)[»\"”]\s*(?:\(([^()]{2,40})\))?$",
        s, re.I,
    )
    if m_legal:
        g1 = m_legal.group(1).strip()
        g2 = (m_legal.group(2) or "").strip()
        if g2 and not _BRAND_CITIES.match(g2) and not _BRAND_LOC_MARKER.search(g2):
            return g2
        return g1

    # 2. Үш не одан көп тауар/қосалқы бренд + соңында қала емес өндіруші жақшасы:
    #    «Maxi чай, Garden, Daily Fresh, Lime Time, Happy (Galanz bottlers)» → «Galanz bottlers»,
    #    бірақ ««Ал-Халал», «Рахат», «Тума», «Умка» (Бішкек)» сияқты қала жақшасын ЕШҚАШАН бренд ретінде алмайды!
    m_multi = re.match(r"^([^()]+)\(([^()]{2,50})\)$", s)
    if m_multi:
        before, inside = m_multi.group(1).strip(), m_multi.group(2).strip()
        parts_before = [x.strip() for x in re.split(r"[,;]", before) if x.strip()]
        inside_first = re.split(r"[,;]", inside, maxsplit=1)[0].strip()
        inside_clean = re.sub(r"\s+(?:ЖШС|ТОО|АО|ИП|ЖК|ПК|ООО|ОсОО|ОАО|ЗАО|LTD|LLC)$", "", inside_first, flags=re.I).strip()
        quoted_before = before.startswith(("«", "\"", "“"))
        if (
            len(parts_before) >= 3
            and inside_clean
            and not _BRAND_CITIES.match(inside_clean)
            and not _BRAND_LOC_MARKER.search(inside_clean)
            and (not quoted_before or _BRAND_CO_MARKER.search(inside_first))
        ):
            return inside_clean

    # 3. Тырнақшамен басталатын атаулар (ішіндегі «AS’SORTI» / «Al’zara» апострофын үзбейді)
    m_g = re.match(r"^«\s*([^«»]+?)\s*»(.*)$", s) or re.match(r"^[“\"]\s*([^“”\"]+?)\s*[”\"](.*)$", s)
    if m_g:
        inner, rest = m_g.group(1).strip(), m_g.group(2).strip()
        if len(inner) == 2 and rest and not re.match(r"^[,;«\"“]|^(?:ЖК|ЖШС|ШҚ|ИП|ТОО|АО|ПК)\b", rest, re.I):
            w = rest.split()[0]
            if w and not _BRAND_CITIES.match(w):
                return f"{inner} {w}"
        if inner:
            return inner

    # 4. Қала/жақшаны алып тастау, кейін үтірден бөлу
    no_paren = re.sub(r"\s*\([^()]*\)", "", s).strip()
    if len(no_paren) >= 2:
        s = no_paren
    s = re.split(r"[,;]", s, maxsplit=1)[0].strip()
    if len(s) >= 2 and ((s[0] == "«" and s[-1] == "»") or (s[0] in "\"“‘" and s[-1] in "\"”’")):
        s = s[1:-1].strip()
    elif s.startswith("«") and "»" not in s:
        s = s.lstrip("«").rstrip("»\"”’' ")
    elif s.endswith("»") and "«" not in s:
        s = s.rstrip("»").strip()
    return s.strip()


def org_product_count(org_key):
    """Мекеменің қосымшада көрінетін зерттелген тауарларының жалпы саны."""
    if not org_key:
        return 0
    counts = _S.get("org_counts")
    if isinstance(counts, dict) and org_key in counts:
        return int(counts[org_key])
    return sum(1 for p in (_S.get("products") or {}).values() if p.get("o") == org_key and not _is_hidden_product(p))


def card(p, today=None):
    """Қосымша көрсететін тауар карточкасы (баға көрсетілмейді)."""
    code, date = live_status(p, today)
    org = _S["orgs"].get(p["o"]) or {}
    return {"id": p["i"], "name": p["n"], "weight": "" if p["w"].lower() in p["n"].lower() else p["w"], "price": "", "barcode": p["b"], "org": p["o"], "org_title": clean_brand_title(org.get("t", "")),
            "org_total": org_product_count(p["o"]),
            "status": code, "until": date, "note": reader_note(p["t"]), "photos": [f"{PHOTO_URL}/{p['o']}/{i}" for i in p["f"]]}  # соңына _320.webp не _1080.webp жалғанады


# ── Іздеу ────────────────────────────────────────────────────────────────────

def by_barcode(code):
    """Штрихкодтың дәл өзі ғана; 12 таңбалы UPC мен алдына 0 қосылған EAN-13 — бір код."""
    code = str(code or "")
    codes = _S.get("codes") or {}
    p = _S["products"].get(codes.get(code) or codes.get("0" + code if len(code) == 12 else code.lstrip("0").zfill(12)) or "")
    if p and _is_hidden_product(p):
        return None
    return p


def org_of(qmdb_id):
    """ҚМДБ жазбасы зерттелген мекеменікі ме -> кілт не ""."""
    ids, one = _S.get("ids") or {}, re.sub(r"^c_|#.*$", "", str(qmdb_id or ""))  # телефон көшірмесінде «c_18907», филиалда «18907#b2»
    return ids.get(one) or next((ids[str(i)] for i in (_company(one) or {}).get("source_ids") or [] if str(i) in ids), "") if ids and one else ""


def verdict(products, today=None):
    """Бір брендтің көрінетін тауарларының мәртебесі -> ok | unlisted | expired | none | unclear | mixed | "". Жасырын тауарлар қосылмайды."""
    visible = [p for p in (products or []) if not _is_hidden_product(p)]
    codes = {live_status(p, today)[0] for p in visible} - {"nonfood", "water", "pork"}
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
    """ҚМДБ сертификаты белсенді емес (мерзімі өткен/жоқ) мекемелер -> {ҚМДБ жазбасы: verdict}. Белсенді ҚМДБ мекемесінің барлық тауары халал."""
    mine, out = {}, {}
    for p in _S["products"].values():
        if _is_hidden_product(p):
            continue
        mine.setdefault(p["o"], []).append(p)
    for key, products in mine.items():
        v = verdict(products, today)
        if v not in ("ok", "unlisted", ""):
            for i in _S["orgs"][key]["ids"]:
                out[i] = out[str((_company(i) or {}).get("id") or i)] = v
    return out


def brand_aliases():
    """Паспорттардағы бренд баламалары («Басқа атаулары», «Сауда маркасы», «Бренд / атауы») -> {ҚМДБ id: [алиас, ...]}.
    Сканердің офлайн OCR индексін кеңейтеді (телефонсыз)."""
    out = {}
    for o in (_S.get("orgs") or {}).values():
        parts = [s for s in _org_alias_values(o) if len(s) >= 3]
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
        if not p or _is_hidden_product(p):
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
    mine = [p for p in _S["products"].values() if p["o"] == key and not _is_hidden_product(p)]
    return {"org": key, "title": clean_brand_title(_S["orgs"][key]["t"]) or _S["orgs"][key]["t"], "named": bool(named), "verdict": verdict(near or mine, today), "total": len(mine),
            "products": [card(p, today) for p in near], "qmdb_id": next((p["q"] for p in near + mine if p["q"]), "")}


def orgs_in(text, qmdb_ids=()):
    """Сұрақта аталған зерттелген мекемелер -> [кілт]; qmdb_ids — ҚМДБ базасынан табылған жазбалар."""
    if not _S["brands"]:
        return []
    titles, brands = _S["brands"]
    out = [titles[n] for n in brands.asked(text)]
    short_orgs = _S.get("short_orgs") or {}
    if short_orgs and text:
        key_raw = _key(text)
        ws = re.findall(r"[a-z0-9]+", key_raw)
        if ws:
            index = (_S.get("index") or ({},))[0]
            other_toks = [t for t in _tokens(text) if t in index]
            for w in dict.fromkeys(ws):
                if len(w) != 3 or w not in short_orgs:
                    continue
                for k in short_orgs[w]:
                    if k in out:
                        continue
                    if len(ws) == 1 or re.search(rf"(?:^|\W){re.escape(w)}\s*:", key_raw):
                        out.append(k)
                    elif len(ws) <= 12 and (
                        other_toks
                        or re.search(r"халал|халяль|харам|сертификат|өнім|тауар|мекеме|бренд|продукт|товар|halal", text, re.I)
                    ):
                        out.append(k)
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
    # Түрін білдіретін сөз («балмұздағы», «сусыны») және қаптама саны («120», «500») тауардың атауында жазылмауы мүмкін: табылмаса да, көп кемітпейді.
    opt_words = set(_KINDS) | {w for w in asked if w.isdigit()}
    whole = sum(idf[w] if w in index else rare for w in asked if w not in opt_words) + sum(idf.get(w, rare) for w in asked if w in opt_words and w in index)
    kinds = [w for w in asked if w in opt_words]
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
        full = max(1e-6, whole - sum(idf[w] * 0.8 for w in kinds if w in index and w not in words))
        if orgs:
            good = s / full >= 0.45
        else:  # мекемесі аталмаса, талап қатаң: сұрақтың барлық сөзі дерлік сол тауарда болуы керек
            sure = [w for w in hit if w not in kinds and w not in _PLAIN]
            good = s / full >= 0.8 and (len(hit) >= 2 and bool(set(hit) - set(kinds)) or bool(sure) and sure[0] in quoted and len(index[sure[0]]) <= 25)
        if good:
            p = _S["products"][keys[n][0]]
            if _is_hidden_product(p):
                continue
            out.append((-round(s, 3), -len(named.intersection(hit)), not p["f"], len([w for w in words if w not in hit]), len(p["n"]), p["i"]))
    out.sort()
    if out:
        q_norm = _norm(text)
        q_after_colon = _norm(text.split(":", 1)[1]) if ":" in (text or "") else []
        exact = []
        for x in out:
            p = _S["products"][x[-1]]
            pn = _norm(p["n"])
            pnw = _norm(f"{p['n']} {p['w']}")
            if q_norm and (pn == q_norm or pnw == q_norm):
                exact.append(x)
            elif q_after_colon and (pn == q_after_colon or pnw == q_after_colon):
                exact.append(x)
        if exact:
            out = exact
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
    return found[:limit]


def brand_products(org_key, today=None, limit=12):
    """Брендтің барлық жасырын емес зерттелген тауарлары (белсенді де, мерзімі өткен де — суреттілері алда)."""
    if not org_key or not _S.get("products"):
        return []
    mine = [p for p in _S["products"].values() if p["o"] == org_key and not _is_hidden_product(p)]
    mine.sort(key=lambda p: (not p.get("f"), (p.get("n") or "").lower()))
    return [card(p, today) for p in mine[:limit]]


def resolve_orgs(brand_query, qmdb_ids=(), limit=3):
    """Бренд атауынан зерттелген мекеме кілттерін табады: нақты + тіл ережесіз fuzzy сәйкестік (Озурт ↔ Ozyurt / Ozyurt Food)."""
    exact = list(orgs_in(brand_query, qmdb_ids))
    out = list(exact)
    q_clean = re.sub(r"[^a-z0-9]+", " ", _key(brand_query or "")).strip()
    org_names_idx = _S.get("org_names_idx") or []
    names_by_org = dict(org_names_idx)

    def _org_score(k):
        cands = names_by_org.get(k) or []
        if not q_clean or not cands:
            return 100.0 if k in exact else 0.0
        q_words = q_clean.split()
        best = 0.0
        for cname in cands:
            r = _fuzzy_ratio(q_clean, cname)
            if r > best:
                best = r
            if len(q_words) == 1 and len(q_clean) >= 4:
                cwords = cname.split()
                if len(cwords) >= 2 and len(cwords[0]) >= 4:
                    r0 = _fuzzy_ratio(q_clean, cwords[0])
                    if r0 >= 84.0 and (r0 - 2.0) > best:
                        best = r0 - 2.0
        return best

    if q_clean and len(q_clean) >= 4 and org_names_idx:
        q_words = q_clean.split()
        fuzzy_hits = []
        for k, cand_names in org_names_idx:
            if k in out:
                continue
            best = _org_score(k)
            if best >= 82.0:
                fuzzy_hits.append((best, org_product_count(k), k))
        # Егер бүтін жолмен табылмаса (мыс. «Озурт халал ма?»), ұзын жеке бренд сөздерін тексереміз (тіл ережесіз)
        if not out and not fuzzy_hits and 2 <= len(q_words) <= 5:
            cand_tokens = [w for w in q_words if len(w) >= 5 and w not in _COMMON and w not in _ORDINARY and w not in _ALONE]
            for tok in cand_tokens:
                for k, cand_names in org_names_idx:
                    best = 0.0
                    for cname in cand_names:
                        cwords = cname.split()
                        if len(cwords) == 1 and len(cwords[0]) >= 4:
                            r = _fuzzy_ratio(tok, cwords[0])
                            if r > best:
                                best = r
                        elif len(cwords) >= 2 and len(cwords[0]) >= 4:
                            r0 = _fuzzy_ratio(tok, cwords[0])
                            if r0 >= 86.0 and (r0 - 2.0) > best:
                                best = r0 - 2.0
                    if best >= 86.0:
                        fuzzy_hits.append((best, org_product_count(k), k))
        fuzzy_hits.sort(key=lambda x: (-x[0], -x[1], x[2]))
        for _, _, k in fuzzy_hits:
            if k not in out:
                out.append(k)
    if len(out) > 1 and q_clean:
        out.sort(key=lambda k: (-round(_org_score(k), 1), k not in exact, -org_product_count(k), k))
    return out[:limit]


def _fuzzy_find_in_orgs(product_query, orgs, limit=MAX_CARDS):
    """Белгілі мекеме ішінен тауарды дәл не тіл ережесіз таңбалық ұқсастықпен табады."""
    hits = find(product_query, orgs, limit=limit)
    if hits or not orgs or not (product_query or "").strip():
        return hits
    q_clean = re.sub(r"[^a-z0-9]+", " ", _key(product_query)).strip()
    if len(q_clean) < 3:
        return []
    q_words = [w for w in q_clean.split() if len(w) >= 3]
    org_set = set(orgs)
    scored = []
    for p in (_S.get("products") or {}).values():
        if p.get("o") not in org_set or _is_hidden_product(p):
            continue
        pname = re.sub(r"[^a-z0-9]+", " ", _key(f"{p.get('n') or ''} {p.get('c') or ''}")).strip()
        if not pname:
            continue
        score = _fuzzy_ratio(q_clean, pname)
        if q_words:
            pwords = pname.split()
            if pwords:
                tok_avg = sum(max(_fuzzy_ratio(qw, pw) for pw in pwords) for qw in q_words) / len(q_words)
                if tok_avg > score:
                    score = tok_avg
        if score >= 80.0:
            scored.append((-round(score, 2), not p.get("f"), len(p.get("n") or ""), p))
    scored.sort(key=lambda x: (x[0], x[1], x[2]))
    return [x[3] for x in scored[:limit]]


def _build_org_entries(orgs, lang="kz", today=None):
    """Мекемелердің паспорттық қысқаша дерегі (сертификаттар, жалпы саны, сипаттама, фактілер)."""
    ru = lang == "ru"
    entries = []
    for k in orgs:
        o = (_S.get("orgs") or {}).get(k)
        if not o:
            continue
        mine = [p for p in (_S.get("products") or {}).values() if p["o"] == k and not _is_hidden_product(p)]
        counts = {}
        for p in mine:
            s = status_text(*live_status(p, today), lang)
            counts[s] = counts.get(s, 0) + 1
        entry = {
            "org_key": k,
            "company": clean_brand_title(o["t"]) or o["t"],
            "products_total": len(mine),
            "products_by_status": counts,
            "certificates": _certificates(o, lang, today),
            "about": _PHONE.sub("", o["ru"] if ru and o["ru"] else o["kz"])[:1500],
            "facts": _facts(o),
        }
        entries.append(entry)
    return entries


def _semantic_hybrid_orgs(query_text, lexical_orgs, limit=3):
    """`SEMANTIC_INDEX_ENABLED=1` қосылғанда ғана 3 072-dim векторлық индекстен мекемені толықтырып табады."""
    base = list(lexical_orgs or [])
    if base or not (query_text or "").strip():
        return base[:limit]
    try:
        import semantic_index

        if not semantic_index.is_semantic_index_enabled():
            return []
        idx = semantic_index.get_live_index()
        if idx is None:
            return []
        qvec = semantic_index.embed_query(query_text)
        if qvec is None:
            return []
        hits = idx.search(qvec, kind="org", top_k=max(limit, 5), min_score=0.73)
        orgs_map = _S.get("orgs") or {}
        sem_keys = []
        for h in hits:
            ok = h.get("org_key") or ""
            if not ok and h.get("qmdb_ids"):
                ok = next((org_of(qid) for qid in h["qmdb_ids"] if org_of(qid)), "")
            if ok and ok in orgs_map and ok not in sem_keys:
                sem_keys.append(ok)
        return sem_keys[:limit]
    except Exception:
        return base[:limit]


def _semantic_hybrid_products(query_text, lexical_prods, org_keys=(), limit=MAX_CARDS):
    """`SEMANTIC_INDEX_ENABLED=1` қосылғанда ғана дәл/RapidFuzz нәтижелерін 3 072-dim векторлық іздеумен RRF арқылы біріктіреді."""
    base = list(lexical_prods or [])
    if not (query_text or "").strip():
        return base[:limit]
    try:
        import semantic_index

        if not semantic_index.is_semantic_index_enabled():
            return base[:limit]
        # Дәл сәйкестік жеткілікті табылса, қосымша API шақырмаймыз
        if len(base) >= 3:
            return base[:limit]
        idx = semantic_index.get_live_index()
        if idx is None:
            return base[:limit]
        qvec = semantic_index.embed_query(query_text)
        if qvec is None:
            return base[:limit]
        hits = idx.search(
            qvec,
            kind="product",
            org_keys=set(org_keys) if org_keys else None,
            top_k=max(limit * 2, 16),
            min_score=0.70 if org_keys else 0.72,
        )
        prods_map = _S.get("products") or {}
        sem_ids = [
            h["product_id"]
            for h in hits
            if h.get("product_id") in prods_map and not _is_hidden_product(prods_map[h["product_id"]])
        ]
        if not sem_ids:
            return base[:limit]
        lex_ids = [p["i"] for p in base if p.get("i") in prods_map]
        fused_ids = semantic_index.fuse_rrf(lex_ids, sem_ids, limit=limit)
        return [prods_map[pid] for pid in fused_ids if pid in prods_map]
    except Exception:
        return base[:limit]


def look_structured(brand="", product="", mode="auto", query="", lang="kz", qmdb_ids=(), today=None):
    """ЖИ құралынан келген таза құрылымды сұрауды өңдейді (жалғаусыз, стоп-сөзсіз, `_asks_product` эвристикасынсыз).

    mode:
      - 'catalog': брендтің зерттелген тауарлар каталогын (12-ге дейін карточка) және мекеме дерегін қайтарады.
      - 'product': нақты тауар/тағам іздейді; бренд табылып тауар табылмаса ғана not_found қайтарады.
      - 'about': мекеме тарихы, иесі, фактілері мен сертификаттары.
      - 'auto': берілген аргументтерге қарай автоматты таңдайды.
    """
    ru = lang == "ru"
    brand_q = str(brand or "").strip()
    prod_q = str(product or "").strip()
    raw_q = str(query or "").strip()
    m = str(mode or "auto").strip().lower()
    if m not in ("catalog", "product", "about", "auto"):
        m = "auto"
    if m == "auto":
        if brand_q and not prod_q:
            m = "catalog"
        elif prod_q:
            m = "product"

    # 1. Штрих-код дәл берілсе — бірден қайтарамыз
    bc_text = prod_q or raw_q
    code = re.search(r"(?<!\d)\d{8,14}(?!\d)", bc_text)
    if code:
        bp = by_barcode(code[0])
        if bp:
            c = card(bp, today)
            s = status_text(c["status"], c["until"], lang)
            res = {
                "rule": _RULE["ru" if ru else "kz"],
                "products": [{k: v for k, v in {"name": f"{c['name']} {c['weight']}".strip(), "company": c["org_title"], "status": s, "note": bp.get("t", "")}.items() if v}],
                "products_by_status": {s: 1},
            }
            return res, [c]

    if brand_q or m != "product":
        orgs = _semantic_hybrid_orgs(brand_q or raw_q, resolve_orgs(brand_q or raw_q, qmdb_ids=qmdb_ids, limit=3), limit=3)
    else:
        orgs = resolve_orgs(raw_q, qmdb_ids=qmdb_ids, limit=3) if raw_q else []

    def _pick_catalog_cards(org_keys):
        with_prods = [k for k in org_keys if org_product_count(k) > 0]
        if not with_prods:
            return []
        return brand_products(with_prods[0], today=today, limit=MAX_CARDS)

    # 2. Каталог немесе мекеме туралы режим (ЖИ нақты таңдаған)
    if m == "catalog":
        if not orgs:
            # Егер ЖИ brand өрісіне тауар атауын жазып жіберсе, бүкіл базадан тексеріп көреміз
            fallback_hits = _semantic_hybrid_products(brand_q or raw_q, find(brand_q or raw_q, (), limit=MAX_CARDS), (), limit=MAX_CARDS)
            if not fallback_hits:
                return None, []
            cards = [card(p, today) for p in fallback_hits]
            notes = {p["i"]: p["t"] for p in fallback_hits}
            res = {"rule": _RULE["ru" if ru else "kz"], "products": [
                {k: v for k, v in {"name": f"{c['name']} {c['weight']}".strip(), "company": c["org_title"], "status": status_text(c["status"], c["until"], lang), "note": notes.get(c["id"], "")}.items() if v}
                for c in cards
            ]}
            return res, cards
        cards = _pick_catalog_cards(orgs)
        res = {
            "rule": _RULE["ru" if ru else "kz"],
            "companies": _build_org_entries(orgs, lang=lang, today=today),
        }
        if cards:
            res["catalog_shown_count"] = len(cards)
            res["catalog_preview"] = [f"{c['name']} {c['weight']}".strip() for c in cards]
        return res, cards

    if m == "about":
        if not orgs:
            return None, []
        return {"rule": _RULE["ru" if ru else "kz"], "companies": _build_org_entries(orgs, lang=lang, today=today)}, []

    # 3. Нақты тауар іздеу режимі (m == "product")
    if m == "product":
        search_txt = f"{brand_q} {prod_q}".strip() or raw_q
        lex_prods = _fuzzy_find_in_orgs(prod_q or search_txt, orgs, limit=MAX_CARDS) if orgs else find(search_txt, (), limit=MAX_CARDS)
        products = _semantic_hybrid_products(prod_q or search_txt, lex_prods, org_keys=orgs, limit=MAX_CARDS)
        if not products and orgs:
            global_hits = _semantic_hybrid_products(search_txt, find(search_txt, (), limit=MAX_CARDS), (), limit=MAX_CARDS)
            if global_hits:
                products = global_hits
                orgs = list(dict.fromkeys(p["o"] for p in global_hits if p.get("o") in _S["orgs"]))[:3]
        if products:
            cards = [card(p, today) for p in products]
            notes = {p["i"]: p["t"] for p in products}
            say = lambda c: {k: v for k, v in {"name": f"{c['name']} {c['weight']}".strip(), "company": c["org_title"], "status": status_text(c["status"], c["until"], lang),
                                               "price": c["price"], "note": notes.get(c["id"], "")}.items() if v}
            counts = {}
            for c in cards:
                s = status_text(c["status"], c["until"], lang)
                counts[s] = counts.get(s, 0) + 1
            return {"rule": _RULE["ru" if ru else "kz"], "products": [say(c) for c in cards], "products_by_status": counts}, cards
        if orgs:
            res = {
                "rule": _RULE["ru" if ru else "kz"],
                "companies": _build_org_entries(orgs, lang=lang, today=today),
                "not_found": "Сұралған нақты тауар біздің зерттеуде табылмады" if not ru else "Спрошенный конкретный товар в нашем исследовании не найден",
            }
            return res, []
        return None, []

    # 4. Auto режим (жалғыз шикі query келгенде — ешқандай `_asks_product` бұғаттауынсыз!)
    products = [] if PLACE.search(raw_q) else _semantic_hybrid_products(raw_q, find(raw_q, orgs), org_keys=orgs, limit=MAX_CARDS)
    if not products and orgs and not PLACE.search(raw_q) and not ABOUT.search(raw_q):
        global_hits = _semantic_hybrid_products(raw_q, find(raw_q, ()), (), limit=MAX_CARDS)
        if global_hits:
            products = global_hits
            orgs = list(dict.fromkeys(p["o"] for p in global_hits if p.get("o") in _S["orgs"]))[:3]
    if not products and not orgs:
        return None, []
    brand_only_cards = False
    if products:
        cards = [card(p, today) for p in products]
    elif orgs and not PLACE.search(raw_q) and not ABOUT.search(raw_q):
        cards = _pick_catalog_cards(orgs)
        brand_only_cards = bool(cards)
    else:
        cards = []
    notes = {p["i"]: p["t"] for p in products}
    say = lambda c: {k: v for k, v in {"name": f"{c['name']} {c['weight']}".strip(), "company": c["org_title"], "status": status_text(c["status"], c["until"], lang),
                                       "price": c["price"], "note": notes.get(c["id"], "")}.items() if v}
    res = {"rule": _RULE["ru" if ru else "kz"]}
    if cards and not brand_only_cards:
        res["products"] = [say(c) for c in cards]
        counts = {}
        for c in cards:
            s = status_text(c["status"], c["until"], lang)
            counts[s] = counts.get(s, 0) + 1
        res["products_by_status"] = counts
    if orgs and (not cards or brand_only_cards or ABOUT.search(raw_q)):
        res["companies"] = _build_org_entries(orgs, lang=lang, today=today)
    return res, cards


def look(text, lang="kz", qmdb_ids=(), today=None):
    """Чат сұрағына зерттелген деректен табылғаны -> (модельге берілетін нәтиже не None, карточкалар)."""
    return look_structured(query=text, mode="auto", lang=lang, qmdb_ids=qmdb_ids, today=today)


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
    return {w for k in orgs for f in [_S["orgs"][k]["t"], k.replace("-", " ")] + _org_alias_values(_S["orgs"][k]) for w in _tokens(f)}


# ── Мекеме беті (/v1/org) ────────────────────────────────────────────────────

_DETAIL_CACHE = {}  # key -> (monotonic_ts, raw_org_doc)
_DETAIL_TTL_S = 300
_DETAIL_MAX = 256
_MANUF_RE = re.compile(r"өндіруші|өндіріс|зауыт|фабрика|комбинат|цех|производ|завод|птицефабрик|молзавод|құс\s+фабрик|шұжық\s+өнд", re.I)
_REST_RE = re.compile(r"кафе|мейрамхана|ресторан|бургер|фаст|асхана|донер|пицц|суши|кофейн|шайхана|кондитер|пекарн|наубайхана|кулинар|тамақтан|қоғамдық|стрит-фуд", re.I)
_STORE_RE = re.compile(r"дүкен|магазин|маркет|супермаркет|бутик|лавка", re.I)


def is_manufacturer(qmdb_id):
    """Зерттелген паспорты бойынша ҚМДБ жазбасы қапталған тауар өндірушісі ме -> True / False / None."""
    key = org_of(qmdb_id)
    if not key:
        return None
    o = (_S.get("orgs") or {}).get(key) or {}
    type_text = " ".join(fv for fn, fv, _, _ in (o.get("f") or []) if fn in ("Түрі", "Қызмет түрі", "Не сатады"))
    if _MANUF_RE.search(type_text):
        return True
    if _REST_RE.search(type_text) or _STORE_RE.search(type_text):
        return False
    prods = [p for p in (_S.get("products") or {}).values() if p["o"] == key]
    if prods and not any(p["h"] == "restaurant" for p in prods):
        return True
    return None


def _cap_first(s):
    s = (s or "").strip()
    return s[0].upper() + s[1:] if s else ""


def _short_kind(fields, category, lang):
    """Карточка тақырыбының астындағы қысқа қызмет түрі («Бургерхана», «Шұжық өндірушісі»)."""
    ru = lang == "ru"
    for fn, fv, _, _ in fields:
        if fn in ("Түрі", "Қызмет түрі") and fv:
            # Жақша ішіндегі үтірлерді бөлмей, сыртқы бөлгіштерден кесеміз және артық жақшаны тазалаймыз
            cleaned = re.sub(r"\([^)]*\)", "", str(fv)).strip() or str(fv)
            parts = [p.strip(" ()[]«»\"'") for p in re.split(r"[,;/]+", cleaned) if p.strip(" ()[]«»\"'")]
            if not parts:
                continue
            pick = parts[-1] if len(parts) > 1 and len(parts[-1]) <= 28 else parts[0]
            pick = re.sub(r"\s+желісі$", "", pick, flags=re.I).strip(" ()[]«»\"'")
            if 2 <= len(pick) <= 34:
                return _cap_first(pick)
    defaults = {
        "restaurant": "Ресторан / кафе" if ru else "Кафе · тамақтану",
        "store": "Магазин" if ru else "Дүкен",
        "manufacturer": "Производитель" if ru else "Өндіруші",
        "other": "Заведение" if ru else "Мекеме",
    }
    return defaults.get(category, defaults["other"])


_CITY_CANON_RULES = (
    (r"алмат\w*|almaty", "Алматы"),
    (r"астан\w*|нұр-?сұлтан|нур-?султан|astana", "Астана"),
    (r"шымкент|чимкент|shymkent", "Шымкент"),
    (r"теміртау|темиртау|temirtau", "Теміртау"),
    (r"қарағанд\w*|караганд\w*|karagand\w*", "Қарағанды"),
    (r"ақтөб\w*|актоб\w*|aktobe", "Ақтөбе"),
    (r"атырау|atyrau", "Атырау"),
    (r"ақтау|актау|aktau", "Ақтау"),
    (r"тараз|taraz", "Тараз"),
    (r"павлодар|pavlodar", "Павлодар"),
    (r"өскемен|усть-?каменогорск|oskemen", "Өскемен"),
    (r"семей|семипалатинск|semey", "Семей"),
    (r"қостанай|костанай|kostanay", "Қостанай"),
    (r"қызылорд\w*|кызылорд\w*|kyzylorda", "Қызылорда"),
    (r"орал|уральск|uralsk|oral\b", "Орал"),
    (r"петропавл\w*|petropavl\w*", "Петропавл"),
    (r"түркістан|туркестан|turkistan", "Түркістан"),
    (r"көкшетау|кокшетау|kokshetau", "Көкшетау"),
    (r"талдықорған|талдыкорган|taldykorgan", "Талдықорған"),
    (r"екібастұз|экибастуз|ekibastuz", "Екібастұз"),
    (r"жезқазған|жезказган|zhezkazgan", "Жезқазған"),
    (r"жаркент|zharkent", "Жаркент"),
    (r"қаскелең|каскелен|kaskelen", "Қаскелең"),
    (r"қонаев|конаев|қапшағай|капшагай|konaev", "Қонаев"),
    (r"балқаш|балхаш|balkhash", "Балқаш"),
    (r"сәтбаев|сатпаев|satpaev", "Сәтбаев"),
    (r"рудный|rudny", "Рудный"),
    (r"кентау|kentau", "Кентау"),
    (r"жаңаөзен|жанаозен|zhanaozen", "Жаңаөзен"),
    (r"сарыағаш|сарыагаш|saryagash", "Сарыағаш"),
    (r"құлсары|кульсары|kulsary", "Құлсары"),
    (r"ақсай|аксай|aksai", "Ақсай"),
    (r"бейнеу|beineu", "Бейнеу"),
    (r"ақсу|аксу|aksu", "Ақсу"),
)
_CITY_CANON_COMPILED = [(re.compile(rf"(?:^|[\s,.;/(-])(?:{pat})(?:$|[\s,.;/)-])", re.I), canon) for pat, canon in _CITY_CANON_RULES]
_ORG_CITY_SUFFIX_RE = re.compile(
    r"-(?:almaty|astana|shymkent|karagandy|karaganda|aktobe|atyrau|aktau|taraz|pavlodar|"
    r"oskemen|ust-kamenogorsk|semey|kostanay|kyzylorda|oral|uralsk|petropavl|turkistan|"
    r"kokshetau|taldykorgan|temirtau|ekibastuz|zhezkazgan|balhash|balkhash|satpaev|rudny|"
    r"kentau|konaev|kaskelen|zharkent|saryagash|shu|aksu|stepnogorsk|burlin|aksai|beineu|"
    r"zhanaozen|kulsary|qarmet|premium)$",
    re.I,
)
_TITLE_CITY_SUFFIX_RE = re.compile(
    r"\s+(?:almaty|astana|shymkent|karagandy|karaganda|temirtau|aktobe|atyrau|aktau|taraz|"
    r"pavlodar|oskemen|semey|kostanay|kyzylorda|oral|uralsk|petropavl|turkistan|kokshetau|"
    r"taldykorgan|алматы|астана|шымкент|қарағанды|караганда|теміртау|темиртау|ақтөбе|атырау|ақтау|тараз)$",
    re.I,
)
_GENERIC_BRAND_KEYS = {
    "адал", "береке", "берекет", "кәусар", "каусар", "халал", "halal", "дастархан", "шаңырақ",
    "алтын", "бақыт", "арман", "достық", "самал", "нұр", "жарқын", "ақбұлақ", "мерей",
    "бәйтерек", "өмір", "шуақ", "жаңа", "асхана", "кафе", "дүкен", "ет", "нан", "тәтті",
    "шашлычок", "донер", "суши", "пицца", "бургер", "пекарня", "кондитерская", "мизам",
}


def _normalize_city(raw_city, address=""):
    """Қала атауын бірыңғай стандартқа келтіреді (`г. Алматы`, `Алматы қ.` -> `Алматы`)."""
    raw_c = str(raw_city or "").strip()
    addr = str(address or "").strip()
    # Егер мекенжайда нақты қала (мыс. Теміртау, Екібастұз) аталса, облыс атауынан басым түседі
    for src in (addr, raw_c):
        if not src:
            continue
        for rx, canon in _CITY_CANON_COMPILED:
            if rx.search(src):
                # Облыс атауы (мыс. Қарағанды облысы) ішінде Теміртау болса, алдымен addr-дан табылады
                if src == addr or "обл" not in raw_c.lower() or canon in ("Алматы", "Астана", "Шымкент"):
                    return canon
    if raw_c:
        cleaned = re.sub(r"^(?:г\.|город|қ\.|қаласы)\s*", "", raw_c, flags=re.I)
        cleaned = re.sub(r"\s*(?:қ\.|қаласы|г\.)$", "", cleaned, flags=re.I).strip(" ,.-")
        if cleaned:
            return _cap_first(cleaned)
    return ""


def _base_brand_slug(org_key):
    s = str(org_key or "").strip().lower()
    prev = None
    while s and s != prev:
        prev = s
        s = _ORG_CITY_SUFFIX_RE.sub("", s)
    return s


def _norm_brand_key(title):
    t = _TITLE_CITY_SUFFIX_RE.sub("", clean_brand_title(title or "") or str(title or "")).strip()
    return re.sub(r"[^a-zа-яёәғқңөұүһі0-9]+", "", t.lower())


def _resolve_brand_family(primary_key, primary_title, primary_logo, primary_cat, primary_qids, snapshot_items):
    """Бір брендтің әр қалаға шашырап кеткен барлық org_key мен ҚМДБ жазбаларын бір отбасына біріктіреді."""
    orgs_map = _S.get("orgs") or {}
    sib_keys = []
    if primary_key and primary_key in orgs_map:
        sib_keys.append(primary_key)

    base_slug = _base_brand_slug(primary_key) if primary_key else ""
    if len(base_slug) >= 3:
        for ok in orgs_map:
            if ok not in sib_keys and _base_brand_slug(ok) == base_slug:
                sib_keys.append(ok)

    # ҚМДБ снапшотынан туысқан жазбаларды жинау (логотип + қала суффиксті org_key + нақты желі атауы)
    logo_clean = str(primary_logo or "").strip()
    bkey = _norm_brand_key(primary_title)
    distinctive_brand = len(bkey) >= 4 and bkey not in _GENERIC_BRAND_KEYS

    sib_qids = list(dict.fromkeys(str(x).replace("c_", "") for x in (primary_qids or []) if str(x).strip()))
    for ok in list(sib_keys):
        for qid in ((orgs_map.get(ok) or {}).get("ids") or []):
            q = str(qid).replace("c_", "")
            if q and q not in sib_qids:
                sib_qids.append(q)

    for it in snapshot_items or []:
        d = it.get("data") or {}
        k_clean = re.sub(r"^c_", "", str(it.get("k") or ""))
        if not k_clean:
            continue
        it_logo = str(d.get("image_url") or "").strip()
        it_cat = d.get("category_type") if d.get("category_type") in ("restaurant", "store", "manufacturer") else "other"
        it_bkey = _norm_brand_key(d.get("title_kz") or d.get("title") or "")
        it_org = org_of(k_clean)

        same_logo = bool(logo_clean and it_logo and logo_clean == it_logo)
        same_slug = bool(it_org and len(base_slug) >= 3 and _base_brand_slug(it_org) == base_slug)
        same_brand = bool(distinctive_brand and it_bkey == bkey and (not primary_cat or primary_cat == "other" or it_cat == primary_cat))

        if same_logo or same_slug or same_brand:
            if k_clean not in sib_qids:
                sib_qids.append(k_clean)
            if it_org and it_org not in sib_keys and it_org in orgs_map:
                sib_keys.append(it_org)
                for qid in ((orgs_map.get(it_org) or {}).get("ids") or []):
                    q = str(qid).replace("c_", "")
                    if q and q not in sib_qids:
                        sib_qids.append(q)

    return sib_keys, sib_qids



def _extract_cert_number(fields, company):
    num = str((company or {}).get("certificate_number") or "").strip()
    if not num:
        for fn, fv, _, grp in fields:
            if grp == "Сертификат" and re.search(r"нөмір|номер", fn or "", re.I) and fv and not re.search(r"тізімде жоқ|табылмады", fv, re.I):
                num = str(fv).strip()
                break
    num = re.split(r"[;(,\n]", num, maxsplit=1)[0].strip()
    return re.sub(r"^(?:№\s*|#\s*)", "", num).strip()


def _extract_cert_url(fields, company, qmdb_id=""):
    url = str((company or {}).get("url") or (company or {}).get("halaldamu_url") or "").strip()
    if not url:
        for fn, fv, _, grp in fields:
            if grp == "Сертификат" and "http" in str(fv or ""):
                m = re.search(r"https?://\S+", str(fv))
                if m:
                    url = m.group(0).rstrip(").,;")
                    break
    if not url and qmdb_id and str(qmdb_id).isdigit():
        url = f"https://halaldamu.kz/company/{qmdb_id}/"
    return url


def _fetch_full_org(db, key):
    now = time.monotonic()
    hit = _DETAIL_CACHE.get(key)
    if hit and now - hit[0] < _DETAIL_TTL_S:
        return hit[1]
    if db is None:
        return None
    try:
        snap = db.collection("orgs").document(key).get()
        doc = snap.to_dict() if snap.exists else None
    except Exception:
        doc = None
    if doc:
        if len(_DETAIL_CACHE) >= _DETAIL_MAX:
            _DETAIL_CACHE.clear()
        _DETAIL_CACHE[key] = (now, doc)
    return doc


def _merge_branches(qmdb_ids, base_id, raw_doc, snapshot_items):
    """ҚМДБ снапшотындағы геокодталған филиалдар мен паспорттағы branches тізімін біріктіреді."""
    want = {str(i) for i in qmdb_ids if i}
    if base_id:
        want.add(str(base_id))
    out, seen = [], set()

    def _add(bid, name, city, address, lat, lon, note=""):
        addr = _PHONE.sub("", str(address or "")).strip()
        if not addr:
            return
        norm_k = re.sub(r"\W+", "", addr.lower())
        if norm_k in seen:
            return
        seen.add(norm_k)
        out.append({
            "id": str(bid or f"b{len(out)}"),
            "name": str(name or "").strip(),
            "city": str(city or "").strip(),
            "address": addr,
            "lat": lat if isinstance(lat, (int, float)) else None,
            "lon": lon if isinstance(lon, (int, float)) else None,
            **({"note": str(note).strip()} if note else {}),
        })

    for it in snapshot_items or []:
        k_raw = str(it.get("k") or "")
        k_clean = re.sub(r"^c_", "", k_raw)
        d = it.get("data") or {}
        sids = {re.sub(r"^c_", "", str(x)) for x in (d.get("source_ids") or [])}
        if k_raw not in want and k_clean not in want and not (sids & want):
            continue
        bid_prefix = k_clean or k_raw
        region = d.get("region_name") or d.get("region") or ""
        branches = [b for b in (d.get("branches") or []) if isinstance(b, dict) and b.get("address")]
        if branches:
            for idx, b in enumerate(branches):
                b_city = str(b.get("city") or region).strip()
                b_addr = str(b.get("address") or "").strip()
                full_addr = b_addr if (not b_city or b_city.lower() in b_addr.lower()) else f"{b_city}, {b_addr}"
                _add(f"{bid_prefix}#{idx}", b.get("name") or "", b_city, full_addr, b.get("lat"), b.get("lon"))
        elif d.get("address"):
            _add(bid_prefix, "", region, d.get("address"), d.get("lat"), d.get("lon"))

    for idx, b in enumerate((raw_doc or {}).get("branches") or []):
        if isinstance(b, dict) and b.get("address"):
            _add(f"org#{idx}", b.get("name") or b.get("type") or "", b.get("city") or "", b.get("address"), b.get("lat"), b.get("lon"))
    return out[:120]


def _build_alert(counts, org_status, cert_until, conflicts, products, lang):
    """Экрандағы ескерту жолағы: қызыл (шошқа еті / тоқтатылған) немесе сары (сертификатсыз / мерзімі өткен / тізімсіз)."""
    ru = lang == "ru"
    clean_conflicts = [_PHONE.sub("", str(c)).strip() for c in (conflicts or []) if str(c).strip() and not _HIDDEN.search(str(c))]
    if counts["pork"] > 0:
        n = counts["pork"]
        pork_names = [p["name"] for p in products if p["status"] == "pork"][:3]
        pork_conflict = next((c for c in clean_conflicts if re.search(r"шошқ|свин|бекон|шпик", c, re.I)), "")
        if ru:
            title = f"Найдено {n} товаров со свининой" if n > 1 else "Найден товар со свининой"
            body = f"В продаже встречаются позиции со свининой ({', '.join(pork_names)}). Проверяйте производителя и состав на упаковке."
            cta = "Показать эти товары →"
        else:
            title = f"Шошқа еті бар {n} өнім табылды"
            body = pork_conflict or f"Осы маркамен шошқа еті көрсетілген өнімдер де кездеседі ({', '.join(pork_names)}). Сатып алғанда қаптамадағы өндірушіні тексеріңіз."
            cta = "Сол өнімдерді көру →"
        return {"level": "pork", "title": title, "short_title": title, "body": body[:240], "cta": cta, "filter": "pork"}

    if org_status == "revoked":
        return {
            "level": "revoked",
            "title": "Сертификат ДУМК приостановлен" if ru else "ҚМДБ сертификаты тоқтатылған",
            "short_title": "Сертификат приостановлен" if ru else "Сертификаты тоқтатылған",
            "body": "ДУМК приостановил сертификат этого заведения. Сейчас его нельзя назвать халяль." if ru else "ҚМДБ бұл мекеменің сертификатын тоқтатқан. Қазір халал деп айта алмаймыз.",
            "cta": "", "filter": None,
        }

    if counts["uncertified"] > 0 and org_status in ("active", "soon"):
        n = counts["uncertified"]
        uncert_conflict = next((c for c in clean_conflicts if not re.search(r"бсн|жсн|сайт.*ескі|80-нен|13 қала", c, re.I)), "")
        uncert_cats = list(dict.fromkeys(_cap_first(p.get("category") or "") for p in products if p["status"] in ("none", "expired") and p.get("category")))[:3]
        if ru:
            title = f"Обратите внимание: {n} без сертификата"
            short = f"{n} без сертификата" + (f" · {', '.join(uncert_cats[:2])}" if uncert_cats else "")
            body = f"Часть позиций в меню или продаже ({', '.join(uncert_cats) if uncert_cats else f'{n} шт.'}) не найдена в базе сертификатов ДУМК."
            cta = "Какие товары? →"
        else:
            title = f"Назар аударыңыз: {n} өнім сертификатсыз"
            short = f"{n} өнім сертификатсыз" + (f" · {', '.join(uncert_cats[:2])}" if uncert_cats else "")
            body = uncert_conflict or f"Сатылымдағы кей өнімдер ({', '.join(uncert_cats) if uncert_cats else f'{n} атау'}) ҚМДБ сертификат базасынан табылмады."
            cta = "Қай өнімдер? →"
        return {"level": "warn", "title": title, "short_title": short[:64], "body": body[:240], "cta": cta, "filter": "uncertified"}

    if org_status == "expired":
        return {
            "level": "expired",
            "title": (f"Срок сертификата истёк ({cert_until})" if cert_until else "Срок сертификата истёк") if ru else (f"Сертификат мерзімі өткен ({cert_until})" if cert_until else "Сертификат мерзімі өткен"),
            "short_title": "Срок сертификата истёк" if ru else "Сертификат мерзімі өткен",
            "body": "Сейчас нельзя подтвердить халяльность. Уточните новый сертификат у производителя." if ru else "Қазір халал деп айта алмаймыз. Жаңа сертификатты өндірушіден сұраңыз.",
            "cta": "", "filter": None,
        }

    if counts["pending"] > 0 and counts["certified"] == 0 and org_status in ("active", "soon"):
        return {
            "level": "warn",
            "title": "Перечень товаров не опубликован ДУМК" if ru else "Тауар тізімі ҚМДБ бетінде жарияланбаған",
            "short_title": "Перечень товаров не опубликован" if ru else "Тауар тізімі жарияланбаған",
            "body": "У производителя есть действующий сертификат ДУМК, но список конкретных товаров не опубликован. Проверяйте знак на упаковке." if ru else "Мекеменің ҚМДБ сертификаты белсенді, бірақ нақты қай тауарларға берілгені жарияланбаған. Қаптамадан ҚМДБ белгісін қараңыз.",
            "cta": "Посмотреть товары →" if ru else "Өнімдерді көру →", "filter": "pending",
        }
    return None


_SKIP_ORG_SUGGESTION_RE = re.compile(
    r"шошқ|свин|сертификатсыз|"
    r"қай\s+(?:дүкен|маркет|базар|сауда|жерд\w*\s+(?:сатып|таб))|"
    r"дүкен\w*\s+(?:таб|сатыл|бар\s+ма|ала\s+ал)|"
    r"қайдан\s+(?:сатып|таб|ала\s+ал)|сатып\s+алуға\s+бола|"
    r"где\s+(?:купить|найти\s+(?:в\s+продаже|продукт|товар|эти)|прода[её]т|приобрест)|"
    r"в\s+каких\s+магазинах|точки?\s+продаж|в\s+продаже",
    re.I,
)


def _build_suggestions(counts, variant, faq, lang):
    """Төменгі ЖИ жолағының үстіндегі жылдам сұрақтар (2–3 қысқа чип)."""
    ru = lang == "ru"
    out = []
    if not ru and faq:
        for item in faq:
            q = str((item or {}).get("q") or "").strip()
            if q and len(q) <= 38 and not _SKIP_ORG_SUGGESTION_RE.search(q) and q not in out:
                out.append(q)
                if len(out) >= 2:
                    break
    if variant == "manufacturer":
        fallbacks = (
            ["До какого числа сертификат?", "Какие продукты есть в каталоге?", "Какие категории товаров выпускает?"]
            if ru
            else ["Куәлік қашанға дейін?", "Қандай өнімдері бар?", "Қай санаттағы тауарлары бар?"]
        )
    else:
        fallbacks = (
            ["До какого числа сертификат?", "Где есть филиалы?", "Какие блюда есть в меню?"]
            if ru
            else ["Куәлік қашанға дейін?", "Қай жерде филиалдары бар?", "Мәзірінде қандай тағамдар бар?"]
        )
    for fallback in fallbacks:
        if fallback not in out:
            out.append(fallback)
        if len(out) >= 3:
            break
    return out[:3]


def _cert_live_status(c, today_iso):
    if not c:
        return "none", ""
    end = str(c.get("certificate_expires_iso") or "")[:10]
    dmy = ".".join(reversed(end.split("-"))) if end else ""
    if c.get("is_stopped") or str(c.get("status") or "") in ("stopped", "revoked"):
        return "revoked", dmy
    if end:
        if end < today_iso:
            return "expired", dmy
        try:
            days = (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(today_iso)).days
        except ValueError:
            days = 999
        return ("soon" if days <= 30 else "active"), dmy
    if c.get("is_active_live"):
        return "active", dmy
    return "none", dmy


def _status_priority(st):
    return {"active": 0, "soon": 1, "expired": 2, "revoked": 3, "none": 4}.get(st, 5)


def org_detail(db, raw_id, lang="kz", today=None, snapshot_items=None, requested_city=""):
    """Мекеме бетінің толық дерегі: бір бренд = бір бірыңғай бет, қалалар бойынша динамикалық сертификат пен филиалдар."""
    ru = lang == "ru"
    today_iso = today or datetime.date.today().isoformat()
    raw = str(raw_id or "").strip()
    if not raw:
        return 400, {"error": "missing_id"}

    branch_part = raw.split("#", 1)[1] if "#" in raw else ""
    base_id = re.sub(r"^c_|#.*$", "", raw)

    # 1. Зерттелген паспорт кілтін табу
    key = base_id if base_id in (_S.get("orgs") or {}) else org_of(base_id)
    raw_doc = _fetch_full_org(db, key) if key else None
    if not key and db is not None and not base_id.isdigit():
        raw_doc = _fetch_full_org(db, base_id)
        if raw_doc:
            key = base_id
    slim = (_S.get("orgs") or {}).get(key) if key else None

    # 2. ҚМДБ компания жазбасын табу (снапшоттан не CACHE-тен)
    snap_by_id = {}
    for it in snapshot_items or []:
        k = str(it.get("k") or "")
        k_clean = re.sub(r"^c_", "", k)
        d = it.get("data") or {}
        if k:
            snap_by_id[k] = d
        if k_clean:
            snap_by_id[k_clean] = d
        for sid in d.get("source_ids") or []:
            s = str(sid)
            snap_by_id[s] = d
            snap_by_id[re.sub(r"^c_", "", s)] = d

    qids = [str(i) for i in ((raw_doc or {}).get("qmdb_ids") or (slim or {}).get("ids") or []) if i]
    comp = snap_by_id.get(base_id) or _company(base_id)
    if not comp:
        for qid in qids:
            comp = snap_by_id.get(qid) or _company(qid)
            if comp:
                break

    if not slim and not raw_doc and not comp:
        return 404, {"error": "not_found"}

    # 3. Өрістер мен сипаттама
    if raw_doc:
        empty = lambda v: not v or str(v).lower().startswith("табылмады")
        fields_raw = [
            [f.get("name") or "", str(f.get("value") or "")[:260], f.get("date") or "", f.get("group") or ""]
            for f in (raw_doc.get("fields") or []) if not empty(f.get("value"))
        ]
        desc_list = [
            _PHONE.sub("", str(p)).strip()
            for p in ((raw_doc.get("desc_ru") if ru and raw_doc.get("desc_ru") else raw_doc.get("desc_kz")) or [])
            if str(p).strip()
        ]
    elif slim:
        fields_raw = slim.get("f") or []
        d_txt = _PHONE.sub("", slim["ru"] if ru and slim.get("ru") else slim.get("kz") or "").strip()
        desc_list = [d_txt] if d_txt else []
    else:
        fields_raw = []
        desc_list = []

    raw_title = (raw_doc or {}).get("title") or (slim or {}).get("t") or (comp or {}).get("title_kz") or (comp or {}).get("title") or base_id
    title = clean_brand_title(raw_title) or raw_title
    category = (comp or {}).get("category_type") if (comp or {}).get("category_type") in ("restaurant", "store", "manufacturer") else "other"
    if category == "other":
        type_text = " ".join(fv for fn, fv, _, _ in fields_raw if fn in ("Түрі", "Қызмет түрі", "Не сатады"))
        if _MANUF_RE.search(type_text):
            category = "manufacturer"
        elif _REST_RE.search(type_text):
            category = "restaurant"
        elif _STORE_RE.search(type_text):
            category = "store"
    variant = "manufacturer" if category == "manufacturer" else "place"
    kind_label = _short_kind(fields_raw, category, lang)

    # 3b. Бір бренд = Бір бет: барлық қалалық туысқан org_key мен ҚМДБ жазбаларын жинаймыз
    logo_hint = str((comp or {}).get("image_url") or "")
    if not logo_hint:
        for qid in qids:
            c_alt = snap_by_id.get(qid) or _company(qid)
            if c_alt and c_alt.get("image_url"):
                logo_hint = str(c_alt["image_url"])
                break

    sib_keys, all_qids = _resolve_brand_family(key, title, logo_hint, category, qids or ([base_id] if base_id.isdigit() else []), snapshot_items)
    is_unified = len(sib_keys) > 1 or len(all_qids) > len(qids or ([base_id] if base_id.isdigit() else []))
    if is_unified:
        # Біріккен желі атауынан қала суффиксін («Degirmen Temirtau» -> «Degirmen») алып тастаймыз
        short_cand = _TITLE_CITY_SUFFIX_RE.sub("", title).strip()
        if len(short_cand) >= 3:
            title = short_cand
        # Егер отбасы ішінде қысқа базалық бренд атауы (мыс. «Degirmen») бар болса, соны канондық атау етеміз
        for sk in sib_keys:
            st_raw = clean_brand_title(((_S.get("orgs") or {}).get(sk) or {}).get("t") or "")
            st_clean = _TITLE_CITY_SUFFIX_RE.sub("", st_raw).strip()
            if st_clean and len(st_clean) < len(title) and title.lower().startswith(st_clean.lower()):
                title = st_clean

    # 4. Сертификаттың тірі күйі (бастапқы + барлық қалалық туысқандар)
    cert_status, cert_until = _cert_live_status(comp, today_iso)
    if cert_status == "none" and not comp:
        for fn, fv, _, grp in fields_raw:
            if grp == "Сертификат" and re.search(r"мәртебе", fn or "", re.I):
                low = fv.lower()
                cert_status = "revoked" if "тоқтат" in low else "expired" if "өткен" in low else "active" if "белсенді" in low or "актив" in low else "none"
            if grp == "Сертификат" and re.search(r"мерзім|аяқтал", fn or "", re.I):
                m = re.search(r"\d{2}\.\d{2}\.\d{4}", fv)
                if m:
                    cert_until = m.group(0)

    cert_number = _extract_cert_number(fields_raw, comp)
    cert_url = _extract_cert_url(fields_raw, comp, all_qids[0] if all_qids else base_id)

    certs, seen_c = [], set()
    cert_by_city = {}  # norm_city -> best cert dict
    for qid in (all_qids or ([base_id] if base_id.isdigit() else []))[:40]:
        c = snap_by_id.get(qid) or _company(qid)
        if not c:
            continue
        c_st, c_dmy = _cert_live_status(c, today_iso)
        c_num = _extract_cert_number([], c)
        c_city = _normalize_city(c.get("region_name") or c.get("region") or "", c.get("address") or "")
        c_url = _extract_cert_url([], c, qid)
        c_title = clean_brand_title(c.get("title_kz") or c.get("title") or "") or title
        sig = (c_num or c_title, c_dmy, c_st, c_city)
        if sig not in seen_c:
            seen_c.add(sig)
            certs.append({"number": c_num, "until": c_dmy, "status": c_st, "title": c_title, "url": c_url, "city": c_city})
        if c_city:
            prev = cert_by_city.get(c_city)
            if prev is None or (_status_priority(c_st), c_dmy) < (_status_priority(prev["status"]), prev["until"]):
                cert_by_city[c_city] = {"number": c_num, "until": c_dmy, "status": c_st, "url": c_url, "title": c_title}
    if not certs and (cert_number or cert_until or cert_status != "none"):
        certs.append({"number": cert_number, "until": cert_until, "status": cert_status, "title": title, "url": cert_url, "city": ""})
    # Егер біріккен брендте кемінде бір белсенді қала болса, жалпы статус соған сәйкес көтеріледі
    if certs:
        best_c = min(certs, key=lambda x: (_status_priority(x["status"]), 0 if x["until"] else 1))
        if _status_priority(best_c["status"]) < _status_priority(cert_status):
            cert_status = best_c["status"]
            if best_c["until"]:
                cert_until = best_c["until"]
            if best_c["number"]:
                cert_number = best_c["number"]
            if best_c["url"]:
                cert_url = best_c["url"]

    # 5. Тауарлар (барлық туысқан org_key-лерден біріктірілген) + тірі мәртебе
    sib_set = set(sib_keys) if sib_keys else ({key} if key else set())
    raw_prods = [p for p in (_S.get("products") or {}).values() if p["o"] in sib_set]
    if not raw_prods and key and db is not None:
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            for d in db.collection("org_products").where(filter=FieldFilter("org", "==", key)).stream():
                v = d.to_dict() or {}
                if not v.get("gone"):
                    raw_prods.append(slim_product(d.id, v))
        except Exception:
            pass

    # 5b. Паспорттағы ашық суреттер (orgs/{key}.photos) ішінен атау айырмашылығына байланысты байланбай қалғандарын (мыс. Эмиль) қосу
    doc_photos = [ph for ph in ((raw_doc or {}).get("photos") or []) if isinstance(ph, dict) and ph.get("id")]
    _ph_by_code = {}
    _ph_tokens = []
    _SKIP_PH = {"гр", "г", "кг", "мл", "л", "шт", "уп", "п", "конт", "бут", "пак", "тетра", "стакан", "вед", "банка", "пачка", "короб"}
    org_title_toks = set(_norm(raw_title)) | set(_norm(title)) | set(_norm((key or "").replace("-", " ")))
    if doc_photos:
        for ph in doc_photos:
            pid = str(ph.get("id") or "").strip()
            if not pid:
                continue
            bc = str(ph.get("barcode") or "").strip()
            if bc:
                _ph_by_code.setdefault(bc, []).append(pid)
            ptoks = {w for w in _norm(ph.get("product") or "") if len(w) > 1 and w not in _SKIP_PH and w not in org_title_toks and not re.fullmatch(r"\d+(?:gr|g|kg|ml|l)?", w)}
            if ptoks:
                _ph_tokens.append((pid, ptoks))

    def _fallback_photos(prod_card):
        if prod_card["photos"] or not doc_photos or not key:
            return
        bc = prod_card.get("barcode") or ""
        if bc and bc in _ph_by_code:
            prod_card["photos"] = [f"{PHOTO_URL}/{key}/{pid}" for pid in _ph_by_code[bc][:3]]
            return
        ntoks = {w for w in _norm(prod_card.get("name") or "") if len(w) > 1 and w not in _SKIP_PH and w not in org_title_toks and not re.fullmatch(r"\d+(?:gr|g|kg|ml|l)?", w)}
        if not ntoks:
            return
        best_pid, best_score = "", 0.0
        for pid, ptoks in _ph_tokens:
            inter = len(ntoks & ptoks)
            if inter == 0:
                continue
            cov_n = inter / len(ntoks)
            cov_p = inter / len(ptoks)
            score = (2 * inter) / (len(ntoks) + len(ptoks))
            if (cov_n >= 0.75 or (inter >= 2 and cov_p >= 0.6)) and score > best_score:
                best_score, best_pid = score, pid
        if best_pid:
            prod_card["photos"] = [f"{PHOTO_URL}/{key}/{best_pid}"]

    vp_map = {}
    all_vis_summaries = {}
    _generic_cat_re = None
    if sib_set:
        try:
            import semantic_index
            vp_map = semantic_index.get_visual_passports() or {}
            all_vis_summaries = semantic_index.get_org_visual_summaries() or {}
            _generic_cat_re = semantic_index._GENERIC_MENU_CAT_RE
        except Exception:
            pass

    products = []
    seen_prod_sig = {}
    cat_counts = {}
    counts = {"total": 0, "certified": 0, "pending": 0, "uncertified": 0, "pork": 0, "nonfood": 0, "water": 0}
    org_is_active = cert_status in ("active", "soon")
    for p in raw_prods:
        if _is_hidden_product(p, is_place=(variant == "place")):
            continue
        c = card(p, today_iso)
        if org_is_active and c["status"] not in ("nonfood", "water"):
            c["status"] = "restaurant" if variant == "place" else "listed"
            if cert_until and not c["until"]:
                c["until"] = cert_until
        _fallback_photos(c)
        p_org = p.get("o") or key or ""
        cat = _cap_first(p.get("c") or "")
        # Егер санат бос не жалпылама («Wolt мәзірі», «Кафе мәзірі», «Мәзір») болса — VLM паспортынан таза санат аламыз
        if p_org and vp_map and (not cat or (_generic_cat_re and _generic_cat_re.search(cat))):
            for fid in (p.get("f") or []):
                vp = vp_map.get(f"{p_org}:{fid}")
                if isinstance(vp, dict):
                    vcat = _cap_first(vp.get("cat_ru" if ru else "cat_kz") or vp.get("cat_kz") or vp.get("cat_ru") or "")
                    if vcat and not (_generic_cat_re and _generic_cat_re.search(vcat)):
                        cat = vcat
                        break
        # Суреті жоқ өнімде «Wolt мәзірі» / «Кафе мәзірі» қалып қойса, бос қыламыз — чип ретінде шықпайды!
        if cat and _generic_cat_re and _generic_cat_re.search(cat):
            cat = ""
        c["category"] = cat

        # Көп қалалы біріктіруде бірдей тауар екі рет қайталанбауы үшін дедупликация (суреті бары басым)
        psig = (re.sub(r"\W+", "", (c.get("name") or "").lower()), (c.get("weight") or "").lower())
        if psig[0] and psig in seen_prod_sig:
            prev_i = seen_prod_sig[psig]
            if c["photos"] and not products[prev_i]["photos"]:
                products[prev_i] = c
            continue
        if psig[0]:
            seen_prod_sig[psig] = len(products)
        products.append(c)

    for c in products:
        counts["total"] += 1
        st = c["status"]
        if st in ("listed", "restaurant"):
            counts["certified"] += 1
        elif st in ("unlisted", "unclear"):
            counts["pending"] += 1
        elif st == "water":
            counts["water"] += 1
        elif st == "nonfood":
            counts["nonfood"] += 1
        else:
            counts["uncertified"] += 1
        if c.get("category"):
            cat_counts[c["category"]] = cat_counts.get(c["category"], 0) + 1

    # Реті: сертификатты (суреті бары алда) → таза су → басқа
    rank = {"listed": 0, "restaurant": 0, "water": 1, "unlisted": 2, "unclear": 2, "none": 3, "expired": 4, "nonfood": 5}
    products.sort(key=lambda x: (rank.get(x["status"], 9), 0 if x["photos"] else 1, x["name"].lower()))
    categories = [c for c, _ in sorted(cat_counts.items(), key=lambda kv: (-kv[1], kv[0]))][:12]

    # Визуалды мамандану тегтері (барлық туысқан org_key-лердің org_visual_summaries бірігуі)
    visual_tags, _seen_vtags = [], set()
    for sk in (sib_keys or ([key] if key else [])):
        s_obj = all_vis_summaries.get(sk) or {}
        for tc in (s_obj.get("top_categories") or [])[:10]:
            if isinstance(tc, dict):
                lbl = _cap_first(tc.get("cat_ru" if ru else "cat_kz") or tc.get("cat_kz") or tc.get("cat_ru") or "")
                alt_sig = str(tc.get("cat_ru") or tc.get("cat_kz") or "").strip().lower()
            elif isinstance(tc, str):
                lbl = _cap_first(tc)
                alt_sig = lbl.lower()
            else:
                continue
            if not lbl or len(lbl) > 34 or (_generic_cat_re and _generic_cat_re.search(lbl)):
                continue
            sig = re.sub(r"\b(?:және|мен|бен|пен|и)\b", "", lbl.lower()).strip()
            if sig in _seen_vtags or (alt_sig and alt_sig in _seen_vtags):
                continue
            _seen_vtags.add(sig)
            if alt_sig:
                _seen_vtags.add(alt_sig)
            visual_tags.append(lbl)
            if len(visual_tags) >= 5:
                break
        if len(visual_tags) >= 5:
            break

    # 6. Мұқаба суреті (Hero): брендтің ресми логотипі
    logo_url = logo_hint
    if not logo_url:
        for qid in all_qids:
            c_alt = snap_by_id.get(qid) or _company(qid)
            if c_alt and c_alt.get("image_url"):
                logo_url = str(c_alt["image_url"])
                break
    cover_photo = logo_url

    # 7. Филиалдар мен қалалар бойынша жинақтау (барлық туысқан ҚМДБ жазбаларынан)
    branches = _merge_branches(all_qids, base_id, raw_doc, snapshot_items)
    # Әр филиалдың қала атауын нормалаймыз
    for b in branches:
        b["city"] = _normalize_city(b.get("city") or "", b.get("address") or "")

    # Қалалар тізімі (әр қаланың өз сертификат мәртебесі, куәлігі, филиал саны)
    city_buckets = {}
    for b in branches:
        cn = b.get("city") or ""
        if not cn:
            continue
        bk = city_buckets.setdefault(cn, {"count": 0, "lat": None, "lon": None})
        bk["count"] += 1
        if bk["lat"] is None and isinstance(b.get("lat"), (int, float)) and isinstance(b.get("lon"), (int, float)):
            bk["lat"], bk["lon"] = b["lat"], b["lon"]
    for cn in cert_by_city:
        city_buckets.setdefault(cn, {"count": 0, "lat": None, "lon": None})

    cities = []
    for cn, bk in city_buckets.items():
        cc = cert_by_city.get(cn)
        # Егер брендтің 1 ғана ортақ сертификаты болса (Bahandi сияқты), сол барлық қалаға жүреді
        st_c = cc["status"] if cc else cert_status
        num_c = cc["number"] if cc else cert_number
        unt_c = cc["until"] if cc else cert_until
        url_c = cc["url"] if cc else cert_url
        cities.append({
            "name": cn,
            "status": st_c,
            "cert_number": num_c,
            "cert_until": unt_c,
            "cert_url": url_c,
            "branch_count": bk["count"],
            "lat": bk["lat"],
            "lon": bk["lon"],
        })
    cities.sort(key=lambda x: (_status_priority(x["status"]), -x["branch_count"], x["name"]))

    picked_branch = None
    if branch_part.isdigit() and int(branch_part) < len(branches):
        picked_branch = branches[int(branch_part)]
    elif branches:
        picked_branch = branches[0]

    # Бастапқы контекст қаласы: ?city= -> сұралған ҚМДБ жазбасының қаласы -> бірінші филиал
    norm_req_city = _normalize_city(requested_city) if requested_city else ""
    comp_city = _normalize_city((comp or {}).get("region_name") or (comp or {}).get("region") or "", (comp or {}).get("address") or "")
    branch_city = (picked_branch or {}).get("city") or ""
    city_names = {x["name"] for x in cities}
    default_city = ""
    for cand in (norm_req_city, comp_city, branch_city):
        if cand and (not city_names or cand in city_names):
            default_city = cand
            break
    city = default_city or branch_city or comp_city
    if not city:
        city = _normalize_city(next((fv for fn, fv, _, _ in fields_raw if re.search(r"қала|өңір|город", fn or "", re.I)), ""))

    raw_comp_addr = str((comp or {}).get("address") or "").strip()
    if len(raw_comp_addr) > 140 and ("\n" in raw_comp_addr or " · " in raw_comp_addr):
        raw_comp_addr = re.split(r"[\r\n]+", raw_comp_addr)[0].strip()
    address = (picked_branch or {}).get("address") or raw_comp_addr
    lat = (picked_branch or {}).get("lat") if (picked_branch and picked_branch.get("lat") is not None) else (comp or {}).get("lat")
    lon = (picked_branch or {}).get("lon") if (picked_branch and picked_branch.get("lon") is not None) else (comp or {}).get("lon")

    # 8. Паспорт өрістері (телефон, БСН, бақылаушы, сертификат, бағасыз)
    safe_fields = [
        {"group": grp or ("Общие сведения" if ru else "Негізгі мәлімет"), "name": fn, "value": _PHONE.sub("", fv).strip()}
        for fn, fv, _, grp in fields_raw
        if grp != "Сертификат" and fn and fv and not _HIDDEN.search(fn) and not re.search(r"баға|цена|прайс", fn, re.I) and not _PHONE.search(fv)
    ][:32]

    faq = [
        {"q": str(x.get("q") or "").strip(), "a": _PHONE.sub("", str(x.get("a") or "")).strip()}
        for x in ((raw_doc or {}).get("faq") or []) if isinstance(x, dict) and x.get("q") and x.get("a")
    ][:12]
    alert = None
    suggestions = _build_suggestions(counts, variant, faq, lang)

    return 200, {
        "found": True,
        "org_key": key or "",
        "id": raw,
        "title": title,
        "variant": variant,
        "category": category,
        "kind_label": kind_label,
        "city": city,
        "default_city": default_city,
        "cities": cities,
        "address": address,
        "lat": lat if isinstance(lat, (int, float)) else None,
        "lon": lon if isinstance(lon, (int, float)) else None,
        "status": cert_status,
        "cert_number": cert_number,
        "cert_until": cert_until,
        "cert_url": cert_url,
        "certificates": certs,
        "cover_photo": cover_photo,
        "logo_url": logo_url,
        "counts": counts,
        "alert": alert,
        "products": products,
        "categories": categories,
        "visual_tags": visual_tags,
        "desc": desc_list,
        "fields": safe_fields,
        "conflicts": [],
        "faq": faq,
        "branches": branches,
        "suggestions": suggestions,
        "verified_at": str((raw_doc or {}).get("reviewed_at") or (raw_doc or {}).get("researched_at") or "")[:10],
    }


# ── Сұхбат мысалдары, баламалар және VS салыстыру ────────────────────────────

_CAT_SYNONYMS = {
    "sausage": "шұжық сосиска колбаса сервелат сардельки ветчина",
    "dairy": "сүт айран қаймақ ірімшік сүзбе май балмұздақ йогурт молоко кефир сметана сыр творог масло мороженое",
    "drinks": "сусын шай шырын лимонад кола напиток чай сок газировка",
    "confectionery": "тәтті шоколад кәмпит печенье вафли торт бәліш конфеты сладости пирожное мармелад зефир",
    "semifinished": "тұшпара пельмени манты котлет наггетс вареники полуфабрикат самса",
    "poultry": "тауық құс курица цыпленок филе қанат",
    "bakery": "нан тоқаш бауырсақ лаваш хлеб выпечка булочка",
    "snacks": "чипс снек сухарики құрт жаңғақ семечки попкорн",
    "sauce": "тұздық соус кетчуп майонез горчица",
}
_CAT_TOKS = {k: set(_tokens(v)) for k, v in _CAT_SYNONYMS.items()}


def has_pork_products(org_key):
    """Мекеменің зерттелген тауарлары арасында шошқа еті көрсетілгені бар ма -> bool."""
    if not org_key:
        return False
    return any(p["o"] == org_key and p["h"] == "pork" for p in (_S.get("products") or {}).values())


def _is_flavored_water(p):
    name = str(p.get("n") or "").strip()
    cat = str(p.get("c") or "").strip()
    if not name or is_plain_water(p):
        return False
    has_water_word = bool(re.search(r"(?:^|[\s«\"'(,-])(?:вода|воды|су|суы|water)(?:$|[\s»\"'),.-])", name, re.I) or _WATER_CAT_RE.match(cat))
    return has_water_word and bool(_WATER_FLAVOR_RE.search(name) or _WATER_FLAVOR_RE.search(cat))


def _sort_photo_first(prods):
    return sorted(prods, key=lambda p: (0 if p.get("f") else 1, len(p.get("n") or ""), p.get("i") or ""))


def example_cards(topic="", query="", limit=4, today=None):
    """Түсіндірме мен сұхбатқа арналған нақты, қарама-қарсы (контраст) тауар карточкаларын іріктейді."""
    prods_map = _S.get("products") or {}
    if not prods_map:
        return []
    safe_lim = max(1, min(int(limit or 4), 6))
    combined = f"{topic} {query}".strip()
    low = combined.lower()
    all_prods = [p for p in prods_map.values() if not _is_hidden_product(p)]

    want_water = bool(
        re.search(r"\bwater\b|қара\s*су|қарапайым\s*су|ауыз\s*су|таза\s*су|минералд|питьев|обычн\w*\s+вод|прост\w*\s+вод", low)
        or is_plain_water_query(combined)
    )
    want_pork_mix = bool(re.search(r"\bpork\b|\bmixed\b|шошқ|свин|бекон|шпик|бір\s+бренд|бәрі\s+халал|все\s+ли\s+товар|весь\s+бренд", low))
    want_rest_addon = bool(re.search(r"\brestaurant\b|тұздық|соус|кетчуп|мәзір|меню|мейрамхана|кафе|бөтен\s+сусын", low))
    want_unlisted = bool(re.search(r"\bunlisted\b|\bexpired\b|тізім\w*\s+жариялан|мерзім\w*\s+өт|просрочен|перечень", low))

    mentioned = orgs_in(combined)
    chosen = []
    seen_ids = set()

    def _add(items, max_n=None):
        added = 0
        for p in _sort_photo_first(items):
            if p["i"] in seen_ids or len(chosen) >= safe_lim:
                continue
            seen_ids.add(p["i"])
            chosen.append(p)
            added += 1
            if max_n and added >= max_n:
                break

    # 1) Нақты бренд аталған болса (мыс. Zigi-Zagi қара суы мен сертификатты сусындары)
    if mentioned:
        mine = [p for p in all_prods if p["o"] in mentioned[:2]]
        by_st = {}
        for p in mine:
            st = live_status(p, today)[0]
            by_st.setdefault(st, []).append(p)

        if want_water or "water" in by_st and (not query or is_plain_water_query(query) or "су" in low or "вод" in low):
            _add(by_st.get("water", []), 1)
            _add(by_st.get("listed", []), 2)
            _add([p for p in by_st.get("none", []) if _is_flavored_water(p)], 1)
        elif want_pork_mix and "pork" in by_st:
            _add(by_st.get("listed", []), 2)
            _add(by_st.get("pork", []), 2)
        elif want_rest_addon and "restaurant" in by_st:
            _add(by_st.get("restaurant", []), 2)
            _add(by_st.get("none", []), 2)
        else:
            direct = find(query or topic, mentioned[:2], limit=safe_lim)
            _add(direct, max(1, safe_lim - 1))
            for st_key in ("water", "listed", "restaurant", "pork", "none", "unlisted", "expired"):
                if len(chosen) >= safe_lim:
                    break
                if st_key in by_st and not any(live_status(x, today)[0] == st_key for x in chosen):
                    _add(by_st[st_key], 1)

        if want_water and len(chosen) < safe_lim and not any(_is_flavored_water(x) and live_status(x, today)[0] == "none" for x in chosen):
            flavored_none = [p for p in all_prods if _is_flavored_water(p) and live_status(p, today)[0] == "none"]
            _add(flavored_none, 1)
        if chosen:
            return [card(p, today) for p in chosen[:safe_lim]]

    # 2) Жалпы ережені нақты сөредегі тауарлармен көрсету (бренд аталмаса да)
    by_org = {}
    for p in all_prods:
        by_org.setdefault(p["o"], []).append(p)

    if want_water:
        # Бір брендтің ішінде қара суы («water») да, сертификатты сусыны («listed») да бар мекемені бірінші таңдаймыз (мыс. Zigi-Zagi)
        best_org = None
        for ok in (["zigi-zagi"] if "zigi-zagi" in by_org else []) + sorted(by_org):
            plist = by_org[ok]
            has_w = any(live_status(x, today)[0] == "water" and x.get("f") for x in plist)
            has_l = any(live_status(x, today)[0] == "listed" and x.get("f") for x in plist)
            if has_w and has_l:
                best_org = ok
                break
        if best_org:
            plist = by_org[best_org]
            _add([x for x in plist if live_status(x, today)[0] == "water"], 1)
            _add([x for x in plist if live_status(x, today)[0] == "listed"], 2)
        else:
            _add([x for x in all_prods if live_status(x, today)[0] == "water"], 2)
        _add([x for x in all_prods if _is_flavored_water(x) and live_status(x, today)[0] == "none"], 1)
        return [card(p, today) for p in chosen[:safe_lim]]

    if want_pork_mix:
        for ok in sorted(by_org, key=lambda k: (0 if any(x.get("f") for x in by_org[k]) else 1, k)):
            plist = by_org[ok]
            l_items = [x for x in plist if live_status(x, today)[0] == "listed" and x.get("f")]
            p_items = [x for x in plist if live_status(x, today)[0] == "pork" and x.get("f")]
            if l_items and p_items:
                _add(l_items, 2)
                _add(p_items, 2)
                return [card(p, today) for p in chosen[:safe_lim]]

    if want_rest_addon:
        for ok in (["bahandi"] if "bahandi" in by_org else []) + sorted(by_org):
            plist = by_org[ok]
            r_items = [x for x in plist if live_status(x, today)[0] == "restaurant" and x.get("f")]
            n_items = [x for x in plist if live_status(x, today)[0] == "none" and x.get("f")]
            if r_items and n_items:
                _add(r_items, 2)
                _add(n_items, 2)
                return [card(p, today) for p in chosen[:safe_lim]]

    if want_unlisted:
        _add([x for x in all_prods if live_status(x, today)[0] == "unlisted" and x.get("f")], 2)
        _add([x for x in all_prods if live_status(x, today)[0] == "listed" and x.get("f")], 2)
        return [card(p, today) for p in chosen[:safe_lim]]

    _add(find(combined, (), limit=safe_lim), safe_lim)
    return [card(p, today) for p in chosen[:safe_lim]]


def halal_alternatives(query_or_category, exclude_orgs=(), strict_clean_facility=False, limit=4, today=None):
    """Харам, мерзімі өткен не сертификатсыз тауардың орнына дәл сол санаттан тексерілген белсенді халал баламалар табады."""
    prods_map = _S.get("products") or {}
    if not prods_map:
        return []
    safe_lim = max(1, min(int(limit or 4), 8))
    excl = {str(o).strip().lower() for o in (exclude_orgs or ()) if o}
    for o in orgs_in(str(query_or_category or "")):
        if o in excl:
            excl.add(o)

    _ALT_NON_FOOD_TOKS = {
        "қарағанды", "қарағандыда", "қарағандыдағы", "караганда", "караганде", "карагандинское", "карагандинский",
        "алматы", "алматыда", "алматыдағы", "алматының", "астана", "астанада", "астанадағы",
        "шымкент", "шымкентте", "ақтөбе", "актобе", "атырау", "ақтау", "актау", "павлодар", "семей", "өскемен", "оскемен",
        "қостанай", "костанай", "тараз", "қызылорда", "кызылорда", "орал", "уральск", "петропавл", "түркістан", "туркестан",
        "көкшетау", "кокшетау", "талдықорған", "талдыкорган", "теміртау", "темиртау", "жезқазған", "жезказган",
        "қала", "қалада", "қаласында", "город", "городе", "дәмхана", "дәмханалар", "кафе", "мейрамхана", "ресторан",
        "орын", "орындар", "мекеме", "мекемелер", "дүкен", "дүкендер", "магазин", "магазины", "заведение", "заведения",
        "намазхана", "намазханасы", "мешіт", "мечеть", "парковка", "жеткізу", "доставка", "бағасы", "цена",
        "халал", "халяль", "қмдб", "думк", "бар", "жоқ", "есть", "нет", "ма", "ме", "ба", "бе", "па", "пе", "қандай", "какие", "қайда", "где",
    }
    q_toks = {t for t in _tokens(query_or_category) if t not in _ALT_NON_FOOD_TOKS and len(t) >= 3}
    if not q_toks:
        return []
    # Егер сұрақта жалпы санат атауы болса, синоним түбірлерін қосамыз
    matched_cat_toks = set()
    low_q = str(query_or_category or "").lower()
    for ck, ctoks in _CAT_TOKS.items():
        if ck == low_q.strip() or (q_toks & ctoks):
            matched_cat_toks |= ctoks

    pork_orgs = {p["o"] for p in prods_map.values() if p["h"] == "pork"}
    scored = []
    for p in prods_map.values():
        ok = p["o"]
        if ok in excl:
            continue
        if strict_clean_facility and ok in pork_orgs:
            continue
        st, _ = live_status(p, today)
        if st != "listed":
            continue
        p_toks = set(_tokens(p.get("n") or "")) | set(_tokens(p.get("c") or ""))
        direct_hits = len(q_toks & p_toks)
        cat_hits = len(matched_cat_toks & p_toks)
        if not direct_hits and not cat_hits:
            continue
        has_ph = 1 if p.get("f") else 0
        pure_bonus = 1 if ok not in pork_orgs else 0
        scored.append((-(direct_hits * 3 + cat_hits), -pure_bonus, -has_ph, len(p.get("n") or ""), p["i"], p))

    scored.sort()
    chosen, per_org = [], {}
    # Алдымен әр брендтен 1 тауардан алып, әртүрлі таза брендтерді көрсетеміз
    for max_per_org in (1, 2):
        for _, _, _, _, _, p in scored:
            if len(chosen) >= safe_lim:
                break
            if any(x["i"] == p["i"] for x in chosen):
                continue
            cnt = per_org.get(p["o"], 0)
            if cnt >= max_per_org:
                continue
            per_org[p["o"]] = cnt + 1
            chosen.append(p)
        if len(chosen) >= safe_lim:
            break
    return [card(p, today) for p in chosen[:safe_lim]]


def basket_products(categories, strict_clean_facility=True, per_category=2, limit=8, today=None):
    """Дастарханға / балаларға / отбасыға арналған бірнеше санаттан таза сертификатты тауарлар себетін жинайды."""
    cats = [c.strip() for c in (categories if isinstance(categories, (list, tuple)) else re.split(r"[,;/]+", str(categories or ""))) if str(c).strip()]
    if not cats:
        cats = ["сусын", "тәтті", "сүт"]
    safe_lim = max(2, min(int(limit or 8), 10))
    out, seen = [], set()
    for cat in cats[:5]:
        alts = halal_alternatives(cat, strict_clean_facility=strict_clean_facility, limit=per_category, today=today)
        for c in alts:
            if c["id"] not in seen and len(out) < safe_lim:
                seen.add(c["id"])
                out.append(c)
    return out


def org_vs_side(query_or_id, qmdb_matches=(), lang="kz", today=None):
    """Екі брендті/мекемені визуалды VS карточкасында қатар салыстыруға арналған құрылымдық дерек."""
    import stopped

    today_iso = today or datetime.date.today().isoformat()
    q_str = str(query_or_id or "").strip()
    comp_matches = [m for m in (qmdb_matches or ()) if isinstance(m, dict) and m.get("type") != "Қоспа"]
    qids = [str(m.get("id") or "") for m in comp_matches if m.get("id")]
    orgs_map = _S.get("orgs") or {}
    text_keys = orgs_in(q_str)
    qid_keys = [k for k in map(org_of, qids) if k]
    q_norm = " ".join(_norm(q_str))
    exact_keys = [
        k for k in text_keys
        if " ".join(_norm(clean_brand_title((orgs_map.get(k) or {}).get("t") or ""))) == q_norm
    ] if q_norm else []
    overlap_keys = [k for k in qid_keys if k in text_keys]
    if exact_keys:
        key = exact_keys[0]
    elif overlap_keys:
        key = overlap_keys[0]
    elif len(text_keys) == 1:
        key = text_keys[0]
    elif qid_keys:
        key = qid_keys[0]
    elif text_keys:
        key = text_keys[0]
    else:
        key = q_str if q_str in orgs_map else ""
    slim = orgs_map.get(key) if key else None

    comp = comp_matches[0] if comp_matches else None
    if not comp and slim:
        for qid in slim.get("ids") or []:
            c_obj = _company(qid)
            if c_obj:
                comp = c_obj
                break
    if not slim and not comp:
        return None

    raw_title = (slim or {}).get("t") or (comp or {}).get("title_kz") or (comp or {}).get("title") or q_str
    title = clean_brand_title(raw_title) or raw_title

    status = "none"
    cert_until = ""
    if comp:
        end_iso = str(comp.get("certificate_expires_iso") or "")[:10]
        raw_dmy = str(comp.get("date_end") or "").strip()
        cert_until = ".".join(reversed(end_iso.split("-"))) if end_iso else raw_dmy
        st_raw = str(comp.get("status") or "")
        comp_id = str(comp.get("id") or "")
        if comp.get("is_stopped") or st_raw in ("stopped", "revoked") or "Тоқтат" in st_raw or (comp_id and stopped.is_stopped(comp_id)):
            status = "revoked"
        elif end_iso:
            status = "expired" if end_iso < today_iso else "active"
        elif "Белсенді" in st_raw or comp.get("is_active_live"):
            status = "active"
        elif "аяқталған" in st_raw or "өткен" in st_raw:
            status = "expired"

    logo_url = str((comp or {}).get("image_url") or "")
    if not logo_url and slim:
        for qid in slim.get("ids") or []:
            c_alt = _company(qid)
            if c_alt and c_alt.get("image_url"):
                logo_url = str(c_alt["image_url"])
                break

    counts = None
    pure_facility = None
    kind_label = ""
    if key and slim:
        raw_prods = [p for p in (_S.get("products") or {}).values() if p["o"] == key and not _is_hidden_product(p)]
        c_dict = {"total": 0, "certified": 0, "pending": 0, "uncertified": 0, "pork": 0, "water": 0}
        for p in raw_prods:
            st, _ = live_status(p, today_iso)
            if st == "nonfood":
                continue
            c_dict["total"] += 1
            if st in ("listed", "restaurant") or (status == "active" and st != "water"):
                c_dict["certified"] += 1
            elif st == "water":
                c_dict["water"] += 1
            elif st in ("unlisted", "unclear"):
                c_dict["pending"] += 1
            else:
                c_dict["uncertified"] += 1
        counts = c_dict
        pure_facility = None
        kind_label = _short_kind(slim.get("f") or [], "manufacturer" if is_manufacturer((slim.get("ids") or [""])[0]) else "other", lang)
    elif comp:
        cat_t = str(comp.get("category_type") or "other")
        kind_label = _short_kind([], cat_t, lang)

    nav_id = key or str((comp or {}).get("id") or "")
    region = str((comp or {}).get("region_name") or (comp or {}).get("region") or "").strip()
    return {
        "id": nav_id,
        "org_key": key or "",
        "title": title,
        "kind_label": kind_label,
        "region": region,
        "status": status,
        "cert_until": cert_until,
        "logo_url": logo_url if logo_url.startswith(("http://", "https://")) else "",
        "counts": counts,
        "pure_facility": pure_facility,
    }


