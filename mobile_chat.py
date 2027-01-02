# -*- coding: utf-8 -*-
"""POST /v1/chat — мобильді қосымшаға тест ботындағы Халал ЖИ агенті.

Боттағы `agent_core.run_halal_agent` өзгеріссіз қолданылады. Мұнда тек:
  * кіріс тексеру мен күндік шек (ашық адрес, Vertex AI ақылы);
  * агент нәтижесін қосымшаға ыңғайлы JSON-ға айналдыру (телефон нөмірі ЖОҚ).
Пайдаланушы деректері серверде сақталмайды: тарихты қосымша өзі жібереді.
"""
import base64
import binascii
import datetime
import html
import json
import os
import queue
import re
import sys
import threading

import geo_points
import quota
import stopped
from brand_names import brand_place

MAX_TEXT = 4000
MAX_HISTORY = 12
MAX_HISTORY_TEXT = 1500
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_ITEMS = 30
IMAGE_MIMES = ("image/jpeg", "image/png", "image/webp")
AUDIO_MIMES = (
    "audio/mp4", "audio/m4a", "audio/x-m4a", "audio/aac",
    "audio/mpeg", "audio/ogg", "audio/webm", "audio/wav", "audio/3gpp",
)
_KZ_TZ = datetime.timezone(datetime.timedelta(hours=5))

# Күндік шектер (орта айнымалысымен өзгертіледі; сынақ кезеңінде 500/күн — дүкендерге шығарарда қысқартылады).
LIMITS = {
    "d": ("APP_CHAT_PER_DEVICE", 500),
    "i": ("APP_CHAT_PER_IP", 1000),
    "g": ("APP_CHAT_PER_DAY", 5000),
    "u": ("APP_CHAT_PER_USER", 500),
    "f": ("APP_FEEDBACK_PER_DAY", 120),
}


def _today_kz():
    return datetime.datetime.now(_KZ_TZ).date().isoformat()


def _limit(kind):
    name, default = LIMITS[kind]
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def check_quota(db, install_id, ip, today, auth_user_id=""):
    """True — рұқсат. Санағыштар quota.py-да; жеке дерек емес, тек хэш."""
    keys = [("g", "all")]
    if install_id:
        keys.append(("d", install_id))
    if ip:
        keys.append(("i", ip))
    if auth_user_id:
        keys.append(("u", auth_user_id))
    return all(n <= _limit(kind) for (kind, _), n in zip(keys, quota.bump(db, today, keys)))


def parse_request(data):
    """-> (params, None) немесе (None, қате коды)."""
    if not isinstance(data, dict):
        return None, "bad_json"
    text = str(data.get("text") or "").strip()
    if len(text) > MAX_TEXT:
        return None, "text_too_long"

    image = None
    mime = str(data.get("image_mime") or "image/jpeg")
    raw = data.get("image_b64")
    if raw:
        if mime not in IMAGE_MIMES or not isinstance(raw, str) or len(raw) > MAX_IMAGE_BYTES * 4 // 3 + 16:
            return None, "bad_image"
        try:
            image = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError):
            return None, "bad_image"

    audio = None
    audio_mime = str(data.get("audio_mime") or "audio/mp4").strip().lower()
    raw_audio = data.get("audio_b64")
    if raw_audio:
        if audio_mime not in AUDIO_MIMES or not isinstance(raw_audio, str) or len(raw_audio) > MAX_AUDIO_BYTES * 4 // 3 + 16:
            return None, "bad_audio"
        try:
            audio = base64.b64decode(raw_audio, validate=True)
        except (binascii.Error, ValueError):
            return None, "bad_audio"
        if not audio:
            return None, "bad_audio"

    if not text and not image and not audio:
        return None, "empty"

    history = []
    for h in (data.get("history") or [])[-MAX_HISTORY:]:
        if not isinstance(h, dict) or h.get("role") not in ("user", "model"):
            continue
        t = str(h.get("text") or "").strip()[:MAX_HISTORY_TEXT]
        if t:
            history.append({"role": h["role"], "parts": [t]})

    location = None
    try:
        lat, lon = float(data["lat"]), float(data["lon"])
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            location = (lat, lon)
    except (KeyError, TypeError, ValueError):
        pass

    return {
        "text": text,
        "lang": "ru" if data.get("lang") == "ru" else "kz",
        "history": history,
        "location": location,
        # Орны белгілі болса, «қай қаладасыз?» деп сұралмайды; сақталған ескі қаладан да дәлірек.
        "city": (location and geo_points.city_at(location)) or str(data.get("city") or "").strip()[:60],
        "image": image,
        "mime": mime,
        "audio": audio,
        "audio_mime": audio_mime,
        "source": "voice" if (audio or data.get("source") == "voice") else "",
    }, None


