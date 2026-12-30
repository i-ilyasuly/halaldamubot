# -*- coding: utf-8 -*-
"""«Halal ma?» бос чаттағы сұрау ұсыныстары (күнделікті Gemini 3.5 Flash-Lite пакеті + қатаң валидатор).

Архитектура (Патша бекіткен, 2026-12-30):
  1. Қосымша ашылған сайын ЖИ шақырылмайды: серверде күніне 1 рет (24 сағатта 1 рет)
     біздің НАҚТЫ базадан (мекемелер, зерттелген паспорттар, 230 Е-қоспа, fatwas.json)
     іріктелген фактілер бойынша `gemini-3.5-flash-lite` (тек AI Studio Free Tier, Ш-034)
     қазақша/орысша 60–90 қысқа сұраудан тұратын пакет жасайды.
  2. Әр сұрау сақталмас бұрын қатаң сүзгіден (валидатор) өтеді:
     - 1 қатарға сыяды (6..34 таңба), эмодзи мен артық белгі жоқ;
     - ойдан шығарылған бренд/Е-қоспа болмайды (тек базадағы нақты ref);
     - айыптаушы не жарнамалық тіл жоқ;
     - 3 слот теңгерімі: `place` (қала/мекеме), `product` (Е-қоспа/тауар), `fatwa` (пәтуа/сұрақ).
  3. Пакет Firestore-да бір құжатта сақталады: `app_config/chat_tips` (жадта 15 мин кэш).
  4. `GET /v1/chat/tips?lang=kz&city=Алматы` 0–5 мс ішінде кэштен жауап береді;
     пакет ескірсе, артқы ағында (1 дана құлыппен) күніне 1 рет жаңартады.
  5. Негізгі Telegram ботқа (`main`) мүлде тимейді.
"""
import datetime
import json
import os
import random
import re
import threading
import time

COLLECTION = "app_config"
DOCUMENT = "chat_tips"
MEM_TTL_S = 900
DEFAULT_TTL_HOURS = 24
DEFAULT_MODEL = "gemini-3.5-flash-lite"

MIN_LEN = 6
MAX_LEN = 34

SLOTS = ("place", "product", "fatwa")
ALLOWED_TOD = ("any", "morning", "lunch", "evening")
ALLOWED_SEASON = ("any", "winter", "summer", "ramadan", "qurban")

_KZ_TZ = datetime.timezone(datetime.timedelta(hours=5))

# mobile/src/places/cities.ts тізімімен дәл сәйкес 18 қала
CITIES = (
    "Алматы", "Астана", "Шымкент", "Қарағанды", "Ақтөбе", "Тараз",
    "Павлодар", "Өскемен", "Семей", "Атырау", "Қостанай", "Қызылорда",
    "Орал", "Петропавл", "Ақтау", "Түркістан", "Көкшетау", "Талдықорған",
)
_CITY_ALIASES = {
    "алматы": "Алматы", "almaty": "Алматы",
    "астана": "Астана", "astana": "Астана", "нұр-сұлтан": "Астана", "нур-султан": "Астана",
    "шымкент": "Шымкент", "shymkent": "Шымкент",
    "қарағанды": "Қарағанды", "караганда": "Қарағанды", "karaganda": "Қарағанды",
    "ақтөбе": "Ақтөбе", "актобе": "Ақтөбе", "aktobe": "Ақтөбе",
    "тараз": "Тараз", "taraz": "Тараз",
    "павлодар": "Павлодар", "pavlodar": "Павлодар",
    "өскемен": "Өскемен", "усть-каменогорск": "Өскемен", "оскемен": "Өскемен",
    "семей": "Семей", "semey": "Семей",
    "атырау": "Атырау", "atyrau": "Атырау",
    "қостанай": "Қостанай", "костанай": "Қостанай",
    "қызылорда": "Қызылорда", "кызылорда": "Қызылорда",
    "орал": "Орал", "уральск": "Орал",
    "петропавл": "Петропавл", "петропавловск": "Петропавл",
    "ақтау": "Ақтау", "актау": "Ақтау",
    "түркістан": "Түркістан", "туркестан": "Түркістан",
    "көкшетау": "Көкшетау", "кокшетау": "Көкшетау",
    "талдықорған": "Талдықорған", "талдыкорган": "Талдықорған",
}

