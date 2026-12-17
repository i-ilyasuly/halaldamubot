"""
data_enrichment.py — ҚМДБ Halal Damu базасына арналған Medallion (Bronze → Silver → Gold)
деректерді тазарту, байыту, инкременталды хэш-синхрондау және gemini-embedding-2 (768-dim MRL)
векторлық конвейері.
"""

import hashlib
import html
import math
import os
import re
import time
from datetime import datetime, timezone

EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_DIMS = 768  # MRL 768-dim: 4x жылдам әрі ықшам, сапасы ~3072-ге тең
EMBEDDING_BATCH_SIZE = 40

_GENAI_EMBED_CLIENT = None
_GENAI_EMBED_KEY = None

CATEGORY_TYPE_LABELS_KZ = {
    "restaurant": "Тамақтану орны (кафе/мейрамхана/фастфуд)",
    "manufacturer": "Өндіруші (зауыт/фабрика)",
    "store": "Дүкен / сауда орны",
    "other": "Мекеме / өнім",
}

CATEGORY_SYNONYMS = {
    "сүт": "сүт, молоко, айран, кефир, қаймақ, сметана, йогурт, сүзбе, творог, ірімшік, сыр, май",
    "молоч": "сүт, молоко, айран, кефир, қаймақ, сметана, йогурт, сүзбе, творог, ірімшік, сыр",
    "ет": "ет, мясо, сиыр еті, жылқы еті, қой еті, қасапхана, мясная лавка",
    "мяс": "ет, мясо, сиыр еті, жылқы еті, қой еті, қасапхана",
    "шұжық": "шұжық, колбаса, сосиски, сардельки, деликатес, қазы, шұжық өнімдері",
    "колбас": "шұжық, колбаса, сосиски, сардельки, деликатес, қазы",
    "құс": "құс еті, тауық, курица, птица, бройлер, үйрек, күркетауық",
    "птиц": "құс еті, тауық, курица, птица, бройлер",
    "кондитер": "тәттілер, кондитер, торт, пирожное, печенье, шоколад, кәмпит, сладости, выпечка, десерт",
    "тәтті": "тәттілер, кондитер, торт, печенье, шоколад, кәмпит, сладости, десерт",
    "фастфуд": "фастфуд, донер, дөнер, шаурма, бургер, пицца, суши, ролл, fast food",
    "тамақтан": "кафе, мейрамхана, ресторан, асхана, тамақтану орны, қоғамдық тамақтану, столовая",
    "общепит": "кафе, мейрамхана, ресторан, асхана, тамақтану орны, столовая",
    "жартылай": "жартылай фабрикат, полуфабрикаты, манты, пельмени, тұшпара, котлет, самса",
    "полуфабрик": "жартылай фабрикат, полуфабрикаты, манты, пельмени, тұшпара, котлет",
    "сусын": "сусын, напитки, шырын, сок, шай, чай, кофе, лимонад, балмұздақ",
    "напит": "сусын, напитки, шырын, сок, шай, чай, кофе, лимонад",
    "балмұздақ": "балмұздақ, мороженое, ice cream, десерт",
    "морожен": "балмұздақ, мороженое, ice cream, десерт",
    "нан": "нан, хлеб, бәліш, выпечка, наубайхана, пекарня, ұн",
    "хлеб": "нан, хлеб, выпечка, наубайхана, пекарня",
    "дәмдеуіш": "дәмдеуіш, специи, приправы, соус, кетчуп, майонез",
}


def _strip_html(text) -> str:
    if not text:
        return ""
    s = html.unescape(str(text))
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"</p>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _clean_title_value(raw_title, legal_name="") -> str:
    t = html.unescape(str(raw_title or "")).strip()
    # ҚМДБ базасында 50 мекеменің title өрісі жай "–" сызықша болып тұр
    if not t or t in ("–", "-", "—", ".", "null", "None"):
        t = html.unescape(str(legal_name or "")).strip()
    t = re.sub(r"\s+", " ", t).strip()
    return t or "Белгісіз"


