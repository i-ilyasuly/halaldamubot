# -*- coding: utf-8 -*-
"""Мобильді қосымшаға арналған HTTP API (1-кезең: офлайн база синхроны).

Бот (main.telegram_webhook) өзгермейді. Бұл бөлек кіру нүктесі: `mobile_api`.
Деплой бөлек функция ретінде жасалады (Google Cloud: Antigravity аймағы).

Маршруттар (тек GET, барлығы жалпыға ашық деректер: ҚМДБ базасы):
  /v1/health
  /v1/warm   (қосымша ашылғанда: байланыс орнайды, база мен модель алдын ала дайындалады)
  /v1/sync/manifest
  /v1/sync/delta?since=N
  /v1/sync/snapshot?kind=companies|ingredients
  /v1/brands   (тауарларының бәрі бірдей расталмаған брендтер, сканерге)
  POST /v1/chat   (ЖИ агенті, mobile_chat.py)
  POST /v1/sync/refresh   (телефон көшірмесі ескірсе, жаңартады)
  POST /v1/identify   (сканер: бір тауардың суреті, mobile_identify.py)
Қосымша нұсқасын `?schema=N` не `X-App-Schema` тақырыбымен жібереді:
ескі болса, 426 (жаңартыңыз) қайтарамыз.
"""
import gzip
import json
import os
import threading

import functions_framework

import perf
import sync_core


_IMPORTS, _WARMING = threading.Lock(), threading.Lock()


def _modules():
    """Ауыр модульдер бір құлыппен, бір ретпен жүктеледі: екі ағын қатар жүктесе, жартылай жүктелген модуль көрінуі мүмкін."""
    with _IMPORTS:
        import base_pack  # noqa: F401  базаны дайын көшірмеден ашады
        import decision_engine  # noqa: F401
        import agent_core  # noqa: F401
        import mobile_chat  # noqa: F401
        import mobile_identify  # noqa: F401
        from google.genai import types  # noqa: F401
    return base_pack


def free_gemini_only():
    """Патшаның шешімі (Ш-034, 2026-12-27): қосымша ақылы Gemini-ді мүлде қолданбайды, тегіні бас тартса да."""
    os.environ["AGENT_AI_STUDIO_ONLY"] = "1"


if os.environ.get("K_SERVICE"):
    free_gemini_only()
    _modules()  # сервер қосылып жатқанда жүктеледі (~4,5 с), бірінші сұрақ мұны күтпейді; ағын БАСТАЛМАЙДЫ


def _warm(places=False):
    _modules().warm(places)


def _warm_once():
    """Жаңа серверде бірінші сұраумен қатар, артта дайындала бастайды (тек Cloud Run-да).

    Модуль жүктелгенде бастауға БОЛМАЙДЫ: gunicorn одан кейін процесті екіге бөледі (fork), ал сол сәтте жүріп жатқан
    ағын құлыптарын ұстап қалып, сервер мәңгі ілінеді (2026-12-27 солай болды).
    """
    if os.environ.get("K_SERVICE") and _WARMING.acquire(blocking=False):
        threading.Thread(target=_warm, daemon=True).start()


def _live_manifest_counts(db):
    """Жадтағы тірі кэштен (0 қосымша Firestore оқуымен) нақты сандарды жинайды."""
    import sys
    out = {}
    in_cloud = bool(os.environ.get("K_SERVICE"))
    try:
        db_core = sys.modules.get("db_core")
        if db_core is None and in_cloud:
            import db_core  # type: ignore
        if db_core is not None:
            if in_cloud and not db_core.CACHE.get("loaded"):
                db_core.load_cache()
            if db_core.CACHE.get("loaded"):
                comps = db_core.CACHE.get("companies") or []
                ings = db_core.CACHE.get("ingredients") or []
                if comps:
                    out.update(sync_core.company_stats(comps))
                if ings:
                    out["ingredients"] = len(ings)
    except Exception:
        pass
    try:
        org_catalog = sys.modules.get("org_catalog")
        if org_catalog is None and in_cloud:
            import org_catalog  # type: ignore
        if org_catalog is not None:
            if in_cloud and db is not None:
                org_catalog.ready(db)
            vis = org_catalog.visible_product_count()
            if vis > 0:
                out["products"] = vis
    except Exception:
        pass
    return out


