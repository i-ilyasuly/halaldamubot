#!/usr/bin/env python3
"""ҚМДБ жаңару радары: halaldamu.kz реестріндегі жаңа мекемелер мен өзгерістерді автоматты тауып,
Firestore (`intake_radar/state`) пен Google Drive-тағы ортақ 14-құжатқа жазады.

Агентке тәуелсіз (Antigravity, Claude, Codex кез келгені 14-құжатты оқып, кезектегі мекемелерді
зерттеп-тексеріп-жариялай алады). Шығыны $0, негізгі Telegram ботқа (`main`) мүлде тимейді.

Пәрмендер:
  python3 radar.py seed <queue.csv> <qmdb_queue.csv>   # 1 503 кезекті бастапқы тірек ретінде Firestore-ға салу
  python3 radar.py scan [--doc-id ID] [--gdocs]        # тірі ҚМДБ API-мен салыстырып, күй мен 14-құжатты жаңарту
  python3 radar.py preview <queue.csv> <qmdb_queue.csv> # Firestore-сыз жергілікті тексеру (тек экранға)
"""
import csv
import datetime
import html
import json
import os
import re
import ssl
import subprocess
import sys
import urllib.request

QMDB_API_URL = os.environ.get("QMDB_COMPANIES_URL", "https://halaldamu.kz/wp-json/halal-bot/v1/companies")
STATE_PATH = "intake_radar/state"
MIN_LIVE_RECORDS = 1000  # API жартылай құласа, жалған «жоғалды» дабылын бермеу үшін
MAX_HISTORY = 60
_KZ_TZ = datetime.timezone(datetime.timedelta(hours=5))

