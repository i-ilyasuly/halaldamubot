"""
handlers_guest.py — Bot API 10.0 Guest Mode өңдеушісі.

Пайдаланушы кез келген чатта (бот ол чатта мүше болмаса да!)
@halaldamu_bot деп атап өнімді, мекемені, Е-қоспаны немесе суретті
тексере алады. Бот answerGuestQuery арқылы тікелей сол чатқа жауап береді.
"""

import re
import html
from bot_sender import answer_guest_query, download_photo
from db_core import check_access, increment_usage, log_to_bigquery, get_user_language
from translations import t
from search_logic import search_data
from formatters import format_detail_message
from ai_core import handle_photo, chat_with_ai, extract_search_term, get_not_found_reply
from classifier import classify_query, should_classify
from config import SYMBAT_ID, ALLOWED_BOT_USERNAMES, get_bot_username


_MENTION_RE = re.compile(
    r'(?i)@(?:' + '|'.join(re.escape(u) for u in ALLOWED_BOT_USERNAMES) + r')\b'
)


def _extract_guest_photo_file_id(msg):
    if msg.get("photo"):
        return msg["photo"][-1]["file_id"]
    live_photo = msg.get("live_photo")
    if isinstance(live_photo, dict) and live_photo.get("photo"):
        return live_photo["photo"][-1]["file_id"]
    return None


def _open_bot_button(lang="kz"):
    bot_username = get_bot_username()
    label = (
        "🔍 Открыть @halaldamu_bot"
        if lang == "ru"
        else "🔍 @halaldamu_bot ашу"
    )
    return [{"text": label, "url": f"https://t.me/{bot_username}?start=guest", "style": "primary"}]


def _append_open_bot_row(markup, lang="kz"):
    rows = list((markup or {}).get("inline_keyboard", []))
    rows.append(_open_bot_button(lang))
    return {"inline_keyboard": rows}


def _format_multi_guest_reply(items, lang="kz"):
    total = len(items)
    top_items = items[:5]
    if lang == "ru":
        header = f"🔍 <b>Найдено вариантов:</b> {total} (показаны первые {len(top_items)})\n\n"
        footer = "\n<i>Откройте @halaldamu_bot для полного списка и карты 👇</i>"
    else:
        header = f"🔍 <b>Табылған нұсқалар:</b> {total} дана (алғашқы {len(top_items)})\n\n"
        footer = "\n<i>Толық тізім мен карта үшін @halaldamu_bot ашыңыз 👇</i>"

    lines = [header]
    for idx, item in enumerate(top_items, start=1):
        safe_title = html.escape(str(item.get("title", "")).strip('«»"\' '), quote=False)
        status = item.get("status", "")
        if "Белсенді" in status or "Рұқсат" in status:
            icon = "✅"
        elif "Харам" in status or "Қайтарып" in status or "Мерзімі" in status:
            icon = "🚫"
        else:
            icon = "⚠️"

        if item.get("type") == "Мекеме":
            detail = f"📍 {html.escape(str(item.get('address', '')), quote=False)}"
        else:
            detail = f"🏷 {html.escape(str(item.get('desc', '')), quote=False)}"
        lines.append(f"{icon} <b>{idx}. «{safe_title}»</b>\n    {detail}\n")

    lines.append(footer)
    return "".join(lines), {"inline_keyboard": [_open_bot_button(lang)]}


