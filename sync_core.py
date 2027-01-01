# -*- coding: utf-8 -*-
"""Телефонға арналған офлайн база синхронының өзегі (delta sync).

Идея: сервер бар мекемелер мен қоспаларды «жеңіл жазба» етіп сақтайды,
әр өзгеріске өсетін нөмір (version) береді. Телефон «менде 142, соңғысын бер»
деп сұрайды да, тек өзгергенін алады. Жойылған/мерзімі бітіп архивке кеткен
жазба «tombstone» болып қалады, сонда телефон да оны өшіреді.

Бұл модуль GCP кітапханаларын импорттамайды: `db` сыртынан беріледі,
сондықтан логиканы тесттеуге болады. Бот жұмысына тимейді.

Firestore:
  sync_meta/state        -> {version, schema_version, updated_at, counts}
  sync_records/{c|i}_{id} -> {kind, id, hash, version, deleted, data}
"""
import datetime
import hashlib
import json

import geo_points
import packs

# Телефондағы SQLite схемасы өзгерсе, осыны өсіреміз. Ескі қосымша
# `min_app_schema` үлкен болса, «қосымшаны жаңарт» деген хабар көреді.
SCHEMA_VERSION = 1
MIN_APP_SCHEMA = 1

# Телефон соңғы рет жаңарғаннан бері осыдан көп жазба өзгерсе,
# delta орнына толық снапшот алғызамыз.
DELTA_MAX_GAP = 2000

# Базаның жартысынан көбі жоғалып кетсе, бұл ҚМДБ API қатесі шығар:
# tombstone жасамаймыз, ескі күйін сақтаймыз.
MIN_SURVIVAL_RATIO = 0.5

META_DOC = ("sync_meta", "state")
RECORDS = "sync_records"
BATCH_LIMIT = 400

# Байланыс телефоны (phone) әдейі кірмейді: боттағы сияқты жасырын (Ш: PR #9).
COMPANY_FIELDS = [
    "title", "legal_name", "address", "legal_address", "region",
    "categories", "category", "category_type",
    "certificate", "certificate_date_start", "certificate_date_end",
    "certificate_status", "is_stopped", "lat", "lon",
    # Gold (enriched_companies) өрістері — таза, дубликатсыз, GPS-пен:
    "title_kz", "title_ru", "region_name", "cities", "branches", "map_link",
    "image_url", "status", "is_active_live",
    "certificate_issued_iso", "certificate_expires_iso",
]
# Gold жинағы осыдан аз болса (бос/жартылай), ескі шикі `companies` қолданамыз.
MIN_GOLD_COMPANIES = 100
INGREDIENT_FIELDS = ["title", "slug", "name", "status", "desc"]


def _clean(doc, fields):
    out = {}
    for f in fields:
        v = doc.get(f)
        if v is None or v == "" or v == [] or v == {}:
            continue
        out[f] = v
    return out


def slim_company(doc, centers=frozenset()):
    """Телефонға баратын жазба. Нүкте жазулы мекенжаймен тексеріледі; қайшы болса, қате нүкте де, сілтеме де берілмейді."""
    out = _clean(doc, COMPANY_FIELDS)
    key = record_key("c", str(doc.get("id", "")).strip())
    point, source = geo_points.resolve(key, out.get("address"), out.get("map_link"), out.get("lat"), out.get("lon"), centers)
    out.pop("lat", None)
    out.pop("lon", None)
    if point:
        out["lat"], out["lon"] = round(point[0], 6), round(point[1], 6)
    if source in ("checked", "none"):
        out.pop("map_link", None)
        link = (geo_points.checked_entry(key, out.get("address")) or {}).get("link")
        if link:
            out["map_link"] = link
    return out


def slim_ingredient(doc):
    return _clean(doc, INGREDIENT_FIELDS)


def record_hash(data):
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def record_key(kind, item_id):
    """kind: 'c' (мекеме) не 'i' (қоспа)."""
    return f"{kind}_{item_id}"