_ECODE_RE = re.compile(r"(?i)(?<!\w)[eе]-?\s?(\d{3,4}[a-zа-я]?)\b")
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E0-\U0001F1FF"
    "]",
    re.UNICODE,
)
_BANNED_RE = re.compile(
    r"(?:алдайды|заңсыз|мошенник|обман|подделк|харам\s+екен|улы\s+өнім|лас\s+жер|"
    r"\bhttps?://|\bwww\.|\[IDs?:|\bID\s*:\s*\d|(?:\+7|8)\s*[\(\-]?\s*7\d{2})",
    re.I,
)
_LEGAL_PREFIX_RE = re.compile(
    r'^(?:ТОО|ИП|ЖШС|АО|АҚ|КХ|ШҚ|ПК|ФХ|ЧП|ООО|ТМ|Бренд|Кафе|Ресторан|Магазин|Дүкен|Мейрамхана)\s+["«»\'`]*',
    re.I,
)
_FATWA_FOOD_RE = re.compile(
    r"(?:желатин|спирт|доңыз|шошқа|тағам|тамақ|сусын|ірімшік|мәйек|балық|асшаян|кревет|"
    r"теңіз|шаян|краб|тауық|шұжық|\bсүт|\bқымыз|\bайран|сірке|\bкофе|дәрі-?дәрмек|әтір|"
    r"космет|бояғыш|тіс паст|тәтті|халал|қоспа|\bет\b|\bеті|\bетін|\bетті|мал сою|"
    r"сойылған|құрбандық|\bқұрма|ауызашар|балмұздақ|шоколад|коллаген|глицерин|кармин|фермент)",
    re.I,
)
_FATWA_EXCL_RE = re.compile(
    r"(?:зекет|ұрық|жыныс|талақ|неке|мәйіт|қабір|намаз|құбыла|ипотека|несие|крипто|"
    r"биткоин|сақал|мұрт|хиджаб|орамал|тату|құмар|лотерея|музыка|түсік|аборт|емшек|"
    r"сәби|құрсақ|қауесет|рәміз|мешіт|кәріз|саясат|сайлау|қарыз|өсім|жылжымайтын|"
    r"маркетинг|қамат|екпе|донор|трансплант|электр тог|омырау|сүт бауыр|\bлор\b|құлақ|"
    r"мұрын|хайуанат|ұстамау)",
    re.I,
)

# Жалпы мүмкіндіктер — әрқашан базамыз бен агентіміз сенімді жауап беретін сұраулар
GENERIC_REFS = {
    "generic:nearby_cafe",
    "generic:nearby_shop",
    "generic:nearby_meat",
    "generic:nearby_doner",
    "generic:nearby_burger",
    "generic:nearby_breakfast",
    "generic:cert_how",
    "generic:sausage_check",
    "generic:cheese_ferment",
    "generic:gelatin_candy",
    "generic:toothpaste",
    "generic:capsule_med",
}

