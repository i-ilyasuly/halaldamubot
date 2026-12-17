import uuid
from bot_sender import answer_inline_query
from db_core import check_access, increment_usage, log_to_bigquery, get_user_language
from translations import t
from search_logic import search_data, get_nearby_items_raw
from formatters import format_detail_message

from config import SYMBAT_ID

def _build_inline_article(item, lang, is_group_chat, dist_km=None):
    status = item.get("status", "")
    if "Белсенді" in status or "Рұқсат" in status:
        thumb_url, icon = "https://raw.githubusercontent.com/googlefonts/noto-emoji/main/png/128/emoji_u2705.png", "✅"
    elif "Мерзімі" in status or "⚠️" in status:
        thumb_url, icon = "https://raw.githubusercontent.com/googlefonts/noto-emoji/main/png/128/emoji_u26a0.png", "⚠️"
    else:
        thumb_url, icon = "https://raw.githubusercontent.com/googlefonts/noto-emoji/main/png/128/emoji_u1f6ab.png", "🚫"

    clean_title = str(item['title']).strip('«»"\' ')
    if dist_km is not None:
        dist_str = f"{dist_km:.1f} км" if dist_km >= 1 else f"{int(dist_km * 1000)} м"
        title_text = f"{icon} {clean_title} ({dist_str})"
    else:
        title_text = f"{icon} {clean_title}"

    desc_text = (
        f"🏢 {item.get('desc', 'Мекеме')} • 📍 {item.get('address', '')}"
        if item['type'] == "Мекеме"
        else f"🏷 Қоспа • 📊 {status}"
    )

    if is_group_chat:
        trigger_text = f"🔍 {clean_title}"
        return {
            "type": "article", "id": str(uuid.uuid4()), "title": title_text, "description": desc_text,
            "thumbnail_url": thumb_url, "thumbnail_width": 128, "thumbnail_height": 128,
            "input_message_content": {"message_text": trigger_text, "parse_mode": "HTML"}
        }

    text_msg, markup = format_detail_message(item, lang=lang)
    return {
        "type": "article", "id": str(uuid.uuid4()), "title": title_text, "description": desc_text,
        "thumbnail_url": thumb_url, "thumbnail_width": 128, "thumbnail_height": 128,
        "input_message_content": {"message_text": text_msg, "parse_mode": "HTML"},
        "reply_markup": markup
    }

def handle_inline(inline_query):
    inline_query_id = inline_query["id"]
    query_text = inline_query["query"].strip()
    
    user_info = inline_query["from"]
    user_id = user_info["id"]
    lang = get_user_language(user_id)
    
    prompt_button = {"text": t("btn_inline_prompt", lang), "start_parameter": "search_help"}
    is_group_chat = inline_query.get("chat_type") in ["group", "supergroup"]

    if len(query_text) >= 3:
        has_access, access_reason = check_access(user_id, user_id == SYMBAT_ID)
        if not has_access:
            answer_inline_query(inline_query_id, [], button={"text": t("btn_inline_limit", lang), "start_parameter": "search_help"})
            return
        
        found_items = search_data(query_text)
        tg_results = [_build_inline_article(item, lang, is_group_chat) for item in found_items]
        answer_inline_query(inline_query_id, tg_results, button=prompt_button)
        increment_usage(user_id)
        log_to_bigquery(user_id, "inline_search", query_text,
                        f"Табылды ({len(tg_results)})", result_count=len(tg_results))
    elif inline_query.get("location"):
        # Bot API 10.5 (needs_inline_query_location): бос сұрауда жақын 5 белсенді халал мекемені ұсыну
        loc = inline_query["location"]
        nearby_items = get_nearby_items_raw(
            loc["latitude"], loc["longitude"], max_dist_km=50, active_only=True, limit=5
        )
        tg_results = [
            _build_inline_article(item, lang, is_group_chat, dist_km=item.get("dist"))
            for item in nearby_items
        ]
        answer_inline_query(
            inline_query_id,
            tg_results,
            button=prompt_button,
            cache_time=30,
            is_personal=True
        )
    else:
        answer_inline_query(inline_query_id, [], button=prompt_button)
