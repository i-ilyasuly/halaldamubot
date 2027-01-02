# -*- coding: utf-8 -*-
"""Мекеме паспорттарының «қабылдау терезесі» (Ш-040).

Зерттеуші (Claude Duet) паспортты суреттерімен осында жібереді. Сервер ережеге сай екенін өзі тексереді де, жабық жерге
«тексерілуде» күйінде салады. Бекітілгенше қолданушы ештеңе көрмейді. Бот пен қосымша серверінен бөлек қызмет.

  GET  /health                 ашық: қызмет тірі ме, баптауы толық па
  POST /passport               паспорттың JSON-ы (суретсіз)                                  X-Intake-Key
  POST /photo?org=&file=       бір суреттің өзі, JSON-да аты бар болуы керек                 X-Intake-Key
  POST /finish?org=            бәрі түсті ме: түссе, күйі «review» болады                    X-Intake-Key
  GET  /status[?org=]          күйі, жетпей тұрған суреттер, қайтарылу себебі                X-Intake-Key
  GET  /draft?org=             келген паспорттың толық мәтіні: мазмұнын тексеруге             X-Intake-Key
  GET  /photo?org=&file=[&size=1080]   келген суреттің кіші нұсқасы: көзбен қарауға          X-Intake-Key
  POST /approve?org=&by=       жарияланады: orgs, org_products, ашық суреттер                X-Intake-Admin-Key
  POST /return?org=&by=        қайтарылады, себебімен: {"reason": "..."}                     X-Intake-Admin-Key
  POST /radar                  ҚМДБ жаңару радары: тірі API diff → Firestore + 14-құжат      X-Intake-Admin-Key

Firestore:  org_drafts/{кілт} + /photos/{сурет}  келген күйі;  orgs/{кілт} + /history/{нұсқа}  жарияланғаны;
            org_products/{штрих-код не кілт-хэш}  бір тауар, бір құжат.
Бакет:      ORIGINALS_BUCKET (жабық) түпнұсқа мен кіші нұсқалары;  PUBLIC_BUCKET (ашық) тек бекітілген WebP.
"""
import datetime
import hashlib
import hmac
import io
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

import functions_framework

import pasport
import radar

MAX_JSON, MAX_PHOTO = 900_000, 15_000_000  # Firestore құжатының шегі 1 МБ
SIZES = (1080, 320)
FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif", "MPO": "jpg"}
FOREVER = "public, max-age=31536000, immutable"  # атауы мазмұнынан шығады, сондықтан файл ешқашан өзгермейді


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


class Store:
    """Firestore мен Cloud Storage-қа жалғыз есік: тестте жадтағы көшірмесі қойылады."""

    def __init__(self):
        from google.cloud import firestore, storage
        self.db, self.gcs = firestore.Client(), storage.Client()
        self.private, self.public = os.environ["ORIGINALS_BUCKET"], os.environ["PUBLIC_BUCKET"]

    def get(self, path):
        return self.db.document(path).get().to_dict()

    def set(self, path, data):
        self.db.document(path).set(data)

    def update(self, path, data):
        self.db.document(path).update(data)

    def set_many(self, docs):
        docs = list(docs)
        for i in range(0, len(docs), 400):
            batch = self.db.batch()
            for path, data in docs[i:i + 400]:
                batch.set(self.db.document(path), data)
            batch.commit()

    def list(self, coll, field=None, value=None):
        q = self.db.collection(coll)
        if field:
            from google.cloud.firestore_v1.base_query import FieldFilter
            q = q.where(filter=FieldFilter(field, "==", value))
        return [(s.id, s.to_dict()) for s in q.stream()]

    def put_file(self, name, data, ctype, cache=None):
        blob = self.gcs.bucket(self.private).blob(name)
        blob.cache_control = cache
        blob.upload_from_string(data, content_type=ctype)

    def read_file(self, name):
        return self.gcs.bucket(self.private).blob(name).download_as_bytes()

    def publish_file(self, name):
        """Жабық бакеттен ашығына көшіреді -> сол жерде бұрыннан бар ма, жоқ па, бәрібір."""
        src = self.gcs.bucket(self.private)
        src.copy_blob(src.blob("review/" + name), self.gcs.bucket(self.public), name)


def plain(d):
    """Firestore тізім ішіндегі тізімді қабылдамайды: жұптар атаулы өріске айналады."""
    out = dict(d)
    out["faq"] = [{"q": a[0], "a": a[1]} for a in d["faq"]]
    out["branches"] = [{"type": a[0], "address": a[1]} for a in d.get("branches", [])]
    out["certified_list"] = [{"group": a[0], "name": a[1]} for a in d.get("certified_list", [])]
    out["photos"] = [dict(p, file=os.path.basename(p["file"])) for p in d["photos"]]
    return out


