import re
import math
import html
from thefuzz import fuzz
from db_core import CACHE, load_cache
from formatters import format_item_dict

def clean_text(text):
    text = str(text).lower()
    replacements = {'ü': 'u', 'ö': 'o', 'ş': 'sh', 'ç': 'ch', 'ğ': 'g', 'ı': 'i',
                    'ә': 'a', 'і': 'i', 'ң': 'n', 'ғ': 'g', 'ү': 'u', 'ұ': 'u',
                    'қ': 'q', 'ө': 'o', 'һ': 'h'}
    for k, v in replacements.items():
        text = text.replace(k, v)
    return re.sub(r'[\W\_]+', '', text)

def get_variants(text):
    text = text.lower()
    cyr2lat = {'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'e','ж':'zh','з':'z',
               'и':'i','й':'y','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r',
               'с':'s','т':'t','у':'u','ф':'f','х':'h','ц':'c','ч':'ch','ш':'sh','щ':'sh',
               'ъ':'','ы':'y','ь':'','э':'e','ю':'yu','я':'ya','қ':'q'}
    latin_variant = "".join([cyr2lat.get(c, c) for c in text])
    return [text, latin_variant]

def extract_coords(link):
    if not isinstance(link, str): return None
    nums = re.findall(r'-?\d{2,}\.\d+', link)
    if len(nums) >= 2:
        n1, n2 = float(nums[0]), float(nums[1])
        if 40 <= n1 <= 55 and 46 <= n2 <= 88: return n1, n2
        if 40 <= n2 <= 55 and 46 <= n1 <= 88: return n2, n1
    return None

