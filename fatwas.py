# -*- coding: utf-8 -*-
"""ҚМДБ-ның fatua.kz сайтындағы ресми пәтуалар мен жауаптарды тегін табу (Патша 2026-12-27: ақылы Gemini қолданылмайды).

fatwas.json — тек атауы мен сілтемесі. Мәтіні сұрақ қойылғанда сайттың өзінен оқылады, сондықтан әрқашан жаңа күйінде,
дереккөз сілтемесімен беріледі. Тізімді жаңарту: python tools/fatwas_index.py.
"""
import functools
import html
import json
import math
import os
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SITE = "https://fatua.kz"
MAX_TEXT = 2600
_STOP = set("""үкімі үкімін үкім қандай қалай болады болама бола бар бер деген дегеніміз не неше неге кім кімге қай қайда мен пен және немесе егер үшін туралы
туралы болса керек болады айтыңыз айтып беріңізші пәтуа пәтуасы пәтуасын қмдб шариғат шариғи шариғатта ислам исламда дінде халал харам рұқсат етілген етілеме
етіле тыйым дұрыс бұрыс адам адамға сұрақ жауап өзі өз осы сол бұл мұсылман мұсылманға қатысты кезде кезінде қолдану қолданудың қолдануға жасау жасауға жасауға
істеу істеуге айту ету алу алуға беру беруге тұтыну тұтынуға жеуге жеу ішуге ішу шарттары шарты түрлері ма ме ба бе па пе
можно нельзя есть пить халяль халяльно халяльный халяльная халяльные харам харамно дозволено запрещено разрешено фетва фетвы думк ислам исламе шариат шариате
это что как где почему зачем или для про при без под над его она они мне нам вам наш ваш мусульманину мусульманам употреблять кушать покупать использовать расскажи скажи подскажите""".split())


# Күнделікті және орысша сөз -> пәтуа атауында тұрған қазақша сөз.
_ALSO = {
    "арақ": "спирт", "алкогол": "спирт", "коньяк": "спирт", "ликер": "спирт", "ликёр": "спирт", "вино": "спирт", "пиво": "спирт",
    "мармелад": "желатин",
    "шошқа": "доңыз", "свин": "доңыз", "шпик": "доңыз", "сало": "доңыз",
    "сигарет": "темекі", "кальян": "темекі", "вейп": "темекі", "насвай": "темекі", "табак": "темекі", "курен": "темекі",
    "кредит": "несие", "ипотек": "несие", "рассрочк": "несие", "процент": "өсім", "депозит": "өсім",
    "крипто": "криптовалюта", "биткоин": "криптовалюта", "акци": "акция",
    "вакцин": "екпе", "прививк": "екпе", "тату": "нақыш", "татуиров": "нақыш",
    "креветк": "асшаян", "кальмар": "теңіз", "краб": "шаян", "миди": "теңіз", "осьминог": "теңіз", "устриц": "теңіз", "морепродукт": "теңіз", "рыб": "балық",
    "коллаген": "желатин", "глицерин": "желатин", "капсул": "желатин", "сычуж": "мәйек", "фермент": "мәйек", "сыр": "ірімшік",
    "уксус": "сірке", "квас": "қымыз", "кефир": "айран", "кумыс": "қымыз", "энергетик": "сусын", "кофе": "кофе",
    "кармин": "бояғыш", "косметик": "бояу", "духи": "әтір", "парфюм": "әтір", "зубн": "тіс", "паст": "тіс",
    "лекарств": "дәрі", "таблетк": "дәрі", "витамин": "дәрі", "мяс": "ет", "колбас": "шұжық", "куриц": "тауық", "конин": "жылқы",
    "жертвоприношен": "құрбандық", "курбан": "құрбандық", "пост": "ораза", "ураза": "ораза", "молитв": "намаз", "закят": "зекет", "милостын": "садақа",
    "музык": "музыка", "игр": "ойын", "лотере": "лотерея", "ставк": "құмар", "букмекер": "құмар", "торговл": "сауда",
}


def _words(text):
    words = [w for w in re.findall(r"[а-яёәғқңөұүһі]{3,}", (text or "").lower()) if w not in _STOP]
    return words + [also for w in words for key, also in _ALSO.items() if w.startswith(key)]