def take_passport(st, d):
    try:
        err, warn = pasport.check_text(d)
    except (KeyError, TypeError, AttributeError, IndexError) as e:
        err, warn = [f"JSON құрылымы бұзылған: {type(e).__name__} {e}"], []
    if err:
        return 422, {"error": "rules", "errors": err[:100], "warnings": warn[:100]}
    key, draft = d["key"], plain(d)
    had = st.get(f"org_drafts/{key}") or {}
    draft.update(status="uploading", warnings=warn[:100], received_at=now(), first_received_at=had.get("first_received_at") or now())
    if len(json.dumps(draft, ensure_ascii=False).encode()) > MAX_JSON:
        return 413, {"error": "too_big", "max_bytes": MAX_JSON}
    st.set(f"org_drafts/{key}", draft)
    want = {p["file"] for p in draft["photos"]}
    have = {f: i for f, (i, _) in _photos(st, key, draft)[0].items() if f in want}
    return 200, {"ok": True, "status": "uploading", "warnings": warn[:100], "have": have}


def webp(im, side):
    from PIL import Image
    im = im.copy()
    im.thumbnail((side, side))
    b = io.BytesIO()
    im.save(b, "WEBP", quality=80)
    return b.getvalue()


def take_photo(st, key, file, raw):
    from PIL import Image, ImageOps
    draft = st.get(f"org_drafts/{key}")
    if not draft:
        return 404, {"error": "no_passport", "hint": "алдымен /passport"}
    if file not in {p["file"] for p in draft["photos"]}:
        return 422, {"error": "unknown_file", "file": file, "hint": "JSON-дағы photos тізімінде мұндай ат жоқ"}
    try:
        with Image.open(io.BytesIO(raw)) as im:
            ext = FORMATS.get(im.format)
            im.load()
            if not ext:
                return 422, {"error": "bad_format", "file": file, "format": im.format}
            if pasport.broken(im):
                return 422, {"error": "half_image", "file": file, "hint": "сурет жарты түскен, қайта жүкте"}
            im = ImageOps.exif_transpose(im).convert("RGBA")  # кіші нұсқаларда EXIF (түсірілген орны) қалмайды
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
            w, h, small = im.width, im.height, [webp(im, s) for s in SIZES]
    except Exception as e:  # бүлінген файл, тым үлкен сурет, сурет емес мәтін
        return 422, {"error": "not_image", "file": file, "reason": type(e).__name__}
    pid = hashlib.sha256(raw).hexdigest()[:16]
    st.put_file(f"originals/{key}/{pid}.{ext}", raw, f"image/{'jpeg' if ext == 'jpg' else ext}")
    for side, data in zip(SIZES, small):
        st.put_file(f"review/{key}/{pid}_{side}.webp", data, "image/webp", FOREVER)
    path = f"org_drafts/{key}/photos/{pid}"  # бірдей сурет бірнеше атпен келуі мүмкін (бір сурет, екі тауар): аттары жиналады
    files = [f for f in (st.get(path) or {}).get("files", []) if f["file"] != file] + [{"file": file, "at": now()}]
    st.set(path, {"files": files, "ext": ext, "w": w, "h": h, "bytes": len(raw)})
    return 200, {"ok": True, "id": pid, "w": w, "h": h}


def _photos(st, key, draft):
    """-> ({файл: (id, мәліметі)}, жетпейтін файлдар). Бір файл қайта жіберілсе, соңғысы алынады."""
    all_ = [(f["at"], f["file"], pid, p) for pid, p in st.list(f"org_drafts/{key}/photos") for f in p["files"]]
    got = {file: (pid, p) for _, file, pid, p in sorted(all_, key=lambda x: x[0])}
    return got, [p["file"] for p in draft["photos"] if p["file"] not in got]


def finish(st, key):
    draft = st.get(f"org_drafts/{key}")
    if not draft:
        return 404, {"error": "no_passport"}
    got, lost = _photos(st, key, draft)
    if lost:
        return 409, {"error": "photos_missing", "missing": lost[:100], "count": len(lost)}
    if draft["status"] == "uploading":
        st.update(f"org_drafts/{key}", {"status": "review", "finished_at": now()})
        draft["status"] = "review"
    return 200, {"ok": True, "status": draft["status"], "photos": len(draft["photos"])}


def status(st, key=None):
    if key:
        draft = st.get(f"org_drafts/{key}")
        if not draft:
            return 404, {"error": "no_passport"}
        lost = _photos(st, key, draft)[1]
        return 200, {"key": key, "title": draft["title"], "status": draft["status"], "reason": draft.get("reason", ""), "missing": lost,
                     "products": len(draft["products"]), "photos": len(draft["photos"]), "warnings": draft["warnings"], "received_at": draft["received_at"]}
    return 200, {"orgs": [{"key": k, "title": d["title"], "status": d["status"], "reason": d.get("reason", ""), "products": len(d["products"]),
                           "photos": len(d["photos"]), "received_at": d["received_at"]} for k, d in st.list("org_drafts")]}