def parse_iso_or_dot_date(raw_date):
    """
    '2027-06-04' немесе '04.06.2027' форматын (iso_yyyy_mm_dd, display_dd_mm_yyyy) жұбына айналдырады.
    """
    if not raw_date:
        return "", ""
    s = str(raw_date).strip()
    if not s or s.lower() in ("none", "null"):
        return "", ""
    # YYYY-MM-DD (немесе ISO timestamp)
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        y, mo, d = m_iso.groups()
        return f"{y}-{mo}-{d}", f"{d}.{mo}.{y}"
    # DD.MM.YYYY
    m_dot = re.match(r"^(\d{2})\.(\d{2})\.(\d{4})", s)
    if m_dot:
        d, mo, y = m_dot.groups()
        return f"{y}-{mo}-{d}", f"{d}.{mo}.{y}"
    return "", s


def extract_certificate_dates(raw_doc: dict):
    """
    ҚМДБ базасындағы 100% мекемеде бар `certificate.issued_at` / `certificate.expires_at`
    және ескі `certificate_date_start` / `certificate_date_end` өрістерін біріктіреді.
    Қайтарады: (issued_iso, expires_iso, display_start, display_end, cert_number)
    """
    cert = raw_doc.get("certificate") if isinstance(raw_doc.get("certificate"), dict) else {}
    raw_start = cert.get("issued_at") or raw_doc.get("certificate_date_start") or ""
    raw_end = cert.get("expires_at") or raw_doc.get("certificate_date_end") or ""
    cert_num = str(cert.get("number") or raw_doc.get("registration_number") or "").strip()

    issued_iso, disp_start = parse_iso_or_dot_date(raw_start)
    expires_iso, disp_end = parse_iso_or_dot_date(raw_end)
    return issued_iso, expires_iso, disp_start, disp_end, cert_num


def compute_live_status(raw_doc: dict, expires_iso: str, today_iso: str = None) -> tuple:
    """
    Сертификат статусын нақты бүгінгі күнмен салыстырып анықтайды.
    Қайтарады: (canonical_status, is_active_live)
      canonical_status ∈ {'active', 'expired', 'revoked'}
    """
    if raw_doc.get("is_stopped") is True:
        return "revoked", False
    raw_st = str(raw_doc.get("certificate_status") or "active").strip().lower()
    if raw_st in ("revoked", "stopped", "cancelled"):
        return "revoked", False
    if raw_st == "expired":
        return "expired", False
    if expires_iso:
        if not today_iso:
            today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if expires_iso < today_iso:
            return "expired", False
    return ("active", True) if raw_st == "active" else (raw_st or "unknown", False)


def make_brand_group_id(title: str, legal_name: str = "") -> str:
    """
    Көп филиалды брендтерді («Shaurma Food» / «SF | Shaurma Food», «Coffee Original»)
    бір канондық бренд тобына біріктіреді (әр филиалдың өз сертификаты сақталады!).
    """
    base = html.unescape(str(title or legal_name or "")).lower()
    base = re.sub(r'[«»"„“”\'`]+', " ", base)
    # "sf | shaurma food" → "shaurma food"
    if "|" in base:
        parts = [p.strip() for p in base.split("|") if p.strip()]
        if parts:
            base = max(parts, key=len)
    # Қала/филиал қосымшаларын алып тастаймыз (мыс: "hani қарағанды")
    base = re.sub(
        r"\b(алматы|астана|шымкент|қарағанды|караганда|ақтөбе|актобе|атырау|ақтау|актау|"
        r"павлодар|семей|өскемен|усть-каменогорск|тараз|қостанай|костанай|қызылорда|"
        r"орал|уральск|петропавл|түркістан|туркестан|көкшетау|талдықорған|филиал|№\d+)\b",
        " ",
        base,
    )
    base = re.sub(r"[^a-zа-яәіңғүұқөһ0-9]+", "-", base).strip("-")
    return base[:64] or "unknown"


