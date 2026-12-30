# -*- coding: utf-8 -*-
"""Паспорт конвейеріне арналған gemini-decision-2 сапа бақылауы (QC).

Қолданушылардың GEMINI_API_KEY кілтіне ЕШҚАШАН тимейді: тек бөлек INTAKE_GEMINI_API_KEY
кілтімен жұмыс істейді (Ш-057, Патша мақұлдаған 2026-12-30). Сыртқы pip пакетсіз
(тек стандартты urllib + Pillow) REST `/v1beta/decisions` арқылы шақырады.

3 мүмкіндік:
  1. check_passport_text(d)               — жасырын PR, ескіретін уақыт сөздері, өз үкімі, белгіленбеген шошқа/спирт
  2. match_qmdb_product(name, note, list) — стеммингтен өтпеген KZ/RU атауларды ҚМДБ тізімімен семантикалық салыстыру
  3. qc_org_photos(work, keys)            — 3-түсті Светофор (қатаң шек p >= 0.92 + 5% бақылау іріктемесі):
       🟢 green      — сенімді таза (автоматты use=True; 5%-ы кездейсоқ бақылауға 🔍 түседі)
       🔴 red        — сенімді жарамсыз (шешімдер.json-ға автоматты use=False + flag)
       🟡 yellow     — күмәнді не қаптама/харам ескертуі (Neon көзбен тексеретін параққа шығады)
"""
import base64
import hashlib
import io
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"
DEFAULT_MODEL = "gemini-decision-2"

# Қатаң баптау (Патша бекіткен, 2026-12-30): p >= 0.92 жасыл + 5% кездейсоқ бақылау
THRESHOLDS = {
    "photo_green_min": 0.92,        # matches_product_name >= 0.92
    "photo_green_risk_max": 0.08,   # барлық тәуекел сигналы <= 0.08
    "photo_red_min": 0.90,          # сенімді жарамсыз -> авто use=False
    "photo_not_match_max": 0.10,    # matches_product_name <= 0.10 -> авто use=False
    "photo_haram_alert": 0.25,      # шошқа/спиртке >=25% күмән -> МІНДЕТТІ сары + ескерту
    "photo_spot_check_rate": 0.05,  # жасыл суреттердің 5%-ы бақылау парағына түседі
    "text_pr_noul": 0.78,           # жасырын жарнама/мақтау шегі
    "text_time_noul": 0.78,         # ескіретін уақыт сөздері шегі
    "text_verdict_noul": 0.80,      # өз атынан халал/харам үкім шегі
    "text_pork_noul": 0.72,         # белгіленбеген шошқа/бекон/шпик/спирт шегі
    "qmdb_match_noul": 0.82,        # ҚМДБ тізімімен семантикалық сәйкестік шегі
}

_CIRCUIT_OPEN_UNTIL = 0.0
_CIRCUIT_COOLDOWN_SEC = 600.0


def _api_key():
    """Тек INTAKE_GEMINI_API_KEY кілтін оқиды — қолданушылардың GEMINI_API_KEY кілтіне тимейді."""
    return (os.environ.get("INTAKE_GEMINI_API_KEY") or "").strip()


def is_enabled():
    """INTAKE_GEMINI_API_KEY бар және INTAKE_DECISION_QC өшірілмеген болса True."""
    flag = (os.environ.get("INTAKE_DECISION_QC") or "1").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    if not _api_key():
        return False
    if time.time() < _CIRCUIT_OPEN_UNTIL:
        return False
    return True