def show_photo(st, key, file, size):
    draft = st.get(f"org_drafts/{key}")
    pid = _photos(st, key, draft)[0].get(file, (None,))[0] if draft else None
    if not pid or size not in SIZES:
        return 404, {"error": "no_photo"}
    return 200, st.read_file(f"review/{key}/{pid}_{size}.webp")


def approve(st, key, by):
    draft = st.get(f"org_drafts/{key}")
    if not draft:
        return 404, {"error": "no_passport"}
    if draft["status"] != "review":
        return 409, {"error": "not_in_review", "status": draft["status"]}
    got, lost = _photos(st, key, draft)
    if lost:
        return 409, {"error": "photos_missing", "missing": lost[:100]}
    at, version = now(), ((st.get(f"orgs/{key}") or {}).get("version") or 0) + 1

    photos, of_code, of_name = [], {}, {}
    for p in draft["photos"]:
        if not p["use"]:  # жазусыз қап, ЖИ салған сурет: жабық қалады, тестке ғана
            continue
        pid, m = got[p["file"]]
        photos.append({"id": pid, "file": p["file"], "product": p["product"], "barcode": p["barcode"], "kind": p["kind"], "source": p["source"], "url": p["url"], "w": m["w"], "h": m["h"]})
        for table, k in ((of_code, p["barcode"]), (of_name, p["product"].strip().lower())):
            if k and pid not in table.setdefault(k, []):
                table[k].append(pid)

    docs, clash, ids = [], [], set()
    before = {i: p for i, p in st.list("org_products", "org", key)}
    for p in draft["products"]:
        pid = p["barcode"] or f"{key}-{hashlib.sha256((p['name'] + '|' + p['weight']).encode()).hexdigest()[:10]}"
        if pid in ids:
            pid = f"{pid if not p['barcode'] else key + '-' + pid}-{len(ids)}"
        if p["barcode"] and pid not in before:
            other = st.get(f"org_products/{pid}")
            if other and other["org"] != key:  # бір штрих-код екі мекемеде: ешқайсысы өшпейді, адам шешеді
                clash.append({"barcode": p["barcode"], "name": p["name"], "org": other["org"]})
                pid = f"{key}-{pid}"
        ids.add(pid)
        pics = of_code.get(p["barcode"], []) + [x for x in of_name.get(p["name"].strip().lower(), []) if x not in of_code.get(p["barcode"], [])]
        docs.append((f"org_products/{pid}", dict(p, org=key, org_title=draft["title"], photos=pics, version=version, gone=False, updated_at=at)))
    gone = [(f"org_products/{i}", dict(p, gone=True, updated_at=at)) for i, p in before.items() if i not in ids and not p.get("gone")]

    names = [f"{key}/{p['id']}_{s}.webp" for p in photos for s in SIZES]
    with ThreadPoolExecutor(8) as ex:  # алдымен суреттер: мәтін шыққанда бәрі орнында тұрады
        list(ex.map(st.publish_file, dict.fromkeys(names)))
    counts = {}
    for p in draft["products"]:
        counts[p["halal"]] = counts.get(p["halal"], 0) + 1
    inner = ("products", "status", "warnings", "reason", "received_at", "first_received_at", "finished_at")
    org = {k: v for k, v in draft.items() if k not in inner}
    org.update(photos=photos, products_count=len(docs), halal_counts=counts, version=version, approved_at=at, approved_by=by)
    st.set(f"orgs/{key}/history/{version}", {k: v for k, v in draft.items() if k != "status"} | {"approved_at": at, "approved_by": by})
    st.set_many(docs + gone)
    st.set(f"orgs/{key}", org)
    st.update(f"org_drafts/{key}", {"status": "approved", "approved_at": at, "approved_by": by, "reason": ""})
    return 200, {"ok": True, "version": version, "products": len(docs), "gone": len(gone), "photos_public": len(photos), "barcode_clash": clash}


def give_back(st, key, by, reason):
    if not st.get(f"org_drafts/{key}"):
        return 404, {"error": "no_passport"}
    if not reason:
        return 400, {"error": "reason_required"}
    st.update(f"org_drafts/{key}", {"status": "returned", "reason": reason[:2000], "returned_by": by, "returned_at": now()})
    return 200, {"ok": True, "status": "returned"}


_STORE = None


def store():
    global _STORE
    _STORE = _STORE or Store()
    return _STORE