def _concepts(text):
    """Әр сұралған сөзді оның синонимдерімен топтайды: аударылған сөз толық салмақ алады."""
    base = list(dict.fromkeys(w for w in re.findall(r"[а-яёәғқңөұүһі]{3,}", (text or "").lower()) if w not in _STOP))
    groups = []
    for w in base:
        alts = [w] + [also for key, also in _ALSO.items() if w.startswith(key)]
        groups.append(list(dict.fromkeys(alts)))
    return groups


def _same(a, b):
    """Бір түбір ме: «ораза» мен «оразада», «желатин» мен «желатиннің»."""
    k = min(len(a), len(b), 6)
    return a[:k] == b[:k] and (k >= 4 or a == b)


@functools.lru_cache(maxsize=1)
def _index():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fatwas.json"), encoding="utf-8") as f:
        rows = [(path, title.capitalize() if title.isupper() else title, frozenset(_words(title))) for path, title in json.load(f)]
    count = {}
    for _, _, words in rows:
        for w in words:
            count[w[:6]] = count.get(w[:6], 0) + 1
    return rows, count


@functools.lru_cache(maxsize=512)
def find(query, limit=3):
    """-> [(сұрақтың қанша бөлігі табылды 0..1, атауы, сілтемесі)], ең жақыны бірінші.

    Сирек сөз («желатин») жиі сөзден («намаз») маңыздырақ; атауларда мүлде жоқ сөз («кофе») сәйкестікті азайтады.
    """
    rows, count = _index()
    groups = _concepts(query)
    if not groups:
        return []
    weight = lambda w: math.log(len(rows) / (1 + count.get(w[:6], 0)))
    group_weight = lambda g: min(weight(w) for w in g)
    total = sum(group_weight(g) for g in groups)
    if total <= 0:
        return []
    out = []
    for path, title, words in rows:
        hit = 0.0
        for g in groups:
            matched = [weight(w) for w in g if any(_same(w, t) for t in words)]
            if matched:
                hit += max(matched)
        if hit >= 2.5:
            own = sum(weight(t) for t in words)
            share = min(1.0, hit / total)
            out.append((0.7 * share + 0.3 * min(1.0, hit / own), share, title, SITE + urllib.parse.quote(path)))
    return [(round(share, 2), title, url) for _, share, title, url in sorted(out, key=lambda x: -x[0])[:limit]]