def _model_name():
    return (os.environ.get("INTAKE_DECISION_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def _call_decisions(input_payload, questions, timeout=20):
    """REST POST /v1beta/decisions -> answers dict немесе None (қате болса fail-open)."""
    global _CIRCUIT_OPEN_UNTIL
    if not is_enabled():
        return None
    key = _api_key()
    body = json.dumps(
        {"model": _model_name(), "input": input_payload, "questions": questions},
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("answers") or {}
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            if e.code in (400, 401, 402, 403):
                _CIRCUIT_OPEN_UNTIL = time.time() + _CIRCUIT_COOLDOWN_SEC
                print(f"[qc_decision] Circuit breaker ({e.code}): {err_body}")
                return None
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            print(f"[qc_decision] HTTP {e.code}: {err_body}")
            return None
        except Exception as e:
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            print(f"[qc_decision] Желі қатесі: {type(e).__name__}: {e}")
            return None
    return None


def _noul(answers, qid, default=0.0):
    a = (answers or {}).get(qid)
    if isinstance(a, dict):
        v = a.get("noul")
        return float(v) if v is not None else default
    v = getattr(a, "noul", None)
    return float(v) if v is not None else default


# ── 1. МӘТІНДІК ПАСПОРТ QC (PR, ескіретін уақыт, өз үкімі, шошқа/спирт) ─────

_TEXT_QC_QUESTIONS = {
    "has_promotional_tone": {
        "type": "noul",
        "instructions": (
            "Does this Kazakh/Russian organization passport description contain promotional hype, "
            "marketing clichés, or subjective praise (e.g. 'любимый бренд казахстанцев', 'высочайшее качество', "
            "'ерекше дәмімен танымал', 'ең үздік таңдау') instead of calm, neutral factual reporting?"
        ),
    },
    "has_time_relative_phrase": {
        "type": "noul",
        "instructions": (
            "Does the description use relative time phrases that will become stale (e.g. 'скоро истекает', "
            "'через два месяца', 'биылғы күзде бітеді', 'жақында ашылды', 'в этом году') instead of exact dates?"
        ),
    },
    "has_own_halal_verdict": {
        "type": "noul",
        "instructions": (
            "Does the text issue an independent religious halal/haram fatwa/verdict in the author's own voice "
            "(e.g. 'бұл өнім 100% халал', 'мы гарантируем халяльность') instead of neutrally reporting QMDB "
            "(ДУМК «Халал Даму») certificate records?"
        ),
    },
    "has_unflagged_pork_or_alcohol": {
        "type": "noul",
        "instructions": (
            "Do any of the listed products (which are NOT already marked as containing pork) mention pork, "
            "lard, bacon, ham, шпик, ветчина, карбонад, рулька, сало, свинина, шошқа еті, or intoxicating "
            "alcohol (вино, ром, коньяк, спирт, ликер) in their name or note?"
        ),
    },
}


def check_passport_text(d, call_fn=None):
    """Паспорт мәтіні мен өнім тізімін gemini-decision-2 арқылы тексереді -> {"ok": bool, "warnings": [...], "probs": {...}}."""
    if call_fn is None and not is_enabled():
        return {"ok": False, "warnings": [], "probs": {}}
    desc_kz = " ".join(d.get("desc_kz") or [])[:1200]
    desc_ru = " ".join(d.get("desc_ru") or [])[:1200]
    # Шошқа еті мәртебесі әлі қойылмаған өнімдерді ғана тексереміз
    unflagged = [
        f"{p.get('name', '')} ({p.get('halal', '')}) {p.get('note', '')}".strip()[:140]
        for p in (d.get("products") or [])
        if "шошқа" not in str(p.get("halal") or "").lower()
    ][:80]
    payload = json.dumps(
        {
            "title": str(d.get("title") or "")[:120],
            "desc_kz": desc_kz,
            "desc_ru": desc_ru,
            "products_not_marked_pork": unflagged,
        },
        ensure_ascii=False,
    )
    answers = (call_fn or _call_decisions)(payload, _TEXT_QC_QUESTIONS)
    if not answers:
        return {"ok": False, "warnings": [], "probs": {}}

    probs = {
        "pr": round(_noul(answers, "has_promotional_tone"), 3),
        "time": round(_noul(answers, "has_time_relative_phrase"), 3),
        "verdict": round(_noul(answers, "has_own_halal_verdict"), 3),
        "pork": round(_noul(answers, "has_unflagged_pork_or_alcohol"), 3),
    }
    warnings = []
    if probs["pr"] >= THRESHOLDS["text_pr_noul"]:
        warnings.append(f"жасырын мақтау/жарнама реңкі байқалды (p={probs['pr']})")
    if probs["time"] >= THRESHOLDS["text_time_noul"]:
        warnings.append(f"ескіретін уақыт сөзі бар сияқты — нақты күнін жазыңыз (p={probs['time']})")
    if probs["verdict"] >= THRESHOLDS["text_verdict_noul"]:
        warnings.append(f"өз атынан халал/харам үкім айтылған сияқты — тек ҚМДБ дерегін келтіріңіз (p={probs['verdict']})")
    if probs["pork"] >= THRESHOLDS["text_pork_noul"]:
        warnings.append(f"өнім атауы/ескертпесінде белгіленбеген шошқа/бекон/шпик/спирт болуы мүмкін — ҚАРА! (p={probs['pork']})")
    return {"ok": True, "warnings": warnings, "probs": probs}


# ── 2. ҚМДБ ТІЗІМІМЕН СЕМАНТИКАЛЫҚ САЛЫСТЫРУ ─────────────────────────────────

_QMDB_MATCH_QUESTIONS = {
    "is_in_qmdb_list": {
        "type": "noul",
        "instructions": (
            "Is the target product covered by any item in the official QMDB certified product list? "
            "Account for Kazakh/Russian translations (e.g. 'Сиыр етінен шұжық' == 'Колбаса говяжья'), "
            "abbreviations, weight/pack variations, or umbrella line names. Answer FALSE if it is a "
            "genuinely different product type not present in the official list."
        ),
    },
}


def match_qmdb_product(product_name, product_note, qmdb_list_text, call_fn=None):
    """Стеммингтен өтпеген тауарды ҚМДБ ресми тізімімен мағыналық салыстырады."""
    if call_fn is None and not is_enabled():
        return {"ok": False, "matched": False, "prob": 0.0}
    if not (product_name or "").strip() or not (qmdb_list_text or "").strip():
        return {"ok": False, "matched": False, "prob": 0.0}
    payload = json.dumps(
        {
            "target_product": str(product_name)[:200],
            "note": str(product_note or "")[:240],
            "qmdb_certified_list": str(qmdb_list_text)[:2500],
        },
        ensure_ascii=False,
    )
    answers = (call_fn or _call_decisions)(payload, _QMDB_MATCH_QUESTIONS)
    if not answers:
        return {"ok": False, "matched": False, "prob": 0.0}
    prob = round(_noul(answers, "is_in_qmdb_list"), 3)
    return {"ok": True, "matched": prob >= THRESHOLDS["qmdb_match_noul"], "prob": prob}


# ── 3. СУРЕТТЕРДІ 3-ТҮСТІ СВЕТОФОРМЕН ТЕКСЕРУ (🟢 / 🟡 / 🔴 + 5% 🔍) ─────────

_PHOTO_QC_QUESTIONS = {
    "matches_product_name": {
        "type": "noul",
        "instructions": (
            "Does this photo actually depict the named food/drink product (matching brand and product type, "
            "not a completely different brand or unrelated item)?"
        ),
    },
    "is_ai_generated": {
        "type": "noul",
        "instructions": (
            "Is this image AI-generated or heavily AI-rendered (e.g. Wolt 'AI' badge, Gemini sparkle watermark, "
            "garbled/nonsense Cyrillic/Latin text on packaging, unnaturally plastic/synthetic render)?"
        ),
    },
    "is_promo_or_logo_only": {
        "type": "noul",
        "instructions": (
            "Is this image NOT a usable product photo — e.g. only a company logo, store exterior/interior, "
            "promotional banner with big price/discount/акция overlay, empty placeholder, or generic category icon?"
        ),
    },
    "packaging_mismatch": {
        "type": "noul",
        "instructions": (
            "Does the visible packaging label conflict with the stated product name in flavor, fat %, weight, "
            "or sub-variant (e.g. name says '1.5% кефир' but package clearly reads '3.2% ряженка')?"
        ),
    },
    "has_haram_label_visible": {
        "type": "noul",
        "instructions": (
            "Does any visible text on the package mention pork, lard, bacon, ham, свинина, шпик, шошқа, "
            "gelatin (желатин), or alcohol (спирт, вино, ром, коньяк)?"
        ),
    },
}


def _encode_image_for_qc(image_path, max_side=1024):
    """Суретті Pillow арқылы <=1024px JPEG-ке сығып base64 қайтарады (жылдам әрі арзан)."""
    from PIL import Image, ImageOps
    with Image.open(image_path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P", "PA"):
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
        else:
            im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg"


def _file_sha16(image_path):
    h = hashlib.sha256()
    with open(image_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _classify_photo_probs(probs):
    """Ықтималдықтарды 3 аймаққа (green / red / yellow) және нақты себепке жіктейді."""
    m = probs["match"]
    ai = probs["ai"]
    promo = probs["promo"]
    mis = probs["mismatch"]
    haram = probs["haram"]

    # 1) Қаптамада шошқа/желатин/спиртке тіпті 25%+ күмән -> МІНДЕТТІ сары (Neon үлкейтіп оқиды!)
    if haram >= THRESHOLDS["photo_haram_alert"]:
        return "yellow", f"қаптамада шошқа/желатин/спирт күмәні — үлкейтіп оқы (p={haram})"

    # 2) 🔴 Сенімді жарамсыз -> автоматты use=False
    if ai >= THRESHOLDS["photo_red_min"]:
        return "red", f"ЖИ салған сурет (decision-2, p={ai})"
    if promo >= THRESHOLDS["photo_red_min"]:
        return "red", f"тауар емес: жарнама/логотип/дүкен суреті (decision-2, p={promo})"
    if m <= THRESHOLDS["photo_not_match_max"]:
        return "red", f"сурет сай емес: басқа тауар (decision-2, match={m})"

    # 3) 🟢 Қатаң сенімді таза (p >= 0.92 және барлық тәуекел <= 0.08)
    rmax = THRESHOLDS["photo_green_risk_max"]
    if m >= THRESHOLDS["photo_green_min"] and max(ai, promo, mis, haram) <= rmax:
        return "green", ""

    # 4) 🟡 Қалған барлық күмәнді жағдай -> Neon көзбен қарайды
    reasons = []
    if mis > rmax:
        reasons.append(f"қаптама сәйкессіздігі (p={mis})")
    if ai > rmax:
        reasons.append(f"ЖИ күмәні (p={ai})")
    if promo > rmax:
        reasons.append(f"баннер/логотип күмәні (p={promo})")
    if m < THRESHOLDS["photo_green_min"]:
        reasons.append(f"сәйкестік толық емес (match={m})")
    return "yellow", "; ".join(reasons) or "қосымша көзбен тексеру"


def qc_photo(image_path, product_name, org_title="", seller_name="", call_fn=None):
    """Бір суретті gemini-decision-2 арқылы бағалайды -> {ok, zone, reason, probs}."""
    if call_fn is None and not is_enabled():
        return {"ok": False}
    try:
        b64, mime = _encode_image_for_qc(image_path)
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    desc = f"Organization: {org_title}\nExpected product: {product_name}"
    if seller_name and seller_name != product_name:
        desc += f"\nShop listing name: {seller_name}"
    blocks = [
        {"type": "text", "text": desc},
        {"type": "image", "data": b64, "mime_type": mime, "resolution": "medium"},
    ]
    answers = (call_fn or _call_decisions)(blocks, _PHOTO_QC_QUESTIONS)
    if not answers:
        return {"ok": False}

    probs = {
        "match": round(_noul(answers, "matches_product_name"), 3),
        "ai": round(_noul(answers, "is_ai_generated"), 3),
        "promo": round(_noul(answers, "is_promo_or_logo_only"), 3),
        "mismatch": round(_noul(answers, "packaging_mismatch"), 3),
        "haram": round(_noul(answers, "has_haram_label_visible"), 3),
    }
    zone, reason = _classify_photo_probs(probs)
    return {"ok": True, "zone": zone, "reason": reason, "probs": probs}


def _pick_spot_checks(green_files, rate=None):
    """Жасыл суреттердің детерминистік 5%-ын (кемі 1 сурет, егер >=15 болса) бақылауға таңдайды."""
    rate = THRESHOLDS["photo_spot_check_rate"] if rate is None else float(rate)
    if not green_files or rate <= 0:
        return set()
    picked = {f for f in green_files if (int(hashlib.sha256(f.encode()).hexdigest()[:8], 16) % 1000) < int(rate * 1000)}
    if not picked and len(green_files) >= 15:
        picked.add(sorted(green_files)[0])
    return picked


def qc_org_photos(work, keys, build_fn, max_workers=8, call_fn=None):
    """Бір не бірнеше мекеменің суреттерін параллель 3-түсті Светофордан өткізеді.

    - Нәтижелерді `<work>/qc_нәтиже.json`-да хэшпен кэштейді (қайта іске қосса, қайта төлемейді).
    - 🔴 red суреттерді `<work>/шешімдер.json`-ға автоматты `use: False` + `flag` етіп қосады
      (оператор қолмен жазған шешімдерді ЕШҚАШАН басып жазбайды!).
    - 🟡 yellow және 🔍 5% бақылау суреттерінің тізімін `review_files` ретінде сақтайды.
    """
    if call_fn is None and not is_enabled():
        print("[qc_decision] Өшірулі: INTAKE_GEMINI_API_KEY орнатылмаған (немесе INTAKE_DECISION_QC=0).")
        return {}

    qc_path = os.path.join(work, "qc_нәтиже.json")
    if os.path.exists(qc_path):
        with open(qc_path, encoding="utf-8") as f:
            qc_db = json.load(f)
    else:
        qc_db = {}

    dec_path = os.path.join(work, "шешімдер.json")
    if os.path.exists(dec_path):
        with open(dec_path, encoding="utf-8") as f:
            decisions = json.load(f)
    else:
        decisions = {}

    summary = {}
    for k in keys:
        d, folder = build_fn(work, k)
        org_qc = qc_db.setdefault(k, {"photos": {}, "text_warnings": [], "review_files": []})
        org_dec = decisions.setdefault(k, {})

        # 1) Мәтіндік QC (PR, ескіретін сөз, өз үкімі, шошқа/спирт)
        t_res = check_passport_text(d, call_fn=call_fn)
        if t_res.get("ok"):
            org_qc["text_warnings"] = t_res["warnings"]
            for w in t_res["warnings"]:
                print(f"   ҚАРА (мәтін, decision-2) [{k}]: {w}")

        # 2) Тек use=True суреттерді тексереміз (бұрыннан жасырылғандарын қайта қарамаймыз)
        todo = []
        for p in d.get("photos") or []:
            if not p.get("use"):
                continue
            fname = os.path.basename(p["file"])
            fpath = os.path.join(folder, fname)
            if not os.path.isfile(fpath):
                continue
            sha = _file_sha16(fpath)
            cached = org_qc["photos"].get(fname)
            if cached and cached.get("sha") == sha and cached.get("zone") in ("green", "yellow", "red"):
                continue
            todo.append((fname, fpath, sha, p.get("product") or "", p.get("seller_name") or ""))

        if todo:
            def _worker(item):
                fname, fpath, sha, prod, seller = item
                r = qc_photo(fpath, prod, org_title=d.get("title") or k, seller_name=seller, call_fn=call_fn)
                return fname, sha, r

            workers = max(1, min(int(max_workers), len(todo)))
            with ThreadPoolExecutor(max_workers=workers) as ex:
                for fname, sha, r in ex.map(_worker, todo):
                    if r.get("ok"):
                        org_qc["photos"][fname] = {
                            "sha": sha,
                            "zone": r["zone"],
                            "reason": r["reason"],
                            "probs": r["probs"],
                        }

        # 3) 3-түсті жіктеу + 5% бақылау іріктемесі + 🔴 авто-жасыру
        green, red, yellow = [], [], []
        for p in d.get("photos") or []:
            if not p.get("use"):
                continue
            fname = os.path.basename(p["file"])
            rec = org_qc["photos"].get(fname)
            if not rec:
                yellow.append(fname)  # API жауап бермесе -> fail-open: көзбен қарауға түседі!
                continue
            z = rec["zone"]
            if z == "green":
                green.append(fname)
            elif z == "red":
                red.append(fname)
                stem = fname.rsplit(".", 1)[0]
                if stem not in org_dec and fname not in org_dec:
                    org_dec[fname] = {"use": False, "flag": rec["reason"]}
            else:
                yellow.append(fname)

        spot = sorted(_pick_spot_checks(green))
        review_files = yellow + [f for f in spot if f not in yellow]
        org_qc["spot_check_files"] = spot
        org_qc["review_files"] = review_files
        org_qc["counts"] = {
            "green": len(green),
            "red": len(red),
            "yellow": len(yellow),
            "spot_check": len(spot),
            "to_review": len(review_files),
        }
        summary[k] = org_qc["counts"]
        print(
            f"{k}: 🟢 {len(green)} · 🔴 {len(red)} (авто-жасырылды) · "
            f"🟡 {len(yellow)} (күмәнді) · 🔍 {len(spot)} (5% бақылау) "
            f"→ параққа: {len(review_files)}"
        )

    with open(qc_path, "w", encoding="utf-8") as f:
        json.dump(qc_db, f, ensure_ascii=False, indent=1)
    with open(dec_path, "w", encoding="utf-8") as f:
        json.dump(decisions, f, ensure_ascii=False, indent=1)
    return summary
