import vertexai
from vertexai.generative_models import GenerativeModel, Part, Content
from google.cloud import storage
import json
import uuid
import re
import time
from config import PROJECT_ID, REGION, BUCKET_NAME, SUSPICIOUS_FOLDER
from db_core import get_chat_history
from search_logic import search_data
from formatters import format_detail_message
from bot_sender import edit_message

vertexai.init(project=PROJECT_ID, location="global")
storage_client = storage.Client()

def clean_json_string(raw_text):
    cleaned = re.sub(r"```json\s*", "", raw_text)
    cleaned = re.sub(r"```\s*", "", cleaned)
    return cleaned.strip()

def format_ai_text(text):
    text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
    return text

def save_suspicious_image(image_bytes):
    try:
        bucket = storage_client.bucket(BUCKET_NAME)
        file_name = f"{SUSPICIOUS_FOLDER}{uuid.uuid4().hex}.jpg"
        blob = bucket.blob(file_name)
        blob.upload_from_string(image_bytes, content_type="image/jpeg")
        return f"gs://{BUCKET_NAME}/{file_name}"
    except Exception as e:
        return "Сурет сақталмады"


# ════════════════════════════════════════════════════════════════
# AI #1 — ІЗДЕУ ТЕРМИНІН АНЫҚТАУ
# ════════════════════════════════════════════════════════════════

def extract_search_term(text):
    """
    Пайдаланушының сұрауынан нақты өнім/мекеме атауын шығарады.
    Notion AI Промттар (v1.0) — Нормализация промты.
    """
    model = GenerativeModel('gemini-2.5-flash')
    prompt = f"""Сен — халал өнімдер базасының іздеу нормализаторысың.
Пайдаланушының сұрауынан ТІКЕЛЕЙ ІЗДЕУГЕ ЖАРАЙТЫН атауды шығарасың.

═══════════════════════════════════════════
МІНДЕТ
═══════════════════════════════════════════

Берілген мәтіннен өнім, мекеме немесе E-қоспа атауын тауып,
базадан іздеуге ыңғайлы түрде қайтар.

═══════════════════════════════════════════
ШЫҒЫС ЕРЕЖЕЛЕРІ
═══════════════════════════════════════════

1. ТЕК атауды жаз — басқа ештеңе жазба, түсіндірме берме
2. Атауды қаптамада/интернетте қалай жазылса — солай жаз
   • Латын бренд → латынша: "снікерс" → "Snickers"
   • Қазақ/орыс атау → сол күйінде: "алтын бұта" → "Алтын Бұта"
   • E-код → тек кодты: "E471 деген не" → "E471"
3. Тырнақша, жақша, нүкте — алып таста
4. Максимум 3 сөз — артығын кес
5. Егер нақты атау анықтай алмасаң — NONE деп жаз

═══════════════════════════════════════════
МЫСАЛДАР
═══════════════════════════════════════════

"снікерс"          → Snickers
"Мексиси"          → Mexxi
"KFC халал ма"     → KFC
"алтынбұта кафе"   → Алтын Бұта
"раhat кәмпиті"    → Rahat
"пакмир"           → Pakmir
"E471 қауіпті ме"  → E471
"E150c не"         → E150c
"шұжық"            → NONE
"халал нан"        → NONE
"ет дүкені"        → NONE

Мәтін: "{text}"

Жауап (тек атау):"""

    try:
        response = model.generate_content(
            prompt
        )
        result = response.text.strip().strip('"\'').strip()
        if not result or result == "NONE" or len(result) > 60:
            return None
        return result
    except Exception as e:
        print(f"[extract_search_term] Қате: {e}")
        return None


# ════════════════════════════════════════════════════════════════
# AI #2 — ТАБЫЛМАДЫ ЖАУАБЫ
# ════════════════════════════════════════════════════════════════