def _extract_region_info(raw_doc: dict):
    reg = raw_doc.get("region")
    if isinstance(reg, dict) and reg.get("name"):
        return str(reg.get("name", "")).strip(), str(reg.get("base_slug") or reg.get("slug") or "").strip()
    regs = raw_doc.get("regions")
    if isinstance(regs, list) and regs:
        first = regs[0]
        if isinstance(first, dict) and first.get("name"):
            return str(first.get("name", "")).strip(), str(first.get("base_slug") or first.get("slug") or "").strip()
        if isinstance(first, str):
            return first.strip(), ""
    return "", ""


def _extract_category_names(raw_doc: dict) -> list:
    names = []
    cats = raw_doc.get("categories")
    if isinstance(cats, list):
        for c in cats:
            if isinstance(c, dict) and c.get("name"):
                names.append(str(c["name"]).strip())
            elif isinstance(c, str) and c.strip():
                names.append(c.strip())
    elif isinstance(raw_doc.get("category"), str) and raw_doc["category"].strip():
        names.append(raw_doc["category"].strip())
    return list(dict.fromkeys(names))


def _extract_coords_safe(raw_doc: dict):
    lat = raw_doc.get("lat")
    lon = raw_doc.get("lon")
    try:
        if lat is not None and lon is not None:
            return float(lat), float(lon)
    except (TypeError, ValueError):
        pass
    map_link = str(raw_doc.get("map_link") or "").strip()
    if map_link:
        try:
            from search_logic import extract_coords
            coords = extract_coords(map_link)
            if coords and len(coords) == 2:
                return float(coords[0]), float(coords[1])
        except Exception:
            pass
    return None, None


def _extract_image_url(raw_doc: dict) -> str:
    for key in ("featured_image", "logo_image"):
        val = raw_doc.get(key)
        if isinstance(val, dict):
            u = val.get("medium") or val.get("full") or val.get("thumbnail") or ""
            if u:
                return str(u).strip()
        elif isinstance(val, str) and val.startswith(("http://", "https://")):
            return val.strip()
    return ""


def normalize_company_silver(raw_doc: dict, doc_id: str = None, today_iso: str = None) -> dict:
    """
    Bronze (шикі ҚМДБ API) → Silver (тазартылған, нормаланған канондық мекеме).
    """
    cid = str(doc_id or raw_doc.get("id") or "").strip()
    legal_name = html.unescape(str(raw_doc.get("legal_name") or "")).strip()
    title = _clean_title_value(raw_doc.get("title"), legal_name)
    issued_iso, expires_iso, disp_start, disp_end, cert_num = extract_certificate_dates(raw_doc)
    status, is_active_live = compute_live_status(raw_doc, expires_iso, today_iso=today_iso)
    region_name, region_slug = _extract_region_info(raw_doc)
    cat_names = _extract_category_names(raw_doc)
    cat_type = str(raw_doc.get("category_type") or "other").strip().lower()
    if cat_type not in CATEGORY_TYPE_LABELS_KZ:
        cat_type = "other"
    phone = str(raw_doc.get("phone") or "").strip()
    address = _strip_html(raw_doc.get("address") or raw_doc.get("legal_address") or "")
    map_link = str(raw_doc.get("map_link") or "").strip()
    lat, lon = _extract_coords_safe(raw_doc)
    image_url = _extract_image_url(raw_doc)
    desc_clean = _strip_html(raw_doc.get("desc") or "")

    return {
        "id": cid,
        "type": "company",
        "title": title,
        "legal_name": legal_name,
        "brand_group_id": make_brand_group_id(title, legal_name),
        "phone": phone,
        "region_name": region_name,
        "region_slug": region_slug,
        "category_type": cat_type,
        "category_names": cat_names,
        "address": address,
        "map_link": map_link,
        "lat": lat,
        "lon": lon,
        "certificate_issued_iso": issued_iso,
        "certificate_expires_iso": expires_iso,
        "certificate_date_start": disp_start,
        "certificate_date_end": disp_end,
        "certificate_number": cert_num,
        "status": status,
        "is_active_live": is_active_live,
        "image_url": image_url,
        "desc_clean": desc_clean,
        "is_archived": bool(raw_doc.get("is_archived", False)),
    }


