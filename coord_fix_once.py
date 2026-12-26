# -*- coding: utf-8 -*-
"""УАҚЫТША (2026-12-26, Патшаның рұқсатымен): enriched_companies ішінде орын ауысып сақталған lat/lon жұптарын түзету.

Тек бір нәрсе істейді: сақталған жұп мекеменің өз сілтемесіндегі нүктенің ДӘЛ кері түрі болса ғана ауыстырады.
Басқа жазбаға, басқа өріске тимейді; қайталап шақырса, өзгерететін ештеңе қалмайды.
"""
import hashlib
import json

from geo_points import link_point

SOURCE = "enriched_companies"
BACKUP = "coord_fix_backup_20261226"
MAX_CHANGES = 94  # Патша рұқсат берген сан


def swapped(lat, lon, link):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    p = link_point(link)
    if p and abs(p[0] - lon) < 0.001 and abs(p[1] - lat) < 0.001 and abs(lat - lon) > 0.01:
        return {"lat": lon, "lon": lat}
    return None


def plan(db):
    out = []
    for d in db.collection(SOURCE).select(["title", "address", "lat", "lon", "map_link", "branches", "is_archived"]).stream():
        r = d.to_dict() or {}
        if r.get("is_archived"):  # мұрағаттағы жазбаларға рұқсат жоқ
            continue
        new = swapped(r.get("lat"), r.get("lon"), r.get("map_link"))
        brs = r.get("branches") if isinstance(r.get("branches"), list) else []
        bad = [i for i, b in enumerate(brs) if isinstance(b, dict) and swapped(b.get("lat"), b.get("lon"), b.get("map_link") or r.get("map_link"))]
        if new or bad:
            out.append({"id": d.id, "title": str(r.get("title"))[:60], "address": str(r.get("address"))[:60], "archived": bool(r.get("is_archived")),
                        "old": {"lat": r.get("lat"), "lon": r.get("lon")}, "new": new, "branches_swapped": len(bad)})
    return sorted(out, key=lambda x: x["id"])


def digest(rows):
    return hashlib.sha256(json.dumps([[r["id"], r["old"], r["new"]] for r in rows if r["new"]], sort_keys=True).encode()).hexdigest()[:16]


def run(db, data):
    rows = plan(db)
    todo = [r for r in rows if r["new"]]
    code = digest(rows)
    if not (isinstance(data, dict) and data.get("apply") is True):
        return 200, {"dry_run": True, "count": len(todo), "digest": code, "rows": rows}
    # Көрсетілген тізім мен жазылатын тізім бірдей болуы керек.
    if data.get("digest") != code or len(todo) > MAX_CHANGES:
        return 409, {"error": "plan_changed", "count": len(todo), "digest": code}
    batch = db.batch()
    for r in todo:
        batch.set(db.collection(BACKUP).document(r["id"]), {"old": r["old"], "new": r["new"], "title": r["title"]})
        batch.update(db.collection(SOURCE).document(r["id"]), r["new"])
    batch.commit()  # сақтық көшірме мен түзету бірге жазылады: не бәрі, не ешқайсысы
    left = [r for r in plan(db) if r["new"]]
    return 200, {"applied": len(todo), "left": len(left), "backup": BACKUP}