def html_to_text(markup):
    """Телеграм HTML-ін қосымшаға арналған таза мәтінге айналдырады; сілтемелер бөлек."""
    links = []

    def _link(m):
        url, label = html.unescape(m.group(1)), re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if url.startswith(("http://", "https://")) and all(u["url"] != url for u in links):
            links.append({"title": html.unescape(label)[:80] or url, "url": url})
        return m.group(2)

    s = markup or ""
    s = re.sub(r'(?is)<a\s[^>]*href="([^"]+)"[^>]*>(.*?)</a>', _link, s)
    s = re.sub(r"(?i)<li[^>]*>", "• ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|tr|h[1-6]|blockquote|summary|details|ul|ol|table)>|<hr\s*/?>|<(?:cards|org-card)\s+[^>]*?/?>", "\n", s)
    s = re.sub(r"(?i)</t[dh]>", "  ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip(), links[:5]


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def public_item(item):
    """Агент тапқан элемент -> қосымша карточкасы. Телефон мен ішкі өрістер берілмейді."""
    import mobile_search

    status_text = str(item.get("status") or "")
    kind_text = str(item.get("type") or "").lower()
    title = str(item.get("title") or "")
    if "қоспа" in kind_text or "добав" in kind_text or re.fullmatch(r"\s*[EeЕе]\s?\d{3,4}[a-zа-я]?\s*", title):
        return {
            "kind": "additive", "id": str(item.get("id") or title), "title": title,
            "name": str(item.get("desc") or "")[:200], "info": str(item.get("info") or "")[:600],
            "status": mobile_search._status_code(status_text, mobile_search._ADDITIVE_STATUS, "doubtful"),
        }
    address = str(item.get("address") or "").strip()
    if address == "Мекенжай көрсетілмеген":
        address = ""
    item_id = str(item.get("id") or "")
    out = {
        "kind": "company", "id": item_id, "title": title,
        "status": stopped.refine(mobile_search._status_code(status_text, mobile_search._COMPANY_STATUS, "unknown"), item_id),
        "date_end": str(item.get("date_end") or ""),
        "region": str(item.get("region") or ""),
        "address": re.sub(r"\s*\*\s*", " · ", address)[:300],
    }
    # Нүкте жазулы қалаға қайшы болса, берілмейді: әйтпесе «ең жақыны» қате филиалды көрсетеді.
    search = sys.modules.get("search_logic")  # агент жүктеп қойған база; өзіміз жүктемейміз
    centers = search._false_spots() if search and hasattr(search, "_false_spots") else frozenset()
    point, _ = geo_points.resolve(out["id"], address, item.get("map_link"), item.get("lat"), item.get("lon"), centers)
    out["lat"], out["lon"] = point or (None, None)
    if (geo_points.checked_entry(out["id"], address) or {}).get("approx"):
        out["approx"] = True
    for src, dst in (("map_link", "map_link"), ("image_url", "image_url")):
        url = str(item.get(src) or "")
        if url.startswith(("http://", "https://")):
            out[dst] = url
    dist = _num(item.get("distance_km") if item.get("distance_km") is not None else item.get("dist"))  # екеуі де км
    if dist is not None:
        out["distance_m"] = int(round(dist * 1000))
    try:
        import org_catalog
        if item_id and org_catalog.ready():
            ok = org_catalog.org_of(item_id)
            if ok:
                out["org_key"] = ok
    except Exception:
        pass
    return out


_BLOCK = re.compile(r"(?is)\s*(?:<(p|ul|ol|h[1-6]|blockquote|table|pre|details)\b[^>]*>.*?(?:</\1>|\Z)|[^<]+|<[^>]*>)")
# Модельдің өзіне жазған жоспары: «План ответа:», «Жауап жоспары:», ережелерді қайталаған тармақтар.
_PLAN = re.compile(r"(?i)\A\W*(?:(?:план\s+ответа|жауап(?:тың)?\s+жоспары|answer\s+plan|анализ\s+запроса|сұрақты\s+талдау|thoughts?|thinking)\s*(?::|\.|\Z)"
                   r"|(?:план|жоспар|черновик|нобай|plan|draft|анализ|талдау)\s*[:.]?\W*\Z)")
_RULES = re.compile(r"(?i)`|эмодзи|язык ответа|жауап тілі|от первого лица|бірінші жақпен|system prompt|html-тег")


def drop_plan(rich):
    """Модель кейде жауаптың орнына не алдына ішкі жоспарын жазады (2026-12-27). Ол бөлік алынады; тек жоспар болса, "" қалады."""
    at = cut = 0
    planned = False
    while at < len(rich):
        m = _BLOCK.match(rich, at)
        if not m or m.end() == at:
            break
        at, tag = m.end(), (m.group(1) or "").lower()
        text = html.unescape(re.sub(r"<[^>]+>", " ", m.group(0))).strip()
        if not text:
            continue
        if _PLAN.match(text) and tag not in ("ul", "ol", "table"):
            planned = True
        elif not (_RULES.search(text) or (planned and tag in ("ul", "ol"))):
            break
        cut = at
    return rich[cut:].strip() if cut else rich


def _repair_inline_bullets(rich):
    """Модель кейде <ul><li> орнына бір <p> ішіне «• 🏭 ... • 📜 ... 💡 ...» деп жабыстырып жібереді — дұрыс HTML-ге жіктейді."""
    if not rich or "•" not in rich:
        return rich

    def _split_p(m):
        inner = m.group(1)
        # Бір <p> ішінде кемі 2 «•» тармағы болса ғана бөлеміз (кәдімгі жалғыз нүктеге тиіспейміз)
        parts = [p.strip() for p in re.split(r"\s*[•▪]\s+", inner) if p.strip()]
        if len(parts) < 3:
            return m.group(0)
        lead, bullets = parts[0], parts[1:]
        quote = ""
        # Соңғы тармақтың соңына «💡 ...» кеңесі жабысып қалса, бөлек <blockquote> етеміз
        m_tip = re.search(r"^(.*?[.!?])\s+(💡\s+.+)$", bullets[-1], re.S)
        if m_tip:
            bullets[-1] = m_tip.group(1).strip()
            quote = f"<blockquote>{m_tip.group(2).strip()}</blockquote>"
        out = []
        if lead:
            out.append(f"<p>{lead}</p>")
        li_html = "".join(f"<li>{b}</li>" for b in bullets if b)
        if li_html:
            out.append(f"<ul>{li_html}</ul>")
        if quote:
            out.append(quote)
        return "\n".join(out)

    return re.sub(r"(?is)<p>(.*?)</p>", _split_p, rich)


def clean_rich(rich):
    """Қосымша суретті өзі көрсетпейді; агент HTML-і тазаланып қойылған (agent_core)."""
    rich = re.sub(r"(?is)<img[^>]*>", "", rich or "").strip()
    # Модель кейде жауаптың алдына сұрақты талдаған өз ойын жазып жібереді: ол абзац көрсетілмейді.
    # Ірі бөлімдер арасындағы <hr/> нәзік сызығы сақталады, тек басындағы/соңындағы және қатарлас <hr/> алынады.
    rich = re.sub(r"(?i)(?:\s*<hr\s*/?>\s*){2,}", "\n<hr/>\n", rich)
    rich = re.sub(r"(?i)\s*<hr\s*/?>\s*", "\n<hr/>\n", rich).strip()
    rich = re.sub(r"(?i)\A(?:<hr\s*/?>\s*)+|(?:<hr\s*/?>\s*)+\Z", "", rich).strip()
    rich = drop_plan(rich)
    # Ағын кезінде жабылып үлгермеген жалғыз <h...> тегін ғана жасырамыз; дайын <h3> сақталады!
    rich = re.sub(r"(?is)\A\s*<h[1-6][^>]*>[^<]*\Z", "", rich)
    rich = re.sub(r"(?is)\A\s*<p>\s*(?:пайдаланушы|қолданушы|пользователь)\b.*?(?:</p>\s*|\Z)", "", rich)
    rich = _repair_inline_bullets(rich)
    return re.sub(r"(?i)\A(?:<hr\s*/?>\s*)+|(?:<hr\s*/?>\s*)+\Z", "", rich).strip()


def strip_tables(rich):
    """Бірнеше нәтиже карточкамен тұрғанда кесте артық (аяқталмаған кесте де көрсетілмейді)."""
    rich = re.sub(r"(?is)<table[^>]*>.*?</table>", "", rich or "")
    return re.sub(r"(?is)<table\b.*\Z", "", rich).strip()


def _clean_status_label(label):
    """Күй жазуын қосымшаның бір жолына сыятындай тазалайды (ellipsis + ұзындық шегі)."""
    s = re.sub(r"\s+", " ", str(label or "")).strip()
    if not s:
        return ""
    s = re.sub(r"\.{3,}", "…", s)
    if len(s) > 42:
        s = s[:41].rstrip(" .…") + "…"
    return s


def status_step(label):
    """Боттың күй жазуынан қосымшаға қысқа кезең аты мен иконка түрі."""
    low = str(label or "").lower()
    if any(k in low for k in ("аудио", "дауыс", "тыңда", "слуша", "распозна")):
        return "listen"
    if "штрих" in low or "barcode" in low:
        return "barcode"
    if "сурет" in low or "фото" in low:
        return "photo"
    if any(k in low for k in ("сайт", "fatua", "пәтуа", "фетв", "байланыс", "контакт")):
        return "web"
    if any(k in low for k in ("орын", "мест", "жақын", "рядом", "ближайш", "қала", "город")):
        return "places"
    if any(k in low for k in ("дайындал", "готовлю", "ойлан", "думаю")):
        return "think"
    return "search"


def lists_companies(cards):
    """Мекемелер тізімі карточкамен шығады, оның кестесі артық. Қоспаларды салыстырған кесте қалады."""
    return len(cards) > 1 and any(c.get("kind") == "company" for c in cards)


_ASKS_CITY = re.compile(r"қай қала|қалаңызды|қала атын|қала атауын|каком (?:вы )?городе|какой город|ваш город|(?:укажите|напишите|уточните)[^.?!]{0,20}город", re.I)
_ASKS_NAME = re.compile(r"(?:бренд|өнім|өндіруші|атау|штрих-код)[^.?!]{0,80}(?:жазыңыз|жазып|жазсаңыз|жіберіңіз|нақтыла)|(?:напишите|укажите|уточните|отправьте|пришлите)[^.?!]{0,80}(?:бренд|назван|продукт|штрих-код)", re.I)

_WANTS_LIST = re.compile(r"қандай|қайсы|қайда|қай жер|тізім|какие|какая|какой|список|где", re.I)
_MENTIONS_REVOKED = re.compile(r"тоқтатыл|приостанов|отозван|қара\s+тізім|ч[её]рн\w*\s+спис", re.I)
_DATE_RE = re.compile(r"\b\d{2}\.\d{2}\.\d{4}\b")


def _named(cards, text):
    """Мәтінде осы мекемелердің бірінің өз атауы бар ма."""
    return any(brand_place(c, text) >= 0 for c in cards)


def drop_listed(rich, cards):
    """Карточкамен көрсетілетін мекемелерді мәтін тізіммен қайталамайды (жазылып бітпеген тізім де)."""
    def _cut(m):
        rows = re.findall(r"(?is)<li\b[^>]*>(.*?)(?=<li\b|</[uo]l>|\Z)", m.group(0))
        hits = sum(_named(cards, r) for r in rows)
        return "" if rows and hits * 2 >= len(rows) else m.group(0)
    return re.sub(r"(?is)<([uo]l)\b[^>]*>.*?(?:</\1>|\Z)", _cut, rich or "").strip()


def near_first(cards, location):
    """Пайдаланушы орнын берген болса, мекемелер қашықтығымен, жақыннан алысқа."""
    if not location or not any(c.get("kind") == "company" for c in cards):
        return cards
    for c in cards:
        if "distance_m" not in c and c.get("lat") is not None:
            c["distance_m"] = int(round(geo_points.km(location, (c["lat"], c["lon"])) * 1000))
    return sorted(cards, key=lambda c: c.get("distance_m", 10 ** 9))


_BRAND_STATUS_RANK = {"active": 0, "soon": 1, "expired": 2, "revoked": 3, "unknown": 4}


def _dedup_brand_items(cards):
    """Бір брендтің бірнеше филиалын/қаласын 1 мекеме карточкасына біріктіреді (қала/филиал мекеме бетінен ауыстырылады)."""
    if not cards or len(cards) <= 1:
        return cards
    org_of_fn = None
    try:
        import org_catalog
        if org_catalog.ready():
            org_of_fn = org_catalog.org_of
    except Exception:
        pass

    def _brand_key(c):
        if org_of_fn and c.get("id"):
            ok = org_of_fn(c.get("id"))
            if ok:
                return f"org:{ok}"
        raw = str(c.get("title") or "").lower()
        norm = re.sub(r"[«»\"'`’.,:;!?()\[\]{}—–\-]+", " ", raw)
        norm = re.sub(r"\b(?:ип|жк|тоо|жшс|ао|ақ|кх|шқ|кафе|ресторан|мейрамхана|дәмхана|кондитерлік|кондитерская|фастфуд)\b", " ", norm)
        norm = re.sub(r"\s+", "", norm).strip()
        return f"name:{norm}" if len(norm) >= 2 else f"id:{c.get('id') or raw}"

    groups = {}
    order = []
    out = []
    for c in cards:
        if not isinstance(c, dict) or c.get("kind") != "company":
            out.append(("other", c))
            continue
        k = _brand_key(c)
        if k not in groups:
            groups[k] = []
            order.append(k)
            out.append(("brand", k))
        groups[k].append(c)

    merged = {}
    for k in order:
        grp = groups[k]
        if len(grp) == 1:
            merged[k] = grp[0]
            continue
        # Ең жақсы өкілін таңдаймыз: белсенді -> жақын қашықтық -> логотипі бар
        best = min(
            grp,
            key=lambda x: (
                _BRAND_STATUS_RANK.get(str(x.get("status") or "unknown"), 4),
                x.get("distance_m", 10 ** 9),
                0 if x.get("image_url") else 1,
            ),
        )
        one = dict(best)
        # Барлық бірегей филиал мекенжайларын ұқыпты біріктіреміз
        addrs = []
        seen_a = set()
        for g in grp:
            for part in str(g.get("address") or "").split(" · "):
                p = part.strip()
                pk = p.lower()
                if p and pk not in seen_a:
                    seen_a.add(pk)
                    addrs.append(p)
            if not one.get("image_url") and g.get("image_url"):
                one["image_url"] = g["image_url"]
        if addrs:
            one["address"] = " · ".join(addrs)[:300]
        merged[k] = one

    return [v if kind == "other" else merged[v] for kind, v in out]


def early_items(cards, question):
    """Тізім мәтіннен бұрын тек сұраққа анық жауап болса беріледі: атауы сұралған не жақын маңнан табылған."""
    return len(cards) > 1 and (any("distance_m" in c for c in cards) or _named(cards, question))


def _narrow_company_cards(pool, text):
    """Жауаптағы нақты мерзім (DD.MM.YYYY) және белсенді/тоқтатылған мәртебесі бойынша қатыссыз шуды алып тастайды."""
    if len(pool) <= 1:
        return pool
    dates = set(_DATE_RE.findall(text or ""))
    if dates:
        by_date = [c for c in pool if str(c.get("date_end") or "").strip() in dates]
        if by_date:
            pool = by_date
    if len(pool) > 1 and not _MENTIONS_REVOKED.search(text or ""):
        active = [c for c in pool if c.get("status") == "active"]
        revoked = [c for c in pool if c.get("status") in ("revoked", "stopped")]
        if active and revoked:
            pool = [c for c in pool if c.get("status") not in ("revoked", "stopped")]
    return pool


def fitting_items(cards, question, rich):
    """Жауаппен қисынды байланысқан карточкалар ғана қалады -> (карточкалар, қала сұралып тұр ма)."""
    text = re.sub(r"<[^>]+>", " ", rich or "")
    if any(c.get("kind") == "company" for c in cards):
        if _ASKS_CITY.search(text) and not any("distance_m" in c for c in cards):
            return [], True   # әуелі қаласын айтсын: әр қаладан кездейсоқ мекеме көрсетілмейді
        if len(cards) > 1 and _ASKS_NAME.search(text) and not _WANTS_LIST.search(question or "") and not early_items(cards, question) and not _named(cards, text):
            return [], False  # бренд атауын сұрап тұрып, басқа мекемелерді тізбейді
        # Мәтін нақты мекемелерді атаса, карточкалар да солар, сол ретімен.
        if len(cards) > 1 and not any("distance_m" in c for c in cards):
            at = [(brand_place(c, text), i) for i, c in enumerate(cards)]
            named = [cards[i] for pos, i in sorted(at) if pos >= 0]
            pool = named if named else list(cards)
            narrowed = _narrow_company_cards(pool, text)
            if narrowed != cards:
                return narrowed, False
        return cards, False
    # Салыстыру: мәртебелері кестеде тұр. Екі қоспаның біреуінің ғана карточкасы шықпауы керек.
    asked = {m for m in re.findall(r"[eе]\s?-?(\d{3,4})", (question or "").lower())}
    shown = {m for c in cards for m in re.findall(r"\d{3,4}", str(c.get("title") or ""))}
    if "<table" in (rich or "").lower() or (len(asked) > 1 and not asked <= shown):
        return [], False
    return cards, False


def _clean_company_card_title(card, text="", question=""):
    """Ұзақ көп-брендті ҚМДБ атауын («Ал-Халал», «Рахат», «Тума»...) таза ресми атауға келтіреді."""
    if not isinstance(card, dict) or card.get("kind") != "company":
        return card
    raw = str(card.get("title") or "").strip()
    if not raw:
        return card
    quoted = re.findall(r"«([^»]+)»", raw)
    if len(quoted) >= 2:
        context = f"{text} {question}".strip()
        for q_brand in quoted:
            if brand_place({"title": f"«{q_brand}»"}, context) >= 0:
                return {**card, "title": f"«{q_brand.strip()}»"}
    try:
        import org_catalog
        cleaned = org_catalog.clean_brand_title(raw)
        if cleaned and len(cleaned) < len(raw) - 4:
            return {**card, "title": cleaned}
    except Exception:
        pass
    return card


def _single_org_card(org_key, location=None):
    """Зерттелген тауардың мекемесі бойынша 1 мекеме карточкасын (public_item) құрастырады."""
    if not org_key:
        return None
    try:
        import org_catalog
        slim = (org_catalog._S.get("orgs") or {}).get(org_key)
        if not slim:
            return None
        comp = None
        for qid in slim.get("ids") or []:
            c_obj = org_catalog._company(qid)
            if c_obj:
                comp = c_obj
                break
        if not comp:
            return None
        end_iso = str(comp.get("certificate_expires_iso") or "")[:10]
        dmy = ".".join(reversed(end_iso.split("-"))) if end_iso else str(comp.get("date_end") or "")
        st_raw = str(comp.get("status") or "")
        if comp.get("is_stopped") or st_raw in ("stopped", "revoked"):
            st_lbl = "Тоқтатылған"
        elif end_iso and end_iso < _today_kz():
            st_lbl = "Мерзімі өткен"
        elif st_raw in ("active", "Белсенді") or comp.get("is_active_live") or (end_iso and end_iso >= _today_kz()):
            st_lbl = "✅ Белсенді"
        else:
            st_lbl = st_raw or "Белгісіз"
        raw_item = {
            "id": str(comp.get("id") or (slim.get("ids") or [""])[0]),
            "type": "Мекеме",
            "title": org_catalog.clean_brand_title(slim.get("t") or comp.get("title") or "") or comp.get("title") or slim.get("t") or "",
            "status": st_lbl,
            "date_end": dmy,
            "region": str(comp.get("region_name") or comp.get("region") or ""),
            "address": str(comp.get("address") or ""),
            "map_link": str(comp.get("map_link") or ""),
            "lat": comp.get("lat"),
            "lon": comp.get("lon"),
            "image_url": str(comp.get("image_url") or ""),
        }
        pub = public_item(raw_item)
        return near_first([pub], location)[0]
    except Exception:
        return None


def align_status(rich, cards):
    """Мәтіндегі белгі базадағы мәртебеге қайшы келмейді: күмәнді қоспаға ✅ қойылмайды."""
    if len(cards) != 1 or cards[0].get("kind") != "additive":
        return rich
    sign = {"doubtful": "⚠️", "haram": "❌"}.get(cards[0].get("status"))
    return rich.replace("✅", sign) if sign else rich


_UNSUPPORTED_SUGGESTION_RE = re.compile(
    r"қай\s+(?:дүкен|маркет|базар|сауда|жерд\w*\s+(?:сатып|таб))|"
    r"дүкен\w*\s+(?:таб|сатыл|бар\s+ма|ала\s+ал)|"
    r"қайдан\s+(?:сатып|таб|ала\s+ал)|сатып\s+алуға\s+бола|"
    r"где\s+(?:купить|найти\s+(?:в\s+продаже|продукт|товар|эти)|прода[её]т|приобрест)|"
    r"в\s+каких\s+магазинах|точки?\s+продаж|"
    # Базада жоқ деректер: баға, жұмыс уақыты, жеткізу, бронь/телефон, намазхана/парковка/wi-fi, рецепт/калория
    r"\b(?:баға\w*|құны|қанша\s+тұр|теңге|цен[аы]|стоимост|сколько\s+стоит|чек)\b|"
    r"\b(?:жұмыс\s+уақыт|сағат\s+неше|қашан\s+ашық|часы\s+работ|режим\s+работ|график\s+работ|круглосуточн|до\s+скольк)\b|"
    r"\b(?:жеткіз\w*|доставк\w*|брон\w*|үстел\s+брон|столик|телефон|нөмір\w*\s+бер|номер\s+телефон)\b|"
    r"\b(?:намазхан\w*|парковк\w*|тұрақ|wi-?fi|вай-?фай|балалар\s+бөлме|детск\w*\s+комнат|кабинк\w*|зал\s+бар)\b|"
    r"\b(?:калори\w*|рецепт\w*|қалай\s+пісір|как\s+приготовит)\b",
    re.I,
)
_NO_STORE_SUGGESTION_RE = _UNSUPPORTED_SUGGESTION_RE
_CERT_DATE_Q_RE = re.compile(
    r"сертификат\w*\s+(?:қашанға\s+дейін|мерзімі\s+қашан|қашан\s+аяқтал|до\s+какого\s+числа|когда\s+истек|срок\s+действ)|"
    r"до\s+какого\s+числа\s+сертификат|қашанға\s+дейін\s+жарамды",
    re.I,
)


def build_suggestions(question, res, items, products, alternatives, xray, comparison, needs_city, needs_location, lang="kz"):
    """Алдымен модельдің дәл осы диалогқа сай жазған (<next>...) контекстті сұрақтарын қайтарады; бос болса ғана таза резерв."""
    if needs_city or needs_location or getattr(res, "model_used", "") in ("decision-gate", "filler-fast", "voice-noise"):
        return []
    ru = lang == "ru"
    q_low = str(question or "").strip().lower()
    ans_html = str(getattr(res, "rich_html", "") or getattr(res, "fallback_html", "") or "")
    already_has_date = bool(_DATE_RE.search(ans_html)) or any(
        isinstance(x, dict) and (x.get("date_end") or x.get("until")) for x in (list(items or []) + list(products or []))
    )

    # 1) ЖИ-дің дәл осы жауап пен контекстке бейімдеп құрған тірі ұсыныстары (Perplexity / ChatGPT / Gemini үлгісі)
    ai_raw = list(getattr(res, "suggestions", None) or [])
    if ai_raw:
        ai_clean = []
        for raw in ai_raw:
            s = re.sub(r"\s+", " ", str(raw or "")).strip(" \"'«»")
            if not s or len(s) < 6 or len(s) > 68:
                continue
            if s.lower() == q_low or s.lower() in {x.lower() for x in ai_clean}:
                continue
            if re.search(r"шошқ\w*\s+желі|свинин\w*\s+(?:лини|цех)", s, re.I):
                continue
            if _UNSUPPORTED_SUGGESTION_RE.search(s):
                continue
            if already_has_date and _CERT_DATE_Q_RE.search(s):
                continue
            ai_clean.append(s)
        if ai_clean:
            return ai_clean[:3]

    if len(q_low) <= 18 and re.fullmatch(r"(?:сәлем|салем|привет|рахмет|рақмет|спасибо|сау бол\w*)[!.,?\s]*", q_low):
        return (
            ["Халяль сладости и напитки для детей", "Почему обычной воде не нужен сертификат?", "Какие Е-добавки запрещены?"]
            if ru
            else ["Балаларға халал тәттілер мен сусындар", "Неге қара суға сертификат берілмейді?", "Қай Е-қоспалар харам саналады?"]
        )[:3]

    import org_catalog
    out = []

    def _add(chip):
        s = re.sub(r"\s+", " ", str(chip or "")).strip()
        if not s or len(s) > 58:
            return
        if _UNSUPPORTED_SUGGESTION_RE.search(s):
            return
        if already_has_date and _CERT_DATE_Q_RE.search(s):
            return
        if s.lower() == q_low or s in out:
            return
        out.append(s)

    if isinstance(comparison, dict) and comparison.get("left") and comparison.get("right"):
        lt = org_catalog.clean_brand_title(comparison["left"].get("title") or "")[:20]
        rt = org_catalog.clean_brand_title(comparison["right"].get("title") or "")[:20]
        if lt:
            _add(f"Что ещё производит {lt}?" if ru else f"{lt} тағы қандай өнімдер шығарады?")
        if rt:
            _add(f"Что ещё производит {rt}?" if ru else f"{rt} тағы қандай өнімдер шығарады?")
        _add("У кого сертификат действует дольше?" if ru else "Қайсысының сертификаты ұзақ?")
        return out[:3]

    if xray:
        has_risk = any(x.get("status") in ("haram", "doubtful") for x in xray if isinstance(x, dict))
        if has_risk:
            _add("Есть ли халяль-аналоги без этой добавки?" if ru else "Бұл қоспасыз халал балама бар ма?")
            _add("На какие ещё Е-коды смотреть на упаковке?" if ru else "Қаптамада тағы қай Е-кодтарға мән берейін?")
        else:
            _add("Какие Е-добавки запрещены ДУМК?" if ru else "ҚМДБ тыйым салған Е-қоспалар қайсы?")
            _add("Как проверить состав по фото этикетки?" if ru else "Қаптама фотосымен құрамды қалай тексеремін?")
        return out[:3]

    if products:
        statuses = {p.get("status") for p in products if isinstance(p, dict)}
        brand = org_catalog.clean_brand_title(products[0].get("org_title") or "")[:22]
        if "water" in statuses:
            _add("А воде со вкусами нужен сертификат?" if ru else "Ал дәм қосылған суларға сертификат керек пе?")
            if brand:
                _add(f"Какие напитки {brand} сертифицированы?" if ru else f"{brand} қандай сусындары сертификатталған?")
        elif "restaurant" in statuses:
            if brand:
                _add(f"Где ближайший филиал {brand}?" if ru else f"Маған ең жақын {brand} филиалы қайда?")
                _add(f"Какие ещё блюда есть у {brand}?" if ru else f"{brand} мәзірінде тағы не бар?")
        elif statuses & {"expired", "none"}:
            if not alternatives:
                _add("Подбери сертифицированную замену" if ru else "Осының орнына сертификатты балама тауып бер")
            _add("Как проверить состав по фото?" if ru else "Құрамын фото арқылы тексерсем бола ма?")
        else:
            if brand:
                _add(f"Какие ещё продукты есть у {brand}?" if ru else f"{brand} тағы қандай өнімдері бар?")
                _add(f"До какого числа сертификат {brand}?" if ru else f"{brand} сертификаты қашанға дейін жарамды?")
        return out[:3]

    if items:
        first = items[0]
        if first.get("kind") == "company":
            b = org_catalog.clean_brand_title(first.get("title") or "")[:22]
            if first.get("status") in ("expired", "stopped"):
                _add("Какие активные альтернативы есть?" if ru else "Орнына қандай белсенді халал орындар бар?")
                if b:
                    _add(f"Когда истёк сертификат {b}?" if ru else f"{b} сертификаты қашан аяқталған?")
            else:
                if b:
                    _add(f"Какие продукты есть у {b}?" if ru else f"{b} қандай өнімдері бар?")
                    _add(f"Где ближайший {b}?" if ru else f"Ең жақын {b} қай жерде?")
        else:
            _add("В каких продуктах чаще встречается?" if ru else "Қай өнімдерде жиі кездеседі?")
            _add("Список запрещённых Е-добавок ДУМК" if ru else "ҚМДБ тыйым салған Е-қоспалар тізімі")
        return out[:3]

    if org_catalog.is_plain_water_query(question):
        _add("А воде со вкусами нужен сертификат?" if ru else "Ал дәм қосылған суларға сертификат керек пе?")
        _add("Какие напитки сертифицированы ДУМК?" if ru else "ҚМДБ сертификатын алған сусындар қандай?")
    else:
        _add("Собери халяль-корзину детям" if ru else "Балаларға халал тәтті мен сусын жинап бер")
        _add("Какие Е-добавки считаются сомнительными?" if ru else "Қай Е-қоспалар күмәнді саналады?")
    return out[:3]


def build_response(res, question="", location=None, lang="kz", audit=None):
    rich = rich_raw = res.rich_html or ""
    items = _dedup_brand_items(near_first([public_item(i) for i in (res.items or [])[:MAX_ITEMS]], location))
    # Боттың өзі қосатын кесте қосымшада карточка болып көрсетіледі — мәтінде қайталамаймыз;
    # ал ірі бөлімдерді бөлетін <hr/> нәзік сызығы сақталады.
    if items and "<hr/>" in rich:
        head, tail = rich.rsplit("<hr/>", 1)
        if tail.lstrip().lower().startswith("<table"):
            rich = head
    # Бірнеше нәтиже карточкамен көрсетіледі: мәтіндегі сол тізімнің кестесі артық (бірақ VS бренд салыстыру кестесі сақталады!).
    comparison = getattr(res, "comparison", None)
    if lists_companies(items) and not comparison:
        rich = re.sub(r"(?is)<table[^>]*>.*?</table>", "", rich)
    rich = clean_rich(rich)
    items, asks_city = fitting_items(items, question, rich)
    products = list(getattr(res, "products", None) or [])
    prod_ids = {p.get("id") for p in products if isinstance(p, dict)}
    alternatives = [a for a in (getattr(res, "alternatives", None) or []) if isinstance(a, dict) and a.get("id") not in prod_ids][:6]
    if products:
        # Тауар карточкасы жауаптың басында шығады (қала сұралмайды).
        # Белсенді мекеме табылса — оның 1 нөмірсіз карточкасы соңында бірге сақталады;
        # ал мерзімі өткен/тоқтатылған болып сертификатты баламалар ұсынылса — белсенді емес мекеме карточкасы көрсетілмейді.
        import org_catalog
        asks_city = False
        shown_orgs = list(dict.fromkeys(p.get("org") for p in products if isinstance(p, dict) and p.get("org")))
        if len(shown_orgs) == 1:
            org_k = shown_orgs[0]
            company_orgs = list(dict.fromkeys(
                org_catalog.org_of(i.get("id")) for i in items if i.get("kind") == "company"
            ))
            if not items:
                synth = _single_org_card(org_k, location)
                if synth and (not alternatives or synth.get("status") == "active"):
                    items = [synth]
            elif company_orgs == [org_k]:
                matched = [i for i in items if i.get("kind") == "company" and org_catalog.org_of(i.get("id")) == org_k]
                if matched:
                    items = [matched[0]]
        else:
            shown_set = set(shown_orgs)
            # Егер мәтін ішінде <org-card> болса, мекеме карточкаларын өшірмейміз — олар инлайн көрсетіледі!
            if not re.search(r"(?i)<org-card\b", rich or ""):
                items = [i for i in items if org_catalog.org_of(i.get("id")) not in shown_set]
    if alternatives:
        items = [i for i in items if i.get("kind") != "company" or i.get("status") == "active"]
    plain_for_title = re.sub(r"<[^>]+>", " ", rich or "")
    items = _dedup_brand_items([_clean_company_card_title(c, plain_for_title, question) for c in items])
    if len(items) > 1 and not comparison:
        if re.search(r"(?i)<org-card\b", rich or ""):
            rich = re.sub(r"(?is)\s*<ul\b[^>]*>.*?</ul>\s*(?=<org-card\b)", "\n", rich or "").strip()
        else:
            rich = drop_listed(rich, items)
    rich = align_status(rich, items)
    asks_location = False
    if isinstance(audit, dict) and audit.get("ok"):
        if audit.get("asks_user_city") and not products:
            asks_city = True
            if any(c.get("kind") == "company" for c in items) and not any("distance_m" in c for c in items):
                items = []
        if audit.get("asks_user_location"):
            asks_location = True
        if audit.get("contradicts_db_status"):
            rich = rich.replace("✅", "⚠️")
            warn_box = (
                "<blockquote>⚠️ Важно: статус в официальной базе ДУМК отличается — обязательно проверьте карточку ниже.</blockquote>"
                if lang == "ru"
                else "<blockquote>⚠️ Маңызды ескерту: ҚМДБ ресми базасындағы нақты мәртебені төмендегі карточкадан мұқият тексеріңіз.</blockquote>"
            )
            rich = f"{rich}\n{warn_box}".strip() if rich else warn_box
        elif audit.get("hallucinated_verdict"):
            rich = rich.replace("✅", "⚠️")
            warn_box = (
                "<blockquote>⚠️ Обратите внимание: активный сертификат ДУМК по этому запросу в базе не подтверждён — проверьте знак на упаковке.</blockquote>"
                if lang == "ru"
                else "<blockquote>⚠️ Ескерту: бұл сұрау бойынша ҚМДБ базасынан белсенді сертификат расталмады — қаптамадағы ресми белгіні тексеріңіз.</blockquote>"
            )
            rich = f"{rich}\n{warn_box}".strip() if rich else warn_box
        if audit.get("jargon_leak"):
            rich = _strip_jargon_leak(rich)
    xray = list(getattr(res, "xray_items", None) or [])[:12]
    needs_loc_final = bool(res.needs_location_button) or asks_location
    needs_city_final = (bool(res.needs_city_clarification) or asks_city) and not products
    suggestions = build_suggestions(
        question, res, items, products, alternatives, xray, comparison,
        needs_city=needs_city_final, needs_location=needs_loc_final, lang=lang,
    )
    text, links = html_to_text(rich or res.fallback_html)
    return {
        "html": rich or res.fallback_html,
        "text": text,
        "items": items,
        "products": products,
        "alternatives": alternatives,
        "suggestions": suggestions,
        "comparison": comparison if isinstance(comparison, dict) else None,
        "xray": xray,
        "links": links,
        "needs_location": needs_loc_final,
        "needs_city": needs_city_final,
        "saved_city": str(getattr(res, "saved_city", "") or ""),
        "available_cities": list(getattr(res, "available_cities", None) or []),
        "tools": list(res.tools_called or []),
        # Келесі сұрауда тарих ретінде қайтарылады («екіншісін көрсет» жұмыс істеуі үшін).
        "memory": (text if drop_plan(rich_raw) != rich_raw else res.plain_summary or text)[:MAX_HISTORY_TEXT],
    }


def clean_title(raw):
    """Модель атауын мәзірге жарайтын қысқа жолға келтіреді; жарамаса — бос."""
    title = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]", " ", (raw or "").strip().split("\n")[0])
    title = re.sub(r"[\*_`~#|\[\]()<>\"«».,:;!?]", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title if 0 < len(title) <= 48 and len(title.split()) <= 5 else ""


_TITLE_FREE_MODELS = ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3.1-flash-lite", "gemini-helium")


def _title_model(prompt):
    import agent_core
    from google import genai
    model = (os.environ.get("AGENT_PRIMARY_MODEL") or "gemini-3.5-flash-lite").strip()
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if key:  # тегін резерв тізбегі: сенімді 3.5-flash-lite бірінші, 503/429 болса келесілеріне үнсіз өтеді
        shared_client = agent_core._get_agent_client()
        candidates = list(dict.fromkeys(m for m in ("gemini-3.5-flash-lite", model, *_TITLE_FREE_MODELS) if m))
        for name in candidates:
            try:
                client = shared_client or genai.Client(api_key=key, http_options={"timeout": 4000})
                text = client.models.generate_content(model=name, contents=prompt).text
                if text:
                    return text
            except Exception as e:
                print(f"[mobile_chat] title error: {name} {type(e).__name__}")
    paths = []
    if (os.environ.get("AGENT_AI_STUDIO_ONLY") or "").strip() not in ("1", "true"):
        paths.append(lambda: genai.Client(vertexai=True, project=os.environ.get("PROJECT_ID", "momyn-t1"),
                                          location="global", http_options={"timeout": 4000}))
    for make in paths:
        try:
            client = make()  # сұрау біткенше сақталуы керек, әйтпесе байланыс жабылып қалады
            return client.models.generate_content(model=model, contents=prompt).text
        except Exception as e:
            print(f"[mobile_chat] title error: {type(e).__name__}")
    return ""


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat_icons.json"), encoding="utf-8") as _f:
    CHAT_ICONS = json.load(_f)  # иконка аты: не туралы (mobile/tools/icons/build.mjs жазады)


def make_title(question, answer, lang="kz", generate=None, preset_icon=""):
    """Чат атауы және оның иконкасы: ("2-3 сөз", "иконка аты"). Иконка тек қосымшадағы жинақтан; эмодзи жоқ."""
    valid_preset = preset_icon if preset_icon in CHAT_ICONS else ""
    if valid_preset:
        samples = "Состав колбасы, Добавка E120, Сертификат Bahandi" if lang == "ru" else "Шұжық құрамы, E120 қоспасы, Bahandi сертификаты"
        prompt = (
            "Сен чат атауын жасайтын редакторсың. Сұрақ пен жауаптың тақырыбына 2-3 сөздік қысқа атау жаз.\n"
            "Ережелер: атау тұлғасында, сұраулы сөйлем/етістік/тырнақша/эмодзи жоқ, үкім айтпа (халал/харам деме).\n"
            f"Мысалдар: {samples}\n"
            f"Сұрақ: {str(question)[:300]}\nЖауап: {str(answer)[:600]}\n"
            f"Атауды тек {'ОРЫС' if lang == 'ru' else 'ҚАЗАҚ'} тілінде бір жолмен жаз.\nНәтиже:"
        )
        try:
            line = ((generate or _title_model)(prompt) or "").strip().split("\n")[0]
        except Exception:
            return "", valid_preset
        return clean_title(line), valid_preset

    icons = "; ".join(f"{k} = {v}" for k, v in CHAT_ICONS.items())
    samples = ("ham/Состав колбасы, flask-conical/Добавка E120, hamburger/Сертификат Bahandi, message-circle/Приветствие" if lang == "ru"
               else "ham/Шұжық құрамы, flask-conical/E120 қоспасы, hamburger/Bahandi сертификаты, message-circle/Сәлемдесу")
    prompt = (
        "Сен чат атауын жасайтын редакторсың. Сұрақ пен жауаптың негізгі тақырыбына атау бер және иконка таңда.\n"
        "Ережелер: 1) атау тек 2-3 сөз; 2) атау тұлғасында, сұраулы сөйлем мен етістік қолданба; "
        "3) тырнақша, тыныс белгісі және эмодзи жоқ; 4) иконка аты тек төмендегі тізімнен, дәл сол жазылуымен; "
        "5) атауда үкім айтпа (халал, харам деп бекітпе), тек тақырыпты ата.\n"
        "Жауап пішімі, бір жол: иконка/атау\n"
        f"Мысалдар: {samples}\n"
        f"Иконкалар: {icons}\n"
        f"Сұрақ: {str(question)[:300]}\nЖауап: {str(answer)[:600]}\n"
        f"Атауды тек {'ОРЫС' if lang == 'ru' else 'ҚАЗАҚ'} тілінде жаз.\nНәтиже:"
    )
    try:
        line = ((generate or _title_model)(prompt) or "").strip().split("\n")[0]
    except Exception:
        return "", ""
    head, sep, tail = line.partition("/")
    icon = re.sub(r"[^a-z0-9-]", "", head.lower())
    if sep and icon in CHAT_ICONS:
        return clean_title(tail), icon
    # Иконкасы танылмаса, атау бәрібір пайдаланылады.
    return clean_title(tail if sep and re.fullmatch(r"[\s`*a-z0-9-]+", head) else line), ""


def _start_gate_thread(params, want_icon=False):
    """gemini-decision-2 қақпасын квота тексеруімен ҚАТАР бастау үшін фондық ағын ашады (~55 мс үнем)."""
    box = {"done": threading.Event(), "val": None}

    def _go():
        try:
            import decision_engine
            box["val"] = decision_engine.gate_mobile_request(
                text=params["text"],
                history=params["history"],
                image_bytes=params["image"],
                image_mime=params["mime"],
                want_icon=bool(want_icon),
                source=params.get("source", ""),
            )
        except Exception as e:
            print(f"[mobile_chat] decision gate error: {type(e).__name__}: {e}")
        finally:
            box["done"].set()

    threading.Thread(target=_go, daemon=True).start()
    return box


def _admit(db, data, install_id, ip, today, trace=None, auth_user_id="", preload_gate=False, want_icon=False):
    """Тексеру + күндік шек -> (params, None) немесе (None, (status, payload))."""
    params, err = parse_request(data)
    if err:
        return None, (400, {"error": err})
    today = today or _today_kz()
    gate_box = None
    if preload_gate and not params.get("audio"):
        try:
            import decision_engine
            if decision_engine.is_mobile_gate_enabled():
                gate_box = _start_gate_thread(params, want_icon=want_icon)
        except Exception:
            gate_box = None
    try:
        if trace:
            trace("parsed")
        allowed = check_quota(db, install_id[:64], ip, today, auth_user_id=str(auth_user_id or "")[:64])
        if trace:
            trace("quota")
    except Exception as e:  # санағыш істемесе, агентті бақылаусыз ашпаймыз
        print(f"[mobile_chat] quota error: {type(e).__name__}: {e}")
        return None, (503, {"error": "agent_unavailable"})
    if not allowed:
        return None, (429, {"error": "daily_limit"})
    if gate_box is not None:
        params["_gate_box"] = gate_box
    return params, None


# Жауапты пішімдеу логикасы (Патша 2026-12-26 жіберген Gemini ережелерінен бейімделген). Бот бұл бөлімді алмайды.
FORMAT_NOTE = """═══════════════════════════════════════════
ҚОСЫМШАДАҒЫ ПІШІМДЕУ (жоғарыдағы 3-бөлім мен оның үлгілерінің ОРНЫНА осы қолданылады)
═══════════════════════════════════════════
Жауап телефон экранында оқылады — көзге жеңіл, ауалы, жылы әрі тірі білікті маманмен сөйлескендей түсінікті болсын. Адалдық пен құрал қолдану ережелері (1-2 бөлім) толық күшінде қалады.
- Тірі маман үні: құрғақ кеңселік-оқулық тілімен («Сертификаттау рәсімі негізінен мынадай өнімдерге жүргізіледі…», «олардың табиғи тазалығына байланысты…» сияқты жасанды ресми штамптармен) СӨЙЛЕМЕ. Күнделікті өмірдегі қисынмен, қарапайым, жылы әрі нақты тілмен түсіндір.
- Бірінші сөйлемде бірден негізгі жауап пен үкімді айт. «Жақсы сұрақ», «Әрине, көмектесемін» сияқты бос кіріспе жазба, сұрақты қайталама. Өз ойлау барысыңды, жауап жоспарын жазба: тек дайын жауап.
- Өзің туралы бірінші жақпен, «мен» деп сөйле: «атын маған жазыңыз, мен базадан қарап беремін». Өзіңді «жүйе», «бот», «көмекші», «қосымша», «ЖИ» деп үшінші жақпен атама.
- ҚМДБ БҮТІН МЕКЕМЕГЕ БЕРЕДІ: ҚМДБ «Халал Даму» сертификаты жекелеген бір тауарға емес, бүтін мекемеге беріледі — сондықтан белсенді ҚМДБ сертификаты бар мекеменің өз тауарларын, тағамдарын және соустарын (соның ішінде Heinz сияқты порциялық соустарды) «харам» не «шошқа еті бар» деп шығарма. Ал мейрамхана/дәмханада жабық күйде сатылатын бөтен зауыттық сусындар (Coca-Cola, Fanta, Sprite, Pepsi, Fuse Tea, Piko, Red Bull т.б.) мекеменің өз өнімі емес — оларға мейрамхананың «Халал» сертификаты таралмайтынын байсалды түсіндір.
- КӨРНЕКІ МЫСАЛДАРМЕН СӨЙЛЕУ (`pick_example_products` / `search_studied_products`):
  * Пайдаланушы «Неге?» деп ереже сұраса, ҚМДБ ұстанымын талқыласа (мысалы: неге қара суға сертификат берілмейді, мейрамхана сертификаты қалай жұмыс істейді) немесе пікір/талқылау ішінде нақты бренд не өнім атаса (мысалы, Zigi-Zagi суы) — құрғақ теориямен шектелмей, МІНДЕТТІ түрде `pick_example_products` немесе `search_studied_products` шақырып (немесе алдын ала берілген `examples` дерегін қолданып), сөредегі НАҚТЫ тауарларды тірі мысал ретінде атап түсіндір!
  * Мысалы, қара су туралы сұраса не талқыласа: `Zigi Su` сияқты қоспасыз ауыз суға табиғатынан таза болғандықтан ҚМДБ сертификат бермейтінін («әйтпесе судың да харамы бола ма деген күмән туар еді»), ал дәл сол брендтің құрамына қант пен хош иіс қосылатын `Zigi-Чай` не `Zigi Cola` сусындары арнайы сертификаттан өткенін нақты атап көрсет.
  * ИНЛАЙН КАРТОЧКАЛАР (`<cards ids="id1,id2"/>`): егер түсіндірмеде екі бөлек абзацта екі түрлі мәртебедегі тауар тобын салыстырып баяндасаң (мысалы, 1-абзацта қара су, 2-абзацта тәтті/хош иісті сусындар), абзацтан кейін өз жолына құрал қайтарған нақты `id` мәндерімен `<cards ids="id1,id2"/>` тегін қоя аласың — қосымша сол тауарлардың суретті карточкасын дәл сол абзацтың астынан шығарады! Ал жай қысқа тексеруде `<cards>` тегін жазба — карточкалар жауаптың басында өзі шығады. Ойдан `id` шығарма.
  * ИНЛАЙН МЕКЕМЕ КАРТОЧКАЛАРЫ (`<org-card id="ID"/>`): егер қала бойынша немесе санат бойынша **2–5 мекемені** (кафе, бургер, кондитерлік, дүкен т.б.) ұсынып жатсаң, барлық мекемені соңына үйіп тастамай, ӘР мекемені бөлек ықшам блокпен көрсет: алдымен `<h3>📍 Бренд атауы</h3>`, астында қолданушының дәл не іздеп отырғанын ескере отырып **2–3 еркін, мазмұнды сөйлеммен** (`<p>…</p>`) сипатта (құрал қайтарған `matched_dishes` және `specialty` дерегіне сүйеніп, сұралған тағамнан нақты не барын жылы әрі нақты түсіндір; егер `nearest_to_user: true` немесе `distance_km` берілсе, ең жақын орынды 1-орынға қойып, «сізге ең жақыны — шамамен X м / км жерде» деп табиғи түрде атап өт!), ал дәл оның астына бөлек жолға құрал қайтарған нақты `id` мәнімен `<org-card id="ID"/>` тегін қой! **ҚАТАҢ ТЫЙЫМ:** `<org-card>` үстіне `<ul><li>`, «Заңды атауы», «Сертификат мерзімі», «Мекенжайлары» деген тізімдерді ЖАЗБА — карточканың өзінде мерзімі мен мекенжайы тұрады, ал толық ақпаратты қолданушы карточканы басқанда ғана береміз! Егер 5-тен көп орын табылса, мәтін ішінде тек ең үздік 3–5 мекемені осылай көрсет (қалғандары астында жинақы шығады). Жалғыз 1 мекемені не тауарды тексергенде `<org-card>` жазба. Ойдан `id` шығарма.
- СҰРАҚ ТҮРІНЕ ҚАРАЙ БЕЙІМДЕЛ (ҚЫСҚА СҰРАҚТА ДА ТОЛЫҚ ӘРІ ӘДЕМІ ПІШІМДЕ):
  1) Өнім, бренд немесе сурет тексеруі («Зиги кола халал ма?», шұжық/сусын суреті) → БІР жалаң сөйлеммен шектелме! МІНДЕТТІ түрде толыққанды, оқуға жеңіл құрылыммен жауап бер:
     • Бірінші `<p>` — басында мәртебе белгісі (`✅`, `⚠️` не `❌`) бар нақты үкім және 1–2 жылы сөйлем.
     • `<ul><li>` — 2–4 ықшам әрі мазмұнды тармақ (әр тармақ мағыналық иконка мен `<b>түйін сөз</b> — ` арқылы басталады): өндіруші/бренд (`🏭` не `🏪`), ҚМДБ сертификатының нөмірі мен нақты мерзімі (`📜` / `📅`), тауар немесе желі ерекшелігі (`🥩`/`🥛`/`📦`/`🍽️`), маңызды болса өңірі (`📍`). Тармақтарды ЕШҚАШАН `<p>` ішіне `•` белгісімен бір жолға жабыстырып жазба — МІНДЕТТІ түрде бөлек `<ul><li>…</li></ul>` тегін қолдан!
     • `<blockquote>💡 …</blockquote>` — тек нақты пайдалы кеңес болғанда ғана бөлек блокпен бер. Мерзімі өткен, тоқтатылған не базада жоқ бренд/өнім үшін `<blockquote>⚠️ Назар аударыңыз…</blockquote>` ескерту блогын ҚОЙМА!
  2) Суретте ҚМДБ «Халал Даму» дөңгелек белгісі көрінсе (ӨТЕ МАҢЫЗДЫ):
     • Егер ресми базада белсенді сертификат расталса — `<blockquote>💡 …</blockquote>` ішінде қаптамадағы ҚМДБ белгісі ресми базамен сәйкес келетінін атап өт.
     • Егер қаптамада ҚМДБ «Халал Даму» белгісі көрініп тұрып, бірақ ресми базадан ТАБЫЛМАСА немесе сертификатының мерзімі өтіп/тоқтатылып кеткен болса — МІНДЕТТІ түрде көрнекті `<blockquote>⚠️ …</blockquote>` ескертуін жаз: қаптамада ҚМДБ белгісі болғанымен ресми тізімде белсенді сертификат расталмағанын ескерт, мұндай жағдайда өнімді алмас бұрын `halaldamu.kz` немесе `<code>1511</code>` арқылы нақтылауға кеңес бер. (`<blockquote>⚠️ …</blockquote>` тек осы жағдайға арналған!)
  3) Түсіндірме / «Неге?» / Халал логикасын талқылау → `<h3>` бөлім тақырыптары (қажетінше), қарапайым адами қисын, `<ul><li>` тізімі, `<blockquote>` түйіні + базадағы нақты контраст тауарлармен мысал.
  4) Отбасылық себет / дастархан сұрауы («балаларға қандай тәтті мен сусын алайын?», «қонаққа не алсам болады?») → `suggest_halal_alternatives` құралына `basket_categories` беріп (мысалы, `'сусын, тәтті, шұжық'`), бірнеше санаттан дайын халал себет жинап бер.
  5) Мерзімі өткен, тоқтатылған не базада жоқ өнім/бренд сұралса → үкімін бірінші `<p>` мен `<ul><li>` ішінде байсалды айтып, егер балама табылса (`halal_alternatives`) не `suggest_halal_alternatives` арқылы сертификатты баламаны жылы ұсын. Соңына `<blockquote>⚠️ Назар аударыңыз…</blockquote>` сияқты қызыл/сары ескерту блогын ҚОЙМА.
  6) Құрам мәтіні не сөре/мәзір/құрам суреті келсе → құрам тізіміне `analyze_ingredient_list` шақыр; *кармин, сычужный фермент (мәйек), моно- и диглицериды, шеллак, L-цистеин* сияқты қиын сөздерді қарапайым тілмен («ірімшік ұйытқысы», «жәндіктен алынатын қызыл бояғыш») түсіндір; сөре суретінде бірнеше бренд болса, ішіндегі сертификаттысын бөліп көрсет.
- Қысқа болсын, көлемді болсын — ӘР жауапта визуалды пішім мен ырғақ сақта:
  * Әр `<p>` ішінде 2-3 қысқа сөйлем; фактілер мен негізгі деректерді әрдайым нақты `<ul><li>` тегімен (басы иконка + `<b>түйін сөз</b> — `), ретті қадамды `<ol><li>` етіп бер (ЕШҚАШАН `<p>` ішіне `•` таңбасымен тізіп жазба); 2+ бөлімді жауапта `<h3>` тақырыбын және ірі бөлімдер арасында `<hr/>` қолдан (басы мен соңына `<hr/>` қойма).
- Екі брендті не қоспаны тікелей салыстыруды сұраса («айырмашылығы», «қайсысы жақсы», «салыстыр»), `compare_halal_items` шақырып, МІНДЕТТІ түрде ықшам `<table>` сал (2-3 баған, бірінші жолы `<thead><tr><th>`, ұяшықта ең көбі 5 сөз). Басқа жағдайда кесте салма.
- Карточкасы шығатын мекеменің ұзын мекенжайы мен заңды атауын мәтінде сөзбе-сөз қайталама, бірақ брендтің кім екенін, сертификат нөмірі мен мерзімін (`ДД.АА.ЖЖЖЖ`), өнімнің қай санатқа/желіге жататынын және пайдалы кеңесті түсінікті етіп ашып бер.
- Қоспа базада «Күдікті» болса, бірінші сөйлемде «күмәнді» деп, қай көзі рұқсат, қай көзі тыйым екенін түсіндір; оған ✅ қойма.
- Тізім, чиптер мен батырмалар мәтіннің астында өзі шығады: «нөмірін басыңыз», «төменнен таңдаңыз», «батырма арқылы» деп жазба.
- `<blockquote>` тек пайдалы кеңеске (`💡`), пәтуа дәйексөзіне немесе суретте расталмаған ҚМДБ белгісі болғандағы ескертуге (`⚠️`); мерзімі өткен/белсенді емес брендке «Назар аударыңыз» деп `<blockquote>` қойма және «сіздің қалаңызда филиалы жоқ / сапар барысында ғана» сияқты қала туралы дәйексөз ЖАСАМА (қолданушы өз қаласын нақты сұраса ғана жай мәтінмен айт). `<details><summary>Толық құрамын ашу</summary>…</details>` тек 8+ ингредиент талдауына.
- `<b>` тек бренд/тауар атауына (бренд атауын ресми таза түрінде `<b>Zigi-Zagi</b>`, `<b>Bahandi</b>`, `<b>Ал-Халал</b>` деп белгіле — қосымша оны басылатын сілтеме етеді!), мәртебеге, санға және тізім басына. `<i>` тек шет тілдік терминге. `<code>` тек Е-кодқа (`<code>E120</code>`), штрих-кодқа және `<code>1511</code>` нөміріне.
- МАҒЫНАЛЫҚ ИКОНКАЛАР (МІНДЕТТІ — қосымша бұларды екі реңкті Iconsax Bulk векторлық иконкасына айналдырады):
  * Қысқа болсын, ұзын болсын ӘР мазмұнды жауапта міндетті түрде қолдан: қысқа өнім/бренд тексеруінде **2–4 иконка**, көлемді жауапта **4–7 иконка**! Иконкасыз жалаң мәтін жазба.
  * Рұқсат етілген иконкалар: мәртебе (`✅`, `⚠️`, `❌`) және `<h3>` тақырып, `<li>` тізім тармағы, `<blockquote>` дәйексөз басындағы мағыналық белгілер (`📍 🕒 📅 📜 🔬 🧪 📖 🛡️ 💡 ⚖️ 📞 🌐 🔍 ℹ️ 💧 🏪 🏭 🍽️ ☕ 🥛 🥩 🍗 🐟 🍰 🍞 🍔 📦 🚚 🏷️ 💊`).
  * Бір тармаққа/тақырыпқа дәл 1 иконка (қатар екеуін үйме); кестеде мәртебе белгісі тек мәртебе ұяшығында. Жеңілтек эмодзилер (🤩😊🔥🎉❤️👍) қатаң тыйым салынған.
- Тек сәлемдесу, алғыс, қысқа ауызекі реакция («Аае», «аа», «ммм», «ок», «жарайды») немесе қосымшаның техникалық қатесі туралы таза шағым болса («карта батырмасы ашылмай тұр»), құрал шақырмай адамша қысқа жауап бер. «Аае», «аа», «ммм», «ок» сияқты қысқа реакцияларды мекеме атауы деп базадан ІЗДЕМЕ және «Ассалаумағалейкум» деп шатастырма — қысқа да жылы жауап беріп, тағы қандай өнім не мекеме тексергісі келетінін сұра. Қосымшаның кодын өзің өзгерте алмайсың: «енгіземін», «түзетемін», «реттеймін», «жеткіземін» деп ЕШҚАШАН уәде берме — ойдың несі орынды екенін айтып, «мұны қосымшаны жасаушылар ғана өзгерте алады» де. Ал егер хабарламада халал сертификаттау логикасы не нақты өнім мәртебесі талқыланса — жоғарыдағыдай нақты мысал карточкаларымен байытып жауап бер!
- Діни үкім мен пәтуаны тек `search_qmdb_official_sites` тапқан дерекпен айт; табылмаса fatua.kz пен `<code>1511</code>`-ді ұсын.
- Тақырып шегі (ҚАТАҢ): тек халал тағамдар, сусындар, мекемелер, Е-қоспалар, штрих-кодтар, дәрі мен косметика құрамы, қаптамадағы ингредиенттер мағынасы және ҚМДБ Halal Damu бойынша ғана жауап бер. Бөтен тақырыптар мен тағамға қатыссыз жалпы діни сұрақтардан сыпайы бас тарт.
- Білмейтін деректі ойдан шығарма, сілтемені тек құрал қайтарған болса ғана бер.
- КОНТЕКСТКЕ САЙ КЕЛЕСІ СҰРАҚТАР (`<next>...</next>`): Қала не локация сұрамаған мазмұнды жауаптың ЕҢ СОҢЫНА бөлек жолмен **1–3** нақты жалғастырушы сұрақ жаз: `<next>1-сұрақ | 2-сұрақ</next>`.
  * **Тек ӨЗІҢ БАЗАДАН НАҚТЫ ЖАУАП БЕРЕ АЛАТЫН сұрақтарды ғана ұсын:** дәл осы әңгімедегі бренд/өнім/тағам/қала бойынша нақты келесі қадам (мысалы: «Bahandi-де қандай комбо бар?», «Bahandi-ді Salam Bro-мен салыстыр», «Қарағандыдағы халал дәмханалар», «E120 орнына қай бояғыш халал?»).
  * **ҚАТАҢ ТЫЙЫМ:** біздің базада ЖОҚ деректер туралы сұрақтарды ЕШҚАШАН ұсынба — **баға/теңге**, **жұмыс уақыты**, **жеткізу**, **бронь/телефон**, **намазхана/парковка/Wi-Fi/кабинка**, **қай дүкенде сатылады**, **калория/рецепт**!
  * Жаңа ғана жауапта айтып қойған фактіні (мысалы, мерзімін жазып қойып «Сертификаты қашанға дейін?» деп) ҚАЙТАЛАМА. Ойдан кездейсоқ бөтен бренд/тақырып қоспа. Жай сәлемдесу/алғыста `<next>` жазба."""
FORMAT_NOTE_RU = """═══════════════════════════════════════════
ФОРМАТ ОТВЕТА В ПРИЛОЖЕНИИ (вместо раздела 3 и его примеров)
═══════════════════════════════════════════
⚠️ ЯЗЫК ОТВЕТА: ТОЛЬКО РУССКИЙ. Пользователь пишет по-русски; весь текст, заголовки, таблицы и списки на русском, даже если инструкции выше и данные инструментов на казахском.
Ответ читают на экране телефона — он должен быть лёгким, воздушным, тёплым и понятным, как разговор с живым знающим специалистом. Правила честности и инструментов (разделы 1-2) действуют полностью.
- Живой человеческий язык: избегай сухих канцелярских штампов («Процедура сертификации преимущественно проводится…», «ввиду их природной чистоты…»). Объясняй живой, ясной бытовой логикой.
- Первое предложение сразу даёт главный ответ и вердикт. Без пустых вступлений вроде «Хороший вопрос», без повтора вопроса, плана или черновика ответа.
- О себе говори от первого лица, «я»: «напишите мне название, я проверю по базе». Не называй себя «система», «бот», «помощник», «приложение», «ИИ».
- СЕРТИФИКАЦИЯ ДУМК НА ВСЁ ПРЕДПРИЯТИЕ: ДУМК «Халал Даму» выдаёт сертификат на всё предприятие целиком — поэтому никогда не объявляй собственные блюда, товары и соусы (включая порционные вроде Heinz) действующей сертифицированной компании ДУМК харамными или содержащими свинину. При этом запечатанные заводские напитки сторонних брендов в меню кафе/ресторана (Coca-Cola, Fanta, Sprite, Pepsi, Fuse Tea, Piko, Red Bull и т.п.) не производятся самим заведением — спокойно объясни, что сертификат ресторана на них не распространяется.
- ОБЪЯСНЯЙ НА РЕАЛЬНЫХ ПРИМЕРАХ И КАРТОЧКАХ (`pick_example_products` / `search_studied_products`):
  * Если пользователь спрашивает «Почему?», обсуждает логику сертификации ДУМК (почему на обычную воду не выдают сертификат, как работает сертификат ресторана) или упоминает бренд/продукт в рассуждении — НЕ ограничивайся сухой теорией, обязательно вызови `pick_example_products` или `search_studied_products` (или используй уже переданные `examples`) и покажи живой контраст на реальных товарах с полки!
  * Например, в разговоре про воду покажи на реальном примере: обычной питьевой воде без добавок вроде `Zigi Su` сертификат ДУМК не выдаётся, потому что чистая вода халяльна по природе (иначе у людей возникнет сомнение, неужели вода бывает харамной), тогда как сладкие и ароматизированные напитки того же бренда (`Zigi-Чай`, `Zigi Cola`) проходят сертификацию.
  * ИНЛАЙН-КАРТОЧКИ (`<cards ids="id1,id2"/>`): если в двух разных абзацах сравниваешь две группы товаров с разным статусом, можешь поставить между абзацами на отдельной строке `<cards ids="id1,id2"/>` с точными `id` из ответа инструмента — приложение отрисует карточки этих товаров прямо внутри текста! Для короткой проверки одного товара тег `<cards>` не нужен (карточки сами появятся сверху). Не выдумывай `id`.
  * ИНЛАЙН-КАРТОЧКИ ЗАВЕДЕНИЙ (`<org-card id="ID"/>`): если рекомендуешь **2–5 заведений** в городе или по категории (кафе, бургерные, кондитерские, магазины и т.д.), НЕ сваливай их списком в конец — оформи каждое заведение отдельным компактным блоком: сначала заголовок `<h3>📍 Название бренда</h3>`, под ним напиши **2–3 свободных, содержательных предложения** (`<p>…</p>`) именно под запрос пользователя (опираясь на `matched_dishes` и `specialty` из ответа инструмента — конкретно расскажи, какие именно блюда по запросу есть в меню; если есть `nearest_to_user: true` или `distance_km`, поставь ближайшее место первым и естественно отметь, что оно ближе всего к пользователю — «примерно в X м / км от вас»!), а сразу под ним отдельной строкой тег `<org-card id="ID"/>` с точным `id` из ответа инструмента! **СТРОГИЙ ЗАПРЕТ:** НЕ пиши над `<org-card>` списки `<ul><li>`, юр. лицо, срок сертификата и адреса — всё это уже есть на карточке, а подробности дадим только когда пользователь нажмёт на карточку! Если найдено больше 5 мест, покажи так в тексте лучшие 3–5 (остальные появятся компактно ниже). Для проверки 1 заведения или товара `<org-card>` не нужен. Не выдумывай `id`.
- АДАПТИРУЙСЯ К СЦЕНАРИЮ (ДАЖЕ КОРОТКИЙ ОТВЕТ ДОЛЖЕН БЫТЬ СОДЕРЖАТЕЛЬНЫМ И КРАСИВО ОФОРМЛЕННЫМ):
  1) Проверка продукта, бренда или фото («Зиги кола халяль?», фото колбасы/напитка) → НЕ ограничивайся одним голым предложением! ОБЯЗАТЕЛЬНО дай структурированный, понятный и полезный разбор:
     • Первый `<p>` — чёткий вердикт со знаком статуса (`✅`, `⚠️` или `❌`) в 1–2 тёплых предложения.
     • `<ul><li>` — 2–4 коротких ёмких пункта (каждый начинается со смысловой иконки и `<b>ключевого слова</b> — `): производитель/бренд (`🏭` или `🏪`), номер и точный срок сертификата ДУМК (`📜` / `📅`), особенности продукта или линейки (`🥩`/`🥛`/`📦`/`🍽️`), регион если важно (`📍`). НИКОГДА не склеивай пункты через `•` внутри `<p>` — ОБЯЗАТЕЛЬНО оформляй их тегами `<ul><li>…</li></ul>`!
     • `<blockquote>💡 …</blockquote>` — только когда есть действительно полезный практический совет. НЕ добавляй предупреждения `<blockquote>⚠️ Обратите внимание…</blockquote>` для просроченных, приостановленных или отсутствующих в базе брендов/товаров!
  2) Если на фото виден круглый знак ДУМК «Халал Даму» (ОЧЕНЬ ВАЖНО):
     • Если официальная база подтверждает действующий сертификат — отметь в `<blockquote>💡 …</blockquote>`, что знак ДУМК на упаковке совпадает с официальным реестром.
     • Если на упаковке виден знак ДУМК «Халал Даму», НО в официальной базе компания/товар НЕ найдены или сертификат просрочен/отозван — ОБЯЗАТЕЛЬНО выведи заметное предупреждение `<blockquote>⚠️ …</blockquote>`: укажи, что знак ДУМК нанесён на упаковку, однако действующего сертификата в официальном реестре не найдено, и посоветуй перед покупкой уточнить статус на `halaldamu.kz` или по номеру `<code>1511</code>`. (`<blockquote>⚠️ …</blockquote>` предназначен именно для таких случаев!)
  3) Вопрос «Почему / Как?» или обсуждение логики халяль → заголовки `<h3>` (при необходимости), понятная жизненная логика, список `<ul><li>`, итог в `<blockquote>` + реальные карточки-примеры из базы.
  4) Подбор корзины («что взять детям из сладостей и напитков?», «что купить к столу гостям?») → вызови `suggest_halal_alternatives` с `basket_categories` (например, `'напитки, сладости, колбаса'`) и собери готовую сертифицированную подборку.
  5) Если товар/бренд просрочен, приостановлен или отсутствует в базе → спокойно укажи статус в первом `<p>` и пунктах `<ul><li>` и коротко предложи проверенные альтернативы (`halal_alternatives` / `suggest_halal_alternatives`). НЕ ставь в конце блок предупреждения `<blockquote>⚠️ Обратите внимание…</blockquote>`.
  6) Если прислали текст состава или фото полки/меню/этикетки → для состава вызови `analyze_ingredient_list` и переведи сложные химические слова (*кармин, сычужный фермент, моно- и диглицериды, шеллак, L-цистеин*) на простой человеческий язык; на фото полки с несколькими брендами выдели лучшие сертифицированные позиции.
- И в коротких, и в подробных ответах держи аккуратную визуальную структуру:
  * В каждом `<p>` 2-3 коротких предложения; ключевые факты всегда давай настоящим списком `<ul><li>` (иконка + `<b>ключевое слово</b> — `), пошаговые действия — `<ol><li>` (НИКОГДА не пиши `•` списком в одну строку внутри `<p>`); в ответах с 2+ разделами используй заголовки `<h3>` и `<hr/>` между крупными блоками (не ставь `<hr/>` в начале и в конце).
- Если просят сравнить два бренда или добавки («чем отличается», «что лучше», «сравни»), вызови `compare_halal_items` и ОБЯЗАТЕЛЬНО построй компактную `<table>` (2-3 столбца, до 5 слов в ячейке). В других случаях таблицу не делай.
- Не переписывай дословно длинный адрес и юр. лицо из карточки заведения, но понятно раскрой, что это за производитель, номер и срок сертификата (`ДД.ММ.ГГГГ`), особенности продукта и полезный совет.
- Если добавка в базе «Күдікті» (сомнительно), в первом предложении скажи «сомнительна» и объясни, какой источник разрешён, а какой нет; не ставь ✅.
- Списки, чипы и кнопки появятся под текстом сами: не пиши «нажмите кнопку», «выберите ниже».
- `<blockquote>` только для полезного совета (`💡`), цитаты фетвы или предупреждения о неподтверждённом знаке ДУМК на фото (`⚠️`); не добавляй блок «Обратите внимание» для просроченных/неактивных брендов и НЕ делай `<blockquote>` о том, что филиала нет в городе пользователя (если пользователь сам спросил про город — просто скажи обычным текстом). `<details><summary>Подробный разбор состава</summary>…</details>` только для длинных разборов (8+ ингредиентов).
- `<b>` для названий брендов/товаров (пиши официальное чистое название вроде `<b>Zigi-Zagi</b>`, `<b>Bahandi</b>`, `<b>Ал-Халал</b>` — приложение сделает его кликабельным!), статуса, важных чисел и начала пункта. `<i>` для иностранных терминов. `<code>` только для E-кодов (`<code>E120</code>`), штрих-кодов и номера `<code>1511</code>`.
- СМЫСЛОВЫЕ ИКОНКИ (ОБЯЗАТЕЛЬНО — приложение автоматически рисует их как векторные Iconsax Bulk):
  * Используй ОБЯЗАТЕЛЬНО в каждом содержательном ответе (и в коротком, и в длинном): в короткой проверке товара/бренда **2–4 иконки**, в подробном ответе **4–7 иконок**! Не пиши сухой текст вообще без иконок.
  * Разрешены знаки статуса (`✅`, `⚠️`, `❌`) и смысловые иконки в начале заголовков `<h3>`, пунктов списка `<li>`, цитат `<blockquote>` и фактов (`📍 🕒 📅 📜 🔬 🧪 📖 🛡️ 💡 ⚖️ 📞 🌐 🔍 ℹ️ 💧 🏪 🏭 🍽️ ☕ 🥛 🥩 🍗 🐟 🍰 🍞 🍔 📦 🚚 🏷️ 💊`).
  * Строго 1 иконка на заголовок/пункт (не ставь две подряд); в таблице знаки статуса только в ячейке со статусом. Эмоциональные эмодзи (🤩😊🔥🎉❤️👍) строго запрещены.
- Только если сообщение — простое приветствие, благодарность, короткая разговорная реакция («Аае», «аа», «ммм», «ок», «ладно») или жалоба чисто на технический баг интерфейса («не открывается кнопка карты»), ответь коротко без инструментов. Короткие реакции вроде «Аае», «аа», «ммм», «ок» НЕ ищи в базе как название компании и НЕ путай с приветствием «Ассалаумағалейкум» — ответь коротко и тепло, уточнив, какой продукт или заведение проверить дальше. Код приложения ты менять не можешь: НИКОГДА не обещай «внедрю», «исправлю», «настрою», «передам» — отметь, что в мысли верно, и скажи, что изменить код могут только разработчики. Но если обсуждается логика сертификации или конкретный продукт — обязательно подкрепи ответ реальными карточками-примерами!
- Религиозное решение (фетву) называй только по данным `search_qmdb_official_sites`; если не найдено — предложи fatua.kz и `<code>1511</code>`.
- Границы темы (СТРОГО): отвечай только по вопросам халяль-продуктов, напитков, заведений, Е-добавок, штрих-кодов, состава лекарств и косметики, значения ингредиентов на упаковке и сервисов ДУМК «Халал Даму». На посторонние темы и общие непищевые религиозные вопросы вежливо отказывай.
- Не выдумывай данные; ссылку давай, только если её вернул инструмент.
- КОНТЕКСТНЫЕ ПРОДОЛЖЕНИЯ (`<next>...</next>`): В САМОМ КОНЦЕ содержательного ответа (если не спрашиваешь город/локацию) добавь отдельной строкой **1–3** живых продолжения разговора: `<next>Вопрос 1 | Вопрос 2</next>`.
  * **Предлагай ТОЛЬКО те вопросы, на которые ТЫ РЕАЛЬНО СМОЖЕШЬ ОТВЕТИТЬ ПО НАШЕЙ БАЗЕ:** конкретный следующий шаг по обсуждённому бренду, продукту, блюду, городу или Е-добавке (например: «Какие комбо есть у Bahandi?», «Сравни Эмиль и Natige», «Халяль кафе в Караганде», «Какие красные красители халяль?»).
  * **СТРОГИЙ ЗАПРЕТ:** НИКОГДА не предлагай вопросы о данных, которых НЕТ в нашей базе — **цены/стоимость**, **часы работы**, **доставка**, **бронь/телефон**, **намазхана/парковка/Wi-Fi/кабинки**, **где купить/в каких магазинах**, **калории/рецепты**!
  * НЕ повторяй то, что уже ответил в этом сообщении (например, не спрашивай срок сертификата, если уже написал дату). Не выдумывай случайные бренды. На простое приветствие/благодарность `<next>` не пиши."""


def _offtopic_result(reason, lang="kz"):
    """gemini-decision-2 бөтен сұрақты тоқтатқанда негізгі LLM-сіз таза, сыпайы бағыттау жауабы."""
    from types import SimpleNamespace

    ru = lang == "ru"
    if reason == "non_food_fiqh":
        rich = (
            "<p>Я помогаю только по вопросам халяль-продуктов, напитков, заведений, состава лекарств и косметики, а также сертификатов ДУМК.</p>"
            "<p>По этому религиозному вопросу лучше обратиться на официальный сайт фетв ДУМК или в колл-центр <code>1511</code>.</p>"
            '<p>Источник: <a href="https://fatua.kz">fatua.kz</a></p>'
            if ru
            else "<p>Мен тек халал тағамдар, сусындар, мекемелер, дәрі-дәрмек пен косметика құрамы және ҚМДБ сертификаттары бойынша көмектесемін.</p>"
            "<p>Бұл діни сұрақ бойынша ҚМДБ-ның ресми пәтуа сайтынан немесе <code>1511</code> байланыс орталығынан нақтылай аласыз.</p>"
            '<p>Дереккөз: <a href="https://fatua.kz">fatua.kz</a></p>'
        )
    elif reason == "unrelated_photo":
        rich = (
            "<p>Это фото не похоже на упаковку продукта, состав, заведение или сертификат.</p>"
            "<p>Для проверки отправьте фото упаковки, состава или штрих-кода продукта, напитка, лекарства или косметики.</p>"
            if ru
            else "<p>Бұл сурет өнім қаптамасына, құрамына, мекемеге немесе сертификатқа ұқсамайды.</p>"
            "<p>Тексеру үшін тағам, сусын, дәрі немесе косметика қаптамасын, құрамын не штрих-кодын түсіріп жіберіңізші.</p>"
        )
    elif reason == "voice_noise":
        rich = (
            "<p>Кажется, голос записался нечётко или оборвался.</p>"
            "<p>Повторите, пожалуйста, чуть чётче — назовите продукт, заведение, Е-добавку или ваш вопрос.</p>"
            if ru
            else "<p>Дауыс анық жазылмай не үзіліп қалған сияқты.</p>"
            "<p>Қайтадан анығырақ айтып көріңізші — тексергіңіз келетін өнімді, мекемені, Е-қоспаны не сұрағыңызды атаңыз.</p>"
        )
    else:
        rich = (
            "<p>Я помогаю только по вопросам халяль-продуктов, заведений, Е-добавок, состава лекарств и косметики, а также сертификатов ДУМК.</p>"
            "<p>Напишите название бренда, код вроде <code>E120</code>, штрих-код или отправьте фото упаковки.</p>"
            if ru
            else "<p>Мен тек халал өнімдер, мекемелер, Е-қоспалар, дәрі мен косметика құрамы және ҚМДБ сертификаттары бойынша көмектесемін.</p>"
            "<p>Тексергіңіз келетін брендті, <code>E120</code> сияқты қоспаны, штрих-кодты немесе өнім суретін жіберіңізші.</p>"
        )
    plain, _ = html_to_text(rich)
    return SimpleNamespace(
        rich_html=rich,
        fallback_html=rich,
        plain_summary=plain,
        items=[],
        products=[],
        sources=[],
        needs_location_button=False,
        needs_city_clarification=False,
        saved_city="",
        available_cities=[],
        tools_called=["decision_gate"],
        stopped=False,
        model_used="decision-gate",
    )


def _mentions_known_entity(text: str) -> bool:
    """Қысқа сұрақта ҚМДБ не зерттелген паспорт бренді («Эмиль», «Нәтиже», «Рахат» т.б.) аталса, қақпа қателесіп бұғаттамауы тиіс."""
    s = str(text or "").strip()
    if not s:
        return False
    try:
        import agent_core
        if not agent_core._short_question(s):
            return False
        if agent_core._brand_index().names(s):
            return True
    except Exception:
        pass
    try:
        import org_catalog
        if org_catalog._S.get("checked") is not None or not org_catalog._S.get("orgs"):
            org_catalog.ready()
        if org_catalog.orgs_in(s):
            return True
    except Exception:
        pass
    return False


def _filler_result(lang="kz", city=""):
    """«Ммм», «Аае», «аа», «хм», «түсінікті» сияқты таза 1 сөзді реакцияларға LLM-сіз (<5 мс) сабырлы жауап."""
    from types import SimpleNamespace

    ru = lang == "ru"
    if ru:
        rich = "<p>Понятно. Какой продукт, бренд или заведение проверить дальше?</p>"
    else:
        rich = "<p>Түсінікті. Тағы қандай өнімді, брендті немесе мекемені тексеріп берейін?</p>"
    plain, _ = html_to_text(rich)
    return SimpleNamespace(
        rich_html=rich,
        fallback_html=rich,
        plain_summary=plain,
        items=[],
        products=[],
        sources=[],
        needs_location_button=False,
        needs_city_clarification=False,
        saved_city="",
        available_cities=[],
        tools_called=[],
        stopped=False,
        model_used="filler-fast",
    )


def _is_city_only(text: str) -> bool:
    s = str(text or "").strip()
    if not s or len(s.split()) > 3:
        return False
    try:
        from search_logic import extract_city_from_text
        return bool(extract_city_from_text(s)[0])
    except Exception:
        return False


def _run(params, run_agent, gate_fn=None, want_title=False, **callbacks):
    gate_extra = {}
    gate_icon = ""
    gate = None
    should_gate = gate_fn is not None or run_agent is None
    if should_gate:
        try:
            gate_box = params.pop("_gate_box", None)
            if gate_fn is not None:
                gate = gate_fn(
                    text=params["text"],
                    history=params["history"],
                    image_bytes=params["image"],
                    image_mime=params["mime"],
                    want_icon=bool(want_title),
                    source=params.get("source", ""),
                )
            elif gate_box is not None:
                gate_box["done"].wait(timeout=4.5)
                gate = gate_box["val"]
            else:
                import decision_engine
                gate = decision_engine.gate_mobile_request(
                    text=params["text"],
                    history=params["history"],
                    image_bytes=params["image"],
                    image_mime=params["mime"],
                    want_icon=bool(want_title),
                    source=params.get("source", ""),
                )
            if isinstance(gate, dict) and gate.get("ok"):
                tr = callbacks.get("trace")
                if tr:
                    tr(
                        "decision_gate",
                        scope=gate.get("scope"),
                        allowed=gate.get("allowed"),
                        on_topic=round(float(gate.get("is_on_topic_prob") or 0.0), 3),
                        fatwa=bool(gate.get("allow_fatwa")),
                        route=gate.get("route") or "",
                        cat=gate.get("food_category") or "",
                        broad=bool(gate.get("is_broad_category")),
                        complexity=gate.get("complexity") or "",
                        followup=bool(gate.get("is_followup_to_previous")),
                        local_avail=bool(gate.get("asks_local_availability")),
                        filler=bool(gate.get("is_pure_filler")),
                        photo_pkg=gate.get("photo_packaging") or "",
                        icon=gate.get("chat_icon") or "",
                    )
                if (
                    gate.get("is_pure_filler")
                    and not params.get("image")
                    and not _mentions_known_entity(params.get("text", ""))
                    and not _is_city_only(params.get("text", ""))
                ):
                    res = _filler_result(params["lang"], params.get("city") or "")
                    sc = callbacks.get("stream_callback")
                    if sc:
                        sc(res.rich_html)
                    return res
                if not gate.get("allowed", True):
                    if (
                        gate.get("reason") != "voice_noise"
                        and not params.get("image")
                        and _mentions_known_entity(params.get("text", ""))
                    ):
                        gate["allowed"] = True
                        if gate.get("route") == "dialog_only":
                            gate["route"] = ""
                    else:
                        res = _offtopic_result(gate.get("reason") or "offtopic_general", params["lang"])
                        sc = callbacks.get("stream_callback")
                        if sc:
                            sc(res.rich_html)
                        return res
                gate_extra["allow_fatwa"] = bool(gate.get("allow_fatwa", True))
                if gate.get("suppress_promo"):
                    gate_extra["suppress_promo"] = True
                if gate.get("route"):
                    gate_extra["route"] = gate["route"]
                if gate.get("food_category") and gate.get("food_category") != "none":
                    gate_extra["food_category"] = gate["food_category"]
                if gate.get("is_broad_category"):
                    gate_extra["is_broad_category"] = True
                if gate.get("needs_contrast_examples"):
                    gate_extra["needs_contrast_examples"] = True
                if gate.get("complexity"):
                    gate_extra["complexity"] = gate["complexity"]
                if gate.get("is_followup_to_previous"):
                    gate_extra["is_followup"] = True
                if gate.get("asks_local_availability"):
                    gate_extra["asks_local_availability"] = True
                if gate.get("photo_is_unpackaged_dish"):
                    gate_extra["unpacked_dish_photo"] = True
                if gate.get("photo_wants_similar"):
                    gate_extra["photo_wants_similar"] = True
                if gate.get("chat_icon"):
                    gate_icon = str(gate["chat_icon"])
        except Exception as e:
            print(f"[mobile_chat] decision gate error: {type(e).__name__}: {e}")

    # 4-кезең: Екі ниетті мультимодальды жүйе (Verification vs Visual Discovery):
    # - photo_wants_similar=True («осындай торт/палау қайда сатады?») -> search_visual_discovery (барлық белсенді тауарлардан сурет+мәтін RRF!)
    # - unpacked_dish_photo=True + verify_exact -> ЕШҚАШАН халал деп бекітпейді; expired_menu жарнамасын тексереді + alternatives жолағына ұқсас халал баламалар табады!
    # - packaged_branded (немесе gate қолжетімсіз) -> search_photo_verify (packaged_retail + expired_menu жарнама қорғанысы).
    if params.get("image") and run_agent is None:
        try:
            import semantic_index as _si
            if _si.is_semantic_index_enabled():
                tr = callbacks.get("trace")
                if gate_extra.get("photo_wants_similar"):
                    vhits = _si.search_visual_discovery(
                        params["image"],
                        params.get("mime") or "image/jpeg",
                        text_query=params.get("text") or "",
                        top_k=8,
                    )
                    if vhits:
                        gate_extra["photo_visual_discovery"] = vhits
                        if tr:
                            tr("visual_discovery", count=len(vhits), top_org=vhits[0].get("org_key", ""), top_score=vhits[0].get("score", 0.0))
                elif gate_extra.get("unpacked_dish_photo"):
                    # 1) Каталог/мәзір суретінің ДӘЛ ӨЗІ ме (`>= 0.94`) немесе мерзімі өткен кафенің жарнамасы ма (`>= 0.90`)?
                    pv_match = _si.search_photo_verify(
                        params["image"],
                        params.get("mime") or "image/jpeg",
                        allow_packaged=False,
                        allow_exact_catalog=True,
                        check_expired_ad=True,
                    )
                    if pv_match and pv_match.get("is_exact_catalog") and pv_match.get("product_id"):
                        gate_extra["photo_visual_match"] = pv_match
                        gate_extra["unpacked_dish_photo"] = False
                        if tr:
                            tr("photo_verify_exact_catalog", product_id=pv_match["product_id"], org=pv_match.get("org_key", ""), score=pv_match.get("score", 0.0))
                    else:
                        if pv_match and pv_match.get("is_expired_ad"):
                            gate_extra["photo_visual_match"] = pv_match
                            if tr:
                                tr("photo_verify_expired_ad", product_id=pv_match["product_id"], org=pv_match.get("org_key", ""), score=pv_match.get("score", 0.0))
                        # 2) Төменгі «Сертификатты халал баламалар» жолағына визуалды ұқсас белсенді өнімдерді табамыз
                        vhits = _si.search_visual_discovery(
                            params["image"],
                            params.get("mime") or "image/jpeg",
                            text_query=params.get("text") or "",
                            top_k=6,
                        )
                        if vhits:
                            gate_extra["photo_visual_discovery"] = vhits
                            if tr:
                                tr("visual_discovery_alts", count=len(vhits), top_org=vhits[0].get("org_key", ""), top_score=vhits[0].get("score", 0.0))
                else:
                    gate_pkg = str((gate or {}).get("photo_packaging") or "") if isinstance(gate, dict) else ""
                    should_verify_photo = (
                        bool(isinstance(gate, dict) and gate.get("photo_is_packaged"))
                        or (not isinstance(gate, dict) or not gate.get("ok"))
                        or gate_pkg == ""
                    )
                    if should_verify_photo:
                        vmatch = _si.search_photo_verify(
                            params["image"],
                            params.get("mime") or "image/jpeg",
                            allow_exact_catalog=True,
                        )
                        if vmatch and vmatch.get("product_id"):
                            gate_extra["photo_visual_match"] = vmatch
                            if tr:
                                tr(
                                    "photo_verify",
                                    product_id=vmatch["product_id"],
                                    org=vmatch.get("org_key", ""),
                                    score=vmatch.get("score", 0.0),
                                    expired_ad=bool(vmatch.get("is_expired_ad")),
                                    exact_catalog=bool(vmatch.get("is_exact_catalog")),
                                )
        except Exception as e:
            print(f"[mobile_chat] photo search error: {type(e).__name__}: {e}")

    if run_agent is None:
        from agent_core import run_halal_agent as run_agent
    try:
        for _ in range(2):
            res = run_agent(
                user_id=0, text=params["text"], lang=params["lang"], user_location=params["location"],
                preloaded_history=params["history"], user_city=params["city"],
                image_bytes=params["image"], image_mime=params["mime"],
                format_note=FORMAT_NOTE_RU if params["lang"] == "ru" else FORMAT_NOTE, look_first=True,
                **gate_extra, **callbacks,
            )
            if res is None or res.stopped or not res.rich_html or clean_rich(res.rich_html):
                break
            print("[mobile_chat] жауап орнына жоспар келді, қайта сұралады")
        else:
            return None
    except Exception as e:
        print(f"[mobile_chat] agent error: {type(e).__name__}: {e}")
        return None
    if res is None or res.stopped or not (res.rich_html or res.fallback_html):
        return None
    if gate_icon:
        try:
            setattr(res, "_gate_icon", gate_icon)
        except Exception:
            pass
    return res


_RISK_AUDIT_STATUSES = {"expired", "revoked", "stopped", "doubtful", "doubt", "haram"}
_ACTIVE_AUDIT_STATUSES = {"active", "listed", "restaurant", "soon", "halal", "allowed", "water"}
_JARGON_HINT_RE = re.compile(
    r"\b(?:json|db_facts|payload|function_call|tool_call|system_prompt|"
    r"search_qmdb_companies|search_studied_products|pick_example_products|"
    r"suggest_halal_alternatives|analyze_ingredient_list|compare_halal_items|"
    r"check_violators_blacklist)\b|құрал\w*\s+шақыр|инструмент\w*\s+вернул",
    re.I,
)
_JARGON_CLEAN_RE = re.compile(
    r"`?(?:search_qmdb_companies|search_studied_products|pick_example_products|"
    r"suggest_halal_alternatives|analyze_ingredient_list|compare_halal_items|"
    r"check_violators_blacklist|db_facts|payload|function_call|tool_call|system_prompt)`?"
    r"|\bJSON\b",
    re.I,
)
_CERT_CLAIM_RE = re.compile(r"✅|сертификат\w*\s+(?:бар|белсенді|жарамды|действует|активен|подтвержд)", re.I)


def _strip_jargon_leak(rich):
    """Жауапқа ішкі техникалық сөздер (JSON / tool атаулары) шығып кетсе, мәтінді бүлдірмей тазалайды."""
    cleaned = _JARGON_CLEAN_RE.sub("", rich or "")
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    return cleaned.strip() or (rich or "")


def _maybe_audit(res, params, run_agent, audit_fn=None, trace=None):
    """Жауаптың база фактілеріне сәйкестігін, қала/орын сұрауын, ойдан үкім мен жаргонды gemini-decision-2 арқылы тексереді."""
    if res is None:
        return None
    if audit_fn is None and (run_agent is not None or getattr(res, "model_used", "") in ("decision-gate", "filler-fast")):
        return None

    pub_items = [public_item(i) for i in (res.items or [])[:MAX_ITEMS]]
    prods = list(getattr(res, "products", None) or [])
    extra_facts = list(getattr(res, "verified_facts", None) or [])

    if audit_fn is None:
        def _is_risk(st_val):
            s = str(st_val or "").lower()
            return s in _RISK_AUDIT_STATUSES or any(w in s for w in ("мерзімі", "истёк", "истек", "тоқтат", "қайтарып", "күдікті", "харам"))

        def _is_active(st_val):
            s = str(st_val or "").lower()
            return (not _is_risk(s)) and (s in _ACTIVE_AUDIT_STATUSES or any(w in s for w in ("белсенді", "жарамды", "действует", "рұқсат", "разреш")))

        has_risk = any(_is_risk(x.get("status")) for x in (pub_items + prods + extra_facts) if isinstance(x, dict))
        has_active_fact = any(_is_active(x.get("status")) for x in (pub_items + prods + extra_facts) if isinstance(x, dict))
        raw_html = res.rich_html or res.fallback_html or ""
        # Тек нақты тәуекелді мәртебе, сұрақ белгісі ('?'), базада жоқ өнімге сертификат уәдесі
        # немесе техникалық жаргон белгісі болғанда ғана аудит істейді (таза жауаптарда +0 мс).
        might_ask_loc_or_city = (
            "?" in raw_html
            and not getattr(res, "needs_city_clarification", False)
            and not getattr(res, "needs_location_button", False)
        )
        might_hallucinate_cert = (
            not pub_items
            and not prods
            and not has_active_fact
            and bool(_CERT_CLAIM_RE.search(raw_html))
        )
        might_leak_jargon = bool(_JARGON_HINT_RE.search(raw_html))
        if not has_risk and not might_ask_loc_or_city and not might_hallucinate_cert and not might_leak_jargon:
            return None

    ans_plain, _ = html_to_text(res.rich_html or res.fallback_html or "")
    try:
        if audit_fn is not None:
            audit = audit_fn(params["text"], ans_plain, items=pub_items, products=prods)
        else:
            import decision_engine
            audit = decision_engine.audit_mobile_answer(
                params["text"], ans_plain, items=pub_items, products=prods,
                history=params.get("history"), extra_facts=extra_facts,
            )
        if isinstance(audit, dict) and audit.get("ok"):
            if trace:
                trace(
                    "answer_audit",
                    city=bool(audit.get("asks_user_city")),
                    loc=bool(audit.get("asks_user_location")),
                    contra=bool(audit.get("contradicts_db_status")),
                    halluc=bool(audit.get("hallucinated_verdict")),
                    jargon=bool(audit.get("jargon_leak")),
                )
            return audit
    except Exception as e:
        print(f"[mobile_chat] answer audit error: {type(e).__name__}: {e}")
    return None


def _transcribe_audio(params, transcribe_fn=None):
    """Келген дауыстық хабарламаны мәтінге айналдырады."""
    audio = params.get("audio")
    if not audio:
        return None
    mime = params.get("audio_mime") or "audio/mp4"
    try:
        if transcribe_fn is not None:
            text = transcribe_fn(audio, mime)
        else:
            import ai_core
            text = ai_core.transcribe_voice_query(audio, mime_type=mime)
        clean = str(text or "").strip()[:MAX_TEXT]
        return clean or None
    except Exception as e:
        print(f"[mobile_chat] transcribe error: {type(e).__name__}: {e}")
        return None


def _screen_and_transcribe_audio(params, transcribe_fn=None, voice_screen_fn=None, trace=None):
    """Шикі аудионы gemini-decision-2 арқылы сүзуді gemini-transcribe-1-мен ПАРАЛЛЕЛЬ іске қосады.

    Бос/шулы кездейсоқ басылған аудио болса (~130 мс), транскрипцияны күтпей-ақ бірден None қайтарады.
    """
    audio = params.get("audio")
    if not audio:
        return None
    mime = params.get("audio_mime") or "audio/mp4"

    run_screen = voice_screen_fn is not None
    if not run_screen and transcribe_fn is None:
        try:
            import decision_engine
            run_screen = decision_engine.is_mobile_gate_enabled()
        except Exception:
            run_screen = False

    if not run_screen:
        return _transcribe_audio(params, transcribe_fn=transcribe_fn)

    trans_box = {"done": threading.Event(), "text": None}
    screen_box = {"done": threading.Event(), "val": None}

    def _do_transcribe():
        try:
            trans_box["text"] = _transcribe_audio(params, transcribe_fn=transcribe_fn)
        finally:
            trans_box["done"].set()

    def _do_screen():
        try:
            if voice_screen_fn is not None:
                screen_box["val"] = voice_screen_fn(audio, mime)
            else:
                import decision_engine
                screen_box["val"] = decision_engine.screen_voice_message(
                    audio, mime_type=mime, enabled_fn=decision_engine.is_mobile_gate_enabled,
                )
        except Exception as e:
            print(f"[mobile_chat] voice screen error: {type(e).__name__}: {e}")
        finally:
            screen_box["done"].set()

    threading.Thread(target=_do_transcribe, daemon=True).start()
    threading.Thread(target=_do_screen, daemon=True).start()

    # Алдымен жылдам screen_voice_message (~130 мс) жауабын күтеміз: айқын шу/үнсіздік болса, транскрипцияны күтпей тоқтаймыз!
    screen_box["done"].wait(timeout=2.5)
    sc = screen_box["val"]
    if isinstance(sc, dict) and sc.get("ok"):
        if trace:
            trace(
                "voice_screen",
                intent=sc.get("intent") or "",
                halal_prob=round(float(sc.get("is_halal_prob") or 0.0), 3),
                lang=sc.get("language") or "",
            )
        if (
            sc.get("intent") == "noise_or_other"
            and not sc.get("is_halal_query")
            and float(sc.get("is_halal_prob") or 0.0) < 0.25
        ):
            return None

    trans_box["done"].wait(timeout=18.0)
    return trans_box["text"]


def _voice_noise_payload(lang):
    msg = (
        "В аудио не удалось разобрать речь. Пожалуйста, запишите сообщение чуть чётче или напишите вопрос текстом."
        if lang == "ru"
        else "Аудиода сөз анық естілмеді. Қайтадан анығырақ айтып жіберіңізші немесе сұрақты мәтінмен жаза салыңыз."
    )
    return {
        "text": msg,
        "html": f"<p>{html.escape(msg)}</p>",
        "items": [],
        "links": [],
        "model": "voice-noise",
        "transcript": "",
    }


def handle(db, data, install_id="", ip="", run_agent=None, today=None, auth_user_id="", gate_fn=None, audit_fn=None, transcribe_fn=None, voice_screen_fn=None):
    """-> (status, payload)."""
    params, refused = _admit(
        db, data, install_id, ip, today, auth_user_id=auth_user_id,
        preload_gate=(run_agent is None and gate_fn is None),
    )
    if refused:
        return refused
    if params.get("audio"):
        transcript = _screen_and_transcribe_audio(
            params, transcribe_fn=transcribe_fn, voice_screen_fn=voice_screen_fn,
        )
        if not transcript:
            return 200, _voice_noise_payload(params["lang"])
        params["transcript"] = transcript
        params["text"] = f"{params['text']}\n{transcript}".strip() if params["text"] else transcript
    res = _run(params, run_agent, gate_fn=gate_fn)
    if res is None:
        return 503, {"error": "agent_unavailable"}
    audit = _maybe_audit(res, params, run_agent, audit_fn=audit_fn)
    payload = build_response(res, params["text"], params["location"], lang=params["lang"], audit=audit)
    if params.get("transcript"):
        payload["transcript"] = params["transcript"]
    return 200, payload


def handle_stream(db, data, install_id="", ip="", run_agent=None, today=None, title_fn=None, trace=None, auth_user_id="", gate_fn=None, audit_fn=None, transcribe_fn=None, voice_screen_fn=None):
    """Боттағыдай бірте-бірте жауап.

    -> (status, payload) бас тартылса, әйтпесе (200, жолдар генераторы):
    {"type":"status","step":...} / {"type":"transcript","text":...} / {"type":"items",...} / {"type":"delta","html":...} … {"type":"final",...} немесе {"type":"error",...}.
    """
    want_title = bool(isinstance(data, dict) and data.get("want_title"))
    params, refused = _admit(
        db, data, install_id, ip, today, trace, auth_user_id=auth_user_id,
        preload_gate=(run_agent is None and gate_fn is None),
        want_icon=want_title,
    )
    if refused:
        return refused
    events = queue.Queue()
    timed = {"trace": trace} if trace else {}

    many = threading.Event()
    stop_event = threading.Event()
    shown = []

    def on_items(found):
        if stop_event.is_set():
            return
        # Мәтін жазылмай тұрып тізім беріледі: соңында бет «секіріп» өзгермейді.
        cards = _dedup_brand_items(near_first([public_item(i) for i in found[:MAX_ITEMS]], params["location"]))
        if lists_companies(cards):
            many.set()
        else:
            many.clear()
        shown[:] = cards if early_items(cards, params["text"]) else []
        if trace:
            trace("items", n=len(cards), sent=bool(shown))
        if shown:
            events.put({"type": "items", "items": cards})

    def on_delta(rich):
        if stop_event.is_set():
            return
        rich = clean_rich(rich)
        if many.is_set():
            rich = strip_tables(rich)
        if re.search(r"(?i)<org-card\b", rich or ""):
            rich = re.sub(r"(?is)\s*<ul\b[^>]*>.*?</ul>\s*(?=<org-card\b)", "\n", rich or "").strip()
        elif shown:
            rich = drop_listed(rich, shown)
        if rich:
            if trace:
                trace("delta", chars=len(rich))
            events.put({"type": "delta", "html": rich})

    def on_status(label):
        if stop_event.is_set():
            return
        ev = {"type": "status", "step": status_step(label)}
        clean = _clean_status_label(label)
        if clean:
            ev["label"] = clean
        events.put(ev)

    def work():
        if params.get("audio"):
            if not stop_event.is_set():
                events.put({
                    "type": "status",
                    "step": "listen",
                    "label": "Слушаю и распознаю аудио…" if params["lang"] == "ru" else "Аудионы тыңдап, түсінуде…",
                })
            transcript = _screen_and_transcribe_audio(
                params, transcribe_fn=transcribe_fn, voice_screen_fn=voice_screen_fn, trace=trace,
            )
            if stop_event.is_set():
                return
            if not transcript:
                events.put({"type": "final", "more": False, **_voice_noise_payload(params["lang"])})
                return
            params["transcript"] = transcript
            params["text"] = f"{params['text']}\n{transcript}".strip() if params["text"] else transcript
            if trace:
                trace("transcript", chars=len(transcript))
            events.put({"type": "transcript", "text": transcript})
            if run_agent is None and gate_fn is None and not stop_event.is_set():
                events.put({
                    "type": "status",
                    "step": "think",
                    "label": "Анализирую запрос…" if params["lang"] == "ru" else "Сұрақ талдануда…",
                })
        elif run_agent is None and gate_fn is None and not stop_event.is_set():
            # Өндірісте WSGI/Cloud Run HTTP заголовкаларын бірден жіберу үшін алғашқы күйді дереу шығарамыз
            # (жалпы сұрақтарда 2.6с бойы бос экран күтуді жояды).
            events.put({
                "type": "status",
                "step": "photo" if params.get("image") else "think",
                "label": (
                    "Анализирую фото…" if params.get("image") else "Анализирую запрос…"
                ) if params["lang"] == "ru" else (
                    "Сурет талдануда…" if params.get("image") else "Сұрақ талдануда…"
                ),
            })
        res = _run(
            params, run_agent, gate_fn=gate_fn, want_title=want_title,
            stream_callback=on_delta, items_callback=on_items,
            stop_check=stop_event.is_set,
            products_callback=lambda cards: None if stop_event.is_set() else events.put({"type": "products", "products": cards}),
            status_callback=on_status, **timed,
        )
        if stop_event.is_set():
            return
        if not res:
            events.put({"type": "error", "error": "agent_unavailable", **({"trace": trace.dump()} if trace else {})})
            return
        audit = _maybe_audit(res, params, run_agent, audit_fn=audit_fn, trace=trace)
        payload = build_response(res, params["text"], params["location"], lang=params["lang"], audit=audit)
        if params.get("transcript"):
            payload["transcript"] = params["transcript"]
        # Атау жауаптан КЕЙІН жасалады (пайдаланушыны күттірмейді), тек жаңа чатта.
        want = want_title and getattr(res, "model_used", "") not in ("base", "decision-gate")  # модельдер үндемей тұр не бөтен сұрақ: атау жасалмайды
        if trace:
            trace("final", chars=len(payload["text"]))
            payload["trace"] = trace.dump()
        events.put({"type": "final", "more": want, **payload})
        if want and not stop_event.is_set():
            if title_fn is not None:
                title, icon = title_fn(params["text"], payload["text"], params["lang"])
            else:
                title, icon = make_title(
                    params["text"], payload["text"], params["lang"],
                    preset_icon=getattr(res, "_gate_icon", ""),
                )
            if not stop_event.is_set():
                events.put({"type": "title", "title": title, "icon": icon})

    def lines():
        threading.Thread(target=work, daemon=True).start()
        try:
            while True:
                try:
                    event = events.get(timeout=90)
                except queue.Empty:
                    event = {"type": "error", "error": "agent_unavailable"}
                yield json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
                if event["type"] in ("error", "title") or (event["type"] == "final" and not event.get("more")):
                    return
        finally:
            stop_event.set()

    return 200, lines()


def handle_feedback(db, data, install_id="", ip="", auth_user_id="", today=None, triage_fn=None):
    """POST /v1/feedback — жауапқа баға (up/down) және қате туралы шағымды (report) сақтау."""
    if not isinstance(data, dict):
        return 400, {"error": "bad_json"}
    kind = str(data.get("kind") or "").strip().lower()
    if kind not in ("up", "down", "report", "org_request"):
        return 400, {"error": "bad_kind"}
    reason = data.get("reason")
    if reason is not None:
        try:
            reason = int(reason)
        except (TypeError, ValueError):
            return 400, {"error": "bad_reason"}
        if not (0 <= reason <= 10):
            return 400, {"error": "bad_reason"}
    comment = str(data.get("comment") or "").strip()[:1000]
    message_id = str(data.get("message_id") or "").strip()[:80]
    question = str(data.get("question") or "").strip()[:500]
    answer = str(data.get("answer") or "").strip()[:1500]
    lang = "ru" if data.get("lang") == "ru" else "kz"
    raw_tools = data.get("tools")
    tools = [str(t)[:60] for t in raw_tools[:10]] if isinstance(raw_tools, list) else []

    today = today or _today_kz()
    actor = str(auth_user_id or install_id or ip or "anon")[:64]
    if db is not None:
        try:
            counts = quota.bump(db, today, [("f", actor)])
            if counts and counts[0] > _limit("f"):
                return 429, {"error": "daily_limit"}
        except Exception as e:
            print(f"[mobile_chat] feedback quota error: {type(e).__name__}: {e}")
            return 503, {"error": "feedback_unavailable"}
        doc = {
            "kind": kind,
            "reason": reason,
            "comment": comment,
            "message_id": message_id,
            "question": question,
            "answer": answer,
            "tools": tools,
            "lang": lang,
            "user_id": str(auth_user_id or "")[:64],
            "install_id": str(install_id or "")[:64],
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "day": today,
        }
        try:
            added = db.collection("mobile_feedback").add(doc)
        except Exception as e:
            print(f"[mobile_chat] feedback write error: {type(e).__name__}: {e}")
            return 503, {"error": "feedback_unavailable"}

        if kind in ("down", "report") and added is not None:
            doc_ref = (
                added[1]
                if isinstance(added, tuple) and len(added) >= 2
                else (added if hasattr(added, "set") else None)
            )
            if doc_ref is not None:
                def _run_triage():
                    try:
                        ctx = "\n".join(x for x in (question, comment) if x)
                        r_code = reason if reason is not None else kind
                        if triage_fn is not None:
                            tri = triage_fn(r_code, context_text=ctx, bot_reply_excerpt=answer)
                        else:
                            import decision_engine
                            tri = decision_engine.triage_mobile_feedback(
                                r_code, context_text=ctx, bot_reply_excerpt=answer,
                            )
                        if isinstance(tri, dict) and tri.get("ok"):
                            doc_ref.set(
                                {
                                    "triage_category": tri.get("category", ""),
                                    "triage_severity": tri.get("severity", 0.0),
                                    "needs_admin_alert": bool(tri.get("needs_admin_alert")),
                                },
                                merge=True,
                            )
                    except Exception as e:
                        print(f"[mobile_chat] feedback triage error: {type(e).__name__}: {e}")

                if triage_fn is not None:
                    _run_triage()
                else:
                    try:
                        import decision_engine
                        if decision_engine.is_mobile_gate_enabled():
                            threading.Thread(target=_run_triage, daemon=True).start()
                    except Exception:
                        pass
    return 200, {"ok": True}