# Резерв (fallback): интернет/модель болмаса не жартылай жауап берсе, пул әрқашан толық тұрады
STATIC_FALLBACK = {
    "kz": {
        "place": [
            {"text": "Жақын маңдағы халал кафелер", "city": "", "tod": "lunch", "season": "any", "ref": "generic:nearby_cafe"},
            {"text": "Халал бургер қайда бар?", "city": "", "tod": "evening", "season": "any", "ref": "generic:nearby_burger"},
            {"text": "Халал дүкен іздеп бер", "city": "", "tod": "any", "season": "any", "ref": "generic:nearby_shop"},
            {"text": "Маңайда халал донер бар ма?", "city": "", "tod": "lunch", "season": "any", "ref": "generic:nearby_doner"},
            {"text": "Халал ет қайдан аламын?", "city": "", "tod": "morning", "season": "any", "ref": "generic:nearby_meat"},
            {"text": "Таңғы асқа халал орын бар ма?", "city": "", "tod": "morning", "season": "any", "ref": "generic:nearby_breakfast"},
        ],
        "product": [
            {"text": "E471 халал ма?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "E120 неден жасалады?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "E322 рұқсат па?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "E476 халал ма?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "Желатин халал ма?", "city": "", "tod": "any", "season": "any", "ref": "generic:gelatin_candy"},
            {"text": "Глицерин халал ма?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
        ],
        "fatwa": [
            {"text": "Мармеладта желатин бар ма?", "city": "", "tod": "any", "season": "any", "ref": "generic:gelatin_candy"},
            {"text": "Сырда қандай фермент болады?", "city": "", "tod": "morning", "season": "any", "ref": "generic:cheese_ferment"},
            {"text": "Сертификатты қалай тексеремін?", "city": "", "tod": "any", "season": "any", "ref": "generic:cert_how"},
            {"text": "Тіс пастасы халал ма?", "city": "", "tod": "morning", "season": "any", "ref": "generic:toothpaste"},
            {"text": "Дәрі капсуласы неден жасалады?", "city": "", "tod": "any", "season": "winter", "ref": "generic:capsule_med"},
            {"text": "Шұжықтың құрамын тексеру", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
        ],
    },
    "ru": {
        "place": [
            {"text": "Халяль-кафе рядом", "city": "", "tod": "lunch", "season": "any", "ref": "generic:nearby_cafe"},
            {"text": "Где есть халяль-бургер?", "city": "", "tod": "evening", "season": "any", "ref": "generic:nearby_burger"},
            {"text": "Найди халяль-магазин", "city": "", "tod": "any", "season": "any", "ref": "generic:nearby_shop"},
            {"text": "Есть халяль-донер рядом?", "city": "", "tod": "lunch", "season": "any", "ref": "generic:nearby_doner"},
            {"text": "Где купить халяль-мясо?", "city": "", "tod": "morning", "season": "any", "ref": "generic:nearby_meat"},
            {"text": "Халяль-завтрак рядом", "city": "", "tod": "morning", "season": "any", "ref": "generic:nearby_breakfast"},
        ],
        "product": [
            {"text": "E471 — это халяль?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "Из чего делают E120?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "E322 разрешён?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "E476 — это халяль?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
            {"text": "Желатин — это халяль?", "city": "", "tod": "any", "season": "any", "ref": "generic:gelatin_candy"},
            {"text": "Глицерин — это халяль?", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
        ],
        "fatwa": [
            {"text": "Есть ли желатин в мармеладе?", "city": "", "tod": "any", "season": "any", "ref": "generic:gelatin_candy"},
            {"text": "Какой фермент в сыре?", "city": "", "tod": "morning", "season": "any", "ref": "generic:cheese_ferment"},
            {"text": "Как проверить сертификат?", "city": "", "tod": "any", "season": "any", "ref": "generic:cert_how"},
            {"text": "Зубная паста — халяль?", "city": "", "tod": "morning", "season": "any", "ref": "generic:toothpaste"},
            {"text": "Из чего капсулы лекарств?", "city": "", "tod": "any", "season": "winter", "ref": "generic:capsule_med"},
            {"text": "Проверить состав колбасы", "city": "", "tod": "any", "season": "any", "ref": "generic:sausage_check"},
        ],
    },
}

_LOCK = threading.Lock()
_REFRESH_LOCK = threading.Lock()
_CACHE = {"ts": 0.0, "data": None, "loaded": False}
_LAST_ATTEMPT_MONO = None  # None: Cloud Run gVisor-да time.monotonic() 0-ден басталады!
_MIN_RETRY_S = 300.0  # Модель сәтсіз болса, кемі 5 мин қайта шақырмаймыз


def clear_cache():
    """Жад кэшін тазалау (тесттер үшін)."""
    global _LAST_ATTEMPT_MONO
    with _LOCK:
        _CACHE["ts"] = 0.0
        _CACHE["data"] = None
        _CACHE["loaded"] = False
        _LAST_ATTEMPT_MONO = None


def _today_kz(now_utc=None):
    dt = now_utc or datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(_KZ_TZ).date().isoformat()


def _season_for(now_utc=None):
    dt = now_utc or datetime.datetime.now(datetime.timezone.utc)
    month = dt.astimezone(_KZ_TZ).month if dt.tzinfo else dt.month
    if month in (12, 1, 2):
        return "winter"
    if month in (6, 7, 8):
        return "summer"
    return "any"


def _ttl_seconds():
    try:
        hours = float(os.environ.get("CHAT_TIPS_TTL_HOURS") or DEFAULT_TTL_HOURS)
        return max(3600.0, hours * 3600.0)
    except (TypeError, ValueError):
        return float(DEFAULT_TTL_HOURS * 3600)


def normalize_lang(raw):
    s = str(raw or "").strip().lower()
    return "ru" if s.startswith("ru") else "kz"


def normalize_city(raw):
    s = str(raw or "").strip().lower()
    s = re.sub(r"^(?:г\.|қ\.|город|қаласы)\s*", "", s)
    s = re.sub(r"\s*(?:қаласы|қ\.|облысы|область)$", "", s).strip()
    if not s or s == "*":
        return ""
    if s in _CITY_ALIASES:
        return _CITY_ALIASES[s]
    for alias, canon in _CITY_ALIASES.items():
        if alias in s:
            return canon
    return ""


def _norm_ecode(raw):
    m = _ECODE_RE.search(str(raw or ""))
    if not m:
        return ""
    return "E" + m.group(1).upper().replace("А", "A").replace("В", "B").replace("С", "C")


def _clean_brand(title):
    s = str(title or "").strip()
    if not s:
        return ""
    # Жақша ішіндегі артық заңды мәтінді алып тастаймыз: "Bahandi (ТОО ...)" -> "Bahandi"
    s = re.sub(r"\s*\([^)]*\)", "", s).strip()
    s = _LEGAL_PREFIX_RE.sub("", s).strip()
    s = s.strip('«»"\'`.,-–— ')
    s = re.sub(r"\s+", " ", s)
    # Өте ұзын заңды атаулар не таза цифрлар бір қатарға жарамайды
    if len(s) < 3 or len(s) > 20:
        return ""
    if re.search(r"(?:ЖШС|ТОО|ИП\b|АО\b|АҚ\b|ФХ\b|КХ\b|ООО\b|БИН|ИИН)", s, re.I):
        return ""
    if not re.search(r"[A-Za-zА-Яа-яӘәҒғҚқҢңӨөҰұҮүҺһІі]", s):
        return ""
    return s


def _is_active_company(item, today_iso):
    if not isinstance(item, dict):
        return False
    if item.get("is_stopped") or item.get("is_archived"):
        return False
    st = str(item.get("status") or item.get("certificate_status") or "").strip().lower()
    if any(bad in st for bad in ("expired", "revoked", "stopped", "мерзімі өткен", "тоқтатыл", "истек", "отозван", "приостанов")):
        return False
    end = str(item.get("certificate_expires_iso") or item.get("certificate_date_end") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", end) and end[:10] < today_iso:
        return False
    return True


def _extract_company_cities(item):
    found = []
    for raw in [item.get("region_name"), item.get("region"), item.get("address")] + list(item.get("cities") or []):
        c = normalize_city(raw)
        if c and c not in found:
            found.append(c)
    return found


def _load_food_fatwas():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fatwas.json")
    try:
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
    except Exception:
        return []
    out = []
    seen = set()
    for _, title in rows:
        t = str(title or "").strip()
        if not t or len(t) > 95:
            continue
        if _FATWA_FOOD_RE.search(t) and not _FATWA_EXCL_RE.search(t):
            clean = t.capitalize() if t.isupper() else t
            key = clean.lower()
            if key not in seen:
                seen.add(key)
                out.append(clean)
    return out


def _unwrap_snapshot_items(raw_items):
    """sync_core.fetch_snapshot() қайтаратын {'k','v','data':{...}} жазбаларын ашады (тік dict-ті де қабылдайды)."""
    out = []
    for row in raw_items or []:
        if not isinstance(row, dict):
            continue
        inner = row.get("data")
        if isinstance(inner, dict):
            merged = dict(inner)
            if not merged.get("id") and row.get("k"):
                merged["id"] = str(row["k"])
            out.append(merged)
        else:
            out.append(row)
    return out


def sample_grounding(db=None, companies=None, ingredients=None, orgs=None, fatwas=None, today_kz=None):
    """Базадан бүгінгі күнге ротацияланатын 100% нақты кандидаттар жиынтығын дайындайды."""
    today_iso = today_kz or _today_kz()
    rng = random.Random(f"halal-tips-v1-{today_iso}")

    # 1. Мекемелер мен қоспаларды жүктеу (бар болса кэштен/снапшоттан, ауыр сканерлеусіз)
    if companies is None and db is not None:
        try:
            import sync_core
            snap = sync_core.fetch_snapshot(db, "companies") or {}
            companies = snap.get("items") or []
        except Exception:
            companies = []
    companies = _unwrap_snapshot_items(companies)

    if ingredients is None and db is not None:
        try:
            import sync_core
            snap = sync_core.fetch_snapshot(db, "ingredients") or {}
            ingredients = snap.get("items") or []
        except Exception:
            ingredients = []
    ingredients = _unwrap_snapshot_items(ingredients)

    if orgs is None and db is not None:
        try:
            import org_catalog
            if org_catalog.ready(db):
                orgs = list((org_catalog._S.get("orgs") or {}).values())
            else:
                orgs = []
        except Exception:
            orgs = []
    orgs = list(orgs or [])

    if fatwas is None:
        fatwas = _load_food_fatwas()
    fatwas = list(fatwas or [])

    # Тоқтатылған ID-лерді сүземіз
    try:
        import stopped
        stopped_ids = stopped.ids()
    except Exception:
        stopped_ids = frozenset()

    refs = dict.fromkeys(GENERIC_REFS, {"kind": "generic"})

    # 2. Қалалар бойынша белсенді, таза атаулы мекемелер (әділ күнделікті ротация)
    by_city = {c: [] for c in CITIES}
    seen_brands_per_city = {c: set() for c in CITIES}
    for comp in companies:
        cid = str(comp.get("id") or "").strip()
        if cid and cid in stopped_ids:
            continue
        if not _is_active_company(comp, today_iso):
            continue
        brand = _clean_brand(comp.get("title") or comp.get("title_kz") or comp.get("title_ru"))
        if not brand:
            continue
        c_cities = _extract_company_cities(comp)
        for city in c_cities:
            bkey = brand.lower()
            if bkey not in seen_brands_per_city[city]:
                seen_brands_per_city[city].add(bkey)
                by_city[city].append(brand)

    sampled_companies = []
    for city in CITIES:
        pool = sorted(by_city[city])
        if not pool:
            continue
        rng.shuffle(pool)
        # Ірі қалаларға 2, қалғандарына 1–2 нақты бренд
        take = 2 if city in ("Алматы", "Астана", "Шымкент", "Қарағанды", "Ақтөбе", "Атырау") else 1
        for brand in pool[:take]:
            ref = f"company:{city}:{brand}"
            sampled_companies.append({"ref": ref, "brand": brand, "city": city})
            refs[ref] = {"kind": "company", "brand": brand, "city": city}

    # 3. Зерттелген бренд паспорттары (org_catalog)
    org_pool = []
    seen_orgs = set()
    for org in orgs:
        if not isinstance(org, dict):
            continue
        name = _clean_brand(org.get("name") or org.get("title"))
        if not name or name.lower() in seen_orgs:
            continue
        seen_orgs.add(name.lower())
        org_pool.append(name)
    org_pool.sort()
    rng.shuffle(org_pool)
    sampled_orgs = []
    for name in org_pool[:8]:
        ref = f"org:{name}"
        sampled_orgs.append({"ref": ref, "brand": name})
        refs[ref] = {"kind": "org", "brand": name}

    # 4. Базадағы барлық нақты Е-қоспалар
    all_ecodes = set()
    ing_candidates = []
    seen_ec = set()
    for ing in ingredients:
        if not isinstance(ing, dict):
            continue
        title = str(ing.get("title") or ing.get("name") or "").strip()
        ec = _norm_ecode(title) or _norm_ecode(ing.get("slug"))
        if ec:
            all_ecodes.add(ec)
            if ec not in seen_ec:
                seen_ec.add(ec)
                st = str(ing.get("status") or "").strip()[:30]
                ing_candidates.append({"code": ec, "title": title[:40], "status": st})
    ing_candidates.sort(key=lambda x: x["code"])
    rng.shuffle(ing_candidates)
    sampled_ingredients = []
    for ing in ing_candidates[:10]:
        ref = f"ing:{ing['code']}"
        sampled_ingredients.append({"ref": ref, **ing})
        refs[ref] = {"kind": "ing", "code": ing["code"], "title": ing["title"]}

    # 5. Ресми ҚМДБ пәтуалары (fatwas.json)
    fatwa_pool = list(fatwas)
    rng.shuffle(fatwa_pool)
    sampled_fatwas = []
    for idx, title in enumerate(fatwa_pool[:10], start=1):
        ref = f"fatwa:{idx}"
        sampled_fatwas.append({"ref": ref, "title": title})
        refs[ref] = {"kind": "fatwa", "title": title}

    return {
        "day": today_iso,
        "season": _season_for(),
        "companies": sampled_companies,
        "orgs": sampled_orgs,
        "ingredients": sampled_ingredients,
        "fatwas": sampled_fatwas,
        "all_ecodes": all_ecodes,
        "refs": refs,
    }


def _norm_dedup(text):
    s = re.sub(r"[^a-zа-яёәғқңөұүһі0-9]+", " ", str(text or "").lower()).strip()
    return re.sub(r"\s+", " ", s)


def _brand_present(brand, text):
    """Сұрау мәтінінде бренд атының өзі (не басты түбірі) бар екенін тексереді."""
    t = _norm_dedup(text)
    b = _norm_dedup(brand)
    if not b:
        return False
    if b in t:
        return True
    # Кирилл/латын не бірінші ұзын сөз сәйкестігі
    parts = [p for p in b.split() if len(p) >= 3]
    return bool(parts and any(p[:4] in t for p in parts))


def validate_item(raw, grounding):
    """Бір ұсынысты барлық қатаң ережелер бойынша тексереді. Өтсе — таза dict, өтпесе — None."""
    if not isinstance(raw, dict):
        return None
    slot = str(raw.get("slot") or "").strip().lower()
    if slot not in SLOTS:
        return None

    text = str(raw.get("text") or "").strip()
    if not text or "\n" in text or "\r" in text or "\t" in text:
        return None
    # Алдыңғы нөмірлеу/маркер не қос тырнақша болса алып тастаймыз
    text = re.sub(r"^(?:[\-•*–—]|\d+[\.\)])\s*", "", text).strip()
    if len(text) >= 2 and text[0] in ('"', "'", "«") and text[-1] in ('"', "'", "»"):
        text = text[1:-1].strip()
    text = re.sub(r"\s+", " ", text)

    if len(text) < MIN_LEN or len(text) > MAX_LEN:
        return None
    if _EMOJI_RE.search(text) or _BANNED_RE.search(text):
        return None

    ref = str(raw.get("ref") or "").strip()
    refs = (grounding or {}).get("refs") or {}
    if ref not in refs:
        return None
    ref_meta = refs[ref]

    # Егер мәтінде Е-код аталса, ол НАҚТЫ базада бар болуы шарт (Zero-Dead-End!)
    all_ecodes = (grounding or {}).get("all_ecodes") or set()
    if all_ecodes:
        for m in _ECODE_RE.finditer(text):
            ec = "E" + m.group(1).upper().replace("А", "A").replace("В", "B").replace("С", "C")
            if ec not in all_ecodes:
                return None

    # Егер нақты мекеме не паспортқа сілтесе, оның атауы мәтінде міндетті түрде болуы керек
    if ref_meta.get("kind") in ("company", "org"):
        if not _brand_present(ref_meta.get("brand", ""), text):
            return None
    elif ref_meta.get("kind") == "ing":
        code = ref_meta.get("code", "")
        if code and code.lower() not in text.lower().replace("е", "e").replace("-", "").replace(" ", ""):
            return None

    tod = str(raw.get("tod") or "any").strip().lower()
    if tod not in ALLOWED_TOD:
        tod = "any"
    season = str(raw.get("season") or "any").strip().lower()
    if season not in ALLOWED_SEASON:
        season = "any"

    city = normalize_city(raw.get("city") or "")
    if ref_meta.get("kind") == "company":
        city = ref_meta.get("city", city)
    elif slot != "place":
        city = ""

    return {
        "slot": slot,
        "text": text,
        "city": city,
        "tod": tod,
        "season": season,
        "ref": ref,
    }


def build_grounded_fallback(grounding):
    """Модель жауап бермесе не пул толық болмаса — нақты база деректері + резервтен таза пул құрады."""
    out = {
        "kz": {s: [] for s in SLOTS},
        "ru": {s: [] for s in SLOTS},
    }
    seen = {"kz": set(), "ru": set()}

    def _add(lang, item):
        v = validate_item(item, grounding)
        if not v:
            return
        k = _norm_dedup(v["text"])
        if k in seen[lang]:
            return
        seen[lang].add(k)
        out[lang][v["slot"]].append({
            "text": v["text"],
            "city": v["city"],
            "tod": v["tod"],
            "season": v["season"],
        })

    # 1. Нақты мекемелерден қалалық сұраулар
    for c in (grounding or {}).get("companies") or []:
        brand, city, ref = c["brand"], c["city"], c["ref"]
        kz_text = f"{brand} халал ма?" if len(f"{brand} халал ма?") <= MAX_LEN else f"{brand} сертификаты?"
        ru_text = f"{brand} — халяль?" if len(f"{brand} — халяль?") <= MAX_LEN else f"Сертификат {brand}?"
        _add("kz", {"slot": "place", "text": kz_text, "city": city, "tod": "any", "season": "any", "ref": ref})
        _add("ru", {"slot": "place", "text": ru_text, "city": city, "tod": "any", "season": "any", "ref": ref})

    # 2. Зерттелген паспорттардан өнім сұраулары
    for o in (grounding or {}).get("orgs") or []:
        brand, ref = o["brand"], o["ref"]
        kz_text = f"{brand} өнімдері халал ма?"
        if len(kz_text) > MAX_LEN:
            kz_text = f"{brand} халал ма?"
        ru_text = f"Продукция {brand} халяль?"
        if len(ru_text) > MAX_LEN:
            ru_text = f"{brand} — халяль?"
        _add("kz", {"slot": "product", "text": kz_text, "city": "", "tod": "any", "season": "any", "ref": ref})
        _add("ru", {"slot": "product", "text": ru_text, "city": "", "tod": "any", "season": "any", "ref": ref})

    # 3. Базадағы нақты Е-қоспалар
    for ing in (grounding or {}).get("ingredients") or []:
        code, ref = ing["code"], ing["ref"]
        _add("kz", {"slot": "product", "text": f"{code} рұқсат па?", "city": "", "tod": "any", "season": "any", "ref": ref})
        _add("ru", {"slot": "product", "text": f"{code} разрешён?", "city": "", "tod": "any", "season": "any", "ref": ref})

    # 4. Статикалық тексерілген резервпен толықтыру
    all_ecodes = (grounding or {}).get("all_ecodes") or set()
    for lang in ("kz", "ru"):
        for slot in SLOTS:
            for item in STATIC_FALLBACK[lang][slot]:
                # Резервтегі Е-қоспа нақты базада болмаса, өткізіп жібереміз
                if all_ecodes:
                    m = _ECODE_RE.search(item["text"])
                    if m and ("E" + m.group(1).upper()) not in all_ecodes:
                        continue
                _add(lang, {"slot": slot, **item})

    return out


def validate_pack(raw_pack, grounding):
    """Gemini қайтарған JSON пакетін валидациялап, жетіспейтін слоттарды нақты резервпен толықтырады."""
    out = {
        "kz": {s: [] for s in SLOTS},
        "ru": {s: [] for s in SLOTS},
    }
    seen = {"kz": set(), "ru": set()}
    accepted_ai = 0

    if isinstance(raw_pack, dict):
        for lang in ("kz", "ru"):
            items = raw_pack.get(lang)
            if not isinstance(items, list):
                continue
            for raw in items:
                v = validate_item(raw, grounding)
                if not v:
                    continue
                k = _norm_dedup(v["text"])
                if k in seen[lang]:
                    continue
                seen[lang].add(k)
                out[lang][v["slot"]].append({
                    "text": v["text"],
                    "city": v["city"],
                    "tod": v["tod"],
                    "season": v["season"],
                })
                accepted_ai += 1

    # Әр слотта кемінде 6 сұрау болуы үшін нақты базалық резервпен толықтырамыз
    fb = build_grounded_fallback(grounding)
    for lang in ("kz", "ru"):
        for slot in SLOTS:
            # Қалалық не жалпы резервті қосу: place кемі 10, қалғандары кемі 6
            target = 12 if slot == "place" else 6
            for item in fb[lang][slot]:
                if len(out[lang][slot]) >= target:
                    break
                k = _norm_dedup(item["text"])
                if k not in seen[lang]:
                    seen[lang].add(k)
                    out[lang][slot].append(item)

    return out, accepted_ai


def _build_prompt(grounding):
    payload = {
        "day": grounding["day"],
        "season": grounding["season"],
        "companies": grounding["companies"][:24],
        "researched_brands": grounding["orgs"][:8],
        "ingredients": grounding["ingredients"][:10],
        "fatwas": grounding["fatwas"][:10],
        "generic_refs": sorted(GENERIC_REFS),
    }
    return (
        "Сен — Қазақстандағы ҚМДБ «Halal ma?» мобильді қосымшасының бос чат экранына арналған "
        "қысқа әрі тірі сұрау ұсыныстарын жасайтын редакторсың.\n\n"
        "ҚАТАҢ ЕРЕЖЕЛЕР:\n"
        "1. ТЕК төмендегі JSON ішіндегі нақты деректер мен `generic_refs` тізіміне сүйен. "
        "Ойдан бренд, Е-қоспа не пәтуа ҚОСПА!\n"
        "2. Әр сұрау 1 қатарға сыюы тиіс: ҰЗЫНДЫҒЫ 6..32 таңба (34-тен асырма!).\n"
        "3. Эмодзи, тырнақша, нөмірлеу, ресми ұзын сөз, жарнамалық не айыптаушы тіл ҚОЛДАНБА. "
        "Тек бейтарап, тірі адамның сұрағы (мыс: «Bahandi халал ма?», «E476 рұқсат па?», «Сырдағы фермент үкімі»).\n"
        "4. Әр сұрауға дәл 1 `slot` қой:\n"
        "   - `place`: қалалық мекеме/бренд (`companies`) немесе жақын орын (`generic:nearby_*`). "
        "Мекемеге нақты `city` қой, жалпы сұрауға `city: \"\"`.\n"
        "   - `product`: базадағы Е-қоспа (`ingredients`) немесе зерттелген бренд өнімдері (`researched_brands`).\n"
        "   - `fatwa`: ресми пәтуалар (`fatwas`) немесе жалпы халал/құрам сұрақтары (`generic:*`).\n"
        "5. Әр сұрауда `ref` өрісі төмендегі деректердегі ДӘЛ сол `ref` кілті болуы міндетті!\n"
        "6. `tod`: `morning` | `lunch` | `evening` | `any`. `season`: `winter` | `summer` | `ramadan` | `qurban` | `any`.\n"
        "7. Қазақша (`kz`) 36 сұрау (16 place, 10 product, 10 fatwa) және орысша (`ru`) 36 сұрау "
        "(16 place, 10 product, 10 fatwa) қайтар.\n\n"
        "ТЕК мына форматта таза JSON қайтар:\n"
        '{"kz": [{"slot":"place","text":"...","city":"Алматы","tod":"lunch","season":"any","ref":"..."}], '
        '"ru": [{"slot":"place","text":"...","city":"Алматы","tod":"lunch","season":"any","ref":"..."}]}\n\n'
        "БАЗА ДЕРЕКТЕРІ:\n" + json.dumps(payload, ensure_ascii=False)
    )


_FREE_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite")


def _call_gemini(grounding):
    """Тегін AI Studio арқылы lite модельдер тізбегін шақырады (Ш-034: ақылы Vertex AI жоқ)."""
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    primary = (os.environ.get("CHAT_TIPS_MODEL") or DEFAULT_MODEL).strip()
    models = []
    for m in (primary, *_FREE_MODELS):
        if m and m not in models:
            models.append(m)
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key, http_options={"timeout": 15000})
    except Exception as e:
        print(f"[chat_tips] genai client init failed: {type(e).__name__}: {e}")
        return None

    prompt = _build_prompt(grounding)
    cfg = types.GenerateContentConfig(temperature=0.7, response_mime_type="application/json")
    for model in models:
        try:
            resp = client.models.generate_content(model=model, contents=prompt, config=cfg)
            raw_text = (getattr(resp, "text", None) or "").strip()
            if not raw_text:
                continue
            if raw_text.startswith("```"):
                raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.S).strip()
            return json.loads(raw_text)
        except Exception as e:
            print(f"[chat_tips] gemini generation failed ({model}): {type(e).__name__}: {e}")
    return None


def generate_pack(db=None, generate_fn=None, companies=None, ingredients=None, orgs=None, fatwas=None, now_utc=None):
    """Жаңа күнделікті пакетті жасайды, валидациялайды және (db берілсе) Firestore-ға сақтайды."""
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    today_iso = _today_kz(now)
    grounding = sample_grounding(
        db=db, companies=companies, ingredients=ingredients, orgs=orgs, fatwas=fatwas, today_kz=today_iso
    )
    fn = generate_fn or _call_gemini
    raw = None
    try:
        raw = fn(grounding)
    except Exception as e:
        print(f"[chat_tips] generator error: {type(e).__name__}: {e}")

    validated, accepted_ai = validate_pack(raw, grounding)
    model = (os.environ.get("CHAT_TIPS_MODEL") or DEFAULT_MODEL).strip()
    doc = {
        "version": today_iso,
        "day": today_iso,
        "source": "gemini" if accepted_ai >= 6 else "fallback",
        "model": model if accepted_ai >= 6 else "fallback",
        "ai_accepted": accepted_ai,
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "packs": validated,
    }

    if db is not None and accepted_ai >= 6:
        try:
            db.collection(COLLECTION).document(DOCUMENT).set(doc)
        except Exception as e:
            print(f"[chat_tips] firestore save error: {type(e).__name__}: {e}")

    with _LOCK:
        _CACHE["data"] = doc
        _CACHE["ts"] = time.monotonic()
        _CACHE["loaded"] = True
    return doc


def _fetch_stored(db, force_refresh=False):
    if db is None:
        return None
    now_mono = time.monotonic()
    with _LOCK:
        if not force_refresh and _CACHE["loaded"] and (now_mono - _CACHE["ts"]) < MEM_TTL_S:
            return _CACHE["data"]
    try:
        snap = db.collection(COLLECTION).document(DOCUMENT).get()
        data = snap.to_dict() if getattr(snap, "exists", False) else None
    except Exception:
        with _LOCK:
            return _CACHE["data"] if _CACHE["loaded"] else None
    with _LOCK:
        _CACHE["data"] = data if isinstance(data, dict) else None
        _CACHE["ts"] = time.monotonic()
        _CACHE["loaded"] = True
        return _CACHE["data"]


def is_stale(doc, now_utc=None):
    if not isinstance(doc, dict) or not isinstance(doc.get("packs"), dict):
        return True
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    if doc.get("day") != _today_kz(now):
        return True
    raw_ts = str(doc.get("generated_at") or "").strip()
    if not raw_ts:
        return True
    try:
        if raw_ts.endswith("Z"):
            raw_ts = raw_ts[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(raw_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return (now - dt).total_seconds() >= _ttl_seconds()
    except ValueError:
        return True


def refresh_if_stale(db, generate_fn=None, background=True, now_utc=None):
    """Егер пакет ескірсе не жоқ болса, күніне 1 рет жаңартады (бір ғана ағынмен)."""
    global _LAST_ATTEMPT_MONO
    doc = _fetch_stored(db)
    if not is_stale(doc, now_utc=now_utc):
        return doc
    now_mono = time.monotonic()
    with _LOCK:
        if generate_fn is None and _LAST_ATTEMPT_MONO is not None and (now_mono - _LAST_ATTEMPT_MONO) < _MIN_RETRY_S:
            return doc
        _LAST_ATTEMPT_MONO = now_mono

    def _work():
        acquired = _REFRESH_LOCK.acquire(blocking=False) if background else _REFRESH_LOCK.acquire(timeout=20.0)
        if not acquired:
            return
        try:
            with _LOCK:
                cur = _CACHE["data"] if _CACHE["loaded"] else None
            if cur is not None and not is_stale(cur, now_utc=now_utc):
                return
            generate_pack(db=db, generate_fn=generate_fn, now_utc=now_utc)
        finally:
            _REFRESH_LOCK.release()

    if background:
        threading.Thread(target=_work, daemon=True).start()
        return doc
    _work()
    with _LOCK:
        return _CACHE["data"]


def _filter_slots_for_client(pack_lang, city):
    """Клиентке тек таңдалған қала + жалпы сұрауларды ғана жібереді (трафик үнемдеу)."""
    places = list((pack_lang or {}).get("place") or [])
    if city:
        city_items = [x for x in places if x.get("city") == city]
        general_items = [x for x in places if not x.get("city")]
        filtered_places = city_items + general_items
    else:
        # Қала белгісіз болса — тек жалпы орын сұраулары (басқа қаланың мекемесі шықпайды)
        filtered_places = [x for x in places if not x.get("city")]
        if len(filtered_places) < 4:
            filtered_places = places[:10]
    return {
        "place": filtered_places[:20],
        "product": list((pack_lang or {}).get("product") or [])[:20],
        "fatwa": list((pack_lang or {}).get("fatwa") or [])[:20],
    }


def get_tips(db=None, lang="kz", city="", background_refresh=True, generate_fn=None, now_utc=None):
    """GET /v1/chat/tips жауабын лезде қайтарады (0–5 мс, блоктамайды)."""
    norm_lang = normalize_lang(lang)
    norm_city = normalize_city(city)
    doc = _fetch_stored(db)

    if is_stale(doc, now_utc=now_utc) and db is not None:
        if background_refresh:
            refresh_if_stale(db, generate_fn=generate_fn, background=True, now_utc=now_utc)
        else:
            doc = refresh_if_stale(db, generate_fn=generate_fn, background=False, now_utc=now_utc)

    if not isinstance(doc, dict) or not isinstance(doc.get("packs"), dict):
        grounding = sample_grounding(db=db, today_kz=_today_kz(now_utc))
        fb = build_grounded_fallback(grounding)
        now = now_utc or datetime.datetime.now(datetime.timezone.utc)
        doc = {
            "version": _today_kz(now),
            "source": "fallback",
            "model": "fallback",
            "generated_at": now.isoformat().replace("+00:00", "Z"),
            "packs": fb,
        }

    pack_lang = (doc.get("packs") or {}).get(norm_lang) or {}
    return {
        "version": str(doc.get("version") or _today_kz(now_utc)),
        "source": str(doc.get("source") or "fallback"),
        "model": str(doc.get("model") or "fallback"),
        "lang": norm_lang,
        "city": norm_city,
        "generated_at": str(doc.get("generated_at") or ""),
        "slots": _filter_slots_for_client(pack_lang, norm_city),
    }
