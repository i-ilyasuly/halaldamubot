import json
import re
import vertexai
from vertexai.generative_models import GenerativeModel
from config import PROJECT_ID, REGION

vertexai.init(project=PROJECT_ID, location="global")

def _classify_query_vertex(text):
    """
    Пайдаланушы мәтінін Vertex AI (gemini-2.5-flash) арқылы классификациялайды (fallback).
    """
    model = GenerativeModel('gemini-2.5-flash')

    prompt = f"""Сен — халал өнімдер базасының іздеу маршрутизаторысың.
Пайдаланушының хабарламасын оқып, БІРДЕН JSON қайтар.

═══════════════════════════════════════════
ШЫҒЫС ФОРМАТЫ — тек осы екі нұсқа
═══════════════════════════════════════════

{{"action": "search", "query": "нақты атау"}}
{{"action": "chat"}}

═══════════════════════════════════════════
"search" — қашан таңдаймыз?
═══════════════════════════════════════════

Пайдаланушы мыналарды іздеп жатса:
- Өнім атауы: "Snickers халал ма", "Lay's жеуге болады ма"
- Мекеме атауы: "KFC рұқсат па", "Altyn Buta халал ма"
- E-қоспа коды: "E471 не", "E120 харам ба", "E150c қауіпті ме"
- Бренд + сұрақ кез-келген түрде

query өрісіне НЕ жазу керек:
✅ Тек бренд/өнім/мекеме атауын ғана жаз — 1-3 сөз
✅ E-код болса: тек кодты жаз (мысалы: "E471")
✅ Тырнақшадағы сөз болса — сол тырнақшадағы сөз

query өрісінен НЕ алып тастау керек:
❌ халал, харам, рұқсат, жарай ма, ма, ме, ба, бе
❌ өнім, тамақ, дүкен, мекеме, дәмхана
❌ білгім келеді, айтшы, сұрайын, тексер

"X емес Y" ережесі:
"пакмир емес tagam" → query: "tagam"
"tagam деп емес пакмир деп" → query: "пакмир"
Соңғы аталған атауды ал.

═══════════════════════════════════════════
"chat" — қашан таңдаймыз?
═══════════════════════════════════════════

- Амандасу: "сәлем", "қалайсыз", "привет", "қалайсың", "жақсымысың"
- Жалпы сұрақ: "халал дегеніміз не", "ботты қалай пайдаланамын"
- Ешқандай нақты өнім/мекеме атауы жоқ
- Рақмет, сау бол, пока сияқты сөздер

Пайдаланушы хабарламасы: "{text}"

ТЕК JSON қайтар, басқа ештеңе жазба:"""

    quoted = re.findall(r'[«»""\']([\w\s\-]+)[«»""\']', text)
    if quoted:
        hint = f"\nЕскерту: Тырнақшадағы атау: {quoted}. Іздеу атауы осы болуы мүмкін."
        prompt += hint

    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        raw = re.sub(r'```json\s*', '', raw)
        raw = re.sub(r'```\s*', '', raw).strip()
        result = json.loads(raw)
        action = result.get("action", "chat")
        query = result.get("query", "").strip() if action == "search" else ""
        return action, query
    except Exception as e:
        print(f"[classifier] Қате: {e}")
        return "search", text


def classify_query_rich(text):
    """
    gemini-decision-1 арқылы көп-санатты маршрутизация + көңіл-күй бағасы.
    Егер Decisions API өшірулі немесе сенімділік шегінен төмен болса —
    Vertex AI fallback-қа ауысады.
    """
    try:
        from decision_engine import decide_text_intent, DECISION_THRESHOLDS
        dec = decide_text_intent(text)
    except Exception as e:
        print(f"[classifier] decision_engine импорт/қате: {e}")
        dec = {"ok": False}

    if dec.get("ok") and dec.get("confidence", 0.0) >= DECISION_THRESHOLDS["intent_confidence"]:
        intent = dec["intent"]
        suppress_promo = bool(dec.get("suppress_promo", False))
        frustration = float(dec.get("user_frustration", 0.0))
        detected_lang = dec.get("language", "kz")

        if intent == "compare_items":
            return {
                "action": "compare",
                "intent": intent,
                "query": text.strip(),
                "confidence": dec["confidence"],
                "language": detected_lang,
                "user_frustration": frustration,
                "suppress_promo": suppress_promo,
                "source": "decision_api",
            }
        if intent == "category_search":
            food_cat = dec.get("food_category", "none")
            if food_cat and food_cat != "none":
                return {
                    "action": "category",
                    "intent": intent,
                    "food_category": food_cat,
                    "query": text.strip(),
                    "confidence": dec["confidence"],
                    "language": detected_lang,
                    "user_frustration": frustration,
                    "suppress_promo": suppress_promo,
                    "source": "decision_api",
                }
        if intent == "nearby_request":
            food_cat = dec.get("food_category", "none")
            return {
                "action": "nearby",
                "intent": intent,
                "food_category": food_cat if food_cat != "none" else None,
                "query": "",
                "confidence": dec["confidence"],
                "language": detected_lang,
                "user_frustration": frustration,
                "suppress_promo": suppress_promo,
                "source": "decision_api",
            }
        if intent in ("product_search", "e_code_search"):
            query = text.strip()
            if intent == "e_code_search":
                m = re.search(r'(?i)[eе]\s*[-]?\s*\d{3,4}[a-zа-я]?', text)
                if m:
                    query = re.sub(r'\s+', '', m.group(0)).replace('е', 'E').replace('Е', 'E').upper()
            elif dec.get("needs_name_extraction"):
                quoted = re.findall(r'[«»"\']([\w\s\-]+)[«»"\']', text)
                if quoted:
                    query = quoted[-1].strip()
            return {
                "action": "search",
                "intent": intent,
                "query": query,
                "confidence": dec["confidence"],
                "language": detected_lang,
                "user_frustration": frustration,
                "suppress_promo": suppress_promo,
                "source": "decision_api",
            }
        return {
            "action": "chat",
            "intent": intent,
            "query": "",
            "confidence": dec["confidence"],
            "language": detected_lang,
            "user_frustration": frustration,
            "suppress_promo": suppress_promo or (intent == "bug_or_complaint"),
            "source": "decision_api",
        }

    # Fallback: Vertex AI классификаторы
    action, query = _classify_query_vertex(text)
    return {
        "action": action,
        "intent": "product_search" if action == "search" else "general_halal_question",
        "query": query,
        "confidence": 0.0,
        "language": "kz",
        "user_frustration": 0.0,
        "suppress_promo": False,
        "source": "vertex_fallback",
    }


def classify_query(text):
    """
    Кері үйлесімді (backwards-compatible) классификатор: (action, query) қайтарады.
    """
    res = classify_query_rich(text)
    action = res["action"]
    if action in ("nearby", "category", "compare"):
        return "chat", ""
    return action, res.get("query", "")


_INTENT_TRIGGER_WORDS = (
    "қандай", "какие", "какой", "жақын", "қасымда", "рядом", "ближайш",
    "қайда", "где ", "тізім", "список", "қайсысы", "әлде", "немесе", "или ", " vs ",
)


def should_classify(text):
    """
    4+ сөз немесе санат/жақын орын сұрақ сөздері болса классификатор шақырылады.
    1-3 сөзді нақты бренд атаулары — тікелей іздеуге барады.
    """
    low = text.strip().lower()
    words = low.split()
    if len(words) >= 4:
        return True
    if len(words) >= 2 and any(w in low for w in _INTENT_TRIGGER_WORDS):
        return True
    return False


