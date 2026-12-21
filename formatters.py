import re
import html
import calendar
from datetime import datetime
from translations import t
from quotes import get_quote

def strip_html(text):
    if not text:
        return ""
    text = re.sub(r'<br\s*/?>', ' ', text)
    text = re.sub(r'<p[^>]*>', '', text)
    text = re.sub(r'</p>', ' ', text)
    text = re.sub(r'<[^>]+>', '', text)
    return text.strip()


# ── Кликтік күн ─────────────────────────────────────────────────────────────

def _date_to_unix(date_str: str):
    """'DD.MM.YYYY' → Unix timestamp (UTC 00:00)"""
    try:
        dt = datetime.strptime(date_str.strip(), "%d.%m.%Y")
        return int(calendar.timegm(dt.timetuple()))
    except Exception:
        return None

def _tg_validity(d_start: str, d_end: str, lang: str) -> str:
    """
    ⚠️ ENTITY_DATE_TOO_LONG қатесін болдырмау үшін:
    <tg-time> тегі ішіне тек ҚЫСҚА мәтін — тек күн ғана!
    «Жарамдылығы:» белгісі тег СЫРТЫНДА тұруы керек.

    Формат: 📅 Жарамдылығы: 04.12.2025 – [03.12.2026]
    Мұндағы [03.12.2026] — кликтік, тек аяқталу күні
    """
    unix_end = _date_to_unix(d_end)

    if lang == 'kz':
        prefix = f"📅 Жарамдылығы: {d_start} – "
    else:
        prefix = f"📅 Срок действия: {d_start} – "

    if unix_end:
        return f'{prefix}<tg-time unix="{unix_end}" format="D">{d_end}</tg-time>'
    return f"{prefix}{d_end}"


# ── Аудармашы ────────────────────────────────────────────────────────────────

def _localize_status(status, lang):
    if lang != 'ru':
        return status
    return (status
        .replace("✅ Рұқсат етілген", "✅ Разрешено (халяль)")
        .replace("🚫 Харам",          "🚫 Харам")
        .replace("⚠️ Күдікті",        "⚠️ Сомнительно")
        .replace("✅ Белсенді",        "✅ Активен")
        .replace("❌ Мерзімі аяқталған", "❌ Срок истёк")
        .replace("🚫 Қайтарып алынған", "🚫 Отозван"))


# ── Элемент сөздігін форматтау ───────────────────────────────────────────────