def handle_guest_message(msg):
    """Update.guest_message өңдеушісі (Bot API 10.0)."""
    guest_query_id = msg.get("guest_query_id")
    if not guest_query_id:
        print("[guest] guest_query_id жоқ — елемеледі")
        return

    caller_user = msg.get("guest_bot_caller_user") or msg.get("from") or {}
    user_id = caller_user.get("id", 0)
    username = caller_user.get("username", "жоқ")
    is_symbat = (user_id == SYMBAT_ID)
    lang = get_user_language(user_id) if (user_id and not is_symbat) else "kz"

    has_access, tier = check_access(user_id, is_symbat) if user_id else (True, "premium")
    if not has_access:
        limit_text = t("spam_protection", lang) if tier == "SPAM_LIMIT" else t("limit_hit", lang)
        answer_guest_query(guest_query_id, limit_text, reply_markup={"inline_keyboard": [_open_bot_button(lang)]})
        return

    # ── 1. СУРЕТ НЕМЕСЕ LIVE PHOTO ───────────────────────────────────────────
    photo_file_id = _extract_guest_photo_file_id(msg)
    if photo_file_id:
        image_bytes = download_photo(photo_file_id)
        if not image_bytes:
            answer_guest_query(guest_query_id, t("photo_download_error", lang))
            return
        try:
            result_msg, markup, _ = handle_photo(image_bytes, user_id or 0, username, lang=lang)
        except Exception as e:
            print(f"[guest] handle_photo қате: {e}")
            result_msg = t("photo_error", lang)
            markup = None

        answer_guest_query(
            guest_query_id,
            result_msg,
            reply_markup=_append_open_bot_row(markup, lang)
        )
        if user_id:
            increment_usage(user_id)
            log_to_bigquery(user_id, "guest_photo", "Сурет", "Тексерілді",
                            is_premium=(tier in ["premium", "VIP"]), platform="guest_mode")
        return

    # ── 2. МӘТІН СҰРАУЫ ──────────────────────────────────────────────────────
    raw_text = (msg.get("text") or msg.get("caption") or "").strip()
    cleaned_text = _MENTION_RE.sub("", raw_text).strip()

    if not cleaned_text:
        help_text = (
            "🔍 <b>Halal Damu — Қонақ режимі:</b>\n"
            "Кез келген чатта ботты қоспай-ақ өнім, мекеме немесе Е-қоспаны тексере аласыз.\n\n"
            "<b>Мысалы:</b>\n"
            "• <code>@halaldamu_bot Snickers</code>\n"
            "• <code>@halaldamu_bot E471</code>\n"
            "• <code>@halaldamu_bot KFC халал ма?</code>"
            if lang == "kz"
            else
            "🔍 <b>Halal Damu — Гостевой режим:</b>\n"
            "Проверяйте продукты, заведения и Е-добавки в любом чате, даже не добавляя бота.\n\n"
            "<b>Примеры:</b>\n"
            "• <code>@halaldamu_bot Snickers</code>\n"
            "• <code>@halaldamu_bot E471</code>\n"
            "• <code>@halaldamu_bot KFC халяль?</code>"
        )
        answer_guest_query(guest_query_id, help_text, reply_markup={"inline_keyboard": [_open_bot_button(lang)]})
        return

    search_query = cleaned_text
    go_to_chat = False
    if should_classify(cleaned_text):
        action, extracted = classify_query(cleaned_text)
        if action == "chat":
            go_to_chat = True
        elif extracted:
            search_query = extracted

    if go_to_chat:
        ai_reply = chat_with_ai(user_id or 0, cleaned_text, is_symbat)
        answer_guest_query(
            guest_query_id,
            ai_reply or t("photo_error", lang),
            reply_markup={"inline_keyboard": [_open_bot_button(lang)]}
        )
        if user_id:
            increment_usage(user_id)
            log_to_bigquery(user_id, "guest_chat", cleaned_text, "Guest AI chat",
                            is_premium=(tier in ["premium", "VIP"]), platform="guest_mode")
        return

    found_items = search_data(search_query)
    if not found_items:
        normalized_query = extract_search_term(search_query)
        if normalized_query:
            found_items = search_data(normalized_query)

        if not found_items:
            classify_action, _ = classify_query(cleaned_text)
            if classify_action == "chat":
                reply_text = chat_with_ai(user_id or 0, cleaned_text, is_symbat)
            else:
                reply_text = get_not_found_reply(search_query, normalized_query, lang=lang)
            answer_guest_query(
                guest_query_id,
                reply_text or "",
                reply_markup={"inline_keyboard": [_open_bot_button(lang)]}
            )
            if user_id:
                increment_usage(user_id)
                log_to_bigquery(user_id, "guest_not_found", cleaned_text, "Табылмады",
                                is_premium=(tier in ["premium", "VIP"]), result_count=0, platform="guest_mode")
            return

    if len(found_items) == 1:
        item = found_items[0]
        confidence = item.get("confidence", "exact")
        reply_text, markup = format_detail_message(
            item, confidence=confidence, query_text=cleaned_text, lang=lang, tier=tier
        )
        answer_guest_query(
            guest_query_id,
            reply_text,
            title=str(item.get("title", "Halal Damu")),
            reply_markup=_append_open_bot_row(markup, lang)
        )
    else:
        reply_text, markup = _format_multi_guest_reply(found_items, lang=lang)
        answer_guest_query(guest_query_id, reply_text, reply_markup=markup)

    if user_id:
        increment_usage(user_id)
        log_to_bigquery(user_id, "guest_search", cleaned_text, f"Табылды ({len(found_items)})",
                        is_premium=(tier in ["premium", "VIP"]), result_count=len(found_items),
                        platform="guest_mode")
