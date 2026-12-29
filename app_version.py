# -*- coding: utf-8 -*-
"""«Halal ma?» мобильді қосымшасының нұсқасын тексеру және жаңарту мәтінін беру.

Firestore құжаты: `app_config/mobile_release` (бір құжат, жадта 5 минут кэштеледі).
Құжат жоқ не бос болса — қауіпсіз `mode: "ok"` қайтарады (қосымша бұғатталмайды).
"""
from datetime import datetime, timezone
import threading
import time


COLLECTION = "app_config"
DOCUMENT = "mobile_release"
CACHE_TTL_S = 300
MAX_ITEMS = 5

ALLOWED_PLATFORMS = ("android", "ios")
ALLOWED_TINTS = ("green", "blue", "amber", "violet", "teal", "orange", "red", "pink", "slate")
ALLOWED_ICONS = (
    "scanner", "map", "shield", "spark", "bolt", "palette", "chat",
    "database", "store", "bell", "gift", "book", "check", "download",
    "refresh", "info", "snow", "globe", "eye", "box", "clock",
)

DEFAULT_URLS = {
    "android": "https://play.google.com/store/apps/details?id=kz.halaldamu.app",
    "ios": "",
}

_LOCK = threading.Lock()
_CACHE = {"ts": 0.0, "data": None, "loaded": False}


def clear_cache():
    """Кэшті тазалау (тесттер мен шұғыл жаңарту үшін)."""
    with _LOCK:
        _CACHE["ts"] = 0.0
        _CACHE["data"] = None
        _CACHE["loaded"] = False


def _now_utc():
    return datetime.now(timezone.utc)


def _parse_iso_utc(raw):
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _parse_int(raw, default=0):
    try:
        v = int(raw)
        return v if v >= 0 else default
    except (TypeError, ValueError):
        return default


def _norm_lang(raw):
    s = str(raw or "").strip().lower()
    return "ru" if s.startswith("ru") else "kz"


def _norm_platform(raw):
    s = str(raw or "").strip().lower()
    return s if s in ALLOWED_PLATFORMS else "android"


def _fetch_config(db, force_refresh=False):
    if db is None:
        return None
    now_mono = time.monotonic()
    with _LOCK:
        if not force_refresh and _CACHE["loaded"] and (now_mono - _CACHE["ts"]) < CACHE_TTL_S:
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


def _pick_text(obj, base_key, lang):
    if not isinstance(obj, dict):
        return ""
    primary = obj.get(f"{base_key}_{lang}")
    if isinstance(primary, str) and primary.strip():
        return primary.strip()
    fallback_lang = "kz" if lang == "ru" else "ru"
    secondary = obj.get(f"{base_key}_{fallback_lang}")
    if isinstance(secondary, str) and secondary.strip():
        return secondary.strip()
    plain = obj.get(base_key)
    return plain.strip() if isinstance(plain, str) else ""


def _collect_release_notes(releases, current_build, target_build, lang):
    """Егер пайдаланушы бірнеше нұсқаны өткізіп алса, аралық нұсқалардың басты жаңалықтарын біріктіреді."""
    if not isinstance(releases, list):
        return "", "", []
    matched = []
    for rel in releases:
        if not isinstance(rel, dict):
            continue
        rb = _parse_int(rel.get("build"), 0)
        if rb <= 0:
            continue
        if current_build < rb <= target_build:
            matched.append((rb, rel))
    # Егер нақты аралық табылмаса (мысалы current_build=0), соңғы target_build релізін аламыз.
    if not matched:
        for rel in releases:
            if isinstance(rel, dict) and _parse_int(rel.get("build"), 0) == target_build:
                matched.append((target_build, rel))
                break
    matched.sort(key=lambda pair: pair[0], reverse=True)
    if not matched:
        return "", "", []

    newest = matched[0][1]
    title = _pick_text(newest, "title", lang)
    subtitle = _pick_text(newest, "subtitle", lang)

    items = []
    seen_titles = set()
    for _, rel in matched:
        raw_items = rel.get("items")
        if not isinstance(raw_items, list):
            continue
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            item_title = _pick_text(entry, "title", lang)
            item_desc = _pick_text(entry, "desc", lang)
            if not item_title:
                continue
            key = item_title.lower()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            icon = str(entry.get("icon") or "spark").strip().lower()
            if icon not in ALLOWED_ICONS:
                icon = "spark"
            tint = str(entry.get("tint") or "green").strip().lower()
            if tint not in ALLOWED_TINTS:
                tint = "green"
            items.append({
                "icon": icon,
                "tint": tint,
                "title": item_title,
                "desc": item_desc,
            })
            if len(items) >= MAX_ITEMS:
                return title, subtitle, items
    return title, subtitle, items


