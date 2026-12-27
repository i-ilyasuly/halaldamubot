from google.cloud import firestore, bigquery
from datetime import datetime, timezone
from formatters import format_item_dict
import uuid
import html
import re

db = firestore.Client()
bq_client = bigquery.Client()
CACHE = {"companies": [], "ingredients": [], "loaded": False, "loaded_at": None}
CACHE_TTL_SECONDS = 43200  # 12 сағат — база крон арқылы жаңарғанда кэш автоматты түрде тазаланады

# ════════════════════════════════════════════════════════════════
# USER CACHE — Firestore reads азайту үшін (5 минут TTL)
# ════════════════════════════════════════════════════════════════
USER_CACHE = {}       # {user_id: {"data": {...}, "loaded_at": datetime}}
USER_CACHE_TTL = 300  # 5 минут

def _now():
    """Барлық жерде бір timezone: UTC. Бұл функцияны пайдалан."""
    return datetime.now(timezone.utc)

def _get_user_data(user_id):
    """
    Пайдаланушы деректерін кэштен алады.
    Кэш жоқ немесе ескі болса — Firestore-дан оқиды.
    """
    now = _now()
    cached = USER_CACHE.get(str(user_id))
    if cached:
        age = (now - cached["loaded_at"]).total_seconds()
        if age < USER_CACHE_TTL:
            return cached["data"]  # Кэштен ✅

    # Кэш жоқ немесе ескі — Firestore-дан оқимыз
    doc = db.collection("users").document(str(user_id)).get()
    data = doc.to_dict() if doc.exists else {}
    USER_CACHE[str(user_id)] = {"data": data, "loaded_at": now}
    return data

def _invalidate_user_cache(user_id):
    """Кэшті жою — деректер өзгергенде шақырылады."""
    USER_CACHE.pop(str(user_id), None)

def log_to_bigquery(user_id, action, query_text, status,
                    result_count=None, confidence=None, platform=None, gender=None):
    try:
        table_id = f"{bq_client.project}.bot_statistics.usage_logs"
        row = {
            "created_at": _now().isoformat(),
            "user_id": str(user_id),
            "action": action,
            "query": query_text[:200] if query_text else "",
            "status": status,
        }
        if result_count is not None:
            row["result_count"] = result_count
        if confidence is not None:
            row["confidence"] = confidence
        if platform is not None:
            row["platform"] = platform
        if gender is not None:
            row["gender"] = gender

        errors = bq_client.insert_rows_json(table_id, [row])
        if errors:
            print(f"BigQuery қатесі: {errors}")
    except Exception as e:
        print(f"BigQuery жүйелік қатесі: {e}")

LOADER = None  # қосымша сервері дайын көшірмені осыған қосады (base_pack.load); ботта бос


def _index_by_id(companies):
    """O(1) ID + source_ids индексі (KZ/RU ескі ID-лер де лезде табылады!)"""
    by_id = {}
    for c in companies:
        cid = str(c.get("id") or "")
        if cid:
            by_id[cid] = c
        for sid in c.get("source_ids") or []:
            s_str = str(sid or "")
            if s_str and s_str not in by_id:
                by_id[s_str] = c
    return by_id


def fill_cache(companies, ingredients, source, at):
    """Дайын тізімдерді кэшке салады; at — олардың базадан оқылған уақыты."""
    CACHE.update(companies=companies, ingredients=ingredients, companies_by_id=_index_by_id(companies),
                 source=source, loaded_at=at, loaded=True)


