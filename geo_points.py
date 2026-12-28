# -*- coding: utf-8 -*-
"""Мекеменің картадағы нүктесі: сілтемеден дұрыс оқу және жазулы мекенжаймен салыстыру.

Таза модуль (GCP-сіз): бот та, мобильді сервер де қолданады.
"""
import json
import math
import os
import re
from urllib.parse import quote

# Қала орталықтары (жуық): мекенжайда аталған қала мен нүктені салыстыру үшін.
CITY_CENTERS = {
    "алматы": (43.24, 76.92), "астана": (51.13, 71.43), "шымкент": (42.32, 69.60), "қарағанды": (49.80, 73.10),
    "ақтөбе": (50.28, 57.20), "тараз": (42.90, 71.37), "павлодар": (52.29, 76.95), "өскемен": (49.95, 82.60),
    "семей": (50.41, 80.25), "атырау": (47.10, 51.90), "қостанай": (53.20, 63.60), "қызылорда": (44.85, 65.50),
    "орал": (51.23, 51.37), "петропавл": (54.87, 69.15), "ақтау": (43.65, 51.17), "түркістан": (43.30, 68.25),
    "көкшетау": (53.28, 69.40), "талдықорған": (45.02, 78.37),
}
_CITY = re.compile(r"(?i)([а-яәіңғүұқөһё-]+)\s+қ(?:аласы|\.)")
# Қаладан басқа елді мекен жазылса (ауыл, шағын қала), қала орталығымен салыстыру мағынасыз.
_VILLAGE = re.compile(r"(?i)\b(?:ауылы|ауыл|село|аул|поселок|посёлок|кенті|а/о)\b")
_VILLAGE_S = re.compile(r"\bс\.\s*[А-ЯӘІҢҒҮҰҚӨҺ]")  # «с. Опытное»; бас әріппен «С. Сейфуллин» — адам аты
_RU = {
    "алматы": "алматы", "астана": "астана", "нур-султан": "астана", "нұр-сұлтан": "астана", "шымкент": "шымкент", "караганда": "қарағанды",
    "актобе": "ақтөбе", "тараз": "тараз", "павлодар": "павлодар", "усть-каменогорск": "өскемен", "семей": "семей", "атырау": "атырау",
    "костанай": "қостанай", "кызылорда": "қызылорда", "уральск": "орал", "петропавловск": "петропавл", "актау": "ақтау",
    "туркестан": "түркістан", "кокшетау": "көкшетау", "талдыкорган": "талдықорған",
}
_CITY_RU = re.compile(r"(?i)\b(?:город|г\.)\s*([а-яёәіңғүұқөһ-]+)")
_CITY_FIRST = re.compile(r"(?i)\s*(?:(?:ҚР|РК|КР)\s*,\s*)?([а-яёәіңғүұқөһ-]+)\s*[,:]")
_NUM = r"(-?\d{2,}\.\d+)"
MAX_KM = 60


def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def in_kz(lat, lon):
    return 40 <= lat <= 55.5 and 46 <= lon <= 88


def link_point(link):
    """Карта сілтемесінен (ендік, бойлық) немесе None.

    2GIS алдымен БОЙЛЫҚ, Google алдымен ЕНДІК жазады. Батыста (Атырау: 47.1 / 51.9) екі сан да ендікке де,
    бойлыққа да ұқсайды, сондықтан ретін мәніне қарап емес, сайтына қарап анықтаймыз.
    """
    if not isinstance(link, str):
        return None
    if "google" in link or "goo.gl" in link:
        m = re.search(r"!3d" + _NUM + r"!4d" + _NUM, link) or re.search(r"@" + _NUM + r"," + _NUM, link)
        if m:
            lat, lon = float(m[1]), float(m[2])
            return (lat, lon) if in_kz(lat, lon) else None
    nums = [float(n) for n in re.findall(_NUM, link)]
    if len(nums) < 2:
        return None
    a, b = nums[0], nums[1]
    lon_first = "2gis" in link or "yandex" in link
    for lat, lon in (((b, a), (a, b)) if lon_first else ((a, b), (b, a))):
        if in_kz(lat, lon):
            return lat, lon
    return None


