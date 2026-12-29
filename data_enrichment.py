"""
data_enrichment.py — ҚМДБ Halal Damu базасына арналған Medallion (Bronze → Silver → Gold)
деректерді тазарту, байыту, инкременталды хэш-синхрондау және gemini-embedding-2 (768-dim MRL)
векторлық конвейері.
"""

import hashlib
import html
import math
import os
import re
import time
from datetime import datetime, timezone

EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_DIMS = 768  # MRL 768-dim: 4x жылдам әрі ықшам, сапасы ~3072-ге тең
EMBEDDING_BATCH_SIZE = 40

_GENAI_EMBED_CLIENT = None
_GENAI_EMBED_KEY = None

CATEGORY_TYPE_LABELS_KZ = {
    "restaurant": "Тамақтану орны (кафе/мейрамхана/фастфуд)",
    "manufacturer": "Өндіруші (зауыт/фабрика)",
    "store": "Дүкен / сауда орны",
    "other": "Мекеме / өнім",
}

CATEGORY_SYNONYMS = {
    "сүт": "сүт, молоко, айран, кефир, қаймақ, сметана, йогурт, сүзбе, творог, ірімшік, сыр, май",
    "молоч": "сүт, молоко, айран, кефир, қаймақ, сметана, йогурт, сүзбе, творог, ірімшік, сыр",
    "ет": "ет, мясо, сиыр еті, жылқы еті, қой еті, қасапхана, мясная лавка",
    "мяс": "ет, мясо, сиыр еті, жылқы еті, қой еті, қасапхана",
    "шұжық": "шұжық, колбаса, сосиски, сардельки, деликатес, қазы, шұжық өнімдері",
    "колбас": "шұжық, колбаса, сосиски, сардельки, деликатес, қазы",
    "құс": "құс еті, тауық, курица, птица, бройлер, үйрек, күркетауық",
    "птиц": "құс еті, тауық, курица, птица, бройлер",
    "кондитер": "тәттілер, кондитер, торт, пирожное, печенье, шоколад, кәмпит, сладости, выпечка, десерт",
    "тәтті": "тәттілер, кондитер, торт, печенье, шоколад, кәмпит, сладости, десерт",
    "фастфуд": "фастфуд, донер, дөнер, шаурма, бургер, пицца, суши, ролл, fast food",
    "тамақтан": "кафе, мейрамхана, ресторан, асхана, тамақтану орны, қоғамдық тамақтану, столовая",
    "общепит": "кафе, мейрамхана, ресторан, асхана, тамақтану орны, столовая",
    "жартылай": "жартылай фабрикат, полуфабрикаты, манты, пельмени, тұшпара, котлет, самса",
    "полуфабрик": "жартылай фабрикат, полуфабрикаты, манты, пельмени, тұшпара, котлет",
    "сусын": "сусын, напитки, шырын, сок, шай, чай, кофе, лимонад, балмұздақ",
    "напит": "сусын, напитки, шырын, сок, шай, чай, кофе, лимонад",
    "балмұздақ": "балмұздақ, мороженое, ice cream, десерт",
    "морожен": "балмұздақ, мороженое, ice cream, десерт",
    "нан": "нан, хлеб, бәліш, выпечка, наубайхана, пекарня, ұн",
    "хлеб": "нан, хлеб, выпечка, наубайхана, пекарня",
    "дәмдеуіш": "дәмдеуіш, специи, приправы, соус, кетчуп, майонез",
}


def _strip_html(text) -> str:
    if not text:
        return ""
    s = html.unescape(str(text))
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"</p>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _clean_title_value(raw_title, legal_name="") -> str:
    t = html.unescape(str(raw_title or "")).strip()
    # ҚМДБ базасында 50 мекеменің title өрісі жай "–" сызықша болып тұр
    if not t or t in ("–", "-", "—", ".", "null", "None"):
        t = html.unescape(str(legal_name or "")).strip()
    t = re.sub(r"\s+", " ", t).strip()
    return t or "Белгісіз"


def parse_iso_or_dot_date(raw_date):
    """
    '2027-06-04' немесе '04.06.2027' форматын (iso_yyyy_mm_dd, display_dd_mm_yyyy) жұбына айналдырады.
    """
    if not raw_date:
        return "", ""
    s = str(raw_date).strip()
    if not s or s.lower() in ("none", "null"):
        return "", ""
    # YYYY-MM-DD (немесе ISO timestamp)
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        y, mo, d = m_iso.groups()
        return f"{y}-{mo}-{d}", f"{d}.{mo}.{y}"
    # DD.MM.YYYY
    m_dot = re.match(r"^(\d{2})\.(\d{2})\.(\d{4})", s)
    if m_dot:
        d, mo, y = m_dot.groups()
        return f"{y}-{mo}-{d}", f"{d}.{mo}.{y}"
    return "", s


def extract_certificate_dates(raw_doc: dict):
    """
    ҚМДБ базасындағы 100% мекемеде бар `certificate.issued_at` / `certificate.expires_at`
    және ескі `certificate_date_start` / `certificate_date_end` өрістерін біріктіреді.
    Қайтарады: (issued_iso, expires_iso, display_start, display_end, cert_number)
    """
    cert = raw_doc.get("certificate") if isinstance(raw_doc.get("certificate"), dict) else {}
    raw_start = cert.get("issued_at") or raw_doc.get("certificate_date_start") or ""
    raw_end = cert.get("expires_at") or raw_doc.get("certificate_date_end") or ""
    cert_num = str(cert.get("number") or raw_doc.get("registration_number") or "").strip()

    issued_iso, disp_start = parse_iso_or_dot_date(raw_start)
    expires_iso, disp_end = parse_iso_or_dot_date(raw_end)
    return issued_iso, expires_iso, disp_start, disp_end, cert_num


def compute_live_status(raw_doc: dict, expires_iso: str, today_iso: str = None) -> tuple:
    """
    Сертификат статусын нақты бүгінгі күнмен салыстырып анықтайды.
    Қайтарады: (canonical_status, is_active_live)
      canonical_status ∈ {'active', 'expired', 'revoked'}
    """
    if raw_doc.get("is_stopped") is True:
        return "revoked", False
    raw_st = str(raw_doc.get("certificate_status") or "active").strip().lower()
    if raw_st in ("revoked", "stopped", "cancelled"):
        return "revoked", False
    if raw_st == "expired":
        return "expired", False
    if expires_iso:
        if not today_iso:
            today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if expires_iso < today_iso:
            return "expired", False
    return ("active", True) if raw_st == "active" else (raw_st or "unknown", False)


def make_brand_group_id(title: str, legal_name: str = "") -> str:
    """
    Көп филиалды брендтерді («Shaurma Food» / «SF | Shaurma Food», «Coffee Original»)
    бір канондық бренд тобына біріктіреді (әр филиалдың өз сертификаты сақталады!).
    """
    base = html.unescape(str(title or legal_name or "")).lower()
    base = re.sub(r'[«»"„“”\'`]+', " ", base)
    # "sf | shaurma food" → "shaurma food"
    if "|" in base:
        parts = [p.strip() for p in base.split("|") if p.strip()]
        if parts:
            base = max(parts, key=len)
    # Қала/филиал қосымшаларын алып тастаймыз (мыс: "hani қарағанды")
    base = re.sub(
        r"\b(алматы|астана|шымкент|қарағанды|караганда|ақтөбе|актобе|атырау|ақтау|актау|"
        r"павлодар|семей|өскемен|усть-каменогорск|тараз|қостанай|костанай|қызылорда|"
        r"орал|уральск|петропавл|түркістан|туркестан|көкшетау|талдықорған|филиал|№\d+)\b",
        " ",
        base,
    )
    base = re.sub(r"[^a-zа-яәіңғүұқөһ0-9]+", "-", base).strip("-")
    return base[:64] or "unknown"


def _extract_region_info(raw_doc: dict):
    reg = raw_doc.get("region")
    if isinstance(reg, dict) and reg.get("name"):
        name = str(reg.get("name", "")).strip()
        slug = str(reg.get("slug") or "").strip()
        base_slug = str(reg.get("base_slug") or slug).strip()
        return name, base_slug, slug
    regs = raw_doc.get("regions")
    if isinstance(regs, list) and regs:
        first = regs[0]
        if isinstance(first, dict) and first.get("name"):
            name = str(first.get("name", "")).strip()
            slug = str(first.get("slug") or "").strip()
            base_slug = str(first.get("base_slug") or slug).strip()
            return name, base_slug, slug
        if isinstance(first, str):
            return first.strip(), "", ""
    if raw_doc.get("region_name"):
        return str(raw_doc.get("region_name")).strip(), str(raw_doc.get("region_slug") or "").strip(), ""
    return "", "", ""