def route(db, method, path, args, app_schema=None):
    """Таза маршрутизатор: (status, payload, cache_seconds)."""
    if method != "GET":
        return 405, {"error": "method_not_allowed"}, 0
    path = (path or "/").rstrip("/") or "/"

    if path == "/v1/health":
        return 200, {"ok": True}, 0

    if path == "/v1/search":
        import mobile_search
        status, payload = mobile_search.search(args.get("q", ""))
        return status, payload, (60 if status == 200 else 0)

    if path == "/v1/barcode" or path.startswith("/v1/barcode/"):
        import mobile_search
        code = path[len("/v1/barcode/"):] if path.startswith("/v1/barcode/") else args.get("code", "")
        status, payload = mobile_search.barcode(code)
        return status, payload, (300 if status == 200 else 0)

    if path == "/v1/barcodes":  # зерттелген штрих-кодтар пакеті (дүкен ішінде офлайн 0 мс тексеру үшін)
        import org_catalog
        from db_core import load_cache
        load_cache()
        ready = org_catalog.ready(db)
        items = org_catalog.barcode_pack() if ready else {}
        return 200, {"count": len(items), "barcodes": items}, 300

    if path == "/v1/qr":
        import datetime
        import mobile_search
        snap = sync_core.fetch_snapshot(db, "companies") or {"items": []}
        status, payload = mobile_search.qr_lookup(args.get("url", ""), snap.get("items", []), datetime.date.today().isoformat())
        return status, payload, (60 if status == 200 else 0)

    if path == "/v1/brands":  # телефон брендті өзі таныса да, қайсысына «халал» демеу керегін және қосымша алиастарын білуі үшін
        import org_catalog
        from db_core import load_cache
        load_cache()
        ready = org_catalog.ready(db)
        return 200, {
            "careful": org_catalog.careful_brands() if ready else {},
            "aliases": org_catalog.brand_aliases() if ready else {},
        }, 300

    if path == "/v1/places":
        import datetime
        import mobile_search
        try:
            import org_catalog
            org_catalog.ready(db)
        except Exception:
            pass
        snap = sync_core.fetch_snapshot(db, "companies") or {"items": []}
        today = datetime.date.today().isoformat()
        status, payload = mobile_search.nearby(
            snap.get("items", []), args.get("lat"), args.get("lon"),
            args.get("radius_km", "2"), args.get("limit", "3"), today, args.get("kind", ""), args.get("brand", "")[:400], args.get("stopped") == "1")
        return status, payload, 0

    if path == "/v1/org" or path.startswith("/v1/org/"):
        import datetime
        import org_catalog
        from db_core import load_cache
        load_cache()
        org_catalog.ready(db)
        raw_id = path[len("/v1/org/"):] if path.startswith("/v1/org/") else args.get("id", "")
        lang = "ru" if args.get("lang") == "ru" else "kz"
        snap = sync_core.fetch_snapshot(db, "companies") or {"items": []}
        status, payload = org_catalog.org_detail(
            db, raw_id, lang=lang, today=datetime.date.today().isoformat(),
            snapshot_items=snap.get("items", []), requested_city=args.get("city", ""),
        )
        return status, payload, (120 if status == 200 else 0)

    if path == "/v1/auth/config":
        import mobile_auth
        status, payload = mobile_auth.handle_config()
        return status, payload, 300

    if path == "/v1/app/version":
        import app_version
        payload = app_version.check_version(
            db,
            platform=args.get("platform", "android"),
            build=args.get("build", "0"),
            current_version=args.get("version", ""),
            lang=args.get("lang", "kz"),
        )
        return 200, payload, 60

    if path == "/v1/chat/tips":
        import chat_tips
        payload = chat_tips.get_tips(
            db,
            lang=args.get("lang", "kz"),
            city=args.get("city", ""),
        )
        return 200, payload, 300

    if path == "/v1/products/similar":
        pid = str(args.get("product_id") or args.get("id") or "").strip()
        if not pid:
            return 400, {"error": "missing_product_id"}, 0
        city = str(args.get("city") or "").strip()
        try:
            limit = max(1, min(12, int(args.get("limit", "6"))))
        except (TypeError, ValueError):
            limit = 6
        import semantic_index
        res = semantic_index.find_similar_products(pid, city=city, limit=limit, db=db)
        return 200, res, 60

    if not path.startswith("/v1/sync/"):
        return 404, {"error": "not_found"}, 0

    if app_schema is not None and app_schema < sync_core.MIN_APP_SCHEMA:
        return 426, {"error": "update_required", "min_app_schema": sync_core.MIN_APP_SCHEMA}, 0

    if path == "/v1/sync/manifest":
        return 200, sync_core.build_manifest(sync_core.fetch_meta(db), _live_manifest_counts(db)), 60

    if path == "/v1/sync/delta":
        try:
            since = int(args.get("since", "0"))
        except (TypeError, ValueError):
            return 400, {"error": "bad_since"}, 0
        if since < 0:
            return 400, {"error": "bad_since"}, 0
        return 200, sync_core.fetch_delta(db, since), 0

    if path == "/v1/sync/snapshot":
        snap = sync_core.fetch_snapshot(db, args.get("kind", ""))
        if snap is None:
            return 400, {"error": "bad_kind"}, 0
        return 200, snap, 300

    return 404, {"error": "not_found"}, 0


