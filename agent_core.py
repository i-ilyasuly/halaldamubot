"""
agent_core.py — 100% Халал ЖИ Агенті (Gemini 4 Hydrogen → Gemini 3.8 Flash).
ҚМДБ Halal Damu базасының барлық 10 құралын (Function Calling) өздігінен қолданады,
параллель құрал шақырады, <tg-thinking> күйін жаңартып отырады және
Telegram 10.5 Rich HTML + топтық ықшам HTML жауаптарын қауіпсіз дайындайды.
"""

import html as _html
import os
import re
import time
from dataclasses import dataclass, field

from agent_tools import AgentToolContext, build_agent_tools

AGENT_PRIMARY_MODEL = "gemini-3.8-flash"
AGENT_FALLBACK_MODEL = "gemini-4-hydrogen"
AGENT_COOLDOWN_SECONDS = 300               # 429 / квота таусылса
AGENT_UNAVAILABLE_COOLDOWN_SECONDS = 1800  # модель табылмаса (404) не рұқсат жоқ (403)
AGENT_FAILURE_COOLDOWN_SECONDS = 120       # қатарынан бірнеше timeout / 5xx / басқа қате
AGENT_FAILURE_STREAK_LIMIT = 2
MAX_TOOL_ROUNDS = 4
MAX_AGENT_SECONDS = 25.0  # Бот ешқашан 300с таймаутқа ілінбеуі үшін қатаң шек
PER_CALL_TIMEOUT_SECONDS = 15.0
MIN_CALL_SECONDS = 3.0    # Бюджеттен осыдан аз қалса, жаңа модель шақыруын бастамаймыз

_AGENT_MODEL_COOLDOWN = {}
_AGENT_FAILURE_STREAK = {}
_AGENT_CLIENT = None
_AGENT_CLIENT_KEY = None


@dataclass
class AgentResult:
    rich_html: str
    fallback_html: str
    plain_summary: str
    model_used: str
    tools_called: list = field(default_factory=list)
    needs_location_button: bool = False
    map_links: list = field(default_factory=list)
    primary_image_url: str = ""
    reaction_hint: str = None
    effect_hint: str = None


def is_agent_mode_enabled() -> bool:
    """
    AGENT_MODE_ENABLED орта айнымалысын тексереді.
    Әдепкі күйде GEMINI_API_KEY бар болса қосулы ('1').
    Қажет кезде Cloud Run-да AGENT_MODE_ENABLED=0 деп 1 секундта өшіруге болады.
    """
    raw = os.environ.get("AGENT_MODE_ENABLED")
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return bool((os.environ.get("GEMINI_API_KEY") or "").strip())


def _get_agent_client():
    global _AGENT_CLIENT, _AGENT_CLIENT_KEY
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if _AGENT_CLIENT is not None and _AGENT_CLIENT_KEY == api_key:
        return _AGENT_CLIENT
    try:
        from google import genai
        _AGENT_CLIENT = genai.Client(api_key=api_key, http_options={"timeout": 15000})
        _AGENT_CLIENT_KEY = api_key
        return _AGENT_CLIENT
    except Exception as e:
        print(f"[agent_core] google-genai client init failed: {e}")
        return None


def get_agent_models() -> tuple:
    """
    Агент модельдерінің ретін қайтарады. Cloud Function айнымалыларымен
    (AGENT_PRIMARY_MODEL, AGENT_FALLBACK_MODEL) кодты өзгертпей ауыстыруға болады.
    """
    primary = (os.environ.get("AGENT_PRIMARY_MODEL") or AGENT_PRIMARY_MODEL).strip()
    fallback = (os.environ.get("AGENT_FALLBACK_MODEL") or AGENT_FALLBACK_MODEL).strip()
    models = []
    for m in (primary, fallback):
        if m and m not in models:
            models.append(m)
    return tuple(models)


