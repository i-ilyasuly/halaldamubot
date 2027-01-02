# -*- coding: utf-8 -*-
"""POST /v1/identify — сканердегі бір тауардың қиылған суретін тану.

Бөлініс қатаң:
  * Gemini тек қаптамада НЕ ЖАЗЫЛҒАНЫН айтады (бренд, өндіруші, халал белгісі);
  * халал мәртебесі ТЕК ҚМДБ базасынан, қатаң атау сәйкестігімен алынады.
Модельдің өз білімінен айтқан өндірушісі ешқашан «халал» бермейді: match = "guess".
Сурет сақталмайды. Үйренетініміз тек мәтін: «бренд → мекеме» байланысы (app_brand_links).
"""
import base64
import binascii
import datetime
import json
import os
import re
import threading
import time

import quota
import stopped

MAX_IMAGE_BYTES = 1024 * 1024
LIMITS = {"d": ("APP_IDENTIFY_PER_DEVICE", 400), "i": ("APP_IDENTIFY_PER_IP", 1500), "g": ("APP_IDENTIFY_PER_DAY", 5000)}
LINKS = "app_brand_links"
LINK_MIN_SEEN = 2          # байланыс екі бөлек рет расталғанда ғана қолданылады
INDEX_TTL = 600

# ── Атау салыстыру: mobile/src/scanner/brands.ts ішіндегі ережемен бірдей ────
_MAP = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                "a b v g d e e j z i i k l m n o p r s t u f h c ch sh sh _ y _ e yu ya".split()))
_MAP.update(zip("әғқңөұүһі", "a g k n o u u h i".split()))
_MAP.update(zip("əäáğģñńóöúüūıíïýşšçqwx", "a a a g g n n o o u u u i i i y sh sh ch k v ks".split()))
_GENERIC_WORDS = (
    "фабрика fabrika fabrica завод компания company продукт product айран ayran airan airany кефир kefir қаймақ qaimaq сүт sut "
    "milk молоко йогурт iogurt yogurt құлпынай клубника premium премиум halal халал хлеб нан чипсы chips kebab шашлык донер doner "
    "пицца pizza burger бургер кафе cafe coffee кофе sushi суши classic классик алғыс детское mango новинка сметана томат сыр масло "
    "колбаса сосиски товар акция sticks marshmallow gelatine мясо кумыс қымыз шубат тәтті tatti sweet fresh sabi baby original "
    "оригинал kazakhstan қазақстан алматы almaty астана astana")


def brand_key(s):
    out = "".join(_MAP.get(c, c) for c in str(s or "").lower()).replace("_", "")
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z0-9]+", "", out))


GENERIC = {brand_key(w) for w in _GENERIC_WORDS.split()}
_FORMS = re.compile(r"(?i)\b(жшс|жк|тоо|ип|ооо|ао|ақ|оао|зао|llp|llc|ltd|товарищество с ограниченной ответственностью|"
                    r"жауапкершілігі шектеулі серіктестігі|индивидуальный предприниматель|жеке кәсіпкер)\b\.?")


def legal_key(s):
    return brand_key(_FORMS.sub(" ", str(s or "")))


def build_index(items):
    """ҚМДБ снапшоты -> атау кілттері. Мейрамхана мен дүкен қаптама бренді болмайды, сондықтан соңғы кезекте тұрады."""
    brands, legal = {}, {}
    for it in items:
        d = it.get("data") or {}
        title = d.get("title") or d.get("title_kz") or ""
        row = {"k": it.get("k"), "d": d}
        quoted = re.findall(r"[«\"“]([^»\"”]+)[»\"”]", title) or [re.sub(r"\(.*", "", title)]
        for name in quoted:
            for part in re.split(r"[,/]", name):
                k = brand_key(part)
                if len(k) >= 4 and k not in GENERIC:
                    brands.setdefault(k, []).append(row)
        k = legal_key(d.get("legal_name"))
        if len(k) >= 4 and k not in GENERIC:
            legal.setdefault(k, []).append(row)
    return {"brands": brands, "legal": legal}


def _status(d, today, key=""):
    end = str(d.get("certificate_expires_iso") or "")[:10]
    if d.get("is_stopped"):
        return "revoked"
    if end:
        return "active" if end >= today else stopped.refine("expired", key)
    return d.get("status") if d.get("status") in ("active", "expired") else "unknown"


