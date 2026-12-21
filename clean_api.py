"""
clean_api.py — Өзіміздің таза, жылдам (<50мс) Halal Damu HTTP JSON API-і (`/api/v1/*`).
Болашақ мобильді қосымша, веб және бот үшін біріктірілген Gold базасынан:
  - GET /api/v1/meta
  - GET /api/v1/companies (?q=&city=&status=&category_type=&has_coords=&lat=&lon=&radius_km=&limit=&offset=)
  - GET /api/v1/companies/<id>
  - GET /api/v1/ingredients (?q=&status=&limit=&offset=)
"""

import json
import math
import re
from db_core import CACHE, load_cache
from data_enrichment import (
    normalize_company_silver,
    normalize_ingredient_silver,
    compute_live_status,
)

_API_HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Cache-Control": "public, max-age=300",
}


def _json_response(payload: dict, status_code: int = 200):
    body = json.dumps(payload, ensure_ascii=False)
    return body, status_code, dict(_API_HEADERS)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _serialize_company_public(doc: dict, distance_km: float = None) -> dict:
    """
    Gold немесе шикі құжатты таза, бірыңғай API форматына айналдырады.
    Бос өрістер, шикі HTML, '*' жұлдызшалары және телефон нөмірі көрсетілмейді.
    """
    if doc.get("type") == "company" and "certificate_expires_iso" in doc:
        s = doc
        raw_like = {"certificate_status": s.get("status"), "is_stopped": s.get("status") == "revoked"}
        status_live, is_active = compute_live_status(raw_like, str(s.get("certificate_expires_iso") or ""))
    else:
        s = normalize_company_silver(doc, doc_id=str(doc.get("id") or ""))
        status_live, is_active = s["status"], s["is_active_live"]

    out = {
        "id": str(s.get("id") or ""),
        "source_ids": list(s.get("source_ids") or ([str(s.get("id"))] if s.get("id") else [])),
        "title": s.get("title") or "",
        "legal_name": s.get("legal_name") or "",
        "brand_group_id": s.get("brand_group_id") or "",
        "status": status_live,
        "is_active": bool(is_active),
        "certificate": {
            "issued_at": s.get("certificate_issued_iso") or "",
            "expires_at": s.get("certificate_expires_iso") or "",
            "display_end": s.get("certificate_date_end") or "",
        },
        "category_type": s.get("category_type") or "other",
        "categories": list(s.get("category_names") or []),
        "region": s.get("region_name") or "",
        "cities": list(s.get("cities") or []),
        "address": s.get("address") or "",
    }
    if s.get("title_kz"):
        out["title_kz"] = s["title_kz"]
    if s.get("title_ru"):
        out["title_ru"] = s["title_ru"]
    if s.get("branches_by_city"):
        out["branches_by_city"] = dict(s["branches_by_city"])
    if s.get("branches"):
        out["branches"] = list(s["branches"])
        out["branch_count"] = len(s["branches"])
    if s.get("map_link"):
        out["map_link"] = s["map_link"]
    if s.get("map_link_source"):
        out["map_link_source"] = s["map_link_source"]
    if s.get("lat") is not None and s.get("lon") is not None:
        out["lat"] = float(s["lat"])
        out["lon"] = float(s["lon"])
    if s.get("image_url"):
        out["image_url"] = s["image_url"]
    if s.get("desc_clean"):
        out["description"] = s["desc_clean"]
    if s.get("overrides"):
        out["extra"] = dict(s["overrides"])
    if distance_km is not None:
        out["distance_km"] = round(float(distance_km), 2)
    return out


def _serialize_ingredient_public(doc: dict) -> dict:
    if doc.get("type") == "ingredient" and "status_code" in doc:
        s = doc
    else:
        s = normalize_ingredient_silver(doc, doc_id=str(doc.get("id") or ""))
    out = {
        "id": str(s.get("id") or ""),
        "code": s.get("code") or s.get("title") or "",
        "name": s.get("name") or "",
        "category": s.get("category") or "",
        "status": s.get("status_code") or "suspicious",
        "status_kz": s.get("status_kz") or "Күмәнді",
    }
    if s.get("desc_clean"):
        out["description"] = s["desc_clean"]
    return out


def _safe_int(val, default: int, lo: int, hi: int) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _safe_float(val):
    try:
        if val is None or str(val).strip() == "":
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