def _sanitize_map_link(raw_url) -> str:
    """'#N/A', 'http://омир', бос орынды не бұзылған map_link сілтемелерін тазалайды."""
    s = str(raw_url or "").strip()
    if not s or not s.startswith(("http://", "https://")):
        return ""
    if any(ch in s for ch in (" ", "\n", "\r", "\t")):
        return ""
    host_m = re.match(r"^https?://([^/]+)", s, flags=re.IGNORECASE)
    if not host_m or "." not in host_m.group(1):
        return ""
    return s


def _is_valid_kz_coord(lat, lon) -> bool:
    """Координаттың Қазақстан аумағында екенін тексереді (қате геокодтаудан қорғаныс)."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return 40.5 <= la <= 55.5 and 46.4 <= lo <= 87.4


def _build_geocode_query(address: str, region_name: str = "") -> str:
    """Мекенжайдан геокодтауға ең дәл бірінші көше/қала жолын дайындайды."""
    addr = str(address or "").strip()
    # Көп филиалды мекенжай болса — бірінші бөлігін аламыз
    first_part = re.split(r"(?:\n|\s*·\s*|\s*\*\s*)", addr)[0].strip(" ,.;:")
    reg = str(region_name or "").strip()
    parts = []
    if reg and reg.lower() not in first_part.lower():
        parts.append(reg)
    if first_part:
        parts.append(first_part[:140])
    if not parts:
        return ""
    q = ", ".join(parts)
    if "қазақстан" not in q.lower() and "казахстан" not in q.lower() and "kazakhstan" not in q.lower():
        q += ", Kazakhstan"
    return q


def _house_numbers(text) -> set:
    """Мәтіндегі үй нөмірлері: «53/8», «2Б» (латынша B мен кирилше В бірдей саналады)."""
    latin = str.maketrans("abcekmhopxy", "авсекмнорху")
    return {n.lower().translate(latin) for n in re.findall(r"\d+[A-Za-zА-Яа-я]?(?:/\d+[A-Za-zА-Яа-я]?)?", str(text or ""))}


def _is_exact_google_result(result: dict, query: str) -> bool:
    """Google үйді таппаса, қатенің орнына қаланың не көшенің ортасын қайтарады. Ондай жауап — мекеменің орны емес.

    2026-12-26: осы тексеріс болмағандықтан 370-тен астам мекеме мен филиал қала орталығына «қонып» қалған.
    """
    number = next((c.get("long_name") for c in result.get("address_components") or [] if "street_number" in (c.get("types") or [])), "")
    if number:  # сұралған үй емес, көршісі табылса да қабылданбайды
        return bool(_house_numbers(number) & _house_numbers(query))
    known = set(result.get("types") or []) & {"establishment", "point_of_interest", "premise", "subpremise"}
    exact = (result.get("geometry") or {}).get("location_type") == "ROOFTOP"
    return not result.get("partial_match") and (bool(known) or exact)


def geocode_company_address(address: str, region_name: str = "", api_key: str = None):
    """
    GPS координаты жоқ мекеме мекенжайын геокодтайды:
    1) Google Geocoding API (егер GEOCODING_API_KEY бар болса)
    2) OpenStreetMap Nominatim (тегін резерв, countrycodes=kz)
    Тек Қазақстан аумағындағы дәл координаттарды ғана қабылдайды.
    Қайтарады: (lat, lon, provider) немесе (None, None, "").
    """
    query = _build_geocode_query(address, region_name)
    if not query or len(query) < 8:
        return None, None, ""

    key = (api_key if api_key is not None else os.environ.get("GEOCODING_API_KEY", "")).strip()
    try:
        import requests
    except Exception:
        return None, None, ""

    # 1. Google Maps Geocoding API
    if key:
        try:
            r = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": query, "region": "kz", "language": "ru", "key": key},
                timeout=6,
            )
            data = r.json() if r.status_code == 200 else {}
            results = data.get("results") or []
            if results and _is_exact_google_result(results[0], query):
                loc = (results[0].get("geometry") or {}).get("location") or {}
                lat, lon = loc.get("lat"), loc.get("lng")
                if _is_valid_kz_coord(lat, lon):
                    return round(float(lat), 6), round(float(lon), 6), "google_geocoding"
        except Exception as e:
            print(f"[data_enrichment] Google geocoding қатесі: {e}")

    # 2. Free OpenStreetMap Nominatim fallback (Kazakhstan only)
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1, "countrycodes": "kz", "addressdetails": 1},
            headers={"User-Agent": "HalalDamuBot/1.0 (halaldamu.kz)"},
            timeout=6,
        )
        rows = r.json() if r.status_code == 200 else []
        # Үй нөмірі сұралғанмен бірдей болса ғана: әйтпесе бұл да қаланың не көшенің ортасы.
        if isinstance(rows, list) and rows and _house_numbers((rows[0].get("address") or {}).get("house_number")) & _house_numbers(query):
            lat, lon = rows[0].get("lat"), rows[0].get("lon")
            if _is_valid_kz_coord(lat, lon):
                return round(float(lat), 6), round(float(lon), 6), "nominatim"
    except Exception as e:
        print(f"[data_enrichment] Nominatim geocoding қатесі: {e}")

    return None, None, ""


def _get_city_patterns_safe() -> list:
    try:
        from search_logic import _CITY_PATTERNS
        return list(_CITY_PATTERNS)
    except Exception:
        return [
            ("Алматы", ["алмат", "almat"]),
            ("Астана", ["астан", "astan", "нур-султан", "нұр-сұлтан"]),
            ("Шымкент", ["шымкент", "шимкент", "shymkent"]),
            ("Қарағанды", ["қарағанд", "караганд", "karagand"]),
            ("Ақтөбе", ["ақтөб", "актоб", "aktob"]),
            ("Атырау", ["атырау", "atyrau"]),
            ("Ақтау", ["ақтау", "актау", "aktau"]),
            ("Павлодар", ["павлодар", "pavlodar"]),
            ("Семей", ["семей", "semey"]),
            ("Өскемен", ["өскемен", "усть-каменогорск", "oskemen"]),
            ("Тараз", ["тараз", "taraz"]),
            ("Қостанай", ["қостанай", "костанай", "kostanay"]),
            ("Қызылорда", ["қызылорд", "кызылорд", "kyzylord"]),
            ("Орал", ["орал", "уральск", "oral"]),
            ("Петропавл", ["петропавл", "petropavl"]),
            ("Түркістан", ["түркістан", "туркестан", "turkestan"]),
            ("Көкшетау", ["көкшетау", "кокшетау", "kokshetau"]),
            ("Талдықорған", ["талдықорған", "талдыкорган", "taldykorgan"]),
        ]


_CITY_2GIS_SLUGS = {
    "Алматы": "almaty",
    "Астана": "astana",
    "Шымкент": "shymkent",
    "Қарағанды": "karaganda",
    "Ақтөбе": "aktobe",
    "Атырау": "atyrau",
    "Ақтау": "aktau",
    "Павлодар": "pavlodar",
    "Семей": "semey",
    "Өскемен": "ust-kamenogorsk",
    "Тараз": "taraz",
    "Қостанай": "kostanay",
    "Қызылорда": "kyzylorda",
    "Орал": "uralsk",
    "Петропавл": "petropavlovsk",
    "Түркістан": "turkestan",
    "Көкшетау": "kokshetau",
    "Талдықорған": "taldykorgan",
    "Қонаев": "konaev",
    "Теміртау": "temirtau",
    "Екібастұз": "ekibastuz",
    "Жезқазған": "zhezkazgan",
    "Жаңаөзен": "zhanaozen",
}

_STREET_HINT_RE = re.compile(
    r"(?:\d|\b(?:көше|даңғыл|ш/а|мкр|ул\.|пр\.|пр-т|улица|проспект|тракт|шоссе|д\.|зд\.|дом|үй|стр\.)\b)",
    re.IGNORECASE,
)


def build_2gis_link(city: str = "", address: str = "", title: str = "", lat=None, lon=None) -> str:
    """
    2GIS ресми сілтемесін жасайды (map_link жоқ мекемелер мен әр жеке филиал үшін!).
    Егер (lat, lon) белгілі болса — дәл 16x масштабтағы нүктені (`?m=lon%2Clat%2F16`) қосады.
    """
    from urllib.parse import quote

    slug = _CITY_2GIS_SLUGS.get((city or "").strip(), "")
    if not slug:
        # city атауын _CITY_PATTERNS арқылы анықтап көреміз
        blob = f"{city or ''} {address or ''}".lower()
        for cname, stems in _get_city_patterns_safe():
            if any(st in blob for st in stems):
                slug = _CITY_2GIS_SLUGS.get(cname, "")
                break

    addr_clean = re.split(r"(?:\n|\s*·\s*|\s*\*\s*)", str(address or "").strip())[0].strip(" ,.;:")
    title_clean = re.sub(r'[«»"„“”]+', "", str(title or "").strip())
    q_parts = []
    if addr_clean and len(addr_clean) >= 4:
        q_parts.append(addr_clean[:120])
    elif title_clean:
        q_parts.append(title_clean[:80])
        if city:
            q_parts.append(city)
    if not q_parts:
        return ""

    q_encoded = quote(" ".join(q_parts), safe="")
    base = f"https://2gis.kz/{slug}/search/{q_encoded}" if slug else f"https://2gis.kz/search/{q_encoded}"
    if lat is not None and lon is not None and _is_valid_kz_coord(lat, lon):
        base += f"?m={float(lon):.6f}%2C{float(lat):.6f}%2F16"
    return base


def _merge_label_and_street_pairs(raw_branches: list) -> list:
    """
    Bahandi сияқты ['Апорт', 'Ташкентский тракт, 17к'] жұптарын
    бір таза 'Апорт — Ташкентский тракт, 17к' филиалына біріктіреді.
    """
    merged = []
    i = 0
    n = len(raw_branches)
    while i < n:
        cur = raw_branches[i].strip(" ·;•")
        if not cur:
            i += 1
            continue
        if (
            i + 1 < n
            and len(cur) <= 36
            and not _STREET_HINT_RE.search(cur)
            and _STREET_HINT_RE.search(raw_branches[i + 1])
        ):
            nxt = raw_branches[i + 1].strip(" ·;•")
            merged.append(f"{cur} — {nxt}"[:200])
            i += 2
        else:
            merged.append(cur[:200])
            i += 1
    return merged


def parse_clean_address_and_branches(raw_address: str, region_name: str = "", title: str = "") -> dict:
    """
    Шикі мекенжайдағы '*' жұлдызшаларын, '\\xa0' таңбаларын тазалайды,
    бір жазбаға тығылған көп қала мен көп филиалды (Bahandi, Okadzaki, Hani, Magnum т.б.)
    `cities`, `branches_by_city` және құрылымды `branches[]` объектілеріне бөліп шығарады.
    """
    raw = html.unescape(str(raw_address or "")).replace("\xa0", " ")
    raw = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    raw = re.sub(r"</p>", "\n", raw, flags=re.IGNORECASE)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = re.sub(r"[ \t]+", " ", raw).strip()

    # '*' жұлдызшаларын ұқыпты бөлгішке айналдырамыз
    address_clean = re.sub(r"\s*\*\s*", " · ", raw)
    address_clean = re.sub(r"(?:\s*·\s*){2,}", " · ", address_clean)
    address_clean = re.sub(r"\n{2,}", "\n", address_clean).strip(" ·\n")

    patterns = _get_city_patterns_safe()
    cities = []
    reg_low = str(region_name or "").lower()
    raw_low = raw.lower()
    for cname, stems in patterns:
        if any(st in reg_low for st in stems) or any(st in raw_low for st in stems):
            if cname not in cities:
                cities.append(cname)

    branches_by_city = {}
    if len(cities) >= 2 or "*" in raw or "\n" in raw:
        chunks = [p.strip(" ·;•") for p in re.split(r"(?:\n+|\s*\*\s*)", raw) if p.strip(" ·;•")]
        current_city = None
        if len(cities) == 1:
            current_city = cities[0]
        elif reg_low:
            for cname, stems in patterns:
                if any(st in reg_low for st in stems):
                    current_city = cname
                    break

        header_prefix = r"^(?:филиалы?\s+(?:по\s+)?(?:городу\s+|г\.\s*)?|г\.|қ\.)?\s*"
        for ch in chunks:
            ch_low = ch.lower()
            matched_city = None
            for cname, stems in patterns:
                if re.match(header_prefix + r"(?:" + "|".join(re.escape(s) for s in stems) + r")", ch_low):
                    # Тек қала тақырыбы болса (мыс: "Қарағанды қаласы:", "Филиалы по городу Астана:", "г. Алматы:")
                    if ":" in ch or len(ch) <= 32:
                        matched_city = cname
                        break
            if matched_city:
                current_city = matched_city
                after_colon = ch.split(":", 1)[1].strip() if ":" in ch else ""
                if after_colon and len(after_colon) >= 4:
                    branches_by_city.setdefault(current_city, []).append(after_colon[:180])
                continue
            if current_city and len(ch) >= 4:
                clean_branch = re.sub(r"^\d+[.)]\s*", "", ch).strip()
                if clean_branch and not clean_branch.endswith(":"):
                    dest = branches_by_city.setdefault(current_city, [])
                    if clean_branch not in dest and len(dest) < 80:
                        dest.append(clean_branch[:180])

    # Bahandi сияқты 'Филиал аты · Көшесі' жұптарын таза біріктіреміз
    cleaned_map = {}
    for cty, raw_list in branches_by_city.items():
        paired = _merge_label_and_street_pairs(raw_list)
        deduped = list(dict.fromkeys(paired))[:50]
        if deduped:
            cleaned_map[cty] = deduped

    # Құрылымды branches[] объектілері (тек 2+ филиал болғанда!)
    branches = []
    total_br = sum(len(v) for v in cleaned_map.values())
    if total_br >= 2:
        for cty, br_list in cleaned_map.items():
            for br_addr in br_list:
                branches.append({
                    "city": cty,
                    "address": br_addr,
                    "lat": None,
                    "lon": None,
                    "map_link": build_2gis_link(city=cty, address=br_addr, title=title),
                    "map_link_source": "generated_2gis",
                })

    return {
        "address_clean": address_clean,
        "cities": cities,
        "branches_by_city": cleaned_map,
        "branches": branches,
    }


def _extract_category_names(raw_doc: dict) -> list:
    names = []
    cats = raw_doc.get("categories")
    if isinstance(cats, list):
        for c in cats:
            if isinstance(c, dict) and c.get("name"):
                names.append(str(c["name"]).strip())
            elif isinstance(c, str) and c.strip():
                names.append(c.strip())
    elif isinstance(raw_doc.get("category"), str) and raw_doc["category"].strip():
        names.append(raw_doc["category"].strip())
    return list(dict.fromkeys(names))


def _extract_coords_safe(raw_doc: dict, clean_map_link: str = ""):
    lat = raw_doc.get("lat")
    lon = raw_doc.get("lon")
    try:
        if lat is not None and lon is not None and str(lat).strip() != "" and str(lon).strip() != "":
            return float(lat), float(lon)
    except (TypeError, ValueError):
        pass
    map_link = clean_map_link or _sanitize_map_link(raw_doc.get("map_link"))
    if map_link:
        try:
            from search_logic import extract_coords
            coords = extract_coords(map_link)
            if coords and len(coords) == 2:
                return float(coords[0]), float(coords[1])
        except Exception:
            pass
    return None, None


def _extract_image_url(raw_doc: dict) -> str:
    for key in ("featured_image", "logo_image"):
        val = raw_doc.get(key)
        if isinstance(val, dict):
            u = val.get("medium") or val.get("full") or val.get("thumbnail") or ""
            if u:
                return str(u).strip()
        elif isinstance(val, str) and val.startswith(("http://", "https://")):
            return val.strip()
    return ""


def normalize_company_silver(raw_doc: dict, doc_id: str = None, today_iso: str = None) -> dict:
    """
    Bronze (шикі ҚМДБ API) → Silver (тазартылған, нормаланған канондық мекеме).
    """
    cid = str(doc_id or raw_doc.get("id") or "").strip()
    legal_name = html.unescape(str(raw_doc.get("legal_name") or "")).strip()
    title = _clean_title_value(raw_doc.get("title"), legal_name)
    issued_iso, expires_iso, disp_start, disp_end, cert_num = extract_certificate_dates(raw_doc)
    status, is_active_live = compute_live_status(raw_doc, expires_iso, today_iso=today_iso)
    region_name, region_base_slug, region_raw_slug = _extract_region_info(raw_doc)
    cat_names = _extract_category_names(raw_doc)
    cat_type = str(raw_doc.get("category_type") or "other").strip().lower()
    if cat_type not in CATEGORY_TYPE_LABELS_KZ:
        cat_type = "other"
    phone = str(raw_doc.get("phone") or "").strip()
    raw_addr = raw_doc.get("address") or raw_doc.get("legal_address") or ""
    parsed_addr = parse_clean_address_and_branches(raw_addr, region_name=region_name, title=title)
    address = parsed_addr["address_clean"]
    map_link = _sanitize_map_link(raw_doc.get("map_link"))
    map_link_source = "qmdb" if map_link else ""
    lat, lon = _extract_coords_safe(raw_doc, clean_map_link=map_link)
    if not map_link and (address or region_name):
        primary_city = parsed_addr["cities"][0] if parsed_addr["cities"] else region_name
        gen_link = build_2gis_link(city=primary_city, address=address, title=title, lat=lat, lon=lon)
        if gen_link:
            map_link = gen_link
            map_link_source = "generated_2gis"
    image_url = _extract_image_url(raw_doc)
    desc_clean = _strip_html(raw_doc.get("desc") or "")

    source_lang = "kz" if region_raw_slug.endswith("-kz") else ("ru" if region_raw_slug.endswith("-ru") else "")

    return {
        "id": cid,
        "source_ids": [cid] if cid else [],
        "source_lang": source_lang,
        "type": "company",
        "title": title,
        "title_kz": title if source_lang != "ru" else "",
        "title_ru": title if source_lang == "ru" else "",
        "legal_name": legal_name,
        "brand_group_id": make_brand_group_id(title, legal_name),
        "phone": phone,
        "region_name": region_name,
        "region_kz": region_name if source_lang != "ru" else "",
        "region_ru": region_name if source_lang == "ru" else "",
        "region_slug": region_base_slug,
        "cities": parsed_addr["cities"],
        "branches_by_city": parsed_addr["branches_by_city"],
        "branches": parsed_addr["branches"],
        "category_type": cat_type,
        "category_names": cat_names,
        "address": address,
        "map_link": map_link,
        "map_link_source": map_link_source,
        "lat": lat,
        "lon": lon,
        "certificate_issued_iso": issued_iso,
        "certificate_expires_iso": expires_iso,
        "certificate_date_start": disp_start,
        "certificate_date_end": disp_end,
        "certificate_number": cert_num,
        "status": status,
        "is_active_live": is_active_live,
        "image_url": image_url,
        "desc_clean": desc_clean,
        "is_archived": bool(raw_doc.get("is_archived", False)),
    }


_HOMOGLYPH_TRANS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c",
    "у": "y", "х": "x", "к": "k", "м": "m", "т": "t",
    "н": "h", "в": "b",
})


def _dedup_norm_text(s: str) -> str:
    s = html.unescape(str(s or "")).lower().translate(_HOMOGLYPH_TRANS)
    s = re.sub(r'[«»"„“”\'`.,;:!?]+', " ", s)
    return re.sub(r"\s+", " ", s).strip()


def deduplicate_qmdb_companies(raw_companies: list, today_iso: str = None) -> tuple:
    """
    ҚМДБ WordPress API-індегі KZ/RU тілдік дубликаттарды (~45.8%!) бір таза канондық
    жазбаға біріктіреді. Әр филиалдың жеке сертификаты 100% сақталады!
    Қайтарады: (deduped_silver_list, duplicates_merged_count)
    """
    groups = {}
    order = []
    for raw in raw_companies:
        if not isinstance(raw, dict):
            continue
        silver = normalize_company_silver(raw, doc_id=str(raw.get("id") or ""), today_iso=today_iso)
        key = (
            _dedup_norm_text(silver["title"]),
            _dedup_norm_text(silver["legal_name"]),
            silver["region_slug"].lower(),
            silver["certificate_expires_iso"],
            _dedup_norm_text(silver["address"])[:80],
        )
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(silver)

    merged_list = []
    merged_count = 0
    for key in order:
        items = groups[key]
        if len(items) == 1:
            merged_list.append(items[0])
            continue

        merged_count += len(items) - 1
        kz_items = [x for x in items if x.get("source_lang") == "kz"]
        ru_items = [x for x in items if x.get("source_lang") == "ru"]
        primary = dict(kz_items[0] if kz_items else items[0])

        all_ids = []
        all_cats = []
        all_cities = []
        merged_branches_map = {}
        merged_branches_list = []
        seen_br_keys = set()
        for it in items:
            for sid in it.get("source_ids") or []:
                if sid and sid not in all_ids:
                    all_ids.append(sid)
            for cn in it.get("category_names") or []:
                if cn and cn not in all_cats:
                    all_cats.append(cn)
            for cty in it.get("cities") or []:
                if cty and cty not in all_cities:
                    all_cities.append(cty)
            for cty, brs in (it.get("branches_by_city") or {}).items():
                dest = merged_branches_map.setdefault(cty, [])
                for b in brs:
                    if b not in dest and len(dest) < 50:
                        dest.append(b)
            for br in it.get("branches") or []:
                bk = (br.get("city"), br.get("address"))
                if bk not in seen_br_keys:
                    seen_br_keys.add(bk)
                    merged_branches_list.append(dict(br))
            # Ресми ҚМДБ map_link генерацияланған сілтемеден басым тұрады
            if it.get("map_link") and (not primary.get("map_link") or (primary.get("map_link_source") != "qmdb" and it.get("map_link_source") == "qmdb")):
                primary["map_link"] = it["map_link"]
                primary["map_link_source"] = it.get("map_link_source", "")
            if primary.get("lat") is None and it.get("lat") is not None:
                primary["lat"] = it["lat"]
                primary["lon"] = it["lon"]
            if not primary.get("image_url") and it.get("image_url"):
                primary["image_url"] = it["image_url"]
            if len(it.get("desc_clean") or "") > len(primary.get("desc_clean") or ""):
                primary["desc_clean"] = it["desc_clean"]
            if not primary.get("phone") and it.get("phone"):
                primary["phone"] = it["phone"]

        if kz_items:
            primary["title_kz"] = kz_items[0].get("title") or primary["title"]
            primary["region_kz"] = kz_items[0].get("region_name") or primary["region_name"]
        if ru_items:
            primary["title_ru"] = ru_items[0].get("title") or primary.get("title_ru", "")
            primary["region_ru"] = ru_items[0].get("region_name") or primary.get("region_ru", "")

        primary["source_ids"] = all_ids
        primary["category_names"] = all_cats
        primary["cities"] = all_cities
        primary["branches_by_city"] = merged_branches_map
        primary["branches"] = merged_branches_list
        merged_list.append(primary)

    return merged_list, merged_count


def normalize_ingredient_silver(raw_doc: dict, doc_id: str = None) -> dict:
    """
    Bronze (шикі Е-қоспалар API) → Silver (кириллица/HTML тазартылған қоспа).
    """
    iid = str(doc_id or raw_doc.get("id") or "").strip()
    raw_title = str(raw_doc.get("title") or raw_doc.get("slug") or "").strip()
    # Кириллица 'Е'/'е' → латын 'E'
    code = re.sub(r"^[ЕеEe]\s*-?\s*", "E", raw_title).upper()
    name = _strip_html(raw_doc.get("name") or "")
    category = _strip_html(raw_doc.get("category") or "")
    desc_clean = _strip_html(raw_doc.get("desc") or "")

    raw_st = raw_doc.get("status")
    st_name = ""
    if isinstance(raw_st, dict):
        st_name = str(raw_st.get("name") or raw_st.get("title") or "").strip()
    elif isinstance(raw_st, str):
        st_name = raw_st.strip()

    st_lower = st_name.lower()
    if "халяль" in st_lower or "рұқсат" in st_lower or "разреш" in st_lower:
        status_code = "halal"
        status_kz = "Рұқсат етілген (Халал)"
    elif "харам" in st_lower or "запрещ" in st_lower or "тыйым" in st_lower:
        status_code = "haram"
        status_kz = "Харам (Тыйым салынған)"
    else:
        status_code = "suspicious"
        status_kz = "Күмәнді"

    return {
        "id": iid,
        "type": "ingredient",
        "code": code,
        "title": code or raw_title,
        "name": name,
        "category": category,
        "status_code": status_code,
        "status_kz": status_kz,
        "desc_clean": desc_clean,
    }


def _collect_synonyms(cat_names: list, cat_type: str) -> str:
    joined = " ".join(cat_names).lower() + " " + cat_type.lower()
    found = []
    for key, syn in CATEGORY_SYNONYMS.items():
        if key in joined:
            found.append(syn)
    if cat_type == "restaurant" and not found:
        found.append(CATEGORY_SYNONYMS["тамақтан"])
    return ", ".join(dict.fromkeys(found))


def build_canonical_company_card(silver_doc: dict, overrides: dict = None) -> str:
    """
    Gold Layer: gemini-embedding-2 үшін шуы жоқ (бос өрістерсіз!) таза семантикалық төлқұжат.
    `overrides` ішіндегі біздің өз біліміміз (жұмыс уақыты, жеткізу, синонимдер, ескертпелер)
    ҚМДБ API жаңарғанда өшпей, осы жерде автоматты қосылады!
    """
    ov = overrides if isinstance(overrides, dict) else {}
    lines = []

    title = ov.get("display_title") or silver_doc.get("title") or ""
    legal = silver_doc.get("legal_name") or ""
    if legal and legal.lower() != title.lower():
        lines.append(f"Мекеме: {title} ({legal})")
    else:
        lines.append(f"Мекеме: {title}")

    cat_type_lbl = CATEGORY_TYPE_LABELS_KZ.get(silver_doc.get("category_type", "other"), "Мекеме")
    cats = silver_doc.get("category_names") or []
    if cats:
        lines.append(f"Түрі: {cat_type_lbl} | Санаты: {', '.join(cats)}")
    else:
        lines.append(f"Түрі: {cat_type_lbl}")

    region = silver_doc.get("region_name") or ""
    address = silver_doc.get("address") or ""
    if region and address:
        lines.append(f"Аймақ: {region} | Мекенжайы: {address[:350]}")
    elif region:
        lines.append(f"Аймақ: {region}")
    elif address:
        lines.append(f"Мекенжайы: {address[:350]}")

    status_map = {"active": "Белсенді Халал", "expired": "Мерзімі аяқталған", "revoked": "Қайтарып алынған"}
    st_lbl = status_map.get(silver_doc.get("status", ""), silver_doc.get("status", ""))
    exp = silver_doc.get("certificate_date_end") or silver_doc.get("certificate_expires_iso") or ""
    if exp:
        lines.append(f"ҚМДБ Халал сертификаты: {st_lbl} ({exp} дейін)")
    else:
        lines.append(f"ҚМДБ Халал сертификаты: {st_lbl}")

    if silver_doc.get("phone"):
        lines.append(f"Телефон: {silver_doc['phone']}")

    syns = _collect_synonyms(cats, silver_doc.get("category_type", "other"))
    extra_aliases = ov.get("aliases") or ov.get("keywords") or ""
    if isinstance(extra_aliases, list):
        extra_aliases = ", ".join(str(x) for x in extra_aliases if x)
    all_syns = ", ".join(x for x in (syns, str(extra_aliases).strip()) if x)
    if all_syns:
        lines.append(f"Іздеу кілт сөздері: {all_syns}")

    desc = silver_doc.get("desc_clean") or ""
    if desc:
        lines.append(f"Өнімдер мен сипаттама: {desc[:600]}")

    # Біздің өз қосымша біліміміз (company_overrides)
    custom_notes = ov.get("notes") or ov.get("description") or ""
    if custom_notes:
        lines.append(f"Қосымша ақпарат: {str(custom_notes).strip()[:500]}")
    if ov.get("working_hours"):
        lines.append(f"Жұмыс уақыты: {ov['working_hours']}")
    if ov.get("delivery"):
        lines.append(f"Жеткізу: {ov['delivery']}")

    return "\n".join(lines).strip()


def build_company_product_chunks(silver_doc: dict, chunk_chars: int = 500) -> list:
    """
    Егер мекеменің `desc_clean` өрісі 500+ таңба болса (мыс: «ЭМИЛЬ» 40 өнім тізімі),
    оны контекстті жоғалтпай жеке өнім-чанктарға бөледі.
    """
    desc = (silver_doc.get("desc_clean") or "").strip()
    if len(desc) <= chunk_chars:
        return []
    header = f"Мекеме: {silver_doc.get('title')} ({', '.join(silver_doc.get('category_names') or [])}, {silver_doc.get('region_name') or ''})"
    chunks = []
    start = 0
    idx = 1
    step = max(200, chunk_chars - 80)
    while start < len(desc):
        piece = desc[start : start + chunk_chars].strip()
        if piece:
            chunks.append(f"{header}\nӨнімдер бөлігі #{idx}: {piece}")
            idx += 1
        start += step
    return chunks


def build_canonical_ingredient_card(silver_ing: dict, overrides: dict = None) -> str:
    ov = overrides if isinstance(overrides, dict) else {}
    lines = [
        f"Тағамдық қоспа: {silver_ing.get('code')} — {silver_ing.get('name')}",
        f"ҚМДБ Халал мәртебесі: {silver_ing.get('status_kz')}",
    ]
    if silver_ing.get("category"):
        lines.append(f"Санаты: {silver_ing['category']}")
    if silver_ing.get("desc_clean"):
        lines.append(f"Түсіндірме: {silver_ing['desc_clean']}")
    if ov.get("notes"):
        lines.append(f"Қосымша ақпарат: {ov['notes']}")
    return "\n".join(lines).strip()


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


# ════════════════════════════════════════════════════════════════
# GEMINI-EMBEDDING-2 (768-dim MRL + L2 Normalization)
# ════════════════════════════════════════════════════════════════

def _get_genai_embed_client():
    global _GENAI_EMBED_CLIENT, _GENAI_EMBED_KEY
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if _GENAI_EMBED_CLIENT is not None and _GENAI_EMBED_KEY == api_key:
        return _GENAI_EMBED_CLIENT
    try:
        from google import genai
        _GENAI_EMBED_CLIENT = genai.Client(api_key=api_key)
        _GENAI_EMBED_KEY = api_key
        return _GENAI_EMBED_CLIENT
    except Exception as e:
        print(f"[data_enrichment] google-genai client init failed: {e}")
        return None


def _l2_normalize(vec: list) -> list:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return list(vec)
    return [x / norm for x in vec]


def embed_texts_gemini2(texts: list, task_type: str = "RETRIEVAL_DOCUMENT",
                        output_dimensionality: int = EMBEDDING_DIMS) -> list:
    """
    gemini-embedding-2 арқылы мәтіндер тізімін 768-dim (MRL, L2-normalised) векторларға айналдырады.
    Қате немесе API кілт жоқ болса None қайтарады (бот құламайды!).
    """
    if not texts:
        return []
    client = _get_genai_embed_client()
    if client is None:
        return None

    try:
        from google.genai import types as gtypes
        config = gtypes.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=output_dimensionality,
        )
        wrap_content = lambda t: gtypes.Content(parts=[gtypes.Part.from_text(text=str(t))])
    except Exception:
        config = {"task_type": task_type, "output_dimensionality": output_dimensionality}
        wrap_content = lambda t: {"parts": [{"text": str(t)}]}

    all_vecs = []
    for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = texts[i : i + EMBEDDING_BATCH_SIZE]
        batch_contents = [wrap_content(t) for t in batch]
        last_err = None
        for attempt in range(3):
            try:
                resp = client.models.embed_content(
                    model=EMBEDDING_MODEL,
                    contents=batch_contents,
                    config=config,
                )
                for emb in resp.embeddings:
                    all_vecs.append(_l2_normalize(list(emb.values)))
                last_err = None
                break
            except Exception as e:
                last_err = e
                msg = str(e).lower()
                if any(k in msg for k in ("429", "resource_exhausted", "503", "unavailable")):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
        if last_err is not None:
            print(f"[data_enrichment] embed_texts_gemini2 қате: {last_err}")
            return None
    return all_vecs


def embed_query_gemini2(query: str, output_dimensionality: int = EMBEDDING_DIMS):
    vecs = embed_texts_gemini2([query], task_type="RETRIEVAL_QUERY", output_dimensionality=output_dimensionality)
    return vecs[0] if vecs else None


def cosine_similarity(vec_a: list, vec_b: list) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    return sum(a * b for a, b in zip(vec_a, vec_b))


# ════════════════════════════════════════════════════════════════
# HYBRID SEARCH + RRF (Metadata Pre-Filter + Keyword + Vector)
# ════════════════════════════════════════════════════════════════

def hybrid_search_enriched(query: str, enriched_docs: list,
                           city: str = None, category_type: str = None,
                           active_only: bool = False, top_k: int = 10,
                           query_vector: list = None) -> list:
    """
    Алыптар қолданатын Hybrid Search + Reciprocal Rank Fusion (RRF):
    1) Metadata Pre-Filter (is_archived, active_only, city/region, category_type)
    2) Exact/Keyword ранжирлеу + Vector Cosine Similarity (gemini-embedding-2)
    3) RRF біріктіру + белсенді сертификатқа басымдық
    """
    q_low = (query or "").strip().lower()
    q_tokens = [tok for tok in re.split(r"[^a-zа-яәіңғүұқөһ0-9]+", q_low) if len(tok) >= 2]
    city_low = (city or "").strip().lower()
    cat_type_low = (category_type or "").strip().lower()

    # 1. Metadata Pre-Filter
    filtered = []
    for doc in enriched_docs:
        if doc.get("is_archived"):
            continue
        if active_only and not doc.get("is_active_live"):
            continue
        if cat_type_low and doc.get("category_type") != cat_type_low:
            continue
        if city_low:
            reg = (doc.get("region_name") or "").lower()
            addr = (doc.get("address") or "").lower()
            if city_low not in reg and city_low not in addr:
                continue
        filtered.append(doc)

    if not filtered:
        return []

    # 2. Keyword scoring
    kw_scored = []
    for idx, doc in enumerate(filtered):
        title_low = (doc.get("title") or "").lower()
        legal_low = (doc.get("legal_name") or "").lower()
        card_low = (doc.get("canonical_card") or "").lower()
        score = 0.0
        if q_low:
            if q_low == title_low or q_low == legal_low:
                score += 10.0
            elif q_low in title_low or q_low in legal_low:
                score += 5.0
            for tok in q_tokens:
                if tok in title_low:
                    score += 2.0
                elif tok in card_low:
                    score += 0.8
        if score > 0:
            kw_scored.append((score, idx))
    kw_scored.sort(key=lambda x: x[0], reverse=True)
    kw_rank = {idx: rank + 1 for rank, (_, idx) in enumerate(kw_scored[:100])}

    # 3. Vector scoring (if query_vector available)
    vec_rank = {}
    if query_vector:
        vec_scored = []
        for idx, doc in enumerate(filtered):
            emb = doc.get("embedding")
            if emb:
                sim = cosine_similarity(query_vector, emb)
                if sim > 0.25:
                    vec_scored.append((sim, idx))
        vec_scored.sort(key=lambda x: x[0], reverse=True)
        vec_rank = {idx: rank + 1 for rank, (_, idx) in enumerate(vec_scored[:100])}

    # 4. Reciprocal Rank Fusion (k=60)
    candidate_idxs = set(kw_rank.keys()) | set(vec_rank.keys())
    if not candidate_idxs and not q_low:
        candidate_idxs = set(range(min(len(filtered), top_k * 2)))

    fused = []
    for idx in candidate_idxs:
        rrf = 0.0
        if idx in kw_rank:
            rrf += 1.0 / (60.0 + kw_rank[idx])
        if idx in vec_rank:
            rrf += 1.0 / (60.0 + vec_rank[idx])
        if filtered[idx].get("is_active_live"):
            rrf *= 1.15
        fused.append((rrf, filtered[idx]))

    fused.sort(key=lambda x: x[0], reverse=True)
    return [doc for _, doc in fused[:top_k]]


# ════════════════════════════════════════════════════════════════
# INCREMENTAL FIRESTORE SYNC (Bronze → Silver → Gold)
# ════════════════════════════════════════════════════════════════

def _wrap_firestore_vector(vec: list):
    try:
        from google.cloud.firestore_v1.vector import Vector
        return Vector(vec)
    except Exception:
        return vec


def run_enrichment_pipeline(
    db,
    embed: bool = True,
    max_embed_per_run: int = 500,
    raw_companies: list = None,
    raw_ingredients: list = None,
    classify_other: bool = True,
    max_classify_per_run: int = 120,
    classify_fn=None,
) -> dict:
    """
    Күнделікті инкременталды Silver + Gold + gemini-embedding-2 синхрондау:
    1) KZ/RU WordPress дубликаттарын біріктіреді (~45.8% тазалау!).
    2) Көп қалалы және '*' жұлдызшалы мекенжайларды `cities` / `branches_by_city` құрылымына бөледі.
    3) 2GIS `map_link`-тен `lat`/`lon` координаттарын автоматты шығарады, сынған сілтемелерді тазалайды.
    4) Өз білімімізді (`company_overrides`) өшірмей Gold қабатына қосады.
    5) ҚМДБ API-інде енді жоқ ескі («елес») жазбаларды `is_archived=True` деп мұрағаттайды.
    6) Тек `content_hash` өзгерген немесе векторы жоқ жазбаларды ғана эмбеддинг жасайды.
    7) `category_type == "other"` мекемелерін `gemini-decision-2` арқылы инкременталды түрде нақты санатқа жіктейді.
    """
    stats = {
        "raw_companies": 0,
        "companies_processed": 0,
        "duplicates_merged": 0,
        "archived_stale": 0,
        "with_coords": 0,
        "with_map_link": 0,
        "multi_branch_companies": 0,
        "total_branches": 0,
        "companies_embedded": 0,
        "ingredients_processed": 0,
        "ingredients_embedded": 0,
        "skipped_unchanged": 0,
        "categories_classified": 0,
    }
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # 1. Өз біліміміз (company_overrides) — бар болса оқимыз
    overrides_map = {}
    try:
        for ov_doc in db.collection("company_overrides").stream():
            overrides_map[ov_doc.id] = ov_doc.to_dict() or {}
    except Exception:
        pass

    # 2. Қолданыстағы enriched хэштер, бұрын геокодталған координаттар және бұрын санатталған category_type оқу
    existing_comp_hashes = {}
    existing_comp_coords = {}
    existing_branch_coords = {}
    existing_cat_types = {}
    try:
        for doc in db.collection("enriched_companies").select(
            ["content_hash", "has_embedding", "is_archived", "lat", "lon", "geocode_source", "branches",
             "category_type", "category_type_source"]
        ).stream():
            d = doc.to_dict() or {}
            existing_comp_hashes[doc.id] = (
                d.get("content_hash"),
                bool(d.get("has_embedding")),
                bool(d.get("is_archived", False)),
            )
            if d.get("lat") is not None and d.get("lon") is not None:
                existing_comp_coords[doc.id] = (d["lat"], d["lon"], d.get("geocode_source") or "saved")
            if d.get("category_type_source") == "decision-2" and d.get("category_type") in ("restaurant", "store", "manufacturer", "other"):
                existing_cat_types[doc.id] = d["category_type"]
            prev_brs = d.get("branches") or []
            if isinstance(prev_brs, list) and prev_brs:
                br_map = {}
                for pb in prev_brs:
                    if isinstance(pb, dict) and pb.get("lat") is not None and pb.get("lon") is not None:
                        br_map[(pb.get("city") or "", pb.get("address") or "")] = (
                            pb["lat"], pb["lon"], pb.get("map_link") or "", pb.get("geocode_source") or "saved"
                        )
                if br_map:
                    existing_branch_coords[doc.id] = br_map
    except Exception:
        pass

    # 3. Companies: Bronze → Deduplicated Silver → Gold
    if raw_companies is None:
        raw_comp_list = []
        for raw_doc in db.collection("companies").stream():
            d = raw_doc.to_dict() or {}
            if not d.get("id"):
                d["id"] = raw_doc.id
            raw_comp_list.append(d)
    else:
        raw_comp_list = [c for c in raw_companies if isinstance(c, dict)]

    stats["raw_companies"] = len(raw_comp_list)
    deduped_silver, dup_merged = deduplicate_qmdb_companies(raw_comp_list, today_iso=today_iso)
    stats["duplicates_merged"] = dup_merged

    to_write_companies = []
    need_embed_indices = []
    active_ids = set()
    all_cities_set = set()
    classified_this_run = 0
    auto_classify = False
    if classify_other and classify_fn is None:
        try:
            import decision_engine
            auto_classify = decision_engine.is_mobile_gate_enabled()
        except Exception:
            auto_classify = False

    for silver in deduped_silver:
        doc_id = silver.get("id")
        if not doc_id:
            continue
        active_ids.add(doc_id)
        for cty in silver.get("cities") or []:
            all_cities_set.add(cty)

        # `other` санатындағы мекемелерді инкременталды түрде нақты санатқа жіктейміз (бір рет классификация -> кэште сақталады)
        if silver.get("category_type") == "other":
            if doc_id in existing_cat_types:
                silver["category_type"] = existing_cat_types[doc_id]
                silver["category_type_source"] = "decision-2"
            elif classify_other and (classify_fn is not None or auto_classify) and classified_this_run < max_classify_per_run:
                try:
                    if classify_fn is not None:
                        cls = classify_fn(
                            title=silver.get("title", ""),
                            legal_name=silver.get("legal_name", ""),
                            categories=silver.get("category_names") or [],
                            desc=silver.get("desc_clean", ""),
                            address=silver.get("address", ""),
                        )
                    else:
                        import decision_engine
                        cls = decision_engine.classify_company_category_type(
                            title=silver.get("title", ""),
                            legal_name=silver.get("legal_name", ""),
                            categories=silver.get("category_names") or [],
                            desc=silver.get("desc_clean", ""),
                            address=silver.get("address", ""),
                        )
                    if isinstance(cls, dict) and cls.get("ok"):
                        classified_this_run += 1
                        new_ct = cls.get("category_type") or "other"
                        if new_ct in ("restaurant", "store", "manufacturer", "other"):
                            silver["category_type"] = new_ct
                            silver["category_type_source"] = "decision-2"
                            if new_ct != "other":
                                stats["categories_classified"] += 1
                        fc = cls.get("food_category") or "none"
                        if fc not in ("", "none") and not (silver.get("category_names") or []):
                            from search_logic import get_category_display_title
                            silver["category_names"] = [get_category_display_title(fc, lang="kz")]
                except Exception as e:
                    print(f"[data_enrichment] category classify error ({doc_id}): {type(e).__name__}: {e}")

        # Бұрын геокодталған координат бар болса — қайта геокодтамай сақтап қаламыз ($0 шығын!)
        if (silver.get("lat") is None or silver.get("lon") is None) and doc_id in existing_comp_coords:
            p_lat, p_lon, p_src = existing_comp_coords[doc_id]
            silver["lat"] = p_lat
            silver["lon"] = p_lon
            silver["geocode_source"] = p_src
            if silver.get("map_link_source") == "generated_2gis":
                p_city = (silver.get("cities") or [silver.get("region_name") or ""])[0]
                silver["map_link"] = build_2gis_link(
                    city=p_city, address=silver.get("address", ""), title=silver.get("title", ""), lat=p_lat, lon=p_lon
                )

        # Бұрын геокодталған филиал координаттарын сақтап қаламыз
        br_list = silver.get("branches") or []
        if br_list:
            stats["multi_branch_companies"] += 1
            stats["total_branches"] += len(br_list)
            saved_br_map = existing_branch_coords.get(doc_id) or {}
            for br in br_list:
                bk = (br.get("city") or "", br.get("address") or "")
                if br.get("lat") is None and bk in saved_br_map:
                    b_lat, b_lon, b_link, b_src = saved_br_map[bk]
                    br["lat"] = b_lat
                    br["lon"] = b_lon
                    br["geocode_source"] = b_src
                    br["map_link"] = b_link or build_2gis_link(
                        city=br.get("city", ""), address=br.get("address", ""), title=silver.get("title", ""), lat=b_lat, lon=b_lon
                    )

        if silver.get("lat") is not None and silver.get("lon") is not None:
            stats["with_coords"] += 1
        if silver.get("map_link"):
            stats["with_map_link"] += 1

        # company_overrides-ты канондық ID немесе source_ids арқылы іздейміз
        ov = overrides_map.get(doc_id)
        if not ov:
            for sid in silver.get("source_ids") or []:
                if sid in overrides_map:
                    ov = overrides_map[sid]
                    break
        if ov:
            silver["overrides"] = ov

        card = build_canonical_company_card(silver, overrides=ov)
        chash = compute_content_hash(card + "|v2_branches")
        silver["canonical_card"] = card
        silver["content_hash"] = chash
        silver["updated_at_iso"] = today_iso
        silver["is_archived"] = False
        stats["companies_processed"] += 1

        prev_hash, prev_has_emb, prev_archived = existing_comp_hashes.get(doc_id, (None, False, False))
        if prev_hash == chash and not prev_archived and (prev_has_emb or not embed):
            stats["skipped_unchanged"] += 1
            continue

        to_write_companies.append((doc_id, silver))
        if embed and len(need_embed_indices) < max_embed_per_run:
            need_embed_indices.append(len(to_write_companies) - 1)

    if embed and need_embed_indices:
        cards_to_embed = [to_write_companies[i][1]["canonical_card"] for i in need_embed_indices]
        vecs = embed_texts_gemini2(cards_to_embed, task_type="RETRIEVAL_DOCUMENT")
        if vecs and len(vecs) == len(need_embed_indices):
            for pos, vec in zip(need_embed_indices, vecs):
                to_write_companies[pos][1]["embedding"] = _wrap_firestore_vector(vec)
                to_write_companies[pos][1]["has_embedding"] = True
                stats["companies_embedded"] += 1

    # Batch write enriched_companies (350 данадан)
    for i in range(0, len(to_write_companies), 350):
        batch = db.batch()
        for doc_id, payload in to_write_companies[i : i + 350]:
            ref = db.collection("enriched_companies").document(doc_id)
            batch.set(ref, payload, merge=True)
        batch.commit()

    # Ескі/өшірілген («елес») жазбаларды мұрағаттау (тек жаңа деректер сәтті алынғанда ғана!)
    if active_ids:
        stale_ids = [
            old_id for old_id, (_, _, was_arch) in existing_comp_hashes.items()
            if old_id not in active_ids and not was_arch
        ]
        for i in range(0, len(stale_ids), 350):
            batch = db.batch()
            for sid in stale_ids[i : i + 350]:
                ref = db.collection("enriched_companies").document(sid)
                batch.set(ref, {"is_archived": True, "archived_at_iso": today_iso}, merge=True)
            batch.commit()
        stats["archived_stale"] = len(stale_ids)

    # 4. Ingredients: Bronze → Silver → Gold
    existing_ing_hashes = {}
    try:
        for doc in db.collection("enriched_ingredients").select(["content_hash", "has_embedding"]).stream():
            d = doc.to_dict() or {}
            existing_ing_hashes[doc.id] = (d.get("content_hash"), bool(d.get("has_embedding")))
    except Exception:
        pass

    if raw_ingredients is None:
        raw_ing_list = []
        for raw_doc in db.collection("ingredients").stream():
            d = raw_doc.to_dict() or {}
            if not d.get("id"):
                d["id"] = raw_doc.id
            raw_ing_list.append(d)
    else:
        raw_ing_list = [x for x in raw_ingredients if isinstance(x, dict)]

    to_write_ings = []
    need_embed_ing_idx = []
    for raw in raw_ing_list:
        doc_id = str(raw.get("id") or "").strip()
        if not doc_id:
            continue
        silver = normalize_ingredient_silver(raw, doc_id=doc_id)
        card = build_canonical_ingredient_card(silver)
        chash = compute_content_hash(card)
        silver["canonical_card"] = card
        silver["content_hash"] = chash
        silver["updated_at_iso"] = today_iso
        stats["ingredients_processed"] += 1

        prev_hash, prev_has_emb = existing_ing_hashes.get(doc_id, (None, False))
        if prev_hash == chash and (prev_has_emb or not embed):
            stats["skipped_unchanged"] += 1
            continue

        to_write_ings.append((doc_id, silver))
        if embed:
            need_embed_ing_idx.append(len(to_write_ings) - 1)

    if embed and need_embed_ing_idx:
        ing_cards = [to_write_ings[i][1]["canonical_card"] for i in need_embed_ing_idx]
        vecs = embed_texts_gemini2(ing_cards, task_type="RETRIEVAL_DOCUMENT")
        if vecs and len(vecs) == len(need_embed_ing_idx):
            for pos, vec in zip(need_embed_ing_idx, vecs):
                to_write_ings[pos][1]["embedding"] = _wrap_firestore_vector(vec)
                to_write_ings[pos][1]["has_embedding"] = True
                stats["ingredients_embedded"] += 1

    for i in range(0, len(to_write_ings), 350):
        batch = db.batch()
        for doc_id, payload in to_write_ings[i : i + 350]:
            ref = db.collection("enriched_ingredients").document(doc_id)
            batch.set(ref, payload, merge=True)
        batch.commit()

    # 5. Мета-деректерді жазу (біздің /api/v1/meta үшін)
    try:
        db.collection("enriched_meta").document("summary").set({
            "updated_at_iso": today_iso,
            "raw_companies": stats["raw_companies"],
            "total_companies": stats["companies_processed"],
            "duplicates_merged": stats["duplicates_merged"],
            "archived_stale": stats["archived_stale"],
            "with_coords": stats["with_coords"],
            "with_map_link": stats["with_map_link"],
            "multi_branch_companies": stats["multi_branch_companies"],
            "total_branches": stats["total_branches"],
            "total_ingredients": stats["ingredients_processed"],
            "cities": sorted(all_cities_set),
        }, merge=True)
    except Exception as meta_err:
        print(f"[data_enrichment] enriched_meta жазу қатесі: {meta_err}")

    print(f"[data_enrichment] Синхрондау аяқталды: {stats}")
    return stats


def geocode_missing_enriched_companies(db, max_count: int = 600, api_key: str = None, geocode_branches: bool = True) -> dict:
    """
    `enriched_companies` ішіндегі GPS координаты (`lat`/`lon`) бос мекемелерді ЖӘНЕ
    `branches[]` ішіндегі жеке филиалдарды бір рет геокодтап, әрқайсысына дәл 2GIS сілтемесін
    (`?m=lon%2Clat%2F16`) Firestore-ға мәңгі сақтайды.
    """
    from concurrent.futures import ThreadPoolExecutor

    key = (api_key if api_key is not None else os.environ.get("GEOCODING_API_KEY", "")).strip()
    stats = {
        "total_active_docs": 0,
        "already_had_coords": 0,
        "attempted": 0,
        "geocoded_ok": 0,
        "failed": 0,
        "branches_attempted": 0,
        "branches_geocoded_ok": 0,
        "branches_failed": 0,
        "provider_mode": "google_geocoding" if key else "nominatim",
    }

    missing = []
    docs_with_branches = {}
    branch_jobs = []  # (doc_id, br_idx, title, city, addr, is_active)

    for doc in db.collection("enriched_companies").select(
        ["title", "address", "region_name", "cities", "lat", "lon", "map_link_source", "branches", "is_archived", "is_active_live"]
    ).stream():
        d = doc.to_dict() or {}
        if d.get("is_archived"):
            continue
        stats["total_active_docs"] += 1
        is_act = bool(d.get("is_active_live"))
        title = str(d.get("title") or "").strip()

        if d.get("lat") is not None and d.get("lon") is not None:
            stats["already_had_coords"] += 1
        else:
            addr = str(d.get("address") or "").strip()
            reg = str(d.get("region_name") or "").strip()
            if addr or reg:
                missing.append((doc.id, title, addr, reg, d.get("cities") or [], d.get("map_link_source") or "", is_act))

        if geocode_branches:
            brs = d.get("branches") or []
            if isinstance(brs, list) and brs:
                docs_with_branches[doc.id] = [dict(b) for b in brs if isinstance(b, dict)]
                for idx, b in enumerate(docs_with_branches[doc.id]):
                    if b.get("lat") is None or b.get("lon") is None:
                        b_addr = str(b.get("address") or "").strip()
                        b_city = str(b.get("city") or "").strip()
                        if b_addr:
                            branch_jobs.append((doc.id, idx, title, b_city, b_addr, is_act))

    missing.sort(key=lambda x: (not x[6], x[0]))
    targets = missing[: max(0, int(max_count))]
    stats["attempted"] = len(targets)

    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    updates = {}

    def _work_comp(entry):
        doc_id, title, addr, reg, cities, ml_src, _ = entry
        lat, lon, prov = geocode_company_address(addr, region_name=reg, api_key=key)
        return doc_id, title, addr, reg, cities, ml_src, lat, lon, prov

    if targets:
        if key and len(targets) > 1:
            with ThreadPoolExecutor(max_workers=8) as ex:
                comp_results = list(ex.map(_work_comp, targets))
        else:
            comp_results = []
            for ent in targets:
                comp_results.append(_work_comp(ent))
                if not key:
                    time.sleep(1.05)

        for doc_id, title, addr, reg, cities, ml_src, lat, lon, prov in comp_results:
            if lat is not None and lon is not None:
                stats["geocoded_ok"] += 1
                payload = {
                    "lat": lat,
                    "lon": lon,
                    "geocode_source": prov,
                    "geocoded_at_iso": today_iso,
                }
                if ml_src != "qmdb":
                    p_city = cities[0] if cities else reg
                    payload["map_link"] = build_2gis_link(city=p_city, address=addr, title=title, lat=lat, lon=lon)
                    payload["map_link_source"] = "generated_2gis"
                updates[doc_id] = payload
            else:
                stats["failed"] += 1

    # Қалған лимитті филиалдарды геокодтауға жұмсаймыз!
    rem_budget = max(0, int(max_count) - len(targets))
    if geocode_branches and rem_budget > 0 and branch_jobs:
        branch_jobs.sort(key=lambda x: (not x[5], x[0], x[1]))
        b_targets = branch_jobs[:rem_budget]
        stats["branches_attempted"] = len(b_targets)

        def _work_br(entry):
            doc_id, idx, title, b_city, b_addr, _ = entry
            # 'Шахтеров — ул. Шахтеров 82/3' -> көше бөлігін таза береміз
            street_part = b_addr.split(" — ", 1)[1] if " — " in b_addr else b_addr
            lat, lon, prov = geocode_company_address(street_part, region_name=b_city, api_key=key)
            return doc_id, idx, title, b_city, b_addr, lat, lon, prov

        if key and len(b_targets) > 1:
            with ThreadPoolExecutor(max_workers=10) as ex:
                br_results = list(ex.map(_work_br, b_targets))
        else:
            br_results = []
            for ent in b_targets:
                br_results.append(_work_br(ent))
                if not key:
                    time.sleep(1.05)

        touched_docs = set()
        for doc_id, idx, title, b_city, b_addr, lat, lon, prov in br_results:
            if lat is not None and lon is not None:
                stats["branches_geocoded_ok"] += 1
                b_obj = docs_with_branches[doc_id][idx]
                b_obj["lat"] = lat
                b_obj["lon"] = lon
                b_obj["geocode_source"] = prov
                b_obj["map_link"] = build_2gis_link(city=b_city, address=b_addr, title=title, lat=lat, lon=lon)
                touched_docs.add(doc_id)
            else:
                stats["branches_failed"] += 1

        for doc_id in touched_docs:
            updates.setdefault(doc_id, {})["branches"] = docs_with_branches[doc_id]

    update_items = list(updates.items())
    for i in range(0, len(update_items), 350):
        batch = db.batch()
        for doc_id, payload in update_items[i : i + 350]:
            ref = db.collection("enriched_companies").document(doc_id)
            batch.set(ref, payload, merge=True)
        batch.commit()

    total_with_coords = stats["already_had_coords"] + stats["geocoded_ok"]
    stats["total_with_coords"] = total_with_coords
    try:
        db.collection("enriched_meta").document("summary").set({
            "with_coords": total_with_coords,
            "last_geocode_iso": today_iso,
        }, merge=True)
    except Exception:
        pass

    print(f"[data_enrichment] Геокодтау аяқталды: {stats}")
    return stats