def _pick(rows, today):
    """Бір атаудың бірнеше жазбасы: қолданыстағысы, сосын өндіруші бірінші."""
    kind = {"manufacturer": 0, "other": 1, "store": 2, "restaurant": 3}
    # Аты тек осы бренд болатын мекеме он брендті тізген мекемеден дәлірек.
    names = lambda r: len(re.findall(r"[«\"“]", str(r["d"].get("title") or ""))) or 1
    return min(rows, key=lambda r: (_status(r["d"], today) != "active", names(r), kind.get(r["d"].get("category_type"), 1)))


def _public(row, today):
    d = row["d"]
    return {"kind": "company", "id": str(row["k"] or ""), "title": d.get("title") or "", "legal_name": d.get("legal_name") or "",
            "status": _status(d, today, row["k"]), "date_end": d.get("certificate_date_end") or "", "region": d.get("region_name") or "",
            "address": d.get("address") or "", "lat": d.get("lat"), "lon": d.get("lon"), "image_url": d.get("image_url") or ""}


def resolve(seen, index, links, today):
    """Модель көргені -> (match, item). match: brand | maker | link | guess | none."""
    names = [seen.get("brand")] + list(seen.get("other_names") or [])
    for n in names:
        rows = index["brands"].get(brand_key(n))
        if rows:
            return "brand", _public(_pick(rows, today), today)
    # Өндіруші қаптамада ЖАЗЫЛЫП тұрса ғана дәлел болады.
    maker = seen.get("maker_printed")
    rows = index["legal"].get(legal_key(maker)) or index["brands"].get(brand_key(maker))
    if maker and rows:
        return "maker", _public(_pick(rows, today), today)
    link = links.get(brand_key(seen.get("brand")))
    if link:
        rows = [r for rs in index["brands"].values() for r in rs if str(r["k"]) == link]
        if rows:
            return "link", _public(rows[0], today)
    maker = seen.get("maker_known")
    rows = index["legal"].get(legal_key(maker)) or index["brands"].get(brand_key(maker))
    if maker and rows:
        return "guess", _public(_pick(rows, today), today)
    return "none", None


# ── Gemini ───────────────────────────────────────────────────────────────────
PROMPT = (
    "Дүкендегі бір тауардың суреті. Қаптамада не ЖАЗЫЛҒАНЫН айт. Сурет төңкерілген не қиғаш болуы мүмкін.\n"
    "is_product: суретте тауар не қаптама бар ма.\n"
    "brand: ең негізгі бренд атауы, қаптамадағы жазылуымен (мысалы Natige, Slang). Тауар түрін (сүт, чипсы, кефир) бренд деп жазба. "
    "Анық көрмесең, бос қалдыр, ешқашан ойдан шығарма.\n"
    "other_names: қаптамада көрінген басқа бренд атаулары.\n"
    "product: тауар не екені, қысқа.\n"
    "maker_printed: өндіруші атауы, тек қаптамада жазылып тұрса.\n"
    "maker_known: өндірушіні қаптамадан емес, өз біліміңнен білсең, соны осында жаз; сенімді болмасаң, бос.\n"
    "halal_mark: қаптамада көрінген халал белгісі: none, qmdb (ҚМДБ, QMDB, Halal Damu), other.\n"
    "confidence: брендке сенімділік, 0-ден 1-ге дейін.")
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "is_product": {"type": "BOOLEAN"}, "brand": {"type": "STRING"},
        "other_names": {"type": "ARRAY", "items": {"type": "STRING"}}, "product": {"type": "STRING"},
        "maker_printed": {"type": "STRING"}, "maker_known": {"type": "STRING"},
        "halal_mark": {"type": "STRING", "enum": ["none", "qmdb", "other"]}, "confidence": {"type": "NUMBER"},
    },
    "required": ["is_product", "brand", "halal_mark", "confidence"],
}
_clients = {}
_cool = {}


def _paths():
    """Чат агентінің төлем ережесімен бірдей: AGENT_AI_STUDIO_ONLY болса, Vertex шақырылмайды."""
    out = []
    model = (os.environ.get("APP_IDENTIFY_MODEL") or "gemini-3.5-flash-lite").strip()
    backup = (os.environ.get("APP_IDENTIFY_BACKUP_MODEL") or "gemini-3.1-flash-lite").strip()
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    studio_only = (os.environ.get("AGENT_AI_STUDIO_ONLY") or "").strip().lower() in ("1", "true", "yes", "on")
    if key:
        out += [("studio", model), ("studio", backup)]
    if not studio_only:
        vertex = [("vertex", model), ("vertex", backup)]
        prefer = (os.environ.get("AGENT_PREFER_AI_STUDIO") or "").strip().lower() in ("1", "true", "yes")
        out = out + vertex if prefer else vertex + out
    return out