def _parse_schema(request):
    raw = request.headers.get("X-App-Schema") or request.args.get("schema")
    try:
        return int(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


def _cors_headers(request):
    """Веб-қосымша (Expo web preview) браузерден CORS кедергісіз сұрау жіберуі үшін."""
    origin = (request.headers.get("Origin") or "").strip()
    return {
        "Access-Control-Allow-Origin": origin or "*",
        "Access-Control-Allow-Methods": "GET, POST, PATCH, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization, X-App-Schema, X-App-Install",
        "Access-Control-Expose-Headers": "Content-Type",
        "Access-Control-Max-Age": "86400",
        "Vary": "Origin",
    }


@functions_framework.http
def mobile_api(request):
    cors = _cors_headers(request)
    if request.method == "OPTIONS":
        return "", 204, cors
    _warm_once()
    req_path = (request.path or "/").rstrip("/") or "/"
    if request.method == "GET" and req_path == "/v1/health":
        return json.dumps({"ok": True}), 200, {**cors, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
    _modules()
    from db_core import db  # кеш жүктелмейді, тек клиент
    perf.SERVED[0] += 1
    ip = (request.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
    if request.method == "GET" and req_path == "/v1/warm":
        _warm(places=True)
        status, payload, cache_s = 200, {"ok": True}, 0
    elif request.method == "POST" and req_path == "/v1/sync/refresh":
        # Ашық, бірақ қауіпсіз: көшірме 20 сағаттан ескірмесе, ештеңе істемейді.
        status, payload, cache_s = 200, sync_core.refresh_if_stale(db), 0
        try:
            import chat_tips
            # Cloud Run-да фондық ағын жауаптан кейін бірден қатырылады; сұрау ішінде орындау күніне 1 рет қана ~2 с алады.
            chat_tips.refresh_if_stale(db, background=False)
        except Exception:
            pass
    elif request.method == "POST" and req_path == "/v1/admin/semantic-sync":
        import hmac
        want_key = (os.environ.get("INTAKE_ADMIN_KEY") or "").strip()
        got_key = (request.headers.get("X-Intake-Admin-Key") or "").strip()
        if not want_key or not hmac.compare_digest(want_key.encode(), got_key.encode()):
            status, payload, cache_s = 401, {"error": "unauthorized"}, 0
        else:
            import semantic_index
            try:
                status, payload, cache_s = 200, semantic_index.sync_live_index(db), 0
            except Exception as e:
                print(f"[mobile_api] semantic-sync error: {type(e).__name__}: {str(e)[:200]}")
                status, payload, cache_s = 500, {"ok": False, "error": type(e).__name__}, 0
    elif request.method == "POST" and req_path == "/v1/chat":
        import mobile_auth
        import mobile_chat
        # Cloud Run алдындағы прокси нақты клиент IP-ін тізімнің соңына қосады.
        data = request.get_json(silent=True)
        install_id = request.headers.get("X-App-Install", "")
        auth_user_id = ""
        auth_header = request.headers.get("Authorization", "")
        if auth_header:
            try:
                auth_user_id = mobile_auth.authenticate_uid(db, auth_header)
            except Exception as e:
                print(f"[mobile_api] chat auth check error: {type(e).__name__}")
        if isinstance(data, dict) and data.get("stream"):
            trace = perf.open_trace(data)
            status, payload = mobile_chat.handle_stream(db, data, install_id, ip, trace=trace, auth_user_id=auth_user_id)
            if status == 200:
                return payload, 200, {**cors, "Content-Type": "application/x-ndjson; charset=utf-8",
                                      "Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        else:
            status, payload = mobile_chat.handle(db, data, install_id, ip, auth_user_id=auth_user_id)
        cache_s = 0
    elif request.method == "POST" and req_path == "/v1/feedback":
        import mobile_auth
        import mobile_chat
        install_id = request.headers.get("X-App-Install", "")
        auth_user_id = ""
        auth_header = request.headers.get("Authorization", "")
        if auth_header:
            try:
                auth_user_id = mobile_auth.authenticate_uid(db, auth_header)
            except Exception as e:
                print(f"[mobile_api] feedback auth check error: {type(e).__name__}")
        status, payload = mobile_chat.handle_feedback(
            db, request.get_json(silent=True), install_id=install_id, ip=ip, auth_user_id=auth_user_id
        )
        cache_s = 0
    elif request.method == "POST" and req_path == "/v1/identify":
        import mobile_identify
        status, payload = mobile_identify.handle(db, request.get_json(silent=True), request.headers.get("X-App-Install", ""), ip)
        cache_s = 0
    elif req_path == "/v1/auth/google" and request.method == "POST":
        import mobile_auth
        status, payload = mobile_auth.handle_google(db, request.get_json(silent=True), ip)
        cache_s = 0
    elif req_path == "/v1/auth/telegram/oidc" and request.method == "POST":
        import mobile_auth
        status, payload = mobile_auth.handle_telegram_oidc(db, request.get_json(silent=True), ip)
        cache_s = 0
    elif req_path == "/v1/auth/telegram/link" and request.method == "POST":
        import mobile_auth
        status, payload = mobile_auth.handle_telegram_link_start(db, ip)
        cache_s = 0
    elif req_path == "/v1/auth/telegram/link/poll" and request.method == "POST":
        import mobile_auth
        status, payload = mobile_auth.handle_telegram_link_poll(db, request.get_json(silent=True), ip)
        cache_s = 0
    elif req_path == "/v1/auth/refresh" and request.method == "POST":
        import mobile_auth
        status, payload = mobile_auth.handle_refresh(db, request.get_json(silent=True))
        cache_s = 0
    elif req_path == "/v1/auth/logout" and request.method == "POST":
        import mobile_auth
        status, payload = mobile_auth.handle_logout(db, request.get_json(silent=True))
        cache_s = 0
    elif req_path == "/v1/auth/me" and request.method == "GET":
        import mobile_auth
        status, payload = mobile_auth.handle_me_get(db, request.headers.get("Authorization", ""))
        cache_s = 0
    elif req_path == "/v1/auth/me" and request.method == "PATCH":
        import mobile_auth
        status, payload = mobile_auth.handle_me_patch(db, request.headers.get("Authorization", ""), request.get_json(silent=True))
        cache_s = 0
    else:
        status, payload, cache_s = route(
            db, request.method, request.path, request.args, _parse_schema(request))
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {**cors, "Content-Type": "application/json; charset=utf-8",
               "Cache-Control": f"public, max-age={cache_s}" if cache_s else "no-store"}
    if "gzip" in (request.headers.get("Accept-Encoding") or "") and len(body) > 1024:
        body = gzip.compress(body)
        headers["Content-Encoding"] = "gzip"
    return body, status, headers
