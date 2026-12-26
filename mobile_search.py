"""
Мобильді қосымшаға арналған ІЗДЕУ және ШТРИХ-КОД логикасы (Ө-002).

Ережелер:
  * search_logic.py / formatters.py файлдарына ТИМЕЙМІЗ (Antigravity онда жұмыс істейді) —
    тек оқып, қайта қолданамыз. Бұл файл — жаңа, бөлек.
  * Жауап — құрылымды JSON (Telegram HTML емес). Телефон нөмірі ЕШҚАШАН қайтарылмайды.
  * Ауыр кітапханалар (db_core, search_logic) тек шақырылған кезде импортталады,
    сондықтан тесттер оларсыз да жүреді (search_fn / off_fn инъекциясы).
"""
import re

MAX_QUERY_LEN = 120
MAX_RESULTS = 20

_COMPANY_STATUS = (
    ("Белсенді", "active"),
    ("аяқталған", "expired"),
    ("Қайтарып", "revoked"),
    ("Жойылған", "revoked"),
)
_ADDITIVE_STATUS = (
    ("Рұқсат", "halal"),
    ("Харам", "haram"),
)

# Тек анық білетініміз: 487 — Қазақстан. Қалғаны "белгісіз" — әдейі болжамайды.
_PREFIX_HINTS = {"487": "KZ"}


def _status_code(status_text, table, default):
    for needle, code in table:
        if needle in (status_text or ""):
            return code
    return default


def to_api_item(item, extract_coords=None):
    """format_item_dict нәтижесін қосымшаға ыңғайлы, телефонсыз форматқа айналдырады."""
    if item.get("type") == "Мекеме":
        out = {
            "kind": "company",
            "id": str(item.get("id") or ""),
            "title": item.get("title") or "",
            "legal_name": item.get("desc") or "",
            "status": _status_code(item.get("status"), _COMPANY_STATUS, "unknown"),
            "date_start": item.get("date_start") or "",
            "date_end": item.get("date_end") or "",
            "region": item.get("region") or "",
            "address": item.get("address") or "",
            "categories": item.get("categories") or [],
            "category_type": item.get("category_type") or "other",
            "image_url": item.get("image_url") or "",
            "confidence": item.get("confidence") or "exact",
        }
        coords = extract_coords(item.get("map_link", "")) if extract_coords else None
        out["lat"], out["lon"] = (coords if coords else (None, None))
        return out
    return {
        "kind": "additive",
        "id": str(item.get("id") or ""),
        "title": item.get("title") or "",
        "name": item.get("desc") or "",
        "info": item.get("info") or "",
        "status": _status_code(item.get("status"), _ADDITIVE_STATUS, "doubtful"),
        "confidence": item.get("confidence") or "exact",
    }


def _default_search():
    import search_logic
    return search_logic.search_data, search_logic.extract_coords


def search(q, search_fn=None, coords_fn=None):
    """-> (status, payload). Бос/тым ұзын сұраныс = 400."""
    q = (q or "").strip()
    if not q:
        return 400, {"error": "empty_query"}
    if len(q) > MAX_QUERY_LEN:
        return 400, {"error": "query_too_long", "max": MAX_QUERY_LEN}
    if search_fn is None:
        search_fn, coords_fn = _default_search()
    raw = search_fn(q) or []
    items = [to_api_item(i, coords_fn) for i in raw[:MAX_RESULTS]]
    return 200, {"query": q, "count": len(items), "items": items}


# ── Штрих-код ────────────────────────────────────────────────────────────────

def gs1_checksum_ok(code):
    """EAN-8/UPC-A(12)/EAN-13/GTIN-14 бақылау цифры (GS1 алгоритмі)."""
    if not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def normalize_barcode(raw):
    return re.sub(r"\D+", "", str(raw or ""))


def _brand_candidates(brands, search_fn, coords_fn, limit=5):
    """Бренд атауы бойынша ҚМДБ мекемелері. Бұл — ТЕК ЫҚТИМАЛ сәйкестік."""
    seen, out = set(), []
    for brand in [b.strip() for b in (brands or "").split(",") if len(b.strip()) >= 3][:2]:
        for item in search_fn(brand) or []:
            if item.get("type") != "Мекеме" or item.get("confidence") != "exact":
                continue
            api = to_api_item(item, coords_fn)
            if api["id"] in seen:
                continue
            seen.add(api["id"])
            out.append(api)
            if len(out) >= limit:
                return out
    return out