_LEGAL_RE = re.compile(
    r"\b(?:жшс|тоо|ип|жк|шқ|кх|ао|ақ|жшқ|ооо|фх|пк|чп|тм|кфх|спк|рмк|ққ)\b",
    re.I,
)
_CYR_TO_LAT = {
    "а": "a", "ә": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "j", "к": "k", "қ": "q", "л": "l", "м": "m", "н": "n",
    "ң": "n", "о": "o", "ө": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ұ": "u",
    "ү": "u", "ф": "f", "х": "h", "һ": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "y", "і": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def now_almaty_str(dt=None):
    d = dt or now_utc()
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(_KZ_TZ).strftime("%Y-%m-%d %H:%M")


def today_kz(dt=None):
    d = dt or now_utc()
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(_KZ_TZ).date().isoformat()


def clean_text(raw):
    s = html.unescape(str(raw or "")).strip()
    return re.sub(r"\s+", " ", s)


def norm_name(raw):
    s = clean_text(raw).lower()
    s = _LEGAL_RE.sub(" ", s)
    s = re.sub(r"[^a-zа-яёәғқңөұүһі0-9]+", " ", s).strip()
    return re.sub(r"\s+", " ", s)


def suggest_key(title, region=""):
    base = clean_text(title).lower()
    out = []
    for ch in base:
        if ch in _CYR_TO_LAT:
            out.append(_CYR_TO_LAT[ch])
        elif ("a" <= ch <= "z") or ("0" <= ch <= "9"):
            out.append(ch)
        else:
            out.append("-")
    slug = re.sub(r"-+", "-", "".join(out)).strip("-")
    if not slug:
        slug = "org"
    if len(slug) > 48:
        slug = slug[:48].rstrip("-")
    if not re.match(r"^[a-z0-9]", slug):
        slug = "org-" + slug
    return slug[:60]


def _region_name(raw):
    if isinstance(raw, dict):
        return clean_text(raw.get("name") or raw.get("title") or "")
    return clean_text(raw)


def _company_url(item):
    slug = clean_text(item.get("slug") or "").strip("/")
    if not slug:
        return ""
    reg = item.get("region")
    rslug = str(reg.get("slug") or "") if isinstance(reg, dict) else ""
    is_kz = not rslug.endswith("-ru") and any(
        w in _region_name(reg).lower() for w in ("облысы", "қ.", "республикасы")
    )
    prefix = "https://halaldamu.kz/kz/company/" if is_kz else "https://halaldamu.kz/company/"
    return f"{prefix}{slug}/"


def fetch_live_companies(url=None, timeout=90, retries=2):
    import time
    target = url or QMDB_API_URL
    ctx = ssl.create_default_context()
    last_err = None
    for attempt in range(max(1, retries)):
        try:
            req = urllib.request.Request(target, headers={"User-Agent": "HalalDamuRadar/1.0"})
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            if isinstance(raw, list):
                return raw
            if isinstance(raw, dict):
                return list(raw.get("data") or raw.get("items") or [])
            return []
        except Exception as e:
            last_err = e
            if attempt + 1 < retries:
                time.sleep(3)
    raise last_err


def group_records(records):
    """ҚМДБ жазбаларын (RU+KZ жұптарын, филиалдарын) бренд бойынша топтайды."""
    groups = {}
    for item in records or []:
        if not isinstance(item, dict):
            continue
        raw_id = item.get("id")
        try:
            cid = int(raw_id)
        except (TypeError, ValueError):
            continue
        title = clean_text(item.get("title") or "")
        nt = norm_name(title)
        if not nt:
            nt = norm_name(item.get("legal_name") or item.get("slug") or str(cid))
        g = groups.setdefault(nt, {
            "norm": nt,
            "title": title or str(cid),
            "ids": set(),
            "legal_names": set(),
            "regions": set(),
            "statuses": set(),
            "urls": set(),
            "category": "",
        })
        if title and (not g["title"] or len(title) < len(g["title"])):
            g["title"] = title
        g["ids"].add(cid)
        legal = clean_text(item.get("legal_name") or "")
        if legal:
            g["legal_names"].add(legal)
        reg = _region_name(item.get("region"))
        if reg:
            g["regions"].add(reg)
        st = clean_text(item.get("certificate_status") or item.get("status") or "").lower()
        if st:
            g["statuses"].add(st)
        u = _company_url(item)
        if u:
            g["urls"].add(u)
        cat = clean_text(item.get("category_type") or "")
        if cat and (not g["category"] or g["category"] == "other"):
            g["category"] = cat

    out = {}
    for nt, g in groups.items():
        ids = sorted(g["ids"])
        regions = sorted(g["regions"])
        out[nt] = {
            "norm": nt,
            "title": g["title"],
            "ids": ids,
            "legal_names": sorted(g["legal_names"]),
            "regions": regions,
            "statuses": sorted(g["statuses"]),
            "is_active": "active" in g["statuses"],
            "urls": sorted(g["urls"]),
            "category": g["category"] or "other",
            "suggested_key": suggest_key(g["title"], regions[0] if regions else ""),
        }
    return out


def parse_queue_baseline(queue_csv_path, qmdb_csv_path=None):
    """«Мекемелер кезегі» (1 503 бренд) CSV-нен бастапқы тірек ID-лер мен бренд күйін оқиды."""
    ids = set()
    brands = {}
    with open(queue_csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            title = clean_text(r.get("Мекеме") or "")
            nt = norm_name(title)
            status = clean_text(r.get("Мәртебесі") or "").lower()
            is_active = "белсенді" in status or "active" in status
            row_ids = [int(m) for m in re.findall(r"\d+", r.get("ҚМДБ id") or "")]
            ids.update(row_ids)
            if nt:
                prev = brands.get(nt)
                brands[nt] = {
                    "title": title,
                    "key": prev["key"] if prev else "",
                    "was_active": is_active or bool(prev and prev.get("was_active")),
                    "group": clean_text(r.get("Топ") or ""),
                }
    if qmdb_csv_path and os.path.exists(qmdb_csv_path):
        with open(qmdb_csv_path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                blob = r.get("ҚМДБ жазбалары (API көшірмесі, 2026-12-27)") or ""
                for m in re.findall(r"\bid[=:\s\"']+?(\d{3,6})\b", blob, re.I):
                    ids.add(int(m))
    return sorted(ids), brands


def _extract_orgs_index(orgs_list, drafts_list):
    """Firestore `orgs` және `org_drafts` жазбаларынан барлық жарияланған/қаралудағы ID мен брендтерді жинайды."""
    published_ids = set()
    draft_ids = set()
    by_norm = {}

    def _ingest(items, is_published):
        for key, d in items or []:
            if not isinstance(d, dict):
                continue
            qids = [int(x) for x in (d.get("qmdb_ids") or []) if isinstance(x, (int, float)) or str(x).isdigit()]
            if is_published:
                published_ids.update(qids)
            else:
                draft_ids.update(qids)
            title = clean_text(d.get("title") or key)
            nt = norm_name(title)
            if not nt:
                continue
            halal_counts = d.get("halal_counts") or {}
            was_active = any(
                "Жарамды" in str(k) for k, v in halal_counts.items() if v
            )
            cur = by_norm.get(nt)
            by_norm[nt] = {
                "title": title,
                "key": key,
                "was_active": was_active or bool(cur and cur.get("was_active")),
                "published": is_published or bool(cur and cur.get("published")),
                "approved_at": str(d.get("approved_at") or (cur.get("approved_at") if cur else "")),
                "qmdb_ids": sorted(set(qids) | set((cur or {}).get("qmdb_ids") or [])),
            }

    _ingest(drafts_list, False)
    _ingest(orgs_list, True)
    return published_ids, draft_ids, by_norm


def compute_diff(live_records, prev_state=None, orgs_list=None, drafts_list=None, now=None, min_live=None):
    """Тірі ҚМДБ API-ін Firestore күйімен және паспорттармен салыстырып, 4 санаттағы өзгерістерді есептейді."""
    prev = dict(prev_state or {})
    threshold = MIN_LIVE_RECORDS if min_live is None else min_live
    if len(live_records or []) < threshold:
        return prev, {"ok": False, "error": "live_too_small", "live_count": len(live_records or [])}

    dt = now or now_utc()
    today = today_kz(dt)
    scan_at = now_almaty_str(dt)

    baseline_ids = {int(x) for x in (prev.get("baseline_ids") or [])}
    baseline_brands = dict(prev.get("baseline_brands") or {})
    published_ids, draft_ids, orgs_by_norm = _extract_orgs_index(orgs_list, drafts_list)

    known_ids = baseline_ids | published_ids | draft_ids
    known_brands = {}
    for nt, meta in baseline_brands.items():
        known_brands[nt] = dict(meta)
    for nt, meta in orgs_by_norm.items():
        cur = known_brands.get(nt) or {}
        known_brands[nt] = {
            "title": meta["title"] or cur.get("title", ""),
            "key": meta["key"] or cur.get("key", ""),
            "was_active": meta["was_active"] or bool(cur.get("was_active")),
            "published": meta["published"],
            "approved_at": meta["approved_at"],
            "group": cur.get("group", ""),
        }

    live_groups = group_records(live_records)
    live_by_id = {}
    current_active = {}
    for item in live_records:
        try:
            cid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        title = clean_text(item.get("title") or "")
        st = clean_text(item.get("certificate_status") or item.get("status") or "").lower()
        live_by_id[cid] = item
        if st == "active":
            current_active[str(cid)] = {
                "title": title,
                "region": _region_name(item.get("region")),
                "url": _company_url(item),
            }

    # 1. Бұрын «күтілуде» тұрғандардың жарияланғанын тексеру (авто-жабу)
    resolved = list(prev.get("resolved") or [])
    prev_pending_new = {x["norm"]: x for x in (prev.get("pending_new") or []) if isinstance(x, dict) and x.get("norm")}
    prev_pending_ids = {x["norm"]: x for x in (prev.get("pending_brand_ids") or []) if isinstance(x, dict) and x.get("norm")}
    prev_pending_react = {x["norm"]: x for x in (prev.get("pending_reactivated") or []) if isinstance(x, dict) and x.get("norm")}

    def _record_resolved(kind, item):
        resolved.insert(0, {
            "kind": kind,
            "title": item.get("title", ""),
            "ids": item.get("ids") or item.get("new_ids") or [],
            "resolved_at": today,
        })

    for nt, item in list(prev_pending_new.items()):
        item_ids = set(int(x) for x in (item.get("ids") or []))
        if (item_ids and item_ids.issubset(published_ids)) or (nt in orgs_by_norm and orgs_by_norm[nt].get("published")):
            _record_resolved("new_brand", item)
            prev_pending_new.pop(nt, None)

    for nt, item in list(prev_pending_ids.items()):
        new_ids = set(int(x) for x in (item.get("new_ids") or []))
        if new_ids and new_ids.issubset(published_ids):
            _record_resolved("brand_new_ids", item)
            prev_pending_ids.pop(nt, None)

    # 2. Тірі API-дегі барлық белгісіз ID-лерді 2 себетке бөлу: 🆕 Жаңа бренд / 🌿 Бар брендтің жаңа ID-і
    pending_new = {}
    pending_brand_ids = {}
    for nt, g in live_groups.items():
        unknown_ids = [cid for cid in g["ids"] if cid not in known_ids]
        if not unknown_ids:
            continue
        if nt in known_brands:
            ex = known_brands[nt]
            old_entry = prev_pending_ids.get(nt)
            pending_brand_ids[nt] = {
                "norm": nt,
                "title": g["title"],
                "existing_key": ex.get("key") or suggest_key(g["title"]),
                "new_ids": unknown_ids,
                "legal_names": g["legal_names"],
                "regions": g["regions"],
                "is_active": g["is_active"],
                "urls": g["urls"],
                "first_seen": (old_entry or {}).get("first_seen") or today,
            }
        else:
            old_entry = prev_pending_new.get(nt)
            pending_new[nt] = {
                "norm": nt,
                "title": g["title"],
                "suggested_key": g["suggested_key"],
                "ids": unknown_ids,
                "legal_names": g["legal_names"],
                "regions": g["regions"],
                "is_active": g["is_active"],
                "category": g["category"],
                "urls": g["urls"],
                "first_seen": (old_entry or {}).get("first_seen") or today,
            }

    # 3. 🔄 Қайта белсенді болған 5-топ (бұрын мерзімі өткен еді, енді active сертификаты бар)
    pending_reactivated = {}
    for nt, g in live_groups.items():
        if not g["is_active"]:
            continue
        kb = known_brands.get(nt)
        if not kb or kb.get("was_active"):
            continue
        old_entry = prev_pending_react.get(nt)
        first_seen = (old_entry or {}).get("first_seen") or today
        # Егер жаңарған соң қайта жарияланған болса — жабылады
        approved_at = str(kb.get("approved_at") or "")
        if approved_at and approved_at[:10] >= first_seen and kb.get("published"):
            _record_resolved("reactivated", {"title": g["title"], "ids": g["ids"]})
            continue
        pending_reactivated[nt] = {
            "norm": nt,
            "title": g["title"],
            "existing_key": kb.get("key") or g["suggested_key"],
            "ids": g["ids"],
            "regions": g["regions"],
            "urls": g["urls"],
            "first_seen": first_seen,
        }

    # 4. 🚨 Бұрын белсенді болып, API-ден жоғалған жазбалар
    prev_active = dict(prev.get("last_active") or {})
    disappeared = []
    if prev_active:
        by_dis_norm = {}
        for sid, meta in prev_active.items():
            cid = int(sid)
            if cid not in live_by_id:
                nt = norm_name(meta.get("title") or sid)
                entry = by_dis_norm.setdefault(nt, {
                    "norm": nt,
                    "title": meta.get("title") or sid,
                    "ids": [],
                    "regions": set(),
                    "urls": set(),
                    "seen_missing": today,
                })
                entry["ids"].append(cid)
                if meta.get("region"):
                    entry["regions"].add(meta["region"])
                if meta.get("url"):
                    entry["urls"].add(meta["url"])
        for entry in sorted(by_dis_norm.values(), key=lambda x: x["title"].lower()):
            disappeared.append({
                "norm": entry["norm"],
                "title": entry["title"],
                "ids": sorted(entry["ids"]),
                "regions": sorted(entry["regions"]),
                "urls": sorted(entry["urls"]),
                "seen_missing": entry["seen_missing"],
            })

    # Алдыңғы disappeared ішінен әлі де API-ге оралмағандарын сақтаймыз (соңғы 30 күн)
    prev_dis = {x["norm"]: x for x in (prev.get("disappeared") or []) if isinstance(x, dict) and x.get("norm")}
    merged_dis = {x["norm"]: x for x in disappeared}
    for nt, item in prev_dis.items():
        if nt in merged_dis:
            merged_dis[nt]["seen_missing"] = item.get("seen_missing") or today
            continue
        still_missing = [cid for cid in (item.get("ids") or []) if int(cid) not in live_by_id]
        if still_missing:
            merged_dis[nt] = dict(item, ids=still_missing)

    new_list = sorted(pending_new.values(), key=lambda x: (not x["is_active"], x["first_seen"], x["title"].lower()))
    ids_list = sorted(pending_brand_ids.values(), key=lambda x: (not x["is_active"], x["first_seen"], x["title"].lower()))
    react_list = sorted(pending_reactivated.values(), key=lambda x: (x["first_seen"], x["title"].lower()))
    dis_list = sorted(merged_dis.values(), key=lambda x: (x.get("seen_missing", ""), x["title"].lower()))

    next_state = {
        "schema": 1,
        "doc_id": str(prev.get("doc_id") or "").strip(),
        "last_scan_at": scan_at,
        "last_scan_utc": dt.isoformat().replace("+00:00", "Z"),
        "live_total": len(live_records),
        "live_active": len(current_active),
        "live_brands": len(live_groups),
        "known_ids_count": len(known_ids),
        "published_orgs_count": len(orgs_list or []),
        "baseline_ids": sorted(baseline_ids),
        "baseline_brands": baseline_brands,
        "last_active": current_active,
        "pending_new": new_list,
        "pending_brand_ids": ids_list,
        "pending_reactivated": react_list,
        "disappeared": dis_list[:50],
        "resolved": resolved[:MAX_HISTORY],
    }

    report = {
        "ok": True,
        "scan_at": scan_at,
        "live_total": len(live_records),
        "live_active": len(current_active),
        "live_brands": len(live_groups),
        "pending_new": len(new_list),
        "pending_brand_ids": len(ids_list),
        "pending_reactivated": len(react_list),
        "disappeared": len(dis_list),
        "new_titles": [x["title"] for x in new_list],
    }
    return next_state, report


def render_doc_text(state):
    """Кез келген ЖИ агенті (Antigravity / Claude / Codex) мен адам оңай оқитын таза құжат мәтіні."""
    scan_at = state.get("last_scan_at") or now_almaty_str()
    p_new = state.get("pending_new") or []
    p_ids = state.get("pending_brand_ids") or []
    p_react = state.get("pending_reactivated") or []
    p_dis = state.get("disappeared") or []
    resolved = state.get("resolved") or []

    lines = [
        "14. ҚМДБ жаңару радары (жаңа мекемелер кезегі)",
        "",
        f"Соңғы тексеріс (Алматы): {scan_at}",
        f"Тірі ҚМДБ API: {state.get('live_total', 0)} жазба ({state.get('live_active', 0)} белсенді, {state.get('live_brands', 0)} бірегей бренд) | Күтілуде: {len(p_new)} жаңа бренд, {len(p_ids)} жаңа ID/филиал, {len(p_react)} қайта белсенді, {len(p_dis)} жоғалған",
        "",
        "КЕЗ КЕЛГЕН АГЕНТКЕ НҰСҚАУ (Antigravity / Claude / Codex)",
        "Патша «14-құжаттағы жаңа мекемелерді зерттеп, тексеріп, жарияла» десе:",
        "1. Төмендегі 1, 2, 3-бөлімдердегі «күтілуде» тұрған мекемелерді ал.",
        "2. 13-құжат пен Duet нұсқаулығы бойынша терең зертте (барлық тауар, құрам, штрих-код, барынша көп сурет).",
        "3. Жаңа бөлек тексеріс қадамымен (bash intake/setup.sh tekseru → send → approve → audit) жарияла.",
        "4. Жарияланған соң bash intake/setup.sh radar жүргіз (немесе келесі автоматты сканерлеу оларды өзі «Жарияланды» архивіне көшіреді).",
        "Ереже: main тармағы мен тірі Telegram ботқа тиіспе (жұмыс тек claude/gracious-lovelace-bvwbi6 тармағында).",
        "",
        f"1. ЖАҢА БРЕНДТЕР — КҮТІЛУДЕ ({len(p_new)})",
    ]

    if not p_new:
        lines.append("Қазір жаңа зерттелмеген бренд жоқ — база 100% өзекті.")
    else:
        for idx, item in enumerate(p_new, 1):
            st_lbl = "Белсенді" if item.get("is_active") else "Мерзімі өткен"
            ids_str = ", ".join(str(x) for x in (item.get("ids") or []))
            legals = "; ".join(item.get("legal_names") or []) or "—"
            regs = ", ".join(item.get("regions") or []) or "—"
            lines.append(f"{idx}. {item['title']} | {st_lbl} | Ұсынылатын кілт: {item.get('suggested_key', '')}")
            lines.append(f"   ҚМДБ ID: {ids_str} | Заңды тұлға: {legals} | Өңір: {regs} | Байқалған: {item.get('first_seen', '')}")
            for u in (item.get("urls") or [])[:4]:
                lines.append(f"   Беті: {u}")

    lines.extend(["", f"2. БАР БРЕНДТЕРДІҢ ЖАҢА ID / ФИЛИАЛЫ ({len(p_ids)})"])
    if not p_ids:
        lines.append("Жаңа қосылған қосымша ID/филиал жоқ.")
    else:
        for idx, item in enumerate(p_ids, 1):
            st_lbl = "Белсенді" if item.get("is_active") else "Мерзімі өткен"
            ids_str = ", ".join(str(x) for x in (item.get("new_ids") or []))
            regs = ", ".join(item.get("regions") or []) or "—"
            lines.append(f"{idx}. {item['title']} (бар паспорт: {item.get('existing_key', '')}) | {st_lbl}")
            lines.append(f"   Жаңа ҚМДБ ID: {ids_str} | Өңір: {regs} | Байқалған: {item.get('first_seen', '')}")
            for u in (item.get("urls") or [])[:3]:
                lines.append(f"   Беті: {u}")

    lines.extend(["", f"3. ҚАЙТА БЕЛСЕНДІ БОЛҒАН ЕСКІ ПАСПОРТТАР — 5-ТОПТАН ТОЛЫҚ ЗЕРТТЕУГЕ ({len(p_react)})"])
    if not p_react:
        lines.append("Қайта жаңарған 5-топ мекемесі жоқ.")
    else:
        for idx, item in enumerate(p_react, 1):
            ids_str = ", ".join(str(x) for x in (item.get("ids") or []))
            regs = ", ".join(item.get("regions") or []) or "—"
            lines.append(f"{idx}. {item['title']} (кілт: {item.get('existing_key', '')}) | ҚМДБ ID: {ids_str} | Өңір: {regs} | Байқалған: {item.get('first_seen', '')}")

    lines.extend(["", f"4. НАЗАР АУДАРУ — API-ДЕН ЖОҒАЛҒАН БЕЛСЕНДІЛЕР ({len(p_dis)})"])
    if not p_dis:
        lines.append("Күтпеген жоғалулар байқалмады.")
    else:
        for idx, item in enumerate(p_dis, 1):
            ids_str = ", ".join(str(x) for x in (item.get("ids") or []))
            regs = ", ".join(item.get("regions") or []) or "—"
            lines.append(f"{idx}. {item['title']} | ID: {ids_str} | Өңір: {regs} | Жоғалған күні: {item.get('seen_missing', '')}")

    lines.extend(["", f"5. СОҢҒЫ ЖАРИЯЛАНҒАНДАР — АРХИВ ({len(resolved)})"])
    if not resolved:
        lines.append("Әзірге радар арқылы жабылған мекеме жоқ.")
    else:
        for item in resolved[:25]:
            ids_str = ", ".join(str(x) for x in (item.get("ids") or []))
            lines.append(f"- [{item.get('resolved_at', '')}] {item.get('title', '')} ({item.get('kind', '')}, ID: {ids_str})")

    return "\n".join(lines).rstrip() + "\n"


def _utf16_len(s):
    return len(s.encode("utf-16-le")) // 2


def _docs_access_token():
    import google.auth
    from google.auth.transport.requests import Request
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/documents"])
    creds.refresh(Request())
    return creds.token


def sync_google_doc(doc_id, text, token_fn=None):
    """Google Docs REST API арқылы 14-құжатты толық жаңартады (қосымша кітапханасыз, таза urllib)."""
    if not doc_id:
        return {"synced": False, "reason": "no_doc_id"}
    token = (token_fn or _docs_access_token)()
    base = f"https://docs.googleapis.com/v1/documents/{doc_id}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}

    req_get = urllib.request.Request(base + "?fields=body.content.endIndex", headers=headers)
    with urllib.request.urlopen(req_get, timeout=20) as resp:
        meta = json.loads(resp.read().decode("utf-8"))
    content = (meta.get("body") or {}).get("content") or []
    end_idx = max((c.get("endIndex", 1) for c in content), default=1)

    requests = []
    if end_idx > 2:
        requests.append({"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end_idx - 1}}})
    requests.append({"insertText": {"location": {"index": 1}, "text": text}})

    # Тақырып пен бөлім атауларына Google Docs стилін беру (UTF-16 индекстерімен)
    pos = 1
    heading_prefixes = (
        "КЕЗ КЕЛГЕН АГЕНТКЕ НҰСҚАУ",
        "1. ЖАҢА БРЕНДТЕР",
        "2. БАР БРЕНДТЕРДІҢ",
        "3. ҚАЙТА БЕЛСЕНДІ",
        "4. НАЗАР АУДАРУ",
        "5. СОҢҒЫ ЖАРИЯЛАНҒАНДАР",
    )
    for idx, line in enumerate(text.split("\n")):
        end = pos + _utf16_len(line) + 1
        if idx == 0 and line:
            requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": pos, "endIndex": end},
                    "paragraphStyle": {"namedStyleType": "TITLE"},
                    "fields": "namedStyleType",
                }
            })
        elif any(line.startswith(p) for p in heading_prefixes):
            requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": pos, "endIndex": end},
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "fields": "namedStyleType",
                }
            })
        pos = end

    body = json.dumps({"requests": requests}, ensure_ascii=False).encode("utf-8")
    req_upd = urllib.request.Request(base + ":batchUpdate", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req_upd, timeout=25) as resp:
        resp.read()
    return {"synced": True, "doc_id": doc_id, "chars": len(text)}


