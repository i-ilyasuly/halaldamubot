import re
import random
import requests as _requests
from bot_sender import send_message, send_rich_message, send_rich_message_draft, send_photo_message, edit_message, send_chat_action, download_photo, set_message_reaction, delete_message
from db_core import (add_user, save_chat_history, log_to_bigquery, check_access,
                     increment_usage, get_user_gender,
                     get_user_language, set_user_language,
                     get_user_city, set_user_city)
from translations import t
from search_logic import search_data, get_nearby_companies, extract_coords
from formatters import format_detail_message, format_detail_rich_html, clean_display_title
from quotes import get_quote
from ai_core import handle_photo, handle_photo_rich, chat_with_ai, extract_search_term, get_not_found_reply, transcribe_voice_query
from classifier import classify_query, classify_query_rich, should_classify

SYMBAT_ID = 1042456426

# ── ДИАЛОГ КОНТЕКСТІ МЕН ЛОКАЦИЯ КЭШІ (Follow-up Memory + Location+Category + City) ──
_LAST_USER_LOCATION = {}       # chat_id -> (lat, lon, ts) — 30 мин TTL
_PENDING_NEARBY_CATEGORY = {}  # chat_id -> (category_key, ts) — 10 мин TTL
_PENDING_CITY_REQUERY = {}     # chat_id -> (original_query, ts) — 10 мин TTL
_LAST_SEARCH_CONTEXT = {}      # chat_id -> {"type": ..., "category": ..., "items": ..., "ts": ...} — 15 мин TTL


def _get_fresh_entry(store, chat_id, ttl_sec):
    import time as _t
    val = store.get(chat_id)
    if not val:
        return None
    ts = val["ts"] if isinstance(val, dict) else val[-1]
    if _t.time() - ts > ttl_sec:
        store.pop(chat_id, None)
        return None
    return val


# Топтық чаттар үшін fallback placeholder эмодзилер (жеке чатта sendRichMessageDraft қолданылады)
LOADING_EMOJIS = ["🔬", "👀", "🤔", "✨", "🔍"]


def _send_placeholder(chat_id, user_msg_id):
    """Топтық чаттарда іздеу/AI жұмыс кезінде placeholder жіберу."""
    emoji = random.choice(LOADING_EMOJIS)
    return send_message(chat_id, emoji, reply_to_message_id=user_msg_id)


def _start_thinking_indicator(chat_id, user_msg_id, is_group=False, label="Тексеруде..."):
    """
    Жеке чатта Bot API 10.1–10.3 ресми <tg-thinking> + «Тоқтату» (can_stop=True) көрсетеді.
    Топтық чатта (draft қолдамайды) қадам-қадаммен жаңаратын мәртебе хабарламасын жібереді.
    Қайтарады: (placeholder_id, draft_id)
    """
    if not is_group and chat_id and chat_id > 0:
        draft_id = abs(int(user_msg_id or 1)) or 1
        send_rich_message_draft(
            chat_id,
            f"<tg-thinking>{label}</tg-thinking>",
            draft_id,
            can_stop=True,
            keep_on_stop=True,
            fallback_text="",
        )
        return None, draft_id
    placeholder_id = send_message(chat_id, f"⏳ <i>{label}</i>", reply_to_message_id=user_msg_id)
    return placeholder_id, None


def _update_thinking_indicator(chat_id, draft_id, label, placeholder_id=None):
    """Жеке чатта <tg-thinking> блогын, ал топта мәртебе хабарламасын қадам-қадаммен жаңартады."""
    if draft_id and chat_id and chat_id > 0:
        send_rich_message_draft(
            chat_id,
            f"<tg-thinking>{label}</tg-thinking>",
            draft_id,
            can_stop=True,
            keep_on_stop=True,
            fallback_text="",
        )
    elif placeholder_id and chat_id:
        edit_message(chat_id, placeholder_id, f"⏳ <i>{label}</i>")


def _get_city(lat, lon):
    try:
        from config import GEOCODING_API_KEY
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {"latlng": f"{lat},{lon}", "key": GEOCODING_API_KEY, "language": "ru"}
        data = _requests.get(url, params=params, timeout=10).json()
        if data.get("status") == "OK":
            for result in data["results"]:
                for component in result["address_components"]:
                    if "locality" in component["types"]:
                        return component["long_name"]
                    if "administrative_area_level_1" in component["types"]:
                        return component["long_name"]
    except Exception as e:
        print(f"[_get_city] Қате: {e}")
    return None

EFFECT_HALAL = "5046509860389126442"
EFFECT_EXPIRED = "5104858069142078462"

def _access_denied_msg(lang, access_reason=None):
    """Күнделікті спам-қорғаныс шегі (100 сұрау) асқанда жіберілетін хабарлама."""
    return t("spam_protection", lang), None

def _main_keyboard(lang='kz'):
    return {
        "keyboard": [
            [{"text": t('btn_location', lang), "request_location": True}],
            [{"text": t('btn_settings', lang)}]
        ],
        "resize_keyboard": True
    }

def _extract_photo_file_id(msg):
    """Кәдімгі photo немесе Bot API 10.0 live_photo хабарламасынан ең сапалы суреттің file_id-ін алады."""
    if msg.get("photo"):
        return msg["photo"][-1]["file_id"]
    live_photo = msg.get("live_photo")
    if isinstance(live_photo, dict) and live_photo.get("photo"):
        return live_photo["photo"][-1]["file_id"]
    return None


_LAST_BG_THREAD = None


def _run_post_send_async(fn):
    """Жауап жіберілгеннен кейінгі жазуларды (BigQuery, тарих, реакция, лимит) фонда орындайды."""
    global _LAST_BG_THREAD
    import threading

    def _safe_run():
        try:
            fn()
        except Exception as e:
            print(f"[post_send_async] Фондық жазу қатесі: {e}")

    t = threading.Thread(target=_safe_run, daemon=True)
    _LAST_BG_THREAD = t
    t.start()
    return t


