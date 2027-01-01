import os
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

PRIMARY_CHAT_MODEL = "gemini-3.8-flash"
FALLBACK_CHAT_MODEL = "gemini-4-hydrogen"
VERTEX_FALLBACK_CHAT_MODEL = "gemini-2.5-flash"
TRANSCRIBE_MODEL = "gemini-transcribe-1"
CHAT_MODEL_COOLDOWN_SECONDS = 300  # 5 минут (429/лимит кезінде бос күтпеу үшін)
_CHAT_MODEL_COOLDOWN_UNTIL = {}
_GENAI_CHAT_CLIENT = None
_GENAI_CHAT_CLIENT_KEY = None
_GENAI_TRANSCRIBE_CLIENT = None
_GENAI_TRANSCRIBE_CLIENT_KEY = None


def _get_genai_chat_client():
    """AI Studio (google-genai) клиентін қайтарады (GEMINI_API_KEY болса, 15с таймаутпен)."""
    global _GENAI_CHAT_CLIENT, _GENAI_CHAT_CLIENT_KEY
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if _GENAI_CHAT_CLIENT is not None and _GENAI_CHAT_CLIENT_KEY == api_key:
        return _GENAI_CHAT_CLIENT
    try:
        from google import genai
        _GENAI_CHAT_CLIENT = genai.Client(api_key=api_key, http_options={"timeout": 15000})
        _GENAI_CHAT_CLIENT_KEY = api_key
        return _GENAI_CHAT_CLIENT
    except Exception as e:
        print(f"[chat_with_ai] google-genai client init failed: {e}")
        return None


def _get_genai_transcribe_client():
    """AI Studio v1beta (google-genai) клиентін қайтарады (gemini-transcribe-1 Interactions API үшін)."""
    global _GENAI_TRANSCRIBE_CLIENT, _GENAI_TRANSCRIBE_CLIENT_KEY
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if _GENAI_TRANSCRIBE_CLIENT is not None and _GENAI_TRANSCRIBE_CLIENT_KEY == api_key:
        return _GENAI_TRANSCRIBE_CLIENT
    try:
        from google import genai
        _GENAI_TRANSCRIBE_CLIENT = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta", "timeout": 15000},
        )
        _GENAI_TRANSCRIBE_CLIENT_KEY = api_key
        return _GENAI_TRANSCRIBE_CLIENT
    except Exception as e:
        print(f"[transcribe_voice_query] google-genai v1beta client init failed: {e}")
        return None


