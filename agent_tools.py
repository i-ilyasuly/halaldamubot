"""
agent_tools.py — Халал ЖИ Агентінің 10 ресми құралы (Function Calling Tools).
Барлық құралдар тек нақты ҚМДБ Halal Damu базасына, OpenFoodFacts-қа және
ҚМДБ-ның 30 ресми сайтына (`digital.muftyat.kz`) сүйенеді. Ешқашан ойдан дерек қоспайды.
"""

import os
import re

# ҚМДБ-ның ресми 22 сайты + 8 онлайн платформасы (https://digital.muftyat.kz/)
QMDB_OFFICIAL_DOMAINS = (
    "muftyat.kz",
    "fatua.kz",
    "halaldamu.kz",
    "kitap.muftyat.kz",
    "qurban.muftyat.kz",
    "zeket.online",
    "waqf.kz",
    "hajj.kz",
    "map.muftyat.kz",
    "janaza-qyzmet.kz",
    "azan.kz",
    "muslim.kz",
    "ummet.kz",
    "sunna.kz",
    "ihsan.kz",
    "iman.kz",
    "hilal.kz",
    "alashdin.kz",
    "nasihat.kz",
    "nurgasyr.kz",
    "amin.kz",
    "islam-oral.kz",
    "asyldin.kz",
    "akmechet.kz",
    "aqmeshit.kz",
    "beket-ata.kz",
    "mazhab.kz",
    "uagyz.kz",
    "ahnaf.kz",
    "naqyl.kz",
)

QMDB_CORE_SEARCH_DOMAINS = (
    "fatua.kz",
    "muftyat.kz",
    "halaldamu.kz",
    "azan.kz",
    "muslim.kz",
    "kitap.muftyat.kz",
)

QMDB_DIGITAL_RESOURCES = {
    "call_center": {
        "name": "ҚМДБ 1511 бірыңғай байланыс орталығы",
        "phone": "1511",
        "hours": "24/7 (қазақша, орысша)",
        "desc": "Діни сұрақтар, шариғи пәтуалар, мешіт қызметтері, никах және жаназа мәселелері бойынша тәулік бойы тегін кеңес.",
    },
    "fatua": {"name": "ҚМДБ Шариғат және пәтуа бөлімі", "url": "https://fatua.kz"},
    "halal": {"name": "ҚМДБ Халал Даму", "url": "https://halaldamu.kz"},
    "muftyat": {"name": "ҚМДБ ресми сайты", "url": "https://muftyat.kz"},
    "kitap": {"name": "ҚМДБ Электронды кітапханасы", "url": "https://kitap.muftyat.kz"},
    "map": {"name": "Қазақстан мешіттерінің картасы", "url": "https://map.muftyat.kz"},
    "qurban": {"name": "Онлайн құрбандық (Qurban)", "url": "https://qurban.muftyat.kz"},
    "zeket": {"name": "Зекет және қайырымдылық қоры", "url": "https://zeket.online"},
    "waqf": {"name": "Уақып қоры", "url": "https://waqf.kz"},
    "hajj": {"name": "Қазақстан қажылық миссиясы", "url": "https://hajj.kz"},
    "janaza": {"name": "Қамқор Шарапат (салттық қызмет)", "url": "https://janaza-qyzmet.kz"},
}


def _compact_item(item: dict) -> dict:
    """Агентке артық токенсіз, таза әрі нақты JSON карточка қайтарады."""
    out = {
        "id": str(item.get("id") or ""),
        "type": item.get("type") or "Мекеме",
        "title": item.get("title") or "",
        "status": item.get("status") or "",
    }
    if item.get("desc"):
        out["legal_name_or_desc"] = str(item["desc"])[:200]
    if item.get("date_end"):
        out["certificate_valid_until"] = item["date_end"]
    if item.get("region"):
        out["region"] = item["region"]
    # Мекеменің телефон нөмірі агентке берілмейді: жауапта көрсетілмеуі керек.
    if item.get("category_type"):
        out["category_type"] = item["category_type"]
    if item.get("address") and item.get("address") != "Мекенжай көрсетілмеген":
        out["address"] = str(item["address"])[:300]
    if item.get("map_link"):
        out["map_link"] = item["map_link"]
    if item.get("image_url"):
        out["image_url"] = item["image_url"]
    if item.get("info"):
        out["info"] = str(item["info"])[:350]
    if item.get("distance_km") is not None:
        out["distance_km"] = round(float(item["distance_km"]), 2)
    return out