def sync_via_gdocs_cli(doc_id, text):
    """Жергілікті ортада (gdocs CLI бар кезде) 14-құжатты тікелей жаңарту."""
    import tempfile
    if not doc_id:
        return {"synced": False, "reason": "no_doc_id"}
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tf:
            tf.write(text)
            tmp_path = tf.name
        r = subprocess.run(
            ["gdocs", "mutate", "write", doc_id, "--file", tmp_path, "--clear"],
            text=True,
            capture_output=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "gdocs mutate write failed").strip()[:300])
        return {"synced": True, "doc_id": doc_id, "via": "gdocs_cli", "chars": len(text)}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


_BLOB_FIELDS = ("baseline_ids", "baseline_brands", "last_active")


def _pack_state(state):
    """Firestore-дың бір құжатқа 40 000 индекс шегіне соғылмауы үшін ірі анықтамалықтарды JSON-жол ретінде буады."""
    out = dict(state or {})
    for field in _BLOB_FIELDS:
        val = out.pop(field, None)
        if val is not None:
            out[f"{field}_json"] = json.dumps(val, ensure_ascii=False, separators=(",", ":"))
    return out


def _unpack_state(raw):
    """Firestore-дан оқылған күйді compute_diff қолданатын кәдімгі Python құрылымына қайтарады."""
    out = dict(raw or {})
    for field in _BLOB_FIELDS:
        jkey = f"{field}_json"
        if jkey in out:
            blob = out.pop(jkey)
            if isinstance(blob, str) and blob:
                try:
                    out[field] = json.loads(blob)
                except ValueError:
                    out[field] = [] if field == "baseline_ids" else {}
    return out