def _is_quota_or_rate_limit_error(err):
    msg = str(err).lower()
    return any(tok in msg for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests"))


def _build_genai_contents(history_pairs, user_text):
    try:
        from google.genai import types as gtypes
        contents = []
        for role, msg_text in history_pairs:
            contents.append(gtypes.Content(role=role, parts=[gtypes.Part.from_text(text=msg_text)]))
        contents.append(gtypes.Content(role="user", parts=[gtypes.Part.from_text(text=user_text)]))
        return contents
    except Exception:
        contents = [{"role": role, "parts": [{"text": msg_text}]} for role, msg_text in history_pairs]
        contents.append({"role": "user", "parts": [{"text": user_text}]})
        return contents


def _iter_genai_stream(client, model_name, system_instruction, history_pairs, user_text):
    """
    google-genai арқылы стриминг жауап ашады.
    Алғашқы мәтін бөлігін бірден тексеріп алады, сондықтан 429/503 қатесі
    стриминг басталмай тұрып ұсталып, тыныш қана келесі моделге ауысады.
    """
    contents = _build_genai_contents(history_pairs, user_text)
    try:
        from google.genai import types as gtypes
        config = gtypes.GenerateContentConfig(
            system_instruction=system_instruction,
            thinking_config=gtypes.ThinkingConfig(thinking_level="low"),
        )
    except Exception:
        config = {"system_instruction": system_instruction}
    raw_stream = client.models.generate_content_stream(
        model=model_name,
        contents=contents,
        config=config,
    )
    first_chunk_text = None
    iterator = iter(raw_stream)
    for chunk in iterator:
        txt = getattr(chunk, "text", None)
        if txt:
            first_chunk_text = txt
            break
    if not first_chunk_text:
        raise RuntimeError(f"Empty stream response from {model_name}")

    def _gen():
        yield first_chunk_text
        for chunk in iterator:
            txt = getattr(chunk, "text", None)
            if txt:
                yield txt

    return _gen()


def _open_chat_text_stream(system_instruction, history_pairs, user_text):
    """
    3 деңгейлі қауіпсіз чат ағыны:
    1) gemini-4-hydrogen (AI Studio)
    2) gemini-3.8-flash (AI Studio — 4-hydrogen лимиті біткенде не іркілгенде тыныш ауысу)
    3) gemini-2.5-flash (Vertex AI — соңғы резервтік қабат)
    """
    client = _get_genai_chat_client()
    now = time.time()
    if client is not None:
        for model_name in (PRIMARY_CHAT_MODEL, FALLBACK_CHAT_MODEL):
            cooldown_until = _CHAT_MODEL_COOLDOWN_UNTIL.get(model_name, 0.0)
            if now < cooldown_until:
                continue
            try:
                return _iter_genai_stream(client, model_name, system_instruction, history_pairs, user_text), model_name
            except Exception as err:
                if _is_quota_or_rate_limit_error(err):
                    _CHAT_MODEL_COOLDOWN_UNTIL[model_name] = now + CHAT_MODEL_COOLDOWN_SECONDS
                print(f"[chat_with_ai] {model_name} іркілді ({type(err).__name__}: {err}), келесі моделге тыныш ауысуда...")

    # Резервтік қабат: Vertex AI gemini-2.5-flash
    vertex_model = GenerativeModel(VERTEX_FALLBACK_CHAT_MODEL)
    history_contents = [
        Content(role=role, parts=[Part.from_text(msg_text)])
        for role, msg_text in history_pairs
    ]
    try:
        chat = vertex_model.start_chat(history=history_contents)
    except Exception as hist_err:
        print(f"[chat_with_ai] Vertex тарих қатесі, бос тарихпен жалғасады: {hist_err}")
        chat = vertex_model.start_chat(history=[])
    full_prompt = f"НҰСҚАУЛЫҚ (ҚАТАҢ САҚТА): {system_instruction}\n\nҚОЛДАНУШЫНЫҢ СҰРАҒЫ: {user_text}"
    response = chat.send_message(full_prompt, stream=True)

    def _vertex_gen():
        if hasattr(response, "text"):
            if response.text:
                yield response.text
            return
        for chunk in response:
            txt = getattr(chunk, "text", None)
            if txt:
                yield txt

    return _vertex_gen(), f"vertex:{VERTEX_FALLBACK_CHAT_MODEL}"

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
    """Қолданушы AI жауабын «Тоқтату» батырмасымен тоқтатқанда тіркейді (көп инстансты Firestore синхронымен)."""
    if not chat_id or not draft_id:
        return
    now = time.time()
    c_id, d_id = int(chat_id), int(draft_id)
    _STOPPED_DRAFTS[(c_id, d_id)] = now
    if len(_STOPPED_DRAFTS) > 200:
        cutoff = now - 300
        for k in [k for k, ts in _STOPPED_DRAFTS.items() if ts < cutoff]:
            _STOPPED_DRAFTS.pop(k, None)
    try:
        from db_core import db
        if db is not None:
            db.collection("stopped_drafts").document(f"{c_id}_{d_id}").set({"ts": now})
    except Exception:
        pass


def is_draft_stopped(chat_id, draft_id):
    """Берілген draft_id тоқтатылғанын тексереді (жергілікті кэш + ортақ Firestore)."""
    if not chat_id or not draft_id:
        return False
    c_id, d_id = int(chat_id), int(draft_id)
    if (c_id, d_id) in _STOPPED_DRAFTS:
        return True
    try:
        from db_core import db
        if db is not None:
            snap = db.collection("stopped_drafts").document(f"{c_id}_{d_id}").get()
            if getattr(snap, "exists", False):
                data = snap.to_dict() or {}
                ts = data.get("ts", 0)
                if isinstance(ts, (int, float)) and (time.time() - ts) <= 300:
                    _STOPPED_DRAFTS[(c_id, d_id)] = ts
                    return True
    except Exception:
        pass
    return False


# ════════════════════════════════════════════════════════════════
# CHAT — AI МЕН СӨЙЛЕСУ
# ════════════════════════════════════════════════════════════════

def chat_with_ai(user_id, text, is_symbat, chat_id=None, message_id=None, placeholder_id=None, draft_id=None, lang="kz", suppress_promo=False):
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
- 🆓 Бот барлығына тегін — барлық мүмкіндіктер ашық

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
            system_instruction += "\n\nМАҢЫЗДЫ: Пайдаланушы шағымданып немесе ренжіп тұр. Ешқандай жарнама мен артық ұсыныс жасама — тек сабырлы, сыпайы әрі нақты көмектес."

    history = get_chat_history(user_id)
    history_pairs = []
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
            # Gemini/Vertex AI requires alternating user/model turns
            if history_pairs and history_pairs[-1][0] == role:
                continue
            history_pairs.append((role, msg_content))
        except Exception:
            continue
    # Тарих 'model' рөлімен басталса — тазалаймыз
    while history_pairs and history_pairs[0][0] != "user":
        history_pairs.pop(0)
    if history_pairs and history_pairs[-1][0] == "user":
        history_pairs.pop()

    try:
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

            text_stream, used_model = _open_chat_text_stream(system_instruction, history_pairs, text)
            print(f"[chat_with_ai] model={used_model} chat_id={chat_id}")
            full_text = ""
            last_draft_time = 0

            try:
                for chunk_text in text_stream:
                    if is_draft_stopped(chat_id, active_draft_id):
                        print(f"[chat_with_ai] Қолданушы генерацияны тоқтатты: chat_id={chat_id}, draft_id={active_draft_id}")
                        _STOPPED_DRAFTS.pop((int(chat_id), int(active_draft_id)), None)
                        break
                    if chunk_text:
                        full_text += chunk_text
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
                print(f"[chat_with_ai] Streaming қатесі ({used_model}): {stream_error}")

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
            text_stream, used_model = _open_chat_text_stream(system_instruction, history_pairs, text)
            print(f"[chat_with_ai] model={used_model} group_chat_id={chat_id}")
            full_text = ""
            last_edit_time = 0

            try:
                for chunk_text in text_stream:
                    if chunk_text:
                        full_text += chunk_text
                        current_time = time.time()
                        if current_time - last_edit_time >= 1.0 and full_text and placeholder_id:
                            try:
                                edit_message(chat_id, placeholder_id, format_ai_text(full_text) + " ✍️")
                            except Exception:
                                pass
                            last_edit_time = current_time
            except Exception as stream_error:
                print(f"[chat_with_ai] Streaming қатесі ({used_model}): {stream_error}")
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
            text_stream, used_model = _open_chat_text_stream(system_instruction, history_pairs, text)
            print(f"[chat_with_ai] model={used_model} (non-stream)")
            full_text = "".join(chunk_text for chunk_text in text_stream if chunk_text)
            return format_ai_text(full_text) if full_text else "Кешіріңіз, жауап алу кезінде іркіліс болды. Қайта сұрап көресіз бе? 🔄"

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
{"product_names": ["БрендАтауы", "ӨндірушіАтауы"], "barcode": "4870001234567"}

Штрих-код көрінбесе `"barcode": ""` деп жаз. Өндіруші анық көрінбесе:
{"product_names": ["БрендАтауы"], "barcode": ""}

Сурет өнім/мекеме емес болса немесе мүлдем оқылмаса:
{"product_names": [], "barcode": ""}

═══════════════════════════════════════════
МЫСАЛДАР
═══════════════════════════════════════════

Снікерс батончигі ("Snickers" деп жазылған)  → {"product_names": ["Snickers", "Mars"], "barcode": ""}
Ülker печеньесі ("Ülker" деп жазылған)        → {"product_names": ["Ülker"], "barcode": ""}
KFC вывескасы ("KFC" деп жазылған)            → {"product_names": ["KFC"], "barcode": ""}
АЙС айраны ("айс" деп кириллмен жазылған)    → {"product_names": ["айс"], "barcode": ""}
Штрих-код анық көрінсе                        → {"product_names": ["Бренд"], "barcode": "4870001234567"}
Адамның суреті                                → {"product_names": [], "barcode": ""}
Бұлыңғыр сурет                               → {"product_names": [], "barcode": ""}"""

    try:
        response = model.generate_content(
            [prompt, image_part]
        )
        result_text = clean_json_string(response.text)
        return json.loads(result_text)
    except Exception as e:
        print(f"[process_image_with_ai] Қате: {e}")
        return {"product_names": [f"ҚАТЕ_МӘТІНІ: {str(e)}"], "barcode": ""}


# ════════════════════════════════════════════════════════════════
# 1. ҚҰРАМ СКАНЕРІ (INGREDIENTS LABEL → ҚМДБ E-КОДТАР КЕСТЕСІ)
# ════════════════════════════════════════════════════════════════

def analyze_ingredients_image_with_ai(image_bytes):
    """
    Өнімнің артқы жағындағы құрам суретінен барлық E-қоспаларды және
    күмәнді/харам ингредиенттерді (желатин, кармин, шошқа майы, спирт, т.б.) шығарады.
    """
    image_part = Part.from_data(data=image_bytes, mime_type="image/jpeg")
    prompt = """Сен — азық-түлік қаптамасының құрамын (состав / ingredients) оқитын мамансың.
Суреттегі құрам мәтінін мұқият оқып, ТЕК мынадай JSON қайтар:
{
  "brand": "егер өнім/өндіруші аты көрінсе, әйтпесе бос жол",
  "e_codes": ["E471", "E120", "E322"],
  "suspicious_words": ["желатин", "кармин", "свиной жир", "спирт"]
}
Ережелер:
- e_codes: құрамдағы БАРЛЫҚ E-қоспа кодтарын латынша 'E' әрпімен жаз (мыс. "Е471" -> "E471", "E150c").
- suspicious_words: тек халал тұрғысынан күмәнді немесе харам болуы мүмкін нақты ингредиенттерді ғана жаз (желатин, кармин, шошқа майы/еті, шпик, спирт/алкоголь, сычужный фермент, глицерин, моно- и диглицериды). Таза қант/ұн/су/тұз жазба!
- Басқа ешқандай мәтін жазба, ТЕК JSON."""
    for model_name in ("gemini-3.6-flash", "gemini-2.5-flash"):
        try:
            model = GenerativeModel(model_name)
            resp = model.generate_content([prompt, image_part])
            data = json.loads(clean_json_string(resp.text))
            if isinstance(data, dict):
                return data
        except Exception as e:
            print(f"[analyze_ingredients_image] {model_name} қате: {e}")
    return {"brand": "", "e_codes": [], "suspicious_words": []}


def format_ingredients_analysis_rich(extracted, lang="kz"):
    """
    Шығарылған E-қоспалар мен күмәнді ингредиенттерді ҚМДБ базасымен салыстырып,
    ресми Rich HTML кесте және fallback мәтін құрастырады.
    """
    import html as _html

    e_codes = [str(c).strip().upper().replace("Е", "E") for c in (extracted.get("e_codes") or []) if str(c).strip()]
    susp_words = [str(w).strip() for w in (extracted.get("suspicious_words") or []) if str(w).strip()]
    brand = str(extracted.get("brand") or "").strip()

    # Дубликаттарды алып тастау
    seen_codes = []
    for c in e_codes:
        if c not in seen_codes:
            seen_codes.append(c)

    rows_html = []
    rows_plain = []
    haram_cnt = 0
    susp_cnt = 0
    halal_cnt = 0

    for code in seen_codes[:15]:
        matches = search_data(code)
        ing_match = next((m for m in matches if m.get("type") == "Қоспа"), None)
        if ing_match:
            st = ing_match.get("status", "")
            desc = ing_match.get("desc") or ""
            if "Харам" in st:
                haram_cnt += 1
                st_disp = "❌ Харам"
            elif "Рұқсат" in st:
                halal_cnt += 1
                st_disp = "✅ Рұқсат" if lang == "kz" else "✅ Разрешено"
            else:
                susp_cnt += 1
                st_disp = "⚠️ Күмәнді" if lang == "kz" else "⚠️ Сомнительно"
            safe_code = _html.escape(code, quote=False)
            safe_desc = _html.escape(desc[:60], quote=False)
            rows_html.append(f"<tr><td><b>{safe_code}</b></td><td>{st_disp}</td><td>{safe_desc}</td></tr>")
            rows_plain.append(f"• <b>{safe_code}</b> — {st_disp}" + (f" ({safe_desc})" if safe_desc else ""))
        else:
            safe_code = _html.escape(code, quote=False)
            st_disp = "❓ Базада жоқ" if lang == "kz" else "❓ Нет в базе"
            rows_html.append(f"<tr><td><b>{safe_code}</b></td><td>{st_disp}</td><td>—</td></tr>")
            rows_plain.append(f"• <b>{safe_code}</b> — {st_disp}")

    for w in susp_words[:8]:
        low = w.lower()
        if any(k in low for k in ("шошқа", "свин", "шпик", "кармин", "спирт", "алкогол", "pork", "lard")):
            haram_cnt += 1
            st_disp = "❌ Харам"
        else:
            susp_cnt += 1
            st_disp = "⚠️ Күмәнді" if lang == "kz" else "⚠️ Сомнительно"
        safe_w = _html.escape(w, quote=False)
        note = "Шығу тегін нақтылау қажет" if lang == "kz" else "Требуется уточнение происхождения"
        rows_html.append(f"<tr><td><b>{safe_w}</b></td><td>{st_disp}</td><td>{note}</td></tr>")
        rows_plain.append(f"• <b>{safe_w}</b> — {st_disp}")

    if not rows_html:
        if lang == "ru":
            msg = "В видимом составе не обнаружено E-добавок или сомнительных ингредиентов. Для полной уверенности проверьте наличие сертификата ДУМК по названию бренда."
        else:
            msg = "Көрінген құрамнан E-қоспалар мен күмәнді ингредиенттер байқалмады. Толық сенімділік үшін өнімнің бренд атауын ҚМДБ базасынан тексеріңіз."
        return f"<p>{msg}</p>", msg

    title = "Құрам талдауы" if lang == "kz" else "Анализ состава"
    if brand:
        title += f": {_html.escape(brand, quote=False)}"

    if haram_cnt > 0:
        summary = (
            f"Құрамнан {haram_cnt} харам/рұқсат етілмеген қоспа анықталды."
            if lang == "kz"
            else f"В составе обнаружено {haram_cnt} запрещённых (харам) компонентов."
        )
    elif susp_cnt > 0:
        summary = (
            f"Құрамнан {susp_cnt} күмәнді қоспа табылды — өндірушінің халал сертификатын тексеріңіз."
            if lang == "kz"
            else f"Обнаружено {susp_cnt} сомнительных компонентов — проверьте халяль-сертификат производителя."
        )
    else:
        summary = (
            f"Барлық тексерілген қоспалар ({halal_cnt}) ҚМДБ базасында рұқсат етілген."
            if lang == "kz"
            else f"Все проверенные добавки ({halal_cnt}) разрешены в базе ДУМК."
        )

    th1 = "Қоспа" if lang == "kz" else "Компонент"
    th2 = "Статус"
    th3 = "Түсіндірме" if lang == "kz" else "Примечание"

    rich_html = (
        f"<h2>{title}</h2>\n"
        f"<p>{summary}</p>\n"
        f"<hr/>\n"
        f"<table><tr><th>{th1}</th><th>{th2}</th><th>{th3}</th></tr>"
        f"{''.join(rows_html)}</table>"
    )
    plain = f"<b>{title}</b>\n{summary}\n\n" + "\n".join(rows_plain)
    return rich_html, plain


# ════════════════════════════════════════════════════════════════
# 5. САЛЫСТЫРУ РЕЖИМІ («X пе, әлде Y пе?»)
# ════════════════════════════════════════════════════════════════

def extract_comparison_entities(text):
    """
    Салыстыру сұрауынан 2-3 нысан атауын шығарады:
    мыс. 'Баханди мен Бургер Кингтің қайсысы халал?' -> ['Баханди', 'Бургер Кинг']
    """
    # 1. Алдымен E-кодтарды жылдам тексеру
    ecodes = re.findall(r'(?i)[eе]\s*[-]?\s*\d{3,4}[a-zа-я]?', text or "")
    if len(ecodes) >= 2:
        cleaned = []
        for c in ecodes[:3]:
            norm = re.sub(r'\s+', '', c).replace('е', 'E').replace('Е', 'E').upper()
            if norm not in cleaned:
                cleaned.append(norm)
        if len(cleaned) >= 2:
            return cleaned

    # 2. Gemini арқылы дәл 2-3 атауды JSON-мен шығару
    prompt = f"""Пайдаланушының салыстыру сұрауынан салыстырылып отырған 2 немесе 3 нақты бренд/мекеме/өнім/E-қоспа атауын шығар.
ТЕК JSON массивін қайтар, басқа ештеңе жазба.
Мысал: "Баханди мен Бургер Кингтің қайсысы халал?" -> ["Bahandi", "Burger King"]
Мысал: "KFC или Bahandi?" -> ["KFC", "Bahandi"]
Мысал: "Рахат пен Баян Сұлу халал ма?" -> ["Рахат", "Баян Сұлу"]

Сұрау: "{text}"
JSON:"""
    try:
        model = GenerativeModel("gemini-2.5-flash")
        resp = model.generate_content(prompt)
        arr = json.loads(clean_json_string(resp.text))
        if isinstance(arr, list):
            return [str(x).strip() for x in arr if str(x).strip()][:3]
    except Exception as e:
        print(f"[extract_comparison_entities] Қате: {e}")

    # 3. Қарапайым regex fallback
    parts = re.split(r'\s+(?:мен|бен|пен|және|немесе|әлде|и|или|vs|против)\s+', text or "", flags=re.I)
    return [p.strip(" ?!,.") for p in parts if len(p.strip()) >= 2][:3]


def format_comparison_rich(entities, lang="kz"):
    """
    2-3 нысанды ҚМДБ базасынан іздеп, бір Rich HTML салыстыру кестесінде көрсетеді.
    """
    import html as _html
    from formatters import clean_display_title

    rows_html = []
    rows_plain = []
    for ent in entities[:3]:
        found = search_data(ent)
        safe_ent = _html.escape(ent, quote=False)
        if found:
            best = found[0]
            name = _html.escape(clean_display_title(best.get("title") or ent), quote=False)
            status = _html.escape(best.get("status") or "", quote=False)
            extra = best.get("date_end") or best.get("desc") or "—"
            if best.get("date_end"):
                extra = f"{best['date_end']} дейін" if lang == "kz" else f"до {best['date_end']}"
            safe_extra = _html.escape(str(extra)[:55], quote=False)
            rows_html.append(f"<tr><td><b>{name}</b></td><td>{status}</td><td>{safe_extra}</td></tr>")
            rows_plain.append(f"• <b>{name}</b> — {status} ({safe_extra})")
        else:
            nf = "❓ Базада жоқ" if lang == "kz" else "❓ Нет в базе"
            rows_html.append(f"<tr><td><b>{safe_ent}</b></td><td>{nf}</td><td>—</td></tr>")
            rows_plain.append(f"• <b>{safe_ent}</b> — {nf}")

    title = "ҚМДБ базасы бойынша салыстыру" if lang == "kz" else "Сравнение по базе ДУМК"
    th1 = "Атауы" if lang == "kz" else "Название"
    th2 = "Статус"
    th3 = "Мерзімі / Мәлімет" if lang == "kz" else "Срок / Детали"

    rich_html = (
        f"<h2>{title}</h2>\n"
        f"<hr/>\n"
        f"<table><tr><th>{th1}</th><th>{th2}</th><th>{th3}</th></tr>"
        f"{''.join(rows_html)}</table>"
    )
    plain = f"<b>{title}</b>\n\n" + "\n".join(rows_plain)
    return rich_html, plain


_TRANSCRIBE_ALLOWED_MIMES = {
    "audio/wav", "audio/mp3", "audio/aiff", "audio/aac", "audio/ogg",
    "audio/flac", "audio/mpeg", "audio/m4a", "audio/l16", "audio/opus",
    "audio/alaw", "audio/mulaw", "audio/webm",
}


def transcribe_voice_query(audio_bytes, mime_type="audio/ogg"):
    """
    Дауыстық хабарламадан (1 секундтық болса да) пайдаланушы сұрауын мәтінге айналдырады.
    1) Негізгі модель: gemini-transcribe-1 (v1beta Interactions API, mode='smart', kk-KZ + ru-RU, store=False)
    2) Резерв (AI Studio): gemini-3.5-flash-lite → gemini-helium
    3) Соңғы резерв (Vertex AI, тек AGENT_AI_STUDIO_ONLY өшірулі кезде): gemini-3.5-flash-lite → gemini-2.5-flash
    """
    if not audio_bytes:
        return None
    import base64

    raw_mime = (mime_type or "audio/ogg").strip().lower().split(";", 1)[0].strip()
    if raw_mime in ("audio/mp4", "audio/m4a", "audio/x-m4a", "audio/mp4a-latm"):
        transcribe_mime = "audio/m4a"
        genai_mime = "audio/mp4"
    elif raw_mime in _TRANSCRIBE_ALLOWED_MIMES:
        transcribe_mime = raw_mime
        genai_mime = raw_mime
    else:
        transcribe_mime = "audio/ogg"
        genai_mime = raw_mime or "audio/ogg"

    # 1) Арнайы дауыс тану моделі: gemini-transcribe-1 (v1beta Interactions API)
    transcribe_client = _get_genai_transcribe_client()
    if transcribe_client is not None and hasattr(transcribe_client, "interactions"):
        try:
            audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
            resp = transcribe_client.interactions.create(
                model=TRANSCRIBE_MODEL,
                input=[{"type": "audio", "data": audio_b64, "mime_type": transcribe_mime}],
                generation_config={
                    "transcription_config": {
                        "language_codes": ["kk-KZ", "ru-RU"],
                        "mode": "smart",
                    }
                },
                store=False,
            )
            text = (getattr(resp, "output_text", None) or "").strip().strip('"\'«»')
            if not text and getattr(resp, "outputs", None):
                parts = [
                    (getattr(out, "text", None) or (out.get("text") if isinstance(out, dict) else "") or "")
                    for out in resp.outputs
                ]
                text = " ".join(p.strip() for p in parts if p and p.strip()).strip().strip('"\'«»')
            if len(text) >= 1:
                return text
        except Exception as e:
            print(f"[transcribe_voice_query] {TRANSCRIBE_MODEL} қате: {e}")

    prompt = (
        "Бұл Қазақстандағы ҚМДБ «Халал Даму» көмекшісіне жіберілген дауыстық хабарлама. "
        "Пайдаланушы әдетте өнім/бренд атауын (мысалы: Bahandi, Zigi-Zagi, Беккер, Магнум), дәмхананы, E-қоспаны немесе халал санатты сұрайды "
        "(жиі кездесетін сөздер: халал, харам, тәттілер, шұжық, тауық, сүт, балмұздақ, дәмхана, "
        "кафе, мейрамхана, жақын орындар, өнім, сертификат, ҚМДБ, E471, E120). "
        "Аудионы дәл сөзбе-сөз қазақша немесе орысша мәтінге айналдыр. "
        "Тек айтылған мәтінді ғана қайтар, түсіндірме қоспа. Егер мүлдем дыбыс немесе түсінікті сөз жоқ болса бос жол қайтар."
    )

    # 2) Резервтік AI Studio (google-genai generate_content)
    client = _get_genai_chat_client()
    if client is not None:
        try:
            from google.genai import types as gtypes
            audio_part_genai = gtypes.Part.from_bytes(data=audio_bytes, mime_type=genai_mime)
            for model_name in ("gemini-3.5-flash-lite", "gemini-helium"):
                try:
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=[audio_part_genai, prompt],
                    )
                    text = (getattr(resp, "text", None) or "").strip().strip('"\'«»')
                    if len(text) >= 1:
                        return text
                except Exception as e:
                    print(f"[transcribe_voice_query] AI Studio {model_name} қате: {e}")
        except Exception as e:
            print(f"[transcribe_voice_query] AI Studio init қате: {e}")

    # AGENT_AI_STUDIO_ONLY=1 кезінде ақылы Vertex AI мүлде шақырылмайды
    if (os.environ.get("AGENT_AI_STUDIO_ONLY") or "").strip().lower() in ("1", "true", "yes", "on"):
        return None

    # 3) Соңғы резервтік қабат: Vertex AI
    audio_part = Part.from_data(data=audio_bytes, mime_type=genai_mime)
    for model_name in ("gemini-3.5-flash-lite", "gemini-2.5-flash"):
        try:
            model = GenerativeModel(model_name)
            resp = model.generate_content([audio_part, prompt])
            text = (resp.text or "").strip().strip('"\'«»')
            if len(text) >= 1:
                return text
        except Exception as e:
            print(f"[transcribe_voice_query] Vertex {model_name} қате: {e}")
    return None


def handle_photo_rich(image_bytes, chat_id, username, lang="kz", on_progress=None, photo_screen=None):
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

        # #1 ҚҰРАМ СКАНЕРІ: егер пайдаланушы өнімнің құрамы жазылған жағын түсірсе
        if photo_screen.get("photo_type") == "ingredients_label":
            _notify("Құрамындағы E-қоспалар талдануда...", "Анализирую E-добавки в составе...")
            extracted_ing = analyze_ingredients_image_with_ai(image_bytes)
            if extracted_ing.get("e_codes") or extracted_ing.get("suspicious_words"):
                ing_rich, ing_plain = format_ingredients_analysis_rich(extracted_ing, lang=lang)
                fb_markup = {"inline_keyboard": [[
                    {"text": t("btn_good", lang), "callback_data": "fb:good:ai"},
                    {"text": t("btn_bad", lang), "callback_data": "fb:bad:ai"},
                ]]}
                return ing_rich, ing_plain, fb_markup

        if photo_screen.get("has_haram_ingredient_text"):
            warn = (
                "⚠️ На упаковке замечены упоминания сомнительных/нехаляльных ингредиентов (например, свинина, желатин, кармин E120 или спирт). Внимательно проверьте состав!"
                if lang == "ru"
                else "⚠️ Қаптамадағы құрамнан күмәнді/харам қоспа белгілері байқалды (мысалы: шошқа майы, желатин, кармин E120 немесе спирт). Құрамын мұқият тексеріңіз!"
            )
            haram_warning_html = f"\n<hr/>\n<p><b>{warn}</b></p>"
            haram_warning_plain = f"\n\n<b>{warn}</b>"

    # ── Бренд атауын және штрих-кодты шығару ─────────────────
    t_ai = time.perf_counter()
    ai_result = process_image_with_ai(image_bytes)
    dt_ai = time.perf_counter() - t_ai
    print(f"[handle_photo] process_image_with_ai (Vertex AI Gemini) орындалу уақыты: {dt_ai:.3f}с")

    # ── Нәтижені өңдеу ────────────────────────────────────────
    product_names = list(ai_result.get("product_names") or [])
    detected_barcode = str(ai_result.get("barcode") or "").strip()

    # #6 ШТРИХ-КОД: егер бренд аты шықпаса немесе штрих-код көрінсе OpenFoodFacts-тен толықтырамыз
    if detected_barcode and (not product_names or "ҚАТЕ_МӘТІНІ:" not in product_names[0]):
        from search_logic import lookup_barcode_openfoodfacts
        bc_info = lookup_barcode_openfoodfacts(detected_barcode)
        if bc_info.get("found"):
            for cand in (bc_info.get("brands"), bc_info.get("product_name")):
                if cand and cand not in product_names:
                    product_names.append(cand)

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
        from db_core import check_violators_db
        violator_reply = check_violators_db(product_names[0], lang)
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
                item0, confidence=conf0, query_text=recognized_name, lang=lang
            )
            rich_card = format_detail_rich_html(
                item0, confidence=conf0, query_text=recognized_name, lang=lang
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