def normalize_ingredient_silver(raw_doc: dict, doc_id: str = None) -> dict:
    """
    Bronze (шикі Е-қоспалар API) → Silver (кириллица/HTML тазартылған қоспа).
    """
    iid = str(doc_id or raw_doc.get("id") or "").strip()
    raw_title = str(raw_doc.get("title") or raw_doc.get("slug") or "").strip()
    # Кириллица 'Е'/'е' → латын 'E'
    code = re.sub(r"^[ЕеEe]\s*-?\s*", "E", raw_title).upper()
    name = _strip_html(raw_doc.get("name") or "")
    category = _strip_html(raw_doc.get("category") or "")
    desc_clean = _strip_html(raw_doc.get("desc") or "")

    raw_st = raw_doc.get("status")
    st_name = ""
    if isinstance(raw_st, dict):
        st_name = str(raw_st.get("name") or raw_st.get("title") or "").strip()
    elif isinstance(raw_st, str):
        st_name = raw_st.strip()

    st_lower = st_name.lower()
    if "халяль" in st_lower or "рұқсат" in st_lower or "разреш" in st_lower:
        status_code = "halal"
        status_kz = "Рұқсат етілген (Халал)"
    elif "харам" in st_lower or "запрещ" in st_lower or "тыйым" in st_lower:
        status_code = "haram"
        status_kz = "Харам (Тыйым салынған)"
    else:
        status_code = "suspicious"
        status_kz = "Күмәнді"

    return {
        "id": iid,
        "type": "ingredient",
        "code": code,
        "title": code or raw_title,
        "name": name,
        "category": category,
        "status_code": status_code,
        "status_kz": status_kz,
        "desc_clean": desc_clean,
    }


def _collect_synonyms(cat_names: list, cat_type: str) -> str:
    joined = " ".join(cat_names).lower() + " " + cat_type.lower()
    found = []
    for key, syn in CATEGORY_SYNONYMS.items():
        if key in joined:
            found.append(syn)
    if cat_type == "restaurant" and not found:
        found.append(CATEGORY_SYNONYMS["тамақтан"])
    return ", ".join(dict.fromkeys(found))