def barcode(raw, search_fn=None, coords_fn=None, off_fn=None):
    """-> (status, payload)."""
    code = normalize_barcode(raw)
    if not code:
        return 400, {"error": "empty_barcode"}
    if not gs1_checksum_ok(code):
        return 400, {"error": "invalid_barcode", "barcode": code}
    if search_fn is None:
        search_fn, coords_fn = _default_search()
    if off_fn is None:
        import search_logic
        off_fn = search_logic.lookup_barcode_openfoodfacts

    payload = {
        "barcode": code,
        "country_hint": _PREFIX_HINTS.get(code[:3]),
        "product": None,
        "candidates": [],
        "match": "none",
        # Маңызды: ҚМДБ дерегінде штрих-код жоқ. Бренд сәйкестігі = сертификат емес.
        "disclaimer": "barcode_not_in_qmdb",
    }
    info = off_fn(code) or {}
    if not info.get("found"):
        return 200, payload
    payload["product"] = {
        "name": info.get("product_name") or "",
        "brands": info.get("brands") or "",
        "ingredients_text": info.get("ingredients_text") or "",
    }
    cands = _brand_candidates(info.get("brands"), search_fn, coords_fn)
    payload["candidates"] = cands
    payload["match"] = "possible" if cands else "none"
    return 200, payload


# ---------------------------------------------------------------------------
# Жақын орындар (Мекемелер): синхрондалған Gold снапшотынан, GPS бойынша.
# Телефон нөмірі ешқашан қайтарылмайды.
# ---------------------------------------------------------------------------
import math

MAX_RADIUS_KM = 50
MAX_PLACES = 1500   # картада қаладағы барлық мекеме көрсетіледі


def _haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# Мекенжайда аталған қала мен нүктені салыстыру үшін (қала орталықтары, жуық).
_CITY_CENTERS = {
    "алматы": (43.24, 76.92), "астана": (51.13, 71.43), "шымкент": (42.32, 69.60), "қарағанды": (49.80, 73.10),
    "ақтөбе": (50.28, 57.20), "тараз": (42.90, 71.37), "павлодар": (52.29, 76.95), "өскемен": (49.95, 82.60),
    "семей": (50.41, 80.25), "атырау": (47.10, 51.90), "қостанай": (53.20, 63.60), "қызылорда": (44.85, 65.50),
    "орал": (51.23, 51.37), "петропавл": (54.87, 69.15), "ақтау": (43.65, 51.17), "түркістан": (43.30, 68.25),
    "көкшетау": (53.28, 69.40), "талдықорған": (45.02, 78.37),
}
_CITY_IN_ADDRESS = re.compile(r"(?i)([а-яәіңғүұқөһё]+)\s+қ(?:аласы|\.)")


def true_point(lat, lon, address, max_km=60):
    """Мекенжайындағы қаладан алыс тұрған қате нүкте: ендік пен бойлық ауысса, түзетеді; түсініксіз болса, None.

    Базаның өзі өзгермейді. Қала атауы танылмаса, нүкте сол күйі қалады.
    """
    m = _CITY_IN_ADDRESS.search(address or "")
    center = _CITY_CENTERS.get(m.group(1).lower()) if m else None
    if not center or _haversine_m(lat, lon, *center) <= max_km * 1000:
        return lat, lon
    if -90 <= lon <= 90 and _haversine_m(lon, lat, *center) <= max_km * 1000:
        return lon, lat
    return None


def _iso_to_dmy(iso):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso or "")
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else ""


def _place_status(data, today_iso):
    end = (data.get("certificate_expires_iso") or "")[:10]
    if data.get("is_stopped"):
        return "revoked"
    if end:
        return "active" if end >= today_iso else "expired"
    return "active" if data.get("is_active_live") else "unknown"


def nearby(snapshot_items, lat, lon, radius_km, limit=3, today_iso=""):
    """snapshot_items: sync_core.fetch_snapshot('companies')['items']. Жақыннан алысқа."""
    try:
        lat, lon, radius_km = float(lat), float(lon), float(radius_km)
    except (TypeError, ValueError):
        return 400, {"error": "bad_params"}
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not (0 < radius_km <= MAX_RADIUS_KM):
        return 400, {"error": "bad_params"}
    limit = max(1, min(int(limit or 3), MAX_PLACES))
    found = []
    for it in snapshot_items:
        d = it.get("data") or {}
        la, lo = d.get("lat"), d.get("lon")
        if la is None or lo is None:
            continue
        try:
            point = true_point(float(la), float(lo), d.get("address"))
        except (TypeError, ValueError):
            continue
        if point is None:
            continue
        la, lo = point
        dist = _haversine_m(lat, lon, la, lo)
        if dist > radius_km * 1000:
            continue
        status = _place_status(d, today_iso)
        if status in ("revoked", "unknown"):
            continue
        found.append({
            "id": str(it.get("k") or ""),
            "title": d.get("title_kz") or d.get("title") or "",
            "address": d.get("address") or "",
            "region": d.get("region_name") or d.get("region") or "",
            "status": status,
            "date_end": _iso_to_dmy(d.get("certificate_expires_iso")),
            "lat": float(la), "lon": float(lo),
            "distance_m": int(round(dist)),
            # Картадағы санат батырмалары: restaurant | store | manufacturer | other.
            "category": d.get("category_type") if d.get("category_type") in ("restaurant", "store", "manufacturer") else "other",
        })
    # Алдымен жарамдылар (қашықтық бойынша), мерзімі өткендер тек олардан кейін.
    found.sort(key=lambda x: (x["status"] != "active", x["distance_m"]))
    return 200, {"lat": lat, "lon": lon, "radius_km": radius_km, "count": len(found), "items": found[:limit]}