def _client(kind):
    if kind not in _clients:
        from google import genai
        opts = {"timeout": 10000}
        _clients[kind] = (genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip(), http_options=opts) if kind == "studio"
                          else genai.Client(vertexai=True, project=os.environ.get("PROJECT_ID", "momyn-t1"), location="global", http_options=opts))
    return _clients[kind]


def look(image, mime):
    """Gemini қаптамадан көргені (dict) немесе None."""
    from google.genai import types
    deadline = time.time() + 14
    for path in _paths():
        if time.time() < _cool.get(path, 0) or time.time() > deadline:
            continue
        kind, model = path
        try:
            r = _client(kind).models.generate_content(
                model=model, contents=[types.Part.from_bytes(data=image, mime_type=mime), PROMPT],
                config=types.GenerateContentConfig(temperature=0, max_output_tokens=400, response_mime_type="application/json",
                                                   response_schema=SCHEMA, thinking_config=types.ThinkingConfig(thinking_level="minimal")))
            return clean_seen(json.loads(r.text))
        except Exception as e:
            code = getattr(e, "code", None)
            print(f"[identify] {kind}:{model} failed: {type(e).__name__} {code}")
            if code in (404, 429, 503):
                _cool[path] = time.time() + (600 if code == 404 else 30)
    return None


def clean_seen(j):
    s = lambda v: re.sub(r"\s+", " ", str(v or "")).strip()[:80]
    try:
        conf = max(0.0, min(1.0, float(j.get("confidence") or 0)))
    except (TypeError, ValueError):
        conf = 0.0
    return {"is_product": bool(j.get("is_product")), "brand": s(j.get("brand")),
            "other_names": [s(x) for x in (j.get("other_names") or [])[:4] if s(x)], "product": s(j.get("product")),
            "maker_printed": s(j.get("maker_printed")), "maker_known": s(j.get("maker_known")),
            "halal_mark": j.get("halal_mark") if j.get("halal_mark") in ("qmdb", "other") else "none", "confidence": round(conf, 2)}


# ── Сервер күйі ──────────────────────────────────────────────────────────────
_state = {"at": 0.0, "index": None, "links": {}}
_lock = threading.Lock()


def _load(db):
    with _lock:
        if _state["index"] is None or time.time() - _state["at"] > INDEX_TTL:
            import sync_core
            snap = sync_core.fetch_snapshot(db, "companies") or {"items": []}
            _state["index"] = build_index(snap.get("items", []))
            try:
                _state["links"] = {d.id: (d.to_dict() or {}).get("company") for d in db.collection(LINKS).where("n", ">=", LINK_MIN_SEEN).stream()}
            except Exception as e:
                print(f"[identify] links: {type(e).__name__}")
            _state["at"] = time.time()
    return _state["index"], _state["links"]


def _admit(db, install_id, ip, today):
    limits = [("g", "all")] + ([("d", install_id)] if install_id else []) + ([("i", ip)] if ip else [])
    counts = quota.bump(db, today, [(f"s{kind}", f"identify|{value}") for kind, value in limits])
    return all(n <= int(os.environ.get(LIMITS[kind][0]) or LIMITS[kind][1]) for (kind, _), n in zip(limits, counts))


def _learn(db, seen, item):
    """Қаптамада бренд те, өндіруші де жазылып, өндіруші базада болса, байланысын есте сақтаймыз (тек мәтін)."""
    k = brand_key(seen["brand"])
    if len(k) < 4 or k in GENERIC or seen["confidence"] < 0.8:
        return
    try:
        from google.cloud import firestore
        db.collection(LINKS).document(k).set({"brand": seen["brand"], "company": item["id"], "title": item["title"],
                                              "maker": seen["maker_printed"], "n": firestore.Increment(1)}, merge=True)
    except Exception as e:
        print(f"[identify] learn: {type(e).__name__}")


def _studied(seen, item):
    """Бренді зерттелген болса, дәл осы тауарларының мәртебесі: бір брендтің бір тауары халал, екіншісі шошқа етінен болуы мүмкін."""
    try:
        import org_catalog
        from db_core import load_cache
        if not org_catalog.ready():
            return None
        load_cache()
        return org_catalog.brand_check((item or {}).get("id"), " , ".join([seen["brand"], seen["maker_printed"]] + seen["other_names"]), seen["product"])
    except Exception as e:  # зерттелген дерек ашылмаса, бұрынғы жауап өзгермейді
        print(f"[identify] studied: {type(e).__name__}")
        return None