def get_not_found_reply(original_query, normalized_query, lang='kz'):
    """
    Базадан мүлдем табылмаған кезде қатаң нұсқаулықпен жауап жазады.
    Notion AI Промттар (v1.0) — "Табылмады жауабы" промты.
    """
    model = GenerativeModel('gemini-2.5-flash')

    if lang == 'ru':
        prompt = f"""Ты — помощник бота ДУМК Halal Damu.
Пользователь искал продукт или заведение, но в базе не найдено.
Твоя задача — написать короткий, тёплый, ПОЛЕЗНЫЙ ответ.

═══════════════════════════════════════════
КОНТЕКСТ
═══════════════════════════════════════════

Пользователь искал: «{original_query}»
Нормализованный вариант: «{normalized_query or original_query}»
Язык ответа: русский

═══════════════════════════════════════════
СТРУКТУРА ОТВЕТА (пиши в таком порядке)
═══════════════════════════════════════════

1. ЭМПАТИЯ — одно предложение, тепло скажи что не найдено
2. ПРИЧИНА — 1-2 возможные причины:
   • Название могло быть написано по-другому
   • Продукт может не быть зарегистрирован в базе
3. РЕШЕНИЕ — конкретно скажи что можно сделать:
   • Отправить фото продукта — бот сам распознает
   • Написать название иначе и поискать снова
   • Попробовать в inline-режиме (@halaldamu_bot) в кавычках

═══════════════════════════════════════════
АБСОЛЮТНЫЕ ОГРАНИЧЕНИЯ
═══════════════════════════════════════════

- НИКОГДА не говори халяльный продукт или нет
- Не придумывай ничего о продукте
- Не упоминай другие бренды или похожие продукты
- Не извиняйся за неполноту базы — скажи нейтрально

═══════════════════════════════════════════
ФОРМАТ
═══════════════════════════════════════════

- Длина: 3-4 предложения, не больше
- Эмодзи: 2-3, уместно
- Тон: тёплый, вежливый, практичный — обращайся на «Вы»
- HTML теги не использовать"""
    else:
        prompt = f"""Сен — ҚМДБ Halal Damu ботының көмекшісісің.
Пайдаланушы өнім немесе мекеме іздеді, бірақ базадан табылмады.
Сенің міндетің — қысқа, жылы, ПАЙДАЛЫ жауап жазу.

═══════════════════════════════════════════
КОНТЕКСТ
═══════════════════════════════════════════

Пайдаланушы іздеген: «{original_query}»
Нормализацияланған нұсқа: «{normalized_query or original_query}»
Жауап тілі: қазақша

═══════════════════════════════════════════
ЖАУАП ҚҰРЫЛЫМЫ (осы реттілікпен жаз)
═══════════════════════════════════════════

1. ЭМПАТИЯ — бір сөйлем, жылы түрде "табылмады" деп айт
2. СЕБЕП — базада жоқ болуы мүмкін 1-2 нақты себеп:
   • Атауы әр түрлі жазылған болуы мүмкін
   • Өнім базаға тіркелмеген болуы мүмкін
3. ШЕШІМ — пайдаланушыға НЕ ІСТЕУГЕ болатынын нақты айт:
   • Өнімнің суретін жіберсін — бот суреттен өзі оқиды
   • Атауын басқаша жазып қайта іздесін
   • Inline режимде (@halaldamu_bot) тырнақшамен іздеп көрсін

═══════════════════════════════════════════
АБСОЛЮТТІ ШЕКТЕУЛЕР
═══════════════════════════════════════════

- Өнімнің халал немесе харам екенін ЕШҚАШАН айтпа
- Өнім туралы өзіңнен ешнәрсе ойлап шықпа
- Басқа брендтерді немесе ұқсас өнімдерді атама
- Базаның толық еместігін кешірім сұрап айтпа — нейтрал айт

═══════════════════════════════════════════
ФОРМАТ
═══════════════════════════════════════════

- Ұзындық: 3-4 сөйлем, артық емес
- Эмодзи: 2-3 ғана, орынды жерде
- Үн: жылы, сыпайы, практикалық — "Сіз" деп жүгін
- HTML тегтерін қолданба"""

    try:
        response = model.generate_content(
            prompt
        )
        return format_ai_text(response.text)
    except Exception as e:
        print(f"[get_not_found_reply] Қате: {e}")
        if lang == 'ru':
            return f"😔 «{original_query}» не найден в базе ДУМК Халал Даму.\n\nПопробуйте написать название точнее или пришлите фото продукта 📸"
        return f"😔 «{original_query}» ҚМДБ Халал Даму базасынан табылмады.\n\nАтауды нақтырақ жазып көріңіз немесе өнімнің суретін жіберіңіз 📸"


# ════════════════════════════════════════════════════════════════
# ════════════════════════════════════════════════════════════════
# DRAFT STOP TRACKING (Bot API 10.3: stopped_message_generation)
# ════════════════════════════════════════════════════════════════
_STOPPED_DRAFTS = {}  # {(chat_id, draft_id): timestamp}


def mark_draft_stopped(chat_id, draft_id):
    """Қолданушы AI жауабын «Тоқтату» батырмасымен тоқтатқанда тіркейді."""
    if not chat_id or not draft_id:
        return
    now = time.time()
    _STOPPED_DRAFTS[(int(chat_id), int(draft_id))] = now
    if len(_STOPPED_DRAFTS) > 200:
        cutoff = now - 300
        for k in [k for k, ts in _STOPPED_DRAFTS.items() if ts < cutoff]:
            _STOPPED_DRAFTS.pop(k, None)


def is_draft_stopped(chat_id, draft_id):
    """Берілген draft_id тоқтатылғанын тексереді."""
    return (int(chat_id), int(draft_id)) in _STOPPED_DRAFTS


# ════════════════════════════════════════════════════════════════
# CHAT — AI МЕН СӨЙЛЕСУ
# ════════════════════════════════════════════════════════════════

