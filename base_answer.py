"""ЖИ-сіз жауап: тегін модельдердің бәрі үндемегенде (лимит бітті, сервер бос емес) сұраққа базадағы дерекпен ғана жауап беріледі.

Мұнсыз қосымша жай сөздік іздеуге түсетін: «Желатин халал ма?» деген сұраққа «Halal Jelly Shop» дүкені «Халал» деп шығатын (2026-12-27).
Сондықтан мұнда тек сұрақта анық аталған нәрсе айтылады, болжам жоқ.
"""
import html
import re

_KZ = {
    "note": "ЖИ көмекшісі қазір жауап бере алмай тұр, сондықтан бұл мәлімет тікелей базадан алынды.",
    "nothing": "<p>ЖИ көмекшісі қазір жауап бере алмай тұр. Біраздан кейін қайта жазып көріңізші.</p>"
               "<p>Осы уақытта да базадан іздей аламын: мекеменің атауын (мысалы, Bahandi) не қоспаның кодын (мысалы, E471) жазыңыз.</p>",
    "active": "{n} орын табылды, бәрінің халал сертификаты жарамды.",
    "mixed": "{n} орын табылды, соның {a} орнында халал сертификаты жарамды. Әр орынның мәртебесі төменде.",
    "none_active": "{n} орын табылды, бірақ ешқайсысының халал сертификаты қазір жарамды емес.",
    "one": "халал сертификаты {d} дейін жарамды.", "one_nodate": "халал сертификаты жарамды.", "one_expired": "жарамды халал сертификаты жоқ.",
    "absent": "ҚМДБ базасынан табылмады. Бұл оның харам екенін білдірмейді, тек сертификаты базада жоқ.",
    "other": "{c} қаласынан табылмады. Атауы ұқсас орын басқа қалада бар.", "city": "бірнеше қалада бар. Қалаңызды таңдаңыз.",
    "list": "{c}: ҚМДБ базасында сертификаты жарамды {n} орын бар.", "list_none": "{c}: бұл санат бойынша жарамды сертификаты бар орын табылмады.",
    "halal": "рұқсат етілген", "haram": "харам", "doubtful": "күмәнді", "code_absent": "қоспалар базасынан табылмады.",
    "fatwa": "Бұл сұраққа ҚМДБ-ның ресми пәтуасы бар: {t}. Үкімі мен шарттарын толық мәтінінен оқыңыз, не 1511 нөміріне хабарласыңыз.",
    "barcode_absent": "бұл штрих-код базадан табылмады.",
    "barcode_found": "{name} ({brand}). ҚМДБ базасынан сәйкес жазба табылмады.",
}
_RU = {
    "note": "ИИ-помощник сейчас не отвечает, поэтому эти сведения взяты прямо из базы.",
    "nothing": "<p>ИИ-помощник сейчас не отвечает. Попробуйте написать чуть позже.</p>"
               "<p>Искать по базе можно и сейчас: напишите название заведения (например, Bahandi) или код добавки (например, E471).</p>",
    "active": "найдено мест: {n}, у всех халяль-сертификат действует.",
    "mixed": "найдено мест: {n}, халяль-сертификат действует у {a}. Статус каждого указан ниже.",
    "none_active": "найдено мест: {n}, но действующего халяль-сертификата сейчас нет ни у одного.",
    "one": "халяль-сертификат действует до {d}.", "one_nodate": "халяль-сертификат действует.", "one_expired": "действующего халяль-сертификата нет.",
    "absent": "в базе ДУМК не найдено. Это не значит, что оно харам: просто сертификата нет в базе.",
    "other": "в городе {c} не найдено. Место с похожим названием есть в другом городе.", "city": "есть в нескольких городах. Выберите свой город.",
    "list": "{c}: в базе ДУМК {n} мест с действующим сертификатом.", "list_none": "{c}: мест с действующим сертификатом в этой категории не найдено.",
    "halal": "разрешено", "haram": "харам", "doubtful": "сомнительно", "code_absent": "в базе добавок не найдено.",
    "fatwa": "По этому вопросу есть официальная фетва ДУМК: {t}. Решение и условия прочитайте в полном тексте (на казахском) или позвоните на номер 1511.",
    "barcode_absent": "этот штрих-код в базе не найден.",
    "barcode_found": "{name} ({brand}). Совпадений в базе ДУМК не найдено.",
}
_SIGN = {"halal": "✅", "haram": "❌", "doubtful": "⚠️"}


def _plain(text):
    """Базадағы түсіндірме, толық күйінде."""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip(" -")
    return text if not text or text[-1] in ".!?" else text + "."