def _same_org(item, org):
    import org_catalog
    return bool(item) and org_catalog.org_of(item["id"]) == org


def _fetch_visual_alternatives(image, mime, text_query="", product_id="", city="", limit=3):
    """Сөредегі тауар харам/мерзімі өткен/сертификатсыз болса, 3 белсенді халал баламаны табады."""
    try:
        import semantic_index as _si
        if not _si.is_semantic_index_enabled():
            return []
        if product_id:
            res = _si.find_similar_products(product_id, city=city, limit=limit, active_only=True)
            items = list(res.get("items") or [])
            if items:
                return items[:limit]
        vhits = _si.search_visual_discovery(image, mime, text_query=text_query, top_k=limit * 2, min_score=0.66)
        if not vhits:
            return []
        import org_catalog
        from db_core import load_cache
        if not org_catalog.ready():
            return []
        load_cache()
        prods_map = org_catalog._S.get("products") or {}
        out, seen_ids = [], set()
        for h in vhits:
            pid = str(h.get("product_id") or "")
            if not pid or pid == product_id or pid in seen_ids:
                continue
            p = prods_map.get(pid)
            if not p or org_catalog._is_hidden_product(p):
                continue
            code, _ = org_catalog.live_status(p)
            if code not in ("listed", "restaurant", "unlisted"):
                continue
            seen_ids.add(pid)
            out.append(org_catalog.card(p))
            if len(out) >= limit:
                break
        return out
    except Exception as e:
        print(f"[identify] alternatives warning: {type(e).__name__}: {e}")
        return []


def _resolve_visual_product(vmatch, index, today):
    """photo_verify нәтижесінен нақты өнім карточкасын (product), мекемені (item) және brand_check дерегін шығарады."""
    import org_catalog
    from db_core import load_cache
    qids = [str(q).replace("c_", "") for q in (vmatch.get("qmdb_ids") or []) if str(q).strip()]
    item = None
    if qids:
        qid_set = set(qids) | {f"c_{q}" for q in qids}
        row = next((r for rs in index["brands"].values() for r in rs if str(r["k"]) in qid_set), None)
        if row:
            item = _public(row, today)
    prod_card = None
    brand = None
    if org_catalog.ready():
        load_cache()
        p = (org_catalog._S.get("products") or {}).get(str(vmatch["product_id"]))
        if p and not org_catalog._is_hidden_product(p):
            prod_card = org_catalog.card(p, today)
            org = (org_catalog._S.get("orgs") or {}).get(p.get("o") or "") or {}
            brand = org_catalog.brand_check(
                qids[0] if qids else "",
                org.get("t") or p.get("o") or "",
                p.get("n") or "",
                today=today,
            )
    return prod_card, item, brand


def _build_screen_payload(screen):
    if not screen:
        return None
    hm = screen.get("halal_mark") if screen.get("halal_mark") in ("qmdb", "other") else "none"
    return {
        "photo_side": screen.get("photo_side", ""),
        "readability": screen.get("readability", 2.0),
        "halal_mark": hm,
        "has_haram_text": bool(screen.get("has_pork_or_alcohol", screen.get("has_haram_text"))),
        "has_pork_or_alcohol": bool(screen.get("has_pork_or_alcohol", screen.get("has_haram_text"))),
        "has_doubtful_additive": bool(screen.get("has_doubtful_additive")),
        "is_fake_logo": bool(screen.get("is_fake_logo")),
    }


