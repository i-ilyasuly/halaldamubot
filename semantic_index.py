# -*- coding: utf-8 -*-
"""
semantic_index.py — 3 072 өлшемді `gemini-embedding-2` бірыңғай семантикалық индекс пен дайындық аудиті.

Негізгі қағидалар:
  1. Толық дәлдік (Ә нұсқасы): `gemini-embedding-2`, `output_dimensionality=3072` (L2-нормаланған,
     RAM мен GCS-те NumPy `float16` матрицасы ретінде сақталады: ~27 мың вектор ≈ 166 МБ RAM).
  2. Кеңістік тазалығы: индекс метадерегінде `(model, dims, schema_version)` қатаң бекітіледі;
     әртүрлі модель не өлшем векторлары ешқашан араластырылмайды.
  3. Дұрыс API семантикасы: `gemini-embedding-2` бір сұраудағы бірнеше бөлікті БІР мультимодальды
     векторға біріктіретіндіктен, әр жазба жеке-жеке (бақыланатын параллель ағынмен) векторизацияланады;
     мәтіндік іздеуде `task_type` орнына ресми `title: ... | text: ...` және `task: search result | query: ...`
     пішімі қолданылады.
  4. Мультимодальды граф (`org_key` + `qmdb_ids` + `product_id`): мәтін векторлары (`org`, `product`, `qmdb`)
     мен болашақ сурет векторлары (`photo`) бірдей 3 072 өлшемді кеңістікте жатады және нақты мекеме/тауар
     кілтімен байланысады — ешқашан шатаспайды.
  5. Инкременталды дельта-жаңарту (`content_hash`): мекемеге жаңа дерек қосылса немесе жаңа мекеме/тауар
     жарияланса, тек хэші өзгерген жолдар ғана қайта есептеліп, матрицаның үстіне тігіссіз жаңарады.
  6. Қауіпсіздік қақпасы: `SEMANTIC_INDEX_ENABLED=1` қосылмайынша және `--confirm-embed` берілмейінше,
     жаппай эмбеддинг өздігінен іске қосылмайды.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

import numpy as np

EMBED_MODEL = "gemini-embedding-2"
EMBED_DIMS = 3072
SCHEMA_VERSION = 1

DEFAULT_BUCKET = os.environ.get("SEMANTIC_INDEX_BUCKET", "momyn-t1-org-originals")
DEFAULT_PREFIX = os.environ.get("SEMANTIC_INDEX_PREFIX", "semantic_index/v1")
REFRESH_CHECK_S = 600.0
DOT_CHUNK_ROWS = 4096  # Peak float32 buffer: 4096 * 3072 * 4 bytes ≈ 48 MB

# ── Өріс атауларын біріздендіру және шуды тазалау ережелері ──────────────────

_ALIAS_FIELD_NAMES = frozenset({
    "Басқа атаулары",
    "Бренд / атауы",
    "Сауда маркасы",
    "Атауы",
    "Бренд",
    "Сауда белгісі",
})
_KIND_FIELD_NAMES = frozenset({
    "Қызмет түрі",
    "Түрі",
    "Бағыты",
    "Мекеме түрі",
})
_SELLS_FIELD_NAMES = frozenset({
    "Не сатады",
    "Өнім түрлері",
    "Негізгі өнімдері",
    "Мәзірі",
    "Тауарлары",
})
_FACT_KEEP_NAMES = frozenset({
    "Құрылған жылы",
    "Ерекшелігі",
    "Өндіріс орны",
    "Қала / өңір",
    "Асхана бағыты",
})
# Сертификат мәртебесі/мерзімі күн сайын өзгереді — оны векторға қатырып тастамай,
# іздеу сәтінде live_status() арқылы тірідей тексереміз.
_VOLATILE_OR_NOISE_FIELD_RE = re.compile(
    r"телефон|факс|whatsapp|ватсап|бсн|жсн|бақылаушы|инспектор|email|пошта|"
    r"мәртебе|күйі|мерзім|аяқталу|берілген\s+күн|тіркеу\s+нөмір|куәлік\s+нөмір|"
    r"қмдб-?дағы\s+бет|қмдб\s+беті|картадағы\s+бет|instagram|сайт|сілтеме|мекенжай|"
    r"сертификатталған\s+тауарлар|қайда\s+сатылады",
    re.I,
)
_MISSING_CLAUSE_RE = re.compile(
    r"(?:нақты\s+түрлері\s+табылмады|тауар\s+тізімі\s+(?:жоқ|жарияланбаған)|қмдб\s+бет\w*\s+тауар\s+тізімі\s+жоқ)",
    re.I,
)
_PHONE_RE = re.compile(r"(?:\+\s?7|\b8)(?:[\s()-]*\d){10}\b")
_BIN_IIN_RE = re.compile(r"\b\d{12}\b")
_URL_RE = re.compile(r"https?://\S+", re.I)
_STORE_NOISE_SENTENCE_RE = re.compile(
    r"(?:қоймада\s+жоқ|суреті\s+жи-?мен|суреті\s+табылмады|жи-?мен\s+салынған|"
    r"бағасы\s+көрсетілмеген|жеткізу\s+қызметі|kaspi|magnum|ayan\b|wolt|glovo|яндекс\s*еда|arbuz|chocolife)",
    re.I,
)
_FAQ_SKIP_RE = re.compile(
    r"қай\s+(?:дүкен|жерд\w*\s+сатып)|қайдан\s+сатып|где\s+купить|в\s+каких\s+магазинах|"
    r"сертификат\w*\s+мерзімі\s+қашан|до\s+какого\s+числа\s+сертификат",
    re.I,
)


def is_semantic_index_enabled() -> bool:
    """Жауапты қосқыш: әдепкіде өшірулі ('0'), тек нақты рұқсат берілгенде ғана қосылады."""
    val = (os.environ.get("SEMANTIC_INDEX_ENABLED") or "0").strip().lower()
    return val in ("1", "true", "yes", "on")


def _clean_text_fragment(text: str, max_len: int = 1200) -> str:
    s = str(text or "").strip()
    if not s or s.lower().startswith("табылмады"):
        return ""
    s = _URL_RE.sub(" ", s)
    s = _PHONE_RE.sub(" ", s)
    s = _BIN_IIN_RE.sub(" ", s)
    s = _MISSING_CLAUSE_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,;·|-")
    return s[:max_len]


def clean_product_note_for_embedding(note: str) -> str:
    """Тауар ескертпесінен дүкен/зерттеушінің техникалық жазбаларын («Ayan-да қоймада жоқ», «ЖИ-мен салынған») алып тастайды."""
    import org_catalog

    kept = org_catalog.reader_note(note or "")
    if not kept:
        # Егер ескертпеде таза құрам не тағам сипаттамасы басқа сөзбен басталса, шусыз сөйлемдерді ғана аламыз
        raw_sents = re.split(r"(?<=[.!?])\s+", str(note or "").strip())
        clean_sents = [
            s for s in raw_sents
            if s and not _STORE_NOISE_SENTENCE_RE.search(s)
            and re.search(r"құрам|состав|ингредиент|еті|сүт|ірімшік|шұжық|сиыр|тауық|жылқы|қой|балық|дәрумен|капсул|нан|ұн|май|шоколад|кәмпит", s, re.I)
        ]
        kept = " ".join(clean_sents)
    else:
        kept = " ".join(
            s for s in re.split(r"(?<=[.!?])\s+", kept)
            if s and not _STORE_NOISE_SENTENCE_RE.search(s)
        )
    return _clean_text_fragment(kept, max_len=360)


def _extract_org_fields(org_doc: dict) -> dict:
    """Әртүрлі зерттеу топтары әртүрлі атаған паспорт өрістерін бірыңғай таза құрылымға жинайды."""
    raw_fields = org_doc.get("fields") if "fields" in org_doc else (org_doc.get("f") or [])
    aliases, kinds, sells, extra_facts = [], [], [], []

    for entry in raw_fields or []:
        if isinstance(entry, dict):
            fn = str(entry.get("name") or "").strip()
            fv = str(entry.get("value") or "").strip()
            grp = str(entry.get("group") or "").strip()
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            fn = str(entry[0] or "").strip()
            fv = str(entry[1] or "").strip()
            grp = str(entry[3] or "").strip() if len(entry) >= 4 else ""
        else:
            continue

        fv_clean = _clean_text_fragment(fv, max_len=240)
        if not fn or not fv_clean:
            continue
        if grp == "Сертификат" and fn not in (_SELLS_FIELD_NAMES | _KIND_FIELD_NAMES):
            continue
        if _VOLATILE_OR_NOISE_FIELD_RE.search(fn):
            continue

        if fn in _ALIAS_FIELD_NAMES:
            for part in re.split(r"[,;/«»\"“”()]+", fv_clean):
                p = re.sub(r"^(?:ЖШС|ТОО|АО|ИП|ЖК|ПК|ООО|ОсОО|ОАО|ЗАО)\s+|\s+(?:ЖШС|ТОО|АО|ИП|ЖК|ПК|ООО|ОсОО|ОАО|ЗАО)$", "", part.strip(), flags=re.I).strip()
                if 2 <= len(p) <= 60 and p.lower() not in {x.lower() for x in aliases}:
                    aliases.append(p)
        elif fn in _KIND_FIELD_NAMES:
            if fv_clean.lower() not in {x.lower() for x in kinds}:
                kinds.append(fv_clean)
        elif fn in _SELLS_FIELD_NAMES:
            if fv_clean.lower() not in {x.lower() for x in sells}:
                sells.append(fv_clean)
        elif fn in _FACT_KEEP_NAMES:
            extra_facts.append(f"{fn}: {fv_clean}")

    return {
        "aliases": aliases[:10],
        "kinds": kinds[:4],
        "sells": sells[:6],
        "facts": extra_facts[:6],
    }


def _content_hash(embed_input: str, model: str = EMBED_MODEL, dims: int = EMBED_DIMS) -> str:
    payload = f"{model}|{dims}|v{SCHEMA_VERSION}|{embed_input}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


# ── Канондық мәтін құрастырушылар (Org, Fallback QMDB, Product, Photo stub) ──

def build_org_canonical_card(
    org_key: str,
    org_doc: dict,
    products_of_org: list = (),
    qmdb_companies: list = (),
    org_visual_summary: Optional[dict] = None,
) -> dict:
    """Мекеменің барлық таза мағыналық дерегін `gemini-embedding-2` ресми пішіміне (`title: ... | text: ...`) жинайды."""
    import org_catalog

    raw_title = str(org_doc.get("title") or org_doc.get("t") or org_key).strip()
    brand_title = org_catalog.clean_brand_title(raw_title) or raw_title
    qids = [str(x).replace("c_", "") for x in (org_doc.get("qmdb_ids") or org_doc.get("ids") or []) if str(x).strip()]

    extracted = _extract_org_fields(org_doc)
    aliases = [a for a in extracted["aliases"] if a.lower() != brand_title.lower()]

    # ҚМДБ жазбаларындағы қосымша атаулар мен санаттар
    qmdb_cats = []
    for qc in qmdb_companies or ():
        if not isinstance(qc, dict):
            continue
        for tfield in ("title", "title_kz", "title_ru"):
            tv = org_catalog.clean_brand_title(qc.get(tfield) or "")
            if tv and tv.lower() != brand_title.lower() and tv.lower() not in {a.lower() for a in aliases}:
                aliases.append(tv)
        raw_c = qc.get("categories") or qc.get("category") or ""
        if isinstance(raw_c, list):
            for c_it in raw_c:
                cn = c_it.get("name") if isinstance(c_it, dict) else str(c_it)
                cn = _clean_text_fragment(cn, 80)
                if cn and cn.lower() not in {x.lower() for x in qmdb_cats}:
                    qmdb_cats.append(cn)
        elif isinstance(raw_c, str):
            cn = _clean_text_fragment(raw_c, 80)
            if cn:
                qmdb_cats.append(cn)

    # Көрінетін тауарлардан санаттар мен негізгі мамандық атауларын шығару
    visible_prods = [p for p in (products_of_org or ()) if not org_catalog._is_hidden_product(p)]
    prod_cats = list(dict.fromkeys(
        _clean_text_fragment(p.get("c") or p.get("category") or "", 60)
        for p in visible_prods
        if (p.get("c") or p.get("category") or "").strip()
    ))[:12]

    total_p = len(visible_prods)
    sample_dishes = []
    if 0 < total_p <= 8:
        sample_dishes = [_clean_text_fragment(p.get("n") or p.get("name") or "", 60) for p in visible_prods]
    elif total_p > 8:
        # Үлкен мәзірде кездейсоқ 1 реттік атау (мыс. Hani-дегі 1 Burger Collection) бүкіл мекеме бағытын бұзбауы үшін
        # ең жиі кездесетін санаттар мен кемінде 2 тауарда қайталанатын тағам терминдерін аламыз
        word_freq = collections.Counter()
        for p in visible_prods:
            pname = str(p.get("n") or p.get("name") or "").lower()
            for w in set(re.findall(r"[a-zа-яёәғқңөұүһі]{4,}", pname)):
                word_freq[w] += 1
        sample_dishes = [w for w, cnt in word_freq.most_common(25) if cnt >= 2]

    # Толық Firestore құжатындағы certified_list пен faq (585 тауарсыз мекемені байытады)
    cert_groups, cert_items = [], []
    for ci in (org_doc.get("certified_list") or [])[:30]:
        if isinstance(ci, dict):
            grp_nm = _clean_text_fragment(ci.get("group") or "", 60)
            nm = _clean_text_fragment(ci.get("name") or "", 70)
        elif isinstance(ci, (list, tuple)) and len(ci) >= 2:
            grp_nm = _clean_text_fragment(ci[0], 60)
            nm = _clean_text_fragment(ci[1], 70)
        else:
            grp_nm, nm = "", ""
        if grp_nm and grp_nm.lower() not in {x.lower() for x in cert_groups}:
            cert_groups.append(grp_nm)
        entry_lbl = f"{grp_nm}: {nm}" if (grp_nm and nm and grp_nm.lower() not in nm.lower()) else (nm or grp_nm)
        if entry_lbl and entry_lbl.lower() not in {x.lower() for x in cert_items}:
            cert_items.append(entry_lbl)

    faq_snippets = []
    for fq in (org_doc.get("faq") or [])[:5]:
        if isinstance(fq, dict):
            q_txt, a_txt = str(fq.get("q") or ""), str(fq.get("a") or "")
        elif isinstance(fq, (list, tuple)) and len(fq) >= 2:
            q_txt, a_txt = str(fq[0] or ""), str(fq[1] or "")
        else:
            continue
        if _FAQ_SKIP_RE.search(q_txt):
            continue
        qa_clean = _clean_text_fragment(f"{q_txt} {a_txt}", 180)
        if qa_clean:
            faq_snippets.append(qa_clean)

    desc_kz_raw = " ".join(org_doc.get("desc_kz") or []) if isinstance(org_doc.get("desc_kz"), list) else str(org_doc.get("kz") or "")
    desc_ru_raw = " ".join(org_doc.get("desc_ru") or []) if isinstance(org_doc.get("desc_ru"), list) else str(org_doc.get("ru") or "")
    desc_kz = _clean_text_fragment(desc_kz_raw, 850)
    desc_ru = _clean_text_fragment(desc_ru_raw, 650)

    header = brand_title
    if aliases:
        header = f"{brand_title} ({', '.join(aliases[:5])})"

    sections = []
    if extracted["kinds"] or qmdb_cats:
        sections.append("Бағыты: " + ", ".join(dict.fromkeys(extracted["kinds"] + qmdb_cats)))
    if extracted["sells"]:
        sections.append("Не шығарады / сатады: " + "; ".join(extracted["sells"]))
    merged_cats = list(dict.fromkeys(prod_cats + cert_groups))[:14]
    if merged_cats:
        sections.append("Өнім санаттары: " + ", ".join(merged_cats))
    if sample_dishes:
        sections.append("Негізгі ассортимент: " + ", ".join(d for d in sample_dishes if d))
    if isinstance(org_visual_summary, dict) and org_visual_summary:
        v_cats = [
            f"{c.get('cat_kz') or ''} ({c.get('cat_ru') or ''})" if c.get("cat_ru") else str(c.get("cat_kz") or "")
            for c in (org_visual_summary.get("top_categories") or [])[:6]
            if c.get("cat_kz")
        ]
        if v_cats:
            sections.append("Визуалды бағыттар: " + ", ".join(v_cats))
        v_occ = [str(x) for x in (org_visual_summary.get("occasions") or [])[:4] if x]
        if v_occ:
            sections.append("Форматы: " + ", ".join(v_occ))
        v_badges = [str(x) for x in (org_visual_summary.get("top_badges") or [])[:4] if x]
        if v_badges:
            sections.append("Қаптама белгілері: " + ", ".join(v_badges))
    if cert_items and not visible_prods:
        sections.append("Сертификатталған тізім: " + "; ".join(cert_items[:18]))
    if extracted["facts"]:
        sections.append(". ".join(extracted["facts"]))
    if desc_kz:
        sections.append(desc_kz)
    if desc_ru:
        sections.append(desc_ru)
    if faq_snippets:
        sections.append("Қосымша: " + " ".join(faq_snippets[:2]))

    body = " | ".join(s for s in sections if s)[:2600]
    embed_input = f"title: {header} | text: {body}" if body else f"title: {header}"

    # Бекітілген суреттердің ID графы (болашақ сурет эмбеддингін мәтінге тиіспей жалғау үшін)
    org_photo_ids = []
    for ph in (org_doc.get("photos") or []):
        pid_str = str(ph.get("id") if isinstance(ph, dict) else ph or "").strip()
        if pid_str and pid_str not in org_photo_ids:
            org_photo_ids.append(pid_str)
    if not org_photo_ids:
        for p in visible_prods:
            for pid_str in (p.get("f") or p.get("photos") or []):
                s_id = str(pid_str or "").strip()
                if s_id and s_id not in org_photo_ids:
                    org_photo_ids.append(s_id)

    return {
        "vec_id": f"org:{org_key}",
        "kind": "org",
        "modality": "text",
        "org_key": org_key,
        "product_id": "",
        "qmdb_ids": qids,
        "photo_ids": org_photo_ids,
        "title": header,
        "text": body,
        "embed_input": embed_input,
        "content_hash": _content_hash(embed_input),
    }


def build_qmdb_fallback_card(company: dict) -> Optional[dict]:
    """Әлі жеке паспорты зерттелмеген жаңа ҚМДБ мекемесі үшін автоматты базалық векторлық карточка.

    Паспорты бекітілген сәтте (`orgs/{key}`), `qmdb:{id}` жазбасы автоматты түрде `org:{key}` паспортымен алмасады.
    """
    import org_catalog

    cid = str(company.get("id") or "").replace("c_", "").strip()
    if not cid:
        return None
    raw_title = str(company.get("title_kz") or company.get("title") or "").strip()
    if not raw_title:
        return None
    brand_title = org_catalog.clean_brand_title(raw_title) or raw_title
    title_ru = org_catalog.clean_brand_title(str(company.get("title_ru") or ""))
    legal = _clean_text_fragment(company.get("legal_name") or company.get("desc") or "", 140)
    cat_type = str(company.get("category_type") or "").strip()
    cats_raw = company.get("categories") or company.get("category") or ""
    if isinstance(cats_raw, list):
        cats = ", ".join(_clean_text_fragment(c.get("name") if isinstance(c, dict) else str(c), 60) for c in cats_raw)
    else:
        cats = _clean_text_fragment(str(cats_raw), 120)

    type_label = {
        "restaurant": "Қоғамдық тамақтану, кафе, мейрамхана / общепит",
        "store": "Сауда орны, халал дүкен, маркет / магазин",
        "manufacturer": "Тауар өндірушісі, зауыт, цех / производитель",
    }.get(cat_type, "")

    header = f"{brand_title} ({title_ru})" if title_ru and title_ru.lower() != brand_title.lower() else brand_title
    parts = [p for p in (type_label, f"Санаты: {cats}" if cats else "", f"Атауы: {raw_title}", legal) if p]
    body = " | ".join(parts)[:1000]
    embed_input = f"title: {header} | text: {body}" if body else f"title: {header}"
    return {
        "vec_id": f"qmdb:{cid}",
        "kind": "org",
        "modality": "text",
        "org_key": "",
        "product_id": "",
        "qmdb_ids": [cid],
        "photo_ids": [],
        "title": header,
        "text": body,
        "embed_input": embed_input,
        "content_hash": _content_hash(embed_input),
    }


_GENERIC_MENU_CAT_RE = re.compile(r"(?:wolt|мәзір|меню|тағам\s*/\s*сусын|тапсырыс)", re.I)


def build_product_canonical_card(
    product: dict,
    parent_org: Optional[dict] = None,
    visual_passport: Optional[dict] = None,
) -> Optional[dict]:
    """Зерттелген тауарды ата-ана мекемесінің контексті және VLM Визуалды Паспортымен байланыстырып канондық вектор мәтініне айналдырады."""
    import org_catalog

    if not isinstance(product, dict):
        return None
    # slim_product ('i','o','n','w','c','t','h','q') және толық org_products құжатын бірдей қабылдайды
    slim = product if "i" in product and "n" in product else org_catalog.slim_product(
        str(product.get("id") or ""), product
    )
    if org_catalog._is_hidden_product(slim):
        return None

    pid = str(slim.get("i") or "").strip()
    org_key = str(slim.get("o") or "").strip()
    name = _clean_text_fragment(slim.get("n") or "", 180)
    if not pid or not name:
        return None

    weight = _clean_text_fragment(slim.get("w") or "", 40)
    if weight and weight.lower() in name.lower():
        weight = ""
    category = _clean_text_fragment(slim.get("c") or "", 90)
    clean_note = clean_product_note_for_embedding(slim.get("t") or "")
    qid = str(slim.get("q") or "").replace("c_", "").strip()

    org_title = ""
    org_aliases = []
    org_kind = ""
    if parent_org:
        raw_ot = str(parent_org.get("title") or parent_org.get("t") or org_key)
        org_title = org_catalog.clean_brand_title(raw_ot) or raw_ot
        ext = _extract_org_fields(parent_org)
        org_aliases = [a for a in ext["aliases"] if a.lower() != org_title.lower()][:3]
        org_kind = ", ".join(ext["kinds"][:2])
        if not qid:
            p_ids = parent_org.get("qmdb_ids") or parent_org.get("ids") or []
            if p_ids:
                qid = str(p_ids[0]).replace("c_", "")

    full_prod_name = f"{name} ({weight})" if weight else name
    header = f"{org_title} — {full_prod_name}" if org_title else full_prod_name

    vp = visual_passport if isinstance(visual_passport, dict) else {}
    vp_cat_kz = _clean_text_fragment(vp.get("cat_kz") or "", 70)
    vp_cat_ru = _clean_text_fragment(vp.get("cat_ru") or "", 70)

    sections = []
    if org_title:
        alias_part = f" ({', '.join(org_aliases)})" if org_aliases else ""
        sections.append(f"Бренд: {org_title}{alias_part}")
    if org_kind:
        sections.append(f"Мекеме бағыты: {org_kind}")
    if vp_cat_kz:
        cat_lbl = f"{vp_cat_kz} / {vp_cat_ru}" if vp_cat_ru and vp_cat_ru.lower() != vp_cat_kz.lower() else vp_cat_kz
        if category and not _GENERIC_MENU_CAT_RE.search(category) and category.lower() not in cat_lbl.lower():
            cat_lbl = f"{cat_lbl} ({category})"
        sections.append(f"Санаты: {cat_lbl}")
    elif category:
        sections.append(f"Санаты: {category}")
    if vp:
        syns = [str(s).strip() for s in (vp.get("syn") or [])[:6] if str(s).strip()]
        if syns:
            sections.append("Синонимдер: " + ", ".join(syns))
        comps = [str(c).strip() for c in (vp.get("comp") or [])[:6] if str(c).strip()]
        if comps:
            sections.append("Көрінетін құрамы: " + ", ".join(comps))
        look = _clean_text_fragment(vp.get("look") or "", 150)
        if look:
            sections.append("Көрінісі: " + look)
        ocr = [str(b).strip() for b in (vp.get("ocr") or [])[:5] if str(b).strip()]
        if ocr:
            sections.append("Қаптама белгілері: " + ", ".join(ocr))
        occ = _clean_text_fragment(vp.get("occ") or "", 55)
        if occ:
            sections.append("Порция: " + occ)
    if clean_note:
        sections.append(clean_note)

    body = " | ".join(sections)[:1100]
    embed_input = f"title: {header} | text: {body}" if body else f"title: {header}"
    prod_photo_ids = [str(x).strip() for x in (slim.get("f") or []) if str(x).strip()]
    return {
        "vec_id": f"prod:{pid}",
        "kind": "product",
        "modality": "text",
        "org_key": org_key,
        "product_id": pid,
        "qmdb_ids": [qid] if qid else [],
        "photo_ids": prod_photo_ids,
        "title": header,
        "text": body,
        "embed_input": embed_input,
        "content_hash": _content_hash(embed_input),
    }


def build_photo_record_stub(
    org_key: str,
    photo_meta: dict,
    *,
    brand_title: str = "",
    product_id: str = "",
    qmdb_ids: list = (),
    visual_role: str = "packaged_retail",
) -> Optional[dict]:
    """Мультимодальды сурет векторының байланыс жазбасы (`visual_role` рөлімен бірге).

    Сурет векторы дәл сол `org_key` және `product_id` кілтімен байланысатындықтан,
    мәтін мен сурет векторлары бір мекемеге/тауарға тиесілі екенін 100% дәл біледі.
    """
    photo_id = str((photo_meta or {}).get("id") or "").strip()
    if not org_key or not photo_id:
        return None
    prod_name = _clean_text_fragment((photo_meta or {}).get("product") or "", 140)
    photo_kind = _clean_text_fragment((photo_meta or {}).get("kind") or "", 40)
    barcode = str((photo_meta or {}).get("barcode") or "").strip()
    b_lbl = _clean_text_fragment(brand_title or org_key, 80)
    caption_parts = [p for p in (b_lbl, prod_name, f"({photo_kind})" if photo_kind else "", barcode) if p]
    caption = " — ".join(caption_parts[:2]) + (" " + " ".join(caption_parts[2:]) if len(caption_parts) > 2 else "")
    role = str(visual_role or "packaged_retail").strip()
    return {
        "vec_id": f"photo:{org_key}:{photo_id}",
        "kind": "photo",
        "modality": "image",
        "visual_role": role,
        "org_key": org_key,
        "product_id": str(product_id or ""),
        "photo_kind": photo_kind,
        "barcode": barcode,
        "photo_id": photo_id,
        "qmdb_ids": [str(x).replace("c_", "") for x in (qmdb_ids or ()) if str(x).strip()],
        "title": prod_name or b_lbl,
        "text": caption.strip(),
        "embed_input": f"gcs://{org_key}/{photo_id}_1080.webp",
        "content_hash": _content_hash(f"image:{org_key}:{photo_id}:{role}:{caption.strip()}"),
    }


def collect_corpus(
    orgs: dict,
    products: dict,
    qmdb_companies: list = (),
    *,
    visual_passports: Optional[dict] = None,
    org_visual_summaries: Optional[dict] = None,
) -> list:
    """Барлық мекемелер, паспортсыз ҚМДБ жазбалары және көрінетін тауарлардан біртұтас корпус жинайды."""
    prods_by_org = collections.defaultdict(list)
    for p in (products or {}).values():
        ok = p.get("o") or p.get("org") or ""
        if ok:
            prods_by_org[ok].append(p)

    qmdb_by_id = {}
    for qc in qmdb_companies or ():
        if isinstance(qc, dict) and qc.get("id") is not None:
            cid = str(qc["id"]).replace("c_", "")
            qmdb_by_id[cid] = qc

    vp_map = visual_passports if isinstance(visual_passports, dict) else {}
    os_map = org_visual_summaries if isinstance(org_visual_summaries, dict) else {}

    covered_qids = set()
    records = []

    for org_key in sorted(orgs or {}):
        odoc = orgs[org_key]
        qids = [str(x).replace("c_", "") for x in (odoc.get("qmdb_ids") or odoc.get("ids") or []) if str(x).strip()]
        covered_qids.update(qids)
        linked_qmdb = [qmdb_by_id[qid] for qid in qids if qid in qmdb_by_id]
        records.append(
            build_org_canonical_card(
                org_key,
                odoc,
                prods_by_org.get(org_key, ()),
                linked_qmdb,
                org_visual_summary=os_map.get(org_key),
            )
        )

    # Паспорты әлі жоқ жаңа ҚМДБ мекемелері (паспорт шыққан күні автоматты түрде org:{key}-мен алмасады)
    for cid in sorted(qmdb_by_id):
        qc = qmdb_by_id[cid]
        if qc.get("is_archived"):
            continue
        sids = {cid} | {str(x).replace("c_", "") for x in (qc.get("source_ids") or []) if str(x).strip()}
        if sids & covered_qids:
            continue
        fb = build_qmdb_fallback_card(qc)
        if fb:
            records.append(fb)

    for pid in sorted(products or {}):
        p = products[pid]
        ok = p.get("o") or p.get("org") or ""
        photos = p.get("f") or p.get("photos") or []
        vp = vp_map.get(f"{ok}:{photos[0]}") if (ok and photos and vp_map) else None
        pcard = build_product_canonical_card(p, parent_org=(orgs or {}).get(ok), visual_passport=vp)
        if pcard is not None:
            records.append(pcard)

    return records


# ── Gemini Embedding 2 (3 072-dim) клиенті ───────────────────────────────────

_EMBED_CLIENT = None
_EMBED_CLIENT_KEY = None
_QUERY_CACHE = collections.OrderedDict()
_QUERY_CACHE_LOCK = threading.Lock()
_QUERY_CACHE_MAX = 256
_QUERY_CACHE_TTL_S = 1800.0


def _get_embed_client():
    global _EMBED_CLIENT, _EMBED_CLIENT_KEY
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("INTAKE_GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if _EMBED_CLIENT is not None and _EMBED_CLIENT_KEY == api_key:
        return _EMBED_CLIENT
    from google import genai

    _EMBED_CLIENT = genai.Client(api_key=api_key, http_options={"timeout": 15000})
    _EMBED_CLIENT_KEY = api_key
    return _EMBED_CLIENT


def _l2_unit(vec: np.ndarray) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(v))
    if norm > 1e-12:
        v = v / norm
    return v


def embed_single_text(text: str, dims: int = EMBED_DIMS, client=None) -> np.ndarray:
    """Бір мәтінді 3 072 өлшемді L2-нормаланған `float16` векторына айналдырады."""
    clean = str(text or "").strip()
    if not clean:
        raise ValueError("embed_single_text: бос мәтін берілді")
    cli = client or _get_embed_client()
    if cli is None:
        raise RuntimeError("GEMINI_API_KEY табылмады")

    from google.genai import types as gtypes

    cfg = gtypes.EmbedContentConfig(output_dimensionality=dims)
    last_err = None
    for attempt in range(4):
        try:
            resp = cli.models.embed_content(
                model=EMBED_MODEL,
                contents=clean,
                config=cfg,
            )
            vals = resp.embeddings[0].values
            unit_f32 = _l2_unit(np.asarray(vals, dtype=np.float32))
            if unit_f32.shape[0] != dims:
                raise ValueError(f"Күтілген өлшем {dims}, келгені {unit_f32.shape[0]}")
            return unit_f32.astype(np.float16)
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            if attempt < 3 and any(k in msg for k in ("429", "resource_exhausted", "503", "unavailable", "timeout", "deadline")):
                time.sleep(1.2 * (2 ** attempt))
                continue
            raise
    raise last_err


_VERTEX_EMBED_CLIENT = None


def _embed_batch_vertex_texts(texts: list[str], dims: int = EMBED_DIMS) -> list[np.ndarray]:
    """Vertex AI `global/gemini-embedding-2` (AI Studio-мен 100% бірдей 3 072 кеңістік, cosine=0.999993).
    Тек ірі дельта-синхрон кезінде AI Studio Free Tier 429 шегінен асқанда ғана қолданылады."""
    global _VERTEX_EMBED_CLIENT
    from google import genai
    from google.genai import types as gtypes

    if _VERTEX_EMBED_CLIENT is None:
        proj = (os.environ.get("PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT") or "momyn-t1").strip()
        _VERTEX_EMBED_CLIENT = genai.Client(vertexai=True, project=proj, location="global")
    cfg = gtypes.EmbedContentConfig(output_dimensionality=int(dims))
    contents = [gtypes.Content(parts=[gtypes.Part.from_text(text=str(t or "").strip())]) for t in texts]
    last_err = None
    for attempt in range(4):
        try:
            resp = _VERTEX_EMBED_CLIENT.models.embed_content(model=EMBED_MODEL, contents=contents, config=cfg)
            if len(resp.embeddings) != len(texts):
                raise ValueError(f"Күтілген вектор саны {len(texts)}, келгені {len(resp.embeddings)}")
            out = []
            for e in resp.embeddings:
                u = _l2_unit(np.asarray(e.values, dtype=np.float32))
                if u.shape[0] != dims:
                    raise ValueError(f"Күтілген өлшем {dims}, келгені {u.shape[0]}")
                out.append(u.astype(np.float16))
            return out
        except Exception as e:
            last_err = e
            if attempt < 3:
                time.sleep(min(12.0, 1.2 * (2 ** attempt)))
                continue
            if len(texts) > 10:
                mid = len(texts) // 2
                return _embed_batch_vertex_texts(texts[:mid], dims=dims) + _embed_batch_vertex_texts(texts[mid:], dims=dims)
            raise
    raise last_err


def embed_batch_texts(
    texts: list[str],
    dims: int = EMBED_DIMS,
    *,
    api_key: Optional[str] = None,
    timeout_s: int = 45,
) -> list[np.ndarray]:
    """Бір HTTP сұрауымен 100-ге дейін ТӘУЕЛСІЗ `3 072`-dim L2-нормаланған вектор есептейді (`batchEmbedContents`).

    Ескерту: `embedContent` ішіне тізім беруден айырмашылығы — `batchEmbedContents` әр мәтінге
    жеке `EmbedContentRequest` жасайды және жеке-жеке 100% дәл вектор қайтарады (cosine=1.0000).
    Шағын дельталар тегін AI Studio арқылы өтеді; 429 квотасына тірелсе Vertex AI `global`-ға автоматты ауысады.
    """
    if not texts:
        return []
    key = (api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("INTAKE_GEMINI_API_KEY") or "").strip()
    if not key:
        return _embed_batch_vertex_texts(texts, dims=dims)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{EMBED_MODEL}:batchEmbedContents"
    payload = {
        "requests": [
            {
                "model": f"models/{EMBED_MODEL}",
                "content": {"parts": [{"text": str(t or "").strip()}]},
                "outputDimensionality": int(dims),
            }
            for t in texts
        ]
    }
    raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_err = None
    hit_429 = False
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                data=raw_body,
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            embs = data.get("embeddings") or []
            if len(embs) != len(texts):
                raise ValueError(f"Күтілген вектор саны {len(texts)}, келгені {len(embs)}")
            out = []
            for e in embs:
                unit_f32 = _l2_unit(np.asarray(e["values"], dtype=np.float32))
                if unit_f32.shape[0] != dims:
                    raise ValueError(f"Күтілген өлшем {dims}, келгені {unit_f32.shape[0]}")
                out.append(unit_f32.astype(np.float16))
            return out
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 429:
                hit_429 = True
                break
            if e.code in (500, 502, 503, 504) and attempt < 2:
                time.sleep(min(10.0, 1.5 * (2 ** attempt)))
                continue
            break
        except Exception as e:
            last_err = e
            if attempt < 2:
                time.sleep(min(8.0, 1.2 * (2 ** attempt)))
                continue
            break

    if hit_429 or os.environ.get("K_SERVICE"):
        try:
            return _embed_batch_vertex_texts(texts, dims=dims)
        except Exception as ve:
            print(f"[semantic_index] Vertex batch fallback error: {type(ve).__name__}: {str(ve)[:160]}")

    # Егер бүтін бума бір себеппен іркілсе, бір-бірден сақтандыру жолымен аяқтаймыз
    if len(texts) > 1:
        return [embed_single_text(t, dims=dims) for t in texts]
    raise last_err


def embed_query(query: str, dims: int = EMBED_DIMS, client=None) -> Optional[np.ndarray]:
    """Пайдаланушы сұрауын `task: search result | query: ...` пішімімен векторизациялайды (LRU кэшпен)."""
    q = re.sub(r"\s+", " ", str(query or "")).strip()[:400]
    if not q:
        return None
    cache_key = (dims, q.lower())
    now = time.monotonic()
    with _QUERY_CACHE_LOCK:
        hit = _QUERY_CACHE.get(cache_key)
        if hit and (now - hit[0]) < _QUERY_CACHE_TTL_S:
            _QUERY_CACHE.move_to_end(cache_key)
            return hit[1]

    formatted = f"task: search result | query: {q}"
    try:
        vec_f16 = embed_single_text(formatted, dims=dims, client=client)
        vec_f32 = _l2_unit(vec_f16.astype(np.float32))
    except Exception as e:
        print(f"[semantic_index] embed_query error: {type(e).__name__}: {str(e)[:160]}")
        return None

    with _QUERY_CACHE_LOCK:
        _QUERY_CACHE[cache_key] = (now, vec_f32)
        while len(_QUERY_CACHE) > _QUERY_CACHE_MAX:
            _QUERY_CACHE.popitem(last=False)
    return vec_f32


def embed_image_bytes(
    image_bytes: bytes,
    mime_type: str = "image/webp",
    caption: str = "",
    dims: int = EMBED_DIMS,
    client=None,
) -> np.ndarray:
    """Болашақ 3-кезең үшін: суретті (қалауы бойынша атауымен бірге) дәл сол 3 072 өлшемді кеңістікке түсіреді."""
    if not image_bytes:
        raise ValueError("embed_image_bytes: бос сурет")
    cli = client or _get_embed_client()
    if cli is None:
        raise RuntimeError("GEMINI_API_KEY табылмады")
    from google.genai import types as gtypes

    parts = [gtypes.Part.from_bytes(data=image_bytes, mime_type=mime_type or "image/webp")]
    if caption and caption.strip():
        parts.append(gtypes.Part.from_text(text=caption.strip()[:300]))
    resp = cli.models.embed_content(
        model=EMBED_MODEL,
        contents=gtypes.Content(parts=parts),
        config=gtypes.EmbedContentConfig(output_dimensionality=dims),
    )
    unit_f32 = _l2_unit(np.asarray(resp.embeddings[0].values, dtype=np.float32))
    if unit_f32.shape[0] != dims:
        raise ValueError(f"Күтілген өлшем {dims}, келгені {unit_f32.shape[0]}")
    return unit_f32.astype(np.float16)


# ── Векторлық индекс (float16 матрица + инкременталды жаңарту + RRF) ─────────

class SemanticIndex:
    """Жадтағы ықшам 3 072 өлшемді `float16` векторлық индекс."""

    def __init__(
        self,
        matrix: np.ndarray,
        meta: list[dict],
        *,
        model: str = EMBED_MODEL,
        dims: int = EMBED_DIMS,
        schema_version: int = SCHEMA_VERSION,
        stamp: str = "",
    ):
        arr = np.asarray(matrix, dtype=np.float16)
        if arr.ndim == 1 and arr.size == 0:
            arr = np.zeros((0, dims), dtype=np.float16)
        if arr.ndim != 2 or arr.shape[1] != dims:
            raise ValueError(f"Матрица өлшемі қате: {arr.shape}, күтілгені (N, {dims})")
        if arr.shape[0] != len(meta):
            raise ValueError(f"Матрица жолдары ({arr.shape[0]}) метадерек санына ({len(meta)}) тең емес")
        self.matrix = np.ascontiguousarray(arr, dtype=np.float16)
        self._matrix_f32: Optional[np.ndarray] = None
        self.meta = list(meta)
        self.model = model
        self.dims = int(dims)
        self.schema_version = int(schema_version)
        self.stamp = stamp or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        self.by_vec_id = {m["vec_id"]: idx for idx, m in enumerate(self.meta)}

    @classmethod
    def empty(cls, dims: int = EMBED_DIMS, model: str = EMBED_MODEL) -> "SemanticIndex":
        return cls(np.zeros((0, dims), dtype=np.float16), [], model=model, dims=dims)

    def is_compatible(self, model: str = EMBED_MODEL, dims: int = EMBED_DIMS, schema_version: int = SCHEMA_VERSION) -> bool:
        return self.model == model and self.dims == int(dims) and self.schema_version == int(schema_version)

    @property
    def ram_bytes(self) -> int:
        return int(self.matrix.nbytes)

    def to_npz_bytes(self) -> bytes:
        """Бүкіл матрица мен метадеректі (бекітілген `photo_ids` графы мен `visual_role` рөлімен бірге) бір атомарлы `.npz` ағынына жинайды."""
        compact_meta = []
        for m in self.meta:
            row = {
                "vec_id": m["vec_id"],
                "kind": m["kind"],
                "modality": m.get("modality", "text"),
                "org_key": m.get("org_key", ""),
                "product_id": m.get("product_id", ""),
                "qmdb_ids": list(m.get("qmdb_ids") or []),
                "photo_ids": list(m.get("photo_ids") or []),
                "content_hash": m["content_hash"],
            }
            if m.get("visual_role"):
                row["visual_role"] = str(m["visual_role"])
            compact_meta.append(row)
        header = {
            "model": self.model,
            "dims": self.dims,
            "schema_version": self.schema_version,
            "stamp": self.stamp,
            "count": len(compact_meta),
            "meta": compact_meta,
        }
        buf = io.BytesIO()
        meta_bytes = np.frombuffer(json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), dtype=np.uint8)
        np.savez_compressed(buf, vectors=self.matrix, header=meta_bytes)
        return buf.getvalue()

    @classmethod
    def from_npz_bytes(
        cls,
        raw_bytes: bytes,
        *,
        expected_model: str = EMBED_MODEL,
        expected_dims: int = EMBED_DIMS,
    ) -> "SemanticIndex":
        with np.load(io.BytesIO(raw_bytes), allow_pickle=False) as archive:
            header = json.loads(archive["header"].tobytes().decode("utf-8"))
            vectors = archive["vectors"]
        model = str(header.get("model") or "")
        dims = int(header.get("dims") or 0)
        schema_ver = int(header.get("schema_version") or 0)
        if expected_model and model != expected_model:
            raise ValueError(f"Модель сәйкес емес: индексте {model!r}, күтілгені {expected_model!r}")
        if expected_dims and dims != int(expected_dims):
            raise ValueError(f"Өлшем сәйкес емес: индексте {dims}, күтілгені {expected_dims}")
        return cls(
            vectors,
            header.get("meta") or [],
            model=model,
            dims=dims,
            schema_version=schema_ver,
            stamp=str(header.get("stamp") or ""),
        )

    def search(
        self,
        query_vec: np.ndarray,
        *,
        kind: Optional[str] = None,
        modality: Optional[str] = None,
        org_keys: Optional[set] = None,
        visual_roles: Optional[set] = None,
        top_k: int = 20,
        min_score: float = 0.30,
    ) -> list[dict]:
        """BLAS косинустық іздеу (~10 мс `float32` кэшпен, 45k+ жазбада бөліктелген `float16->float32`)."""
        n = self.matrix.shape[0]
        if n == 0 or query_vec is None:
            return []
        q = _l2_unit(np.asarray(query_vec, dtype=np.float32))
        if q.shape[0] != self.dims:
            return []

        if n <= 45000:
            if self._matrix_f32 is None:
                self._matrix_f32 = np.ascontiguousarray(self.matrix, dtype=np.float32)
            scores = self._matrix_f32 @ q
        else:
            scores = np.empty(n, dtype=np.float32)
            for start in range(0, n, DOT_CHUNK_ROWS):
                end = min(start + DOT_CHUNK_ROWS, n)
                chunk_f32 = self.matrix[start:end].astype(np.float32)
                scores[start:end] = chunk_f32 @ q

        if kind or modality or org_keys or visual_roles:
            org_filter = set(org_keys) if org_keys else None
            role_filter = set(visual_roles) if visual_roles else None
            mask = np.fromiter(
                (
                    (not kind or m["kind"] == kind)
                    and (not modality or m.get("modality", "text") == modality)
                    and (org_filter is None or m.get("org_key") in org_filter)
                    and (role_filter is None or m.get("visual_role", "packaged_retail") in role_filter)
                    for m in self.meta
                ),
                dtype=bool,
                count=n,
            )
            scores = np.where(mask, scores, -2.0)

        valid_idxs = np.flatnonzero(scores >= float(min_score))
        if valid_idxs.size == 0:
            return []
        if valid_idxs.size > top_k:
            part = np.argpartition(-scores[valid_idxs], top_k)[:top_k]
            top_idxs = valid_idxs[part]
        else:
            top_idxs = valid_idxs
        top_idxs = top_idxs[np.argsort(-scores[top_idxs])]

        out = []
        for idx in top_idxs:
            m = self.meta[int(idx)]
            out.append({
                "vec_id": m["vec_id"],
                "kind": m["kind"],
                "modality": m.get("modality", "text"),
                "visual_role": m.get("visual_role", "packaged_retail") if m.get("modality") == "image" else "",
                "org_key": m.get("org_key", ""),
                "product_id": m.get("product_id", ""),
                "qmdb_ids": list(m.get("qmdb_ids") or []),
                "photo_ids": list(m.get("photo_ids") or []),
                "score": round(float(scores[int(idx)]), 4),
            })
        return out


def sync_incremental(
    corpus_records: list[dict],
    existing: Optional[SemanticIndex] = None,
    *,
    embed_fn: Optional[Callable[[str], np.ndarray]] = None,
    embed_batch_fn: Optional[Callable[[list[str]], list[np.ndarray]]] = None,
    dims: int = EMBED_DIMS,
    model: str = EMBED_MODEL,
    batch_size: int = 80,
    max_workers: int = 4,
    checkpoint_every: int = 0,
    checkpoint_cb: Optional[Callable[[SemanticIndex, dict], None]] = None,
    preserve_existing_images: bool = True,
) -> tuple[SemanticIndex, dict]:
    """Корпусты бұрынғы индекспен салыстырып, ТЕК жаңа немесе өзгерген жазбаларды ғана векторизациялайды.

    `preserve_existing_images=True`: мәтіндік дельта-синхрон кезінде бұрын салынған `photo_verify`
    (`modality="image"`) векторларын жоғалтпай сақтайды (тек өшірілген тауарлардікін ғана тазалайды).
    """
    can_reuse = existing is not None and existing.is_compatible(model=model, dims=dims, schema_version=SCHEMA_VERSION)

    reusable_rows = {}
    preserved_images: list[tuple[dict, np.ndarray]] = []
    if can_reuse:
        active_prod_ids = {r.get("product_id") for r in corpus_records if r.get("product_id")}
        active_org_keys = {r.get("org_key") for r in corpus_records if r.get("org_key")}
        incoming_ids = {r["vec_id"] for r in corpus_records}
        for idx, m in enumerate(existing.meta):
            reusable_rows[m["vec_id"]] = (m["content_hash"], existing.matrix[idx])
            if (
                preserve_existing_images
                and m.get("modality") == "image"
                and m["vec_id"] not in incoming_ids
            ):
                pid_m = m.get("product_id") or ""
                ok_m = m.get("org_key") or ""
                still_alive = (pid_m in active_prod_ids) if pid_m else (ok_m in active_org_keys)
                if still_alive or not active_prod_ids:
                    preserved_images.append((dict(m), existing.matrix[idx]))

    to_embed = []
    reused_count = 0
    for rec in corpus_records:
        vid = rec["vec_id"]
        prev = reusable_rows.get(vid)
        if prev is not None and prev[0] == rec["content_hash"]:
            reused_count += 1
        else:
            to_embed.append(rec)

    removed_count = 0
    if can_reuse:
        kept_ids = {r["vec_id"] for r in corpus_records} | {m["vec_id"] for m, _ in preserved_images}
        removed_count = sum(1 for vid in reusable_rows if vid not in kept_ids)

    fresh_vectors: dict[str, np.ndarray] = {}
    if to_embed:
        if embed_fn is not None:
            if max_workers <= 1 or len(to_embed) == 1:
                for i, rec in enumerate(to_embed, 1):
                    fresh_vectors[rec["vec_id"]] = np.asarray(embed_fn(rec["embed_input"]), dtype=np.float16)
                    if checkpoint_every and checkpoint_cb and i % checkpoint_every == 0:
                        partial = _assemble_index(corpus_records, reusable_rows, fresh_vectors, dims=dims, model=model, preserved_images=preserved_images)
                        checkpoint_cb(partial, {"embedded_so_far": i, "total_to_embed": len(to_embed)})
            else:
                done_cnt = 0
                with ThreadPoolExecutor(max_workers=max_workers) as pool:
                    fut_map = {pool.submit(embed_fn, rec["embed_input"]): rec["vec_id"] for rec in to_embed}
                    for fut in as_completed(fut_map):
                        vid = fut_map[fut]
                        fresh_vectors[vid] = np.asarray(fut.result(), dtype=np.float16)
                        done_cnt += 1
                        if checkpoint_every and checkpoint_cb and done_cnt % checkpoint_every == 0:
                            partial = _assemble_index(corpus_records, reusable_rows, fresh_vectors, dims=dims, model=model, preserved_images=preserved_images)
                            checkpoint_cb(partial, {"embedded_so_far": done_cnt, "total_to_embed": len(to_embed)})
        else:
            bfn = embed_batch_fn or (lambda chunk_txts: embed_batch_texts(chunk_txts, dims=dims))
            step = max(1, min(100, int(batch_size or 80)))
            batches = [to_embed[i:i + step] for i in range(0, len(to_embed), step)]
            done_cnt = 0
            last_cp = 0
            if max_workers <= 1 or len(batches) == 1:
                for batch in batches:
                    vecs = bfn([r["embed_input"] for r in batch])
                    for rec, vec in zip(batch, vecs):
                        fresh_vectors[rec["vec_id"]] = np.asarray(vec, dtype=np.float16)
                    done_cnt += len(batch)
                    if checkpoint_every and checkpoint_cb and (done_cnt - last_cp) >= checkpoint_every:
                        last_cp = done_cnt
                        partial = _assemble_index(corpus_records, reusable_rows, fresh_vectors, dims=dims, model=model, preserved_images=preserved_images)
                        checkpoint_cb(partial, {"embedded_so_far": done_cnt, "total_to_embed": len(to_embed)})
            else:
                with ThreadPoolExecutor(max_workers=max_workers) as pool:
                    fut_map = {pool.submit(bfn, [r["embed_input"] for r in batch]): batch for batch in batches}
                    for fut in as_completed(fut_map):
                        batch = fut_map[fut]
                        vecs = fut.result()
                        for rec, vec in zip(batch, vecs):
                            fresh_vectors[rec["vec_id"]] = np.asarray(vec, dtype=np.float16)
                        done_cnt += len(batch)
                        if checkpoint_every and checkpoint_cb and (done_cnt - last_cp) >= checkpoint_every:
                            last_cp = done_cnt
                            partial = _assemble_index(corpus_records, reusable_rows, fresh_vectors, dims=dims, model=model, preserved_images=preserved_images)
                            checkpoint_cb(partial, {"embedded_so_far": done_cnt, "total_to_embed": len(to_embed)})

    final_index = _assemble_index(corpus_records, reusable_rows, fresh_vectors, dims=dims, model=model, preserved_images=preserved_images)
    stats = {
        "total_records": len(final_index.meta),
        "reused_unchanged": reused_count,
        "preserved_images": len(preserved_images),
        "embedded_delta": len(fresh_vectors),
        "removed_stale": removed_count,
        "dims": dims,
        "model": model,
        "ram_mb": round(final_index.ram_bytes / (1024 * 1024), 2),
    }
    return final_index, stats


def _assemble_index(
    corpus_records: list[dict],
    reusable_rows: dict,
    fresh_vectors: dict[str, np.ndarray],
    *,
    dims: int,
    model: str,
    preserved_images: list = (),
) -> SemanticIndex:
    kept_meta = []
    rows = []
    for rec in corpus_records:
        vid = rec["vec_id"]
        if vid in fresh_vectors:
            vec = fresh_vectors[vid]
        elif vid in reusable_rows and reusable_rows[vid][0] == rec["content_hash"]:
            vec = reusable_rows[vid][1]
        else:
            continue
        rows.append(np.asarray(vec, dtype=np.float16))
        kept_meta.append({
            "vec_id": vid,
            "kind": rec["kind"],
            "modality": rec.get("modality", "text"),
            "org_key": rec.get("org_key", ""),
            "product_id": rec.get("product_id", ""),
            "qmdb_ids": list(rec.get("qmdb_ids") or []),
            "photo_ids": list(rec.get("photo_ids") or []),
            "content_hash": rec["content_hash"],
        })
    for m_img, vec_img in preserved_images or ():
        rows.append(np.asarray(vec_img, dtype=np.float16))
        kept_meta.append(m_img)
    mat = np.vstack(rows).astype(np.float16) if rows else np.zeros((0, dims), dtype=np.float16)
    return SemanticIndex(mat, kept_meta, model=model, dims=dims)


def merge_photo_vectors(
    base_index: SemanticIndex,
    photo_records: list[dict],
    photo_vectors: dict[str, np.ndarray],
) -> SemanticIndex:
    """Қолданыстағы мәтіндік `SemanticIndex`-ке барлық рөлдік (`visual_role`) сурет векторларын біріктіреді."""
    kept_meta = []
    rows = []
    # Бұрынғы мәтін векторларын толық сақтаймыз (фото векторларын жаңа жиынмен алмастырамыз)
    for i, m in enumerate(base_index.meta):
        if m.get("modality") == "image":
            continue
        kept_meta.append(dict(m))
        rows.append(base_index.matrix[i])
    for rec in photo_records:
        vid = rec["vec_id"]
        vec = photo_vectors.get(vid)
        if vec is None:
            continue
        rows.append(np.asarray(vec, dtype=np.float16))
        kept_meta.append({
            "vec_id": vid,
            "kind": "photo",
            "modality": "image",
            "visual_role": str(rec.get("visual_role") or "packaged_retail"),
            "org_key": rec.get("org_key", ""),
            "product_id": rec.get("product_id", ""),
            "qmdb_ids": list(rec.get("qmdb_ids") or []),
            "photo_ids": [rec["photo_id"]] if rec.get("photo_id") else list(rec.get("photo_ids") or []),
            "content_hash": rec["content_hash"],
        })
    mat = np.vstack(rows).astype(np.float16) if rows else np.zeros((0, base_index.dims), dtype=np.float16)
    return SemanticIndex(mat, kept_meta, model=base_index.model, dims=base_index.dims)


_DISCOVERY_ACTIVE_ROLES = frozenset({"packaged_retail", "unpacked_retail", "restaurant_menu"})


def search_photo_verify(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    *,
    top_k: int = 5,
    min_score: float = 0.88,
    min_margin: float = 0.05,
    allow_packaged: bool = True,
    allow_exact_catalog: bool = False,
    exact_catalog_min_score: float = 0.90,
    exact_catalog_min_margin: float = 0.035,
    check_expired_ad: bool = True,
    expired_ad_min_score: float = 0.90,
    index: Optional[SemanticIndex] = None,
) -> Optional[dict]:
    """Қаптамалы тауар суретін `packaged_retail` кеңістігінен дәл тексереді (+ қаласа каталог/мәзір exact-match және мерзімі өткен кафе жарнамасын ұстайды).

    Қауіпсіздік қағидасы:
      - Нақты сертификат растау негізінен `visual_role="packaged_retail"` ішінен жүргізіледі (`>= 0.88`).
      - `allow_exact_catalog=True` болса, базадағы `restaurant_menu` / `unpacked_retail` каталог суретінің
        ДӘЛ ӨЗІ (`>= 0.94`, маржа `>= 0.04`) келсе ғана `is_exact_catalog=True` жалаушасымен танылады
        (үйде түсірілген кездейсоқ тағам/бөтелке 0.94-ке ешқашан жетпейді).
      - Егер `check_expired_ad=True` болса және сурет мерзімі өткен кафенің жарнамалық мәзіріне
        `>= 0.90` дәлдікпен сәйкес келсе, `is_expired_ad=True` ескерту жалаушасымен қайтарады.
    """
    if not image_bytes:
        return None
    idx = index if index is not None else get_live_index()
    if idx is None:
        return None
    if not any(m.get("modality") == "image" for m in idx.meta):
        return None
    try:
        qvec_f16 = embed_image_bytes(image_bytes, mime_type=mime_type or "image/jpeg")
        qvec = _l2_unit(qvec_f16.astype(np.float32))
    except Exception as e:
        print(f"[semantic_index] search_photo_verify embed error: {type(e).__name__}: {str(e)[:160]}")
        return None

    pkg_match = None
    if allow_packaged:
        search_floor = max(0.0, float(min_score) - float(min_margin) - 0.05)
        hits = idx.search(
            qvec,
            kind="photo",
            modality="image",
            visual_roles={"packaged_retail"},
            top_k=max(top_k, 8),
            min_score=search_floor,
        )
        if hits and hits[0]["score"] >= float(min_score):
            top1 = hits[0]
            other_org = next((h for h in hits[1:] if h.get("org_key") and h.get("org_key") != top1.get("org_key")), None)
            if other_org is None or (top1["score"] - other_org["score"]) >= float(min_margin):
                pkg_match = {
                    "org_key": top1.get("org_key", ""),
                    "product_id": top1.get("product_id", ""),
                    "qmdb_ids": list(top1.get("qmdb_ids") or []),
                    "photo_ids": list(top1.get("photo_ids") or []),
                    "score": top1["score"],
                    "margin": round(top1["score"] - other_org["score"], 4) if other_org else 1.0,
                    "visual_role": "packaged_retail",
                    "is_expired_ad": False,
                    "is_exact_catalog": False,
                    "candidates": [h for h in hits if h["score"] >= float(min_score)][:top_k],
                }

    exact_cat_match = None
    if allow_exact_catalog:
        cat_floor = max(0.0, float(exact_catalog_min_score) - float(exact_catalog_min_margin) - 0.04)
        cat_hits = idx.search(
            qvec,
            kind="photo",
            modality="image",
            visual_roles={"restaurant_menu", "unpacked_retail"},
            top_k=max(top_k, 8),
            min_score=cat_floor,
        )
        if cat_hits and cat_hits[0]["score"] >= float(exact_catalog_min_score):
            top1 = cat_hits[0]
            other_org = next((h for h in cat_hits[1:] if h.get("org_key") and h.get("org_key") != top1.get("org_key")), None)
            if other_org is None or (top1["score"] - other_org["score"]) >= float(exact_catalog_min_margin):
                exact_cat_match = {
                    "org_key": top1.get("org_key", ""),
                    "product_id": top1.get("product_id", ""),
                    "qmdb_ids": list(top1.get("qmdb_ids") or []),
                    "photo_ids": list(top1.get("photo_ids") or []),
                    "score": top1["score"],
                    "margin": round(top1["score"] - other_org["score"], 4) if other_org else 1.0,
                    "visual_role": top1.get("visual_role") or "restaurant_menu",
                    "is_expired_ad": False,
                    "is_exact_catalog": True,
                    "candidates": [h for h in cat_hits if h["score"] >= float(exact_catalog_min_score)][:top_k],
                }

    # Егер каталог/мәзір суреті 0.94+ дәл сәйкес келіп, әлсіз бөтелке/қаптама ұқсастығынан анық басым болса — соны таңдаймыз!
    if exact_cat_match and (pkg_match is None or exact_cat_match["score"] > pkg_match["score"] + 0.02):
        return exact_cat_match
    if pkg_match is not None:
        return pkg_match

    if check_expired_ad:
        exp_floor = max(0.0, float(expired_ad_min_score) - float(min_margin) - 0.04)
        exp_hits = idx.search(
            qvec,
            kind="photo",
            modality="image",
            visual_roles={"expired_menu"},
            top_k=6,
            min_score=exp_floor,
        )
        if exp_hits and exp_hits[0]["score"] >= float(expired_ad_min_score):
            top1 = exp_hits[0]
            other_org = next((h for h in exp_hits[1:] if h.get("org_key") and h.get("org_key") != top1.get("org_key")), None)
            if other_org is None or (top1["score"] - other_org["score"]) >= float(min_margin):
                return {
                    "org_key": top1.get("org_key", ""),
                    "product_id": top1.get("product_id", ""),
                    "qmdb_ids": list(top1.get("qmdb_ids") or []),
                    "photo_ids": list(top1.get("photo_ids") or []),
                    "score": top1["score"],
                    "margin": round(top1["score"] - other_org["score"], 4) if other_org else 1.0,
                    "visual_role": "expired_menu",
                    "is_expired_ad": True,
                    "is_exact_catalog": False,
                    "candidates": [h for h in exp_hits if h["score"] >= float(expired_ad_min_score)][:top_k],
                }
    return None


def search_visual_discovery(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    *,
    text_query: str = "",
    top_k: int = 8,
    min_score: float = 0.68,
    max_per_org: int = 2,
    index: Optional[SemanticIndex] = None,
) -> list[dict]:
    """Визуалды ұқсас тауарлар мен тағамдарды іздеу (Visual Discovery + Composed Image Retrieval).

    Барлық белсенді рөлдерден (`packaged_retail`, `unpacked_retail`, `restaurant_menu`) іздейді;
    `expired_menu` мен `third_party_drink` ешқашан ұсынысқа түспейді.
    Егер `text_query` берілсе, сурет пен мәтін іздеуін Weighted RRF арқылы біріктіреді.
    """
    if not image_bytes:
        return []
    idx = index if index is not None else get_live_index()
    if idx is None or not any(m.get("modality") == "image" for m in idx.meta):
        return []
    try:
        qvec_f16 = embed_image_bytes(image_bytes, mime_type=mime_type or "image/jpeg")
        qvec = _l2_unit(qvec_f16.astype(np.float32))
    except Exception as e:
        print(f"[semantic_index] search_visual_discovery embed error: {type(e).__name__}: {str(e)[:160]}")
        return []

    img_hits = idx.search(
        qvec,
        kind="photo",
        modality="image",
        visual_roles=_DISCOVERY_ACTIVE_ROLES,
        top_k=max(top_k * 4, 24),
        min_score=min_score,
    )
    if not img_hits:
        return []

    # Мәтіндік нақтылау болса (мыс. «1-2 адамдық бенто түрі», «пісірілген ролл») -> Weighted RRF
    clean_tq = " ".join(str(text_query or "").split()).strip()
    txt_ranks: dict[str, int] = {}
    if len(clean_tq) >= 6:
        try:
            tvec = embed_query_text(clean_tq)
            if tvec is not None:
                thits = idx.search(tvec, kind="product", modality="text", top_k=30, min_score=0.45)
                for r_i, th in enumerate(thits, start=1):
                    pid = th.get("product_id") or ""
                    if pid and pid not in txt_ranks:
                        txt_ranks[pid] = r_i
        except Exception:
            pass

    scored = []
    seen_pids = set()
    for r_i, h in enumerate(img_hits, start=1):
        pid = h.get("product_id") or ""
        if not pid or pid in seen_pids:
            continue
        seen_pids.add(pid)
        rrf = 1.35 / (60.0 + r_i)
        if pid in txt_ranks:
            rrf += 1.0 / (60.0 + txt_ranks[pid])
        scored.append((rrf, h))
    scored.sort(key=lambda x: (-x[0], -x[1]["score"]))

    out = []
    org_counts: dict[str, int] = {}
    for _, h in scored:
        ok = h.get("org_key") or ""
        if ok and org_counts.get(ok, 0) >= max_per_org:
            continue
        if ok:
            org_counts[ok] = org_counts.get(ok, 0) + 1
        out.append({
            "product_id": h["product_id"],
            "org_key": ok,
            "qmdb_ids": list(h.get("qmdb_ids") or []),
            "photo_ids": list(h.get("photo_ids") or []),
            "visual_role": h.get("visual_role", ""),
            "score": h["score"],
        })
        if len(out) >= top_k:
            break
    return out


def find_similar_products(
    product_id: str,
    *,
    city: str = "",
    limit: int = 6,
    active_only: bool = True,
    db=None,
    index: Optional[SemanticIndex] = None,
) -> dict:
    """0 теңгелік, <5 мс векторлық «Ұқсас халал тауарлар» іздеуі (Gemini API шақырылмайды!)."""
    t0 = time.perf_counter()
    pid = str(product_id or "").strip()
    idx = index if index is not None else get_live_index()
    if not pid or idx is None:
        return {"product_id": pid, "city": city, "items": [], "ms": round((time.perf_counter() - t0) * 1000, 1)}

    import org_catalog
    if db is not None and not org_catalog.ready():
        org_catalog.ready(db)
    prods_map = org_catalog._S.get("products") or {}
    src_p = prods_map.get(pid)

    # 1. Өнімнің бар сурет және/немесе мәтін векторларын тікелей RAM матрицасынан аламыз
    txt_row = idx.by_vec_id.get(f"prod:{pid}")
    img_row = None
    if src_p and src_p.get("o") and (src_p.get("f") or []):
        img_row = idx.by_vec_id.get(f"photo:{src_p['o']}:{src_p['f'][0]}")
    if img_row is None:
        for i_m, m in enumerate(idx.meta):
            if m.get("modality") == "image" and m.get("product_id") == pid:
                img_row = i_m
                break

    if txt_row is None and img_row is None:
        return {"product_id": pid, "city": city, "items": [], "ms": round((time.perf_counter() - t0) * 1000, 1)}

    rrf_scores: dict[str, float] = {}
    if img_row is not None:
        iv = idx.matrix[img_row].astype(np.float32)
        ihits = idx.search(iv, kind="photo", modality="image", visual_roles=_DISCOVERY_ACTIVE_ROLES, top_k=40, min_score=0.62)
        for rank, h in enumerate(ihits, start=1):
            cpid = h.get("product_id") or ""
            if cpid and cpid != pid:
                rrf_scores[cpid] = rrf_scores.get(cpid, 0.0) + 1.25 / (60.0 + rank)
    if txt_row is not None:
        tv = idx.matrix[txt_row].astype(np.float32)
        thits = idx.search(tv, kind="product", modality="text", top_k=40, min_score=0.52)
        for rank, h in enumerate(thits, start=1):
            cpid = h.get("product_id") or ""
            if cpid and cpid != pid:
                rrf_scores[cpid] = rrf_scores.get(cpid, 0.0) + 1.0 / (60.0 + rank)

    # Қала бойынша басымдық беру (бар болса)
    city_org_keys = set()
    clean_city = str(city or "").strip().lower()
    if clean_city:
        try:
            from db_core import CACHE, load_cache
            load_cache()
            for comp in CACHE.get("companies") or ():
                reg = str(comp.get("region_name") or "").lower()
                cities_c = [str(c).lower() for c in (comp.get("cities") or [])]
                if clean_city[:5] in reg or any(clean_city[:5] in c for c in cities_c):
                    ok = org_catalog.org_of(comp.get("id"))
                    if ok:
                        city_org_keys.add(ok)
        except Exception:
            pass

    ranked = sorted(rrf_scores.items(), key=lambda x: -x[1])
    city_cards, other_cards = [], []
    org_used: dict[str, int] = {}
    for cpid, _sc in ranked:
        p = prods_map.get(cpid)
        if not p or org_catalog._is_hidden_product(p):
            continue
        code, _ = org_catalog.live_status(p)
        if active_only and code not in ("listed", "restaurant", "unlisted"):
            continue
        ok = p.get("o") or ""
        if ok and org_used.get(ok, 0) >= 2:
            continue
        card = org_catalog.card(p)
        if ok:
            org_used[ok] = org_used.get(ok, 0) + 1
        if city_org_keys and ok in city_org_keys:
            city_cards.append(card)
        else:
            other_cards.append(card)
        if len(city_cards) >= limit:
            break

    items = (city_cards + other_cards)[:limit]
    return {
        "product_id": pid,
        "city": city,
        "items": items,
        "ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def fuse_rrf(lexical_ids: list[str], semantic_ids: list[str], *, k: int = 60, limit: int = 12) -> list[str]:
    """Дәл/RapidFuzz нәтижелері мен 3 072-dim семантикалық нәтижелерді Reciprocal Rank Fusion арқылы біріктіреді."""
    scores: dict[str, float] = {}
    for rank, item_id in enumerate(lexical_ids, start=1):
        if item_id:
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    for rank, item_id in enumerate(semantic_ids, start=1):
        if item_id:
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    return [item_id for item_id, _ in ranked[:limit]]


# ── GCS сақтау және Cloud Run жадына тірідей жүктеу ──────────────────────────

_LIVE_STATE = {
    "index": None,
    "stamp": "",
    "checked_at": 0.0,
}
_LIVE_LOCK = threading.Lock()
_SYNC_LOCK = threading.Lock()


def upload_index_to_gcs(
    index: SemanticIndex,
    gcs_client=None,
    *,
    bucket_name: str = DEFAULT_BUCKET,
    prefix: str = DEFAULT_PREFIX,
) -> dict:
    """Атомарлы жариялау: алдымен нұсқаланған `.npz` жүктеледі, соңынан `manifest.json` сілтемесі жаңартылады."""
    if gcs_client is None:
        from google.cloud import storage
        gcs_client = storage.Client()
    bucket = gcs_client.bucket(bucket_name)
    npz_bytes = index.to_npz_bytes()
    sha = hashlib.sha256(npz_bytes).hexdigest()[:16]
    safe_stamp = re.sub(r"[^0-9A-Za-z_-]+", "-", index.stamp)
    blob_name = f"{prefix.rstrip('/')}/index_{safe_stamp}_{sha}.npz"

    npz_blob = bucket.blob(blob_name)
    npz_blob.upload_from_string(npz_bytes, content_type="application/octet-stream")

    manifest = {
        "model": index.model,
        "dims": index.dims,
        "schema_version": index.schema_version,
        "stamp": index.stamp,
        "count": len(index.meta),
        "npz_blob": blob_name,
        "npz_bytes": len(npz_bytes),
        "sha256": sha,
    }
    man_blob = bucket.blob(f"{prefix.rstrip('/')}/manifest.json")
    man_blob.upload_from_string(
        json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        content_type="application/json",
    )
    return manifest


def load_index_from_gcs(
    gcs_client=None,
    *,
    bucket_name: str = DEFAULT_BUCKET,
    prefix: str = DEFAULT_PREFIX,
) -> Optional[SemanticIndex]:
    if gcs_client is None:
        from google.cloud import storage
        gcs_client = storage.Client()
    bucket = gcs_client.bucket(bucket_name)
    man_blob = bucket.blob(f"{prefix.rstrip('/')}/manifest.json")
    if not man_blob.exists():
        return None
    manifest = json.loads(man_blob.download_as_bytes().decode("utf-8"))
    npz_name = manifest.get("npz_blob")
    if not npz_name:
        return None
    raw = bucket.blob(npz_name).download_as_bytes()
    return SemanticIndex.from_npz_bytes(raw, expected_model=EMBED_MODEL, expected_dims=EMBED_DIMS)


def get_live_index(gcs_client=None) -> Optional[SemanticIndex]:
    """Қосулы болса (`SEMANTIC_INDEX_ENABLED=1`), GCS-тен жадқа жүктеп, 10 минут сайын жаңа нұсқаны тексереді."""
    if not is_semantic_index_enabled():
        return None
    now = time.monotonic()
    cur = _LIVE_STATE["index"]
    if cur is not None and (now - _LIVE_STATE["checked_at"]) < REFRESH_CHECK_S:
        return cur
    with _LIVE_LOCK:
        if _LIVE_STATE["index"] is not None and (time.monotonic() - _LIVE_STATE["checked_at"]) < REFRESH_CHECK_S:
            return _LIVE_STATE["index"]
        try:
            if gcs_client is None:
                from google.cloud import storage
                gcs_client = storage.Client()
            bucket = gcs_client.bucket(DEFAULT_BUCKET)
            man_blob = bucket.blob(f"{DEFAULT_PREFIX.rstrip('/')}/manifest.json")
            _LIVE_STATE["checked_at"] = time.monotonic()
            if not man_blob.exists():
                return _LIVE_STATE["index"]
            manifest = json.loads(man_blob.download_as_bytes().decode("utf-8"))
            if manifest.get("stamp") != _LIVE_STATE["stamp"] or _LIVE_STATE["index"] is None:
                raw = bucket.blob(manifest["npz_blob"]).download_as_bytes()
                idx = SemanticIndex.from_npz_bytes(raw, expected_model=EMBED_MODEL, expected_dims=EMBED_DIMS)
                _LIVE_STATE["index"] = idx
                _LIVE_STATE["stamp"] = idx.stamp
        except Exception as e:
            print(f"[semantic_index] get_live_index error: {type(e).__name__}: {str(e)[:160]}")
        return _LIVE_STATE["index"]


_VLM_META_STATE = {
    "passports": None,
    "summaries": None,
    "passports_at": 0.0,
    "summaries_at": 0.0,
}
_VLM_META_LOCK = threading.Lock()


def _load_json_from_gcs(
    filename: str,
    gcs_client=None,
    *,
    bucket_name: str = DEFAULT_BUCKET,
    prefix: str = DEFAULT_PREFIX,
) -> dict:
    try:
        if gcs_client is None:
            from google.cloud import storage
            gcs_client = storage.Client()
        blob = gcs_client.bucket(bucket_name).blob(f"{prefix.rstrip('/')}/{filename}")
        if not blob.exists():
            return {}
        data = json.loads(blob.download_as_bytes().decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"[semantic_index] load {filename} warning: {type(e).__name__}: {str(e)[:120]}")
        return {}


def get_visual_passports(gcs_client=None) -> dict:
    """12 965 суреттің VLM паспортын (`org:photo_id -> {cat_kz, cat_ru, syn, ...}`) жадта 10 мин кэштейді."""
    if not is_semantic_index_enabled():
        return {}
    now = time.monotonic()
    cur = _VLM_META_STATE["passports"]
    if cur is not None and (now - _VLM_META_STATE["passports_at"]) < REFRESH_CHECK_S:
        return cur
    with _VLM_META_LOCK:
        if _VLM_META_STATE["passports"] is not None and (time.monotonic() - _VLM_META_STATE["passports_at"]) < REFRESH_CHECK_S:
            return _VLM_META_STATE["passports"]
        data = _load_json_from_gcs("visual_passports.json", gcs_client=gcs_client)
        _VLM_META_STATE["passports"] = data
        _VLM_META_STATE["passports_at"] = time.monotonic()
        return data


def get_org_visual_summaries(gcs_client=None) -> dict:
    """360+ мекеменің визуалды түйіндемесін (`org_key -> {top_categories, top_synonyms, ...}`) жадта 10 мин кэштейді."""
    if not is_semantic_index_enabled():
        return {}
    now = time.monotonic()
    cur = _VLM_META_STATE["summaries"]
    if cur is not None and (now - _VLM_META_STATE["summaries_at"]) < REFRESH_CHECK_S:
        return cur
    with _VLM_META_LOCK:
        if _VLM_META_STATE["summaries"] is not None and (time.monotonic() - _VLM_META_STATE["summaries_at"]) < REFRESH_CHECK_S:
            return _VLM_META_STATE["summaries"]
        data = _load_json_from_gcs("org_visual_summaries.json", gcs_client=gcs_client)
        _VLM_META_STATE["summaries"] = data
        _VLM_META_STATE["summaries_at"] = time.monotonic()
        return data


def semantic_search_place_ids(
    query: str,
    *,
    top_k: int = 12,
    index: Optional[SemanticIndex] = None,
    embed_fn=None,
) -> list[dict]:
    """Картадағы тағам/өнім іздеуі («палау», «бенто торт», «суши Тараз»):
    3 072-өлшемді индекс арқылы сәйкес мекемелердің `org_key` және `qmdb_ids` тізімін қайтарады."""
    q = str(query or "").strip()
    if len(q) < 2:
        return []
    idx = index if index is not None else get_live_index()
    if idx is None:
        return []
    try:
        qvec = embed_fn(q) if embed_fn is not None else embed_query(q)
    except Exception as e:
        print(f"[semantic_index] semantic_search_place_ids embed warning: {type(e).__name__}: {str(e)[:120]}")
        return []
    if qvec is None:
        return []

    org_scores: dict[str, float] = {}
    org_qids: dict[str, list[str]] = {}
    for h in idx.search(qvec, kind="org", modality="text", top_k=top_k * 2, min_score=0.40):
        ok = str(h.get("org_key") or "").strip()
        qids = [str(x).replace("c_", "") for x in (h.get("qmdb_ids") or []) if str(x).strip()]
        ident = ok or (f"qmdb:{qids[0]}" if qids else "")
        if not ident:
            continue
        sc = float(h.get("score") or 0.0)
        if sc > org_scores.get(ident, 0.0):
            org_scores[ident] = sc
        if qids:
            org_qids.setdefault(ident, []).extend(x for x in qids if x not in org_qids.get(ident, []))

    for h in idx.search(qvec, kind="product", modality="text", top_k=top_k * 3, min_score=0.42):
        ok = str(h.get("org_key") or "").strip()
        if not ok:
            continue
        sc = float(h.get("score") or 0.0) * 0.96
        if sc > org_scores.get(ok, 0.0):
            org_scores[ok] = sc

    ranked = sorted(org_scores.items(), key=lambda x: -x[1])[:top_k]
    return [
        {
            "org_key": ("" if ident.startswith("qmdb:") else ident),
            "qmdb_ids": org_qids.get(ident, []),
            "score": round(sc, 4),
        }
        for ident, sc in ranked
    ]


def sync_live_index(db, gcs_client=None, *, max_workers: int = 4, force_upload: bool = False) -> dict:
    """Толық автоматты дельта-синхрон: `approve` немесе апталық радар/жаңартудан кейін ТЕК өзгергендерді
    `3 072`-dim векторизациялап, GCS-ке атомарлы жариялайды және сервер жадын тірідей жаңартады."""
    with _SYNC_LOCK:
        from db_core import CACHE, load_cache
        import org_catalog

        load_cache()
        org_catalog.ready(db)
        try:
            org_catalog.refresh(db)
        except Exception as e:
            print(f"[semantic_index] org_catalog.refresh warning: {type(e).__name__}: {str(e)[:140]}")

        slim_orgs = dict(org_catalog._S.get("orgs") or {})
        products = dict(org_catalog._S.get("products") or {})
        orgs = load_full_orgs_from_firestore(db, slim_orgs)
        qmdb_companies = list(CACHE.get("companies") or [])
        vp_map = _load_json_from_gcs("visual_passports.json", gcs_client=gcs_client)
        os_map = _load_json_from_gcs("org_visual_summaries.json", gcs_client=gcs_client)
        records = collect_corpus(
            orgs,
            products,
            qmdb_companies,
            visual_passports=vp_map,
            org_visual_summaries=os_map,
        )

        existing = load_index_from_gcs(gcs_client=gcs_client)
        idx, stats = sync_incremental(records, existing, max_workers=max_workers)
        changed = (
            existing is None
            or stats["embedded_delta"] > 0
            or stats["removed_stale"] > 0
            or force_upload
        )
        manifest = None
        if changed:
            manifest = upload_index_to_gcs(idx, gcs_client=gcs_client)
            with _LIVE_LOCK:
                _LIVE_STATE["index"] = idx
                _LIVE_STATE["stamp"] = idx.stamp
                _LIVE_STATE["checked_at"] = time.monotonic()
        return {"ok": True, "changed": changed, "stats": stats, "manifest": manifest}


# ── Дерекқор дайындығын тексеру аудиті (Ешқандай эмбеддинг API шақырмайды!) ─

def audit_corpus_readiness(orgs: dict, products: dict, qmdb_companies: list = ()) -> dict:
    """Базадағы мәліметтердің эмбеддингке дайындығын егжей-тегжейлі өлшейді (API шығыны = 0)."""
    records = collect_corpus(orgs, products, qmdb_companies)
    org_recs = [r for r in records if r["vec_id"].startswith("org:")]
    qmdb_fallback_recs = [r for r in records if r["vec_id"].startswith("qmdb:")]
    prod_recs = [r for r in records if r["kind"] == "product"]

    prods_by_org = collections.Counter(r["org_key"] for r in prod_recs)
    zero_prod_orgs = [r["org_key"] for r in org_recs if prods_by_org.get(r["org_key"], 0) == 0]
    short_org_cards = [r["org_key"] for r in org_recs if len(r["text"]) < 140]
    short_prod_cards = [r["product_id"] for r in prod_recs if len(r["title"]) < 10]
    photo_linked_orgs = sum(1 for r in org_recs if r.get("photo_ids"))
    photo_linked_prods = sum(1 for r in prod_recs if r.get("photo_ids"))

    total_chars = sum(len(r["embed_input"]) for r in records)
    est_tokens = max(1, total_chars // 3)  # Кирилл/қазақ мәтінінде орташа ~3 таңба ≈ 1 токен
    ram_mb_f16 = round((len(records) * EMBED_DIMS * 2) / (1024 * 1024), 2)

    return {
        "model": EMBED_MODEL,
        "dims": EMBED_DIMS,
        "schema_version": SCHEMA_VERSION,
        "orgs_passport_count": len(org_recs),
        "qmdb_unstudied_fallback_count": len(qmdb_fallback_recs),
        "visible_products_count": len(prod_recs),
        "hidden_products_excluded": max(0, len(products or {}) - len(prod_recs)),
        "total_vectors_planned": len(records),
        "orgs_with_zero_products": len(zero_prod_orgs),
        "orgs_with_photo_ids": photo_linked_orgs,
        "products_with_photo_ids": photo_linked_prods,
        "short_org_cards_under_140c": len(short_org_cards),
        "short_prod_titles_under_10c": len(short_prod_cards),
        "total_embed_chars": total_chars,
        "estimated_tokens": est_tokens,
        "estimated_paid_cost_usd": round((est_tokens / 1_000_000.0) * 0.20, 3),
        "estimated_batch_cost_usd": round((est_tokens / 1_000_000.0) * 0.10, 3),
        "estimated_ram_float16_mb": ram_mb_f16,
    }


def load_full_orgs_from_firestore(db, slim_orgs: Optional[dict] = None) -> dict:
    """`app_cache/orgs_00..15` ішіндегі ықшам `slim_org` жоғалтатын `certified_list`, `faq`, `photos` өрістерін
    толық `orgs` коллекциясынан қосып жүктейді (585 тауарсыз мекеме мен болашақ фото-граф үшін)."""
    merged = dict(slim_orgs or {})
    if db is None:
        return merged
    try:
        for snap in db.collection("orgs").stream():
            full_doc = snap.to_dict() or {}
            base = dict(merged.get(snap.id) or {})
            base.update(full_doc)
            merged[snap.id] = base
    except Exception as e:
        print(f"[semantic_index] load_full_orgs_from_firestore fallback: {type(e).__name__}: {str(e)[:160]}")
    return merged


def _cli():
    parser = argparse.ArgumentParser(description="Halal Damu 3072-dim gemini-embedding-2 Semantic Index Tool")
    parser.add_argument("--audit", action="store_true", help="Базаның дайындығын оқу режимінде тексеру (API шақырылмайды)")
    parser.add_argument("--preview", type=str, default="", help="Нақты мекеме кілтінің канондық вектор мәтінін көрсету")
    parser.add_argument("--sync", action="store_true", help="Инкременталды индексті есептеу және GCS-ке жүктеу")
    parser.add_argument("--confirm-embed", action="store_true", help="--sync кезінде эмбеддинг API шақыруды нақты растау")
    parser.add_argument("--workers", type=int, default=4, help="Параллель batch ағындарының саны")
    args = parser.parse_args()

    from db_core import CACHE, db, load_cache
    import org_catalog

    load_cache()
    slim_orgs, products = org_catalog._read_packs(db)
    org_catalog._install(slim_orgs, products)
    orgs = load_full_orgs_from_firestore(db, slim_orgs)
    qmdb_companies = list(CACHE.get("companies") or [])

    if args.preview:
        key = args.preview.strip()
        odoc = orgs.get(key)
        if not odoc:
            raise SystemExit(f"Мекеме табылмады: {key}")
        prods = [p for p in products.values() if p.get("o") == key]
        card = build_org_canonical_card(key, odoc, prods)
        print("=== ORG CANONICAL CARD ===")
        print(json.dumps(card, ensure_ascii=False, indent=2))
        for p in prods[:3]:
            pc = build_product_canonical_card(p, parent_org=odoc)
            if pc:
                print("=== PRODUCT SAMPLE ===")
                print(json.dumps(pc, ensure_ascii=False, indent=2))
        return

    if args.audit or not args.sync:
        report = audit_corpus_readiness(orgs, products, qmdb_companies)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    if args.sync:
        if not args.confirm_embed:
            raise SystemExit("ҚОРҒАНЫС: Эмбеддингті бастау үшін --sync жанына --confirm-embed жалаушасын қосып беріңіз.")
        records = collect_corpus(orgs, products, qmdb_companies)
        existing = load_index_from_gcs()
        idx, stats = sync_incremental(records, existing, max_workers=max(1, args.workers), checkpoint_every=2000)
        manifest = upload_index_to_gcs(idx)
        print(json.dumps({"stats": stats, "manifest": manifest}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _cli()