def get_distance(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(dlon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def get_nearby_items_raw(user_lat, user_lon, max_dist_km=50, active_only=True, limit=5):
    """Инлайн локация режимі (Bot API 10.5) үшін ең жақын халал мекемелер тізімін қайтарады."""
    load_cache()
    nearby = []
    for c in CACHE["companies"]:
        if active_only:
            cert_status = str(c.get("certificate_status", "active")).strip().lower()
            if cert_status != "active":
                continue
        coords = extract_coords(c.get("map_link", ""))
        if not coords:
            continue
        dist = get_distance(user_lat, user_lon, coords[0], coords[1])
        if dist <= max_dist_km:
            item = format_item_dict(c, "Мекеме")
            item["dist"] = dist
            nearby.append(item)
    nearby.sort(key=lambda x: x["dist"])
    return nearby[:limit]


_CATEGORY_RU_TO_KZ = {
    "общественное питание": "Тамақтану орындары",
    "мясопереработка": "Ет өңдеу",
    "птицефабрика": "Құс фабрикасы",
    "птицеводство": "Құс шаруашылығы",
    "кондитерские изделия": "Кондитерлік өнімдер",
    "молочная продукция": "Сүт өнімдері",
    "полуфабрикаты": "Жартылай фабрикаттар",
    "колбасные изделия": "Шұжық өнімдері",
    "хлебобулочные изделия": "Нан-тоқаш өнімдері",
    "напитки": "Сусындар",
    "фастфуд": "Фастфуд",
    "фаст-фуд": "Фастфуд",
    "кафе": "Дәмхана",
    "ресторан": "Мейрамхана",
}

_CATEGORY_KZ_TO_RU = {v.lower(): k.capitalize() for k, v in _CATEGORY_RU_TO_KZ.items()}


def _localize_category(cat: str, lang: str) -> str:
    cleaned = str(cat or "").strip()
    if not cleaned:
        return ""
    low = cleaned.lower()
    if lang == "kz":
        return _CATEGORY_RU_TO_KZ.get(low, cleaned)
    return _CATEGORY_KZ_TO_RU.get(low, cleaned)


def get_nearby_companies(user_lat, user_lon, page=1, lang="kz"):
    from formatters import clean_display_title
    load_cache()
    nearby_by_key = {}
    default_cat = "Заведение" if lang == "ru" else "Тамақтану орны"
    default_addr = "Адрес не указан" if lang == "ru" else "Мекенжай көрсетілмеген"
    default_title = "Неизвестно" if lang == "ru" else "Белгісіз"

    for c in CACHE["companies"]:
        link = c.get("map_link", "")
        coords = extract_coords(link)
        if coords:
            c_lat, c_lon = coords
            dist = get_distance(user_lat, user_lon, c_lat, c_lon)
            if dist <= 50:
                cat = ""
                raw_cat = c.get("categories") or c.get("category", "")
                if isinstance(raw_cat, list) and raw_cat:
                    cat = raw_cat[0].get("name", "") if isinstance(raw_cat[0], dict) else str(raw_cat[0])
                elif isinstance(raw_cat, dict):
                    cat = raw_cat.get("name", "")
                elif isinstance(raw_cat, str):
                    cat = raw_cat
                cat = _localize_category(cat, lang) or default_cat
                address = c.get("address", "") or c.get("legal_address", default_addr)
                raw_title = c.get("title") or c.get("legal_name", default_title)
                clean_title = clean_display_title(raw_title) or default_title
                entry = {
                    "title": clean_title,
                    "category": cat, "address": address, "link": link, "dist": dist,
                    "date_start": c.get("certificate_date_start", ""),
                    "date_end": c.get("certificate_date_end", ""),
                    "status": c.get("certificate_status", "active")
                }
                # Бір мекеменің (атауы мен координаты бірдей) дубликаттарын сүзу:
                # сертификат күні бар әрі белсенді жазбаға басымдық береміз
                dedup_key = (clean_text(clean_title), round(c_lat, 4), round(c_lon, 4))
                existing = nearby_by_key.get(dedup_key)
                if not existing:
                    nearby_by_key[dedup_key] = entry
                else:
                    new_score = (1 if str(entry["status"]).strip().lower() == "active" else 0,
                                 1 if entry["date_end"] else 0,
                                 1 if entry["date_start"] else 0)
                    old_score = (1 if str(existing["status"]).strip().lower() == "active" else 0,
                                 1 if existing["date_end"] else 0,
                                 1 if existing["date_start"] else 0)
                    if new_score > old_score:
                        nearby_by_key[dedup_key] = entry

    nearby = list(nearby_by_key.values())
    nearby.sort(key=lambda x: x["dist"])
    total_items = len(nearby)
    if total_items == 0:
        from translations import t
        return t("location_not_found", lang), None

    per_page = 3
    total_pages = math.ceil(total_items / per_page)
    if page > total_pages: page = 1
    start_idx = (page - 1) * per_page
    items_to_show = nearby[start_idx:start_idx + per_page]

    from translations import t
    text = t("location_header", lang, page=page, total_pages=total_pages, total=total_items)
    inline_keyboard = []

    map_suffix = "Карта"
    cert_label = "Сертификат"

    for idx, item in enumerate(items_to_show, start=start_idx + 1):
        dist_str = f"{item['dist']:.2f} км" if item['dist'] >= 1 else f"{int(item['dist']*1000)} м"
        clean_title = item['title']
        safe_title = html.escape(clean_title, quote=False)
        safe_cat = html.escape(str(item['category']), quote=False)
        safe_addr = html.escape(str(item['address']), quote=False)
        cert_status = str(item['status']).strip().lower()
        if cert_status == "active":
            icon = "✅"
            st = "Активен" if lang == "ru" else "Белсенді"
        elif cert_status == "expired":
            icon = "⚠️"
            st = "Срок истёк" if lang == "ru" else "Мерзімі аяқталған"
        elif cert_status == "revoked":
            icon = "🚫"
            st = "Отозван" if lang == "ru" else "Қайтарып алынған"
        else:
            icon = "⚠️"
            st = html.escape(cert_status, quote=False)

        d_start, d_end = item['date_start'], item['date_end']
        if d_start and d_end:
            date_line = f"\n   {cert_label}: {d_start} – {d_end}"
        elif d_end:
            date_line = f"\n   {cert_label}: до {d_end}" if lang == "ru" else f"\n   {cert_label}: {d_end} дейін"
        else:
            date_line = ""

        text += (
            f"{icon} <b>{idx}. {safe_title}</b> — {st}\n"
            f"   {safe_cat} · {dist_str}\n"
            f"   {safe_addr}{date_line}\n\n"
        )
        inline_keyboard.append([{"text": f"{idx}. {clean_title} · {map_suffix}", "url": item['link']}])

    nav_buttons = []
    if page > 1:
        nav_buttons.append({"text": t("btn_back", lang), "callback_data": f"loc:{page-1}:{round(user_lat,4)}:{round(user_lon,4)}"})
    if page < total_pages:
        nav_buttons.append({"text": t("btn_next", lang), "callback_data": f"loc:{page+1}:{round(user_lat,4)}:{round(user_lon,4)}"})
    if nav_buttons:
        inline_keyboard.append(nav_buttons)
    return text, {"inline_keyboard": inline_keyboard}


# ════════════════════════════════════════════════════════════════
# E-КОД ФУНКЦИЯЛАРЫ — ДИАПАЗОН ҚОЛДАУЫМЕН
# ════════════════════════════════════════════════════════════════

def parse_e_code(query_text):
    normalized = query_text.replace('Е', 'E').replace('е', 'e')
    match = re.search(r'[eE]\s*[-_]?\s*(\d{2,4})\s*\(?([a-zA-Z])?\)?', normalized)
    if match:
        base = 'e' + match.group(1).lower()
        variant = match.group(2).lower() if match.group(2) else None
        return base, variant
    return None, None


def e_variant_in_range(variant, title_raw):
    if not variant:
        return True
    range_match = re.search(r'\(([a-zA-Z])-([a-zA-Z])\)', title_raw)
    if range_match:
        start = range_match.group(1).lower()
        end = range_match.group(2).lower()
        return start <= variant.lower() <= end
    single_match = re.search(r'\d+([a-zA-Z])\s*$', title_raw.strip())
    if single_match:
        return single_match.group(1).lower() == variant.lower()
    return False


def _is_substring_match(query_clean, title_clean):
    """
    Substring сәйкестігін тексереді.

    Мәселе: "emil" in "demilune" → TRUE болады, бірақ бұл жалған сәйкестік.
    Шешім: Substring болса да, екі шарттың біреуі орындалуы керек:
      1. Title query-мен БАСТАЛСА (brand атауы дәл сәйкес)
      2. Query title ұзындығының 60%+ жапса (аты ұқсас)
    Болмаса — fuzzy деп белгілейміз, ескерту шығады.
    """
    if query_clean not in title_clean:
        return 'none'

    # 1. Title query-мен басталса — нақты сәйкестік
    # Мысалы: query="pakmir", title="pakmirstore" → exact ✅
    if title_clean.startswith(query_clean):
        return 'exact'

    # 2. Query title-дің 60%+ жапса — нақты сәйкестік
    # Мысалы: query="snickers" (8), title="snickers" (8) → 100% → exact ✅
    # Мысалы: query="emil" (4), title="demilune" (8) → 50% < 60% → fuzzy ✅
    coverage = len(query_clean) / len(title_clean)
    if coverage >= 0.6:
        return 'exact'

    # Substring бар бірақ аз жапты — күдікті нәтиже
    return 'fuzzy'


def _is_match(query_text, title):
    """
    Confidence деңгейін анықтайды: 'exact' | 'fuzzy' | 'none'
    """
    if not title or not query_text:
        return 'none'

    variants = get_variants(query_text)
    t_clean = clean_text(title)
    if not t_clean:
        return 'none'

    title_words = [clean_text(w) for w in re.split(r'[\s\-/«»"\'\(\)]+', str(title)) if w]

    # ── 1. ТІКЕЛЕЙ SUBSTRING / ҚЫСҚА БРЕНД ТЕКСЕРУ ───────────────────────
    for var in variants:
        v_clean = clean_text(var)
        if not v_clean:
            continue

        # 2-3 әріптік брендтер (мысалы: KFC, Айс) — тек нақты атау немесе толық сөз сәйкестігі
        if 2 <= len(v_clean) <= 3:
            if v_clean == t_clean or v_clean in title_words:
                return 'exact'
            continue

        if len(v_clean) > 3:
            result = _is_substring_match(v_clean, t_clean)
            if result != 'none':
                return result

            # Partial ratio — тек 4+ символдық сұрауларда (1-3 әріпте жалған сәйкестік бермеу үшін)
            if fuzz.partial_ratio(var, title.lower()) > 80:
                return 'exact'

    # ── 2. СӨЗ БОЙЫНША ТЕКСЕРУ ───────────────────────────────────────────
    stop_words = {'халал', 'харам', 'рұқсат', 'ма', 'ме', 'ба', 'бе', 'па', 'пе',
                  'деген', 'қандай', 'осы', 'точно', 'күдікті', 'емес',
                  'өнім', 'оним', 'onim', 'тамақ', 'азық', 'дүкен', 'дукен',
                  'мекеме', 'өндіруші', 'сұрайын', 'айтшы', 'білгім', 'келеді',
                  'жолы', 'бұлай', 'жазады', 'жазды', 'сенен', 'маған'}
    raw_words = query_text.lower().replace('-', ' ').split()
    words = [w for w in raw_words if len(w) > 3 and w not in stop_words]

    for word in words:
        w_variants = get_variants(word)
        for w_var in w_variants:
            w_clean = clean_text(w_var)
            if len(w_clean) > 3:
                result = _is_substring_match(w_clean, t_clean)
                if result != 'none':
                    return result
                if fuzz.partial_ratio(w_var, title.lower()) > 80:
                    return 'exact'

    # ── 3. ЖАЛПЫ ҰҚСАСТЫҚ (ratio) ────────────────────────────────────────
    for var in variants:
        v_clean = clean_text(var)
        if len(v_clean) >= 4:
            r = fuzz.ratio(v_clean, t_clean)
            if r >= 85: return 'exact'
            if r >= 72: return 'fuzzy'

    for word in words:
        w_variants = get_variants(word)
        for w_var in w_variants:
            w_clean = clean_text(w_var)
            if len(w_clean) >= 4:
                r = fuzz.ratio(w_clean, t_clean)
                if r >= 83: return 'exact'
                if r >= 70: return 'fuzzy'

    return 'none'


def _best_confidence(c1, c2):
    if c1 == 'exact' or c2 == 'exact':
        return 'exact'
    if c1 == 'fuzzy' or c2 == 'fuzzy':
        return 'fuzzy'
    return 'none'


def search_data(query_text):
    load_cache()
    results = []

    # ── E-КОД ІЗДЕУ ───────────────────────────────────────────────────────
    e_base, e_variant = parse_e_code(query_text)
    if e_base:
        for i in CACHE["ingredients"]:
            title = i.get("title", "") or ""
            name = i.get("name", "") or ""
            title_norm = clean_text(title).replace('е', 'e')
            name_norm = clean_text(name).replace('е', 'e')
            base_in_title = len(e_base) > 2 and e_base in title_norm
            base_in_name = len(e_base) > 2 and e_base in name_norm
            if base_in_title or base_in_name:
                if e_variant_in_range(e_variant, title):
                    item = format_item_dict(i, "Қоспа")
                    item['confidence'] = 'exact'
                    results.append(item)
        if results:
            return results[:20]

    # ── МЕКЕМЕЛЕР ІЗДЕУ (title + legal_name екеуін де тексереміз) ─────────
    for c in CACHE["companies"]:
        title = c.get("title", "") or ""
        legal = c.get("legal_name", "") or ""
        if not title and not legal:
            continue
        conf_title = _is_match(query_text, title) if title else 'none'
        conf_legal = _is_match(query_text, legal) if (legal and legal != title) else 'none'
        confidence = _best_confidence(conf_title, conf_legal)
        if confidence != 'none':
            item = format_item_dict(c, "Мекеме")
            item['confidence'] = confidence
            results.append(item)

    # ── ҚОСПАЛАР ІЗДЕУ ───────────────────────────────────────────────────
    seen_ingredient_titles = set()
    for i in CACHE["ingredients"]:
        title = i.get("title", "") or ""
        name = i.get("name", "") or ""
        conf_title = _is_match(query_text, title) if title else 'none'
        conf_name = _is_match(query_text, name) if name else 'none'
        confidence = _best_confidence(conf_title, conf_name)
        if confidence == 'none':
            continue

        if title not in seen_ingredient_titles:
            seen_ingredient_titles.add(title)
            item = format_item_dict(i, "Қоспа")
            item['confidence'] = confidence
            results.append(item)

    # Алдымен exact нәтижелерді жоғары шығарып, содан кейін ғана 20-ға шектейміз
    results.sort(key=lambda x: 0 if x.get('confidence') == 'exact' else 1)
    return results[:20]