def build_canonical_company_card(silver_doc: dict, overrides: dict = None) -> str:
    """
    Gold Layer: gemini-embedding-2 үшін шуы жоқ (бос өрістерсіз!) таза семантикалық төлқұжат.
    `overrides` ішіндегі біздің өз біліміміз (жұмыс уақыты, жеткізу, синонимдер, ескертпелер)
    ҚМДБ API жаңарғанда өшпей, осы жерде автоматты қосылады!
    """
    ov = overrides if isinstance(overrides, dict) else {}
    lines = []

    title = ov.get("display_title") or silver_doc.get("title") or ""
    legal = silver_doc.get("legal_name") or ""
    if legal and legal.lower() != title.lower():
        lines.append(f"Мекеме: {title} ({legal})")
    else:
        lines.append(f"Мекеме: {title}")

    cat_type_lbl = CATEGORY_TYPE_LABELS_KZ.get(silver_doc.get("category_type", "other"), "Мекеме")
    cats = silver_doc.get("category_names") or []
    if cats:
        lines.append(f"Түрі: {cat_type_lbl} | Санаты: {', '.join(cats)}")
    else:
        lines.append(f"Түрі: {cat_type_lbl}")

    region = silver_doc.get("region_name") or ""
    address = silver_doc.get("address") or ""
    if region and address:
        lines.append(f"Аймақ: {region} | Мекенжайы: {address[:350]}")
    elif region:
        lines.append(f"Аймақ: {region}")
    elif address:
        lines.append(f"Мекенжайы: {address[:350]}")

    status_map = {"active": "Белсенді Халал", "expired": "Мерзімі аяқталған", "revoked": "Қайтарып алынған"}
    st_lbl = status_map.get(silver_doc.get("status", ""), silver_doc.get("status", ""))
    exp = silver_doc.get("certificate_date_end") or silver_doc.get("certificate_expires_iso") or ""
    if exp:
        lines.append(f"ҚМДБ Халал сертификаты: {st_lbl} ({exp} дейін)")
    else:
        lines.append(f"ҚМДБ Халал сертификаты: {st_lbl}")

    if silver_doc.get("phone"):
        lines.append(f"Телефон: {silver_doc['phone']}")

    syns = _collect_synonyms(cats, silver_doc.get("category_type", "other"))
    extra_aliases = ov.get("aliases") or ov.get("keywords") or ""
    if isinstance(extra_aliases, list):
        extra_aliases = ", ".join(str(x) for x in extra_aliases if x)
    all_syns = ", ".join(x for x in (syns, str(extra_aliases).strip()) if x)
    if all_syns:
        lines.append(f"Іздеу кілт сөздері: {all_syns}")

    desc = silver_doc.get("desc_clean") or ""
    if desc:
        lines.append(f"Өнімдер мен сипаттама: {desc[:600]}")

    # Біздің өз қосымша біліміміз (company_overrides)
    custom_notes = ov.get("notes") or ov.get("description") or ""
    if custom_notes:
        lines.append(f"Қосымша ақпарат: {str(custom_notes).strip()[:500]}")
    if ov.get("working_hours"):
        lines.append(f"Жұмыс уақыты: {ov['working_hours']}")
    if ov.get("delivery"):
        lines.append(f"Жеткізу: {ov['delivery']}")

    return "\n".join(lines).strip()


def build_company_product_chunks(silver_doc: dict, chunk_chars: int = 500) -> list:
    """
    Егер мекеменің `desc_clean` өрісі 500+ таңба болса (мыс: «ЭМИЛЬ» 40 өнім тізімі),
    оны контекстті жоғалтпай жеке өнім-чанктарға бөледі.
    """
    desc = (silver_doc.get("desc_clean") or "").strip()
    if len(desc) <= chunk_chars:
        return []
    header = f"Мекеме: {silver_doc.get('title')} ({', '.join(silver_doc.get('category_names') or [])}, {silver_doc.get('region_name') or ''})"
    chunks = []
    start = 0
    idx = 1
    step = max(200, chunk_chars - 80)
    while start < len(desc):
        piece = desc[start : start + chunk_chars].strip()
        if piece:
            chunks.append(f"{header}\nӨнімдер бөлігі #{idx}: {piece}")
            idx += 1
        start += step
    return chunks


def build_canonical_ingredient_card(silver_ing: dict, overrides: dict = None) -> str:
    ov = overrides if isinstance(overrides, dict) else {}
    lines = [
        f"Тағамдық қоспа: {silver_ing.get('code')} — {silver_ing.get('name')}",
        f"ҚМДБ Халал мәртебесі: {silver_ing.get('status_kz')}",
    ]
    if silver_ing.get("category"):
        lines.append(f"Санаты: {silver_ing['category']}")
    if silver_ing.get("desc_clean"):
        lines.append(f"Түсіндірме: {silver_ing['desc_clean']}")
    if ov.get("notes"):
        lines.append(f"Қосымша ақпарат: {ov['notes']}")
    return "\n".join(lines).strip()


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


# ════════════════════════════════════════════════════════════════
# GEMINI-EMBEDDING-2 (768-dim MRL + L2 Normalization)
# ════════════════════════════════════════════════════════════════