class AgentToolContext:
    """Бір пайдаланушы сұрауы барысындағы құралдар контексті мен жанама әсерлері (батырмалар, сурет, реакция)."""

    def __init__(self, chat_id: int, lang: str = "kz", user_location=None, status_callback=None):
        self.chat_id = chat_id
        self.lang = lang
        self.user_location = user_location  # (lat, lon) немесе None
        self.status_callback = status_callback
        self.needs_location_button = False
        self.map_links = []          # [(title, url), ...]
        self.primary_image_url = ""
        self.reaction_hint = None    # "🎉" / "👎" / "👨‍💻"
        self.effect_hint = None      # "halal" / "expired"
        self.tools_called = []

    def notify(self, label_kz: str, label_ru: str):
        if self.status_callback:
            try:
                self.status_callback(label_ru if self.lang == "ru" else label_kz)
            except Exception:
                pass

    def record_items_hints(self, items: list):
        if not items:
            return
        for it in items:
            st = str(it.get("status") or "")
            if it.get("map_link") and "Белсенді" in st:
                entry = (it.get("title") or "2GIS", it["map_link"])
                if entry not in self.map_links and len(self.map_links) < 3:
                    self.map_links.append(entry)
            if not self.primary_image_url and it.get("image_url"):
                self.primary_image_url = it["image_url"]
        if len(items) == 1:
            st0 = str(items[0].get("status") or "")
            if "Белсенді" in st0 or "Рұқсат" in st0:
                self.reaction_hint = "🎉"
                self.effect_hint = "halal"
            elif "Мерзімі" in st0 or "Қайтарып" in st0 or "Харам" in st0 or "🚫" in st0:
                self.reaction_hint = "👎"
                self.effect_hint = "expired"


