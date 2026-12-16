# ════════════════════════════════════════════════════════════════════════════
# quotes.py — Halal Damu Bot | Дәйексөз жүйесі
# ════════════════════════════════════════════════════════════════════════════
#
# Қолдану:
#   from quotes import get_quote
#   quote_block = get_quote("halal", lang="kz")
#   msg += "\n\n" + quote_block
#
# Санаттар: halal, haram, expired, suspicious, not_found,
#            location, payment, gift_received
# ════════════════════════════════════════════════════════════════════════════

import random
from quotes_quran import QURAN_QUOTES
from quotes_kazakh import KAZAKH_QUOTES

# ── Барлық санаттар бойынша пулдарды біріктіру ─────────────────────────────
_POOL: dict[str, list] = {}

for _cat in ("halal", "haram", "expired", "suspicious",
             "not_found", "location", "payment", "gift_received"):
    _quran  = QURAN_QUOTES.get(_cat, [])
    _kazakh = KAZAKH_QUOTES.get(_cat, [])
    _POOL[_cat] = _quran + _kazakh


# ── Форматтаушылар ──────────────────────────────────────────────────────────

def _format_quran(q: dict, lang: str, rich: bool = False) -> str:
    """Құран аяты үшін <blockquote expandable> блогы (Rich HTML-де <br/> + <cite>)."""
    arabic = (q.get("arabic") or "").strip()
    text   = (q.get(lang) or q.get("kz") or "").strip()
    source = (q.get(f"source_{lang}") or q.get("source_kz") or "").strip()

    lrm = "\u200E"
    if rich:
        blocks = []
        if text:
            blocks.append(f"{lrm}{text.replace(chr(10), '<br/>')}")
        if arabic:
            blocks.append(f"<i>{arabic}</i>")
        inner = "<br/><br/>".join(blocks)
        if source:
            inner += f"<cite>{lrm}{source}</cite>"
        return f"<blockquote expandable>{inner}</blockquote>"

    lines = []
    if text:
        lines.append(f"{lrm}{text}")
    if arabic:
        if lines:
            lines.append("")
        lines.append(f"<i>{arabic}</i>")
    if source:
        lines.append("")
        lines.append(f"{lrm}<i>— {source}</i>")

    inner = "\n".join(lines)
    return f"<blockquote expandable>{inner}</blockquote>"


def _format_kazakh(q: dict, lang: str, rich: bool = False) -> str:
    """Қазақ мақал-мәтелі үшін <blockquote expandable> блогы (Rich HTML-де <br/> + <cite>)."""
    kz_text = (q.get("kz") or "").strip()
    ru_text = (q.get("ru") or "").strip()
    desc    = (q.get(f"description{'_ru' if lang == 'ru' else ''}") or "").strip()

    main_text = kz_text if lang == "kz" else (ru_text or kz_text)

    if rich:
        blocks = []
        if lang == "ru" and kz_text and ru_text and kz_text != ru_text:
            blocks.append(f"<i>{kz_text.replace(chr(10), '<br/>')}</i><br/><i>{ru_text.replace(chr(10), '<br/>')}</i>")
        else:
            blocks.append(f"<i>{main_text.replace(chr(10), '<br/>')}</i>")
        if desc:
            blocks.append(desc.replace("\n", "<br/>"))
        inner = "<br/><br/>".join(blocks) + "<cite>maqal.kz</cite>"
        return f"<blockquote expandable>{inner}</blockquote>"

    lines = [f"<i>{main_text}</i>"]

    # Орысша нұсқада қазақшасын да көрсетеміз (егер бар болса)
    if lang == "ru" and kz_text and ru_text and kz_text != ru_text:
        lines.insert(0, f"<i>{kz_text}</i>")
        lines[1] = f"<i>{ru_text}</i>"

    if desc:
        lines.append("")
        lines.append(desc)

    lines.append("")
    lines.append("<i>maqal.kz</i>")

    inner = "\n".join(lines)
    return f"<blockquote expandable>{inner}</blockquote>"


# ── Негізгі функция ─────────────────────────────────────────────────────────

def get_quote(category: str, lang: str = "kz", rich: bool = False) -> str:
    """
    Берілген санат пен тіл үшін кездейсоқ дәйексөз қайтарады.
    rich=True болса — Rich HTML (<br/> + <cite>) форматында қайтарады.
    """
    pool = _POOL.get(category, [])
    if not pool:
        return ""

    q = random.choice(pool)
    q_type = q.get("type", "")

    if q_type == "quran":
        return _format_quran(q, lang, rich=rich)
    elif q_type == "kazakh_proverb":
        return _format_kazakh(q, lang, rich=rich)
    else:
        return ""