def _get_genai_embed_client():
    global _GENAI_EMBED_CLIENT, _GENAI_EMBED_KEY
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if _GENAI_EMBED_CLIENT is not None and _GENAI_EMBED_KEY == api_key:
        return _GENAI_EMBED_CLIENT
    try:
        from google import genai
        _GENAI_EMBED_CLIENT = genai.Client(api_key=api_key)
        _GENAI_EMBED_KEY = api_key
        return _GENAI_EMBED_CLIENT
    except Exception as e:
        print(f"[data_enrichment] google-genai client init failed: {e}")
        return None


def _l2_normalize(vec: list) -> list:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return list(vec)
    return [x / norm for x in vec]


def embed_texts_gemini2(texts: list, task_type: str = "RETRIEVAL_DOCUMENT",
                        output_dimensionality: int = EMBEDDING_DIMS) -> list:
    """
    gemini-embedding-2 арқылы мәтіндер тізімін 768-dim (MRL, L2-normalised) векторларға айналдырады.
    Қате немесе API кілт жоқ болса None қайтарады (бот құламайды!).
    """
    if not texts:
        return []
    client = _get_genai_embed_client()
    if client is None:
        return None

    try:
        from google.genai import types as gtypes
        config = gtypes.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=output_dimensionality,
        )
        wrap_content = lambda t: gtypes.Content(parts=[gtypes.Part.from_text(text=str(t))])
    except Exception:
        config = {"task_type": task_type, "output_dimensionality": output_dimensionality}
        wrap_content = lambda t: {"parts": [{"text": str(t)}]}

    all_vecs = []
    for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = texts[i : i + EMBEDDING_BATCH_SIZE]
        batch_contents = [wrap_content(t) for t in batch]
        last_err = None
        for attempt in range(3):
            try:
                resp = client.models.embed_content(
                    model=EMBEDDING_MODEL,
                    contents=batch_contents,
                    config=config,
                )
                for emb in resp.embeddings:
                    all_vecs.append(_l2_normalize(list(emb.values)))
                last_err = None
                break
            except Exception as e:
                last_err = e
                msg = str(e).lower()
                if any(k in msg for k in ("429", "resource_exhausted", "503", "unavailable")):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
        if last_err is not None:
            print(f"[data_enrichment] embed_texts_gemini2 қате: {last_err}")
            return None
    return all_vecs


def embed_query_gemini2(query: str, output_dimensionality: int = EMBEDDING_DIMS):
    vecs = embed_texts_gemini2([query], task_type="RETRIEVAL_QUERY", output_dimensionality=output_dimensionality)
    return vecs[0] if vecs else None


def cosine_similarity(vec_a: list, vec_b: list) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    return sum(a * b for a, b in zip(vec_a, vec_b))


# ════════════════════════════════════════════════════════════════
# HYBRID SEARCH + RRF (Metadata Pre-Filter + Keyword + Vector)
# ════════════════════════════════════════════════════════════════

