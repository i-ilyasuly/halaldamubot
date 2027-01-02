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

import geo_points
import stopped
from brand_names import BrandIndex

MAX_QUERY_LEN = 120
MAX_RESULTS = 20

_COMPANY_STATUS = (
    ("Белсенді", "active"),
    ("аяқталған", "expired"),
    ("өткен", "expired"),
    ("Тоқтатылған", "revoked"),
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


def _clean_title(title):
    raw = str(title or "").strip()
    if not raw:
        return ""
    try:
        import org_catalog
        return org_catalog.clean_brand_title(raw) or raw
    except Exception:
        return raw


def to_api_item(item, extract_coords=None):
    """format_item_dict нәтижесін қосымшаға ыңғайлы, телефонсыз форматқа айналдырады."""
    if item.get("type") == "Мекеме":
        out = {
            "kind": "company",
            "id": str(item.get("id") or ""),
            "title": _clean_title(item.get("title") or ""),
            "legal_name": item.get("desc") or "",
            "status": stopped.refine(_status_code(item.get("status"), _COMPANY_STATUS, "unknown"), item.get("id")),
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


def _default_category_search():
    import search_logic
    return search_logic.search_by_category, search_logic.extract_coords


def _semantic_rescue_items(q, coords_fn=None, limit=MAX_RESULTS):
    """3 072-өлшемді индекс арқылы тағам/өнім сұрауына («палау», «бенто торт», «суши Тараз») сәйкес ҚМДБ мекемелерін табады."""
    try:
        import semantic_index
        if not semantic_index.is_semantic_index_enabled():
            return []
        hits = semantic_index.semantic_search_place_ids(q, top_k=limit)
        if not hits:
            return []
        from db_core import CACHE, load_cache
        import org_catalog
        import search_logic
        load_cache()
        org_catalog.ready()
        by_id = {}
        for comp in CACHE.get("companies") or ():
            cid = str(comp.get("id") or "").replace("c_", "")
            if cid:
                by_id[cid] = comp
            for sid in (comp.get("source_ids") or []):
                s = str(sid or "").replace("c_", "")
                if s and s not in by_id:
                    by_id[s] = comp
        out, seen = [], set()
        for h in hits:
            qids = list(h.get("qmdb_ids") or [])
            ok = h.get("org_key") or ""
            if ok and not qids:
                slim_org = (org_catalog._S.get("orgs") or {}).get(ok) or {}
                qids = [str(x).replace("c_", "") for x in (slim_org.get("ids") or []) if str(x).strip()]
            for qid in qids:
                comp = by_id.get(qid)
                if not comp or qid in seen:
                    continue
                seen.add(qid)
                fmt = search_logic.format_item_dict(comp, "Мекеме", confidence="exact")
                out.append(to_api_item(fmt, coords_fn or search_logic.extract_coords))
                break
            if len(out) >= limit:
                break
        # Белсенді мекемелер бірінші тұрады
        out.sort(key=lambda x: 0 if x.get("status") == "active" else 1)
        return out[:limit]
    except Exception as e:
        print(f"[mobile_search] semantic rescue error: {type(e).__name__}: {e}")
        return []


def search(q, search_fn=None, coords_fn=None, category_fn=None, rescue_fn=None, semantic_fn=None):
    """-> (status, payload). Бос/тым ұзын сұраныс = 400.

    0 нәтиже болғанда:
      1) 3 072-өлшемді семантикалық индекс арқылы тағам/өнім бойынша мекемелерді табады;
      2) Табылмаса gemini-decision-2 арқылы жалпы санатты анықтап, сол санаттағы белсенді мекемелерді ұсынады.
    """
    q = (q or "").strip()
    if not q:
        return 400, {"error": "empty_query"}
    if len(q) > MAX_QUERY_LEN:
        return 400, {"error": "query_too_long", "max": MAX_QUERY_LEN}
    is_default = search_fn is None
    if search_fn is None:
        search_fn, coords_fn = _default_search()
    raw = search_fn(q) or []
    items = [to_api_item(i, coords_fn) for i in raw[:MAX_RESULTS]]
    rescued_category = ""
    if not items and (semantic_fn is not None or (is_default and rescue_fn is None)):
        sem_items = semantic_fn(q) if semantic_fn is not None else _semantic_rescue_items(q, coords_fn, MAX_RESULTS)
        if sem_items:
            items = sem_items[:MAX_RESULTS]
            rescued_category = "semantic"
    if not items and (rescue_fn is not None or is_default):
        try:
            if rescue_fn is not None:
                rr = rescue_fn(q)
            else:
                import decision_engine
                rr = decision_engine.classify_search_category(q) if decision_engine.is_mobile_gate_enabled() else None
            cat_key = str((rr or {}).get("category") or "").strip().lower() if isinstance(rr, dict) and rr.get("ok") else ""
            if cat_key and cat_key != "none":
                if category_fn is None:
                    category_fn, c_coords = _default_category_search()
                    coords_fn = coords_fn or c_coords
                cat_raw = category_fn(cat_key, active_only=True, limit=MAX_RESULTS) or []
                items = [to_api_item(i, coords_fn) for i in cat_raw[:MAX_RESULTS]]
                if items:
                    rescued_category = cat_key
        except Exception as e:
            print(f"[mobile_search] zero-result rescue error: {type(e).__name__}: {e}")
    payload = {"query": q, "count": len(items), "items": items}
    if rescued_category:
        payload["rescued_category"] = rescued_category
    return 200, payload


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


def _studied_product(code):
    """Штрихкоды зерттелген тауардікі болса, дәл сол тауардың карточкасы -> жауап не None."""
    import org_catalog
    from db_core import load_cache
    if not org_catalog.ready():
        return None
    found = org_catalog.by_barcode(code)
    if not found:
        return None
    load_cache()  # мәртебесі сертификаттың бүгінгі мерзімінен шығады
    c = org_catalog.card(found)
    # Телефондағы ескі нұсқа тек candidates-ті біледі: онда расталған ғана «халал» болып көрінеді.
    old = {"listed": "active", "restaurant": "active", "water": "active", "expired": "expired"}.get(c["status"], "unknown")
    return {"barcode": code, "country_hint": _PREFIX_HINTS.get(code[:3]), "match": "product", "products": [c],
            "product": {"name": c["name"], "brands": c["org_title"], "ingredients_text": ""}, "disclaimer": "",
            "candidates": [{"kind": "company", "id": c["id"], "title": c["name"], "legal_name": c["org_title"], "status": old, "date_start": "", "date_end": c["until"], "region": "",
                            "address": c["org_title"], "categories": [], "category_type": "manufacturer", "image_url": (c["photos"][0] + "_320.webp") if c["photos"] else "",
                            "confidence": "exact", "lat": None, "lon": None}]}


def barcode(raw, search_fn=None, coords_fn=None, off_fn=None, assess_fn=None):
    """-> (status, payload)."""
    code = normalize_barcode(raw)
    if not code:
        return 400, {"error": "empty_barcode"}
    if not gs1_checksum_ok(code):
        return 400, {"error": "invalid_barcode", "barcode": code}
    studied = _studied_product(code) if search_fn is None else None
    if studied:
        return 200, studied
    if search_fn is None:
        search_fn, coords_fn = _default_search()
    is_default_off = off_fn is None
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
    ing_text = info.get("ingredients_text") or ""
    e_codes = info.get("e_codes") or []
    payload["product"] = {
        "name": info.get("product_name") or "",
        "brands": info.get("brands") or "",
        "ingredients_text": ing_text,
    }
    if (ing_text or e_codes) and (assess_fn is not None or is_default_off):
        try:
            if assess_fn is not None:
                chk = assess_fn(
                    product_name=info.get("product_name") or "",
                    ingredients_text=ing_text,
                    brands=info.get("brands") or "",
                    e_codes=e_codes,
                )
            else:
                import decision_engine
                chk = (
                    decision_engine.assess_barcode_ingredients(
                        product_name=info.get("product_name") or "",
                        ingredients_text=ing_text,
                        brands=info.get("brands") or "",
                        e_codes=e_codes,
                    )
                    if decision_engine.is_mobile_gate_enabled()
                    else None
                )
            if isinstance(chk, dict) and chk.get("ok"):
                payload["ingredient_check"] = {
                    "risk": chk.get("risk", "insufficient_info"),
                    "flags": list(chk.get("flags") or []),
                    "has_pork_or_alcohol": bool(chk.get("has_pork_or_alcohol")),
                    "has_gelatin": bool(chk.get("has_gelatin")),
                    "has_carmine_or_insect": bool(chk.get("has_carmine_or_insect")),
                    "has_suspicious_ecodes": bool(chk.get("has_suspicious_ecodes")),
                }
        except Exception as e:
            print(f"[mobile_search] barcode ingredient risk error: {type(e).__name__}: {e}")
    cands = _brand_candidates(info.get("brands"), search_fn, coords_fn)
    payload["candidates"] = cands
    payload["match"] = "possible" if cands else "none"
    return 200, payload


# ── ҚМДБ QR-код тексеруі ─────────────────────────────────────────────────────

def _company_status(d, today, key=""):
    end = str(d.get("certificate_expires_iso") or "")[:10]
    if d.get("is_stopped"):
        return "revoked"
    if end:
        return "active" if end >= today else stopped.refine("expired", key)
    return stopped.refine(d.get("status") if d.get("status") in ("active", "expired") else "unknown", key)


def _qr_public(it, today):
    d = it.get("data") or {}
    key = str(it.get("k") or "")
    return {
        "kind": "company",
        "id": key,
        "title": _clean_title(d.get("title") or d.get("title_kz") or ""),
        "legal_name": d.get("legal_name") or "",
        "status": _company_status(d, today, key),
        "date_end": d.get("certificate_date_end") or "",
        "region": d.get("region_name") or "",
        "address": d.get("address") or "",
        "lat": d.get("lat"),
        "lon": d.get("lon"),
        "image_url": d.get("image_url") or "",
    }


def qr_lookup(raw_url, items, today):
    """ҚМДБ halaldamu.kz QR сілтемесін тірі базадан тексереді -> (status, payload)."""
    from urllib.parse import parse_qs, unquote, urlparse

    raw = str(raw_url or "").strip()
    if not raw or len(raw) > 512:
        return 400, {"error": "empty_qr"}
    try:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    except ValueError:
        return 200, {"qmdb": False, "match": "none", "item": None}
    host = (parsed.hostname or "").lower().rstrip(".")
    if host != "halaldamu.kz" and not host.endswith(".halaldamu.kz"):
        return 200, {"qmdb": False, "match": "none", "item": None}

    qs = parse_qs(parsed.query)
    nums = []
    for k in ("id", "company_id", "p", "cert", "certificate"):
        for v in qs.get(k, ()):
            d = re.sub(r"\D+", "", v)
            if d:
                nums.append(d)
    segs = [unquote(s).strip() for s in parsed.path.split("/") if s.strip()]
    for seg in reversed(segs):
        if seg.isdigit():
            nums.append(seg)
        else:
            m = re.search(r"(\d{3,})", seg)
            if m:
                nums.append(m.group(1))
    num_set = set(nums)
    slugs = {re.sub(r"[^a-zа-яәғқңөұүһі0-9]+", "", s.lower()) for s in segs if len(s) >= 3 and s.lower() not in ("kk", "kz", "ru", "en", "companies", "company", "cert", "certificate", "certificates", "kassiporyndar", "mekemeler")}

    # 1) Нақты ID / source_ids бойынша
    if num_set:
        for it in items:
            key = str(it.get("k") or "")
            bare = re.sub(r"^c_", "", key)
            d = it.get("data") or {}
            sids = {str(x) for x in (d.get("source_ids") or [])}
            if bare in num_set or str(d.get("id") or "") in num_set or (sids & num_set):
                return 200, {"qmdb": True, "match": "id", "item": _qr_public(it, today)}
        # 2) Сертификат нөмірі бойынша
        for it in items:
            d = it.get("data") or {}
            cert_digits = re.sub(r"\D+", "", str(d.get("certificate") or ""))
            if cert_digits and cert_digits in num_set:
                return 200, {"qmdb": True, "match": "cert", "item": _qr_public(it, today)}

    # 3) URL slug бойынша
    if slugs:
        for it in items:
            d = it.get("data") or {}
            cand = re.sub(r"[^a-zа-яәғқңөұүһі0-9]+", "", str(d.get("slug") or "").lower())
            if cand and cand in slugs:
                return 200, {"qmdb": True, "match": "slug", "item": _qr_public(it, today)}

    return 200, {"qmdb": True, "match": "none", "item": None}


# ---------------------------------------------------------------------------
# Жақын орындар (Мекемелер): синхрондалған Gold снапшотынан, GPS бойынша.
# Телефон нөмірі ешқашан қайтарылмайды.
# ---------------------------------------------------------------------------
import collections
import math

MAX_RADIUS_KM = 3000  # картада «Бүкіл Қазақстан» таңдалуы мүмкін
MAX_PLACES = 5000   # картада қаладағы не елдегі барлық мекеме көрсетіледі


def _haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _iso_to_dmy(iso):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso or "")
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else ""


def _place_status(data, today_iso, key=""):
    end = (data.get("certificate_expires_iso") or "")[:10]
    if data.get("is_stopped"):
        return "revoked"
    if end:
        return "active" if end >= today_iso else stopped.refine("expired", key)
    return "active" if data.get("is_active_live") else "unknown"


def _place_tags(key, d):
    """Картада «суши», «донер», «торт», «шұжық» деп тағам/санат атымен іздеуге арналған қысқа кілт сөздер."""
    parts = []
    for src in (d.get("categories"), d.get("category")):
        if isinstance(src, list):
            parts.extend(str(x).strip() for x in src if x)
        elif isinstance(src, str) and src.strip():
            parts.append(src.strip())
    t_kz = (d.get("title_kz") or d.get("title") or "").strip()
    t_clean = _clean_title(t_kz)
    if t_kz and t_clean and t_kz.lower() != t_clean.lower():
        parts.append(t_kz)
    t_ru = (d.get("title_ru") or "").strip()
    if t_ru and t_ru.lower() != t_kz.lower():
        parts.append(t_ru)
    try:
        import org_catalog
        extra = org_catalog.place_tags(key)
        if extra:
            parts.append(extra)
    except Exception:
        pass
    seen, out = set(), []
    for raw in parts:
        for chunk in re.split(r"[,;/]+", raw):
            s = chunk.strip()
            low = s.lower()
            if s and low not in seen and not re.search(r"(?:\+\s?7|\b8)(?:[\s()-]*\d){10}\b", s):
                seen.add(low)
                out.append(s)
    return ", ".join(out)[:420]


def _place(it, d, status, lat, lon, dist):
    key = str(it.get("k") or "")
    row = {
        "id": key,
        "title": _clean_title(d.get("title_kz") or d.get("title") or ""),
        "image_url": d.get("image_url") or "", "address": d.get("address") or "",
        "region": d.get("region_name") or d.get("region") or "",
        "status": status,
        "date_end": _iso_to_dmy(d.get("certificate_expires_iso")),
        "lat": lat, "lon": lon, "distance_m": dist,
        # Картадағы санат батырмалары: restaurant | store | manufacturer | other.
        "category": d.get("category_type") if d.get("category_type") in ("restaurant", "store", "manufacturer") else "other",
    }
    tags = _place_tags(key, d)
    if tags:
        row["tags"] = tags
    return row


def _once(places):
    """Базада бір мекеме екі рет (қазақша және орысша мекенжаймен) жазылған болуы мүмкін: мерзімі ұзағы ғана қалады."""
    best = {}
    for i, p in enumerate(places):
        numbers = tuple(sorted(set(re.findall(r"\d+", p["address"]))))
        spot = (round(p["lat"], 3), round(p["lon"], 3)) if p["lat"] is not None else p["region"]
        key = (re.sub(r"\W+", "", p["title"].lower()), numbers, spot)
        rank = (p["status"] == "active", p["date_end"][6:] + p["date_end"][3:5] + p["date_end"][:2], "қ" in p["address"].lower())
        if key not in best or rank > best[key][0]:
            best[key] = (rank, best[key][1] if key in best else i, p)
    # Аты да, мекенжайы да сөзбе-сөз бірдей екі жазбаның нүктесі ғана басқа болса, ол да бір орын: кейін тіркелгені қалады.
    same = {}
    for rank, i, p in best.values():
        key = (re.sub(r"\W+", "", p["title"].lower()), re.sub(r"\W+", "", p["address"].lower()) or p["id"])
        rank = (*rank, int((re.search(r"\d+", p["id"]) or [0])[0]))
        if key not in same or rank > same[key][0]:
            same[key] = (rank, i, p)
    return [p for _, _, p in sorted(same.values(), key=lambda x: x[1])]


# Чаттағы «жақын жер»: баруға болатын орындар ғана. eat — тамақтану, shop — дүкен, visit — өндірістен басқасы.
KINDS = {"eat": ("restaurant",), "shop": ("store",), "visit": ("restaurant", "store", "other")}


def _spots(snapshot_items):
    """Әр мекеме, ал желі болса, оның әр филиалы бөлек орын -> [(id, дерек)]."""
    out = []
    for it in snapshot_items:
        d, k = it.get("data") or {}, str(it.get("k") or "")
        branches = [b for b in d.get("branches") or [] if isinstance(b, dict) and b.get("address")]
        for i, b in enumerate(branches):
            address = str(b["address"])
            if not geo_points.address_city(address) and b.get("city"):
                address = f"{b['city']}, {address}"
            out.append((f"{k}#{i}", {**d, "address": address, "lat": b.get("lat"), "lon": b.get("lon"), "map_link": b.get("map_link")}))
        if not branches:
            out.append((k, d))
    return out


_TABLE = {"items": None}


def table(snapshot_items):
    """Орындардың дайын кестесі: нүктесі, қаласы, атауы бір рет есептеледі, база нұсқасы ауысқанда ғана қайта құрылады."""
    global _TABLE
    if _TABLE["items"] is not snapshot_items:
        spots = _spots(snapshot_items)
        centers = geo_points.shared_centers(
            (d.get("title"), d.get("address"), d.get("map_link"), d.get("lat"), d.get("lon")) for _, d in spots)
        rows = []
        for key, d in spots:
            point, _ = geo_points.resolve(key, d.get("address"), d.get("map_link"), d.get("lat"), d.get("lon"), centers)
            approx = bool((geo_points.checked_entry(key, d.get("address")) or {}).get("approx"))
            rows.append((key, d, point, None if point else geo_points.address_city(d.get("address")), approx))
        _TABLE = {"items": snapshot_items, "rows": rows, "brands": BrandIndex([d for _, d in spots])}
    return _TABLE


def nearby(snapshot_items, lat, lon, radius_km, limit=3, today_iso="", kind="", brand="", with_stopped=False):
    """snapshot_items: sync_core.fetch_snapshot('companies')['items']. Жақыннан алысқа.

    kind берілсе, тек жарамды әрі сол түрдегі орындар; count — радиустағы толық саны (limit-ке тәуелсіз).
    brand — мекеме аталған сұрақ («Баханди сертификаты бар ма?»): тек соның орындары. Бірнеше жол болса, алдымен
    бірінші жол қаралады. Ешбір мекеме аталмаса, сүзгі қолданылмайды; жауаптағы brand — танылған атау не "".
    with_stopped — тоқтатылғандар revoked болып бөлек белгіленеді. Тек сұраған қосымшаға беріледі: ескі нұсқа бұл
    мәртебені «Халал» деп көрсететін, оған бұрынғыдай expired беріледі.
    """
    try:
        lat, lon, radius_km = float(lat), float(lon), float(radius_km)
    except (TypeError, ValueError):
        return 400, {"error": "bad_params"}
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not (0 < radius_km <= MAX_RADIUS_KM):
        return 400, {"error": "bad_params"}
    limit = max(1, min(int(limit or 3), MAX_PLACES))
    found, unplaced = [], []
    shown = ("active", "expired", "revoked") if with_stopped else ("active", "expired")
    ready = table(snapshot_items)
    named, name = None, ""
    for line in brand.splitlines():
        hits = ready["brands"].asked(line)
        if hits:
            named = {ready["rows"][n][0] for n in hits}
            name = collections.Counter(hits.values()).most_common(1)[0][0]
            break
    near_lat = radius_km / 110  # бір градус ендік ~111 км: алыстағы орынның дәл қашықтығы есептелмейді
    for key, d, point, city, approx in ready["rows"]:
        if named is not None and key not in named:
            continue
        it = {"k": key}
        if point is None:
            # Картада нүктесі жоқ, бірақ осы қаланікі: тізім мен іздеуде мекенжайымен тұрады.
            status = _place_status(d, today_iso, key if with_stopped else "")
            if city and status in shown and geo_points.km((lat, lon), geo_points.CITY_CENTERS[city]) <= radius_km:
                unplaced.append(_place(it, d, status, None, None, None))
            continue
        la, lo = point
        if abs(la - lat) > near_lat:
            continue
        dist = _haversine_m(lat, lon, la, lo)
        if dist > radius_km * 1000:
            continue
        status = _place_status(d, today_iso, key if with_stopped else "")
        if status not in shown:
            continue
        place = _place(it, d, status, la, lo, int(round(dist)))
        if approx:
            place["approx"] = True
        found.append(place)
    # Алдымен жарамдылар (қашықтық бойынша), мерзімі өткендер тек олардан кейін.
    found.sort(key=lambda x: (x["status"] != "active", x["distance_m"]))
    found = _once(found)
    if named is not None:
        found = [p for p in found if p["status"] == "active"]
    elif kind in KINDS:
        found = [p for p in found if p["status"] == "active" and p["category"] in KINDS[kind]]
    return 200, {"lat": lat, "lon": lon, "radius_km": radius_km, "count": len(found), "brand": name, "items": found[:limit],
                 "unplaced": _once(sorted(unplaced, key=lambda x: (x["status"] != "active", x["title"])))[:200]}