def _preload_user_state_parallel(chat_id, is_symbat=False, include_history=True):
    """
    #3 Параллель Firestore оқуы:
    get_user_language + check_access + get_chat_history үшеуін кезекпен емес, бір мезетте оқиды.
    """
    from concurrent.futures import ThreadPoolExecutor
    from db_core import get_chat_history

    if is_symbat:
        return "kz", (True, None), []

    with ThreadPoolExecutor(max_workers=3) as ex:
        f_lang = ex.submit(get_user_language, chat_id)
        f_acc = ex.submit(check_access, chat_id, is_symbat)
        f_hist = ex.submit(get_chat_history, chat_id) if include_history else None
        try:
            lang = f_lang.result(timeout=5) or "kz"
        except Exception:
            lang = "kz"
        try:
            access_pair = f_acc.result(timeout=5)
        except Exception:
            access_pair = (True, None)
        try:
            hist = (f_hist.result(timeout=5) or []) if f_hist is not None else None
        except Exception:
            hist = []
    return lang, access_pair, hist


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    user_msg_id = msg["message_id"]
    first_name = msg["chat"].get("first_name", "Досым")
    username = msg["chat"].get("username", "жоқ")
    is_symbat = (chat_id == SYMBAT_ID)

    chat_type = msg["chat"].get("type", "private")
    is_group = chat_type in ("group", "supergroup")
    photo_file_id = _extract_photo_file_id(msg)
    preloaded_access = None
    preloaded_history = None

    # Топтық чаттағы бот аталмаған мәтіндерді Firestore-ға жетпей бірден өткізіп жібереміз
    if is_group and "text" in msg and not photo_file_id and "location" not in msg:
        if "@halaldamu_bot" not in msg["text"].lower():
            return

    if not is_symbat and ("text" in msg or msg.get("voice")):
        lang, preloaded_access, preloaded_history = _preload_user_state_parallel(
            chat_id, is_symbat=is_symbat, include_history=True
        )
    else:
        lang = get_user_language(chat_id) if not is_symbat else 'kz'

    # ── ТОПТАҒЫ СҰРАНЫСТАРДЫ СҮЗГІЛЕУ (Фильтрация топтағы хабарламалар үшін) ──
    if is_group:
        # Топтағы суреттерді (LivePhoto қоса) және геолокацияны жеке чаттағыдай өңдейміз.
        if "text" in msg and not photo_file_id and "location" not in msg:
            text = msg["text"]
            if "@halaldamu_bot" not in text.lower():
                return  # Бот аталмаған топтық хабарламаларды елемейміз

            # Бот логинін мәтіннен алып тастаймыз
            cleaned_text = re.sub(r'(?i)@halaldamu_bot', '', text).strip()

            if not cleaned_text:
                help_text = (
                    "🔍 <b>Топта іздеу нұсқаулығы:</b>\n"
                    "Боттың логинін атап, қасына өнім атын немесе мекемені жазыңыз.\n\n"
                    "<b>Мысалы:</b>\n"
                    "• <code>@halaldamu_bot hani</code>\n"
                    "• <code>@halaldamu_bot maki-maki</code>\n\n"
                    "📸 Немесе топқа сурет / 📍 геолокация жіберіңіз — бот оны автоматты түрде тексереді."
                )
                send_message(chat_id, help_text, reply_to_message_id=user_msg_id)
                return

            msg["text"] = cleaned_text  # Төмендегі іздеу блоктары үшін мәтінді жаңарту


    # ── PDF СЕРТИФИКАТТЫ ТЕКСЕРУ (gemini-decision-1) ──────────────────────
    doc = msg.get("document")
    if isinstance(doc, dict) and doc.get("mime_type") == "application/pdf":
        file_size = doc.get("file_size") or 0
        if file_size <= 20_000_000:
            pdf_bytes = download_photo(doc["file_id"])
            if pdf_bytes:
                try:
                    from decision_engine import screen_pdf_document
                    pdf_res = screen_pdf_document(pdf_bytes)
                except Exception as e:
                    print(f"[pdf_handler] screen_pdf_document қате: {e}")
                    pdf_res = {"ok": False}

                if pdf_res.get("ok"):
                    if not pdf_res.get("is_halal_certificate"):
                        if is_group:
                            return
                        reply = (
                            "Этот PDF-документ не похож на халяль-сертификат."
                            if lang == "ru"
                            else "Бұл PDF құжаты халал сертификатқа ұқсамайды."
                        )
                    else:
                        is_qmdb = pdf_res.get("is_qmdb_official")
                        status_hint = pdf_res.get("cert_status_hint", "unclear")
                        if lang == "ru":
                            org_lbl = "✅ Официальный сертификат ДУМК «Халал Даму»" if is_qmdb else "⚠️ Сертификат выдан другой организацией (не ДУМК «Халал Даму»)"
                            st_lbl = "Действующий" if status_hint == "active" else ("Срок истёк" if status_hint == "expired" else "Уточните дату в базе")
                            reply = f"📄 <b>Проверка PDF-сертификата</b>\n\n{org_lbl}\n<b>Срок действия:</b> {st_lbl}\n\nДля полной проверки отправьте название компании текстом."
                        else:
                            org_lbl = "✅ ҚМДБ «Халал Даму» ресми сертификаты" if is_qmdb else "⚠️ Басқа ұйым берген сертификат (ҚМДБ «Халал Даму» емес)"
                            st_lbl = "Жарамды" if status_hint == "active" else ("Мерзімі өткен" if status_hint == "expired" else "Мерзімін базадан нақтылаңыз")
                            reply = f"📄 <b>PDF сертификатты тексеру</b>\n\n{org_lbl}\n<b>Мерзімі:</b> {st_lbl}\n\nТолық тексеру үшін мекеме атауын мәтінмен жазып жіберіңіз."
                    send_message(chat_id, reply, reply_to_message_id=user_msg_id)
                    log_to_bigquery(chat_id, "pdf_check", doc.get("file_name", "pdf"), str(pdf_res.get("cert_status_hint", "")))
                    return
                elif not is_group:
                    reply = (
                        "Чтобы проверить сертификат, напишите название компании или отправьте фото упаковки 📸"
                        if lang == "ru"
                        else "Сертификатты тексеру үшін мекеме атауын мәтінмен жазыңыз немесе суретін жіберіңіз 📸"
                    )
                    send_message(chat_id, reply, reply_to_message_id=user_msg_id)
                    return

    # ── ДАУЫСТЫҚ ХАБАРЛАМА (ЖЕКЕ ЧАТТА КЕЗ КЕЛГЕН ГОЛОС — 1 СЕК БОЛСА ДА) ──
    voice = msg.get("voice")
    if isinstance(voice, dict) and voice.get("file_id") and not msg.get("text"):
        file_size = voice.get("file_size") or 0
        if file_size <= 20_000_000:
            v_placeholder = None
            try:
                if not is_group:
                    v_lbl = "Слушаю голосовое сообщение..." if lang == "ru" else "Дауыстық хабарлама тыңдалуда..."
                    v_placeholder, _ = _start_thinking_indicator(chat_id, user_msg_id, is_group=False, label=v_lbl)
                audio_bytes = download_photo(voice["file_id"])
                if audio_bytes:
                    mime_t = voice.get("mime_type") or "audio/ogg"
                    if is_group:
                        try:
                            from decision_engine import screen_voice_message
                            v_screen = screen_voice_message(audio_bytes, mime_type=mime_t)
                        except Exception as e:
                            print(f"[voice_handler] screen_voice_message қате: {e}")
                            v_screen = {"ok": False}
                        print(f"[voice_handler] group screen: ok={v_screen.get('ok')} halal={v_screen.get('is_halal_query')} prob={v_screen.get('is_halal_prob')}")
                        if not v_screen.get("ok") or not v_screen.get("is_halal_query"):
                            return

                    spoken_text = transcribe_voice_query(audio_bytes, mime_type=mime_t)
                    print(f"[voice_handler] transcribed (dur={voice.get('duration')}s): {spoken_text!r}")
                    if not spoken_text:
                        if v_placeholder:
                            delete_message(chat_id, v_placeholder)
                        if not is_group:
                            reply = (
                                "Не удалось разобрать голосовое сообщение. Попробуйте сказать чётче или напишите текстом 🎙️"
                                if lang == "ru"
                                else "Дауыстық хабарламаны анық есту мүмкін болмады. Анығырақ айтып немесе мәтінмен жазып көріңіз 🎙️"
                            )
                            send_message(chat_id, reply, reply_to_message_id=user_msg_id)
                        return
                    msg["text"] = spoken_text
                    if not is_group:
                        msg["_voice_transcript"] = spoken_text
            except Exception as ve:
                print(f"[voice_handler] Жалпы қате: {ve}")
                if v_placeholder:
                    delete_message(chat_id, v_placeholder)
                if not is_group:
                    reply = (
                        "Произошла ошибка при обработке голосового сообщения. Попробуйте ещё раз 🎙️"
                        if lang == "ru"
                        else "Дауыстық хабарламаны өңдеуде уақытша іркіліс болды. Қайта жіберіп көріңіз 🎙️"
                    )
                    send_message(chat_id, reply, reply_to_message_id=user_msg_id)
                return

    if photo_file_id:
        import time
        t0 = time.perf_counter()

        # Топтық чатта: алдымен суретті жүктеп, Group Noise Gate-тен өткіземіз (мем/селфиге үнсіз қалады)
        photo_screen = None
        image_bytes = None
        if is_group:
            image_bytes = download_photo(photo_file_id)
            if not image_bytes:
                return
            try:
                from decision_engine import screen_photo
                photo_screen = screen_photo(image_bytes)
            except Exception as e:
                print(f"[group_photo_gate] screen_photo қате: {e}")
                photo_screen = {"ok": False}
            if photo_screen.get("ok") and not photo_screen.get("is_halal_check_photo"):
                print(f"[group_photo_gate] Топтағы өнім емес сурет өткізіліп жіберілді (prob={photo_screen.get('is_halal_check_prob'):.2f})")
                return

        t_access = time.perf_counter()
        has_access, access_reason = check_access(chat_id, is_symbat)
        dt_access = time.perf_counter() - t_access
        print(f"[photo search] check_access орындалу уақыты: {dt_access:.3f}с")

        if not has_access:
            _msg, _markup = _access_denied_msg(lang, access_reason)
            log_to_bigquery(chat_id, "limit_hit", "photo_search", "Лимит бітті")
            send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
            return

        dl_lbl = "Загружаю фото..." if lang == "ru" else "Сурет жүктелуде..."
        placeholder_id, photo_draft_id = _start_thinking_indicator(
            chat_id, user_msg_id, is_group=is_group, label=dl_lbl
        )

        if image_bytes is None:
            t_dl = time.perf_counter()
            image_bytes = download_photo(photo_file_id)
            dt_dl = time.perf_counter() - t_dl
            print(f"[photo search] download_photo орындалу уақыты: {dt_dl:.3f}с (мөлшері={len(image_bytes) if image_bytes else 0} байт)")

        if image_bytes:
            analyze_lbl = "Анализирую продукт на фото..." if lang == "ru" else "Суреттегі өнім талдануда..."
            _update_thinking_indicator(chat_id, photo_draft_id, analyze_lbl, placeholder_id=placeholder_id)

            # ── МУЛЬТИМОДАЛЬДЫ ХАЛАЛ ЖИ АГЕНТ (сурет + мәтін/подпись + тірі диалог жады!) ──
            photo_caption = (msg.get("caption") or "").strip()
            try:
                from agent_core import is_agent_mode_enabled, run_halal_agent
                if is_agent_mode_enabled() and not is_symbat:
                    from ai_core import is_draft_stopped as _is_stopped
                    photo_user_city = get_user_city(chat_id) or ""
                    saved_loc = _get_fresh_entry(_LAST_USER_LOCATION, chat_id, 1800)
                    loc_pair = (saved_loc[0], saved_loc[1]) if saved_loc else None
                    photo_stream_cb = (
                        (lambda partial_html: send_rich_message_draft(
                            chat_id, partial_html, photo_draft_id,
                            can_stop=True, keep_on_stop=True, fallback_text=""
                        ))
                        if (photo_draft_id and not is_group)
                        else None
                    )
                    t_pa = time.perf_counter()
                    agent_res = run_halal_agent(
                        user_id=chat_id,
                        text=photo_caption,
                        lang=lang,
                        is_group=is_group,
                        user_location=loc_pair,
                        status_callback=lambda lbl: _update_thinking_indicator(
                            chat_id, photo_draft_id, lbl, placeholder_id=placeholder_id
                        ),
                        stop_check=(lambda: _is_stopped(chat_id, photo_draft_id)) if photo_draft_id else None,
                        stream_callback=photo_stream_cb,
                        user_city=photo_user_city,
                        image_bytes=image_bytes,
                        image_mime="image/jpeg",
                    )
                    print(f"[photo agent] run_halal_agent орындалу уақыты: {time.perf_counter() - t_pa:.3f}с")
                    if agent_res is not None:
                        if placeholder_id:
                            delete_message(chat_id, placeholder_id)
                        if getattr(agent_res, "stopped", False):
                            print(f"[photo agent] User stopped generation (chat_id={chat_id})")
                            return

                        if getattr(agent_res, "needs_city_clarification", False):
                            _PENDING_CITY_REQUERY[chat_id] = (photo_caption or "суреттегі мекеме", time.time())
                        if getattr(agent_res, "items", None):
                            _LAST_SEARCH_CONTEXT[chat_id] = {
                                "type": "agent",
                                "category": getattr(agent_res, "last_category", None),
                                "items": list(agent_res.items),
                                "ts": time.time(),
                            }

                        btn_rows = []
                        res_items = list(getattr(agent_res, "items", None) or [])
                        if getattr(agent_res, "needs_city_clarification", False):
                            pass
                        elif len(res_items) >= 2:
                            num_row = []
                            for idx, it in enumerate(res_items[:5], start=1):
                                iid = str(it.get("id") or "").strip()
                                if not iid:
                                    continue
                                t_code = "c" if it.get("type") == "Мекеме" else "i"
                                st_str = str(it.get("status") or "")
                                btn = {"text": str(idx), "callback_data": f"itm:{t_code}:{iid}"}
                                if "Белсенді" in st_str or "Рұқсат" in st_str:
                                    btn["style"] = "success"
                                elif "Мерзімі" in st_str or "Қайтарып" in st_str or "Харам" in st_str or "🚫" in st_str:
                                    btn["style"] = "danger"
                                num_row.append(btn)
                            if num_row:
                                btn_rows.append(num_row)
                        else:
                            for _m_title, m_url in (agent_res.map_links or [])[:1]:
                                btn_rows.append([{"text": t("btn_map", lang), "url": m_url}])

                        btn_rows.append([
                            {"text": t("btn_good", lang), "callback_data": "fb:good:photo"},
                            {"text": t("btn_bad", lang), "callback_data": "fb:bad:photo"},
                        ])
                        markup = {"inline_keyboard": btn_rows}

                        eff = None
                        if agent_res.effect_hint == "halal":
                            eff = EFFECT_HALAL
                        elif agent_res.effect_hint == "expired":
                            eff = EFFECT_EXPIRED

                        bot_msg_id = send_rich_message(
                            chat_id,
                            agent_res.rich_html,
                            agent_res.fallback_html,
                            reply_markup=markup,
                            message_effect_id=eff,
                            reply_to_message_id=user_msg_id,
                        )

                        _react_icon = agent_res.reaction_hint or "👨‍💻"
                        _summary_to_save = agent_res.plain_summary
                        _model_used = agent_res.model_used
                        _tools_called = list(agent_res.tools_called or [])
                        _user_hist_txt = f"[Сурет] {photo_caption}" if photo_caption else "[Сурет жіберілді]"

                        def _bg_after_photo_agent():
                            if bot_msg_id:
                                set_message_reaction(chat_id, bot_msg_id, _react_icon)
                            save_chat_history(chat_id, "user", _user_hist_txt)
                            save_chat_history(chat_id, "model", _summary_to_save)
                            log_to_bigquery(
                                chat_id,
                                "photo_agent",
                                _user_hist_txt[:180],
                                f"{_model_used} tools={','.join(_tools_called) or 'none'}",
                                result_count=len(_tools_called),
                            )
                            increment_usage(chat_id)

                        _run_post_send_async(_bg_after_photo_agent)
                        print(f"[photo agent] ЖАЛПЫ орындалу уақыты: {time.perf_counter() - t0:.3f}с")
                        return
            except Exception as pa_err:
                print(f"[handle_message] Photo Agent іркілді, классикалық сурет өңдеуге ауысуда: {pa_err}")

            try:
                t_hp = time.perf_counter()
                rich_html, result_msg, markup = handle_photo_rich(
                    image_bytes,
                    chat_id,
                    username,
                    lang=lang,
                    on_progress=lambda lbl: _update_thinking_indicator(
                        chat_id, photo_draft_id, lbl, placeholder_id=placeholder_id
                    ),
                    photo_screen=photo_screen,
                )
                dt_hp = time.perf_counter() - t_hp
                print(f"[photo search] handle_photo_rich (Vertex AI + іздеу) орындалу уақыты: {dt_hp:.3f}с")
            except Exception as e:
                print(f"[handle_message] handle_photo_rich қате: {e}")
                result_msg = t("photo_error", lang)
                rich_html = f"<p>{result_msg}</p>"
                markup = None

            effect = None
            reaction = None
            if "✅" in result_msg:
                effect = EFFECT_HALAL
                reaction = "🎉"
            elif "⚠️" in result_msg or "🚫" in result_msg or "Қайтарып" in result_msg:
                effect = EFFECT_EXPIRED
                reaction = "👎"
            else:
                reaction = "🤔"

            # Топтағы placeholder-ді нәтижеден бұрын жоямыз
            if placeholder_id:
                delete_message(chat_id, placeholder_id)

            t_send = time.perf_counter()
            bot_msg_id = send_rich_message(
                chat_id,
                rich_html,
                result_msg,
                reply_markup=markup,
                message_effect_id=effect,
                reply_to_message_id=user_msg_id,
            )
            dt_send = time.perf_counter() - t_send
            print(f"[photo search] Хабарламаны пайдаланушыға жіберу уақыты: {dt_send:.3f}с")

            if reaction and bot_msg_id:
                import threading
                threading.Thread(
                    target=set_message_reaction,
                    args=(chat_id, bot_msg_id, reaction)
                ).start()
                print(f"[photo search] Реакция фонда жіберілуге бағытталды")

            save_chat_history(chat_id, "user", "Мен саған бір сурет жібердім")
            save_chat_history(chat_id, "model", result_msg)
            log_to_bigquery(chat_id, "photo_search", "Сурет", "Тексерілді")
            increment_usage(chat_id)
            print(f"[photo search] ЖАЛПЫ орындалу уақыты: {time.perf_counter() - t0:.3f}с")
        else:
            if placeholder_id:
                delete_message(chat_id, placeholder_id)
            send_message(chat_id, t("photo_download_error", lang), reply_to_message_id=user_msg_id)

    elif "location" in msg:
        has_access, access_reason = check_access(chat_id, is_symbat)
        if not has_access:
            _msg, _markup = _access_denied_msg(lang, access_reason)
            log_to_bigquery(chat_id, "limit_hit", "location_search", "Лимит бітті")
            send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
            return

        loc_step1 = "Определяю ваше местоположение..." if lang == "ru" else "Орналасқан жеріңіз анықталуда..."
        loc_placeholder_id, loc_draft_id = _start_thinking_indicator(
            chat_id, user_msg_id, is_group=is_group, label=loc_step1
        )
        import time as _t
        lat, lon = msg["location"]["latitude"], msg["location"]["longitude"]
        _LAST_USER_LOCATION[chat_id] = (lat, lon, _t.time())
        pending_cat_entry = _get_fresh_entry(_PENDING_NEARBY_CATEGORY, chat_id, 600)
        pending_cat = pending_cat_entry[0] if pending_cat_entry else None
        if pending_cat:
            _PENDING_NEARBY_CATEGORY.pop(chat_id, None)

        loc_step2 = "Ищу ближайшие халяльные заведения..." if lang == "ru" else "Жақын халал мекемелер ізделуде..."
        _update_thinking_indicator(chat_id, loc_draft_id, loc_step2, placeholder_id=loc_placeholder_id)

        # Контекстке сай орын бөлісу: соңғы 10 мин ішінде көп филиал/нұсқа тізімі көрсетілсе — дәл сол тізімдегі ЕҢ ЖАҚЫНЫН көрсетеміз!
        prev_loc_ctx = _get_fresh_entry(_LAST_SEARCH_CONTEXT, chat_id, 600) if not pending_cat else None
        ctx_items = (prev_loc_ctx or {}).get("items") or []
        if (
            not pending_cat
            and prev_loc_ctx
            and prev_loc_ctx.get("type") in ("search", "agent")
            and len(ctx_items) >= 2
        ):
            from search_logic import get_distance, extract_coords
            best_item = None
            best_dist = None
            for it in ctx_items:
                la, lo = it.get("lat"), it.get("lon")
                if la is None or lo is None:
                    c_pair = extract_coords(it.get("map_link", ""))
                    if c_pair:
                        la, lo = c_pair
                if la is not None and lo is not None:
                    try:
                        d_km = get_distance(lat, lon, float(la), float(lo))
                        if best_dist is None or d_km < best_dist:
                            best_dist = d_km
                            best_item = it
                    except Exception:
                        pass
            if best_item is not None:
                _LAST_SEARCH_CONTEXT.pop(chat_id, None)
                dist_lbl = f"{int(round(best_dist * 1000))} м" if best_dist < 1.0 else f"{best_dist:.1f} км"
                badge_rich = (
                    f"<p>📍 <b>Ближайший к вам филиал (~{dist_lbl})</b></p>\n"
                    if lang == "ru"
                    else f"<p>📍 <b>Сізге ең жақын филиал (~{dist_lbl})</b></p>\n"
                )
                badge_plain = (
                    f"📍 <b>Ближайший к вам филиал (~{dist_lbl})</b>\n\n"
                    if lang == "ru"
                    else f"📍 <b>Сізге ең жақын филиал (~{dist_lbl})</b>\n\n"
                )
                best_item = dict(best_item)
                best_item.setdefault("desc", "")
                best_item.setdefault("date_end", "")
                det_text, det_markup = format_detail_message(best_item, confidence="exact", lang=lang)
                det_rich = format_detail_rich_html(best_item, confidence="exact", lang=lang)
                kb_rows = list((det_markup or {}).get("inline_keyboard") or [])
                all_nearby_lbl = "📍 Все ближайшие заведения" if lang == "ru" else "📍 Барлық жақын мекемелер"
                kb_rows.append([{"text": all_nearby_lbl, "callback_data": f"loc:1:{lat:.5f}:{lon:.5f}"}])
                if loc_placeholder_id:
                    delete_message(chat_id, loc_placeholder_id)
                bot_msg_id = send_rich_message(
                    chat_id, badge_rich + det_rich, badge_plain + det_text,
                    reply_markup={"inline_keyboard": kb_rows},
                    message_effect_id=EFFECT_HALAL,
                    reply_to_message_id=user_msg_id,
                )
                if bot_msg_id:
                    set_message_reaction(chat_id, bot_msg_id, "🎉")
                city = _get_city(lat, lon)
                if city and not is_symbat:
                    try:
                        from search_logic import extract_city_from_text
                        canonical_city, _ = extract_city_from_text(city)
                        if canonical_city:
                            set_user_city(chat_id, canonical_city)
                    except Exception:
                        pass
                log_to_bigquery(chat_id, "location_context_branch", f"{lat}, {lon}", f"Ең жақын филиал: {best_item.get('title')} ({dist_lbl})", platform=city)
                increment_usage(chat_id)
                return

        if pending_cat:
            from search_logic import get_nearby_companies_by_category, get_category_display_title
            from db_core import save_search_session
            cat_nearby = get_nearby_companies_by_category(lat, lon, category_key=pending_cat, lang=lang)
            if cat_nearby:
                cat_title = get_category_display_title(pending_cat, lang=lang)
                header = (
                    f"Жақын маңдағы: {cat_title} ({len(cat_nearby)})"
                    if lang == "kz"
                    else f"Рядом: {cat_title} ({len(cat_nearby)})"
                )
                session_id = save_search_session(chat_id, cat_nearby)
                rich_html, text, keyboard = _build_search_results_page_rich(
                    cat_nearby, 1, 5, session_id=session_id, lang=lang, header_text=header
                )
                markup = {"inline_keyboard": keyboard}
                _LAST_SEARCH_CONTEXT[chat_id] = {"type": "nearby", "category": pending_cat, "items": cat_nearby, "ts": _t.time()}
            else:
                from search_logic import get_nearby_companies_rich
                rich_html, text, markup = get_nearby_companies_rich(lat, lon, page=1, lang=lang)
        else:
            from search_logic import get_nearby_companies_rich
            rich_html, text, markup = get_nearby_companies_rich(lat, lon, page=1, lang=lang)
        effect = EFFECT_HALAL
        quote_plain = get_quote("location", lang, rich=False)
        quote_rich = get_quote("location", lang, rich=True)
        if quote_plain:
            text += f"\n\n{quote_plain}"
        if quote_rich:
            rich_html += f"\n{quote_rich}"
        if loc_placeholder_id:
            delete_message(chat_id, loc_placeholder_id)
        bot_msg_id = send_rich_message(
            chat_id, rich_html, text, reply_markup=markup,
            message_effect_id=effect, reply_to_message_id=user_msg_id
        )
        if bot_msg_id:
            set_message_reaction(chat_id, bot_msg_id, "⚡")
        city = _get_city(lat, lon)
        if city and not is_symbat:
            try:
                from search_logic import extract_city_from_text
                canonical_city, _ = extract_city_from_text(city)
                if canonical_city:
                    set_user_city(chat_id, canonical_city)
            except Exception as ce:
                print(f"[location_handler] set_user_city қате: {ce}")
        log_to_bigquery(chat_id, "location_search", f"{lat}, {lon}", "Тізім берілді", platform=city)
        increment_usage(chat_id)

    elif "text" in msg:
        text = msg["text"]

        # ── БАТЫРМАЛАР ─────────────────────────────────────────────────────
        if text in ("⚙️ Баптаулар", "⚙️ Настройки"):
            send_chat_action(chat_id, "typing")
            cur_city = get_user_city(chat_id) if not is_symbat else None
            if lang == "ru":
                lang_val = "Русский"
                city_val = cur_city or "Не указан"
                rich_settings = (
                    "<h3>Настройки</h3>\n"
                    "<hr/>\n"
                    "<table><tbody>"
                    f"<tr><td><b>Язык</b></td><td>{lang_val}</td></tr>"
                    f"<tr><td><b>Город</b></td><td>{city_val}</td></tr>"
                    "</tbody></table>\n"
                    "<hr/>\n"
                    "<p><i>Выберите нужный параметр ниже, чтобы изменить настройки.</i></p>"
                )
                fallback_settings = (
                    f"<b>Настройки</b>\n"
                    f"──────────\n"
                    f"<b>Язык:</b> {lang_val}\n"
                    f"<b>Город:</b> {city_val}\n"
                    f"──────────\n"
                    f"<i>Выберите нужный параметр ниже.</i>"
                )
                settings_btns = [[
                    {"text": "Изменить язык", "callback_data": "settings:language"},
                    {"text": "Изменить город", "callback_data": "settings:city"},
                ]]
            else:
                lang_val = "Қазақша"
                city_val = cur_city or "Көрсетілмеген"
                rich_settings = (
                    "<h3>Баптаулар</h3>\n"
                    "<hr/>\n"
                    "<table><tbody>"
                    f"<tr><td><b>Тіл</b></td><td>{lang_val}</td></tr>"
                    f"<tr><td><b>Қала</b></td><td>{city_val}</td></tr>"
                    "</tbody></table>\n"
                    "<hr/>\n"
                    "<p><i>Төмендегі батырмалар арқылы тіл мен қалаңызды өзгерте аласыз.</i></p>"
                )
                fallback_settings = (
                    f"<b>Баптаулар</b>\n"
                    f"──────────\n"
                    f"<b>Тіл:</b> {lang_val}\n"
                    f"<b>Қала:</b> {city_val}\n"
                    f"──────────\n"
                    f"<i>Төмендегі батырмалар арқылы тіл мен қалаңызды өзгерте аласыз.</i>"
                )
                settings_btns = [[
                    {"text": "Тілді өзгерту", "callback_data": "settings:language"},
                    {"text": "Қаланы өзгерту", "callback_data": "settings:city"},
                ]]
            send_rich_message(
                chat_id,
                rich_settings,
                fallback_settings,
                reply_markup={"inline_keyboard": settings_btns},
                reply_to_message_id=user_msg_id,
            )
            return

        elif text.startswith("/start"):
            parts = text.split(None, 1)
            start_arg = parts[1].strip() if len(parts) > 1 else ""
            if start_arg.startswith("login_"):
                from db_core import db as _fs_db
                import mobile_auth
                doc_id = mobile_auth.lookup_tg_login(_fs_db, start_arg[6:])
                if doc_id:
                    ask_txt = (
                        "Подтвердить вход в приложение <b>Halal ma?</b>?"
                        if lang == "ru"
                        else "<b>Halal ma?</b> қосымшасына кіруді растайсыз ба?"
                    )
                    markup = {"inline_keyboard": [
                        [{"text": "✅ Подтвердить вход" if lang == "ru" else "✅ Кіруді растау", "callback_data": f"tl:{doc_id}"}],
                        [{"text": "❌ Это не я" if lang == "ru" else "❌ Бұл мен емес", "callback_data": f"tx:{doc_id}"}],
                    ]}
                    send_message(chat_id, ask_txt, reply_markup=markup, reply_to_message_id=user_msg_id)
                else:
                    exp_txt = (
                        "Срок ссылки для входа истёк. Попробуйте снова в приложении."
                        if lang == "ru"
                        else "Кіру сілтемесінің мерзімі өтіп кетті. Қосымшада қайта көріңізші."
                    )
                    send_message(chat_id, exp_txt, reply_to_message_id=user_msg_id)
                return
            send_chat_action(chat_id, "typing")
            if is_symbat:
                welcome_text = ("Сәлем, Ботам! ❤️\n\nБұл сенің сүйікті жігітің жасаған ҚМДБ Халал боты ғой. "
                                "Маған кез келген өнімнің атын жаз немесе суретін жібер, "
                                "мен сен үшін бәрін тауып беремін! 😘")
                bot_msg_id = send_message(chat_id, welcome_text, reply_markup=_main_keyboard(lang),
                                          reply_to_message_id=user_msg_id)
                set_message_reaction(chat_id, user_msg_id, "❤")
                if bot_msg_id:
                    set_message_reaction(chat_id, bot_msg_id, "❤")
                add_user(chat_id, first_name, username)
                save_chat_history(chat_id, "user", text)
                save_chat_history(chat_id, "model", welcome_text)
                log_to_bigquery(chat_id, "start", "/start", "Сымбат кірді")
            else:
                current_gender = get_user_gender(chat_id)
                if not current_gender:
                    lang_markup = {"inline_keyboard": [[
                        {"text": "🇰🇿 Қазақша", "callback_data": "lang:kz"},
                        {"text": "🇷🇺 Русский", "callback_data": "lang:ru"}
                    ]]}
                    send_message(chat_id, t('choose_language', 'kz'),
                                 reply_markup=lang_markup, reply_to_message_id=user_msg_id)
                    add_user(chat_id, first_name, username)
                    save_chat_history(chat_id, "user", text)
                    log_to_bigquery(chat_id, "start", "/start", "Жаңа қолданушы (Тіл сұралды)")
                else:
                    welcome_text = t('welcome_back', lang, name=first_name or "")
                    if not (first_name or "").strip():
                        welcome_text = welcome_text.replace(", !", "!")
                    send_message(chat_id, welcome_text, reply_markup=_main_keyboard(lang),
                                 reply_to_message_id=user_msg_id)
                    save_chat_history(chat_id, "user", text)
                    save_chat_history(chat_id, "model", welcome_text)
                    log_to_bigquery(chat_id, "start", "/start", "Ескі қолданушы")

        else:
            import html as _html
            import time as _t

            voice_transcript = msg.get("_voice_transcript")
            low_clean = re.sub(r"[!.,?]+$", "", text.strip().lower()).strip()

            # ── ЖЫЛДАМ ЖОЛ (FAST PATH #1): Таза сәлемдесу — модельді бос күтпей лезде жауап ──
            _PURE_GREETINGS = {
                "сәлем", "салем", "сәлеметсіз бе", "салеметсиз бе", "сәлеметсіздер ме",
                "ассалаумағалейкум", "ассалаумағалейкүм", "ассаляму алейкум", "ассаламу алейкум",
                "салам", "қайырлы күн", "қайырлы таң", "қайырлы кеш",
                "привет", "здравствуйте", "здравствуй", "добрый день", "доброе утро", "добрый вечер",
                "hi", "hello", "hey",
            }
            if low_clean in _PURE_GREETINGS and not is_symbat:
                greet_reply = (
                    "Уағалейкум ассалам! Қош келдіңіз 🤝\n\n"
                    "Қай мекемені, өнімді немесе Е-қоспаны тексергіңіз келеді? "
                    "Атауын жазыңыз, суретін не штрих-кодын жіберіңіз — ҚМДБ базасынан лезде тексеріп беремін."
                    if lang == "kz"
                    else
                    "Здравствуйте! Добро пожаловать 🤝\n\n"
                    "Какое заведение, продукт или Е-добавку вы хотите проверить? "
                    "Напишите название, отправьте фото или штрих-код — я сразу проверю по базе ДУМК «Халал Даму»."
                )
                if voice_transcript:
                    vt_esc = _html.escape(voice_transcript, quote=False)
                    greet_reply = f"🎙 <i>«{vt_esc}»</i>\n\n{greet_reply}"
                send_message(chat_id, greet_reply, reply_to_message_id=user_msg_id)
                save_chat_history(chat_id, "user", text)
                save_chat_history(chat_id, "model", greet_reply)
                return

            # ── THINKING / PLACEHOLDER ───────────────────────────────────────
            # Жеке чатта: Bot API 10.1–10.3 ресми <tg-thinking> + «Тоқтату» (can_stop=True).
            # Топтық чатта: fallback эмодзи placeholder.
            think_lbl = "Думаю..." if lang == "ru" else "Ойлануда..."
            placeholder_id, draft_id = _start_thinking_indicator(
                chat_id, user_msg_id, is_group=is_group, label=think_lbl
            )

            # ── ЖЫЛДАМ ЖОЛ (FAST PATH #2): тек штрих-код немесе таза Е-код ──
            # Барлық бренд/мекеме сұраулары (1 сөз болса да!) бірыңғай ЖИ агенті арқылы өтеді —
            # екі түрлі шаблон шықпауы үшін!
            _is_barcode = bool(re.fullmatch(r"\d{8,14}", text.strip()))
            _is_pure_ecode = bool(re.fullmatch(r"[eе]\s*\d{3,4}[a-zа-я]?", text.strip().lower()))
            _fast_path_hit = _is_barcode or _is_pure_ecode

            # ── ҚАЛА СҰРАҒАНЫНА ЖАУАП БЕРГЕНДЕ АВТО-САҚТАУ ЖӘНЕ ҚАЙТА ІЗДЕУ ──
            user_city = ""
            if not is_symbat:
                try:
                    user_city = get_user_city(chat_id) or ""
                except Exception:
                    user_city = ""

            pending_city_entry = _get_fresh_entry(_PENDING_CITY_REQUERY, chat_id, 600)
            if pending_city_entry and not is_symbat:
                from search_logic import extract_city_from_text
                detected_city, _ = extract_city_from_text(text)
                if detected_city and len(text.strip().split()) <= 4:
                    _PENDING_CITY_REQUERY.pop(chat_id, None)
                    try:
                        set_user_city(chat_id, detected_city)
                    except Exception as ce:
                        print(f"[handle_message] set_user_city error: {ce}")
                    user_city = detected_city
                    # Алдыңғы сұрауын автоматты түрде жаңа қаламен қайта іздейміз!
                    orig_q = pending_city_entry[0]
                    if orig_q and orig_q.lower() != text.strip().lower():
                        text = orig_q
                        _fast_path_hit = False

            # ── КОНТЕКСТ БОЙЫНША МЕКЕНЖАЙМЕН ФИЛИАЛ ТАҢДАУ (мыс: 'Гоголь', 'Шахтеров 52') ──
            prev_addr_ctx = _get_fresh_entry(_LAST_SEARCH_CONTEXT, chat_id, 600)
            if (
                prev_addr_ctx
                and prev_addr_ctx.get("type") in ("search", "agent")
                and len(prev_addr_ctx.get("items") or []) >= 2
                and not is_group
            ):
                _low_addr = text.strip().lower()
                _addr_words = _low_addr.split()
                _stop_addr = {
                    "көшесі", "көше", "көшедегі", "даңғылы", "даңғыл", "шағынаудан", "ықшамаудан",
                    "улица", "ул", "проспект", "пр", "мкр", "филиал", "филиалы", "мекенжай",
                    "адрес", "қаласы", "город", "г", "дом", "үй", "здание", "зд",
                }
                _q_block = ("халал", "харам", "бар ма", "есть ли", "қайда", "где", "қандай", "какие", "неге", "почему")
                if 1 <= len(_addr_words) <= 6 and not any(qb in _low_addr for qb in _q_block):
                    _raw_tokens = re.findall(r"[a-zа-яәіңғүұқөһ0-9]+", _low_addr)
                    _tokens = []
                    for tk in _raw_tokens:
                        if tk in _stop_addr:
                            continue
                        if tk.isdigit() or len(tk) >= 3:
                            # Қазақ/орыс септік жалғауларын жұмсақ қысқарту (мыс: 'гогольдегі' -> 'гоголь')
                            stem = tk[:6] if (not tk.isdigit() and len(tk) >= 7) else tk
                            _tokens.append(stem)
                    if _tokens:
                        _ctx_list = prev_addr_ctx["items"]
                        _matched_br = []
                        for _it in _ctx_list:
                            _addr_hay = f"{_it.get('address') or ''} {_it.get('title') or ''}".lower()
                            if all(tk in _addr_hay for tk in _tokens):
                                _matched_br.append(_it)
                        if 1 <= len(_matched_br) < len(_ctx_list):
                            has_access, access_reason = (
                                preloaded_access if preloaded_access is not None
                                else check_access(chat_id, is_symbat)
                            )
                            if has_access:
                                _send_search_results(
                                    chat_id, user_msg_id, _matched_br, text, lang,
                                    log_action="followup_address_pick", placeholder_id=placeholder_id
                                )
                                increment_usage(chat_id)
                                return

            # ── ХАЛАЛ ЖИ АГЕНТ РЕЖИМІ (күрделі/еркін сұрақтар үшін) ──
            if not _fast_path_hit:
                try:
                    from agent_core import is_agent_mode_enabled, run_halal_agent
                    if is_agent_mode_enabled() and not is_symbat:
                        has_access, access_reason = (
                            preloaded_access if preloaded_access is not None
                            else check_access(chat_id, is_symbat)
                        )
                        if not has_access:
                            if placeholder_id:
                                delete_message(chat_id, placeholder_id)
                            _msg, _markup = _access_denied_msg(lang, access_reason)
                            log_to_bigquery(chat_id, "limit_hit", "halal_agent", "Лимит бітті")
                            send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
                            return

                        saved_loc = _get_fresh_entry(_LAST_USER_LOCATION, chat_id, 1800)
                        loc_pair = (saved_loc[0], saved_loc[1]) if saved_loc else None

                        from ai_core import is_draft_stopped as _is_stopped
                        stream_cb = (
                            (lambda partial_html: send_rich_message_draft(
                                chat_id, partial_html, draft_id,
                                can_stop=True, keep_on_stop=True, fallback_text=""
                            ))
                            if (draft_id and not is_group)
                            else None
                        )
                        agent_res = run_halal_agent(
                            user_id=chat_id,
                            text=text,
                            lang=lang,
                            is_group=is_group,
                            user_location=loc_pair,
                            status_callback=lambda lbl: _update_thinking_indicator(
                                chat_id, draft_id, lbl, placeholder_id=placeholder_id
                            ),
                            stop_check=(lambda: _is_stopped(chat_id, draft_id)) if draft_id else None,
                            stream_callback=stream_cb,
                            preloaded_history=preloaded_history,
                            user_city=user_city,
                        )
                        if agent_res is not None:
                            if placeholder_id:
                                delete_message(chat_id, placeholder_id)

                            # Пайдаланушы «Тоқтату» батырмасын басса — классикалық іздеуге ӨТПЕЙМІЗ!
                            if getattr(agent_res, "stopped", False):
                                print(f"[handle_message] Agent stopped by user (chat_id={chat_id}), suppressing fallback")
                                return

                            # Егер агент қала сұраған болса — алдыңғы сұрауын есте сақтаймыз
                            if getattr(agent_res, "needs_city_clarification", False):
                                _PENDING_CITY_REQUERY[chat_id] = (text, _t.time())

                            # Диалог контекстін сақтау (Item 11: _LAST_SEARCH_CONTEXT & _PENDING_NEARBY_CATEGORY)
                            if getattr(agent_res, "items", None):
                                _LAST_SEARCH_CONTEXT[chat_id] = {
                                    "type": "agent",
                                    "category": getattr(agent_res, "last_category", None),
                                    "items": list(agent_res.items),
                                    "ts": _t.time(),
                                }
                            if agent_res.needs_location_button and getattr(agent_res, "pending_nearby_category", None):
                                _PENDING_NEARBY_CATEGORY[chat_id] = (agent_res.pending_nearby_category, _t.time())

                            rich_out = agent_res.rich_html
                            fallback_out = agent_res.fallback_html
                            if voice_transcript:
                                vt_esc = _html.escape(voice_transcript, quote=False)
                                rich_out = f"<blockquote>🎙 {vt_esc}</blockquote>\n{rich_out}"
                                fallback_out = f"🎙 <i>«{vt_esc}»</i>\n\n{fallback_out}"

                            bot_msg_id = None
                            if agent_res.needs_location_button and not is_group:
                                one_time_loc_kb = {
                                    "keyboard": [[{"text": t("btn_location", lang), "request_location": True}]],
                                    "resize_keyboard": True,
                                    "one_time_keyboard": True,
                                }
                                send_message(
                                    chat_id,
                                    fallback_out,
                                    reply_markup=one_time_loc_kb,
                                    reply_to_message_id=user_msg_id,
                                )
                            else:
                                btn_rows = []
                                res_items = list(getattr(agent_res, "items", None) or [])
                                if getattr(agent_res, "needs_city_clarification", False):
                                    pass  # Қала сұрап тұрғанда бөтен қалалардың карта батырмасын көрсетпейміз
                                elif len(res_items) >= 2:
                                    # Бір қалада 2+ филиал болса — статусына қарай боялған 1, 2, 3, 4, 5 батырмалары!
                                    num_row = []
                                    for idx, it in enumerate(res_items[:5], start=1):
                                        iid = str(it.get("id") or "").strip()
                                        if not iid:
                                            continue
                                        t_code = "c" if it.get("type") == "Мекеме" else "i"
                                        st_str = str(it.get("status") or "")
                                        btn = {"text": str(idx), "callback_data": f"itm:{t_code}:{iid}"}
                                        if "Белсенді" in st_str or "Рұқсат" in st_str:
                                            btn["style"] = "success"
                                        elif "Мерзімі" in st_str or "Қайтарып" in st_str or "Харам" in st_str or "🚫" in st_str:
                                            btn["style"] = "danger"
                                        num_row.append(btn)
                                    if num_row:
                                        btn_rows.append(num_row)
                                    if len(res_items) > 5:
                                        import math as _math
                                        from db_core import save_search_session as _save_sess
                                        _sess_id = _save_sess(chat_id, res_items)
                                        _tot_pages = _math.ceil(len(res_items) / 5)
                                        _next_lbl = f"{t('btn_next', lang)} (2/{_tot_pages})"
                                        btn_rows.append([{"text": _next_lbl, "callback_data": f"srch:2:{_sess_id}"}])
                                    if not is_group and any(it.get("type") == "Мекеме" for it in res_items):
                                        _near_lbl = "📍 Найти ближайший филиал" if lang == "ru" else "📍 Ең жақын филиалды табу"
                                        btn_rows.append([{"text": _near_lbl, "callback_data": "loc_nearest"}])
                                else:
                                    for m_title, m_url in (agent_res.map_links or [])[:1]:
                                        btn_rows.append([{"text": t("btn_map", lang), "url": m_url}])

                                btn_rows.append([
                                    {"text": t("btn_good", lang), "callback_data": "fb:good:ai"},
                                    {"text": t("btn_bad", lang), "callback_data": "fb:bad:ai"},
                                ])
                                markup = {"inline_keyboard": btn_rows}

                                eff = None
                                if agent_res.effect_hint == "halal":
                                    eff = EFFECT_HALAL
                                elif agent_res.effect_hint == "expired":
                                    eff = EFFECT_EXPIRED

                                bot_msg_id = send_rich_message(
                                    chat_id,
                                    rich_out,
                                    fallback_out,
                                    reply_markup=markup,
                                    message_effect_id=eff,
                                    reply_to_message_id=user_msg_id,
                                )

                            # #2 Async Post-Send: реакция, тарих, BigQuery, лимит — бәрін фонда орындаймыз!
                            _react_icon = agent_res.reaction_hint or "👨‍💻"
                            _summary_to_save = agent_res.plain_summary
                            _model_used = agent_res.model_used
                            _tools_called = list(agent_res.tools_called or [])

                            def _bg_after_agent():
                                if bot_msg_id:
                                    set_message_reaction(chat_id, bot_msg_id, _react_icon)
                                save_chat_history(chat_id, "user", text)
                                save_chat_history(chat_id, "model", _summary_to_save)
                                log_to_bigquery(
                                    chat_id,
                                    "halal_agent",
                                    text,
                                    f"{_model_used} tools={','.join(_tools_called) or 'none'}",
                                    result_count=len(_tools_called),
                                )
                                increment_usage(chat_id)

                            _run_post_send_async(_bg_after_agent)
                            return
                except Exception as agent_err:
                    print(f"[handle_message] Halal Agent іркілді, классикалық режимге ауысуда: {agent_err}")

            # Дауыстық хабарлама классикалық/жылдам жолмен өтсе — транскриптті пайдаланушыға көрсетеміз
            if voice_transcript:
                vt_esc = _html.escape(voice_transcript, quote=False)
                send_message(chat_id, f"🎙 <i>«{vt_esc}»</i>", reply_to_message_id=user_msg_id)

            # ── #6 ШТРИХ-КОД (МӘТІНМЕН ЖІБЕРІЛГЕН 8–14 САН) ──────────────────
            if re.fullmatch(r'\d{8,14}', text.strip()):
                from search_logic import lookup_barcode_openfoodfacts
                bc_info = lookup_barcode_openfoodfacts(text.strip())
                if bc_info.get("found"):
                    bc_query = bc_info.get("brands") or bc_info.get("product_name") or ""
                    if bc_query:
                        text = bc_query
                    # Егер құрамда E-кодтар болса және базадан табылмаса кейін пайдаланамыз

            # ── #3 ДИАЛОГ КОНТЕКСТІ (FOLLOW-UP MEMORY) ────────────────────────
            prev_ctx = _get_fresh_entry(_LAST_SEARCH_CONTEXT, chat_id, 900)
            if prev_ctx:
                low_t = text.strip().lower()
                # 3a) Реттік нөмірмен сұрау («біріншісі», «екіншісі», «үшіншісі», «первый», «второй»)
                ord_map = {
                    "бірінші": 0, "1-ші": 0, "первый": 0, "первое": 0, "первая": 0,
                    "екінші": 1, "2-ші": 1, "второй": 1, "второе": 1, "вторая": 1,
                    "үшінші": 2, "3-ші": 2, "третий": 2, "третье": 2, "третья": 2,
                    "төртінші": 3, "4-ші": 3, "четвертый": 3, "четвёртый": 3,
                    "бесінші": 4, "5-ші": 4, "пятый": 4,
                }
                picked_idx = next((idx for kw, idx in ord_map.items() if kw in low_t), None)
                if picked_idx is not None and prev_ctx.get("items") and picked_idx < len(prev_ctx["items"]):
                    has_access, access_reason = check_access(chat_id, is_symbat)
                    if has_access:
                        _send_search_results(
                            chat_id, user_msg_id, [prev_ctx["items"][picked_idx]], text, lang,
                            log_action="followup_pick", placeholder_id=placeholder_id
                        )
                        increment_usage(chat_id)
                        return

                # 3b) Санаттан кейін қаламен нақтылау («Ал Алматыдағылары ше?», «Астанадағысы бар ма?»)
                if prev_ctx.get("category") and len(low_t.split()) <= 5:
                    from search_logic import extract_city_from_text
                    f_city, f_stems = extract_city_from_text(text)
                    if f_city and not any(w in low_t for w in ("халал ма", "харам ба", "e4", "e1", "e3")):
                        go_to_category_followup = (prev_ctx["category"], f_city, f_stems)
                    else:
                        go_to_category_followup = None
                else:
                    go_to_category_followup = None
            else:
                go_to_category_followup = None

            # ── КЛАССИФИКАТОР ────────────────────────────────────────────────
            search_query = text
            go_to_chat = False
            go_to_nearby = False
            nearby_category = None
            go_to_category = go_to_category_followup[0] if go_to_category_followup else None
            go_to_compare = False
            suppress_promo = False

            if not go_to_category and should_classify(text):
                cls_res = classify_query_rich(text)
                action = cls_res.get("action", "search")
                extracted_query = cls_res.get("query", "")
                suppress_promo = bool(cls_res.get("suppress_promo", False))
                if action == "compare":
                    go_to_compare = True
                elif action == "category" and cls_res.get("food_category"):
                    go_to_category = cls_res.get("food_category")
                elif action == "nearby":
                    go_to_nearby = True
                    nearby_category = cls_res.get("food_category")
                elif action == "chat":
                    go_to_chat = True
                elif extracted_query:
                    search_query = extracted_query

            # ── #5 САЛЫСТЫРУ РЕЖИМІ («X пе, әлде Y пе?») ─────────────────────
            if go_to_compare:
                has_access, access_reason = check_access(chat_id, is_symbat)
                if not has_access:
                    if placeholder_id:
                        delete_message(chat_id, placeholder_id)
                    _msg, _markup = _access_denied_msg(lang, access_reason)
                    send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
                    return

                from ai_core import extract_comparison_entities, format_comparison_rich
                entities = extract_comparison_entities(text)
                if len(entities) >= 2:
                    if placeholder_id:
                        delete_message(chat_id, placeholder_id)
                    comp_rich, comp_plain = format_comparison_rich(entities, lang=lang)
                    fb_keys = {"inline_keyboard": [[
                        {"text": t("btn_good", lang), "callback_data": "fb:good:ai"},
                        {"text": t("btn_bad", lang), "callback_data": "fb:bad:ai"},
                    ]]}
                    send_rich_message(
                        chat_id, comp_rich, comp_plain,
                        reply_markup=fb_keys, reply_to_message_id=user_msg_id
                    )
                    save_chat_history(chat_id, "user", text)
                    save_chat_history(chat_id, "model", comp_plain)
                    log_to_bigquery(chat_id, "compare", text, " vs ".join(entities))
                    increment_usage(chat_id)
                    return

            if go_to_category:
                has_access, access_reason = check_access(chat_id, is_symbat)
                if not has_access:
                    if placeholder_id:
                        delete_message(chat_id, placeholder_id)
                    _msg, _markup = _access_denied_msg(lang, access_reason)
                    log_to_bigquery(chat_id, "limit_hit", "category_search", "Лимит бітті")
                    send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
                    return

                from search_logic import search_by_category, extract_city_from_text, get_category_display_title
                from db_core import save_search_session

                if go_to_category_followup:
                    city_name, city_stems = go_to_category_followup[1], go_to_category_followup[2]
                else:
                    city_name, city_stems = extract_city_from_text(text)
                cat_items = search_by_category(go_to_category, city_stems=city_stems, active_only=True, limit=30)
                if not cat_items and city_stems:
                    # Егер нақты қала бойынша табылмаса — бүкіл Қазақстан бойынша іздейміз
                    city_name = None
                    cat_items = search_by_category(go_to_category, city_stems=None, active_only=True, limit=30)

                if placeholder_id:
                    delete_message(chat_id, placeholder_id)

                if cat_items:
                    cat_title = get_category_display_title(go_to_category, lang=lang)
                    if city_name:
                        cat_title = f"{cat_title} — {city_name}"
                    header = f"{cat_title} ({len(cat_items)})"
                    session_id = save_search_session(chat_id, cat_items)
                    _LAST_SEARCH_CONTEXT[chat_id] = {
                        "type": "category", "category": go_to_category, "items": cat_items, "ts": _t.time()
                    }
                    rich_html, reply_text, keyboard = _build_search_results_page_rich(
                        cat_items, 1, 5, session_id=session_id, lang=lang, header_text=header
                    )
                    send_rich_message(
                        chat_id, rich_html, reply_text,
                        reply_markup={"inline_keyboard": keyboard},
                        reply_to_message_id=user_msg_id,
                    )
                    save_chat_history(chat_id, "user", text)
                    save_chat_history(chat_id, "model", reply_text)
                    log_to_bigquery(
                        chat_id, "category_search", text, f"{go_to_category} ({len(cat_items)})", result_count=len(cat_items),
                    )
                    increment_usage(chat_id)
                    return

            if go_to_nearby:
                # #4 ЛОКАЦИЯ + САНАТ: соңғы 30 минуттағы локация сақталса — бірден нәтиже көрсетеміз!
                saved_loc = _get_fresh_entry(_LAST_USER_LOCATION, chat_id, 1800)
                if saved_loc:
                    lat_s, lon_s, _ = saved_loc
                    has_access, access_reason = check_access(chat_id, is_symbat)
                    if has_access:
                        from search_logic import get_nearby_companies_by_category, get_nearby_companies_rich, get_category_display_title
                        from db_core import save_search_session
                        if placeholder_id:
                            delete_message(chat_id, placeholder_id)
                        if nearby_category:
                            cat_nearby = get_nearby_companies_by_category(lat_s, lon_s, category_key=nearby_category, lang=lang)
                            if cat_nearby:
                                cat_title = get_category_display_title(nearby_category, lang=lang)
                                header = (
                                    f"Жақын маңдағы: {cat_title} ({len(cat_nearby)})"
                                    if lang == "kz"
                                    else f"Рядом: {cat_title} ({len(cat_nearby)})"
                                )
                                session_id = save_search_session(chat_id, cat_nearby)
                                _LAST_SEARCH_CONTEXT[chat_id] = {"type": "nearby", "category": nearby_category, "items": cat_nearby, "ts": _t.time()}
                                rich_html, reply_text, keyboard = _build_search_results_page_rich(
                                    cat_nearby, 1, 5, session_id=session_id, lang=lang, header_text=header
                                )
                                send_rich_message(chat_id, rich_html, reply_text, reply_markup={"inline_keyboard": keyboard}, reply_to_message_id=user_msg_id)
                                increment_usage(chat_id)
                                return
                        rich_html, reply_text, markup = get_nearby_companies_rich(lat_s, lon_s, page=1, lang=lang)
                        send_rich_message(chat_id, rich_html, reply_text, reply_markup=markup, reply_to_message_id=user_msg_id)
                        increment_usage(chat_id)
                        return

                if nearby_category:
                    _PENDING_NEARBY_CATEGORY[chat_id] = (nearby_category, _t.time())

                if placeholder_id:
                    delete_message(chat_id, placeholder_id)
                if is_group:
                    loc_msg = (
                        "📍 Чтобы найти ближайшие халяль-заведения, отправьте свою геолокацию в этот чат (через значок скрепки 📎 → Геопозиция)."
                        if lang == "ru"
                        else "📍 Жақын маңдағы халал мекемелерді табу үшін осы топқа геолокацияңызды жіберіңіз (📎 → Геопозиция)."
                    )
                    send_message(chat_id, loc_msg, reply_to_message_id=user_msg_id)
                else:
                    loc_msg = (
                        "📍 Отправьте вашу геолокацию (кнопкой ниже или через 📎 → Геопозиция) — сразу покажу ближайшие халяль-заведения."
                        if lang == "ru"
                        else "📍 Геолокацияңызды жіберіңіз (төмендегі батырмамен немесе 📎 → Геопозиция арқылы) — қасыңыздағы жақын халал мекемелерді бірден көрсетемін."
                    )
                    one_time_loc_kb = {
                        "keyboard": [[{"text": t("btn_location", lang), "request_location": True}]],
                        "resize_keyboard": True,
                        "one_time_keyboard": True,
                    }
                    send_message(chat_id, loc_msg, reply_markup=one_time_loc_kb, reply_to_message_id=user_msg_id)
                log_to_bigquery(chat_id, "nearby_prompt", text, f"Классификатор: nearby ({nearby_category or 'all'})")
                return

            if go_to_chat:
                has_access, access_reason = check_access(chat_id, is_symbat)
                if not has_access:
                    if placeholder_id:
                        delete_message(chat_id, placeholder_id)
                    _msg, _markup = _access_denied_msg(lang, access_reason)
                    log_to_bigquery(chat_id, "limit_hit", "ai_chat", "Лимит бітті")
                    send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
                    return

                ai_reply = chat_with_ai(chat_id, text, is_symbat,
                                        chat_id=chat_id, message_id=user_msg_id,
                                        placeholder_id=placeholder_id,
                                        draft_id=draft_id, lang=lang,
                                        suppress_promo=suppress_promo)
                keys = {"inline_keyboard": [[
                    {"text": t("btn_good", lang), "callback_data": "fb:good:ai"},
                    {"text": t("btn_bad", lang), "callback_data": "fb:bad:ai"}
                ]]}
                if ai_reply is not None:
                    bot_msg_id = send_message(chat_id, ai_reply, reply_markup=keys,
                                              reply_to_message_id=user_msg_id)
                    if bot_msg_id:
                        set_message_reaction(chat_id, bot_msg_id, "👨‍💻")
                save_chat_history(chat_id, "user", text)
                save_chat_history(chat_id, "model", ai_reply or "")
                log_to_bigquery(chat_id, "ai_chat", text, "Классификатор: чат", result_count=0)
                increment_usage(chat_id)
                return

            # ── БІРІНШІ ІЗДЕУ ────────────────────────────────────────────────
            found_items = search_data(search_query)

            if found_items:
                # Базадан тікелей табылды ✅
                has_access, access_reason = check_access(chat_id, is_symbat)
                if not has_access:
                    if placeholder_id:
                        delete_message(chat_id, placeholder_id)
                    _msg, _markup = _access_denied_msg(lang, access_reason)
                    log_to_bigquery(chat_id, "limit_hit", "text_search", "Лимит бітті")
                    send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
                    return

                _send_search_results(chat_id, user_msg_id, found_items, text, lang,
                                     log_action="text_search", placeholder_id=placeholder_id)
                increment_usage(chat_id)

            else:
                # ── AI #1: Іздеу терминін нормализациялау ────────────────────
                has_access, access_reason = check_access(chat_id, is_symbat)
                if not has_access:
                    if placeholder_id:
                        delete_message(chat_id, placeholder_id)
                    _msg, _markup = _access_denied_msg(lang, access_reason)
                    send_message(chat_id, _msg, reply_markup=_markup, reply_to_message_id=user_msg_id)
                    return

                norm_lbl = "Уточняю название..." if lang == "ru" else "Атауы нақтылануда..."
                _update_thinking_indicator(chat_id, draft_id, norm_lbl, placeholder_id=placeholder_id)
                normalized_query = extract_search_term(search_query)
                second_found = []

                if normalized_query:
                    print(f"[AI#1] '{search_query}' → '{normalized_query}'")
                    second_found = search_data(normalized_query)

                if second_found:
                    _send_search_results(chat_id, user_msg_id, second_found, text, lang,
                                         log_action="text_search_normalized",
                                         log_status=f"AI нормализациямен: {normalized_query}",
                                         placeholder_id=placeholder_id)
                    increment_usage(chat_id)

                else:
                    # ── 4D: CLASSIFY → chat па, search па? ───────────────────
                    print(f"[4D] Табылмады, classify_query шақырылады: '{text}'")
                    classify_action, _ = classify_query(text)

                    if classify_action == "chat":
                        print(f"[4D] classify=chat → chat_with_ai()")
                        ai_reply = chat_with_ai(chat_id, text, is_symbat,
                                                chat_id=chat_id, message_id=user_msg_id,
                                                placeholder_id=placeholder_id,
                                                draft_id=draft_id, lang=lang)
                        keys = {"inline_keyboard": [[
                            {"text": t("btn_good", lang), "callback_data": "fb:good:ai"},
                            {"text": t("btn_bad", lang), "callback_data": "fb:bad:ai"}
                        ]]}
                        if ai_reply is not None:
                            bot_msg_id = send_message(chat_id, ai_reply, reply_markup=keys,
                                                      reply_to_message_id=user_msg_id)
                            if bot_msg_id:
                                set_message_reaction(chat_id, bot_msg_id, "👨‍💻")
                        save_chat_history(chat_id, "user", text)
                        save_chat_history(chat_id, "model", ai_reply or "")
                        log_to_bigquery(chat_id, "ai_chat", text, "4D: classify→chat", result_count=0)
                        increment_usage(chat_id)

                    else:
                        print(f"[4D] classify=search → get_not_found_reply()")
                        prep_lbl = "Готовлю ответ..." if lang == "ru" else "Жауап дайындалуда..."
                        _update_thinking_indicator(chat_id, draft_id, prep_lbl, placeholder_id=placeholder_id)
                        not_found_reply = get_not_found_reply(search_query, normalized_query, lang=lang)
                        quote = get_quote("not_found", lang)
                        if quote:
                            not_found_reply += f"\n\n{quote}"
                        nf_rows = []
                        try:
                            from search_logic import detect_category_key_for_item
                            nf_cat = detect_category_key_for_item(text)
                            if nf_cat:
                                alt_lbl = "🔄 Активные халяль-альтернативы" if lang == "ru" else "🔄 Белсенді халал баламалар"
                                nf_rows.append([{"text": alt_lbl, "callback_data": f"alt:{nf_cat}"}])
                        except Exception:
                            pass
                        nf_rows.append([
                            {"text": t("btn_good", lang), "callback_data": "fb:good:ai"},
                            {"text": t("btn_bad", lang), "callback_data": "fb:bad:ai"}
                        ])
                        keys = {"inline_keyboard": nf_rows}
                        if placeholder_id:
                            delete_message(chat_id, placeholder_id)
                        send_message(chat_id, not_found_reply, reply_markup=keys,
                                     reply_to_message_id=user_msg_id)
                        save_chat_history(chat_id, "user", text)
                        save_chat_history(chat_id, "model", not_found_reply)
                        log_to_bigquery(chat_id, "not_found", text,
                                        f"4D: classify→search, табылмады (normalized: {normalized_query})", result_count=0)
                        increment_usage(chat_id)