def hybrid_search_enriched(query: str, enriched_docs: list,
                           city: str = None, category_type: str = None,
                           active_only: bool = False, top_k: int = 10,
                           query_vector: list = None) -> list:
    """
    Алыптар қолданатын Hybrid Search + Reciprocal Rank Fusion (RRF):
    1) Metadata Pre-Filter (is_archived, active_only, city/region, category_type)
    2) Exact/Keyword ранжирлеу + Vector Cosine Similarity (gemini-embedding-2)
    3) RRF біріктіру + белсенді сертификатқа басымдық
    """
    q_low = (query or "").strip().lower()
    q_tokens = [tok for tok in re.split(r"[^a-zа-яәіңғүұқөһ0-9]+", q_low) if len(tok) >= 2]
    city_low = (city or "").strip().lower()
    cat_type_low = (category_type or "").strip().lower()

    # 1. Metadata Pre-Filter
    filtered = []
    for doc in enriched_docs:
        if doc.get("is_archived"):
            continue
        if active_only and not doc.get("is_active_live"):
            continue
        if cat_type_low and doc.get("category_type") != cat_type_low:
            continue
        if city_low:
            reg = (doc.get("region_name") or "").lower()
            addr = (doc.get("address") or "").lower()
            if city_low not in reg and city_low not in addr:
                continue
        filtered.append(doc)

    if not filtered:
        return []

    # 2. Keyword scoring
    kw_scored = []
    for idx, doc in enumerate(filtered):
        title_low = (doc.get("title") or "").lower()
        legal_low = (doc.get("legal_name") or "").lower()
        card_low = (doc.get("canonical_card") or "").lower()
        score = 0.0
        if q_low:
            if q_low == title_low or q_low == legal_low:
                score += 10.0
            elif q_low in title_low or q_low in legal_low:
                score += 5.0
            for tok in q_tokens:
                if tok in title_low:
                    score += 2.0
                elif tok in card_low:
                    score += 0.8
        if score > 0:
            kw_scored.append((score, idx))
    kw_scored.sort(key=lambda x: x[0], reverse=True)
    kw_rank = {idx: rank + 1 for rank, (_, idx) in enumerate(kw_scored[:100])}

    # 3. Vector scoring (if query_vector available)
    vec_rank = {}
    if query_vector:
        vec_scored = []
        for idx, doc in enumerate(filtered):
            emb = doc.get("embedding")
            if emb:
                sim = cosine_similarity(query_vector, emb)
                if sim > 0.25:
                    vec_scored.append((sim, idx))
        vec_scored.sort(key=lambda x: x[0], reverse=True)
        vec_rank = {idx: rank + 1 for rank, (_, idx) in enumerate(vec_scored[:100])}

    # 4. Reciprocal Rank Fusion (k=60)
    candidate_idxs = set(kw_rank.keys()) | set(vec_rank.keys())
    if not candidate_idxs and not q_low:
        candidate_idxs = set(range(min(len(filtered), top_k * 2)))

    fused = []
    for idx in candidate_idxs:
        rrf = 0.0
        if idx in kw_rank:
            rrf += 1.0 / (60.0 + kw_rank[idx])
        if idx in vec_rank:
            rrf += 1.0 / (60.0 + vec_rank[idx])
        if filtered[idx].get("is_active_live"):
            rrf *= 1.15
        fused.append((rrf, filtered[idx]))

    fused.sort(key=lambda x: x[0], reverse=True)
    return [doc for _, doc in fused[:top_k]]


# ════════════════════════════════════════════════════════════════
# INCREMENTAL FIRESTORE SYNC (Bronze → Silver → Gold)
# ════════════════════════════════════════════════════════════════

def _wrap_firestore_vector(vec: list):
    try:
        from google.cloud.firestore_v1.vector import Vector
        return Vector(vec)
    except Exception:
        return vec