def format_item_dict(data, type_name):
    if type_name == "Мекеме":
        from data_enrichment import extract_certificate_dates, compute_live_status, _clean_title_value
        if data.get("certificate_expires_iso") is not None and data.get("status") in ("active", "expired", "revoked"):
            expires_iso = str(data.get("certificate_expires_iso") or "")
            d_start = str(data.get("certificate_date_start") or "")
            d_end = str(data.get("certificate_date_end") or "")
            raw_like = {"certificate_status": data.get("status"), "is_stopped": data.get("status") == "revoked"}
            cert_status, _is_live = compute_live_status(raw_like, expires_iso)
        else:
            _issued_iso, expires_iso, d_start, d_end, _cert_num = extract_certificate_dates(data)
            cert_status, _is_live = compute_live_status(data, expires_iso)

        if cert_status == "active": st = "✅ Белсенді"
        elif cert_status == "expired": st = "❌ Мерзімі аяқталған"
        elif cert_status == "revoked": st = "🚫 Қайтарып алынған"
        else: st = f"⚠️ {cert_status}"

        image_url = str(data.get("image_url") or "").strip()
        if not image_url:
            for img_key in ("featured_image", "logo_image"):
                fi = data.get(img_key)
                if isinstance(fi, dict):
                    image_url = fi.get("medium", "") or fi.get("full", "") or fi.get("thumbnail", "") or ""
                    if image_url:
                        break

        region_name = str(data.get("region_name") or "").strip()
        if not region_name:
            reg = data.get("region")
            if isinstance(reg, dict):
                region_name = str(reg.get("name") or "").strip()

        legal_name = data.get("legal_name", "")
        clean_title = _clean_title_value(data.get("title"), legal_name)
        cats = data.get("category_names") if data.get("category_names") is not None else (data.get("categories") or [])

        out = {
            "id": str(data.get("id") or ""),
            "type": "Мекеме",
            "title": clean_title,
            "desc": legal_name,
            "categories": cats,
            "category_type": str(data.get("category_type") or "other").strip().lower(),
            "region": region_name,
            "phone": str(data.get("phone") or "").strip(),
            "address": data.get("address") or data.get("legal_address") or "Мекенжай көрсетілмеген",
            "map_link": data.get("map_link", ""),
            "date_start": d_start,
            "date_end": d_end,
            "status": st,
            "image_url": image_url,
        }
        if data.get("cities"):
            out["cities"] = list(data["cities"])
        if data.get("branches_by_city"):
            out["branches_by_city"] = dict(data["branches_by_city"])
        if data.get("branches"):
            out["branches"] = list(data["branches"])
        if data.get("lat") is not None and data.get("lon") is not None:
            out["lat"] = data["lat"]
            out["lon"] = data["lon"]
        return out
    else:
        status_code = str(data.get("status_code") or "").strip().lower()
        if status_code == "halal":
            st = "✅ Рұқсат етілген"
        elif status_code == "haram":
            st = "🚫 Харам"
        elif status_code in ("suspicious", "doubtful"):
            st = "⚠️ Күдікті"
        else:
            raw_status = data.get("status")
            status_name = ""
            if isinstance(raw_status, dict):
                status_name = raw_status.get("name", "")
            elif isinstance(raw_status, str):
                status_name = raw_status

            if status_name == "Халяль":
                st = "✅ Рұқсат етілген"
            elif status_name == "Харам":
                st = "🚫 Харам"
            else:
                st = "⚠️ Күдікті"

        item_title = str(data.get("code") or data.get("title") or "").strip() or str(data.get("slug", "")).upper()
        info_txt = data.get("desc_clean") if data.get("desc_clean") is not None else strip_html(data.get("desc", ""))
        return {
            "id": str(data.get("id") or ""),
            "type": "Қоспа",
            "title": item_title,
            "desc": data.get("name", ""),
            "info": str(info_txt or "").strip(),
            "status": st,
        }


def format_branch_item(parent_item: dict, branch_idx: int):
    """
    Көп-филиалды мекемеден дәл 1 жеке филиалдың таза карточкасын жасайды
    (id='parent_id#b{idx}', тек сол филиалдың мекенжайы мен 2GIS сілтемесі).
    """
    if not isinstance(parent_item, dict):
        return None
    branches = parent_item.get("branches") or []
    if not branches or branch_idx < 1 or branch_idx > len(branches):
        return None
    b = branches[branch_idx - 1]
    if not isinstance(b, dict):
        return None
    out = dict(parent_item)
    out["id"] = f"{parent_item.get('id', '')}#b{branch_idx}"
    b_city = str(b.get("city") or "").strip()
    b_addr = str(b.get("address") or "").strip()
    if b_city:
        out["region"] = b_city
        out["cities"] = [b_city]
    if b_addr:
        out["address"] = f"{b_city}, {b_addr}" if (b_city and b_city.lower() not in b_addr.lower()) else b_addr
    if b.get("map_link"):
        out["map_link"] = b["map_link"]
    if b.get("lat") is not None and b.get("lon") is not None:
        out["lat"] = b["lat"]
        out["lon"] = b["lon"]
    out["is_branch"] = True
    out.pop("branches", None)
    out.pop("branches_by_city", None)
    return out


# ── Дәйексөз санатын анықтау ─────────────────────────────────────────────────