def seed_state(st, baseline_ids, baseline_brands, doc_id=""):
    """Бастапқы тірек ID-лер мен брендтерді (және қаласа doc_id) Firestore `intake_radar/state` ішіне біріктіріп жазады."""
    prev = _unpack_state(st.get(STATE_PATH) or {})
    clean_ids = {int(x) for x in (baseline_ids or []) if str(x).isdigit() or isinstance(x, int)}
    prev["baseline_ids"] = sorted({int(x) for x in (prev.get("baseline_ids") or [])} | clean_ids)
    merged_brands = dict(prev.get("baseline_brands") or {})
    for nt, meta in (baseline_brands or {}).items():
        if isinstance(nt, str) and nt and isinstance(meta, dict):
            merged_brands[nt] = dict(meta)
    prev["baseline_brands"] = merged_brands
    if doc_id and str(doc_id).strip():
        prev["doc_id"] = str(doc_id).strip()
    st.set(STATE_PATH, _pack_state(prev))
    return {
        "ok": True,
        "seeded_ids": len(prev["baseline_ids"]),
        "seeded_brands": len(merged_brands),
        "doc_id": prev.get("doc_id", ""),
    }


def run_radar(st, doc_id=None, fetch_fn=None, sync_doc_fn=None, now=None):
    """Толық цикл: тірі ҚМДБ API → Firestore diff → state сақтау → Google Doc жаңарту."""
    prev_state = _unpack_state(st.get(STATE_PATH) or {})
    orgs_list = st.list("orgs")
    drafts_list = st.list("org_drafts")
    live = (fetch_fn or fetch_live_companies)()
    next_state, report = compute_diff(live, prev_state=prev_state, orgs_list=orgs_list, drafts_list=drafts_list, now=now)
    if not report.get("ok"):
        return 502, report

    target_doc = (
        (str(doc_id).strip() if doc_id is not None else "")
        or os.environ.get("RADAR_DOC_ID", "").strip()
        or str(prev_state.get("doc_id") or "").strip()
    )
    if target_doc:
        next_state["doc_id"] = target_doc

    st.set(STATE_PATH, _pack_state(next_state))
    doc_status = {"synced": False, "reason": "no_doc_id"}
    if target_doc:
        text = render_doc_text(next_state)
        try:
            doc_status = (sync_doc_fn or sync_google_doc)(target_doc, text)
        except Exception as e:
            doc_status = {"synced": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    report["doc"] = doc_status
    return 200, report


def _firestore_store():
    from main import Store
    return Store()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else "scan"

    if cmd == "seed":
        doc_id = ""
        pos = []
        i = 1
        while i < len(args):
            if args[i] == "--doc-id" and i + 1 < len(args):
                doc_id = args[i + 1].strip()
                i += 2
            else:
                pos.append(args[i])
                i += 1
        if not pos:
            print("Қолдану: python3 radar.py seed <queue.csv> [qmdb_queue.csv] [--doc-id ID]")
            return 2
        ids, brands = parse_queue_baseline(pos[0], pos[1] if len(pos) > 1 else None)
        st = _firestore_store()
        res = seed_state(st, ids, brands, doc_id=doc_id)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if cmd == "preview":
        write_doc = ""
        pos = []
        i = 1
        while i < len(args):
            if args[i] == "--write-gdocs" and i + 1 < len(args):
                write_doc = args[i + 1].strip()
                i += 2
            else:
                pos.append(args[i])
                i += 1
        if not pos:
            print("Қолдану: python3 radar.py preview <queue.csv> [qmdb_queue.csv] [--write-gdocs DOC_ID]")
            return 2
        ids, brands = parse_queue_baseline(pos[0], pos[1] if len(pos) > 1 else None)
        live = fetch_live_companies()
        state, report = compute_diff(live, prev_state={"baseline_ids": ids, "baseline_brands": brands})
        text = render_doc_text(state)
        if write_doc:
            report["doc"] = sync_via_gdocs_cli(write_doc, text)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("\n" + text)
        return 0

    if cmd == "scan":
        doc_id = None
        use_gdocs = False
        i = 1
        while i < len(args):
            if args[i] == "--doc-id" and i + 1 < len(args):
                doc_id = args[i + 1].strip()
                i += 2
            elif args[i] == "--gdocs":
                use_gdocs = True
                i += 1
            else:
                i += 1
        st = _firestore_store()
        sync_fn = sync_via_gdocs_cli if use_gdocs else sync_google_doc
        code, report = run_radar(st, doc_id=doc_id, sync_doc_fn=sync_fn)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