def page_text(page):
    """fatua.kz бетінен пәтуаның таза мәтіні: араб әрпі, кіріспе мадақ пен Word қалдығы алынады, соңындағы үкімі сақталады."""
    m = re.search(r'(?s)class="article-page__content[^"]*">(.*?)<div class="article-page__(?:heading|otherarticles|share)', page or "")
    if not m:
        return ""
    t = re.sub(r"(?s)<!--.*?-->|<(script|style|xml)\b.*?</\1>", " ", m.group(1))
    t = re.sub(r"(?i)</p>|<br\s*/?>|</li>|</h\d>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFEFC]+", "", t)
    t = re.sub(r"Normal\s+0\s+false.*?(?:X-NONE|AR-SA)(?:\s+(?:X-NONE|AR-SA))*", " ", t, flags=re.S)
    lines = [re.sub(r"\s+", " ", x).strip(" .,،") for x in t.split("\n")]
    lines = [x for x in lines if len(x) > 2 and not re.match(r"Аса қамқор|Барша мадақ|Адамзаттың асылы", x)]
    notes = next((i for i, x in enumerate(lines) if x.startswith("[1]") and i > len(lines) / 2), len(lines))
    t = re.sub(r"\s*\[\d+\]", "", "\n".join(lines[:notes]))  # кітап сілтемелері керек емес, соңындағы «Үкім» қалады
    return t if len(t) <= MAX_TEXT else t[:MAX_TEXT // 3] + "\n[…]\n" + t[-(MAX_TEXT * 2 // 3):]


STORE = None  # қосымша сервері: оқылған бетті есте сақтайтын (get, put); бетті күн сайын қайта жүктемеу үшін (base_pack)


@functools.lru_cache(maxsize=200)
def _read(url):
    if STORE:
        kept = STORE[0](url)
        if kept:
            return kept
    req = urllib.request.Request(url, headers={"User-Agent": "HalalDamuApp/1.0"})
    with urllib.request.urlopen(req, timeout=6) as r:
        text = page_text(r.read().decode("utf-8", "ignore"))
    if not text:
        raise ValueError("бос бет")  # бос нәтиже есте сақталмайды
    if STORE:
        STORE[1](url, text)
    return text


def _safe_read(url):
    try:
        return _read(url)
    except Exception as e:
        print(f"[fatwas] оқылмады: {type(e).__name__}")
        return ""


_MARK = re.compile(r"\s*\[\s*Д\s*(\d)\s*\]")


def hide_marks(partial):
    """Жазылып жатқан мәтінде дереккөз белгісі ([Д1]) не оның жартысы көрінбейді."""
    return re.sub(r"\s*\[\s*Д?\s*\d?\s*\]?\s*((?:</\w+>\s*)*)\Z", r"\1", _MARK.sub("", partial or ""))


def cite(rich, sources, lang="kz"):
    """Жауаптағы [Д1] белгісінің орнына ең соңына fatua.kz сілтемесі қойылады. Сайттың аты жақшада қайталанбайды (Патша, 2026-12-28)."""
    used = [sources[int(n) - 1] for n in dict.fromkeys(_MARK.findall(rich or "")) if 0 < int(n) <= len(sources)]
    rich = _MARK.sub("", rich or "")
    links = "; ".join(f'<a href="{html.escape(s["url"], quote=True)}">{html.escape(s["title"], quote=False)}</a>' for s in used)
    return f"{rich}\n<p>{'Источник' if lang == 'ru' else 'Дереккөз'}: {links}</p>" if links else rich


def settled(rich, sources):
    """Үкімнің дереккөзі бар ма: құжат нөмірі қойылған не «таба алмадым» деп ашық айтылған."""
    marks = [int(n) for n in _MARK.findall(rich or "")]
    return any(0 < n <= len(sources) for n in marks) or bool(re.search(r"(?i)таба алма|табылма|не удалось|не наш[её]л|не найден|1511", rich or ""))


def not_found(sources, lang="kz"):
    """Модель дереккөзсіз үкім айтса, оның орнына осы жауап беріледі."""
    near = "; ".join(f'<a href="{html.escape(s["url"], quote=True)}">{html.escape(s["title"], quote=False)}</a>' for s in sources)
    if lang == "ru":
        return ("<p>Официальную фетву именно по этому вопросу я не нашёл.</p>" + (f"<p>Близкие темы: {near}.</p>" if near else "")
                + "<p>Точный ответ можно получить на fatua.kz или по номеру ДУМК 1511.</p>")
    return ("<p>Дәл осы сұраққа ресми пәтуа таба алмадым.</p>" + (f"<p>Жақын тақырыптар: {near}.</p>" if near else "")
            + "<p>Нақты жауапты fatua.kz сайтынан не ҚМДБ-ның 1511 нөмірінен ала аласыз.</p>")


def search(query, enough=0.2, rerank_fn=None):
    """-> [{title, url, text}]: сұраққа жақын ресми пәтуалар, ең көбі үшеу; жақыны болмаса []. Қатысын модель тексереді."""
    raw = [h for h in find(query, limit=5) if h[0] >= enough]
    if not raw:
        return []
    hits = raw[:3]
    if len(raw) >= 2:
        try:
            if rerank_fn is None:
                import decision_engine
                picked = decision_engine.pick_best_fatwas(query, raw) if decision_engine.is_mobile_gate_enabled() else None
            else:
                picked = rerank_fn(query, raw)
            if isinstance(picked, dict) and picked.get("ok"):
                if picked.get("reject_all"):
                    return []
                idxs = [i for i in (picked.get("selected_indices") or []) if isinstance(i, int) and 0 <= i < len(raw)]
                if idxs:
                    hits = [raw[i] for i in idxs[:2]]
        except Exception as e:
            print(f"[fatwas] rerank error: {type(e).__name__}")
    with ThreadPoolExecutor(max_workers=len(hits)) as pool:
        texts = list(pool.map(_safe_read, [url for _, _, url in hits]))
    return [{"title": title, "url": url, "text": text} for (_, title, url), text in zip(hits, texts) if text]
