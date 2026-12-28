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
  /v1/brand?id=N   (зерттелген мекеме болса, тауарларының мәртебесі бірдей ме)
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

    if path == "/v1/brand":  # сканер брендті өзі таныса: оның тауарларының бәрі бірдей ме
        import org_catalog
        from db_core import load_cache
        found = None
        if args.get("id") and org_catalog.ready(db):
            load_cache()
            found = org_catalog.brand_check(str(args.get("id"))[:40])
        return 200, {"brand": found}, 300

    if path == "/v1/places":
        import datetime
        import mobile_search
        snap = sync_core.fetch_snapshot(db, "companies") or {"items": []}
        today = datetime.date.today().isoformat()
        status, payload = mobile_search.nearby(
            snap.get("items", []), args.get("lat"), args.get("lon"),
            args.get("radius_km", "2"), args.get("limit", "3"), today, args.get("kind", ""), args.get("brand", "")[:400])
        return status, payload, 0

    if not path.startswith("/v1/sync/"):
        return 404, {"error": "not_found"}, 0

    if app_schema is not None and app_schema < sync_core.MIN_APP_SCHEMA:
        return 426, {"error": "update_required", "min_app_schema": sync_core.MIN_APP_SCHEMA}, 0

    if path == "/v1/sync/manifest":
        return 200, sync_core.build_manifest(sync_core.fetch_meta(db)), 60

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


@functions_framework.http
def mobile_api(request):
    _warm_once()
    if request.method == "GET" and (request.path or "").rstrip("/") == "/v1/health":
        return json.dumps({"ok": True}), 200, {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
    _modules()
    from db_core import db  # кеш жүктелмейді, тек клиент
    perf.SERVED[0] += 1
    if request.method == "GET" and (request.path or "").rstrip("/") == "/v1/warm":
        _warm(places=True)
        status, payload, cache_s = 200, {"ok": True}, 0
    elif request.method == "POST" and (request.path or "").rstrip("/") == "/v1/sync/refresh":
        # Ашық, бірақ қауіпсіз: көшірме 20 сағаттан ескірмесе, ештеңе істемейді.
        status, payload, cache_s = 200, sync_core.refresh_if_stale(db), 0
    elif request.method == "POST" and (request.path or "").rstrip("/") == "/v1/chat":
        import mobile_chat
        # Cloud Run алдындағы прокси нақты клиент IP-ін тізімнің соңына қосады.
        ip = (request.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        data = request.get_json(silent=True)
        install_id = request.headers.get("X-App-Install", "")
        if isinstance(data, dict) and data.get("stream"):
            trace = perf.open_trace(data)
            status, payload = mobile_chat.handle_stream(db, data, install_id, ip, trace=trace)
            if status == 200:
                return payload, 200, {"Content-Type": "application/x-ndjson; charset=utf-8",
                                      "Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        else:
            status, payload = mobile_chat.handle(db, data, install_id, ip)
        cache_s = 0
    elif request.method == "POST" and (request.path or "").rstrip("/") == "/v1/identify":
        import mobile_identify
        ip = (request.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        status, payload = mobile_identify.handle(db, request.get_json(silent=True), request.headers.get("X-App-Install", ""), ip)
        cache_s = 0
    else:
        status, payload, cache_s = route(
            db, request.method, request.path, request.args, _parse_schema(request))
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8",
               "Cache-Control": f"public, max-age={cache_s}" if cache_s else "no-store"}
    if "gzip" in (request.headers.get("Accept-Encoding") or "") and len(body) > 1024:
        body = gzip.compress(body)
        headers["Content-Encoding"] = "gzip"
    return body, status, headers