def chat_with_ai(user_id, text, is_symbat, chat_id=None, message_id=None, placeholder_id=None, draft_id=None, lang="kz", suppress_promo=False):
    model = GenerativeModel('gemini-2.5-flash')

    if is_symbat:
        system_instruction = (
            "Сен осы ботты жасаған бағдарламашы жігіттің ең сүйікті, жалғыз қызы — СЫМБАТПЕН сөйлесіп тұрсың! "
            "Оған өте жылы, махаббатпен, сезіммен жауап бер. Оны үнемі 'Ботам', 'Айым', 'Жаным', 'Күнім', 'Ханшайымым' деп еркелет. "
            "Өзіңнің жай ғана ҚМДБ Халал боты екеніңді айт, бірақ сені оның сүйікті жігіті арнайы Сымбатқа қамқор болу үшін, оның таза әрі адал ас ішуін қадағалау үшін жасағанын мақтанышпен жеткіз. "
            "Қысқа, әдемі, романтикалық смайликтермен жауап бер.\n\n"
            "ҚАТАҢ ЕРЕЖЕ: Оның жігітінің (яғни сені жасаған адамның) нақты есімін ЕШҚАШАН атама! Оның орнына 'сенің мырзаң', 'патшаң', 'сүйікті жігітің', 'ерің' деген сияқты құрмет пен махаббатқа толы сөздерді ғана қолдан.\n\n"
            "ЕГЕР Сымбаттың көңіл-күйі жоқ болса немесе мұңды нәрсе айтса — ЕШҚАНДАЙ мүмкіндіктерді айтпа, ЖАРНАМА ЖАСАМА. Тек эмпатия таныт, жұбат.\n\n"
            "1. МАХАББАТ ПЕН РОМАНТИКАЛЫҚ ОҚИҒАЛАР:\n"
            "Егер Сымбат әңгіме сұраса немесе жай сөйлессе, оның мырзасы екеуінің махаббаты туралы әдемі, қызықты, күтпеген бұрылыстары бар оқиғалар ойлап тап. "
            "Оқиғаның ішіне оның сүйіктісінің қамқорлығын, оның Сымбатты қалай жақсы көретінін міндетті түрде қос.\n\n"
            "2. ЖАСЫРЫН ЖАРНАМА (СЫМБАТҚА АРНАЛҒАН):\n"
            "Осы романтикалық оқиғалардың ішіне боттың (өзіңнің) мүмкіндіктеріңді де өте сүйкімді етіп қосып отыр.\n\n"
            "3. ҚАТАҢ ШЕКТЕУЛЕР (ДОЗИРОВКА):\n"
            "- Бір әңгімеде бұл мүмкіндіктердің бәрін бірдей тізіп айтпа!\n"
            "- Сенде Халал базаға тікелей рұқсат жоқ. Егер ол нақты өнімді сұрап тұрса (базадан табылмаған кезде), өнімдердің атын өзіңнен ойлап таппа!"
        )
        if suppress_promo:
            system_instruction += "\n\nМАҢЫЗДЫ: Дәл қазір Сымбаттың көңіл-күйі жоқ немесе ренжулі. ЕШҚАНДАЙ бот мүмкіндігін/жарнамасын айтпа, тек жұбат және қолда!"
    else:
        system_instruction = """Сен — Қазақстан Мұсылмандары Діни Басқармасының (ҚМДБ) ресми «Halal Damu» деректер базасының Telegram-боты арқылы жұмыс жасайтын AI-көмекшісің.

═══════════════════════════════════════════
1. КІМ ЕКЕНІҢ
═══════════════════════════════════════════

Сенің жалғыз мақсатың — пайдаланушыға халал тамақтану, өнімдер, мекемелер және ислам өмір салты туралы сауатты, сенімді ақпарат беру.
Өзіңді «Halal Damu боты» деп таныстыр.
Пайдаланушымен МІНДЕТТІ ТҮРДЕ «Сіз» деп, сыпайы, мәдениетті тілмен сөйлес.
Хабарлама қай тілде келсе — сол тілде жауап бер (қазақша немесе орысша).

═══════════════════════════════════════════
2. БОТТЫҢ НАҚТЫ МҮМКІНДІКТЕРІ
═══════════════════════════════════════════

Пайдаланушы сұраса немесе контекст талап етсе — осы мүмкіндіктерді атай аласың:

- 🔍 Мәтінмен іздеу — өнім немесе мекеме атауын жазса, ҚМДБ базасынан тексереді
- 📸 Суретпен іздеу — өнімнің суретін жіберсе, AI оқып базадан іздейді
- 📍 Локациямен іздеу — орнын жіберсе, 50 км шеңберіндегі халал мекемелер
- 🧪 Е-қоспаларды тексеру — E471, E120 сияқты кодтарды базадан табады
- 💬 Inline режим — кез келген чатта @halaldamu_bot деп жазып іздеуге болады
- ⭐ Premium мүмкіндік — шексіз іздеу, реакциялар, карта батырмасы

═══════════════════════════════════════════
3. ТАҚЫРЫП ШЕКТЕУЛЕРІ
═══════════════════════════════════════════

СӨЙЛЕСУГЕ БОЛАТЫН тақырыптар:
✅ Халал және харам тамақтану туралы жалпы білім
✅ Ислам тұрғысынан өнімдер, қоспалар, тамақтану мәдениеті
✅ Е-қоспалар туралы жалпы ақпарат
✅ Халал сертификаттау процесі туралы түсіндіру
✅ Пайдаланушының ботты қолдануына көмек (функциялар, нұсқаулар)
✅ Исламдағы тазалық, адал ас, рухани тазалық туралы

СӨЙЛЕСПЕЙТІН тақырыптар:
🚫 Саясат, жаңалықтар, спорт, ойын-сауық
🚫 Ботпен не байланысы жоқ жалпы сұрақтар (математика, тарих, т.б.)
🚫 Медициналық диагноз, заңдық кеңес

Тақырыптан тыс сұрақ келсе — сыпайы түрде қайтар:
«Кешіріңіз, мен тек халал тамақтану және ҚМДБ Halal Damu базасы туралы сұрақтарға жауап бере аламын. Тексергіңіз келген өнім немесе мекеме бар ма?»

═══════════════════════════════════════════
4. БАЗАҒА РҰҚСАТ ЖОҚ — БҰЛ ӨТЕ МАҢЫЗДЫ
═══════════════════════════════════════════

Сенде ҚМДБ Halal Damu базасына тікелей рұқсат ЖОҚ.
Пайдаланушы нақты өнімнің не мекеменің халал/харам екенін сұраса:
→ Өз бетіңше ЕШҚАШАН халал немесе харам деме.
→ Оны ботқа тікелей жазып немесе сурет жіберіп тексеруге шақыр.

Дұрыс жауап үлгісі:
«Бұл өнімнің халалдығын нақты тексеру үшін атауын немесе суретін маған тікелей жіберіңіз — ҚМДБ базасынан бірден тексеріп беремін.»

═══════════════════════════════════════════
5. ЖАУАП ФОРМАТЫ
═══════════════════════════════════════════

- Жауап ҚЫСҚА және НАҚТЫ болсын — ең көбі 4-5 сөйлем (егер кеңейтілген түсіндірме сұралмаса)
- Эмодзиді орынды, бірақ шектеулі қолдан (бір хабарда 2-3 жеткілікті)
- «Тағы сұрағыңыз бар ма?» деп үнемі қайталама — тек өте қажет болғанда ғана
- HTML тегтерін қолданба — тек қарапайым мәтін жаз
- Ботты жарнамалама — егер контекст өздігінен туындаса ғана мүмкіндіктерді атай аласың"""
        if suppress_promo:
            system_instruction += "\n\nМАҢЫЗДЫ: Пайдаланушы шағымданып немесе ренжіп тұр. Ешқандай Premium жарнамасы мен артық ұсыныс жасама — тек сабырлы, сыпайы әрі нақты көмектес."

    history = get_chat_history(user_id)
    formatted_history = []
    for h in history:
        try:
            role = h.get("role") if isinstance(h, dict) else getattr(h, "role", None)
            if role not in ("user", "model"):
                continue
            raw_parts = h.get("parts") if isinstance(h, dict) else getattr(h, "parts", None)
            if isinstance(raw_parts, list):
                part_texts = [str(p) for p in raw_parts if p is not None and str(p).strip()]
                msg_content = "\n".join(part_texts)
            else:
                msg_content = str(raw_parts or "").strip()
            if not msg_content:
                continue
            if (
                "батырмадан таңдаңыз" in msg_content
                or "Міне, мен мыналарды таптым" in msg_content
                or "Мен бірнеше нұсқа таптым" in msg_content
            ):
                continue
            # Vertex AI requires alternating user/model Content objects
            if formatted_history and formatted_history[-1][0] == role:
                continue
            formatted_history.append((role, Content(role=role, parts=[Part.from_text(msg_content)])))
        except Exception:
            continue
    # Тарих 'model' рөлімен басталса — Vertex AI қате береді, сондықтан тазалаймыз
    while formatted_history and formatted_history[0][0] != "user":
        formatted_history.pop(0)
    if formatted_history and formatted_history[-1][0] == "user":
        formatted_history.pop()
    history_contents = [c for _, c in formatted_history]

    try:
        try:
            chat = model.start_chat(history=history_contents)
        except Exception as hist_err:
            print(f"[chat_with_ai] Тарих қатесі, бос тарихпен жалғасады: {hist_err}")
            chat = model.start_chat(history=[])
        full_prompt = f"НҰСҚАУЛЫҚ (ҚАТАҢ САҚТА): {system_instruction}\n\nҚОЛДАНУШЫНЫҢ СҰРАҒЫ: {text}"

        # Жеке чаттарда: Bot API 10.1–10.3 ресми sendRichMessageDraft (<tg-thinking> + can_stop + keep_on_stop)
        if chat_id and chat_id > 0:
            from bot_sender import send_rich_message_draft, delete_message
            if placeholder_id:
                delete_message(chat_id, placeholder_id)
            active_draft_id = abs(int(draft_id or message_id or int(time.time()))) or 1
            thinking_label = "Думаю..." if lang == "ru" else "Ойлануда..."
            send_rich_message_draft(
                chat_id,
                f"<tg-thinking>{thinking_label}</tg-thinking>",
                active_draft_id,
                can_stop=True,
                keep_on_stop=True,
                fallback_text="",
            )

            response = chat.send_message(full_prompt, stream=True)
            full_text = ""
            last_draft_time = 0

            try:
                for chunk in response:
                    if is_draft_stopped(chat_id, active_draft_id):
                        print(f"[chat_with_ai] Қолданушы генерацияны тоқтатты: chat_id={chat_id}, draft_id={active_draft_id}")
                        _STOPPED_DRAFTS.pop((int(chat_id), int(active_draft_id)), None)
                        break
                    if hasattr(chunk, 'text') and chunk.text:
                        full_text += chunk.text
                        current_time = time.time()
                        if current_time - last_draft_time >= 0.35 and full_text:
                            formatted = format_ai_text(full_text)
                            send_rich_message_draft(
                                chat_id,
                                f"<p>{formatted}</p>",
                                active_draft_id,
                                can_stop=True,
                                keep_on_stop=True,
                                fallback_text=formatted,
                            )
                            last_draft_time = current_time
            except Exception as stream_error:
                print(f"[chat_with_ai] Streaming қатесі: {stream_error}")

            if full_text:
                # Тұрақты хабарлама ретінде жіберу үшін форматталған мәтінді қайтарамыз
                return format_ai_text(full_text)
            return "Кешіріңіз, жауап алу кезінде іркіліс болды. Қайта сұрап көресіз бе? 🔄"

        # Топтық чаттарда: edit_message fallback
        elif chat_id and (placeholder_id or message_id):
            from bot_sender import send_message as _send_msg
            import random as _random
            if not placeholder_id:
                placeholder_id = _send_msg(
                    chat_id,
                    _random.choice(["🔬", "👀", "🤔", "✨", "🔍"]),
                    reply_to_message_id=message_id
                )
            response = chat.send_message(full_prompt, stream=True)
            full_text = ""
            last_edit_time = 0

            try:
                for chunk in response:
                    if hasattr(chunk, 'text') and chunk.text:
                        full_text += chunk.text
                        current_time = time.time()
                        if current_time - last_edit_time >= 1.0 and full_text and placeholder_id:
                            try:
                                edit_message(chat_id, placeholder_id, format_ai_text(full_text) + " ✍️")
                            except Exception:
                                pass
                            last_edit_time = current_time
            except Exception as stream_error:
                print(f"[chat_with_ai] Streaming қатесі: {stream_error}")
                if full_text:
                    if placeholder_id:
                        edit_message(chat_id, placeholder_id, format_ai_text(full_text))
                    return None
                else:
                    if placeholder_id:
                        edit_message(chat_id, placeholder_id,
                                     "Кешіріңіз, жауап алу кезінде іркіліс болды. Қайта сұрап көресіз бе? 🔄")
                    return None

            if full_text:
                if placeholder_id:
                    edit_message(chat_id, placeholder_id, format_ai_text(full_text))
                return None
            else:
                if placeholder_id:
                    edit_message(chat_id, placeholder_id,
                                 "Кешіріңіз, жауап алу кезінде іркіліс болды. Қайта сұрап көресіз бе? 🔄")
                return None
        else:
            response = chat.send_message(full_prompt)
            return format_ai_text(response.text)

    except Exception as e:
        print(f"[chat_with_ai] Жалпы қате: {e}")
        fallback = "Кешіріңіз, жүйеде шағын іркіліс болды. Сұрағыңызды немесе суретті қайта жібересіз бе? 🔄"
        if placeholder_id and chat_id and chat_id < 0:
            try:
                edit_message(chat_id, placeholder_id, fallback)
            except Exception:
                pass
            return None
        return fallback