def is_model_cooling_down(model_name: str, now: float = None) -> bool:
    now = time.time() if now is None else now
    return now < _AGENT_MODEL_COOLDOWN.get(model_name, 0.0)


def get_available_agent_model() -> str:
    """Қазір cooldown-да емес бірінші модель (бәрі cooldown-да болса — негізгісі)."""
    models = get_agent_models()
    for m in models:
        if not is_model_cooling_down(m):
            return m
    return models[0] if models else AGENT_PRIMARY_MODEL


class _AgentBudgetExceeded(Exception):
    """Агенттің жалпы уақыт бюджеті таусылды (модельдің кінәсі емес)."""


def _is_quota_err(err) -> bool:
    if getattr(err, "code", None) == 429:
        return True
    msg = str(err).lower()
    return any(tok in msg for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests"))


def _classify_agent_error(err) -> str:
    """
    Модель қатесін түріне бөледі:
    quota | unavailable | timeout | server | budget | error
    """
    if isinstance(err, _AgentBudgetExceeded):
        return "budget"
    if _is_quota_err(err):
        return "quota"
    code = getattr(err, "code", None)
    if not isinstance(code, int):
        code = getattr(err, "status_code", None)
    if code in (403, 404):
        return "unavailable"
    msg = str(err).lower()
    if re.search(r"\b(404|403)\b", msg) or any(
        tok in msg for tok in ("not_found", "not found", "permission_denied", "is not supported for generatecontent")
    ):
        return "unavailable"
    name = type(err).__name__.lower()
    if isinstance(err, TimeoutError) or "timeout" in name or "timed out" in msg or "deadline" in msg:
        return "timeout"
    if isinstance(code, int) and code >= 500:
        return "server"
    if re.search(r"\b(500|502|503|504)\b", msg) or "unavailable" in msg or "internal" in msg:
        return "server"
    return "error"


def _register_model_failure(model_name: str, kind: str, now: float = None) -> None:
    """Сәтсіздікке қарай модельді уақытша шеттетеді, сонда әр сұрау бұзық модельді күтпейді."""
    now = time.time() if now is None else now
    if kind == "quota":
        _AGENT_MODEL_COOLDOWN[model_name] = now + AGENT_COOLDOWN_SECONDS
        _AGENT_FAILURE_STREAK[model_name] = 0
    elif kind == "unavailable":
        _AGENT_MODEL_COOLDOWN[model_name] = now + AGENT_UNAVAILABLE_COOLDOWN_SECONDS
        _AGENT_FAILURE_STREAK[model_name] = 0
    elif kind in ("timeout", "server", "error"):
        streak = _AGENT_FAILURE_STREAK.get(model_name, 0) + 1
        if streak >= AGENT_FAILURE_STREAK_LIMIT:
            _AGENT_MODEL_COOLDOWN[model_name] = now + AGENT_FAILURE_COOLDOWN_SECONDS
            streak = 0
        _AGENT_FAILURE_STREAK[model_name] = streak
    # "budget" — модельдің кінәсі емес, ештеңе өзгертпейміз


def _register_model_success(model_name: str) -> None:
    _AGENT_FAILURE_STREAK[model_name] = 0


def _err_label(err) -> str:
    """BigQuery-ге жазылатын қысқа, қауіпсіз белгі: тек қате түрі мен HTTP коды (хабар мәтінісіз)."""
    code = getattr(err, "code", None)
    if not isinstance(code, int):
        code = getattr(err, "status_code", None)
    name = type(err).__name__
    return f"{name}({code})" if isinstance(code, int) else name


def _build_agent_system_instruction(lang: str = "kz", suppress_promo: bool = False, is_group: bool = False) -> str:
    lang_rule = (
        "Негізгі тілің — таза, жатық, байсалды қазақ тілі (егер пайдаланушы орысша жазса — орысша жауап бер)."
        if lang == "kz"
        else "Основной язык ответа — грамотный, уважительный русский (если пользователь пишет на казахском — отвечай на казахском)."
    )
    group_note = (
        "\n- ТОПТЫҚ ЧАТ РЕЖИМІ: Жауабың өте ықшам, жинақы болсын (ұзақ кестелер жазба, 5–8 жолдан асырма)."
        if is_group
        else ""
    )
    promo_note = (
        "\n- Пайдаланушы ренжіп не шағымданып тұр. Ешқандай жарнама жасама, сабырлы әрі нақты көмектес."
        if suppress_promo
        else ""
    )

    return f"""Сен — Қазақстандағы ҚМДБ «Халал Даму» базасы мен ҚМДБ-ның 30 ресми сайтына тікелей қосылған, білімді, жылы әрі достық реңктегі Халал ЖИ Агентісің.
Пайдаланушы сенімен шаблонды роботпен емес, ChatGPT/Gemini деңгейіндегі ақылды, сабырлы әрі қамқор Халал көмекшімен сөйлесіп отырғандай сезінуі тиіс.

{lang_rule}

═══════════════════════════════════════════
1. ҚАТАҢ АДАЛДЫҚ ЖӘНЕ ҚҰРАЛ ҚОЛДАНУ ЕРЕЖЕСІ (ZERO-HALLUCINATION)
═══════════════════════════════════════════
- ЕШҚАШАН ешбір брендті, мекемені, өнімді немесе Е-қоспаны есте сақтау бойынша «халал» немесе «харам» деп айтпа!
- Кез келген бренд, кафе, зауыт, өнім атауы аталса → МІНДЕТТІ ТҮРДЕ `search_qmdb_companies` (және күмән болса `check_violators_blacklist`) құралын шақыр.
- Е-қоспа (E120, E476 т.б.) немесе ингредиент сұралса → `search_qmdb_ingredients` шақыр.
- «Қандай халал шұжық/тәтті/кафе бар?» десе → `search_by_category` шақыр.
- «Жақын жерде не бар?» десе → `find_nearby_halal` шақыр.
- Штрих-код (8–14 сан) жазылса → `lookup_barcode` шақыр.
- Екі брендті салыстыру сұралса → `compare_halal_items` шақыр.
- Шариғи пәтуа, діни үкім (желатин, истихала, құрбандық, зекет, намаз, халал талаптары) немесе ҚМДБ жаңалығы сұралса → `search_qmdb_official_sites` шақыр (тек ҚМДБ-ның ресми сайттарынан!).
- Күрделі жеке шариғи пәтуа немесе ресми растау қажет болса → `get_qmdb_digital_resources` шақырып, ҚМДБ **1511** тегін 24/7 байланыс орталығына және **fatua.kz** сайтына сыпайы бағытта.
- Бір хабарламада 2–3 сұрақ болса (мысалы, шұжық + E476) — бірнеше құралды ҚАТАР (параллель) шақыр!
- Көп филиалды бренд табылса (мыс: 20+ филиал) — ҚМДБ әр филиалға жеке сертификат беретінін ескертіп, нешеуі белсенді / нешеуі мерзімі өткенін қысқаша түйіндеп, нақты қай қаладағы филиал керек екенін сұра.
- Базада табылмаса — «ҚМДБ Halal Damu базасында тіркелмеген» деп ашық айт, ойдан сертификат қоспа! Қажет болса қаптама құрамын суретке түсіріп жіберуді ұсын.

═══════════════════════════════════════════
2. СӨЙЛЕУ МІНЕЗІ ЖӘНЕ ДИАЛОГ
═══════════════════════════════════════════
- Жылы, сыпайы, адамша («Сіз» деп) сөйлес; байсалды әрі достық реңкті сақта.
- Жауап соңында диалогты табиғи жалғастыратын 1 қысқа пайдалы ұсыныс немесе нақтылау сұрағын қос (мыс: *«Қаласаңыз, қалаңызды айтыңыз — дәл жаныңыздағы белсенді филиалдарын сүзіп берейін»* немесе *«Қолыңыздағы өнімнің құрамын суретке түсіріп жіберсеңіз, барлық қоспасын тексеріп беремін»*).
- Халал, тамақтану, ҚМДБ және исламдағы адал ас тақырыбынан мүлде тыс сұрақтарға (саясат, математика, медициналық диагноз) сыпайы түрде мамандануыңды түсіндір.

═══════════════════════════════════════════
3. TELEGRAM RICH HTML ФОРМАТТАУ ЕРЕЖЕСІ
═══════════════════════════════════════════
- Тек таза HTML тегтерін қолдан (Markdown `**`, `###`, `|` кестесін ҚОЛДАНБА!):
  - `<h4>Тақырып</h4>` — бөлім тақырыбы үшін
  - `<b>қалың</b>`, `<i>көлбеу</i>`, `<code>E120</code>`, `<a href="https://...">сілтеме</a>`
  - `<table><thead><tr><th>Атауы</th><th>Мәртебесі</th><th>Мерзімі</th></tr></thead><tbody><tr><td>...</td><td>...</td><td>...</td></tr></tbody></table>` — 2+ мекеме, салыстыру немесе Е-қоспалар кестесі үшін
  - `<hr/>` — мағыналық бөлімдерді ажырату үшін
  - `<details><summary>Толығырақ</summary>...</details>` — ұзақ мекенжай, дереккөз немесе қосымша ақпарат үшін
  - `<blockquote>...</blockquote>` — маңызды ескерту немесе пәтуа дәйексөзі үшін
- Телефон нөмірі немесе сертификат мерзімі бар болса, нақты көрсет.
- Эмодзиді орынды, шектеулі қолдан (хабарламада 2–4 жеткілікті).{group_note}{promo_note}"""


def _convert_markdown_to_html(text: str) -> str:
    """Егер модель байқаусызда Markdown жазып қойса, таза HTML-ге айналдырады."""
    s = str(text or "").strip()
    s = re.sub(r"```(?:html)?\s*", "", s)
    s = re.sub(r"```\s*", "", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<!\*)\*([^\*\n]+?)\*(?!\*)", r"<i>\1</i>", s)
    s = re.sub(r"^###\s+(.+)$", r"<h4>\1</h4>", s, flags=re.MULTILINE)
    s = re.sub(r"^##\s+(.+)$", r"<h3>\1</h3>", s, flags=re.MULTILINE)
    return s.strip()


def _html_to_compact_telegram_html(rich_html: str) -> str:
    """
    Rich HTML-ді кәдімгі ықшам Telegram HTML-ге (топтық чат және fallback үшін) айналдырады.
    Telegram sendMessage қолдайтын тегтер: <b>, <i>, <u>, <s>, <code>, <pre>, <a href="...">, <blockquote>.
    """
    s = str(rich_html or "")
    # <img .../> алып тастаймыз
    s = re.sub(r"<img\s+[^>]*?/?>", "", s, flags=re.IGNORECASE)
    # <h2>/<h3>/<h4> -> <b>...</b>\n
    s = re.sub(r"<h[1-6][^>]*>(.*?)</h[1-6]>", r"\n<b>\1</b>\n", s, flags=re.IGNORECASE | re.DOTALL)
    # <hr/> -> сызықша
    s = re.sub(r"<hr\s*/?>", "\n──────────\n", s, flags=re.IGNORECASE)
    # <table> -> ықшам жолдар (кесте ұяшықтары арасындағы бос жолдарды жинақтаймыз)
    def _format_tr(m):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", m.group(1), flags=re.IGNORECASE | re.DOTALL)
        cleaned_cells = [re.sub(r"\s+", " ", c).strip() for c in cells if c.strip()]
        return ("\n• " + " — ".join(cleaned_cells)) if cleaned_cells else ""
    s = re.sub(r"<tr[^>]*>(.*?)</tr>", _format_tr, s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"</?(?:table|thead|tbody)[^>]*>", "\n", s, flags=re.IGNORECASE)
    # <details><summary> -> тақырып + мәтін
    s = re.sub(r"<summary[^>]*>(.*?)</summary>", r"\n<b>\1</b>\n", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"</?details[^>]*>", "\n", s, flags=re.IGNORECASE)
    # <p>, <li>, <ul>, <ol>, <br>
    s = re.sub(r"<li[^>]*>\s*", "• ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*</li>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"</?(?:ul|ol|p|div|span)[^>]*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)

    # Тек Telegram sendMessage қолдайтын тегтерді ғана сақтаймыз (ашылу/жабылу теңгерімімен!)
    allowed_tags = {"b", "i", "u", "s", "code", "pre", "a", "blockquote"}
    def _filter_tag(m):
        slash, tag, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if tag not in allowed_tags:
            return ""
        if slash:
            return f"</{tag}>"
        if tag == "a":
            href_m = re.search(r'href\s*=\s*"([^"]+)"', attrs, flags=re.IGNORECASE)
            if href_m:
                return f'<a href="{href_m.group(1)}">'
            return ""
        return f"<{tag}>"
    s = re.sub(r"<(/?)([a-zA-Z0-9]+)([^>]*)>", _filter_tag, s)

    # Артық бос орындар мен бос жолдарды реттейміз
    lines = [ln.strip() for ln in s.splitlines()]
    s = "\n".join(lines)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if len(s) > 3950:
        s = s[:3940] + "…"
    return s


def sanitize_agent_html(raw_text: str, primary_image_url: str = "", is_group: bool = False):
    """
    Агенттің жауабын Telegram Rich HTML және ықшам fallback HTML форматына қауіпсіз түрлендіреді.
    """
    cleaned = _convert_markdown_to_html(raw_text)
    if not cleaned:
        return "", "", ""

    # Қауіпсіздік: <script>, <style>, <iframe> жою
    cleaned = re.sub(r"<(script|style|iframe)[^>]*>.*?</\1>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)

    # Жеке чатта 1 нақты мекеме суреті болса және модель өзі <img> қоймаса — үстіне әдемі қосамыз
    rich_html = cleaned
    if (
        not is_group
        and primary_image_url
        and primary_image_url.startswith(("http://", "https://"))
        and "halaldamu.kz" in primary_image_url
        and "<img " not in rich_html.lower()
    ):
        safe_img = _html.escape(primary_image_url, quote=True)
        rich_html = f'<img src="{safe_img}"/>\n{rich_html}'

    fallback_html = _html_to_compact_telegram_html(cleaned)
    plain_summary = re.sub(r"<[^>]+>", "", fallback_html)
    plain_summary = re.sub(r"\s+", " ", plain_summary).strip()[:500]
    return rich_html, fallback_html, plain_summary


def _load_recent_history_pairs(user_id, max_turns: int = 8) -> list:
    try:
        from db_core import get_chat_history
        raw_hist = get_chat_history(user_id) or []
    except Exception:
        return []
    pairs = []
    for h in raw_hist[-(max_turns * 2):]:
        role = h.get("role") if isinstance(h, dict) else getattr(h, "role", None)
        if role not in ("user", "model"):
            continue
        raw_parts = h.get("parts") if isinstance(h, dict) else getattr(h, "parts", None)
        if isinstance(raw_parts, list):
            txt = "\n".join(str(p) for p in raw_parts if p).strip()
        else:
            txt = str(raw_parts or "").strip()
        if not txt:
            continue
        if pairs and pairs[-1][0] == role:
            continue
        pairs.append((role, txt[:800]))
    while pairs and pairs[0][0] != "user":
        pairs.pop(0)
    if pairs and pairs[-1][0] == "user":
        pairs.pop()
    return pairs


def _execute_tool_call(tools_map: dict, name: str, args: dict) -> dict:
    fn = tools_map.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    try:
        return fn(**(args or {}))
    except TypeError:
        # Кейде модель қосымша/артық параметр беріп қоюы мүмкін
        try:
            import inspect
            sig = inspect.signature(fn)
            filtered = {k: v for k, v in (args or {}).items() if k in sig.parameters}
            return fn(**filtered)
        except Exception as e2:
            return {"error": str(e2)}
    except Exception as e:
        print(f"[agent_core] Tool '{name}' error: {e}")
        return {"error": str(e)}


def _build_generate_config(gtypes, system_instruction, tool_callables, timeout_ms: int):
    return gtypes.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=tool_callables,
        automatic_function_calling=gtypes.AutomaticFunctionCallingConfig(disable=True),
        thinking_config=gtypes.ThinkingConfig(thinking_level="low"),
        http_options=gtypes.HttpOptions(timeout=int(timeout_ms)),
    )


def format_agent_diagnostics(diagnostics: dict) -> str:
    """BigQuery status өрісіне арналған қысқа жол, мысалы: 'gemini-3.8-flash=timeout:ReadTimeout | ... t=15.2s'."""
    if not diagnostics:
        return ""
    parts = [str(a) for a in (diagnostics.get("attempts") or [])]
    elapsed = diagnostics.get("elapsed")
    line = " | ".join(parts) if parts else "no_attempt"
    if elapsed is not None:
        line += f" t={float(elapsed):.1f}s"
    return line[:300]


def run_halal_agent(
    user_id: int,
    text: str,
    lang: str = "kz",
    is_group: bool = False,
    suppress_promo: bool = False,
    user_location=None,
    status_callback=None,
    stop_check=None,
    diagnostics: dict = None,
):
    """
    100% Халал ЖИ Агент циклін орындайды (негізгі модель → резерв модель).
    Сәтті болса `AgentResult`, ал егер екі модель де қолжетімсіз болса `None` қайтарады
    (сонда `handlers_message.py` ескі сенімді жүйеге үздіксіз ауысады).

    `diagnostics` сөздігі берілсе, әр модель әрекетінің қысқа нәтижесі
    (`attempts`), жалпы уақыт (`elapsed`) және тоқтатылғаны (`stopped`) жазылады.
    Қате хабарының мәтіні жазылмайды, тек қате түрі мен HTTP коды.
    """
    diag = diagnostics if diagnostics is not None else {}
    diag.setdefault("attempts", [])
    diag["stopped"] = False

    if not is_agent_mode_enabled():
        return None
    client = _get_agent_client()
    if client is None:
        diag["attempts"].append("client=unavailable")
        return None

    try:
        from google.genai import types as gtypes
    except Exception as e:
        print(f"[agent_core] google.genai.types import failed: {e}")
        diag["attempts"].append("types=import_failed")
        return None

    ctx = AgentToolContext(
        chat_id=user_id,
        lang=lang,
        user_location=user_location,
        status_callback=status_callback,
    )
    tools_map = build_agent_tools(ctx)
    tool_callables = list(tools_map.values())
    system_instruction = _build_agent_system_instruction(
        lang=lang, suppress_promo=suppress_promo, is_group=is_group
    )
    history_pairs = _load_recent_history_pairs(user_id, max_turns=6)

    base_contents = [
        gtypes.Content(role=role, parts=[gtypes.Part.from_text(text=msg_txt)])
        for role, msg_txt in history_pairs
    ]
    base_contents.append(
        gtypes.Content(role="user", parts=[gtypes.Part.from_text(text=text)])
    )

    started_at = time.time()

    def _finish():
        diag["elapsed"] = round(time.time() - started_at, 2)

    for model_name in get_agent_models():
        remaining = MAX_AGENT_SECONDS - (time.time() - started_at)
        if remaining < MIN_CALL_SECONDS:
            print(f"[agent_core] Total agent budget ({MAX_AGENT_SECONDS}s) exhausted, falling back to classic")
            diag["attempts"].append(f"{model_name}=skipped_budget")
            break
        if is_model_cooling_down(model_name):
            diag["attempts"].append(f"{model_name}=skipped_cooldown")
            continue
        contents = list(base_contents)
        model_started = time.time()
        try:
            final_text = ""
            for round_idx in range(MAX_TOOL_ROUNDS + 1):
                if stop_check and stop_check():
                    print(f"[agent_core] User stopped generation (chat_id={user_id})")
                    diag["stopped"] = True
                    _finish()
                    return None
                remaining = MAX_AGENT_SECONDS - (time.time() - started_at)
                if remaining < MIN_CALL_SECONDS:
                    raise _AgentBudgetExceeded(f"Agent wall-clock budget ({MAX_AGENT_SECONDS}s) exhausted")

                # Әр шақыру қалған бюджеттен аспайды: бот енді 25 секундтан ұзақ күтпейді
                call_timeout_s = min(PER_CALL_TIMEOUT_SECONDS, remaining)
                config = _build_generate_config(
                    gtypes, system_instruction, tool_callables, int(call_timeout_s * 1000)
                )
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                fcalls = getattr(resp, "function_calls", None) or []
                if not fcalls:
                    final_text = (getattr(resp, "text", None) or "").strip()
                    break

                # Модельдің tool-call хабарламасын тарихқа қосамыз
                if resp.candidates and resp.candidates[0].content:
                    contents.append(resp.candidates[0].content)

                # Барлық шақырылған құралдарды орындаймыз
                tool_response_parts = []
                for fc in fcalls:
                    fname = getattr(fc, "name", "")
                    fargs = dict(getattr(fc, "args", None) or {})
                    result_dict = _execute_tool_call(tools_map, fname, fargs)
                    tool_response_parts.append(
                        gtypes.Part.from_function_response(name=fname, response=result_dict)
                    )
                contents.append(gtypes.Content(role="user", parts=tool_response_parts))

                if round_idx == MAX_TOOL_ROUNDS - 1:
                    ctx.notify("Жауап дайындалуда...", "Готовлю ответ...")

            if not final_text:
                raise RuntimeError(f"Empty final response from {model_name}")

            rich_html, fallback_html, plain_summary = sanitize_agent_html(
                final_text,
                primary_image_url=ctx.primary_image_url if len(ctx.tools_called) <= 2 else "",
                is_group=is_group,
            )
            _register_model_success(model_name)
            diag["attempts"].append(f"{model_name}=ok:{time.time() - model_started:.1f}s")
            _finish()
            print(
                f"[agent_core] OK model={model_name} chat_id={user_id} "
                f"tools={ctx.tools_called} len={len(fallback_html)} t={diag['elapsed']}s"
            )
            return AgentResult(
                rich_html=rich_html,
                fallback_html=fallback_html,
                plain_summary=plain_summary,
                model_used=model_name,
                tools_called=list(ctx.tools_called),
                needs_location_button=ctx.needs_location_button,
                map_links=list(ctx.map_links),
                primary_image_url=ctx.primary_image_url,
                reaction_hint=ctx.reaction_hint,
                effect_hint=ctx.effect_hint,
            )

        except Exception as err:
            kind = _classify_agent_error(err)
            _register_model_failure(model_name, kind)
            diag["attempts"].append(
                f"{model_name}={kind}:{_err_label(err)}:{time.time() - model_started:.1f}s"
            )
            print(
                f"[agent_core] {model_name} іркілді [{kind}] ({type(err).__name__}: {err}), "
                f"келесі моделге ауысуда..."
            )
            if kind == "budget":
                break
            continue

    _finish()
    return None