def load_cache(fresh=False):
    """Кэш жүктеу — CACHE_TTL_SECONDS-тан ескі болса автоматты жаңартады; fresh — көшірмесіз, базаның өзінен"""
    now = _now()
    cache_expired = (
        not CACHE["loaded"] or
        CACHE["loaded_at"] is None or
        (now - CACHE["loaded_at"]).total_seconds() > CACHE_TTL_SECONDS
    )
    if not cache_expired and not fresh:
        return  # Кэш жаңа ✅
    if LOADER and not fresh:
        LOADER()
        return

    def _with_doc_id(doc):
        # Firestore document_id-сы to_dict()-ке кірмейді — қолмен қосамыз.
        # Бұл id callback батырмасында тұрақты болуы үшін керек.
        d = doc.to_dict() or {}
        if not d.get("id"):
            d["id"] = doc.id
        return d

    # 1. Алдымен таза Gold базасынан (`enriched_companies` / `enriched_ingredients`) оқимыз
    loaded_enriched = False
    try:
        enr_comps = db.collection("enriched_companies").select([
            "id", "source_ids", "title", "title_kz", "title_ru", "legal_name",
            "brand_group_id", "region_name", "region_kz", "region_ru", "region_slug",
            "cities", "branches_by_city", "branches", "category_type", "category_names",
            "address", "map_link", "map_link_source", "lat", "lon", "image_url", "phone",
            "certificate_issued_iso", "certificate_expires_iso",
            "certificate_date_start", "certificate_date_end",
            "status", "is_active_live", "desc_clean", "overrides", "is_archived",
        ]).stream()
        enr_list = []
        for doc in enr_comps:
            d = _with_doc_id(doc)
            if d.get("is_archived"):
                continue
            # search_logic.py үйлесімділігі: Gold status/category_names -> certificate_status/categories
            d.setdefault("type", "company")
            if not d.get("certificate_status") and d.get("status"):
                d["certificate_status"] = d["status"]
            if not d.get("categories") and d.get("category_names"):
                d["categories"] = d["category_names"]
            enr_list.append(d)
        if enr_list:
            try:
                from geo_points import correct_companies
                from twins import drop_twins
                correct_companies(enr_list)
                enr_list = drop_twins(enr_list)  # қазақша және орысша екі рет жазылған мекеме бір рет көрсетіледі
            except Exception as geo_err:  # түзетілмесе де, іздеу жұмыс істей береді
                print(f"[db_core] нүкте мен қайталануды түзету іркілісі: {geo_err}")
            CACHE["companies"] = enr_list
            loaded_enriched = True
    except Exception as enr_err:
        print(f"[db_core] enriched_companies оқу іркілісі, шикі базаға ауысу: {enr_err}")

    if not loaded_enriched:
        comps = db.collection("companies").select([
            "title", "legal_name", "map_link", "address", "legal_address",
            "categories", "category", "category_type", "region", "phone",
            "certificate", "certificate_date_start", "certificate_date_end",
            "certificate_status", "is_stopped", "featured_image", "logo_image",
            "lat", "lon", "is_archived"
        ]).stream()
        CACHE["companies"] = [d for d in (_with_doc_id(c) for c in comps) if not d.get("is_archived")]

    CACHE["companies_by_id"] = _index_by_id(CACHE["companies"])
    CACHE["source"] = "enriched" if loaded_enriched else "raw"

    loaded_enr_ings = False
    try:
        enr_ings = db.collection("enriched_ingredients").select([
            "id", "code", "title", "name", "category", "status_code", "status_kz", "desc_clean"
        ]).stream()
        enr_ing_list = [_with_doc_id(i) for i in enr_ings]
        if enr_ing_list:
            CACHE["ingredients"] = enr_ing_list
            loaded_enr_ings = True
    except Exception as ing_err:
        print(f"[db_core] enriched_ingredients оқу іркілісі: {ing_err}")

    if not loaded_enr_ings:
        ings = db.collection("ingredients").select([
            "title", "slug", "name", "status", "desc"
        ]).stream()
        CACHE["ingredients"] = [_with_doc_id(i) for i in ings]

    CACHE["loaded"] = True
    CACHE["loaded_at"] = now

def clear_cache():
    global CACHE
    CACHE["companies"] = []
    CACHE["companies_by_id"] = {}
    CACHE["ingredients"] = []
    CACHE["source"] = "none"
    CACHE["loaded"] = False
    CACHE["loaded_at"] = None

def get_chat_history(user_id):
    doc = db.collection("chat_history").document(str(user_id)).get()
    if doc.exists:
        return doc.to_dict().get("history", [])
    return []

def save_chat_history(user_id, role, text):
    history = get_chat_history(user_id)
    history.append({"role": role, "parts": [text]})
    if len(history) > 20:
        history = history[-20:]
    db.collection("chat_history").document(str(user_id)).set({"history": history}, merge=True)

def add_user(user_id, first_name, username):
    db.collection("users").document(str(user_id)).set({"first_name": first_name, "username": username}, merge=True)
    _invalidate_user_cache(user_id)