def build_agent_tools(ctx: AgentToolContext) -> dict:
    """
    Агент шақыра алатын 10 функцияның сөздігін (`{name: callable}`) қайтарады.
    `google-genai` SDK Python функцияларының docstring пен type annotations-ынан
    FunctionDeclaration схемасын автоматты түрде құрастырады.
    """

    def search_qmdb_companies(query: str, city: str = "", active_only: bool = False, limit: int = 8) -> dict:
        """ҚМДБ Halal Damu ресми базасынан мекеме, бренд, кафе, мейрамхана, зауыт немесе өнім атауы бойынша іздейді.

        Args:
            query: Ізделетін мекеме, бренд немесе өнім атауы (мысалы: 'Bahandi', 'Shaurma Food', 'Эмиль').
            city: Қала немесе аймақ сүзгісі (міндетті емес, мысалы: 'Алматы', 'Астана', 'Шымкент').
            active_only: True болса тек белсенді сертификаты бар мекемелерді қайтарады.
            limit: Қайтарылатын ең көп нәтиже саны (әдепкі 8).
        """
        ctx.tools_called.append("search_qmdb_companies")
        ctx.notify("ҚМДБ базасынан ізделуде...", "Ищу в базе ДУМК...")
        from search_logic import search_data
        raw_items = search_data(query) or []
        companies = [i for i in raw_items if i.get("type") == "Мекеме"]
        if city:
            c_low = city.strip().lower()
            city_filtered = [
                i for i in companies
                if c_low in str(i.get("region") or "").lower() or c_low in str(i.get("address") or "").lower()
            ]
            if city_filtered:
                companies = city_filtered
        if active_only:
            companies = [i for i in companies if "Белсенді" in str(i.get("status") or "")]

        total = len(companies)
        active_cnt = sum(1 for i in companies if "Белсенді" in str(i.get("status") or ""))
        expired_cnt = total - active_cnt
        shown = companies[: max(1, min(int(limit or 8), 15))]
        ctx.record_items_hints(shown)
        return {
            "query": query,
            "city_filter": city,
            "total_found": total,
            "active_count": active_cnt,
            "expired_or_other_count": expired_cnt,
            "items": [_compact_item(i) for i in shown],
        }

    def get_company_details(company_id: str) -> dict:
        """Нақты мекеменің ID нөмірі бойынша толық ресми ҚМДБ карточкасын (толық мекенжай, сертификат мерзімі, 2GIS сілтемесі) алады.

        Args:
            company_id: Мекеменің ID нөмірі (мысалы: '16605').
        """
        ctx.tools_called.append("get_company_details")
        ctx.notify("Мекеме деректері ашылуда...", "Открываю данные заведения...")
        from db_core import get_item_by_id
        item = get_item_by_id("c", str(company_id).strip())
        if not item:
            return {"found": False, "company_id": company_id}
        ctx.record_items_hints([item])
        return {"found": True, "item": _compact_item(item)}

    def search_qmdb_ingredients(query: str) -> dict:
        """ҚМДБ Halal Damu базасынан Е-қоспаларды (E120, E471, E476) немесе ингредиенттерді (желатин, кармин, лецитин) тексереді.

        Args:
            query: Е-код (мысалы: 'E120', 'E476') немесе қоспа атауы/сипаттамасы (мысалы: 'кармин', 'қызыл бояғыш').
        """
        ctx.tools_called.append("search_qmdb_ingredients")
        ctx.notify("Е-қоспалар базасы тексерілуде...", "Проверяю базу Е-добавок...")
        from search_logic import search_data
        raw_items = search_data(query) or []
        ings = [i for i in raw_items if i.get("type") == "Қоспа"]
        if ings:
            ctx.record_items_hints(ings[:3])
            return {"query": query, "found": True, "items": [_compact_item(i) for i in ings[:6]]}
        return {"query": query, "found": False, "items": []}

    def search_by_category(category: str, city: str = "", limit: int = 8) -> dict:
        """ҚМДБ базасынан нақты санат бойынша белсенді халал мекемелер мен өндірушілер тізімін табады.

        Args:
            category: Санат атауы немесе кілті (мысалы: 'шұжық', 'тәттілер', 'кафе', 'фастфуд', 'сүт', 'ет', 'құс еті', 'жартылай фабрикат', 'сусын', 'балмұздақ', 'нан').
            city: Қала атауы (міндетті емес, мысалы: 'Алматы', 'Астана', 'Шымкент').
            limit: Қайтарылатын ең көп нәтиже саны (әдепкі 8).
        """
        ctx.tools_called.append("search_by_category")
        ctx.notify("Санат бойынша тізім ізделуде...", "Ищу по категории...")
        from search_logic import detect_category_key_for_item, extract_city_from_text, search_by_category as _search_by_category
        cat_key = detect_category_key_for_item(category) or category.strip().lower()
        city_stems = None
        if city:
            _, city_stems = extract_city_from_text(city)
            if not city_stems:
                city_stems = [city.strip().lower()[:5]]
        items = _search_by_category(cat_key, city_stems=city_stems, active_only=True, limit=max(1, min(int(limit or 8), 15)))
        ctx.record_items_hints(items[:3])
        return {
            "category_key": cat_key,
            "city": city,
            "total_found": len(items),
            "items": [_compact_item(i) for i in items],
        }

    def find_nearby_halal(category: str = "", limit: int = 6) -> dict:
        """Пайдаланушының орналасқан жеріне ең жақын белсенді ҚМДБ халал орындарын арақашықтығымен табады.

        Args:
            category: Қосымша санат сүзгісі (міндетті емес, мысалы: 'кафе', 'фастфуд', 'ет', 'тәттілер').
            limit: Ең жақын неше орынды көрсету керек (әдепкі 6).
        """
        ctx.tools_called.append("find_nearby_halal")
        if not ctx.user_location:
            ctx.needs_location_button = True
            return {
                "needs_location": True,
                "message": "Пайдаланушы әлі геолокациясын жібермеді. Одан төмендегі «📍 Орнымды бөлісу» батырмасы арқылы орнын жіберуді сұра.",
            }
        ctx.notify("Жақын маңдағы халал орындар ізделуде...", "Ищу ближайшие халяль-места...")
        lat, lon = ctx.user_location
        from search_logic import detect_category_key_for_item, get_nearby_companies_by_category
        cat_key = detect_category_key_for_item(category) if category else None
        items = get_nearby_companies_by_category(lat, lon, category_key=cat_key, lang=ctx.lang) or []
        shown = items[: max(1, min(int(limit or 6), 10))]
        ctx.record_items_hints(shown[:3])
        return {
            "needs_location": False,
            "category": category or "all",
            "total_found": len(items),
            "items": [_compact_item(i) for i in shown],
        }

    def check_violators_blacklist(query: str) -> dict:
        """ҚМДБ Halal Damu-дың ресми «Қара тізімінен» (сертификаты кері қайтарылған немесе бұзушылық анықталған брендтер) тексереді.

        Args:
            query: Тексерілетін бренд немесе өнім атауы.
        """
        ctx.tools_called.append("check_violators_blacklist")
        ctx.notify("Қара тізім тексерілуде...", "Проверяю чёрный список...")
        try:
            from db_core import check_violators_db
            res = check_violators_db(query)
            if res:
                return {"found_in_blacklist": True, "details": res}
        except Exception as e:
            print(f"[agent_tools] check_violators_blacklist қате: {e}")
        return {"found_in_blacklist": False, "query": query}

    def lookup_barcode(barcode: str) -> dict:
        """8–14 таңбалы штрих-код бойынша өнім атауын, брендін, құрамын және ішіндегі Е-қоспаларды OpenFoodFacts + ҚМДБ базасынан тексереді.

        Args:
            barcode: Тек сандардан тұратын 8–14 таңбалы штрих-код (мысалы: '4870001234567').
        """
        ctx.tools_called.append("lookup_barcode")
        ctx.notify("Штрих-код тексерілуде...", "Проверяю штрих-код...")
        from search_logic import lookup_barcode_openfoodfacts, search_data
        clean_code = re.sub(r"\D+", "", str(barcode or ""))
        info = lookup_barcode_openfoodfacts(clean_code)
        if not info.get("found"):
            return {"found": False, "barcode": clean_code}
        brand_q = info.get("brands") or info.get("product_name") or ""
        qmdb_matches = search_data(brand_q)[:3] if brand_q else []
        ctx.record_items_hints(qmdb_matches)
        return {
            "found": True,
            "barcode": clean_code,
            "product_name": info.get("product_name", ""),
            "brands": info.get("brands", ""),
            "ingredients_text": str(info.get("ingredients_text", ""))[:500],
            "e_codes": info.get("e_codes", [])[:15],
            "qmdb_matches": [_compact_item(m) for m in qmdb_matches],
        }

    def compare_halal_items(item_a: str, item_b: str) -> dict:
        """Екі брендті, мекемені немесе Е-қоспаны ҚМДБ Halal Damu базасы бойынша қатар салыстырады.

        Args:
            item_a: Бірінші бренд/мекеме/қоспа атауы.
            item_b: Екінші бренд/мекеме/қоспа атауы.
        """
        ctx.tools_called.append("compare_halal_items")
        ctx.notify("Екі нұсқа салыстырылуда...", "Сравниваю оба варианта...")
        from search_logic import search_data
        res_a = search_data(item_a) or []
        res_b = search_data(item_b) or []
        return {
            "item_a": {"query": item_a, "total_found": len(res_a), "top_matches": [_compact_item(x) for x in res_a[:3]]},
            "item_b": {"query": item_b, "total_found": len(res_b), "top_matches": [_compact_item(x) for x in res_b[:3]]},
        }

    def search_qmdb_official_sites(query: str) -> dict:
        """Қазақстан Мұсылмандары Діни Басқармасының (ҚМДБ) ресми сайттарынан (fatua.kz, muftyat.kz, halaldamu.kz, azan.kz, muslim.kz, kitap.muftyat.kz және облыстық өкілдік сайттары) пәтуа, діни үкім, мақала немесе жаңалық іздейді.

        Args:
            query: Ізделетін діни, шариғи немесе халал тақырыбындағы сұрақ (мысалы: 'желатин үкімі ҚМДБ', 'құрбандық шарттары', 'халал сертификат талаптары').
        """
        ctx.tools_called.append("search_qmdb_official_sites")
        ctx.notify("ҚМДБ ресми сайттарынан ізделуде...", "Ищу на официальных сайтах ДУМК...")
        api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
        if not api_key:
            return {"found": False, "note": "Іздеу уақытша қолжетімсіз. fatua.kz немесе 1511 байланыс орталығына жүгініңіз."}

        site_filter = " OR ".join(f"site:{d}" for d in QMDB_CORE_SEARCH_DOMAINS)
        scoped_prompt = (
            f"Тек мына Қазақстан Мұсылмандары Діни Басқармасының (ҚМДБ) ресми сайттарынан ізде: {site_filter}.\n"
            f"Сұрақ: {query}\n"
            "Басқа бейресми сайттарды ҚОЛДАНБА. Табылған ресми ҚМДБ пәтуасын, мақаласын немесе жаңалығын қысқаша, "
            "дәл мазмұндап бер және нақты дереккөз сілтемесін көрсет. Егер ресми ҚМДБ сайттарынан табылмаса — ашық айт."
        )
        try:
            from google import genai
            from google.genai import types as gtypes
            resp = None
            try:
                client = genai.Client(api_key=api_key, http_options={"timeout": 10000})
                resp = client.models.generate_content(
                    model="gemini-3.8-flash",
                    contents=scoped_prompt,
                    config=gtypes.GenerateContentConfig(
                        tools=[gtypes.Tool(google_search=gtypes.GoogleSearch())],
                        thinking_config=gtypes.ThinkingConfig(thinking_level="low"),
                    ),
                )
            except Exception as ai_err:
                print(f"[agent_tools] search_qmdb_official_sites AI Studio іркілді ({type(ai_err).__name__}), Vertex резервіне өтуде...")
                project_id = os.environ.get("PROJECT_ID", "momyn-t1")
                v_client = genai.Client(vertexai=True, project=project_id, location="global", http_options={"timeout": 10000})
                resp = v_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=scoped_prompt,
                    config=gtypes.GenerateContentConfig(
                        tools=[gtypes.Tool(google_search=gtypes.GoogleSearch())],
                    ),
                )
            answer_text = (getattr(resp, "text", None) or "").strip()
            sources = []
            try:
                cand = resp.candidates[0]
                gm = getattr(cand, "grounding_metadata", None)
                chunks = getattr(gm, "grounding_chunks", None) or []
                for ch in chunks:
                    web = getattr(ch, "web", None)
                    uri = getattr(web, "uri", "") if web else ""
                    title = getattr(web, "title", "") if web else ""
                    if uri and any(dom in uri.lower() for dom in QMDB_OFFICIAL_DOMAINS):
                        sources.append({"title": title, "url": uri})
            except Exception:
                pass
            return {
                "found": bool(answer_text),
                "summary": answer_text[:1500],
                "official_sources": sources[:5],
            }
        except Exception as e:
            print(f"[agent_tools] search_qmdb_official_sites қате: {e}")
            return {
                "found": False,
                "fallback_links": [
                    {"name": "fatua.kz", "url": "https://fatua.kz"},
                    {"name": "muftyat.kz", "url": "https://muftyat.kz"},
                    {"name": "halaldamu.kz", "url": "https://halaldamu.kz"},
                ],
            }

    def get_qmdb_digital_resources(topic: str = "") -> dict:
        """ҚМДБ-ның ресми цифрлық ресурстарының (1511 колл-орталығы, fatua.kz, halaldamu.kz, kitap.muftyat.kz, map.muftyat.kz, zeket.online, qurban.muftyat.kz, hajj.kz) сілтемелерін қайтарады.

        Args:
            topic: Қажетті бағыт (мысалы: 'пәтуа', 'мешіт', 'кітап', 'зекет', 'құрбандық', 'қажылық', '1511').
        """
        ctx.tools_called.append("get_qmdb_digital_resources")
        return {
            "topic": topic,
            "resources": QMDB_DIGITAL_RESOURCES,
            "official_sites_count": len(QMDB_OFFICIAL_DOMAINS),
        }

    return {
        "search_qmdb_companies": search_qmdb_companies,
        "get_company_details": get_company_details,
        "search_qmdb_ingredients": search_qmdb_ingredients,
        "search_by_category": search_by_category,
        "find_nearby_halal": find_nearby_halal,
        "check_violators_blacklist": check_violators_blacklist,
        "lookup_barcode": lookup_barcode,
        "compare_halal_items": compare_halal_items,
        "search_qmdb_official_sites": search_qmdb_official_sites,
        "get_qmdb_digital_resources": get_qmdb_digital_resources,
    }
