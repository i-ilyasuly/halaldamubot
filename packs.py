# -*- coding: utf-8 -*-
"""Үлкен тізімді бір қысылған құжатта сақтау (таза модуль, `db` сыртынан беріледі).

Себебі: 2000 құжатты Firestore-дан бір-бірлеп оқу 4-6 секунд, ал дәл сол дерек бір қысылған құжатта ~0,3 секундта ашылады
(өлшенген, 2026-12-27). Негізгі база өзгермейді: бұл оның көшірмесі ғана, жоғалса не ескірсе, қайта жасалады.

Firestore: app_cache/{атауы} -> {stamp, z, at}
"""
import datetime
import json
import threading
import zlib

COLLECTION = "app_cache"
MAX_BYTES = 900_000  # Firestore құжатының шегі 1 МБ


def get(db, name):
    """-> (stamp, дерек) не None."""
    try:
        d = db.collection(COLLECTION).document(name).get().to_dict() or {}
        return (d["stamp"], json.loads(zlib.decompress(d["z"]))) if isinstance(d.get("z"), bytes) else None
    except Exception as e:  # көшірме бүлінсе, негізгі база оқылады
        print(f"[packs] {name} ашылмады: {type(e).__name__}")
        return None


def put(db, name, stamp, value):
    """Дерек дәл сол қалпында қайта ашылатыны тексеріледі, әйтпесе сақталмайды -> сақталды ма."""
    try:
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        packed = zlib.compress(raw.encode("utf-8"), 6)
        if json.loads(raw) != value or len(packed) > MAX_BYTES:
            print(f"[packs] {name} сақталмады: {len(packed)} байт")
            return False
        db.collection(COLLECTION).document(name).set(
            {"stamp": stamp, "z": packed, "at": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        return True
    except Exception as e:
        print(f"[packs] {name} сақталмады: {type(e).__name__}: {str(e)[:120]}")
        return False


def put_later(db, name, stamp, value):
    """Пайдаланушыны күттірмей, артта сақтайды."""
    threading.Thread(target=put, args=(db, name, stamp, value), daemon=True).start()