def _notify_semantic_sync(reason, org_key=""):
    """Паспорт бекітілгенде не апталық радар аяқталғанда `3 072`-dim дельта-эмбеддингті автоматты шақырады.

    Іркіліс болса да негізгі `approve`/`radar` сұрауын ешқашан бұзбайды.
    """
    sync_url = (os.environ.get("SEMANTIC_SYNC_URL") or "").strip()
    admin_key = (os.environ.get("INTAKE_ADMIN_KEY") or "").strip()
    if not sync_url or not admin_key:
        return None
    try:
        import urllib.request
        body = json.dumps({"reason": reason, "org_key": org_key}).encode("utf-8")
        req = urllib.request.Request(
            sync_url,
            data=body,
            headers={"Content-Type": "application/json", "X-Intake-Admin-Key": admin_key},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[intake] semantic-sync notify ({reason}/{org_key}) warning: {type(e).__name__}: {str(e)[:160]}")
        return None


def _allowed(request, header, name):
    want, got = os.environ.get(name, "").strip(), request.headers.get(header, "")
    return bool(want) and hmac.compare_digest(want.encode(), got.encode())


def handle(request):
    path, method = (request.path or "/").rstrip("/") or "/", request.method
    if path == "/health" and method == "GET":
        return 200, {"ok": True, "ready": all(os.environ.get(k) for k in ("ORIGINALS_BUCKET", "PUBLIC_BUCKET", "INTAKE_KEY", "INTAKE_ADMIN_KEY"))}
    admin = path in ("/approve", "/return", "/radar")
    if not admin and path not in ("/passport", "/photo", "/finish", "/status", "/draft"):
        return 404, {"error": "not_found"}
    if method not in {"/status": ("GET",), "/draft": ("GET",), "/photo": ("GET", "POST")}.get(path, ("POST",)):
        return 405, {"error": "method_not_allowed"}
    if not (_allowed(request, "X-Intake-Admin-Key", "INTAKE_ADMIN_KEY") if admin else _allowed(request, "X-Intake-Key", "INTAKE_KEY")):
        return 401, {"error": "key"}
    if (request.content_length or 0) > (MAX_PHOTO if path == "/photo" else 3 * MAX_JSON):
        return 413, {"error": "too_big"}
    if path == "/radar":
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return 400, {"error": "json"}
        doc_id = body.get("doc_id") or request.args.get("doc_id") or None
        seed = body.get("seed")
        if isinstance(seed, dict):
            res = radar.seed_state(
                store(),
                seed.get("baseline_ids") or [],
                seed.get("baseline_brands") or {},
                doc_id=doc_id or "",
            )
            if not body.get("scan"):
                return 200, res
        code, res = radar.run_radar(store(), doc_id=doc_id)
        if code == 200 and isinstance(res, dict):
            sync_res = _notify_semantic_sync("radar")
            if sync_res is not None:
                res["semantic_sync"] = sync_res.get("stats") or {"ok": sync_res.get("ok")}
        return code, res
    if path == "/passport":
        d = request.get_json(silent=True)
        return take_passport(store(), d) if isinstance(d, dict) else (400, {"error": "json"})
    key, by = request.args.get("org", ""), request.args.get("by", "")[:60]
    if (key or path != "/status") and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", key):
        return 400, {"error": "org"}
    if path == "/draft":
        draft = store().get(f"org_drafts/{key}")
        return (200, draft) if draft else (404, {"error": "no_passport"})
    if path == "/photo" and method == "GET":
        size = request.args.get("size", "320")
        return show_photo(store(), key, request.args.get("file", ""), int(size) if size.isdigit() else 0)
    if path == "/photo":
        raw = request.get_data()
        return take_photo(store(), key, request.args.get("file", ""), raw) if len(raw) <= MAX_PHOTO else (413, {"error": "too_big"})
    if path == "/finish":
        return finish(store(), key)
    if path == "/status":
        return status(store(), key)
    if not by:
        return 400, {"error": "by_required"}
    if path == "/approve":
        code, res = approve(store(), key, by)
        if code == 200 and isinstance(res, dict):
            sync_res = _notify_semantic_sync("approve", key)
            if sync_res is not None:
                res["semantic_sync"] = sync_res.get("stats") or {"ok": sync_res.get("ok")}
        return code, res
    return give_back(store(), key, by, str((request.get_json(silent=True) or {}).get("reason") or "").strip())


@functions_framework.http
def intake(request):
    try:
        code, payload = handle(request)
    except Exception as e:  # себебі логта қалады, сыртқа тек түрі шығады
        print(f"[intake] {request.method} {request.path}: {type(e).__name__}: {str(e)[:300]}")
        code, payload = 500, {"error": "server", "type": type(e).__name__}
    if isinstance(payload, bytes):
        return payload, code, {"Content-Type": "image/webp", "Cache-Control": "no-store"}
    return json.dumps(payload, ensure_ascii=False), code, {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