def handle(db, data, install_id="", ip="", look_fn=None, load_fn=None, admit_fn=None, today=None, studied_fn=None, screen_fn=None, photo_verify_fn=None, alternatives_fn=None):
    """-> (status, payload).

    Visual-First параллель конвейер:
      1) `screen_scanner_photo` + 3072-dim `search_photo_verify` параллель орындалады (~250-400 мс).
      2) Егер `photo_verify` >= 0.90 дәлдікпен тапса -> LLM (`look`) МҮЛДЕ шақырылмайды, нақты тауар карточкасы қайтады!
      3) Табылмаса -> 2-қабат `look()` + `resolve()` + `studied`.
      4) Харам / мерзімі өткен / сертификатсыз болса -> 0 теңгелік 3 белсенді халал балама (`alternatives`) қосылады.
    """
    if not isinstance(data, dict):
        return 400, {"error": "bad_json"}
    raw, mime = data.get("image_b64"), str(data.get("image_mime") or "image/jpeg")
    if mime not in ("image/jpeg", "image/png", "image/webp") or not isinstance(raw, str) or not raw or len(raw) > MAX_IMAGE_BYTES * 4 // 3 + 16:
        return 400, {"error": "bad_image"}
    try:
        image = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        return 400, {"error": "bad_image"}
    today = today or datetime.date.today().isoformat()
    city = str(data.get("city") or "").strip()[:60]
    if not (admit_fn or _admit)(db, install_id, ip, today):
        return 429, {"error": "daily_limit"}

    t = time.time()
    want_screen = screen_fn is not None or look_fn is None
    want_verify = photo_verify_fn is not None or look_fn is None

    def _run_screen():
        if not want_screen:
            return None
        try:
            if screen_fn is not None:
                sc = screen_fn(image, mime)
            else:
                import decision_engine
                sc = decision_engine.screen_scanner_photo(image, mime) if decision_engine.is_mobile_gate_enabled() else None
            return sc if (isinstance(sc, dict) and sc.get("ok")) else None
        except Exception as e:
            print(f"[identify] screen error: {type(e).__name__}")
            return None

    def _run_verify():
        if not want_verify:
            return None
        try:
            if photo_verify_fn is not None:
                return photo_verify_fn(image, mime)
            import semantic_index as _si
            if _si.is_semantic_index_enabled():
                return _si.search_photo_verify(image, mime, allow_exact_catalog=True)
        except Exception as e:
            print(f"[identify] photo_verify error: {type(e).__name__}: {e}")
        return None

    # 1-қадам: screen + 3072-dim photo_verify параллель орындалады!
    if want_screen and want_verify:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_sc = pool.submit(_run_screen)
            f_vm = pool.submit(_run_verify)
            screen = f_sc.result()
            vmatch = f_vm.result()
    else:
        screen = _run_screen()
        vmatch = _run_verify()
    t_screen = time.time()

    screen_payload = _build_screen_payload(screen)
    if screen and (not screen.get("is_product", True) or screen.get("is_blurry") or screen.get("photo_side") == "ingredients_back"):
        hint = (
            "not_product" if not screen.get("is_product", True)
            else "blurry" if screen.get("is_blurry")
            else "ingredients_back"
        )
        seen_fast = {
            "is_product": bool(screen.get("is_product", False)),
            "brand": "",
            "other_names": [],
            "product": "",
            "maker_printed": "",
            "maker_known": "",
            "halal_mark": screen_payload["halal_mark"] if screen_payload else "none",
            "confidence": 0.0,
        }
        return 200, {
            "seen": seen_fast,
            "match": "none",
            "item": None,
            "hint": hint,
            "screen": screen_payload,
            "disclaimer": "brand_match_is_not_product_certificate",
            "ms": {"screen": int((t_screen - t) * 1000), "base": 0, "vision": 0},
        }

    index, links = (load_fn or _load)(db)
    t_index = time.time()

    # 2-қадам (Visual-First Fast Path): 3072-dim >= 0.90 дәл сәйкестік -> LLM шақырылмайды!
    photo_side = (screen or {}).get("photo_side", "") if isinstance(screen, dict) else ""
    if (
        isinstance(vmatch, dict)
        and vmatch.get("product_id")
        and float(vmatch.get("score") or 0.0) >= 0.90
        and photo_side not in ("ingredients_back", "blurry", "not_product")
    ):
        try:
            prod_card, v_item, v_brand = _resolve_visual_product(vmatch, index, today)
            if prod_card or v_item:
                seen_vis = {
                    "is_product": True,
                    "brand": (prod_card.get("org_title") if prod_card else "") or (v_item.get("title") if v_item else "") or str(vmatch.get("org_key") or ""),
                    "other_names": [],
                    "product": prod_card.get("name") if prod_card else "",
                    "maker_printed": "",
                    "maker_known": "",
                    "halal_mark": screen_payload["halal_mark"] if screen_payload else "none",
                    "confidence": round(float(vmatch.get("score") or 0.9), 2),
                }
                need_alts = bool(
                    (prod_card and prod_card.get("status") not in ("listed", "restaurant", "water"))
                    or (v_item and v_item.get("status") in ("expired", "revoked"))
                    or (screen_payload and screen_payload.get("has_pork_or_alcohol"))
                )
                alts = []
                if need_alts and (alternatives_fn is not None or look_fn is None):
                    alts = (
                        alternatives_fn(image, mime, seen_vis["product"], str(vmatch["product_id"]), city)
                        if alternatives_fn is not None
                        else _fetch_visual_alternatives(image, mime, text_query=seen_vis["product"], product_id=str(vmatch["product_id"]), city=city, limit=3)
                    )
                extra = {"screen": screen_payload} if screen_payload else {}
                return 200, {
                    "seen": seen_vis,
                    **({"product": prod_card} if prod_card else {}),
                    **({"studied": v_brand} if v_brand else {}),
                    **({"alternatives": alts} if alts else {}),
                    **extra,
                    "match": "visual",
                    "item": v_item,
                    "disclaimer": "brand_match_is_not_product_certificate",
                    "ms": {"screen": int((t_screen - t) * 1000), "base": int((t_index - t_screen) * 1000), "vision": 0},
                }
        except Exception as e:
            print(f"[identify] visual fast-path fallback: {type(e).__name__}: {e}")

    # 3-қадам (2-қабат LLM): базада фотосы жоқ/жаңа тауар болса Gemini қаптаманы оқиды
    seen = (look_fn or look)(image, mime)
    if seen is None:
        return 503, {"error": "vision_unavailable"}
    if screen_payload and seen.get("halal_mark") == "none" and screen_payload["halal_mark"] in ("qmdb", "other"):
        seen = {**seen, "halal_mark": screen_payload["halal_mark"]}
    match, item = resolve(seen, index, links, today) if seen["is_product"] else ("none", None)
    if match == "maker" and look_fn is None:
        _learn(db, seen, item)
    brand = (studied_fn or (_studied if look_fn is None else lambda *_: None))(seen, item) if seen["is_product"] else None
    if brand and brand["named"] and not _same_org(item, brand["org"]):
        # Қаптамада «Арман» да, «Акнар» да жазулы: базадағы «Арман» деген басқа мекеме емес, «Акнар» дұрыс.
        row = next((r for rs in index["brands"].values() for r in rs if str(r["k"]) in (f"c_{brand['qmdb_id']}", brand["qmdb_id"])), None)
        if row:
            match, item = "brand", _public(row, today)

    # 3b: Егер LLM бренд оқи алмаса, бірақ 1-қадамдағы photo_verify (0.88..0.90) тапқан болса -> визуалды резерв
    prod_card = None
    if (
        seen["is_product"]
        and (match == "none" or not brand)
        and isinstance(vmatch, dict)
        and vmatch.get("product_id")
        and photo_side not in ("ingredients_back", "blurry", "not_product")
    ):
        try:
            v_prod, v_item, v_brand = _resolve_visual_product(vmatch, index, today)
            if v_prod:
                prod_card = v_prod
            if match == "none" and v_item:
                match, item = "visual", v_item
            if not brand and v_brand:
                brand = v_brand
        except Exception as e:
            print(f"[identify] visual reserve error: {type(e).__name__}: {e}")

    # 4-қадам: Сөредегі тауар сертификатсыз / мерзімі өткен / харам болса -> 0 теңгелік халал баламалар
    is_non_halal = bool(
        seen["is_product"] and (
            match in ("none", "guess")
            or (item and item.get("status") in ("expired", "revoked"))
            or (brand and brand.get("verdict") in ("pork", "expired", "none"))
            or (screen_payload and screen_payload.get("has_pork_or_alcohol"))
        )
    )
    alts = []
    if is_non_halal and (alternatives_fn is not None or look_fn is None):
        alts = (
            alternatives_fn(image, mime, seen.get("product") or seen.get("brand") or "", prod_card.get("id", "") if prod_card else "", city)
            if alternatives_fn is not None
            else _fetch_visual_alternatives(
                image, mime,
                text_query=seen.get("product") or seen.get("brand") or "",
                product_id=prod_card.get("id", "") if prod_card else "",
                city=city,
                limit=3,
            )
        )

    extra = {}
    if screen_payload:
        extra["screen"] = screen_payload
        if screen.get("photo_side") == "ingredients_back" and match == "none":
            extra["hint"] = "ingredients_back"
    return 200, {
        "seen": seen,
        **({"product": prod_card} if prod_card else {}),
        **({"studied": brand} if brand else {}),
        **({"alternatives": alts} if alts else {}),
        **extra,
        "match": match,
        "item": item,
        "disclaimer": "brand_match_is_not_product_certificate",
        "ms": {"screen": int((t_screen - t) * 1000), "base": int((t_index - t_screen) * 1000), "vision": int((time.time() - t_index) * 1000)},
    }

