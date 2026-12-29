from bot_sender import send_message, send_rich_message, edit_rich_message, send_photo_message, edit_message, edit_reply_markup, answer_callback, set_message_reaction
from db_core import set_user_gender, log_to_bigquery, get_item_by_id, get_search_session, get_user_language, set_user_language, get_user_city, set_user_city
from translations import t
from search_logic import get_nearby_companies, extract_coords
from formatters import format_detail_message, format_detail_rich_html

EFFECT_HALAL = "5046509860389126442"
EFFECT_EXPIRED = "5104858069142078462"

_SETTINGS_CITIES = [
    "Алматы", "Астана", "Шымкент",
    "Қарағанды", "Ақтөбе", "Атырау",
    "Ақтау", "Тараз", "Павлодар",
    "Өскемен", "Семей", "Қостанай",
    "Қызылорда", "Орал", "Түркістан",
    "Петропавл", "Көкшетау", "Талдықорған",
]

def handle_callback(cb):
    user_id = cb["from"]["id"]
    data = cb["data"]
    lang = get_user_language(user_id)

    is_inline = "inline_message_id" in cb
    if is_inline:
        chat_id = None
        message_id = None
        inline_msg_id = cb["inline_message_id"]
    else:
        chat_id = cb["message"]["chat"]["id"]
        message_id = cb["message"]["message_id"]
        inline_msg_id = None

    if data.startswith("tl:") or data.startswith("tx:"):
        import re as _re
        if _re.match(r"^t[lx]:[0-9a-f]{48}$", data):
            from db_core import db as _fs_db
            import mobile_auth
            doc_id = data[3:]
            if data.startswith("tl:"):
                ok = mobile_auth.confirm_tg_login(_fs_db, doc_id, cb.get("from") or {})
                msg_txt = (
                    ("✅ Вход подтверждён! Можете вернуться в приложение." if lang == "ru" else "✅ Кіру расталды! Қосымшаға орала беріңіз.")
                    if ok
                    else ("Срок ссылки для входа истёк." if lang == "ru" else "Кіру сілтемесінің мерзімі өтіп кетті.")
                )
            else:
                ok = mobile_auth.reject_tg_login(_fs_db, doc_id)
                msg_txt = (
                    ("❌ Вход отменён." if lang == "ru" else "❌ Кіру тоқтатылды.")
                    if ok
                    else ("Срок ссылки для входа истёк." if lang == "ru" else "Кіру сілтемесінің мерзімі өтіп кетті.")
                )
            answer_callback(cb["id"])
            if chat_id and message_id:
                edit_message(chat_id, message_id, msg_txt)
            return

    # --- ТІЛ ТАҢДАУ ---
    if data.startswith("lang:"):
        chosen_lang = data.split(":")[1]
        answer_callback(cb["id"])
        set_user_language(user_id, chosen_lang)
        lang = chosen_lang
        welcome_text = t('welcome_new', lang, name=cb["from"].get("first_name", ""))
        gender_markup = {"inline_keyboard": [[
            {"text": t('ask_gender_male', lang), "callback_data": "gender:male"},
            {"text": t('ask_gender_female', lang), "callback_data": "gender:female"}
        ]]}
        edit_message(chat_id, message_id, welcome_text, gender_markup)

    # --- БАПТАУЛАРДАН ТІЛ ӨЗГЕРТУ ---
    elif data == "settings:language":
        answer_callback(cb["id"])
        kz_btn = (
            {"text": "Қазақша ✓", "disabled": {}}
            if lang == "kz"
            else {"text": "Қазақша", "callback_data": "lang_change:kz"}
        )
        ru_btn = (
            {"text": "Русский ✓", "disabled": {}}
            if lang == "ru"
            else {"text": "Русский", "callback_data": "lang_change:ru"}
        )
        lang_markup = {"inline_keyboard": [[kz_btn, ru_btn]]}
        edit_message(chat_id, message_id, "<b>Тілді таңдаңыз / Выберите язык</b>", lang_markup)

    elif data.startswith("lang_change:"):
        chosen_lang = data.split(":")[1]
        answer_callback(cb["id"])
        set_user_language(user_id, chosen_lang)
        lang = chosen_lang
        ok_text = "✅ Тіл өзгертілді: <b>Қазақша</b>" if chosen_lang == 'kz' else "✅ Язык изменён: <b>Русский</b>"
        edit_message(chat_id, message_id, ok_text)
        from handlers_message import _main_keyboard
        from bot_sender import send_message as _send_msg
        _send_msg(chat_id, ok_text, reply_markup=_main_keyboard(chosen_lang))

    # --- БАПТАУЛАРДАН ҚАЛА ТАҢДАУ / ӨЗГЕРТУ ---
    elif data == "settings:city":
        answer_callback(cb["id"])
        cur_city = get_user_city(user_id) or ""
        rows = []
        row = []
        for c_name in _SETTINGS_CITIES:
            lbl = f"{c_name} ✓" if c_name == cur_city else c_name
            row.append({"text": lbl, "callback_data": f"city_change:{c_name}"})
            if len(row) == 3:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        clear_lbl = "Все города (сбросить)" if lang == "ru" else "Барлық қалалар (тазалау)"
        rows.append([{"text": clear_lbl, "callback_data": "city_change:clear"}])
        prompt = (
            "<b>Выберите ваш город</b>\n\nПосле выбора бот будет показывать филиалы только в вашем городе."
            if lang == "ru"
            else "<b>Қалаңызды таңдаңыз</b>\n\nТаңдаған соң бот алдағы барлық сұрауларда тек сіздің қалаңыздағы филиалдарды көрсетеді."
        )
        edit_message(chat_id, message_id, prompt, {"inline_keyboard": rows})

    elif data.startswith("city_change:"):
        chosen = data.split(":", 1)[1].strip()
        answer_callback(cb["id"])
        if chosen == "clear":
            set_user_city(user_id, "")
            ok_text = (
                "Қала сүзгісі тазартылды. Енді барлық қалалардағы филиалдар көрсетіледі."
                if lang == "kz"
                else "Фильтр города сброшен. Теперь будут показаны филиалы по всему Казахстану."
            )
        else:
            set_user_city(user_id, chosen)
            ok_text = (
                f"✅ Қалаңыз сақталды: <b>{chosen}</b>\n\nЕнді бот алдағы сұрауларда тек осы қаладағы филиалдарды көрсетеді."
                if lang == "kz"
                else f"✅ Ваш город сохранён: <b>{chosen}</b>\n\nТеперь бот будет показывать филиалы именно в этом городе."
            )
        edit_message(chat_id, message_id, ok_text)

    elif data.startswith("settings:"):
        action = data.split(":")[1]
        answer_callback(cb["id"])
        if action == "gender":
            if lang == "ru":
                gender_text = "<b>Изменить пол</b>\n\nВыберите ваш пол:"
                male_btn, female_btn = "Мужской", "Женский"
            else:
                gender_text = "<b>Жынысты өзгерту</b>\n\nЖынысыңызды таңдаңыз:"
                male_btn, female_btn = "Ер азамат", "Нәзік жанды"
            gender_markup = {"inline_keyboard": [[
                {"text": male_btn, "callback_data": "gender:male"},
                {"text": female_btn, "callback_data": "gender:female"}
            ]]}
            edit_message(chat_id, message_id, gender_text, gender_markup)

    elif data.startswith("gender:"):
        gender_val = data.split(":")[1]
        gender_kz = "Ер" if gender_val == "male" else "Әйел"
        answer_callback(cb["id"])
        from handlers_message import _main_keyboard
        if lang == 'kz':
            success_text = ("Рақмет, сақталды! 👍\n\nЕнді бастайық 🚀\n"
                            "Маған кез келген өнімнің атын жазыңыз, суретін жіберіңіз "
                            "немесе жақын маңдағы халал дәмханаларды іздеп көріңіз!")
            menu_text = "Мәзірдегі батырмаларды қолдана аласыз 👇"
        else:
            success_text = ("Спасибо, сохранено! 👍\n\nНачнём 🚀\n"
                            "Напишите название продукта, пришлите фото или найдите "
                            "ближайшие халяльные заведения!")
            menu_text = "Используйте кнопки меню ниже 👇"
        edit_message(chat_id, message_id, success_text)
        send_message(chat_id, menu_text, reply_markup=_main_keyboard(lang))
        set_user_gender(user_id, gender_kz)
        log_to_bigquery(user_id, "set_gender", gender_kz, "Профиль жаңартылды", gender=gender_kz)

    elif data.startswith("srch:"):
        import time
        import html as _html
        import threading
        from formatters import clean_display_title
        t0 = time.perf_counter()
        # answer_callback-ты фонда асинхронды жібереміз, бұғаттамайды
        threading.Thread(target=answer_callback, args=(cb["id"],)).start()
        try:
            import math
            _, page_str, session_id = data.split(":", 2)
            page = int(page_str)
            
            t_sess = time.perf_counter()
            items_meta = get_search_session(session_id)
            dt_sess = time.perf_counter() - t_sess
            print(f"[srch callback] get_search_session орындалу уақыты: {dt_sess:.3f}с (элемент саны={len(items_meta) if items_meta else 0})")

            t_items = time.perf_counter()
            all_items = []
            for m in items_meta:
                t_code = "c" if m["t"] == "Мекеме" else "i"
                item = get_item_by_id(t_code, m["id"])
                if item:
                    item['confidence'] = m.get('c', 'exact')
                    all_items.append(item)
            dt_items = time.perf_counter() - t_items
            print(f"[srch callback] Элементтерді базадан/кэштен жүктеу уақыты: {dt_items:.3f}с")

            from handlers_message import _build_search_results_page_rich
            rich_html, reply_text, keyboard = _build_search_results_page_rich(
                all_items, page, 5, session_id=session_id, lang=lang
            )

            t_edit = time.perf_counter()
            edit_rich_message(chat_id, message_id, rich_html, reply_text, {"inline_keyboard": keyboard})
            dt_edit = time.perf_counter() - t_edit
            print(f"[srch callback] edit_rich_message орындалу уақыты: {dt_edit:.3f}с")
            print(f"[srch callback] ЖАЛПЫ уақыт: {time.perf_counter() - t0:.3f}с")
        except Exception as e:
            print(f"[srch callback] Қате: {e}")

    elif data.startswith("loc:"):
        import threading
        threading.Thread(target=answer_callback, args=(cb["id"],)).start()
        try:
            from search_logic import get_nearby_companies_rich
            _, page_str, lat_str, lon_str = data.split(":", 3)
            rich_html, text, markup = get_nearby_companies_rich(
                float(lat_str), float(lon_str), int(page_str), lang=lang
            )
            edit_rich_message(chat_id, message_id, rich_html, text, markup)
        except Exception as e:
            print(f"[loc callback] Қате: {e}, data={data}")

    elif data == "loc_nearest":
        answer_callback(cb["id"])
        from handlers_message import _main_keyboard
        prompt_txt = (
            "📍 Чтобы найти ближайший филиал из этого списка, нажмите кнопку <b>«📍 Поделиться локацией»</b> ниже."
            if lang == "ru"
            else "📍 Осы тізімдегі сізге ең жақын филиалды табу үшін төмендегі <b>«📍 Орын бөлісу»</b> батырмасын басыңыз."
        )
        send_message(chat_id, prompt_txt, reply_markup=_main_keyboard(lang))

    # ── itm: callback — нәтиже батырмасы басылғанда ─────────────────────────
    elif data.startswith("itm:"):
        import time
        import threading
        t0 = time.perf_counter()
        parts = data.split(":")
        t_code, item_id = parts[1], parts[2]
        print(f"[itm callback] БАСТАЛДЫ: t_code={t_code}, item_id={item_id}, chat_id={chat_id}")

        # UX Оңтайландыру: Telegram-дағы жүктеу белгісін (loading spinner) лезде фонда өшіру
        threading.Thread(target=answer_callback, args=(cb["id"],)).start()
        print(f"[itm callback] answer_callback фонда асинхронды іске қосылды")

        try:
            t_get = time.perf_counter()
            item = get_item_by_id(t_code, item_id)
            dt_get = time.perf_counter() - t_get
            print(f"[itm callback] get_item_by_id орындалу уақыты: {dt_get:.3f}с (нәтиже={'табылды' if item else 'ТАБЫЛМАДЫ'})")

            if not item:
                return

            t_format = time.perf_counter()
            text, markup = format_detail_message(item, confidence='exact',
                                                 lang=lang)
            dt_format = time.perf_counter() - t_format
            print(f"[itm callback] format_detail_message орындалу уақыты: {dt_format:.3f}с (хабарлама ұзындығы={len(text)})")

            effect = None
            reaction = None
            status_text = item.get("status", "")
            if "Белсенді" in status_text or "Рұқсат" in status_text or "Разрешено" in status_text:
                effect = EFFECT_HALAL
                reaction = "🎉"
            elif ("Мерзімі" in status_text or "⚠️" in status_text
                  or "🚫" in status_text or "Қайтарып" in status_text):
                effect = EFFECT_EXPIRED
                reaction = "👎"

            t_send = time.perf_counter()
            # Топтық чаттарда пайдаланушының бастапқы сұранысына тікелей жауап ретінде (reply) жіберу
            reply_to_id = None
            if chat_id != user_id:
                msg_obj = cb.get("message") or {}
                reply_to_id = (msg_obj.get("reply_to_message") or {}).get("message_id") or msg_obj.get("message_id")
                from bot_sender import send_chat_action
                threading.Thread(
                    target=send_chat_action,
                    args=(chat_id, "typing")
                ).start()

            rich_html = format_detail_rich_html(item, confidence='exact',
                                                lang=lang)
            bot_msg_id = send_rich_message(chat_id, rich_html, text,
                                           reply_markup=markup,
                                           message_effect_id=effect,
                                           reply_to_message_id=reply_to_id)
            dt_send = time.perf_counter() - t_send
            print(f"[itm callback] send_rich_message орындалу уақыты: {dt_send:.3f}с (bot_msg_id={bot_msg_id})")

            # Реакция жіберуді фонда асинхронды жібереміз (бұғаттамайды)
            if reaction and bot_msg_id:
                threading.Thread(
                    target=set_message_reaction,
                    args=(chat_id, bot_msg_id, reaction)
                ).start()
                print(f"[itm callback] Реакция фонда жіберілуге бағытталды")

            dt_total = time.perf_counter() - t0
            print(f"[itm callback] ЖАЛПЫ уақыт: {dt_total:.3f}с")

        except Exception as e:
            import traceback
            print(f"[itm callback] EXCEPTION: {e}")
            traceback.print_exc()
            try:
                answer_callback(cb["id"], text="Қате орын алды 😔", show_alert=True)
            except Exception:
                pass

    # --- ХАЛАЛ БАЛАМАЛАР (SMART HALAL ALTERNATIVES) ---
    elif data.startswith("alt:"):
        answer_callback(cb["id"])
        cat_key = data.split(":", 1)[1].strip()
        try:
            from search_logic import search_by_category, get_category_display_title
            from handlers_message import _build_search_results_page_rich
            from db_core import save_search_session

            alt_items = search_by_category(cat_key, active_only=True, limit=25)
            if alt_items:
                cat_title = get_category_display_title(cat_key, lang=lang)
                header = (
                    f"Белсенді халал баламалар — {cat_title} ({len(alt_items)})"
                    if lang == "kz"
                    else f"Активные халяль-альтернативы — {cat_title} ({len(alt_items)})"
                )
                session_id = save_search_session(chat_id, alt_items)
                rich_html, reply_text, keyboard = _build_search_results_page_rich(
                    alt_items, 1, 5, session_id=session_id, lang=lang, header_text=header
                )
                send_rich_message(chat_id, rich_html, reply_text, reply_markup={"inline_keyboard": keyboard})
            else:
                msg_empty = (
                    "Бұл санатта белсенді сертификаты бар баламалар табылмады."
                    if lang == "kz"
                    else "В этой категории активных альтернатив не найдено."
                )
                send_message(chat_id, msg_empty)
        except Exception as e:
            print(f"[alt callback] Қате: {e}")

    # --- AI FEEDBACK ---
    elif data == "fb:good:ai":
        answer_callback(cb["id"])
        done_btn = [{"text": f"✓ {t('feedback_thanks', lang)}", "disabled": {}}]
        edit_reply_markup(chat_id, message_id, {"inline_keyboard": [done_btn]}, inline_msg_id)
        log_to_bigquery(user_id, "feedback", "👍 AI жауабы пайдалы", "Кері байланыс")

    elif data == "fb:bad:ai":
        answer_callback(cb["id"])
        new_kb = [
            [{"text": t("btn_bad_info", lang), "callback_data": "fb:reason:info:ai"}],
            [{"text": t("btn_bad_ai", lang), "callback_data": "fb:reason:ai:ai"}],
            [{"text": t("btn_bad_other", lang), "callback_data": "fb:reason:other:ai"}]
        ]
        edit_reply_markup(chat_id, message_id, {"inline_keyboard": new_kb}, inline_msg_id)

    # --- ӨНІМ FEEDBACK ---
    elif data.startswith("fb:good"):
        answer_callback(cb["id"])
        new_kb = []
        if not is_inline:
            existing_kb = cb["message"].get("reply_markup", {}).get("inline_keyboard", [])
            for row in existing_kb:
                new_row = [btn for btn in row if not (btn.get("callback_data", "").startswith("fb:"))]
                if new_row:
                    new_kb.append(new_row)
        else:
            parts = data.split(":")
            if len(parts) >= 5 and parts[2] == "itm":
                t_code, item_id = parts[3], parts[4]
                item = get_item_by_id(t_code, item_id)
                if item and item.get("map_link"):
                    new_kb.append([{"text": t("btn_map", lang), "url": item["map_link"]}])
        new_kb.append([{"text": f"✓ {t('feedback_thanks', lang)}", "disabled": {}}])
        edit_reply_markup(chat_id, message_id, {"inline_keyboard": new_kb}, inline_msg_id)
        log_to_bigquery(user_id, "feedback", "👍 Пайдалы", "Кері байланыс")

    elif data.startswith("fb:bad"):
        answer_callback(cb["id"])
        new_kb = []
        if not is_inline:
            existing_kb = cb["message"].get("reply_markup", {}).get("inline_keyboard", [])
            for row in existing_kb:
                url_row = [btn for btn in row if "url" in btn]
                if url_row:
                    new_kb.append(url_row)
        else:
            parts = data.split(":")
            if len(parts) >= 5 and parts[2] == "itm":
                t_code, item_id = parts[3], parts[4]
                item = get_item_by_id(t_code, item_id)
                if item and item.get("map_link"):
                    new_kb.append([{"text": t("btn_map", lang), "url": item["map_link"]}])
        suffix = data[7:]
        new_kb.append([{"text": t("btn_bad_info", lang),
                        "callback_data": f"fb:reason:info:{suffix}"}])
        new_kb.append([{"text": t("btn_bad_ai", lang),
                        "callback_data": f"fb:reason:ai:{suffix}"}])
        new_kb.append([{"text": t("btn_bad_other", lang),
                        "callback_data": f"fb:reason:other:{suffix}"}])
        edit_reply_markup(chat_id, message_id, {"inline_keyboard": new_kb}, inline_msg_id)

    elif data.startswith("fb:reason:"):
        parts = data.split(":")
        reason_code = parts[2]
        reason_text = ("Қате ақпарат" if reason_code == "info"
                       else "ЖИ қатесі" if reason_code == "ai"
                       else "Басқа")
        answer_callback(cb["id"])
        new_kb = []
        if not is_inline:
            existing_kb = cb["message"].get("reply_markup", {}).get("inline_keyboard", [])
            for row in existing_kb:
                url_row = [btn for btn in row if "url" in btn]
                if url_row:
                    new_kb.append(url_row)
        else:
            if len(parts) >= 6 and parts[3] == "itm":
                t_code, item_id = parts[4], parts[5]
                item = get_item_by_id(t_code, item_id)
                if item and item.get("map_link"):
                    new_kb.append([{"text": t("btn_map", lang), "url": item["map_link"]}])
        new_kb.append([{"text": f"✓ {t('feedback_fixed', lang)}", "disabled": {}}])
        edit_reply_markup(chat_id, message_id, {"inline_keyboard": new_kb}, inline_msg_id)
        log_to_bigquery(user_id, "feedback", f"👎 Қате ({reason_text})", "Кері байланыс")

        # Фонда gemini-decision-1 арқылы шағымды автоматты санаттау және маңыздылығын бағалау
        bot_excerpt = ""
        if not is_inline and isinstance(cb.get("message"), dict):
            bot_excerpt = cb["message"].get("text") or cb["message"].get("caption") or ""
        def _run_triage():
            try:
                from decision_engine import triage_feedback
                tr = triage_feedback(reason_code, context_text=data, bot_reply_excerpt=bot_excerpt)
                if tr.get("ok"):
                    print(
                        f"[feedback_triage] user={user_id} category={tr['category']} "
                        f"severity={tr['severity']:.2f} alert={tr['needs_admin_alert']}"
                    )
                    if tr.get("needs_admin_alert"):
                        log_to_bigquery(
                            user_id,
                            "feedback_alert",
                            f"{tr['category']} (sev={tr['severity']:.2f})",
                            bot_excerpt[:200],
                        )
            except Exception as te:
                print(f"[feedback_triage] Қате: {te}")
        import threading
        threading.Thread(target=_run_triage, daemon=True).start()