def address_city(address):
    """Мекенжайда аталған белгілі қала (кіші әріппен). Ауыл не басқа қала да жазылса, "": салыстыруға болмайды."""
    if _VILLAGE.search(address or "") or _VILLAGE_S.search(address or ""):
        return ""
    named = [m.group(1).lower() for m in _CITY.finditer(address or "")]
    if any(n not in CITY_CENTERS and n not in _RU for n in named):
        return ""
    for m in _CITY.finditer(address or ""):
        if m.group(1).lower() in CITY_CENTERS:
            return m.group(1).lower()
        if m.group(1).lower() in _RU:
            return _RU[m.group(1).lower()]
    for m in _CITY_RU.finditer(address or ""):
        if m.group(1).lower() in _RU:
            return _RU[m.group(1).lower()]
    m = _CITY_FIRST.match(address or "")  # «Қарағанды, Юбилейный — ...»: филиалдардың мекенжайы осылай басталады
    first = m.group(1).lower() if m else ""
    return first if first in CITY_CENTERS else _RU.get(first, "")


def city_at(point, max_km=40):
    """Нүкте тұрған белгілі қала («Қарағанды») не ""."""
    name, center = min(CITY_CENTERS.items(), key=lambda c: km(point, c[1]))
    return name.capitalize() if km(point, center) <= max_km else ""


def fits(point, address):
    """Нүкте мекенжайдағы қаланың маңында ма. Қала танылмаса, қайшылық жоқ деп саналады."""
    city = address_city(address)
    return not city or km(point, CITY_CENTERS[city]) <= MAX_KM


_checked = None


def checked_points():
    """Мекенжайындағы көше мен үй нөмірі OpenStreetMap-та дәл табылған нүктелер: {id не "a:мекенжай": {address, lat, lon, approx?, link?}}."""
    global _checked
    if _checked is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "geo_checked.json"), encoding="utf-8") as f:
                _checked = json.load(f)
        except (OSError, ValueError):
            _checked = {}
    return _checked


def checked_entry(item_id, address):
    """Қолмен не ашық картадан табылған нүкте -> {address, lat, lon, approx?, link?} не None.

    approx — дәл үйі емес, көрші үй не сол ықшам аудан: қашықтық «шамамен» деп көрсетіледі.
    wrong — ҚМДБ сілтемесі апаратын қате жер (басқа филиалдың сілтемесі көшіріліп қойылған). Сілтеме сол күйі тұрғанда
    біздің нүкте алынады; ҚМДБ оны түзетсе, қайтадан сілтеменің өзіне сенеміз.
    """
    known = checked_points()
    # Чат карточкасында id «c_» белгісінсіз келеді; филиалдың тұрақты id-і жоқ, сондықтан ол мекенжайымен ізделеді.
    c = known.get(str(item_id)) or known.get(f"c_{item_id}") or known.get("a:" + str(address or ""))
    return c if c and c.get("address") == (address or "") else None  # мекенжай өзгерсе, ескі нүкте қолданылмайды


def known_wrong(item_id, address, point):
    """Сілтеме бұрын тексеріліп, қате деп табылған нүктеге апара ма."""
    c = checked_entry(item_id, address)
    return bool(point and c and c.get("wrong") and km(point, c["wrong"]) < 0.1)


def _spot(p):
    return round(p[0], 4), round(p[1], 4)


def _numbers(address):
    """Мекенжайдағы үй нөмірлері: «К.Дүйсембеков, 53/8» пен «ул. Дуйсембекова 53/8» бірдей."""
    return frozenset(re.findall(r"\d+", address or ""))


def shared_centers(rows):
    """rows: [(атауы, мекенжайы, сілтеме, lat, lon)] -> қаланың не ауылдың ортасы болып шыққан жалған нүктелер.

    2GIS үйді таппаса, сілтеме қаланың ортасын көрсетеді: Шымкентте 27 бөлек мекеме бір нүктеде тұрған (2026-12-26).
    Белгісі: үш және одан көп әртүрлі мекеме не филиал бір нүктеде, ал үй нөмірлері ортақ емес. Бір ғимараттағылар (ортақ нөмір) қалады.
    """
    at = {}
    for title, address, link, lat, lon in rows:
        spots = {_spot(p) for p in [link_point(link)] if p}
        try:
            spots.add(_spot((float(lat), float(lon))))
        except (TypeError, ValueError):
            pass
        for s in spots:
            n = _numbers(address)
            at.setdefault(s, {})[(re.sub(r"\W+", "", str(title or "").lower()), n)] = n
    out = set()
    for spot, firms in at.items():
        if len(firms) < 3:
            continue
        sets = list(firms.values())
        common = max((sum(n in s for s in sets) for n in set().union(*sets)), default=0)
        if common * 2 < len(sets) or (len(sets) == 3 and common < 2):
            out.add(spot)
    return frozenset(out)


