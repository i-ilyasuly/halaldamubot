# -*- coding: utf-8 -*-
"""Мекеменің картадағы нүктесі: сілтемеден дұрыс оқу және жазулы мекенжаймен салыстыру.

Таза модуль (GCP-сіз): бот та, мобильді сервер де қолданады.
"""
import json
import math
import os
import re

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
_VILLAGE = re.compile(r"(?i)\b(?:ауылы|ауыл|село|аул|поселок|посёлок|кенті|а/о)\b|\bс\.\s*[А-ЯӘІҢҒҮҰҚӨҺ]")
_RU = {
    "алматы": "алматы", "астана": "астана", "нур-султан": "астана", "нұр-сұлтан": "астана", "шымкент": "шымкент", "караганда": "қарағанды",
    "актобе": "ақтөбе", "тараз": "тараз", "павлодар": "павлодар", "усть-каменогорск": "өскемен", "семей": "семей", "атырау": "атырау",
    "костанай": "қостанай", "кызылорда": "қызылорда", "уральск": "орал", "петропавловск": "петропавл", "актау": "ақтау",
    "туркестан": "түркістан", "кокшетау": "көкшетау", "талдыкорган": "талдықорған",
}
_CITY_RU = re.compile(r"(?i)\b(?:город|г\.)\s*([а-яёәіңғүұқөһ-]+)")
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
    if _VILLAGE.search(address or ""):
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
    return ""


def fits(point, address):
    """Нүкте мекенжайдағы қаланың маңында ма. Қала танылмаса, қайшылық жоқ деп саналады."""
    city = address_city(address)
    return not city or km(point, CITY_CENTERS[city]) <= MAX_KM


_checked = None


def checked_points():
    """Мекенжайындағы көше мен үй нөмірі OpenStreetMap-та дәл табылған нүктелер: {id: {address, lat, lon}}."""
    global _checked
    if _checked is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "geo_checked.json"), encoding="utf-8") as f:
                _checked = json.load(f)
        except (OSError, ValueError):
            _checked = {}
    return _checked


def resolve(item_id, address, map_link, lat=None, lon=None):
    """-> (нүкте немесе None, қайдан: link | saved | checked | none).

    Жазулы мекенжай сілтемеден сенімдірек: сілтеме басқа қалаға апарса, ол нүкте алынбайды.
    """
    p = link_point(map_link)
    if p and fits(p, address):
        return p, "link"
    try:
        saved = (float(lat), float(lon))
    except (TypeError, ValueError):
        saved = None
    if saved:
        for q in (saved, saved[::-1]):
            if in_kz(*q) and fits(q, address) and (address_city(address) or q == saved):
                return q, "saved"
    c = checked_points().get(str(item_id))
    if c and c.get("address") == (address or ""):  # мекенжай өзгерсе, ескі нүкте қолданылмайды
        return (c["lat"], c["lon"]), "checked"
    return None, "none"
