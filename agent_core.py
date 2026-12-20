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
AGENT_VERTEX_MODEL = "gemini-2.5-flash"
AGENT_COOLDOWN_SECONDS = 300
MAX_TOOL_ROUNDS = 4
MAX_AGENT_SECONDS = 22.0  # Барлық 3 деңгейдің жалпы шегі (ешқашан 300с таймаутқа ілінбейді)

_AGENT_MODEL_COOLDOWN = {}
_AGENT_CONSECUTIVE_FAILS = {}
_AGENT_CLIENT = None
_AGENT_CLIENT_KEY = None
_AGENT_VERTEX_CLIENT = None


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


# antigravity/test-bot тармағында тест боты (momyn-test-bot) үшін қосулы;
# негізгі main бұтағында AGENT_HARD_DISABLED = True күйінде қалады.
AGENT_HARD_DISABLED = False


def is_agent_mode_enabled() -> bool:
    """
    AGENT_MODE_ENABLED орта айнымалысын тексереді.
    AGENT_HARD_DISABLED тұрса, әрқашан False қайтарады.
    Әйтпесе: AGENT_MODE_ENABLED='1'/'true' болса қосулы.
    """
    if AGENT_HARD_DISABLED:
        return False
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
        _AGENT_CLIENT = genai.Client(api_key=api_key, http_options={"timeout": 10000})
        _AGENT_CLIENT_KEY = api_key
        return _AGENT_CLIENT
    except Exception as e:
        print(f"[agent_core] google-genai AI Studio client init failed: {e}")
        return None


def _get_vertex_agent_client():
    """3-деңгейлі резерв: Vertex AI (күндік 20 сұрау Free Tier шегі жоқ!)."""
    global _AGENT_VERTEX_CLIENT
    if _AGENT_VERTEX_CLIENT is not None:
        return _AGENT_VERTEX_CLIENT
    try:
        from google import genai
        project_id = os.environ.get("PROJECT_ID", "momyn-t1")
        _AGENT_VERTEX_CLIENT = genai.Client(
            vertexai=True,
            project=project_id,
            location="global",
            http_options={"timeout": 12000},
        )
        return _AGENT_VERTEX_CLIENT
    except Exception as e:
        print(f"[agent_core] google-genai Vertex client init failed: {e}")
        return None


def _is_quota_err(err) -> bool:
    msg = str(err).lower()
    return any(tok in msg for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests"))


def _record_model_failure(model_key: str, err) -> None:
    """Ақылды circuit breaker: бұзылған не лимиті біткен модельді бос күтпей уақытша шеттетеді."""
    msg = str(err).lower()
    now = time.time()
    if _is_quota_err(err):
        cooldown = 1800 if ("perday" in msg or "per day" in msg) else AGENT_COOLDOWN_SECONDS
        _AGENT_MODEL_COOLDOWN[model_key] = now + cooldown
    elif any(tok in msg for tok in ("404", "403", "not_found", "permission_denied")):
        _AGENT_MODEL_COOLDOWN[model_key] = now + 1800
    elif any(tok in msg for tok in ("503", "504", "deadline", "timeout", "unavailable")):
        fails = _AGENT_CONSECUTIVE_FAILS.get(model_key, 0) + 1
        _AGENT_CONSECUTIVE_FAILS[model_key] = fails
        if fails >= 2:
            _AGENT_MODEL_COOLDOWN[model_key] = now + 120
            _AGENT_CONSECUTIVE_FAILS[model_key] = 0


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
- Сертификат мерзімі бар болса, нақты көрсет. Мекеменің телефон нөмірін жауапқа ЖАЗБА.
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


def _balance_html_tags(text: str) -> str:
    """Жабылмай қалған HTML тегтерін (<b>, <i>, <table>, <details>, <blockquote> т.б.) автоматты жабады."""
    void_tags = {"hr", "br", "img"}
    stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z0-9]+)(?:\s[^>]*)?(/?)>", text):
        is_close = bool(m.group(1))
        tag = m.group(2).lower()
        is_self_close = bool(m.group(3))
        if tag in void_tags or is_self_close:
            continue
        if not is_close:
            stack.append(tag)
        else:
            if tag in stack:
                while stack:
                    top = stack.pop()
                    if top == tag:
                        break
    if stack:
        text += "".join(f"</{t}>" for t in reversed(stack))
    return text