# ── ІЗДЕУ НӘТИЖЕЛЕРІН ЖІБЕРУ (ортақ хелпер) ───────────────────────────────

def _send_search_results(chat_id, user_msg_id, found_items, original_text, lang,
                          log_action="text_search", log_status=None, placeholder_id=None):
    """1 немесе бірнеше нәтижені форматтап жіберетін ортақ функция"""
    # Placeholder-ді нәтижеден бұрын жоямыз — жаңа хабарламада эффект ойнау үшін
    if placeholder_id:
        delete_message(chat_id, placeholder_id)

    # Қала сүзгісі + филиалдарды бөлу (1+ мекеме: агент, жылдам жол, классикалық іздеу — барлығында бірдей!)
    if log_action in ("text_search", "ai_normalized_search", "barcode_search") and chat_id and chat_id > 0:
        companies_only = [i for i in found_items if i.get("type") == "Мекеме"]
        if len(companies_only) >= 1:
            eff_city = ""
            eff_stems = None
            try:
                import time as _t
                from search_logic import extract_city_from_text
                from agent_tools import _detect_distinct_cities, _match_company_city
                query_city, query_stems = extract_city_from_text(original_text)
                saved_city = get_user_city(chat_id) if chat_id != SYMBAT_ID else None
                eff_city = query_city or saved_city or ""
                distinct_cities = _detect_distinct_cities(companies_only)
                if not eff_city and len(distinct_cities) >= 2:
                    _PENDING_CITY_REQUERY[chat_id] = (original_text, _t.time())
                    if lang == "ru":
                        rich_ask = (
                            "<h3>Укажите ваш город</h3>\n"
                            "<p>У этого заведения есть филиалы в нескольких городах Казахстана.</p>\n"
                            "<hr/>\n"
                            "<p>Напишите название вашего города (например, <b>Астана</b> или <b>Алматы</b>) "
                            "или выберите его кнопкой ниже — я сохраню город и буду показывать филиалы только в нём.</p>"
                        )
                        fb_ask = (
                            "<b>Укажите ваш город</b>\n\n"
                            "У этого заведения есть филиалы в нескольких городах.\n"
                            "Напишите ваш город или выберите его ниже — я сохраню его и покажу только нужные филиалы."
                        )
                        city_btn = [[{"text": "Выбрать город", "callback_data": "settings:city"}]]
                    else:
                        rich_ask = (
                            "<h3>Қалаңызды көрсетіңіз</h3>\n"
                            "<p>Бұл мекеменің Қазақстанның бірнеше қаласында филиалдары бар.</p>\n"
                            "<hr/>\n"
                            "<p>Қай қалада тұратыныңызды жазып жіберіңіз (мысалы, <b>Астана</b> немесе <b>Алматы</b>) "
                            "немесе төменнен таңдаңыз — қалаңызды сақтап алып, тек сіздің қалаңыздағы филиалдарын көрсетемін.</p>"
                        )
                        fb_ask = (
                            "<b>Қалаңызды көрсетіңіз</b>\n\n"
                            "Бұл мекеменің бірнеше қалада филиалдары бар.\n"
                            "Қалаңызды жазып жіберіңіз немесе төменнен таңдаңыз — сақтап алып, тек сол қаладағы филиалдарын көрсетемін."
                        )
                        city_btn = [[{"text": "Қаланы таңдау", "callback_data": "settings:city"}]]
                    send_rich_message(
                        chat_id, rich_ask, fb_ask,
                        reply_markup={"inline_keyboard": city_btn},
                        reply_to_message_id=user_msg_id,
                    )
                    return
                elif eff_city:
                    _, eff_stems = extract_city_from_text(eff_city)
                    eff_stems = eff_stems or [eff_city.lower()[:5]]
                    city_matches = [i for i in companies_only if _match_company_city(i, eff_stems)]
                    if city_matches:
                        found_items = city_matches
            except Exception as ce:
                print(f"[_send_search_results] city filter қате: {ce}")

            # Дәл сәйкестік бар болса, ұқсас (fuzzy) артық нәтижелерді (мыс: 'Хани' -> '❓ Bahandi') қоспаймыз
            exact_only = [i for i in found_items if i.get("confidence") == "exact"]
            if exact_only:
                found_items = exact_only

            # Көп-филиалды мекемелерді (Hani, Bahandi, Okadzaki т.б.) жеке-жеке филиалдарға бөлеміз!
            try:
                from agent_tools import _expand_companies_to_branches
                found_items = _expand_companies_to_branches(
                    found_items, city_stems=eff_stems, effective_city=eff_city
                )
            except Exception as be:
                print(f"[_send_search_results] branch expand қате: {be}")

    # Fuzzy-іздеу 2..5 үміткер қайтарса (дәл сәйкестік жоқ болса) — gemini-decision-2 арқылы нақтылау
    if 2 <= len(found_items) <= 5 and all(i.get("confidence") != "exact" for i in found_items):
        try:
            from decision_engine import disambiguate_search_candidates
            dis = disambiguate_search_candidates(original_text, found_items)
            if dis.get("ok") and dis.get("matched_item"):
                print(f"[fuzzy_disambig] '{original_text}' → '{dis['matched_item'].get('title')}' (conf={dis['confidence']:.2f})")
                found_items = [dis["matched_item"]]
        except Exception as e:
            print(f"[fuzzy_disambig] Қате: {e}")

    if len(found_items) == 1:
        confidence = found_items[0].get('confidence', 'exact')
        reply_text, markup = format_detail_message(found_items[0], confidence=confidence,
                                                   query_text=original_text, lang=lang)
        effect = None
        reaction = None
        status_text = found_items[0].get("status", "")
        if "Белсенді" in status_text or "Рұқсат" in status_text:
            effect = EFFECT_HALAL
            reaction = "🎉"
        elif "Мерзімі" in status_text or "⚠️" in status_text or "Қайтарып" in status_text or "🚫" in status_text:
            effect = EFFECT_EXPIRED
            reaction = "👎"
        elif confidence == 'fuzzy':
            reaction = "🤔"

        rich_html = format_detail_rich_html(found_items[0], confidence=confidence,
                                            query_text=original_text, lang=lang)
        bot_msg_id = send_rich_message(chat_id, rich_html, reply_text,
                                       reply_markup=markup, message_effect_id=effect,
                                       reply_to_message_id=user_msg_id)
        if reaction and bot_msg_id:
            set_message_reaction(chat_id, bot_msg_id, reaction)

        save_chat_history(chat_id, "user", original_text)
        save_chat_history(chat_id, "model", reply_text)
        log_to_bigquery(chat_id, log_action, original_text,
                        log_status or f"Табылды (1/{confidence})", result_count=1, confidence=confidence)
    else:
        import time as _t
        exact_items = [i for i in found_items if i.get('confidence') == 'exact']
        fuzzy_items = [i for i in found_items if i.get('confidence') == 'fuzzy']
        all_items = exact_items + fuzzy_items
        from db_core import save_search_session
        session_id = save_search_session(chat_id, all_items)
        _LAST_SEARCH_CONTEXT[chat_id] = {"type": "search", "category": None, "items": all_items, "ts": _t.time()}
        rich_html, reply_text, keyboard = _build_search_results_page_rich(
            all_items, 1, 5, session_id=session_id, lang=lang
        )
        bot_msg_id = send_rich_message(chat_id, rich_html, reply_text,
                                       reply_markup={"inline_keyboard": keyboard},
                                       reply_to_message_id=user_msg_id)
        if bot_msg_id:
            set_message_reaction(chat_id, bot_msg_id, "🤔")
        save_chat_history(chat_id, "user", original_text)
        save_chat_history(chat_id, "model", reply_text)
        log_to_bigquery(chat_id, log_action, original_text,
                        log_status or f"Табылды (Көп/{len(all_items)})", result_count=len(all_items))