def evaluate_release(cfg, platform, build, current_version="", lang="kz", now=None):
    """Таза логика: Firestore конфигурациясы мен клиент нұсқасынан жауап құрайды."""
    plat = _norm_platform(platform)
    lng = _norm_lang(lang)
    cur_build = _parse_int(build, 0)
    cur_ver = str(current_version or "").strip()[:32]
    now_dt = now or _now_utc()
    checked_at = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    base_ok = {
        "mode": "ok",
        "platform": plat,
        "current_build": cur_build,
        "current_version": cur_ver,
        "min_build": 0,
        "latest_build": cur_build,
        "latest_version": cur_ver,
        "size_mb": None,
        "update_url": DEFAULT_URLS.get(plat, ""),
        "title": "",
        "subtitle": "",
        "items": [],
        "checked_at": checked_at,
    }
    if not isinstance(cfg, dict):
        return base_ok

    plat_cfg = cfg.get(plat)
    if not isinstance(plat_cfg, dict):
        return base_ok

    latest_build = _parse_int(plat_cfg.get("latest_build"), 0)
    configured_min = _parse_int(plat_cfg.get("min_build"), 0)
    prev_min = _parse_int(plat_cfg.get("prev_min_build"), 0)
    effective_dt = _parse_iso_utc(plat_cfg.get("effective_at"))

    # Дүкенге таралу қорғанысы: effective_at уақыты әлі жетпесе, міндетті бұғаттау іске қосылмайды.
    if effective_dt is not None and now_dt < effective_dt:
        active_min = min(prev_min, configured_min)
    else:
        active_min = configured_min

    if latest_build < active_min:
        latest_build = active_min

    latest_version = str(plat_cfg.get("latest_version") or "").strip()[:32]
    raw_size = plat_cfg.get("size_mb")
    size_mb = _parse_int(raw_size, 0) or None
    update_url = str(plat_cfg.get("update_url") or DEFAULT_URLS.get(plat, "")).strip()

    if cur_build <= 0:
        # Build саны жіберілмесе (ескі клиент не тест), қауіпсіз түрде бұғаттамаймыз.
        mode = "ok"
    elif cur_build < active_min:
        mode = "force"
    elif cur_build < latest_build:
        mode = "soft"
    else:
        mode = "ok"

    title, subtitle, items = ("", "", [])
    if mode in ("force", "soft"):
        title, subtitle, items = _collect_release_notes(cfg.get("releases"), cur_build, latest_build, lng)

    return {
        "mode": mode,
        "platform": plat,
        "current_build": cur_build,
        "current_version": cur_ver,
        "min_build": active_min,
        "latest_build": latest_build,
        "latest_version": latest_version,
        "size_mb": size_mb,
        "update_url": update_url,
        "title": title,
        "subtitle": subtitle,
        "items": items,
        "checked_at": checked_at,
    }


def check_version(db, platform, build, current_version="", lang="kz", now=None):
    """Firestore-дан оқып, клиентке дайын жаңарту жауабын қайтарады."""
    cfg = _fetch_config(db)
    return evaluate_release(cfg, platform, build, current_version=current_version, lang=lang, now=now)


def validate_release_config(cfg):
    """Firestore-ға жазар алдында релиз конфигурациясын тексереді. Қателер тізімін қайтарады."""
    errors = []
    if not isinstance(cfg, dict):
        return ["Конфигурация JSON нысаны болуы тиіс"]
    has_platform = False
    for plat in ALLOWED_PLATFORMS:
        if plat not in cfg:
            continue
        has_platform = True
        p = cfg[plat]
        if not isinstance(p, dict):
            errors.append(f"{plat}: нысан болуы тиіс")
            continue
        min_b = _parse_int(p.get("min_build"), -1)
        lat_b = _parse_int(p.get("latest_build"), -1)
        if min_b < 0 or lat_b < 0:
            errors.append(f"{plat}: min_build және latest_build теріс емес бүтін сан болуы тиіс")
        elif min_b > lat_b:
            errors.append(f"{plat}: min_build ({min_b}) latest_build-тен ({lat_b}) үлкен болмауы тиіс")
        if p.get("effective_at") and _parse_iso_utc(p.get("effective_at")) is None:
            errors.append(f"{plat}: effective_at дұрыс ISO-8601 UTC уақыты болуы тиіс")
        url = str(p.get("update_url") or "").strip()
        if url and not (url.startswith("https://") or url.startswith("market://") or url.startswith("itms-apps://")):
            errors.append(f"{plat}: update_url https://, market:// не itms-apps:// деп басталуы тиіс")
    if not has_platform:
        errors.append("Кемінде android не ios бөлімі болуы тиіс")

    releases = cfg.get("releases")
    if releases is not None:
        if not isinstance(releases, list):
            errors.append("releases тізім болуы тиіс")
        else:
            for idx, rel in enumerate(releases):
                if not isinstance(rel, dict):
                    errors.append(f"releases[{idx}]: нысан болуы тиіс")
                    continue
                if _parse_int(rel.get("build"), 0) <= 0:
                    errors.append(f"releases[{idx}]: build > 0 болуы тиіс")
                items = rel.get("items") or []
                if not isinstance(items, list):
                    errors.append(f"releases[{idx}].items: тізім болуы тиіс")
                    continue
                for j, it in enumerate(items):
                    if not isinstance(it, dict):
                        errors.append(f"releases[{idx}].items[{j}]: нысан болуы тиіс")
                        continue
                    if it.get("icon") not in ALLOWED_ICONS:
                        errors.append(f"releases[{idx}].items[{j}]: белгісіз icon '{it.get('icon')}'")
                    if it.get("tint") not in ALLOWED_TINTS:
                        errors.append(f"releases[{idx}].items[{j}]: белгісіз tint '{it.get('tint')}'")
                    if not str(it.get("title_kz") or "").strip() or not str(it.get("title_ru") or "").strip():
                        errors.append(f"releases[{idx}].items[{j}]: title_kz және title_ru екеуі де міндетті")
    return errors
