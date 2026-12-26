# -*- coding: utf-8 -*-
"""Бір мекеменің қазақша және орысша екі жазбасын біріктіру (таза модуль, базаның өзі өзгермейді).

ҚМДБ базасында «Dam You» сияқты мекеме екі бөлек id-мен тұрады: тізімде де екі рет шығатын (2026-12-27).
"""
import collections
import re

from geo_points import address_city, km

_FOLD = str.maketrans("қғңһәөүұіыё", "кгнхаоууиие")
_GENERIC = {"город", "каласи", "улица", "кошеси", "проспект", "дангили", "облиси", "область", "ауданы", "аудани", "район", "дом", "здание",
            "гимарат", "шагин", "микрорайон", "даңгыли", "село", "ауыли", "аули", "республика", "казахстан", "казакстан"}
_FORMS = re.compile(r"(?i)\b(жшс|жшқ|шқ|жқ|тоо|ооо|оо|осоо|ип|жк|ао|ақ|too|ooo|оoo|oоо|ao|кх|қх)\b")


def _letters(text):
    return re.sub(r"\W+", "", str(text or "").lower())


def _owner(c):
    return _letters(_FORMS.sub(" ", str(c.get("legal_name") or "")))


def _streets(address):
    """Көше атауының дауыссыздары: «Төреқұлов» пен «Турекулова» бірдей болады. Қала мен жалпы сөздер есептелмейді."""
    words = [w for w in re.findall(r"[а-яa-z]+", str(address or "").lower().translate(_FOLD)) if len(w) >= 4 and w not in _GENERIC]
    city = address_city(address).translate(_FOLD)
    out = {re.sub(r"[аеиоуыэюяйь]", "", w)[:4] for w in words if not city or w[:4] != city[:4]}
    return {w for w in out if len(w) >= 3}


def _plain(c):
    """Жай жарамды не мерзімі өткен жазба. Тоқтатылған, қайтарып алынған сертификат ешқашан жасырылмайды."""
    return str(c.get("status") or c.get("certificate_status") or "").lower() in ("active", "expired") and not c.get("is_stopped")


def _same(a, b, numbers):
    if not (_plain(a) and _plain(b)):
        return False
    if _owner(a) and _owner(a) == _owner(b) and not numbers:
        return bool(_streets(a.get("address")) & _streets(b.get("address")))
    if not numbers:
        return False
    if a.get("lat") is not None and b.get("lat") is not None:
        return km((a["lat"], a["lon"]), (b["lat"], b["lon"])) < 0.3
    if address_city(a.get("address")) != address_city(b.get("address")):
        return False
    return bool(_streets(a.get("address")) & _streets(b.get("address")))


def _rank(c):
    live = bool(c.get("is_active_live")) or c.get("status") == "active"
    return live, str(c.get("certificate_expires_iso") or ""), c.get("lat") is not None, len(c.get("branches") or []), "қ" in str(c.get("address") or "").lower()


def drop_twins(companies):
    """Екі рет жазылған мекеменің біреуін ғана қалдырады: жарамдысын, мерзімі ұзағын. Екіншісінің id-і source_ids-ке қосылады."""
    groups = collections.defaultdict(list)
    for i, c in enumerate(companies):
        numbers = tuple(sorted(set(re.findall(r"\d+", str(c.get("address") or "")))))
        groups[(_letters(c.get("title")), numbers)].append(i)
    gone = {}
    for (title, numbers), at in groups.items():
        if not title or len(at) < 2:
            continue
        clusters = []
        for i in at:
            home = next((cl for cl in clusters if any(_same(companies[i], companies[j], numbers) for j in cl)), None)
            if home is None:
                clusters.append([i])
            else:
                home.append(i)
        for cl in clusters:
            best = max(cl, key=lambda i: _rank(companies[i]))
            for i in cl:
                if i != best:
                    gone[i] = best
    for i, best in gone.items():
        keep, twin = companies[best], companies[i]
        ids = [str(x) for c in (keep, twin) for x in [c.get("id"), *(c.get("source_ids") or [])] if x]
        keep["source_ids"] = list(dict.fromkeys(ids))  # ескі id сұралса да, осы мекеме табылады
        for field in ("title_kz", "title_ru", "region_kz", "region_ru", "phone", "image_url"):
            if not keep.get(field) and twin.get(field):
                keep[field] = twin[field]
    return [c for i, c in enumerate(companies) if i not in gone]