# ── ІЗДЕУ НӘТИЖЕЛЕРІ ПАГИНАЦИЯСЫ ───────────────────────────────────────────

def _build_search_results_page_rich(all_items, page, per_page, session_id=None, query_text="", lang="kz", header_text=None):
    """
    Көп нәтиже табылғанда Rich HTML (<h2>, <h4>, <hr/>, <footer>) + fallback HTML
    және бір қатардағы статус түсті сандық батырмалар + түссіз пагинация қайтарады.
    """
    import math
    import html as _html
    from formatters import format_short_address, status_button_style

    total = len(all_items)
    total_pages = math.ceil(total / per_page) if total > 0 else 1
    if page > total_pages: page = total_pages
    if page < 1: page = 1
    start = (page - 1) * per_page
    items = all_items[start:start + per_page]

    if header_text:
        fallback_text = header_text
        rich_parts = [f"<p>{header_text.strip()}</p>"]
    else:
        fallback_text = t("search_results_header", lang, total=total, page=page, total_pages=total_pages)
        title_lbl = f"Найденные варианты ({total})" if lang == "ru" else f"Табылған нұсқалар ({total})"
        page_lbl = f"{page}/{total_pages} стр." if lang == "ru" else f"{page}/{total_pages} бет"
        rich_parts = [f"<h2>{title_lbl}</h2>", f"<footer>{page_lbl}</footer>"]

    rich_parts.append("<hr/>")

    num_row = []
    for i, item in enumerate(items):
        idx = start + i + 1
        confidence = item.get('confidence', 'exact')
        prefix = "❓ " if confidence == 'fuzzy' else ""
        clean_title = clean_display_title(item['title'])
        safe_title = _html.escape(clean_title, quote=False)

        if item['type'] == 'Мекеме':
            short_addr = format_short_address(item.get('address', ''), lang=lang)
            desc_text = _html.escape(short_addr, quote=False) if short_addr else ""
        else:
            desc_text = _html.escape(_html.unescape(str(item.get('desc', ''))), quote=False)

        if i > 0:
            rich_parts.append("<hr/>")

        rich_parts.append(f"<h4>{idx}. {prefix}{safe_title}</h4>")
        if desc_text:
            rich_parts.append(f"<p>{desc_text}</p>")
        if confidence == 'fuzzy':
            fuzzy_txt = "Похожий результат (не точное совпадение)" if lang == "ru" else "Ұқсас нәтиже (нақты сәйкес емес)"
            rich_parts.append(f"<footer>{fuzzy_txt}</footer>")

        fallback_text += f"<b>{idx}. {prefix}{safe_title}</b>\n"
        if desc_text:
            fallback_text += f"{desc_text}\n"
        if confidence == 'fuzzy':
            fallback_text += t("search_fuzzy_note", lang)
        fallback_text += "\n"

        t_code = "c" if item['type'] == "Мекеме" else "i"
        btn_style = status_button_style(item.get('status', ''), confidence=confidence)
        num_row.append({
            "text": str(idx),
            "callback_data": f"itm:{t_code}:{item['id']}",
            "style": btn_style
        })

    keyboard = []
    if num_row:
        keyboard.append(num_row)

    if session_id:
        nav = []
        if page > 1:
            nav.append({"text": t("btn_back", lang),
                        "callback_data": f"srch:{page-1}:{session_id}"})
        if page < total_pages:
            nav.append({"text": t("btn_next", lang),
                        "callback_data": f"srch:{page+1}:{session_id}"})
        if nav:
            keyboard.append(nav)

    if total >= 2 and any(it.get("type") == "Мекеме" for it in items):
        if session_id and not header_text:
            near_lbl = "📍 Найти ближайший филиал" if lang == "ru" else "📍 Ең жақын филиалды табу"
            keyboard.append([{"text": near_lbl, "callback_data": "loc_nearest"}])
        hint_txt = (
            "Нажмите номер, напишите улицу или нажмите «📍 Найти ближайший филиал»."
            if lang == "ru"
            else "Нөмірін басыңыз, көше атауын жазыңыз немесе «📍 Ең жақын филиалды табу» батырмасын басыңыз."
        )
        rich_parts.append("<hr/>")
        rich_parts.append(f"<footer>{hint_txt}</footer>")
        fallback_text += f"<i>{hint_txt}</i>\n"

    return "\n".join(rich_parts), fallback_text, keyboard


def _build_search_results_page(all_items, page, per_page, session_id=None, query_text="", lang="kz", header_text=None):
    _, fallback_text, keyboard = _build_search_results_page_rich(
        all_items, page, per_page, session_id=session_id,
        query_text=query_text, lang=lang, header_text=header_text
    )
    return fallback_text, keyboard


def handle_my_chat_member(my_chat_member):
    """Боттың чаттағы статусы өзгергенде (топқа қосу, бұғаттау т.б.) қатесіз өңдеу."""
    chat = my_chat_member.get("chat", {})
    chat_id = chat.get("id")
    chat_type = chat.get("type")
    new_status = my_chat_member.get("new_chat_member", {}).get("status")
    print(f"[my_chat_member] chat_id={chat_id}, type={chat_type}, new_status={new_status}")