def _get_quote_category(item: dict, confidence: str = 'exact') -> str:
    if confidence == 'fuzzy':
        return 'suspicious'
    status = item.get('status', '')
    if item['type'] == 'Мекеме':
        if "Белсенді" in status:    return 'halal'
        elif "аяқталған" in status: return 'expired'
        elif "Мерзімі" in status:   return 'expired'
        elif "Қайтарып" in status:  return 'haram'
        elif "Жойылған" in status:  return 'haram'
        else:                       return 'suspicious'
    else:
        if "Рұқсат" in status:      return 'halal'
        elif "Харам" in status:     return 'haram'
        else:                       return 'suspicious'


# ── Атау мен мекенжайды тазалау ─────────────────────────────────────────────

def clean_display_title(raw_title) -> str:
    """
    HTML entity (&#171;Hani Bakery&#187;) және артық/теңгерілмеген тырнақшаларды
    тазалап, ресми әрі ұқыпты атау қайтарады.
    """
    text = html.unescape(str(raw_title or "")).strip()
    if not text:
        return ""
    text = re.sub(r'[«»"„“”]+', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _split_address_branches(address: str):
    """
    Ұзын немесе `*` арқылы бөлінген көп филиалды мекенжайды:
      - primary_addr: кестеде/тізімде көрсетілетін қысқа негізгі мекенжай
      - extra_branches: `<details>` блогына салынатын филиалдар тізімі (бос болуы мүмкін)
    """
    addr = html.unescape(str(address or "")).strip()
    if not addr or addr in ("Мекенжай көрсетілмеген", "Адрес не указан"):
        return "", []

    if "*" in addr:
        raw_parts = [re.sub(r'\s+', ' ', p).strip(" .;,:") for p in addr.split("*")]
        # "Қарағанды қаласы" сияқты бос аралық тақырыптарды филиал ретінде санамаймыз
        parts = [p for p in raw_parts if p and not re.fullmatch(r'[А-ЯЁӘІҢҒҮҰҚӨҺа-яёәіңғүұқөһ\s]+қаласы', p, re.I)]
        if len(parts) > 1:
            return parts[0], parts[1:]
        if parts:
            return parts[0], []

    if len(addr) > 100:
        return "", [addr]

    return addr, []


def format_short_address(address: str, lang: str = 'kz') -> str:
    """Іздеу тізімдерінде `*` жұлдызшасыз қысқа, оқылымды мекенжай қайтарады."""
    primary, extra = _split_address_branches(address)
    if primary and extra:
        more = f" (+{len(extra)} филиал)" if lang == "kz" else f" (+{len(extra)} фил.)"
        return f"{primary}{more}"
    if primary:
        return primary
    if extra:
        txt = extra[0]
        return (txt[:87] + "…") if len(txt) > 90 else txt
    return ""


def status_button_style(status_text: str, confidence: str = 'exact') -> str:
    """Мекеме/қоспа статусына қарай сандық батырманың түсін анықтайды."""
    if confidence == 'fuzzy':
        return "primary"
    low = str(status_text or "").lower()
    if "белсенді" in low or "active" in low or "рұқсат" in low or "разрешено" in low:
        return "success"
    if ("мерзімі" in low or "expired" in low or "аяқталған" in low
            or "қайтарып" in low or "revoked" in low or "жойылған" in low
            or "харам" in low or "🚫" in low):
        return "danger"
    return "primary"


def _plain_status(status: str, lang: str) -> str:
    """Кесте ішіндегі мәртебе мәтіні (эмодзиді 1 рет қана, таза көрсету)."""
    localized = _localize_status(status, lang)
    return html.escape(localized, quote=False)


# ── Негізгі форматтаушы ──────────────────────────────────────────────────────

def format_detail_message(item, confidence='exact', query_text='', lang='kz'):
    """
    Хабарлама форматы (fallback және фото-caption үшін):
      1. Статус мәтіні  — қалың мәтін (жай жол)
      2. Cert ақпараты  — <blockquote> ашық
      3. Аят / мақал   — <blockquote expandable>
    """
    clean_title = html.escape(clean_display_title(item['title']), quote=False)
    safe_query = html.escape(str(query_text), quote=False)
    safe_desc = html.escape(html.unescape(str(item.get('desc', ''))), quote=False)
    safe_status = _plain_status(item['status'], lang)

    fuzzy_warning = ""
    if confidence == 'fuzzy':
        fuzzy_warning = t('fuzzy_warning', lang, query=safe_query, title=clean_title)

    quote_category = _get_quote_category(item, confidence)

    # ════════════════════════════════════════════════════════════════════════
    # МЕКЕМЕ
    # ════════════════════════════════════════════════════════════════════════
    if item['type'] == 'Мекеме':

        # 1. Статус мәтіні ───────────────────────────────────────────────────
        if "Белсенді" in item['status']:
            msg = fuzzy_warning + t('result_active', lang, title=clean_title)
        elif "аяқталған" in item['status'] or "Мерзімі" in item['status']:
            msg = fuzzy_warning + t('result_expired', lang, title=clean_title)
        elif "Қайтарып" in item['status'] or "Жойылған" in item['status']:
            msg = fuzzy_warning + t('result_revoked', lang, title=clean_title)
        else:
            msg = fuzzy_warning + t('result_unknown', lang, title=clean_title)

        # 2. Cert ақпараты — ашық <blockquote> ──────────────────────────────
        cert_lines = []

        if item['desc'] and item['desc'] != "Белгісіз":
            cert_lines.append(t('result_manufacturer', lang, desc=safe_desc).strip())

        cert_lines.append(
            t('result_status', lang, status=safe_status).strip()
        )

        d_end = item.get('date_end')
        if d_end:
            unix_end = _date_to_unix(d_end)
            end_html = f'<tg-time unix="{unix_end}" format="D">{d_end}</tg-time>' if unix_end else d_end
            if lang == 'kz':
                cert_lines.append(f"<b>Жарамдылығы:</b> {end_html} дейін")
            else:
                cert_lines.append(f"<b>Действителен:</b> до {end_html}")

        cert_block = "\n".join(cert_lines)
        msg += f"\n<blockquote>{cert_block}</blockquote>"

        # 3. Дәйексөз — <blockquote expandable> ───────────
        quote = get_quote(quote_category, lang)
        if quote:
            msg += f"\n{quote}"

        # Батырмалар (байсалды, түссіз ресми стиль; лайк/дизлайк — тек таңбаша)
        keys = []
        if item.get('map_link') and "Белсенді" in item['status']:
            keys.append([{"text": t('btn_map', lang), "url": item['map_link']}])
        elif "Белсенді" not in item['status']:
            try:
                from search_logic import detect_category_key_for_item
                alt_cat = detect_category_key_for_item(item)
                if alt_cat:
                    alt_lbl = "🔄 Активные халяль-альтернативы" if lang == "ru" else "🔄 Белсенді халал баламалар"
                    keys.append([{"text": alt_lbl, "callback_data": f"alt:{alt_cat}"}])
            except Exception:
                pass
        t_code = "c"
        keys.append([
            {"text": t('btn_good', lang), "callback_data": f"fb:good:itm:{t_code}:{item['id']}"},
            {"text": t('btn_bad', lang), "callback_data": f"fb:bad:itm:{t_code}:{item['id']}"}
        ])
        return msg, {"inline_keyboard": keys}

    # ════════════════════════════════════════════════════════════════════════
    # ҚОСПА
    # ════════════════════════════════════════════════════════════════════════
    else:

        # 1. Статус мәтіні ───────────────────────────────────────────────────
        if "Рұқсат" in item['status']:
            msg = fuzzy_warning + t('result_ingredient_halal', lang, title=clean_title)
        elif "Харам" in item['status']:
            msg = fuzzy_warning + t('result_ingredient_haram', lang, title=clean_title)
        else:
            msg = fuzzy_warning + t('result_ingredient_suspicious', lang, title=clean_title)

        # 2. Қоспа ақпараты — ашық <blockquote> ─────────────────────────────
        ingr_lines = []
        ingr_lines.append(t('result_scientific_name', lang, desc=safe_desc).strip())
        ingr_lines.append(
            t('result_status', lang, status=safe_status).strip()
        )
        if item.get('info'):
            safe_info = html.escape(strip_html(item['info']), quote=False)
            ingr_lines.append(t('result_info', lang, info=safe_info).strip())

        ingr_block = "\n".join(ingr_lines)
        msg += f"\n<blockquote>{ingr_block}</blockquote>"

        # 3. Дәйексөз — <blockquote expandable> ───────────
        quote = get_quote(quote_category, lang)
        if quote:
            msg += f"\n{quote}"

        # Батырмалар (тек таңбаша) ───────────────────────────────────────────
        keys = []
        t_code = "i"
        keys.append([
            {"text": t('btn_good', lang), "callback_data": f"fb:good:itm:{t_code}:{item['id']}"},
            {"text": t('btn_bad', lang), "callback_data": f"fb:bad:itm:{t_code}:{item['id']}"}
        ])
        return msg, {"inline_keyboard": keys}


def format_detail_rich_html(item, confidence='exact', query_text='', lang='kz'):
    """
    Bot API 10.1–10.3 ресми, байсалды Rich HTML карточкасы:
      - <h2> басты атау (ірі шрифт)
      - <p> қысқа ресми анықтама
      - <hr/> ресми бөлгіш сызық
      - <table> эмодзисіз таза кесте
      - <details> + <ul> көп филиалды мекенжай мен толық сипаттама үшін
      - <blockquote expandable> Құран аяты / мақал
      - Су белгісіз (watermark жоқ) және картасыз (карта батырмамен ашылады)
    """
    clean_title = html.escape(clean_display_title(item['title']), quote=False)
    safe_query = html.escape(str(query_text), quote=False)
    safe_desc = html.escape(html.unescape(str(item.get('desc', ''))), quote=False)
    safe_status = _plain_status(item['status'], lang)
    quote_category = _get_quote_category(item, confidence)

    parts = []
    if confidence == 'fuzzy':
        parts.append(f"<footer>{t('fuzzy_warning', lang, query=safe_query, title=clean_title).strip()}</footer>")

    if item['type'] == 'Мекеме':
        if "Белсенді" in item['status']:
            lead = (
                "Официально зарегистрировано в базе ДУМК «Халал Даму»."
                if lang == "ru"
                else "ҚМДБ «Халал Даму» базасында ресми тіркелген."
            )
        elif "аяқталған" in item['status'] or "Мерзімі" in item['status']:
            lead = (
                "Срок действия халяль-сертификата истёк. Перед посещением уточните обновление сертификата."
                if lang == "ru"
                else "Халал сертификатының мерзімі аяқталған. Барар алдында жаңартылғанын нақтылаңыз."
            )
        elif "Қайтарып" in item['status'] or "Жойылған" in item['status']:
            lead = (
                "Халяль-сертификат официально отозван ДУМК «Халал Даму»."
                if lang == "ru"
                else "Халал сертификаты ҚМДБ «Халал Даму» тарапынан ресми түрде қайтарып алынған."
            )
        else:
            lead = (
                "Статус сертификата требует уточнения."
                if lang == "ru"
                else "Сертификат мәртебесі нақтылауды қажет етеді."
            )

        img_url = str(item.get('image_url') or '').strip()
        if img_url.startswith(("http://", "https://")):
            safe_img = html.escape(img_url, quote=True)
            parts.append(f'<img src="{safe_img}"/>')

        parts.append(f"<h2>{clean_title}</h2>")
        parts.append(f"<p>{lead}</p>")
        parts.append("<hr/>")

        rows = []
        if item.get('desc') and item['desc'] != "Белгісіз":
            lbl = "Производитель" if lang == "ru" else "Өндіруші"
            rows.append(f"<tr><td><b>{lbl}</b></td><td>{safe_desc}</td></tr>")

        lbl_st = "Статус" if lang == "ru" else "Мәртебесі"
        rows.append(f"<tr><td><b>{lbl_st}</b></td><td>{safe_status}</td></tr>")

        d_end = item.get('date_end')
        if d_end:
            unix_end = _date_to_unix(d_end)
            end_html = f'<tg-time unix="{unix_end}" format="D">{d_end}</tg-time>' if unix_end else d_end
            if lang == "ru":
                val_dt = f"до {end_html}"
                lbl_dt = "Действителен"
            else:
                val_dt = f"{end_html} дейін"
                lbl_dt = "Жарамдылығы"
            rows.append(f"<tr><td><b>{lbl_dt}</b></td><td>{val_dt}</td></tr>")

        primary_addr, extra_branches = _split_address_branches(item.get('address', ''))
        if primary_addr:
            lbl_addr = "Адрес" if lang == "ru" else "Мекенжайы"
            rows.append(f"<tr><td><b>{lbl_addr}</b></td><td>{html.escape(primary_addr, quote=False)}</td></tr>")

        # Мекеменің телефон нөмірі жауапта көрсетілмейді (иесінің шешімі, 18.12.2026).
        # Нөмір дерекқорда сақтала береді, тек пайдаланушыға шығарылмайды.

        parts.append(f"<table>{''.join(rows)}</table>")

        if extra_branches:
            if len(extra_branches) == 1 and not primary_addr:
                summary_lbl = "Адрес" if lang == "ru" else "Мекенжайы"
                branches_html = f"<p>{html.escape(extra_branches[0], quote=False)}</p>"
            else:
                count_all = len(extra_branches) + (1 if primary_addr else 0)
                summary_lbl = (
                    f"Все филиалы ({count_all})"
                    if lang == "ru"
                    else f"Барлық филиалдар ({count_all})"
                )
                li_items = "".join(f"<li>{html.escape(b, quote=False)}</li>" for b in extra_branches)
                branches_html = f"<ul>{li_items}</ul>"
            parts.append(f"<details><summary>{summary_lbl}</summary>{branches_html}</details>")

    else:
        if "Рұқсат" in item['status']:
            lead = (
                "Разрешённая (халяль) пищевая добавка."
                if lang == "ru"
                else "Рұқсат етілген (халал) тағамдық қоспа."
            )
        elif "Харам" in item['status']:
            lead = (
                "Назар аударыңыз: бұл қоспа шариғат талаптарына сай емес (харам)."
                if lang == "kz"
                else "Внимание: данная добавка не соответствует требованиям шариата (харам)."
            )
        else:
            lead = (
                "Статус добавки зависит от источника происхождения (сомнительно)."
                if lang == "ru"
                else "Қоспаның мәртебесі шығу тегіне байланысты (күдікті)."
            )

        parts.append(f"<h2>{clean_title}</h2>")
        parts.append(f"<p>{lead}</p>")
        parts.append("<hr/>")

        lbl_sci = "Научное название" if lang == "ru" else "Ғылыми атауы"
        lbl_st = "Статус" if lang == "ru" else "Мәртебесі"
        rows = [
            f"<tr><td><b>{lbl_sci}</b></td><td>{safe_desc}</td></tr>",
            f"<tr><td><b>{lbl_st}</b></td><td>{safe_status}</td></tr>",
        ]
        parts.append(f"<table>{''.join(rows)}</table>")

        if item.get('info'):
            safe_info = html.escape(strip_html(item['info']), quote=False)
            summary_lbl = "Подробная информация" if lang == "ru" else "Толық ақпарат"
            parts.append(f"<details><summary>{summary_lbl}</summary><p>{safe_info}</p></details>")

    quote = get_quote(quote_category, lang, rich=True)
    if quote:
        parts.append(quote)

    return "\n".join(parts)