def get_item_by_id(item_type_code, item_id):
    # 0. Жеке филиал ID-і (мыс: '18378#b2') болса — негізгі мекемеден дәл сол филиалды қайтарамыз
    sid = str(item_id or "")
    if item_type_code == 'c' and "#b" in sid:
        base_id, b_part = sid.split("#b", 1)
        try:
            branch_idx = int(b_part)
        except (TypeError, ValueError):
            branch_idx = 0
        if base_id and branch_idx >= 1:
            parent_item = get_item_by_id('c', base_id)
            if parent_item:
                from formatters import format_branch_item
                b_item = format_branch_item(parent_item, branch_idx)
                return b_item or parent_item
            return None

    # 1. Кэш жүктелген әрі жарамды болса, деректі жадтан жылдам іздейміз
    now = _now()
    cache_valid = (
        CACHE["loaded"] and
        CACHE["loaded_at"] is not None and
        (now - CACHE["loaded_at"]).total_seconds() <= CACHE_TTL_SECONDS
    )
    if cache_valid:
        if item_type_code == 'c':
            hit = (CACHE.get("companies_by_id") or {}).get(sid)
            if hit is not None:
                return format_item_dict(hit, "Мекеме")
            for c in CACHE["companies"]:
                if str(c.get("id")) == str(item_id) or str(item_id) in [str(x) for x in (c.get("source_ids") or [])]:
                    return format_item_dict(c, "Мекеме")
        elif item_type_code == 'i':
            for i in CACHE["ingredients"]:
                if str(i.get("id")) == str(item_id):
                    return format_item_dict(i, "Қоспа")

    # 2. Кэш ескі немесе табылмай қалса, белсенді көзге қарай Firestore-дан оқимыз
    prefer_enr = (CACHE.get("source") == "enriched")
    if item_type_code == 'c':
        colls = ("enriched_companies", "companies") if prefer_enr else ("companies", "enriched_companies")
    else:
        colls = ("enriched_ingredients", "ingredients") if prefer_enr else ("ingredients", "enriched_ingredients")
    type_name = "Мекеме" if item_type_code == 'c' else "Қоспа"
    for coll in colls:
        doc = db.collection(coll).document(str(item_id)).get()
        if doc.exists:
            data = doc.to_dict() or {}
            if not data.get("id"):
                data["id"] = doc.id
            return format_item_dict(data, type_name)
    return None

def check_access(user_id, is_symbat):
    if is_symbat:
        return True, "VIP"

    # Бот барлығына тегін, барлық мүмкіндіктер ашық.
    # Жалғыз шектеу: спам қорғаныс үшін күніне 100 сұрау.
    data = _get_user_data(user_id)  # Firestore емес, кэштен! ✅
    today_str = _now().strftime("%Y-%m-%d")
    last_date = data.get("last_search_date")
    usage = data.get("daily_searches", 0)

    if last_date != today_str:
        usage = 0

    if usage >= 100:
        return False, "SPAM_LIMIT"

    return True, None

def increment_usage(user_id):
    doc_ref = db.collection("users").document(str(user_id))
    doc = doc_ref.get()
    today_str = _now().strftime("%Y-%m-%d")

    if doc.exists:
        data = doc.to_dict()
        if data.get("last_search_date") == today_str:
            new_usage = data.get("daily_searches", 0) + 1
        else:
            new_usage = 1
        doc_ref.set({"daily_searches": new_usage, "last_search_date": today_str}, merge=True)
    else:
        doc_ref.set({
            "first_name": "Inline User",
            "username": "hidden",
            "daily_searches": 1,
            "last_search_date": today_str
        }, merge=True)
    _invalidate_user_cache(user_id)  # Деректер өзгерді — кэшті тазала ✅

def get_user_gender(user_id):
    data = _get_user_data(user_id)
    return data.get("gender")

def set_user_gender(user_id, gender):
    db.collection("users").document(str(user_id)).set({"gender": gender}, merge=True)
    _invalidate_user_cache(user_id)

def get_user_language(user_id):
    """Қолданушының тілін алу. Әдепкі: 'kz'"""
    data = _get_user_data(user_id)  # Firestore емес, кэштен! ✅
    return data.get("language", "kz")

def set_user_language(user_id, lang):
    """Қолданушының тілін сақтау. lang: 'kz' немесе 'ru'"""
    db.collection("users").document(str(user_id)).set({"language": lang}, merge=True)
    _invalidate_user_cache(user_id)  # Деректер өзгерді — кэшті тазала ✅


def get_user_city(user_id):
    """Қолданушының базада сақталған қаласын алу (жоқ болса None)."""
    data = _get_user_data(user_id)
    city = (data.get("city") or "").strip()
    return city or None


