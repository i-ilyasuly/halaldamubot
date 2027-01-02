import functools
import os
import re
import math
import html
from rapidfuzz import fuzz  # thefuzz-тің өз қозғалтқышы, аралық қабатсыз
from db_core import CACHE, load_cache
from geo_points import checked_entry, link_point, shared_centers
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
    """Карта сілтемесінен (ендік, бойлық): 2GIS бойлықты бірінші жазады (geo_points.link_point)."""
    return link_point(link)

def get_distance(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(dlon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

_CENTERS = {"of": None, "spots": frozenset()}


def _false_spots():
    """Қаланың ортасын көрсететін жалған нүктелер (geo_points.shared_centers); база жаңарғанда қайта есептеледі."""
    stamp = CACHE.get("loaded_at")
    if _CENTERS["of"] != stamp or stamp is None:
        _CENTERS["spots"] = shared_centers(
            (c.get("title"), p.get("address"), p.get("map_link"), p.get("lat"), p.get("lon"))
            for c in CACHE.get("companies") or [] for p in [c, *(b for b in c.get("branches") or [] if isinstance(b, dict))])
        _CENTERS["of"] = stamp
    return _CENTERS["spots"]


def _true_coords(c, false_spots):
    """Мекеменің шын нүктесі. Базадағысы қаланың ортасы болса, ашық картадан табылған нүкте; ол да жоқ болса, None."""
    p = _get_company_coords(c)
    if p and (round(p[0], 4), round(p[1], 4)) not in false_spots:
        return p
    known = checked_entry(c.get("id"), c.get("address"))
    return (known["lat"], known["lon"]) if known else None


def _get_company_coords(c: dict):
    lat = c.get("lat")
    lon = c.get("lon")
    try:
        if lat is not None and lon is not None and str(lat).strip() != "" and str(lon).strip() != "":
            lat, lon = float(lat), float(lon)
            # Базада бұрын орын ауысып сақталған жұп (Атырау, Орал, Ақтау): сілтемедегі нүкте дәл кері болса, соны аламыз.
            p = extract_coords(c.get("map_link", ""))
            if p and abs(p[0] - lon) < 0.001 and abs(p[1] - lat) < 0.001:
                return p
            return lat, lon
    except (TypeError, ValueError):
        pass
    return extract_coords(c.get("map_link", ""))


def get_nearby_items_raw(user_lat, user_lon, max_dist_km=50, active_only=True, limit=5):
    """Инлайн локация режимі (Bot API 10.5) үшін ең жақын халал мекемелер тізімін қайтарады."""
    load_cache()
    false_spots = _false_spots()
    nearby = []
    for c in CACHE["companies"]:
        if active_only:
            cert_status = str(c.get("certificate_status") or c.get("status") or "active").strip().lower()
            if cert_status != "active":
                continue
        coords = _true_coords(c, false_spots)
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
    "общественное питание": "Тамақтану орны",
    "тамақтану орындары": "Тамақтану орны",
    "мясопереработка": "Ет өнімдері",
    "птицефабрика": "Құс фабрикасы",
    "птицеводство": "Құс шаруашылығы",
    "кондитерские изделия": "Кондитерлік өнім",
    "кондитерлік өнімдері": "Кондитерлік өнім",
    "кондитерлік өнімдер": "Кондитерлік өнім",
    "молочная продукция": "Сүт өнімі",
    "полуфабрикаты": "Жартылай фабрикат",
    "колбасные изделия": "Шұжық өнімі",
    "хлебобулочные изделия": "Нан-тоқаш өнімі",
    "напитки": "Сусын",
    "фастфуд": "Фастфуд",
    "фаст-фуд": "Фастфуд",
    "кафе": "Дәмхана",
    "ресторан": "Мейрамхана",
}

_CATEGORY_KZ_TO_RU = {
    "тамақтану орындары": "Общественное питание",
    "тамақтану орны": "Общественное питание",
    "ет өңдеу": "Мясопереработка",
    "ет өнімдері": "Мясная продукция",
    "құс фабрикасы": "Птицефабрика",
    "құс шаруашылығы": "Птицеводство",
    "кондитерлік өнім": "Кондитерская",
    "кондитерлік өнімдер": "Кондитерская",
    "кондитерлік өнімдері": "Кондитерская",
    "сүт өнімдері": "Молочная продукция",
    "сүт өнімі": "Молочная продукция",
    "жартылай фабрикаттар": "Полуфабрикаты",
    "жартылай фабрикат": "Полуфабрикаты",
    "шұжық өнімдері": "Колбасные изделия",
    "шұжық өнімі": "Колбасные изделия",
    "нан-тоқаш өнімдері": "Выпечка",
    "нан-тоқаш өнімі": "Выпечка",
    "сусындар": "Напитки",
    "сусын": "Напитки",
    "фастфуд": "Фастфуд",
    "дәмхана": "Кафе",
    "мейрамхана": "Ресторан",
}


def _localize_category(cat: str, lang: str) -> str:
    cleaned = str(cat or "").strip()
    if not cleaned:
        return ""
    low = cleaned.lower()
    if lang == "kz":
        return _CATEGORY_RU_TO_KZ.get(low, cleaned)
    return _CATEGORY_KZ_TO_RU.get(low, cleaned)


def get_nearby_companies_rich(user_lat, user_lon, page=1, lang="kz"):
    """
    Жақын маңдағы халал мекемелерді Rich HTML (<h2>, <h4>, <hr/>, <footer>) + fallback HTML
    және бір қатардағы статус түсті сандық карта батырмалары + түссіз пагинациямен қайтарады.
    """
    from formatters import clean_display_title, format_short_address, status_button_style
    load_cache()
    false_spots = _false_spots()
    nearby_by_key = {}
    default_cat = "Заведение" if lang == "ru" else "Тамақтану орны"
    default_addr = "Адрес не указан" if lang == "ru" else "Мекенжай көрсетілмеген"
    default_title = "Неизвестно" if lang == "ru" else "Белгісіз"

    for c in CACHE["companies"]:
        link = c.get("map_link", "")
        coords = _true_coords(c, false_spots)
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
                raw_addr = c.get("address", "") or c.get("legal_address", default_addr)
                address = format_short_address(raw_addr, lang=lang) or default_addr
                raw_title = c.get("title") or c.get("legal_name", default_title)
                clean_title = clean_display_title(raw_title) or default_title
                entry = {
                    "title": clean_title,
                    "category": cat, "address": address, "link": link, "dist": dist,
                    "date_start": c.get("certificate_date_start", ""),
                    "date_end": c.get("certificate_date_end", ""),
                    "status": c.get("certificate_status", "active")
                }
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
        nf = t("location_not_found", lang)
        return f"<p>{nf}</p>", nf, None

    per_page = 3
    total_pages = math.ceil(total_items / per_page)
    if page > total_pages: page = 1
    start_idx = (page - 1) * per_page
    items_to_show = nearby[start_idx:start_idx + per_page]

    from translations import t
    fallback_text = t("location_header", lang, page=page, total_pages=total_pages, total=total_items)
    header_title = (
        "Халяльные заведения рядом с вами"
        if lang == "ru"
        else "Сіздің жаныңыздағы халал мекемелер"
    )
    meta_line = (
        f"{page}/{total_pages} стр. · {total_items} заведений"
        if lang == "ru"
        else f"{page}/{total_pages} бет · {total_items} мекеме"
    )
    rich_parts = [f"<h2>{header_title}</h2>", f"<footer>{meta_line}</footer>", "<hr/>"]

    num_row = []
    for i, item in enumerate(items_to_show):
        idx = start_idx + i + 1
        dist_str = f"{item['dist']:.1f} км" if item['dist'] >= 1 else f"{int(item['dist']*1000)} м"
        clean_title = item['title']
        safe_title = html.escape(clean_title, quote=False)
        safe_cat = html.escape(str(item['category']), quote=False)
        safe_addr = html.escape(str(item['address']), quote=False)
        cert_status = str(item['status']).strip().lower()
        d_end = item['date_end']

        if cert_status == "active":
            st = "Активен" if lang == "ru" else "Белсенді"
            if d_end:
                cert_note = f"Сертификат до {d_end}" if lang == "ru" else f"Сертификат {d_end} дейін жарамды"
            else:
                cert_note = ""
        elif cert_status == "expired":
            st = "Срок истёк" if lang == "ru" else "Мерзімі аяқталған"
            if d_end:
                cert_note = f"Срок истёк {d_end}" if lang == "ru" else f"Мерзімі {d_end} аяқталған"
            else:
                cert_note = ""
        elif cert_status == "revoked":
            st = "Отозван" if lang == "ru" else "Қайтарып алынған"
            cert_note = "Сертификат отозван" if lang == "ru" else "Сертификат қайтарып алынған"
        else:
            st = html.escape(cert_status, quote=False)
            cert_note = f"до {d_end}" if (d_end and lang == "ru") else (f"{d_end} дейін" if d_end else "")

        if i > 0:
            rich_parts.append("<hr/>")

        rich_parts.append(f"<h4>{idx}. {safe_title} · {dist_str}</h4>")
        rich_parts.append(f"<p>{safe_cat} · {st}<br/>{safe_addr}</p>")
        if cert_note:
            rich_parts.append(f"<footer>{cert_note}</footer>")

        fallback_text += f"<b>{idx}. {safe_title} · {dist_str}</b>\n{safe_cat} · {st}\n{safe_addr}"
        if cert_note:
            fallback_text += f"\n<i>{cert_note}</i>"
        fallback_text += "\n\n"

        num_row.append({
            "text": str(idx),
            "url": item['link'],
            "style": status_button_style(cert_status)
        })

    inline_keyboard = []
    if num_row:
        inline_keyboard.append(num_row)

    nav_buttons = []
    if page > 1:
        nav_buttons.append({"text": t("btn_back", lang), "callback_data": f"loc:{page-1}:{round(user_lat,4)}:{round(user_lon,4)}"})
    if page < total_pages:
        nav_buttons.append({"text": t("btn_next", lang), "callback_data": f"loc:{page+1}:{round(user_lat,4)}:{round(user_lon,4)}"})
    if nav_buttons:
        inline_keyboard.append(nav_buttons)

    return "\n".join(rich_parts), fallback_text, {"inline_keyboard": inline_keyboard}


def get_nearby_companies(user_lat, user_lon, page=1, lang="kz"):
    _, fallback_text, markup = get_nearby_companies_rich(user_lat, user_lon, page=page, lang=lang)
    return fallback_text, markup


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


_STOP_WORDS = {'халал', 'харам', 'рұқсат', 'ма', 'ме', 'ба', 'бе', 'па', 'пе',
               'деген', 'қандай', 'осы', 'точно', 'күдікті', 'емес',
               'өнім', 'оним', 'onim', 'тамақ', 'азық', 'дүкен', 'дукен',
               'мекеме', 'өндіруші', 'сұрайын', 'айтшы', 'білгім', 'келеді',
               'жолы', 'бұлай', 'жазады', 'жазды', 'сенен', 'маған'}


@functools.lru_cache(maxsize=20000)
def _title_parts(title):
    """Атау бір рет қана «тазаланады»: бұрын әр сұрауда 1880 мекеме қайта тазаланып, іздеу 8 есе баяу болатын."""
    text = str(title)
    return clean_text(text), text.lower(), frozenset(clean_text(w) for w in re.split(r'[\s\-/«»"\'\(\)]+', text) if w)


@functools.lru_cache(maxsize=512)
def _query_parts(query):
    """-> (сұраудың бірегей нұсқалары, оның сөздерінің бірегей нұсқалары); әрқайсысы (қалпы, тазасы)."""
    seen = set()
    def uniq_pairs(s):
        out = []
        for v in get_variants(s):
            pair = (v, clean_text(v))
            if pair not in seen:
                seen.add(pair)
                out.append(pair)
        return tuple(out)
    variants = uniq_pairs(query)
    words_out = []
    for w in query.lower().replace('-', ' ').split():
        if len(w) > 3 and w not in _STOP_WORDS:
            words_out.extend(uniq_pairs(w))
    return variants, tuple(words_out)


def _is_match(query_text, title):
    """
    Confidence деңгейін анықтайды: 'exact' | 'fuzzy' | 'none'
    """
    if not title or not query_text:
        return 'none'
    clean, low, title_words = _title_parts(title)
    if not clean:
        return 'none'
    variants, words = _query_parts(query_text)

    # 1. Бүтін сұрау, сосын сөз бойынша; ұқсастық тек 4+ таңбада (қысқасы жалған сәйкестік береді).
    all_pairs = variants + words
    n_var = len(variants)
    for n, (var, v) in enumerate(all_pairs):
        lv = len(v)
        # 2-3 әріптік брендтер (KFC, Айс) — тек нақты атау немесе толық сөз сәйкестігі.
        if n < n_var and 2 <= lv <= 3 and (v == clean or v in title_words):
            return 'exact'
        if lv > 3:
            result = _is_substring_match(v, clean)
            if result != 'none':
                return result
            pr = fuzz.partial_ratio(var, low, score_cutoff=80.0)
            if pr and round(pr) > 80:
                return 'exact'
    # 2. Жалпы ұқсастық (score_cutoff C++ деңгейінде сәйкес емес 95% жолды бірден өткізеді)
    for group, exact, near in ((variants, 85, 72), (words, 83, 70)):
        cutoff = near - 0.6
        for _, v in group:
            if len(v) >= 4:
                r = fuzz.ratio(v, clean, score_cutoff=cutoff)
                if r:
                    rr = round(r)
                    if rr >= exact:
                        return 'exact'
                    if rr >= near:
                        return 'fuzzy'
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

    # ── МЕКЕМЕЛЕР ІЗДЕУ (title + legal_name екеуін де тексереміз, дубликатсыз) ─
    from formatters import clean_display_title
    seen_companies = {}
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
            dedup_key = (
                clean_text(clean_display_title(item['title'])),
                clean_text(item.get('address', ''))[:60]
            )
            existing = seen_companies.get(dedup_key)
            if not existing:
                seen_companies[dedup_key] = item
            else:
                new_score = (1 if confidence == 'exact' else 0,
                             1 if "Белсенді" in item.get('status', '') else 0,
                             1 if item.get('date_end') else 0)
                old_score = (1 if existing.get('confidence') == 'exact' else 0,
                             1 if "Белсенді" in existing.get('status', '') else 0,
                             1 if existing.get('date_end') else 0)
                if new_score > old_score:
                    seen_companies[dedup_key] = item
    results.extend(seen_companies.values())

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

    # Жалпы іздеу дәлдігі: егер нақты (exact) сәйкестіктер табылса, бөтен ұқсас (fuzzy) брендтерді
    # (мысалы: 'Хани' -> 'Bahandi') араластырмаймыз! Fuzzy тек қате жазылған сұрауларда (0 exact) ғана істейді.
    exact_results = [r for r in results if r.get('confidence') == 'exact']
    if exact_results:
        return exact_results[:20]
    results.sort(key=lambda x: 0 if x.get('confidence') == 'exact' else 1)
    return results[:20]


# ── САНАТ БОЙЫНША ХАЛАЛ ІЗДЕУ («Қандай халал [санат] бар?») ──────────────────

_CATEGORY_KEYWORDS = {
    "sausage": ["колбас", "шұжық", "сосиск", "сардельк", "деликатес", "шұжықтар"],
    "poultry": ["птицефабр", "птицевод", "құс", "тауық", "куриц", "цыплен", "бройлер", "яйц", "жұмыртқа"],
    "meat": ["мясоперераб", "мясн", "ет өңдеу", "ет өнім", "қасап", "убой", "мясо", "говядин", "баранин"],
    "dairy": ["молочн", "сүт", "морожен", "балмұздақ", "сыр", "ірімшік", "йогурт", "айран", "кефир", "творог", "масло слив"],
    # Нақты тағам бағыттары (catering-тен БҰРЫН тексеріледі — «бургер/суши/пицца/донер» жалпы кафелердің ішінде жоғалып кетпеуі үшін!)
    "burger": ["бургер", "burger", "чизбургер", "гамбургер", "фастфуд", "фаст-фуд", "fast food", "fastfood", "стрит-фуд", "стритфуд"],
    "doner": ["донер", "дөнер", "doner", "шаурм", "шаверм", "shaurma", "тантуни", "кебаб", "kebab"],
    "sushi": ["суши", "sushi", "ролл", "roll", "филадельф", "жапон", "японск"],
    "pizza": ["пицц", "pizza", "пепперони", "маргарит"],
    "coffee": ["кофейн", "кофе", "coffee", "латте", "капучино", "эспрессо", "матча", "бабл", "bubble"],
    "traditional": ["палау", "плов", "plov", "лагман", "лағман", "манты", "самс", "бесбармақ", "бешбармак", "шашлык", "кәуап", "сорпа", "асхана", "столов"],
    "catering": ["общественное питание", "тамақтану", "кафе", "ресторан", "дәмхана", "мейрамхана", "фастфуд", "фаст-фуд", "донер", "суши", "пицц", "бургер", "асхана"],
    "confectionery": ["кондитер", "торт", "шоколад", "конфет", "кәмпит", "тәтті", "печенье", "выпечк", "десерт"],
    "bakery": ["хлебобулоч", "нан", "тоқаш", "пекарн", "наубайхана", "хлеб", "батон", "лаваш"],
    "semifinished": ["полуфабрикат", "жартылай фабрикат", "пельмен", "манты", "тұшпара", "котлет", "вареник", "хинкал"],
    "drinks": ["напитк", "сусын", "сок", "шырын", "чай", "шай", "вода", "лимонад", "компот"],
    "store": ["дүкен", "дукен", "маркет", "магазин", "сауда", "лавк", "супермаркет", "минимаркет", "базар", "shop", "store", "market"],
}

DINING_SUBCATEGORIES = frozenset({"burger", "doner", "sushi", "pizza", "coffee", "traditional"})

_CATEGORY_TYPE_MAP = {
    "store": "store",
    "catering": "restaurant",
}

_CATEGORY_LABELS = {
    "sausage": ("Халал шұжық өнімдері", "Халяль колбасные изделия"),
    "poultry": ("Халал құс еті және фабрикалар", "Халяль птицефабрики и мясо птицы"),
    "meat": ("Халал ет өнімдері", "Халяль мясная продукция"),
    "dairy": ("Халал сүт өнімдері", "Халяль молочная продукция"),
    "burger": ("Халал бургерлер мен фастфуд", "Халяль бургеры и фастфуд"),
    "doner": ("Халал донер мен шаурма", "Халяль донеры и шаурма"),
    "sushi": ("Халал суши мен роллдар", "Халяль суши и роллы"),
    "pizza": ("Халал пицца орындары", "Халяль пиццерии"),
    "coffee": ("Халал кофейнялар мен сусындар", "Халяль кофейни"),
    "traditional": ("Халал ұлттық асхана мен дәмханалар", "Халяль национальная кухня и столовые"),
    "catering": ("Халал тамақтану орындары", "Халяль заведения и кафе"),
    "confectionery": ("Халал кондитерлік өнімдер", "Халяль кондитерские изделия"),
    "bakery": ("Халал нан-тоқаш өнімдері", "Халяль хлебобулочные изделия"),
    "semifinished": ("Халал жартылай фабрикаттар", "Халяль полуфабрикаты"),
    "drinks": ("Халал сусындар", "Халяль напитки"),
    "store": ("Халал дүкендер мен сауда орындары", "Халяль магазины и торговые точки"),
    "all_places": ("Халал мекемелер мен орындар", "Халяль заведения и места"),
}

_CITY_PATTERNS = [
    ("Алматы", ["алмат", "almaty"]),
    ("Астана", ["астан", "нұр-сұлтан", "нур-султан", "astana", "nur-sultan"]),
    ("Шымкент", ["шымкент", "чимкент", "shymkent", "chimkent"]),
    ("Қарағанды", ["қарағанд", "караганд", "karagand"]),
    ("Ақтөбе", ["ақтөб", "актоб", "aktobe", "aqtobe"]),
    ("Атырау", ["атырау", "atyrau"]),
    ("Ақтау", ["ақтау", "актау", "aktau", "aqtau"]),
    ("Тараз", ["тараз", "taraz"]),
    ("Павлодар", ["павлодар", "pavlodar"]),
    ("Өскемен", ["өскемен", "усть-каменогорск", "oskemen", "ust-kamenogorsk"]),
    ("Семей", ["семей", "семипалатинск", "semey"]),
    ("Қостанай", ["қостанай", "костанай", "kostanay", "qostanay"]),
    ("Қызылорда", ["қызылорд", "кызылорд", "kyzylord", "qyzylord"]),
    ("Орал", ["орал", "уральск", "oral", "uralsk"]),
    ("Түркістан", ["түркістан", "туркестан", "turkestan", "turkistan"]),
    ("Петропавл", ["петропавл", "petropavl"]),
    ("Көкшетау", ["көкшетау", "кокшетау", "kokshetau"]),
    ("Талдықорған", ["талдықорған", "талдыкорган", "taldykorgan"]),
    ("Жаңаөзен", ["жаңаөзен", "жанаозен", "zhanaozen"]),
    ("Теміртау", ["теміртау", "темиртау", "temirtau"]),
    ("Екібастұз", ["екібастұз", "экибастуз", "ekibastuz"]),
    ("Жезқазған", ["жезқазған", "жезказган", "zhezkazgan"]),
    ("Қонаев", ["қонаев", "конаев", "konaev", "qonaev"]),
    ("Жаркент", ["жаркент", "zharkent"]),
]


def extract_city_from_text(text):
    """Сұрауда Қазақстан қаласы аталса, оның ресми атауы мен іздеу түбірлерін қайтарады."""
    low = (text or "").lower()
    for display_name, stems in _CITY_PATTERNS:
        if any(st in low for st in stems):
            return display_name, stems
    return None, None


def get_category_display_title(category_key, lang="kz"):
    kz, ru = _CATEGORY_LABELS.get(category_key, ("Халал өнімдер мен мекемелер", "Халяль продукция и заведения"))
    return ru if lang == "ru" else kz


def _company_city_blob(c):
    """Мекеменің мекенжайы, аймағы, қалалары мен филиалдарынан біртұтас қала іздеу жолын жинайды."""
    parts = [
        c.get("address") or "",
        c.get("title") or "",
        c.get("region") or "",
        c.get("region_name") or "",
    ]
    cities = c.get("cities")
    if isinstance(cities, list):
        parts.extend(str(x) for x in cities if x)
    branches = c.get("branches")
    if isinstance(branches, list):
        for b in branches:
            if isinstance(b, dict):
                if b.get("city"):
                    parts.append(str(b["city"]))
                if b.get("address"):
                    parts.append(str(b["address"]))
    return " ".join(parts).lower()


# Қапталған тауар санаттары: зауыты басқа қалада болса да, өнімі бүкіл Қазақстанда сатылады.
NATIONWIDE_PRODUCT_CATEGORIES = frozenset({"sausage", "poultry", "dairy", "drinks", "semifinished", "confectionery"})

_FOREIGN_REGION_RE = re.compile(
    r"росси|рф\b|узбекист|өзбекст|кыргыз|қырғыз|беларус|турц|түрки|оаэ|баә|кита|қытай|"
    r"герман|польш|украин|малайз|коре[яй]|азербайдж|таджик|тәжік|грузи|монгол|инди[яй]|"
    r"италия|испания|франция|нидерланд|латвия|литва|эстония|болгария|венгрия|чехия|сша|usa",
    re.I,
)
_MANUF_HINT_RE = re.compile(
    r"өндіруші|өндіріс|зауыт|фабрика|комбинат|цех|производ|завод|птицефабр|молзавод|"
    r"ет өңдеу|мясоперераб|құс\s+фабрик|сүт\s+зауыт|шұжық|колбас|полуфабрикат|жартылай\s+фабрикат|"
    r"bottler|food\s+manufacturer|dairy|meat\s+union|beef\s+export|agroproduct|агропрод|"
    r"ингредиент|ingredient|дрожжев|ашытқы|сусын|напитк|чипс|снек|макарон|ұн\s+тарт|мукомол|май\s+зауыт|маслозавод",
    re.I,
)
_VENUE_HINT_RE = re.compile(
    r"кафе|ресторан|мейрамхана|дәмхана|бургер|донер|doner|суши|sushi|пицц|pizza|асхана|кофейн|coffee|"
    r"шайхана|shaihana|дүкен|магазин|маркет|market|лавка|fast\s*food|фаст\s*фуд|шаурм|shaurma|"
    r"grill|гриль|мангал|mangal|плов|plov|лагман|lagman|самса|samsa|пирог|bakery|cake|торт|"
    r"бру?нч|brunch|столов|кулинар|street\s*food|chicken|чикен|кәуап|шашлык|hall|бала\s*парк|park",
    re.I,
)


def is_nationwide_manufacturer(company):
    """Мекеме қалаға байланбаған, өнімі бүкіл елде сатылатын өндіруші (зауыт/бренд) ме -> bool."""
    if not isinstance(company, dict):
        return False
    cat_type = str(company.get("category_type") or "").strip().lower()
    if cat_type == "manufacturer":
        return True
    if cat_type in ("restaurant", "store"):
        return False
    try:
        import org_catalog
        if org_catalog.ready():
            studied_flag = org_catalog.is_manufacturer(company.get("id"))
            if studied_flag is not None:
                return studied_flag
    except Exception:
        pass
    region = str(company.get("region_name") or company.get("region") or "")
    if _FOREIGN_REGION_RE.search(region):
        return True
    cats = company.get("categories") or []
    cat_text = " ".join((c.get("name", "") if isinstance(c, dict) else str(c)) for c in cats) if isinstance(cats, list) else str(cats)
    blob = " ".join([
        str(company.get("title") or ""),
        str(company.get("title_kz") or ""),
        str(company.get("legal_name") or ""),
        str(company.get("desc") or ""),
        cat_text,
    ])
    if _VENUE_HINT_RE.search(blob):
        return False
    if _MANUF_HINT_RE.search(blob):
        return True
    return False


def _passport_info_for_company(company):
    """Зерттелген org_catalog паспортынан мекеменің іздеу мәтіні мен бар-жоғын (<0.01 мс RAM) алады."""
    try:
        import org_catalog
        if os.environ.get("K_SERVICE") and not org_catalog._S.get("search_blobs"):
            org_catalog.ready()
        if not org_catalog._S.get("search_blobs") and not org_catalog._S.get("ids"):
            return "", False
        cids = [str(company.get("id") or "")] + [str(x) for x in (company.get("source_ids") or [])]
        blobs = []
        studied = False
        for cid in cids:
            if not cid:
                continue
            if org_catalog.has_passport(cid):
                studied = True
            b = org_catalog.org_search_blob(cid)
            if b and b not in blobs:
                blobs.append(b)
        return " ".join(blobs), studied
    except Exception:
        return "", False


def search_by_category(category_key, city_stems=None, active_only=True, limit=30, include_nationwide=False):
    """
    ҚМДБ базасынан және зерттелген паспорттардан (`org_catalog`) берілген санат бойынша
    белсенді халал мекемелер мен өндірушілер тізімін қайтарады.
    """
    load_cache()
    raw_key = str(category_key or "").strip().lower()
    if not raw_key:
        return []
    if raw_key not in _CATEGORY_KEYWORDS and raw_key != "all_places":
        raw_key = detect_category_key_for_item(raw_key) or raw_key
    is_all_places = raw_key == "all_places"
    is_dining_sub = raw_key in DINING_SUBCATEGORIES
    keywords = _CATEGORY_KEYWORDS.get(raw_key)
    if not is_all_places and not keywords:
        if len(raw_key) < 2:
            return []
        keywords = [raw_key]
    want_type = _CATEGORY_TYPE_MAP.get(raw_key)
    allow_nationwide = bool(include_nationwide and raw_key in NATIONWIDE_PRODUCT_CATEGORIES)

    from formatters import clean_display_title
    seen = {}
    for c in CACHE["companies"]:
        if active_only:
            st = str(c.get("certificate_status", "active")).strip().lower()
            if st != "active":
                continue

        # Қала сүзгісі (мекенжай, аймақ, қалалар және филиалдар бойынша)
        in_city = True
        if city_stems:
            city_blob = _company_city_blob(c)
            in_city = any(st in city_blob for st in city_stems)
            if not in_city and not (allow_nationwide and is_nationwide_manufacturer(c)):
                continue

        cat_type = str(c.get("category_type") or "").strip().lower()
        passport_blob, has_pass = _passport_info_for_company(c)
        if is_all_places:
            in_cat = cat_type in ("store", "restaurant", "other", "")
            in_desc = not in_cat
        else:
            if is_dining_sub and cat_type == "manufacturer":
                continue
            type_match = bool(want_type and cat_type == want_type)
            cat_names = []
            for cat in (c.get("categories") or []):
                cat_names.append((cat.get("name", "") if isinstance(cat, dict) else str(cat)).lower())
            cat_blob = " ".join(cat_names)
            title_raw = (c.get("title") or "").lower()
            desc_blob = f"{title_raw} {(c.get('legal_name') or '').lower()} {(c.get('products') or '').lower()} {passport_blob}"

            in_cat = type_match or any(kw in cat_blob for kw in keywords) or (bool(passport_blob) and any(kw in passport_blob for kw in keywords))
            in_desc = any(kw in desc_blob for kw in keywords)
            if not (in_cat or in_desc):
                continue

        item = format_item_dict(c, "Мекеме")
        item["confidence"] = "exact" if in_cat else "fuzzy"
        item["_in_city"] = in_city
        item["_studied"] = has_pass
        branches = c.get("branches")
        item["_branches"] = len(branches) if isinstance(branches, list) else 0
        dedup_key = clean_text(clean_display_title(item["title"]))
        if not dedup_key:
            continue
        prev = seen.get(dedup_key)
        cur_rank = (0 if in_city else 1, 0 if in_cat else 1, 0 if has_pass else 1, -item["_branches"])
        prev_rank = (0 if prev.get("_in_city") else 1, 0 if prev.get("confidence") == "exact" else 1, 0 if prev.get("_studied") else 1, -prev.get("_branches", 0)) if prev else None
        if not prev or cur_rank < prev_rank:
            seen[dedup_key] = item

    # Семантикалық толықтыру (`SEMANTIC_INDEX_ENABLED=1` қосылғанда ғана): кілт сөз тізімінде жоқ
    # тағам/бағыт сұрауларында (`түрік асханасы`, `лагман`, `шашлык`, `самса`) 3 072-dim индекстен табады
    if not is_all_places and len(seen) < 5:
        try:
            import semantic_index

            if semantic_index.is_semantic_index_enabled():
                idx = semantic_index.get_live_index()
                if idx is not None:
                    qvec = semantic_index.embed_query(str(category_key or "").strip())
                    if qvec is not None:
                        sem_hits = idx.search(qvec, kind="org", top_k=40, min_score=0.72)
                        sem_qids = {}
                        for h in sem_hits:
                            for qid in (h.get("qmdb_ids") or []):
                                sq = str(qid).replace("c_", "")
                                if sq and sq not in sem_qids:
                                    sem_qids[sq] = h["score"]
                        if sem_qids:
                            for c in CACHE["companies"]:
                                if active_only and str(c.get("certificate_status", "active")).strip().lower() != "active":
                                    continue
                                cid = str(c.get("id") or "")
                                c_all_ids = [cid] + [str(x) for x in (c.get("source_ids") or [])]
                                best_sc = max((sem_qids.get(x, 0.0) for x in c_all_ids), default=0.0)
                                if best_sc <= 0.0:
                                    continue
                                cat_type = str(c.get("category_type") or "").strip().lower()
                                if is_dining_sub and cat_type == "manufacturer":
                                    continue
                                in_city = True
                                if city_stems:
                                    city_blob = _company_city_blob(c)
                                    in_city = any(st in city_blob for st in city_stems)
                                    if not in_city and not (allow_nationwide and is_nationwide_manufacturer(c)):
                                        continue
                                item = format_item_dict(c, "Мекеме")
                                item["confidence"] = "fuzzy"
                                item["_in_city"] = in_city
                                item["_studied"] = True
                                branches = c.get("branches")
                                item["_branches"] = len(branches) if isinstance(branches, list) else 0
                                dedup_key = clean_text(clean_display_title(item["title"]))
                                if dedup_key and dedup_key not in seen:
                                    seen[dedup_key] = item
        except Exception:
            pass

    items = list(seen.values())
    items.sort(key=lambda x: (
        0 if x.get("_in_city", True) else 1,
        0 if x.get("confidence") == "exact" else 1,
        0 if x.get("_studied") else 1,
        -int(x.get("_branches") or 0),
        x.get("title", ""),
    ))
    for it in items:
        it.pop("_in_city", None)
        it.pop("_studied", None)
        it.pop("_branches", None)
    return items[:limit]


def detect_category_key_for_item(item_or_text):
    """Мекеме/өнім dict-інен немесе мәтіннен ең жақын санат кілтін (sausage, catering, store, т.б.) анықтайды."""
    if isinstance(item_or_text, dict):
        cat_type = str(item_or_text.get("category_type") or "").strip().lower()
        if cat_type == "store":
            return "store"
        cat_str = ""
        if isinstance(item_or_text.get("categories"), list):
            cat_str = " ".join(
                (c.get("name", "") if isinstance(c, dict) else str(c)) for c in item_or_text["categories"]
            )
        blob = f"{cat_str} {item_or_text.get('category', '')} {item_or_text.get('title', '')} {item_or_text.get('desc', '')}".lower()
    else:
        blob = str(item_or_text or "").lower()

    for key, keywords in _CATEGORY_KEYWORDS.items():
        if any(kw in blob for kw in keywords):
            return key
    return None


def get_nearby_companies_by_category(user_lat, user_lon, category_key=None, max_dist_km=50, lang="kz"):
    """
    Локация + Санат комбинациясы: берілген санаттағы (мыс. catering/store/meat/dairy)
    жақын маңдағы белсенді халал мекемелерді табады.
    """
    load_cache()
    false_spots = _false_spots()
    keywords = _CATEGORY_KEYWORDS.get(category_key) if category_key else None
    want_type = _CATEGORY_TYPE_MAP.get(category_key) if category_key else None
    nearby = []
    seen = set()
    from formatters import clean_display_title

    for c in CACHE["companies"]:
        st = str(c.get("certificate_status") or c.get("status") or "active").strip().lower()
        if st != "active":
            continue
        coords = _true_coords(c, false_spots)
        if not coords:
            continue
        dist = get_distance(user_lat, user_lon, coords[0], coords[1])
        if dist > max_dist_km:
            continue

        if keywords or want_type:
            cat_type = str(c.get("category_type") or "").strip().lower()
            type_match = bool(want_type and cat_type == want_type)
            if not type_match:
                cat_names = [
                    (cat.get("name", "") if isinstance(cat, dict) else str(cat)).lower()
                    for cat in (c.get("categories") or [])
                ]
                blob = f"{' '.join(cat_names)} {(c.get('title') or '').lower()} {(c.get('legal_name') or '').lower()}"
                if not keywords or not any(kw in blob for kw in keywords):
                    continue

        item = format_item_dict(c, "Мекеме")
        dedup_key = clean_text(clean_display_title(item["title"]))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        item["dist"] = dist
        nearby.append(item)

    nearby.sort(key=lambda x: x["dist"])
    return nearby[:25]


def lookup_barcode_openfoodfacts(barcode):
    """
    EAN-8 / EAN-13 / UPC штрих-кодын OpenFoodFacts ашық базасынан іздейді (API кілтсіз, 3 сек таймаут).
    Қайтарады: {"found": bool, "product_name": str, "brands": str, "ingredients_text": str}
    """
    clean_code = re.sub(r"\D+", "", str(barcode or ""))
    if not (8 <= len(clean_code) <= 14):
        return {"found": False}
    try:
        import requests
        url = (
            f"https://world.openfoodfacts.org/api/v2/product/{clean_code}.json"
            "?fields=product_name,product_name_ru,brands,ingredients_text,ingredients_text_ru"
        )
        resp = requests.get(url, timeout=3.5, headers={"User-Agent": "HalalDamuBot/1.0"}).json()
        if resp.get("status") != 1 or not isinstance(resp.get("product"), dict):
            return {"found": False, "barcode": clean_code}
        p = resp["product"]
        name = (p.get("product_name_ru") or p.get("product_name") or "").strip()
        brands = (p.get("brands") or "").strip()
        ing = (p.get("ingredients_text_ru") or p.get("ingredients_text") or "").strip()
        if not name and not brands:
            return {"found": False, "barcode": clean_code}
        raw_ecodes = re.findall(r"(?i)(?<!\w)[eе]\s*[-]?\s*\d{3,4}[a-zа-я]?", ing)
        e_codes = list(dict.fromkeys(
            re.sub(r"[\s-]+", "", c).replace("е", "E").replace("Е", "E").upper()
            for c in raw_ecodes
        ))
        return {
            "found": True,
            "barcode": clean_code,
            "product_name": name,
            "brands": brands,
            "ingredients_text": ing,
            "e_codes": e_codes,
        }
    except Exception as e:
        print(f"[lookup_barcode_openfoodfacts] Қате ({clean_code}): {e}")
        return {"found": False, "barcode": clean_code}