def resolve(item_id, address, map_link, lat=None, lon=None, centers=frozenset()):
    """-> (нүкте немесе None, қайдан: link | saved | checked | none).

    centers — shared_centers тапқан жалған нүктелер: олар алынбайды.

    Жазулы мекенжай сілтемеден сенімдірек: сілтеме басқа қалаға апарса, ол нүкте алынбайды.
    """
    def false(q):  # Оралда ендік пен бойлық ұқсас: ортаның ауысқан жұбы да жалған (51.2278, 51.3865 / 51.3865, 51.2278)
        return _spot(q) in centers or _spot(q[::-1]) in centers

    p = link_point(map_link)
    if known_wrong(item_id, address, p):
        c = checked_entry(item_id, address)
        return (c["lat"], c["lon"]), "checked"
    if p and not false(p) and fits(p, address):
        return p, "link"
    try:
        saved = (float(lat), float(lon))
    except (TypeError, ValueError):
        saved = None
    if saved:
        for q in (saved, saved[::-1]):
            if in_kz(*q) and not false(q) and fits(q, address) and (address_city(address) or q == saved):
                return q, "saved"
    c = checked_entry(item_id, address)
    if c:
        return (c["lat"], c["lon"]), "checked"
    return None, "none"


def _correct(d, key, address, spots):
    point, source = resolve(key, address, d.get("map_link"), d.get("lat"), d.get("lon"), spots)
    d["lat"], d["lon"] = point or (None, None)
    entry = checked_entry(key, address) if source == "checked" else None
    if entry:
        d["geocode_source"] = "open_map"
        if entry.get("approx"):
            d["point_approx"] = True
    link = d.get("map_link") or ""
    shown = link_point(link)
    if known_wrong(key, address, shown):  # басқа филиалдың беті: орнына осы мекенжайды іздеу
        link = "https://2gis.kz/search/" + quote(re.sub(r"^(ҚР|РК)\s*,\s*", "", address).strip(" .,;")[:120], safe="")
    elif shown and (point is None or km(shown, point) > 0.3):
        # Сілтеменің ішіндегі жалған нүкте алынады; мекенжаймен іздейтін бөлігі қалады.
        link = link.split("?m=")[0]
        if link_point(link):  # бүкіл қаланы көрсететін сілтеме: орнына мекенжайдың өзімен іздеу
            text = re.split(r"[\r\n]", str(address or ""))[0].strip(" .,;")[:120]
            link = "https://2gis.kz/search/" + quote(text, safe="") if text else ""
        elif point and "/search/" in link:
            link += f"?m={point[1]:.6f}%2C{point[0]:.6f}%2F16"
    d["map_link"] = (entry or {}).get("link") or link


def correct_companies(companies):
    """Базадан оқылған мекемелер мен филиалдардың нүктесін сол жерде түзетеді (базаның өзі өзгермейді).

    Қаланың ортасына «қонған» жалған нүктенің орнына ашық картадан табылғаны қойылады; ол жоқ болса, lat/lon = None.
    """
    def branches(c):
        return [b for b in c.get("branches") or [] if isinstance(b, dict)]

    spots = shared_centers(
        (c.get("title"), p.get("address"), p.get("map_link"), p.get("lat"), p.get("lon")) for c in companies for p in [c, *branches(c)])
    for c in companies:
        _correct(c, f"c_{c.get('id')}", c.get("address"), spots)
        for b in branches(c):
            address = str(b.get("address") or "")
            _correct(b, "", address if address_city(address) or not b.get("city") else f"{b['city']}, {address}", spots)
    return companies