def build_incoming(companies, ingredients):
    """Firestore-дан оқылған қарапайым dict тізімдерін {key: (kind, id, data|None)} етеді.

    Архивталған мекеме data=None (tombstone) болып кетеді.
    """
    companies = list(companies)
    centers = geo_points.shared_centers(
        (d.get("title"), p.get("address"), p.get("map_link"), p.get("lat"), p.get("lon"))
        for d in companies if not d.get("is_archived") for p in [d, *(b for b in d.get("branches") or [] if isinstance(b, dict))])
    incoming = {}
    for doc in companies:
        item_id = str(doc.get("id", "")).strip()
        if not item_id:
            continue
        key = record_key("c", item_id)
        incoming[key] = ("c", item_id, None if doc.get("is_archived") else slim_company(doc, centers))
    for doc in ingredients:
        item_id = str(doc.get("id", "")).strip()
        if not item_id:
            continue
        incoming[record_key("i", item_id)] = ("i", item_id, slim_ingredient(doc))
    return incoming


def plan_changes(existing, incoming, current_version):
    """Өзгерістер жоспарын құрады (дерекқорға жазбайды).

    existing: {key: {"hash": str, "deleted": bool}}
    incoming: build_incoming() нәтижесі
    Қайтарады: (writes, new_version, stats). writes — [(key, record_dict)].
    Бір іске қосудағы барлық өзгеріс бір version алады.
    """
    stats = {"added": 0, "changed": 0, "deleted": 0, "unchanged": 0, "skipped_guard": False}
    live_existing = sum(1 for r in existing.values() if not r.get("deleted"))
    live_incoming = sum(1 for (_k, _i, d) in incoming.values() if d is not None)
    if live_existing >= 100 and live_incoming < live_existing * MIN_SURVIVAL_RATIO:
        stats["skipped_guard"] = True
        return [], current_version, stats

    new_version = current_version + 1
    writes = []
    for key, (kind, item_id, data) in incoming.items():
        old = existing.get(key)
        if data is None:  # tombstone
            if old is None or old.get("deleted"):
                stats["unchanged"] += 1
                continue
            writes.append((key, {"kind": kind, "id": item_id, "hash": "deleted",
                                 "version": new_version, "deleted": True, "data": None}))
            stats["deleted"] += 1
            continue
        h = record_hash(data)
        if old is not None and not old.get("deleted") and old.get("hash") == h:
            stats["unchanged"] += 1
            continue
        stats["changed" if old is not None else "added"] += 1
        writes.append((key, {"kind": kind, "id": item_id, "hash": h,
                             "version": new_version, "deleted": False, "data": data}))
    # Бұрын бар, бірақ енді көзде мүлде жоқ жазбалар — tombstone.
    for key, old in existing.items():
        if key not in incoming and not old.get("deleted"):
            writes.append((key, {"kind": key.split("_", 1)[0], "id": key.split("_", 1)[1],
                                 "hash": "deleted", "version": new_version,
                                 "deleted": True, "data": None}))
            stats["deleted"] += 1
    if not writes:
        return [], current_version, stats
    return writes, new_version, stats


REFRESH_AFTER_H = 20
LOCK_DOC = ("sync_meta", "refresh_lock")


def _age_h(iso, now):
    try:
        return (now - datetime.datetime.fromisoformat(str(iso))).total_seconds() / 3600
    except (TypeError, ValueError):
        return 1e9


