# -*- coding: utf-8 -*-
"""Іздеудің жылдам нұсқасы (сынақ): нәтижесі search_logic._is_match пен brand_names.brand_asked-пен дәл бірдей.

Айырмасы біреу: мекеме атаулары әр сұрауда емес, бір рет қана «тазаланады» да, есте сақталады.
Әзірге тек өлшеу кілті бар сұрауда қосылады (perf.py), пайдаланушылардың жолы өзгерген жоқ.
"""
import contextvars
import functools
import re

FAST = contextvars.ContextVar("fast", default=False)

_STOP = {'халал', 'харам', 'рұқсат', 'ма', 'ме', 'ба', 'бе', 'па', 'пе',
         'деген', 'қандай', 'осы', 'точно', 'күдікті', 'емес',
         'өнім', 'оним', 'onim', 'тамақ', 'азық', 'дүкен', 'дукен',
         'мекеме', 'өндіруші', 'сұрайын', 'айтшы', 'білгім', 'келеді',
         'жолы', 'бұлай', 'жазады', 'жазды', 'сенен', 'маған'}


@functools.lru_cache(maxsize=20000)
def _title(title):
    from search_logic import clean_text
    text = str(title)
    return clean_text(title), text.lower(), frozenset(clean_text(w) for w in re.split(r'[\s\-/«»"\'\(\)]+', text) if w)


@functools.lru_cache(maxsize=256)
def _query(text):
    from search_logic import clean_text, get_variants
    pair = lambda s: tuple((v, clean_text(v)) for v in get_variants(s))
    words = [w for w in text.lower().replace('-', ' ').split() if len(w) > 3 and w not in _STOP]
    return pair(text), tuple(p for w in words for p in pair(w))


def is_match(query, title):
    """search_logic._is_match-тің дәл баламасы -> 'exact' | 'fuzzy' | 'none'."""
    if not title or not query:
        return 'none'
    from rapidfuzz import fuzz
    from search_logic import _is_substring_match
    clean, low, words = _title(title)
    if not clean:
        return 'none'
    variants, parts = _query(query)
    for var, v in variants:
        if 2 <= len(v) <= 3:
            if v == clean or v in words:
                return 'exact'
        elif len(v) > 3:
            if v in clean:
                return _is_substring_match(v, clean)
            if round(fuzz.partial_ratio(var, low)) > 80:
                return 'exact'
    for var, v in parts:
        if len(v) > 3:
            if v in clean:
                return _is_substring_match(v, clean)
            if round(fuzz.partial_ratio(var, low)) > 80:
                return 'exact'
    for group, exact, near in ((variants, 85, 72), (parts, 83, 70)):
        for _, v in group:
            if len(v) >= 4:
                r = round(fuzz.ratio(v, clean))
                if r >= exact:
                    return 'exact'
                if r >= near:
                    return 'fuzzy'
    return 'none'


_BRANDS = {"of": None, "by_word": {}}


def _brand_index():
    """{брендтің бірінші сөзі: [(барлық сөзі, атауы)]}; база жаңарғанда қайта құрылады."""
    from brand_names import _COMMON, _LATIN, _ORDINARY
    from db_core import CACHE
    if _BRANDS["of"] != CACHE.get("loaded_at") or _BRANDS["of"] is None:
        by_word = {}
        for card in CACHE.get("companies") or []:
            title = str(card.get("title") or "")
            for brand in re.findall(r"«([^»]+)»", title) or re.split(r"[,;]", title):
                words = re.findall(r"[a-z0-9]+", brand.lower().translate(_LATIN))
                if any(len(w) >= (3 if w.isdigit() or len(words) > 1 else 4) and w not in _COMMON and w not in _ORDINARY for w in words):
                    by_word.setdefault(words[0], {})[tuple(words)] = brand.strip()
        _BRANDS.update(of=CACHE.get("loaded_at"), by_word=by_word)
    return _BRANDS["by_word"]


def brands_in(text):
    """Сұрақта толық жазылған мекеме атаулары (brand_names.brand_asked-пен бірдей ереже), ең ұзыны бірінші."""
    from brand_names import _ENDING, _LATIN
    key = re.sub(r"[^a-z0-9]+", " ", (text or "").lower().translate(_LATIN))
    index, found = _brand_index(), {}
    said = key.split()
    for first, brands in index.items():
        if any(w.startswith(first) for w in said):
            for words, brand in brands.items():
                if re.search(r"\b" + r"\W+".join(map(re.escape, words)) + _ENDING, key):
                    found[words] = brand
    return [found[w] for w in sorted(found, key=len, reverse=True)]