def set_user_city(user_id, city):
    """Қолданушының қаласын базаға сақтау (немесе бос жолмен тазалау)."""
    clean_city = str(city or "").strip()[:80]
    db.collection("users").document(str(user_id)).set({"city": clean_city}, merge=True)
    _invalidate_user_cache(user_id)

def save_search_session(user_id, items):
    """Іздеу нәтижелерін уақытша сақтау (пагинация үшін)"""
    session_id = uuid.uuid4().hex[:12]
    data = [{"t": i.get('type', ''), "id": i['id'], "c": i.get('confidence', 'exact')} for i in items]
    db.collection("search_sessions").document(session_id).set({
        "user_id": str(user_id),
        "items": data,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return session_id

def get_search_session(session_id):
    """Сақталған іздеу нәтижелерін алу"""
    doc = db.collection("search_sessions").document(session_id).get()
    if doc.exists:
        return doc.to_dict().get("items", [])
    return []


# ════════════════════════════════════════════════════════════════
# ҚАРА ТІЗІМ — ҚМДБ логотипін заңсыз пайдаланғандар (illegal_logo_violators)
# ════════════════════════════════════════════════════════════════

def _normalize_brand_text(text):
    """Кіші әріп, әріп/сан емес таңбалардың орнына бос орын."""
    return " ".join(re.sub(r"[\W_]+", " ", (text or "").lower()).split())


def _brand_matches(brand, product_name):
    """Бренд өнім атауында тұтас сөз(дер) ретінде кездессе ғана True.
    Мысалы: "Mars" → "Mars chocolate" сәйкес, "Marsala" сәйкес емес."""
    b = _normalize_brand_text(brand)
    n = _normalize_brand_text(product_name)
    return bool(b) and f" {b} " in f" {n} "


_VIOLATORS_CACHE = {"ts": 0.0, "rows": None, "db_id": None}
_VIOLATORS_CACHE_TTL = 600.0


def _get_violators_rows():
    import time as _t
    now = _t.time()
    cur_db_id = id(db)
    if (
        _VIOLATORS_CACHE["rows"] is not None
        and _VIOLATORS_CACHE["db_id"] == cur_db_id
        and (now - _VIOLATORS_CACHE["ts"]) < _VIOLATORS_CACHE_TTL
    ):
        return _VIOLATORS_CACHE["rows"]
    rows = []
    results = db.collection("illegal_logo_violators").where("certified_at", "==", None).stream()
    for doc in results:
        rows.append(doc.to_dict() or {})
    _VIOLATORS_CACHE["rows"] = rows
    _VIOLATORS_CACHE["ts"] = now
    _VIOLATORS_CACHE["db_id"] = cur_db_id
    return rows


def check_violators_db(product_name, lang="kz"):
    """
    ҚМДБ Халал логотипін заңсыз пайдаланған мекемелер мен брендтерді тексереді (10 мин RAM кэшпен).
    """
    try:
        rows = _get_violators_rows()
        for data in rows:
            if _brand_matches(data.get("brand_name"), product_name):
                brand_html = html.escape(str(data.get("brand_name") or ""), quote=False)
                confirmed_at = html.escape(str(data.get("confirmed_at") or ""), quote=False)
                if lang == "ru":
                    return (
                        f"🚫 <b>ВНИМАНИЕ!</b>\n\n"
                        f"«{brand_html}» — уличён в <b>незаконном использовании</b> "
                        f"логотипа ДУМК Халал Даму.\n\n"
                        f"📅 Дата: {confirmed_at}\n"
                        f"❌ Сертификат ДУМК: <b>ОТСУТСТВУЕТ</b>\n\n"
                        f"Не можем подтвердить халяльность."
                    )
                return (
                    f"🚫 <b>НАЗАР АУДАРЫҢЫЗ!</b>\n\n"
                    f"«{brand_html}» — ҚМДБ Халал Даму логотипін "
                    f"<b>ЗАҢСЫЗ пайдаланғаны</b> анықталған.\n\n"
                    f"📅 Анықталған: {confirmed_at}\n"
                    f"❌ Ресми ҚМДБ сертификаты: <b>ЖОҚ</b>\n\n"
                    f"Бұл өнімнің халал екендігіне кепілдік бере алмаймыз."
                )
        return None
    except Exception as e:
        print(f"[violators] check_violators_db қате: {e}")
        return None