def refresh_if_stale(db, now=None, refresh=None):
    """Көшірме 20 сағаттан ескірсе ғана жаңартады; қатар келген сұраулардың біреуі ғана жұмыс істейді.

    Қосымша ашылғанда шақырылады, сондықтан көшірме боттың түнгі жұмысына тәуелді емес.
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    meta = fetch_meta(db)
    age = min(_age_h(meta.get("checked_at"), now), _age_h(meta.get("updated_at"), now) if not meta.get("checked_at") else 1e9)
    if age < REFRESH_AFTER_H:
        return {"refreshed": False, "version": int(meta.get("version", 0)), "age_h": round(age, 1)}
    ref = db.collection(LOCK_DOC[0]).document(LOCK_DOC[1])
    lock = ref.get()
    if lock.exists and _age_h((lock.to_dict() or {}).get("at"), now) < 0.25:
        return {"refreshed": False, "version": int(meta.get("version", 0)), "busy": True}
    ref.set({"at": now.isoformat()})
    stats = (refresh or refresh_sync_state)(db, now.isoformat())
    db.collection(META_DOC[0]).document(META_DOC[1]).set({"checked_at": now.isoformat()}, merge=True)
    return {"refreshed": True, **stats}


def read_companies(db):
    """Алдымен таза Gold (`enriched_companies`), болмаса шикі `companies`. -> (list, source)."""
    fields = COMPANY_FIELDS + ["is_archived", "id"]
    for name in ("enriched_companies", "companies"):
        rows = []
        for d in db.collection(name).select(fields).stream():
            row = d.to_dict() or {}
            # Gold-та `id` өрісі бар (db_core да соны қолданады); шикіде — құжат ID-і.
            row["id"] = (row.get("id") or d.id) if name == "enriched_companies" else d.id
            rows.append(row)
        if name == "companies" or len(rows) >= MIN_GOLD_COMPANIES:
            return rows, name
    return [], "companies"


def company_stats(companies, today_iso=""):
    """Тірі кәсіпорындардан негізгі көрсеткіштерді санайды: кәсіпорын, бүгін белсенді, филиал мен нүкте."""
    today = (today_iso or datetime.date.today().isoformat())[:10]
    total = 0
    active = 0
    outlets = 0
    for d in companies or ():
        if not isinstance(d, dict) or d.get("is_archived"):
            continue
        total += 1
        end = str(d.get("certificate_expires_iso") or "")[:10]
        if not d.get("is_stopped"):
            if end:
                if end >= today:
                    active += 1
            elif d.get("is_active_live"):
                active += 1
        branches = d.get("branches")
        if isinstance(branches, list):
            b_cnt = sum(1 for b in branches if isinstance(b, dict))
            outlets += b_cnt if b_cnt > 0 else 1
        else:
            outlets += 1
    return {"companies": total, "active": active, "outlets": outlets}


def refresh_sync_state(db, now_iso=""):
    """companies/ingredients -> sync_records. Түнгі cron-нан кейін шақырылады."""
    meta_ref = db.collection(META_DOC[0]).document(META_DOC[1])
    meta_doc = meta_ref.get()
    meta = meta_doc.to_dict() if meta_doc.exists else {}
    meta_version = int(meta.get("version", 0))

    companies, source = read_companies(db)
    ingredients = []
    for d in db.collection("ingredients").select(INGREDIENT_FIELDS).stream():
        row = d.to_dict() or {}
        row["id"] = d.id
        ingredients.append(row)

    existing = {}
    max_rec_version = 0
    for d in db.collection(RECORDS).select(["hash", "deleted", "version"]).stream():
        row = d.to_dict() or {}
        existing[d.id] = {"hash": row.get("hash"), "deleted": bool(row.get("deleted"))}
        max_rec_version = max(max_rec_version, int(row.get("version", 0) or 0))
    # Алдыңғы іске қосу жазбаларды жазып, бірақ meta-ны жаңартпай үзілсе:
    # жазбалардағы ең үлкен нөмірді негіз етеміз, телефон ештеңені жіберіп алмайды.
    current_version = max(meta_version, max_rec_version)

    incoming = build_incoming(companies, ingredients)
    writes, new_version, stats = plan_changes(existing, incoming, current_version)
    live_companies = [d for (kd, _i, d) in incoming.values() if kd == "c" and d is not None]
    live_i = sum(1 for (kd, _i, d) in incoming.values() if kd == "i" and d is not None)
    counts = {**company_stats(live_companies, now_iso), "ingredients": live_i}
    if not writes:
        if not stats["skipped_guard"] and (current_version != meta_version or meta.get("counts") != counts):
            meta_ref.set({
                "version": current_version,
                "schema_version": SCHEMA_VERSION,
                "updated_at": now_iso if current_version != meta_version else (meta.get("updated_at") or now_iso),
                "counts": counts,
                "source": source,
            })
        return {"version": current_version, "source": source, **stats}

    for i in range(0, len(writes), BATCH_LIMIT):
        batch = db.batch()
        for key, rec in writes[i:i + BATCH_LIMIT]:
            batch.set(db.collection(RECORDS).document(key), rec)
        batch.commit()

    # version соңында жазылады: жазу жартылай үзілсе, телефон жарты нұсқаны «жаңа» деп алмайды.
    meta_ref.set({
        "version": new_version,
        "schema_version": SCHEMA_VERSION,
        "updated_at": now_iso,
        "counts": counts,
        "source": source,
    })
    return {"version": new_version, "source": source, **stats}


# ── Оқу жағы (API үшін) ────────────────────────────────────────────

def build_manifest(meta, live_counts=None):
    meta = meta or {}
    counts = dict(meta.get("counts") or {})
    if live_counts:
        for k, v in live_counts.items():
            if isinstance(v, int) and v >= 0:
                counts[k] = v
    return {
        "version": int(meta.get("version", 0)),
        "schema_version": SCHEMA_VERSION,
        "min_app_schema": MIN_APP_SCHEMA,
        "updated_at": meta.get("updated_at", ""),
        "counts": counts,
        "delta_max_gap": DELTA_MAX_GAP,
    }


def decide_delta(since, meta, rows):
    """since — телефондағы нұсқа. rows — version>since жазбалары (DELTA_MAX_GAP+1-ге дейін).

    Қайтарады dict: up_to_date | snapshot_required | changes.
    """
    version = int((meta or {}).get("version", 0))
    if since > version:
        # Телефонда сервердегіден үлкен нөмір: сервер деректері қалпына келтірілген. Толық алу керек.
        return {"version": version, "snapshot_required": True, "reason": "client_ahead"}
    if since == version:
        return {"version": version, "up_to_date": True, "changes": []}
    if len(rows) > DELTA_MAX_GAP:
        return {"version": version, "snapshot_required": True, "reason": "gap_too_large"}
    changes = [{"k": r["key"], "v": r["version"], "deleted": bool(r.get("deleted")),
                "data": r.get("data")} for r in rows]
    return {"version": version, "changes": changes}


def fetch_meta(db):
    doc = db.collection(META_DOC[0]).document(META_DOC[1]).get()
    return doc.to_dict() if doc.exists else {}


def fetch_delta(db, since):
    meta = fetch_meta(db)
    rows = []
    # Жылдам жол: нөл нұсқасынан бастағанға бүкіл база DELTA_MAX_GAP-тан көп —
    # Firestore-дан 2000 құжат санамай-ақ, бірден снапшот сұраймыз.
    counts = meta.get("counts") or {}
    rec_total = int(counts.get("companies") or 0) + int(counts.get("ingredients") or 0)
    if (since == 0 and int(meta.get("version", 0)) > 0
            and rec_total > DELTA_MAX_GAP):
        return {"version": int(meta.get("version", 0)),
                "snapshot_required": True, "reason": "gap_too_large"}
    if since < int(meta.get("version", 0)):
        q = db.collection(RECORDS).where("version", ">", since).limit(DELTA_MAX_GAP + 1)
        for d in q.stream():
            row = d.to_dict() or {}
            row["key"] = d.id
            rows.append(row)
    return decide_delta(since, meta, rows)


_SNAP_CACHE = {}  # {kind: (version, payload)} — бір инстанс ішінде, нұсқа өзгермесе қайта оқымаймыз


def fetch_snapshot(db, kind):
    """kind: 'companies' | 'ingredients'. Тек тірі жазбалар."""
    code = {"companies": "c", "ingredients": "i"}.get(kind)
    if code is None:
        return None
    meta = fetch_meta(db)
    version = int(meta.get("version", 0))
    hit = _SNAP_CACHE.get(kind)
    if hit and hit[0] == version and version > 0:
        return hit[1]
    packed = packs.get(db, "snap_" + kind) if version > 0 else None
    if packed and packed[0] == version:  # дәл осы нұсқаның дайын көшірмесі
        payload = {"version": version, "kind": kind, "items": packed[1]}
        _SNAP_CACHE[kind] = (version, payload)
        return payload
    items = []
    for d in db.collection(RECORDS).where("kind", "==", code).stream():
        row = d.to_dict() or {}
        if row.get("deleted"):
            continue
        items.append({"k": d.id, "v": row.get("version", 0), "data": row.get("data")})
    # Снапшоттан кейін телефон since=version деп delta сұрайды: қайталау зиян емес (идемпотентті).
    payload = {"version": version, "kind": kind, "items": items}
    if version > 0:
        _SNAP_CACHE[kind] = (version, payload)
        packs.put_later(db, "snap_" + kind, version, items)
    return payload