def sanitize_agent_html(raw_text: str, primary_image_url: str = "", is_group: bool = False):
    """
    Агенттің жауабын Telegram Rich HTML және ықшам fallback HTML форматына қауіпсіз түрлендіреді.
    """
    cleaned = _convert_markdown_to_html(raw_text)
    if not cleaned:
        return "", "", ""

    # Қауіпсіздік: <script>, <style>, <iframe> жою
    cleaned = re.sub(r"<(script|style|iframe)[^>]*>.*?</\1>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = _balance_html_tags(cleaned)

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

    fallback_html = _balance_html_tags(_html_to_compact_telegram_html(cleaned))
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


def run_halal_agent(
    user_id: int,
    text: str,
    lang: str = "kz",
    is_group: bool = False,
    suppress_promo: bool = False,
    user_location=None,
    status_callback=None,
    stop_check=None,
):
    """
    3 деңгейлі 100% Халал ЖИ Агент циклі:
      1) AI Studio: gemini-3.8-flash (немесе AGENT_PRIMARY_MODEL)
      2) AI Studio: gemini-4-hydrogen (немесе AGENT_FALLBACK_MODEL)
      3) Vertex AI: gemini-2.5-flash (күндік Free Tier шегі жоқ, толық 10 құралмен!)
    Егер үш деңгей де қолжетімсіз болса `None` қайтарады (классикалық іздеуге үздіксіз оралу).
    """
    if not is_agent_mode_enabled():
        return None

    try:
        from google.genai import types as gtypes
    except Exception as e:
        print(f"[agent_core] google.genai.types import failed: {e}")
        return None

    ai_studio_client = _get_agent_client()
    vertex_client = _get_vertex_agent_client()
    if ai_studio_client is None and vertex_client is None:
        return None

    primary_m = (os.environ.get("AGENT_PRIMARY_MODEL") or AGENT_PRIMARY_MODEL).strip()
    fallback_m = (os.environ.get("AGENT_FALLBACK_MODEL") or AGENT_FALLBACK_MODEL).strip()
    vertex_m = (os.environ.get("AGENT_VERTEX_MODEL") or AGENT_VERTEX_MODEL).strip()

    candidates = []
    if ai_studio_client is not None:
        candidates.append((primary_m, primary_m, ai_studio_client, True))
        if fallback_m and fallback_m != primary_m:
            candidates.append((fallback_m, fallback_m, ai_studio_client, True))
    if vertex_client is not None:
        candidates.append((f"vertex:{vertex_m}", vertex_m, vertex_client, False))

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
    fail_reasons = []

    for model_key, model_name, client_obj, use_thinking_level in candidates:
        if time.time() - started_at > MAX_AGENT_SECONDS:
            fail_reasons.append(f"{model_key}:budget")
            print(f"[agent_core] Total agent budget ({MAX_AGENT_SECONDS}s) exceeded")
            break
        if time.time() < _AGENT_MODEL_COOLDOWN.get(model_key, 0.0):
            continue

        contents = list(base_contents)
        cfg_kwargs = {
            "system_instruction": system_instruction,
            "tools": tool_callables,
            "automatic_function_calling": gtypes.AutomaticFunctionCallingConfig(disable=True),
        }
        if use_thinking_level:
            cfg_kwargs["thinking_config"] = gtypes.ThinkingConfig(thinking_level="low")
        config = gtypes.GenerateContentConfig(**cfg_kwargs)

        try:
            final_text = ""
            for round_idx in range(MAX_TOOL_ROUNDS + 1):
                if stop_check and stop_check():
                    print(f"[agent_core] User stopped generation (chat_id={user_id})")
                    return None
                if time.time() - started_at > MAX_AGENT_SECONDS:
                    raise TimeoutError(f"Agent wall-clock budget ({MAX_AGENT_SECONDS}s) exceeded")

                resp = client_obj.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                fcalls = getattr(resp, "function_calls", None) or []
                if not fcalls:
                    final_text = (getattr(resp, "text", None) or "").strip()
                    break

                if resp.candidates and resp.candidates[0].content:
                    contents.append(resp.candidates[0].content)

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
                raise RuntimeError(f"Empty final response from {model_key}")

            _AGENT_CONSECUTIVE_FAILS[model_key] = 0
            rich_html, fallback_html, plain_summary = sanitize_agent_html(
                final_text,
                primary_image_url=ctx.primary_image_url if len(ctx.tools_called) <= 2 else "",
                is_group=is_group,
            )
            print(
                f"[agent_core] OK model={model_key} chat_id={user_id} "
                f"tools={ctx.tools_called} len={len(fallback_html)}"
            )
            return AgentResult(
                rich_html=rich_html,
                fallback_html=fallback_html,
                plain_summary=plain_summary,
                model_used=model_key,
                tools_called=list(ctx.tools_called),
                needs_location_button=ctx.needs_location_button,
                map_links=list(ctx.map_links),
                primary_image_url=ctx.primary_image_url,
                reaction_hint=ctx.reaction_hint,
                effect_hint=ctx.effect_hint,
            )

        except Exception as err:
            _record_model_failure(model_key, err)
            fail_reasons.append(f"{model_key}:{type(err).__name__}")
            print(f"[agent_core] {model_key} іркілді ({type(err).__name__}), келесі моделге ауысуда...")
            continue

    if fail_reasons:
        try:
            from db_core import log_to_bigquery
            log_to_bigquery(user_id, "halal_agent_fail", "", ";".join(fail_reasons)[:180])
        except Exception:
            pass
    return None
