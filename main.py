import functions_framework
import time
from config import CRON_SECRET
from updater import update_database
from db_core import clear_cache, load_cache

from handlers_callback import handle_callback
from handlers_inline import handle_inline
from handlers_message import handle_message

# Telegram webhook retry-ды болдырмау үшін update_id кэші.
# Instance ішінде тұрақты: бір instance 10-15 минут тіршілік етеді,
# сол кезде бірдей update_id 2-рет өңделмейді.
_PROCESSED = {}
_PROCESSED_MAX = 500   # кэш өсіп кетпес үшін шек
_SETTINGS_SYNCED = False


def _ensure_bot_settings_synced():
    global _SETTINGS_SYNCED
    if _SETTINGS_SYNCED:
        return
    _SETTINGS_SYNCED = True
    try:
        from config import BOT_TOKEN
        if not BOT_TOKEN:
            return
        from bot_sender import sync_bot_settings
        sync_bot_settings()
    except Exception as e:
        print(f"[main] sync_bot_settings іске қосу қатесі: {e}")


@functions_framework.http
def telegram_webhook(request):
    # Өзіміздің таза Halal Damu HTTP JSON API-і (`/api/v1/*`) — ботты синхрондауды күтпей 10-50мс-та жауап береді!
    req_path = getattr(request, "path", "")
    if isinstance(req_path, str) and req_path.startswith("/api/v1"):
        from clean_api import handle_clean_api_request
        api_resp = handle_clean_api_request(request)
        if api_resp is not None:
            return api_resp

    _ensure_bot_settings_synced()
    if request.method == "GET":
        if CRON_SECRET and request.args.get("cron_key") == CRON_SECRET:
            if str(request.args.get("geocode") or "").strip().lower() in ("1", "true", "yes"):
                from data_enrichment import geocode_missing_enriched_companies
                from db_core import db as _fs_db
                try:
                    max_cnt = max(1, min(1200, int(request.args.get("limit") or 600)))
                except (TypeError, ValueError):
                    max_cnt = 600
                g_stats = geocode_missing_enriched_companies(_fs_db, max_count=max_cnt)
                try:
                    from datetime import datetime, timezone
                    _fs_db.collection("system_meta").document("cache_version").set(
                        {"timestamp": datetime.now(timezone.utc).isoformat()}, merge=True
                    )
                except Exception:
                    pass
                clear_cache()
                load_cache()
                import json as _json
                return _json.dumps({"ok": True, "geocode": g_stats}, ensure_ascii=False), 200
            result = update_database()
            clear_cache()
            print("[Cron] База жаңартылды, кэш тазартылды. Кэшті алдын ала жүктеу (pre-warming) басталды...")
            load_cache()
            print("[Cron] Кэш алдын ала сәтті жүктелді (pre-warming аяқталды).")
            return result, 200
        return "Қате пароль", 403

    if request.method == "POST":
        update = request.get_json(silent=True)
        if not isinstance(update, dict):
            print("[Webhook] Жарамсыз немесе бос JSON сұрауы келді")
            return "OK", 200
        req_type = "unknown"
        if "message" in update: req_type = "message"
        elif "callback_query" in update: req_type = f"callback:{update['callback_query'].get('data', '')}"
        elif "inline_query" in update: req_type = "inline"
        elif "my_chat_member" in update: req_type = "my_chat_member"
        elif "stopped_message_generation" in update: req_type = "stopped_message_generation"
        elif "guest_message" in update: req_type = "guest_message"

        update_id = update.get("update_id")
        print(f"[Webhook Start] update_id={update_id}, type={req_type}")
        t_start = time.perf_counter()

        try:
            # ── WEBHOOK RETRY ҚОРҒАНЫСЫ ──────────────────────────────────────
            # Telegram баяу жауапта update-ті қайта жібереді.
            # update_id бойынша бірдей сұрауды 2-рет өңдемейміз.
            if update_id:
                if update_id in _PROCESSED:
                    print(f"[main] Дубликат update_id={update_id} елемеледі")
                    return "OK", 200
                _PROCESSED[update_id] = time.time()
                # Кэш өсіп кетпес үшін — ескі жазбаларды тазалаймыз
                if len(_PROCESSED) > _PROCESSED_MAX:
                    oldest = sorted(_PROCESSED, key=_PROCESSED.get)[:100]
                    for k in oldest:
                        del _PROCESSED[k]

            # --- Thread Mode (Тақырыптар) қолдауы ---
            message_thread_id = None
            if update:
                if "message" in update:
                    msg_obj = update["message"]
                    chat_type = msg_obj.get("chat", {}).get("type")
                    if chat_type == "private":
                        message_thread_id = msg_obj.get("message_thread_id")
                elif "callback_query" in update:
                    cb_message = update["callback_query"].get("message", {})
                    chat_type = cb_message.get("chat", {}).get("type")
                    if chat_type == "private":
                        message_thread_id = cb_message.get("message_thread_id")

            from bot_sender import message_thread_id_var
            message_thread_id_var.set(message_thread_id)

            if "stopped_message_generation" in update:
                from ai_core import mark_draft_stopped
                stopped = update["stopped_message_generation"]
                stopped_chat_id = (stopped.get("chat") or {}).get("id")
                stopped_draft_id = stopped.get("draft_id")
                mark_draft_stopped(stopped_chat_id, stopped_draft_id)
                print(f"[main] stopped_message_generation: chat_id={stopped_chat_id}, draft_id={stopped_draft_id}")

            elif "guest_message" in update:
                from handlers_guest import handle_guest_message
                handle_guest_message(update["guest_message"])

            elif "callback_query" in update:
                handle_callback(update["callback_query"])

            elif "inline_query" in update:
                handle_inline(update["inline_query"])

            elif "my_chat_member" in update:
                from handlers_message import handle_my_chat_member
                handle_my_chat_member(update["my_chat_member"])

            elif "message" in update:
                handle_message(update["message"])

            dt = time.perf_counter() - t_start
            print(f"[Webhook End] update_id={update_id}, type={req_type} took {dt:.3f}s")

        except Exception as e:
            import traceback
            dt = time.perf_counter() - t_start
            print(f"[Webhook End] update_id={update_id}, type={req_type} FAILED in {dt:.3f}s. Error: {e}")
            traceback.print_exc()

    return "OK", 200
