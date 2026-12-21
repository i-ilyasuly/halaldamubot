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
