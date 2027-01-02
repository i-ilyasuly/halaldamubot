# -*- coding: utf-8 -*-
"""Қосымша серверінің базасы дайын көшірмеден (packs.py) ашылады; бот бұрынғыша жүктейді.

Ескіруі: көшірме 12 сағаттан асса, ескісі көрсетіліп тұрғанда артта жаңарады; 24 сағаттан асса, пайдаланылмайды, база толық оқылады.
Мәртебе (мерзімі өтті ме) әр сұрауда бүгінгі күнмен есептеледі, сондықтан көшірме оны ескіртпейді.
"""
import datetime
import hashlib
import threading
import time

import db_core
import fatwas
import packs

REFRESH_H = db_core.CACHE_TTL_SECONDS / 3600
MAX_AGE_H = 24
STATUS = {"from": "", "ms": 0}  # perf.py есебі үшін
_LOCK = threading.Lock()
_BUSY = threading.Lock()


def _age_h(at):
    return (db_core._now() - at).total_seconds() / 3600


def _rebuild():
    """Базаны толық оқып, жаңа көшірмесін сақтайды."""
    db_core.load_cache(fresh=True)
    c = db_core.CACHE
    if c.get("source") == "enriched":  # іркіліс кезіндегі шикі база көшірмеге түспейді
        packs.put(db_core.db, "base", c["loaded_at"].isoformat(), [c["companies"], c["ingredients"]])


_REBUILD_RETRY_DELAY = 2.0


def _rebuild_later():
    if not _BUSY.acquire(blocking=False):
        return
    def work():
        try:
            for attempt in range(2):
                try:
                    _rebuild()
                    return
                except Exception as e:
                    if attempt == 0:
                        time.sleep(_REBUILD_RETRY_DELAY)
                        continue
                    print(f"[base_pack] жаңарту іркілісі: {type(e).__name__}: {str(e)[:120]}")
        finally:
            _BUSY.release()
    threading.Thread(target=work, daemon=True).start()


def load():
    """db_core.load_cache базасы жоқ не ескі болғанда осыны шақырады."""
    c = db_core.CACHE
    with _LOCK:
        t = time.perf_counter()
        if not c["loaded"]:
            hit = packs.get(db_core.db, "base")
            at = datetime.datetime.fromisoformat(hit[0]) if hit else None
            if hit and _age_h(at) < MAX_AGE_H:
                db_core.fill_cache(*hit[1], source="enriched", at=at)
                STATUS.update({"from": "pack", "ms": round((time.perf_counter() - t) * 1000)})
        if not c["loaded"] or _age_h(c["loaded_at"]) >= MAX_AGE_H:
            db_core.load_cache(fresh=True)
            STATUS.update({"from": "full", "ms": round((time.perf_counter() - t) * 1000)})
            if c.get("source") == "enriched":
                packs.put_later(db_core.db, "base", c["loaded_at"].isoformat(), [c["companies"], c["ingredients"]])
        elif _age_h(c["loaded_at"]) >= REFRESH_H:
            _rebuild_later()


db_core.LOADER = load


def _page_key(url):
    return "fatwa_" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def _kept_page(url):
    """fatua.kz беті 14 күн есте тұрады: сайтқа салмақ аз, жауап ~2 секунд тез."""
    hit = packs.get(db_core.db, _page_key(url))
    return hit[1] if hit and _age_h(datetime.datetime.fromisoformat(hit[0])) < 14 * 24 else None


fatwas.STORE = (_kept_page, lambda url, text: packs.put_later(db_core.db, _page_key(url), db_core._now().isoformat(), text))


def warm(places=False):
    """Бірінші сұрақ күтпеуі үшін бәрін алдын ала дайындайды: база, іздеу, модель клиенті; places — картадағы орындар да."""
    try:
        db_core.load_cache()
        import agent_core
        import search_logic
        agent_core._get_agent_client()
        search_logic.search_data("bahandi")
        import org_catalog
        org_catalog.ready()
        try:
            import semantic_index
            if semantic_index.is_semantic_index_enabled():
                semantic_index.get_live_index()
        except Exception as se:
            print(f"[base_pack] semantic_index warm іркілісі: {type(se).__name__}: {str(se)[:120]}")
        search_logic._false_spots()
        if places:
            import mobile_search
            import sync_core
            mobile_search.table((sync_core.fetch_snapshot(db_core.db, "companies") or {"items": []})["items"])
            org_catalog.wait()
            if _BUSY.acquire(timeout=20):  # артта жаңарып жатса, аяқталуын күтеді: сұрау біткен соң сервер баяулайды
                _BUSY.release()
    except Exception as e:
        print(f"[base_pack] алдын ала дайындау іркілісі: {type(e).__name__}: {str(e)[:120]}")