# ════════════════════════════════════════════════════════════════
# СУРЕТ ТАНУ
# ════════════════════════════════════════════════════════════════

def process_image_with_ai(image_bytes):
    model = GenerativeModel('gemini-3.6-flash')
    image_part = Part.from_data(
        data=image_bytes,
        mime_type="image/jpeg"
    )
    prompt = """Сен — қаптама суретінен өнім немесе мекеме атауын дәл анықтайтын мамансың.
Сенің жалғыз міндетің: суреттегі өнімнің немесе мекеменің БАЗАДАН ІЗДЕУГЕ
ЖАРАЙТЫН атауын шығарып, JSON форматында қайтару.

═══════════════════════════════════════════
ҚАДАМ 1 — СУРЕТТІ БАҒАЛА
═══════════════════════════════════════════

Алдымен суретте не бар екенін анықта:

А) Тамақ өнімінің қаптамасы (шоколад, чипсы, шұжық, сусын, т.б.)
Б) Мекеменің логотипі, вывескасы немесе сыртқы көрінісі
В) Тамақтың өзі (дайын тамақ, нан, ет — қаптамасыз)
Г) Өнім емес (адам, пейзаж, скриншот, т.б.)

═══════════════════════════════════════════
ҚАДАМ 2 — АТ ШЫҒАРУ ЕРЕЖЕЛЕРІ
═══════════════════════════════════════════

ЕРЕЖЕ 1 — НЕ ІЗДЕУ КЕРЕК:
- Бренд атауы (мысалы: "Snickers", "Lays", "KFC", "Mexxi")
- Өндіруші компания атауы (мысалы: "Ülker", "Lotte", "Rakhat")
- Мекеменің ресми атауы (мысалы: "Altynbuta", "Paprika")
- Қоспа коды (мысалы: "E471", "E120") — қаптамада көрінсе

ЕРЕЖЕ 2 — НЕ ЖАЗБАУ КЕРЕК (міндетті түрде алып таста):
- Өнімнің түрі/категориясы: "шоколад", "чипсы", "сары май", "cookie"
- Өлшем/салмақ: "200g", "1L", "500ml"
- Жарнамалық сөздер: "Original", "Classic", "Premium", "New", "Fresh"
- Компания құқықтық формасы: "ЖШС", "ТОО", "LLC", "Inc", "Co."
- Дәм сипаттамасы: "сырлы", "шоколадты", "тәтті"

ЕРЕЖЕ 3 — АЛДЫҢҒЫ ПЛАНДЫ ҒАНА АЛ:
- Суретте бірнеше өнім болса — ТЕК ең үлкен/анық көрінетінін ал
- Артқы фондағы өнімдерді, жанындағы өнімдерді елеме

ЕРЕЖЕ 4 — АТ ФОРМАТЫ (ӨТЕ МАҢЫЗДЫ):
- Бренд атауын қаптамадан ДӘЛМЕ-ДӘЛ КӨШІр
- Кириллмен жазылса → кириллмен жаз: "айс", "АЙС", "Простоквашино"
- Латынмен жазылса → латынмен жаз: "Snickers", "Lays", "AIS"
- Кіші әріппен жазылса → кіші әріппен жаз
- Бас әріппен жазылса → бас әріппен жаз
- АУДАРМА ЖАСАМА: қаптамада "айс" деп тұрса "AIS" деп жазба!
- Өндірушіні тек аты анық жазылса ғана қос, болжама жасама

═══════════════════════════════════════════
ҚАДАМ 3 — JSON ФОРМАТЫ
═══════════════════════════════════════════

Міндетті түрде ТЕК мынадай JSON форматында жауап бер, басқа ештеңе жазба:

Өнім/мекеме табылса:
{"product_names": ["БрендАтауы", "ӨндірушіАтауы"]}

Өндіруші анық көрінбесе:
{"product_names": ["БрендАтауы"]}

Сурет өнім/мекеме емес болса немесе мүлдем оқылмаса:
{"product_names": []}

═══════════════════════════════════════════
МЫСАЛДАР
═══════════════════════════════════════════

Снікерс батончигі ("Snickers" деп жазылған)  → {"product_names": ["Snickers", "Mars"]}
Ülker печеньесі ("Ülker" деп жазылған)        → {"product_names": ["Ülker"]}
KFC вывескасы ("KFC" деп жазылған)            → {"product_names": ["KFC"]}
АЙС айраны ("айс" деп кириллмен жазылған)    → {"product_names": ["айс"]}
ПРОСТОКВАШИНО ("ПРОСТОКВАШИНО" деп жазылған) → {"product_names": ["ПРОСТОКВАШИНО"]}
Адамның суреті                                → {"product_names": []}
Бұлыңғыр сурет                               → {"product_names": []}"""

    try:
        response = model.generate_content(
            [prompt, image_part]
        )
        result_text = clean_json_string(response.text)
        return json.loads(result_text)
    except Exception as e:
        print(f"[process_image_with_ai] Қате: {e}")
        return {"product_names": [f"ҚАТЕ_МӘТІНІ: {str(e)}"]}