def _company(args, res, w, esc):
    name = f"<b>{esc(args.get('query'))}</b>: "
    if res.get("plain_water"):
        return name + (
            "по позиции ДУМК на обычную питьевую воду без добавок халяль-сертификат не выдаётся и не требуется."
            if w is _RU
            else "ҚМДБ ұстанымы бойынша қоспасыз кәдімгі ауыз суға халал сертификаты берілмейді және талап етілмейді."
        )
    if res.get("needs_user_city"):
        return name + w["city"]
    total, active = int(res.get("total_found") or 0), int(res.get("active_count") or 0)
    if not total:
        if res.get("total_found_other_cities"):
            return name + w["other"].format(c=esc(res.get("city_filter")))
        return name + w["absent"]
    if total == 1:
        item = (res.get("items") or [{}])[0]
        date = item.get("certificate_valid_until")
        return name + (w["one"].format(d=esc(date)) if active and date else w["one_nodate"] if active else w["one_expired"])
    return name + (w["active"] if active == total else w["mixed"] if active else w["none_active"]).format(n=total, a=active)


def _additive(args, res, w, esc):
    from mobile_search import _ADDITIVE_STATUS, _status_code
    lines = []
    for item in (res.get("items") or [])[:1]:
        code = _status_code(item.get("status"), _ADDITIVE_STATUS, "doubtful")
        info = _plain(item.get("info"))
        lines.append(f"{_SIGN[code]} <b>{esc(item.get('title'))}</b>: {w[code]}." + (f" {esc(info)}" if info else ""))
    return "<br/>".join(lines) or f"<b>{esc(args.get('query'))}</b>: {w['code_absent']}"


def _studied(res, esc):
    """Зерттелген тауарлар: әрқайсысының мәртебесі карточкасындағыдай; тауары жоқ болса, мекеменің сертификаттары."""
    lines = [f"<b>{esc(p['name'])}</b> ({esc(p['company'])}): {esc(p['status'])}." for p in (res.get("products") or [])[:3]]
    if not lines:
        lines = [f"<b>{esc(c['company'])}</b>. {esc('; '.join(c.get('certificates') or []))}" for c in (res.get("companies") or [])[:2]]
    return "<br/>".join(lines)


def _barcode(args, res, w, esc):
    code = esc(res.get("barcode") or args.get("barcode"))
    if not res.get("found"):
        return f"<b>{code}</b>: {w['barcode_absent']}"
    if isinstance(res.get("studied"), dict):
        return _studied(res["studied"], esc)
    name = esc(res.get("product_name") or res.get("brands") or code)
    brand = esc(res.get("brands") or "")
    matches = res.get("qmdb_matches") or []
    if matches:
        active = sum(1 for m in matches if m.get("is_active"))
        return _company({"query": res.get("brands") or res.get("product_name") or code}, {"total_found": len(matches), "active_count": active, "items": matches}, w, esc)
    return f"<b>{name}</b> ({brand}). {w['absent']}" if brand else f"<b>{name}</b>: {w['absent']}"


def compose(found, lang="kz"):
    """found — _look_first нәтижесі -> HTML. Сұрақта анық ештеңе болмаса, ЖИ-дің үндемегені ашық айтылады."""
    w, esc = (_RU if lang == "ru" else _KZ), lambda s: html.escape(str(s or ""), quote=False)
    parts = []
    for f in found:
        tool, args, res = f["tool"], f["args"], f["result"] or {}
        if res.get("error"):
            continue
        if tool == "search_studied_products" or isinstance(res.get("studied"), dict):
            parts.append(_studied(res.get("studied") if isinstance(res.get("studied"), dict) else res, esc))
        elif tool == "lookup_barcode":
            parts.append(_barcode(args, res, w, esc))
        elif tool == "search_qmdb_ingredients":
            parts.append(_additive(args, res, w, esc))
        elif tool == "search_qmdb_companies":
            parts.append(_company(args, res, w, esc))
            if res.get("blacklist_warning"):
                parts.insert(0, str(res["blacklist_warning"]))
        elif tool == "search_by_category":
            n = int(res.get("total_found") or 0)
            parts.append((w["list"] if n else w["list_none"]).format(c=esc(res.get("city") or args.get("city")), n=n))
        elif tool == "search_qmdb_official_sites" and res.get("documents"):
            # Үкім мәтіні үзіп көрсетілмейді: басындағы «болмайды» соңында басқа пікірмен толықтырылуы мүмкін (асшаян пәтуасы).
            parts.append(w["fatwa"].format(t=f"<b>{esc(res['documents'][0].get('title'))}</b>") + " [Д1]")
    if not parts:
        return w["nothing"]
    return "".join(f"<p>{p}</p>" for p in parts) + f"<p>{w['note']}</p>"