def run_enrichment_pipeline(db, embed: bool = True, max_embed_per_run: int = 500) -> dict:
    """
    Күнделікті инкременталды Silver + Gold + gemini-embedding-2 синхрондау.
    Тек `content_hash` өзгерген немесе векторы жоқ жазбаларды ғана эмбеддинг жасайды!
    Негізгі `companies` / `ingredients` коллекцияларына зиян тигізбейді.
    """
    stats = {
        "companies_processed": 0,
        "companies_embedded": 0,
        "ingredients_processed": 0,
        "ingredients_embedded": 0,
        "skipped_unchanged": 0,
    }
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # 1. Өз біліміміз (company_overrides) — бар болса оқимыз
    overrides_map = {}
    try:
        for ov_doc in db.collection("company_overrides").stream():
            overrides_map[ov_doc.id] = ov_doc.to_dict() or {}
    except Exception:
        pass

    # 2. Қолданыстағы enriched хэштерді оқу (инкременталды тексеріс үшін)
    existing_comp_hashes = {}
    try:
        for doc in db.collection("enriched_companies").select(["content_hash", "has_embedding"]).stream():
            d = doc.to_dict() or {}
            existing_comp_hashes[doc.id] = (d.get("content_hash"), bool(d.get("has_embedding")))
    except Exception:
        pass

    # 3. Companies: Bronze → Silver → Gold
    to_write_companies = []
    need_embed_indices = []
    for raw_doc in db.collection("companies").stream():
        raw = raw_doc.to_dict() or {}
        silver = normalize_company_silver(raw, doc_id=raw_doc.id, today_iso=today_iso)
        card = build_canonical_company_card(silver, overrides=overrides_map.get(raw_doc.id))
        chash = compute_content_hash(card)
        silver["canonical_card"] = card
        silver["content_hash"] = chash
        silver["updated_at_iso"] = today_iso
        stats["companies_processed"] += 1

        prev_hash, prev_has_emb = existing_comp_hashes.get(raw_doc.id, (None, False))
        if prev_hash == chash and (prev_has_emb or not embed):
            stats["skipped_unchanged"] += 1
            continue

        to_write_companies.append((raw_doc.id, silver))
        if embed and len(need_embed_indices) < max_embed_per_run:
            need_embed_indices.append(len(to_write_companies) - 1)

    if embed and need_embed_indices:
        cards_to_embed = [to_write_companies[i][1]["canonical_card"] for i in need_embed_indices]
        vecs = embed_texts_gemini2(cards_to_embed, task_type="RETRIEVAL_DOCUMENT")
        if vecs and len(vecs) == len(need_embed_indices):
            for pos, vec in zip(need_embed_indices, vecs):
                to_write_companies[pos][1]["embedding"] = _wrap_firestore_vector(vec)
                to_write_companies[pos][1]["has_embedding"] = True
                stats["companies_embedded"] += 1

    # Batch write enriched_companies
    for i in range(0, len(to_write_companies), 350):
        batch = db.batch()
        for doc_id, payload in to_write_companies[i : i + 350]:
            ref = db.collection("enriched_companies").document(doc_id)
            batch.set(ref, payload, merge=True)
        batch.commit()

    # 4. Ingredients: Bronze → Silver → Gold
    existing_ing_hashes = {}
    try:
        for doc in db.collection("enriched_ingredients").select(["content_hash", "has_embedding"]).stream():
            d = doc.to_dict() or {}
            existing_ing_hashes[doc.id] = (d.get("content_hash"), bool(d.get("has_embedding")))
    except Exception:
        pass

    to_write_ings = []
    need_embed_ing_idx = []
    for raw_doc in db.collection("ingredients").stream():
        raw = raw_doc.to_dict() or {}
        silver = normalize_ingredient_silver(raw, doc_id=raw_doc.id)
        card = build_canonical_ingredient_card(silver)
        chash = compute_content_hash(card)
        silver["canonical_card"] = card
        silver["content_hash"] = chash
        silver["updated_at_iso"] = today_iso
        stats["ingredients_processed"] += 1

        prev_hash, prev_has_emb = existing_ing_hashes.get(raw_doc.id, (None, False))
        if prev_hash == chash and (prev_has_emb or not embed):
            stats["skipped_unchanged"] += 1
            continue

        to_write_ings.append((raw_doc.id, silver))
        if embed:
            need_embed_ing_idx.append(len(to_write_ings) - 1)

    if embed and need_embed_ing_idx:
        ing_cards = [to_write_ings[i][1]["canonical_card"] for i in need_embed_ing_idx]
        vecs = embed_texts_gemini2(ing_cards, task_type="RETRIEVAL_DOCUMENT")
        if vecs and len(vecs) == len(need_embed_ing_idx):
            for pos, vec in zip(need_embed_ing_idx, vecs):
                to_write_ings[pos][1]["embedding"] = _wrap_firestore_vector(vec)
                to_write_ings[pos][1]["has_embedding"] = True
                stats["ingredients_embedded"] += 1

    for i in range(0, len(to_write_ings), 350):
        batch = db.batch()
        for doc_id, payload in to_write_ings[i : i + 350]:
            ref = db.collection("enriched_ingredients").document(doc_id)
            batch.set(ref, payload, merge=True)
        batch.commit()

    print(f"[data_enrichment] Синхрондау аяқталды: {stats}")
    return stats