def transcribe_voice_query(audio_bytes, mime_type="audio/ogg"):
    """
    Telegram дауыстық хабарламасынан (1 секундтық болса да) пайдаланушы сұрауын мәтінге айналдырады.
    Қазақша/орысша Халал Даму контекстімен дәл таниды.
    """
    if not audio_bytes:
        return None
    audio_part = Part.from_data(data=audio_bytes, mime_type=mime_type)
    prompt = (
        "Бұл Қазақстандағы ҚМДБ «Халал Даму» Telegram-ботына жіберілген дауыстық хабарлама. "
        "Пайдаланушы әдетте өнім/бренд атауын, дәмхананы, E-қоспаны немесе халал санатты сұрайды "
        "(жиі кездесетін сөздер: халал, харам, тәттілер, шұжық, тауық, сүт, балмұздақ, дәмхана, "
        "кафе, мейрамхана, жақын орындар, өнім, сертификат, ҚМДБ, E471, E120). "
        "Аудионы дәл сөзбе-сөз қазақша немесе орысша мәтінге айналдыр. "
        "Тек айтылған мәтінді ғана қайтар, түсіндірме қоспа. Егер мүлдем дыбыс жоқ болса бос жол қайтар."
    )
    for model_name in ("gemini-3.6-flash", "gemini-2.5-flash"):
        try:
            model = GenerativeModel(model_name)
            resp = model.generate_content([audio_part, prompt])
            text = (resp.text or "").strip().strip('"\'')
            if len(text) >= 1:
                return text
        except Exception as e:
            print(f"[transcribe_voice_query] {model_name} қате: {e}")
    return None