def _matches_city(pub: dict, city_query: str) -> bool:
    if not city_query:
        return True
    try:
        from search_logic import extract_city_from_text
        cname, stems = extract_city_from_text(city_query)
    except Exception:
        cname, stems = None, None

    if cname and cname in (pub.get("cities") or []):
        return True
    hay = " ".join([
        pub.get("region") or "",
        pub.get("address") or "",
        " ".join(pub.get("cities") or []),
    ]).lower()
    if stems:
        return any(st in hay for st in stems)
    return city_query.strip().lower() in hay


def handle_clean_api_request(request):
    """
    `/api/v1/*` HTTP сұрауларын өңдейді.
    Егер жол `/api/v1/`-ден басталмаса None қайтарады.
    """
    path = (getattr(request, "path", "") or "").rstrip("/")
    if not path.startswith("/api/v1"):
        return None

    if request.method == "OPTIONS":
        return "", 204, dict(_API_HEADERS)
    if request.method != "GET":
        return _json_response({"ok": False, "error": "Тек GET сұрауларына рұқсат етілген."}, 405)

    load_cache()
    args = getattr(request, "args", None) or {}

    # ── 1. GET /api/v1/meta ──────────────────────────────────────────────────
    if path in ("/api/v1", "/api/v1/meta"):
        comps = [_serialize_company_public(c) for c in CACHE.get("companies") or [] if not c.get("is_archived")]
        active_cnt = sum(1 for c in comps if c["is_active"])
        coords_cnt = sum(1 for c in comps if c.get("lat") is not None and c.get("lon") is not None)
        map_link_cnt = sum(1 for c in comps if c.get("map_link"))
        multi_br_cnt = sum(1 for c in comps if c.get("branches"))
        total_br_cnt = sum(len(c.get("branches") or []) for c in comps)
        br_coords_cnt = sum(
            1 for c in comps for b in (c.get("branches") or [])
            if b.get("lat") is not None and b.get("lon") is not None
        )
        cat_types = {}
        cities_set = set()
        for c in comps:
            ct = c.get("category_type") or "other"
            cat_types[ct] = cat_types.get(ct, 0) + 1
            for cty in c.get("cities") or []:
                cities_set.add(cty)
        loaded_at = CACHE.get("loaded_at")
        return _json_response({
            "ok": True,
            "api_version": "1.0",
            "data_source": CACHE.get("source", "raw"),
            "cache_loaded_at": loaded_at.isoformat() if loaded_at else None,
            "total_companies": len(comps),
            "active_companies": active_cnt,
            "expired_or_other_companies": len(comps) - active_cnt,
            "with_coords": coords_cnt,
            "with_map_link": map_link_cnt,
            "multi_branch_companies": multi_br_cnt,
            "total_branches": total_br_cnt,
            "branches_with_coords": br_coords_cnt,
            "total_ingredients": len(CACHE.get("ingredients") or []),
            "category_types": cat_types,
            "cities": sorted(cities_set),
            "endpoints": [
                "/api/v1/meta",
                "/api/v1/companies",
                "/api/v1/companies/<id>",
                "/api/v1/ingredients",
                "/api/v1/categories",
                "/api/v1/violators",
            ],
        })

    # ── 2. GET /api/v1/companies/<id> ────────────────────────────────────────
    m_comp_id = re.fullmatch(r"/api/v1/companies/([^/]+)", path)
    if m_comp_id:
        target_id = m_comp_id.group(1).strip()
        hit = (CACHE.get("companies_by_id") or {}).get(target_id)
        if hit is None:
            for c in CACHE.get("companies") or []:
                if str(c.get("id")) == target_id or target_id in [str(x) for x in (c.get("source_ids") or [])]:
                    hit = c
                    break
        if hit is None or hit.get("is_archived"):
            return _json_response({"ok": False, "error": "Мекеме табылмады.", "id": target_id}, 404)
        return _json_response({"ok": True, "item": _serialize_company_public(hit)})

    # ── 3. GET /api/v1/companies ─────────────────────────────────────────────
    if path == "/api/v1/companies":
        q = str(args.get("q") or "").strip().lower()
        city = str(args.get("city") or "").strip()
        status_f = str(args.get("status") or "all").strip().lower()
        cat_type_f = str(args.get("category_type") or "").strip().lower()
        has_coords = str(args.get("has_coords") or "").strip().lower() in ("1", "true", "yes")
        expand_branches = str(args.get("expand_branches") or "").strip().lower() in ("1", "true", "yes")
        u_lat = _safe_float(args.get("lat"))
        u_lon = _safe_float(args.get("lon"))
        radius_km = _safe_float(args.get("radius_km")) or 10.0
        limit = _safe_int(args.get("limit"), default=50, lo=1, hi=500)
        offset = _safe_int(args.get("offset"), default=0, lo=0, hi=50000)

        results = []
        for raw_c in CACHE.get("companies") or []:
            if raw_c.get("is_archived"):
                continue
            pub = _serialize_company_public(raw_c)
            if status_f != "all" and pub["status"] != status_f:
                continue
            if cat_type_f and pub["category_type"] != cat_type_f:
                continue

            if expand_branches and pub.get("branches"):
                # Әр филиалды жеке карта нүктесі ретінде кеңейтіп береміз (parent_company_id сақталады!)
                for b_idx, br in enumerate(pub["branches"], start=1):
                    b_entry = {
                        "id": f"{pub['id']}#b{b_idx}",
                        "parent_company_id": pub["id"],
                        "branch_index": b_idx,
                        "title": pub["title"],
                        "legal_name": pub["legal_name"],
                        "brand_group_id": pub["brand_group_id"],
                        "status": pub["status"],
                        "is_active": pub["is_active"],
                        "certificate": pub["certificate"],
                        "category_type": pub["category_type"],
                        "categories": pub["categories"],
                        "region": br.get("city") or pub["region"],
                        "cities": [br.get("city")] if br.get("city") else pub["cities"],
                        "address": br.get("address") or pub["address"],
                        "map_link": br.get("map_link") or pub.get("map_link", ""),
                    }
                    if pub.get("image_url"):
                        b_entry["image_url"] = pub["image_url"]
                    if br.get("lat") is not None and br.get("lon") is not None:
                        b_entry["lat"] = float(br["lat"])
                        b_entry["lon"] = float(br["lon"])
                    if has_coords and (b_entry.get("lat") is None or b_entry.get("lon") is None):
                        continue
                    if city and not _matches_city(b_entry, city):
                        continue
                    if q:
                        blob = f"{b_entry['title']} {b_entry['legal_name']} {b_entry['brand_group_id']} {b_entry['address']} {' '.join(b_entry['categories'])}".lower()
                        if q not in blob:
                            continue
                    if u_lat is not None and u_lon is not None:
                        if b_entry.get("lat") is None or b_entry.get("lon") is None:
                            continue
                        d_km = _haversine_km(u_lat, u_lon, b_entry["lat"], b_entry["lon"])
                        if d_km > radius_km:
                            continue
                        b_entry["distance_km"] = round(d_km, 2)
                    results.append(b_entry)
                continue

            if has_coords and (pub.get("lat") is None or pub.get("lon") is None):
                continue
            if city and not _matches_city(pub, city):
                continue
            if q:
                blob = " ".join([
                    pub.get("title") or "",
                    pub.get("title_kz") or "",
                    pub.get("title_ru") or "",
                    pub.get("legal_name") or "",
                    pub.get("brand_group_id") or "",
                    pub.get("address") or "",
                    " ".join(pub.get("categories") or []),
                ]).lower()
                if q not in blob:
                    continue
            if u_lat is not None and u_lon is not None:
                best_d = None
                nearest_br = None
                if pub.get("lat") is not None and pub.get("lon") is not None:
                    best_d = _haversine_km(u_lat, u_lon, pub["lat"], pub["lon"])
                for br in pub.get("branches") or []:
                    if br.get("lat") is not None and br.get("lon") is not None:
                        bd = _haversine_km(u_lat, u_lon, float(br["lat"]), float(br["lon"]))
                        if best_d is None or bd < best_d:
                            best_d = bd
                            nearest_br = br
                if best_d is None or best_d > radius_km:
                    continue
                pub["distance_km"] = round(best_d, 2)
                if nearest_br:
                    pub["nearest_branch"] = nearest_br
            results.append(pub)

        if u_lat is not None and u_lon is not None:
            results.sort(key=lambda x: (not x["is_active"], x.get("distance_km", 9999.0)))
        else:
            results.sort(key=lambda x: (not x["is_active"], (x.get("title") or "").lower()))

        total = len(results)
        page_items = results[offset : offset + limit]
        return _json_response({
            "ok": True,
            "data_source": CACHE.get("source", "raw"),
            "expand_branches": expand_branches,
            "total": total,
            "count": len(page_items),
            "offset": offset,
            "limit": limit,
            "items": page_items,
        })

    # ── 4. GET /api/v1/ingredients ───────────────────────────────────────────
    if path == "/api/v1/ingredients":
        q_raw = str(args.get("q") or "").strip()
        q_norm = re.sub(r"^[ЕеEe]\s*-?\s*", "e", q_raw).lower()
        status_f = str(args.get("status") or "all").strip().lower()
        limit = _safe_int(args.get("limit"), default=250, lo=1, hi=500)
        offset = _safe_int(args.get("offset"), default=0, lo=0, hi=50000)

        results = []
        for raw_i in CACHE.get("ingredients") or []:
            pub = _serialize_ingredient_public(raw_i)
            if status_f != "all" and pub["status"] != status_f:
                continue
            if q_norm:
                blob = " ".join([
                    pub.get("code") or "",
                    pub.get("name") or "",
                    pub.get("category") or "",
                    pub.get("description") or "",
                ]).lower()
                if q_norm not in blob and q_raw.lower() not in blob:
                    continue
            results.append(pub)

        total = len(results)
        page_items = results[offset : offset + limit]
        return _json_response({
            "ok": True,
            "data_source": CACHE.get("source", "raw"),
            "total": total,
            "count": len(page_items),
            "offset": offset,
            "limit": limit,
            "items": page_items,
        })

    # ── 5. GET /api/v1/categories ────────────────────────────────────────────
    if path == "/api/v1/categories":
        type_labels = {
            "restaurant": ("Тамақтану орындары", "Общественное питание"),
            "manufacturer": ("Өндірушілер", "Производители"),
            "store": ("Дүкендер мен сауда орындары", "Магазины и торговые точки"),
            "other": ("Басқа мекемелер", "Прочие заведения"),
        }
        type_stats = {k: {"total": 0, "active": 0} for k in type_labels}
        cat_stats = {}
        for raw_c in CACHE.get("companies") or []:
            if raw_c.get("is_archived"):
                continue
            pub = _serialize_company_public(raw_c)
            ct = pub.get("category_type") or "other"
            if ct not in type_stats:
                ct = "other"
            type_stats[ct]["total"] += 1
            if pub["is_active"]:
                type_stats[ct]["active"] += 1
            for cname in pub.get("categories") or []:
                c_clean = str(cname or "").strip()
                if not c_clean:
                    continue
                entry = cat_stats.setdefault(c_clean, {"name": c_clean, "total": 0, "active": 0})
                entry["total"] += 1
                if pub["is_active"]:
                    entry["active"] += 1

        category_types_out = [
            {
                "key": k,
                "label_kz": type_labels[k][0],
                "label_ru": type_labels[k][1],
                "total": type_stats[k]["total"],
                "active": type_stats[k]["active"],
            }
            for k in ("restaurant", "manufacturer", "store", "other")
        ]
        categories_out = sorted(cat_stats.values(), key=lambda x: (-x["active"], -x["total"], x["name"]))
        return _json_response({
            "ok": True,
            "data_source": CACHE.get("source", "raw"),
            "category_types": category_types_out,
            "total_categories": len(categories_out),
            "categories": categories_out,
        })

    # ── 6. GET /api/v1/violators ─────────────────────────────────────────────
    if path == "/api/v1/violators":
        q = str(args.get("q") or "").strip().lower()
        limit = _safe_int(args.get("limit"), default=100, lo=1, hi=500)
        offset = _safe_int(args.get("offset"), default=0, lo=0, hi=50000)
        try:
            from db_core import _get_violators_rows
            raw_rows = _get_violators_rows() or []
        except Exception as e:
            print(f"[clean_api] violators load error: {e}")
            raw_rows = []

        results = []
        for row in raw_rows:
            if not isinstance(row, dict):
                continue
            brand = str(row.get("brand_name") or "").strip()
            if not brand:
                continue
            confirmed_at = str(row.get("confirmed_at") or "").strip()
            reason = str(row.get("reason") or row.get("description") or "").strip()
            if q and q not in brand.lower() and q not in reason.lower():
                continue
            item = {
                "brand_name": brand,
                "confirmed_at": confirmed_at,
                "status": "blacklisted",
            }
            if reason:
                item["reason"] = reason
            results.append(item)

        results.sort(key=lambda x: (x.get("confirmed_at") or "", x.get("brand_name") or ""), reverse=True)
        total = len(results)
        page_items = results[offset : offset + limit]
        return _json_response({
            "ok": True,
            "total": total,
            "count": len(page_items),
            "offset": offset,
            "limit": limit,
            "items": page_items,
        })

    return _json_response({"ok": False, "error": "Белгісіз API жолы.", "path": path}, 404)