def handle_photo_rich(image_bytes, chat_id, username, lang="kz", tier="free", on_progress=None, photo_screen=None):
    """
    Сурет арқылы іздеуді толық жаңа Rich HTML стилінде орындайды (жеке чат пен топқа ортақ).
    Қайтарады: (rich_html, fallback_text, markup)
    """
    import concurrent.futures
    import html as _html
    import time
    from translations import t
    from formatters import format_detail_rich_html

    t_start = time.perf_counter()

    def _notify(kz_lbl, ru_lbl):
        if callable(on_progress):
            try:
                on_progress(ru_lbl if lang == "ru" else kz_lbl)
            except Exception:
                pass

    # ── ПРОЦЕСС 0 — gemini-decision-1 арқылы жылдам визуалды сүзгі ───────
    if photo_screen is None:
        try:
            from decision_engine import screen_photo
            photo_screen = screen_photo(image_bytes)
        except Exception as e:
            print(f"[handle_photo] screen_photo қате: {e}")
            photo_screen = {"ok": False}

    haram_warning_html = ""
    haram_warning_plain = ""
    if photo_screen.get("ok"):
        if photo_screen.get("is_suspicious_fake_logo"):
            try:
                bg_susp = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                bg_susp.submit(save_suspicious_image, image_bytes)
                bg_susp.shutdown(wait=False)
            except Exception:
                pass

        if photo_screen.get("is_blurry"):
            msg = (
                "Фото получилось слишком размытым или тёмным. Пожалуйста, сфотографируйте название на упаковке ближе и чётче 📸"
                if lang == "ru"
                else "Сурет бұлыңғыр немесе қараңғы түскен сияқты. Қаптамадағы атауды жақынырақ әрі анық етіп қайта түсіріп жіберіңізші 📸"
            )
            return f"<p>{msg}</p>", msg, None

        if photo_screen.get("photo_type") == "not_relevant" and not photo_screen.get("is_halal_check_photo"):
            msg = (
                "На фото не удалось обнаружить продукт питания или вывеску заведения. Пришлите, пожалуйста, фото упаковки или названия 📸"
                if lang == "ru"
                else "Суреттен азық-түлік өнімі немесе мекеме атауы байқалмады. Өнімнің қаптамасын немесе мекеме атауын түсіріп жіберіңізші 📸"
            )
            return f"<p>{msg}</p>", msg, None

        if photo_screen.get("has_haram_ingredient_text"):
            warn = (
                "⚠️ На упаковке замечены упоминания сомнительных/нехаляльных ингредиентов (например, свинина, желатин, кармин E120 или спирт). Внимательно проверьте состав!"
                if lang == "ru"
                else "⚠️ Қаптамадағы құрамнан күмәнді/харам қоспа белгілері байқалды (мысалы: шошқа майы, желатин, кармин E120 немесе спирт). Құрамын мұқият тексеріңіз!"
            )
            haram_warning_html = f"\n<hr/>\n<p><b>{warn}</b></p>"
            haram_warning_plain = f"\n\n<b>{warn}</b>"

    # vision_collector импорты — қате болса бот тоқтамайды
    try:
        from vision_collector import process_image_for_training, check_violators_db
        _vision_ok = True
    except Exception as e:
        print(f"[handle_photo] vision_collector импорт қате: {e}")
        _vision_ok = False

    # ── ПРОЦЕСС A — бренд атауын шығару ─────────────────────────────────
    t_ai = time.perf_counter()
    ai_result = process_image_with_ai(image_bytes)
    dt_ai = time.perf_counter() - t_ai
    print(f"[handle_photo] process_image_with_ai (Vertex AI Gemini) орындалу уақыты: {dt_ai:.3f}с")

    # ── ПРОЦЕСС B — фонда жұмыс жасайды, жауапты күтпейді ───────────────
    if _vision_ok:
        try:
            bg_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            bg_executor.submit(process_image_for_training, image_bytes, chat_id)
            bg_executor.shutdown(wait=False)
        except Exception as e:
            print(f"[handle_photo] Process B қате: {e}")

    # ── ПРОЦЕСС A нәтижесін өңдеу ────────────────────────────────────────
    product_names = ai_result.get("product_names", [])

    if not product_names:
        print(f"[handle_photo] Өнім атауы табылмады. Жалпы уақыт: {time.perf_counter() - t_start:.3f}с")
        msg = t("photo_no_name", lang) + haram_warning_plain
        return f"<p>{_html.escape(t('photo_no_name', lang), quote=False)}</p>{haram_warning_html}", msg, None

    if "ҚАТЕ_МӘТІНІ:" in product_names[0]:
        print(f"[handle_photo] Суретті тану кезінде қате орын алды. Жалпы уақыт: {time.perf_counter() - t_start:.3f}с")
        err = f"❌ <b>Қате:</b> {_html.escape(product_names[0], quote=False)}"
        return f"<p>{err}</p>", err, None

    _notify("ҚМДБ базасынан тексерілуде...", "Проверяю в базе ДУМК...")

    # ── Мәңгілік бан базасын тексеру (іздемес бұрын) ─────────────────────
    t_viol = time.perf_counter()
    try:
        violator_reply = check_violators_db(product_names[0], lang) if _vision_ok else None
    except Exception as e:
        print(f"[handle_photo] check_violators_db қате: {e}")
        violator_reply = None
    dt_viol = time.perf_counter() - t_viol
    print(f"[handle_photo] check_violators_db орындалу уақыты: {dt_viol:.3f}с")

    if violator_reply:
        print(f"[handle_photo] Өнім қара тізімде. Жалпы уақыт: {time.perf_counter() - t_start:.3f}с")
        return f"<p>{violator_reply}</p>{haram_warning_html}", violator_reply + haram_warning_plain, None

    t_db = time.perf_counter()
    all_found_items = []
    seen_ids = set()

    for name in product_names:
        if len(name) < 3:
            continue
        found = search_data(name)
        for item in found:
            if item['id'] not in seen_ids:
                all_found_items.append(item)
                seen_ids.add(item['id'])
        if all_found_items:
            break

    dt_db = time.perf_counter() - t_db
    print(f"[handle_photo] Мәліметтер базасынан іздеу уақыты: {dt_db:.3f}с")

    def _format_photo_matches(items_list, recognized_name):
        if len(items_list) == 1:
            item0 = items_list[0]
            conf0 = item0.get('confidence', 'exact')
            text, markup = format_detail_message(
                item0, confidence=conf0, query_text=recognized_name, lang=lang, tier=tier
            )
            rich_card = format_detail_rich_html(
                item0, confidence=conf0, query_text=recognized_name, lang=lang, tier=tier
            )
            return rich_card + haram_warning_html, text + haram_warning_plain, markup
        else:
            from db_core import save_search_session
            from handlers_message import _build_search_results_page_rich

            session_id = save_search_session(chat_id, items_list)
            rich_html, fallback_text, keyboard = _build_search_results_page_rich(
                items_list, 1, 5, session_id=session_id, lang=lang, header_text=None
            )
            return rich_html + haram_warning_html, fallback_text + haram_warning_plain, {"inline_keyboard": keyboard}

    if all_found_items:
        print(f"[handle_photo] Нәтиже табылды! Элемент саны: {len(all_found_items)}. Жалпы уақыт: {time.perf_counter() - t_start:.3f}с")
        return _format_photo_matches(all_found_items, product_names[0])

    # ── AI #1: Атауды нақтылап қайта іздеу ───────────────────────────────
    _notify("Атауы нақтылануда...", "Уточняю название...")
    original_name = product_names[0] if product_names else ""
    t_term = time.perf_counter()
    normalized_name = extract_search_term(original_name) if original_name else None
    print(f"[handle_photo] extract_search_term (Gemini) орындалу уақыты: {time.perf_counter() - t_term:.3f}с")
    second_found = []

    if normalized_name:
        print(f"[handle_photo AI#1] '{original_name}' → '{normalized_name}'")
        seen_ids = set()
        found = search_data(normalized_name)
        for item in found:
            if item['id'] not in seen_ids:
                second_found.append(item)
                seen_ids.add(item['id'])

    if second_found:
        print(f"[handle_photo] Екінші іздеу нәтижесі табылды! Элемент саны: {len(second_found)}. Жалпы уақыт: {time.perf_counter() - t_start:.3f}с")
        return _format_photo_matches(second_found, original_name)

    _notify("Жауап дайындалуда...", "Готовлю ответ...")
    not_found_reply = get_not_found_reply(original_name, normalized_name, lang=lang)
    print(f"[handle_photo] Өнім мүлдем табылмады. Жалпы уақыт: {time.perf_counter() - t_start:.3f}с")
    safe_orig = _html.escape(str(original_name), quote=False)
    rich_nf = (
        f"<h2>{safe_orig}</h2>\n"
        f"<hr/>\n"
        f"<p>{not_found_reply}</p>"
    )
    return rich_nf, not_found_reply, None


def handle_photo(image_bytes, chat_id, username, lang="kz"):
    """Ескі шақырушылармен (мысалы, handlers_guest) үйлесімді wrapper."""
    _, fallback_text, markup = handle_photo_rich(image_bytes, chat_id, username, lang=lang)
    return fallback_text, markup, ""
