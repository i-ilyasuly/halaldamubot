#!/usr/bin/env python3
"""Жергілікті Iconsax (тек Bulk, 1 186 иконка) каталогынан жылдам іздеу.

Қолдану:
  python3 mobile/tools/icons/find_icon.py <сөз>
  python3 mobile/tools/icons/find_icon.py --cat essential
  python3 mobile/tools/icons/find_icon.py --cats
"""
import json
import sys
from pathlib import Path

CAT_DIR = Path(__file__).resolve().parent / "catalog"
INDEX = json.loads((CAT_DIR / "index.json").read_text(encoding="utf-8"))

# Қазақша және орысша жиі кездесетін сөздерді Iconsax ағылшын кілттеріне сәйкестендіру
SYNONYMS = {
    "сертификат": ["verify", "award", "medal", "shield", "document", "receipt"],
    "куәлік": ["verify", "award", "medal", "document", "card"],
    "халал": ["verify", "shield-tick", "tick", "award"],
    "харам": ["close-circle", "forbidden", "danger", "slash"],
    "ескерту": ["danger", "warning", "info-circle", "notification"],
    "мекенжай": ["location", "map", "routing", "gps", "building"],
    "карта": ["map", "location", "routing", "global", "gps"],
    "адрес": ["location", "map", "routing", "building"],
    "уақыт": ["clock", "timer", "calendar", "watch"],
    "мерзім": ["calendar", "clock", "timer"],
    "срок": ["calendar", "clock", "timer"],
    "құрам": ["glass", "flask", "document", "note", "clipboard", "microscope"],
    "состав": ["glass", "flask", "document", "note", "clipboard"],
    "зертхана": ["glass", "flask", "filter", "search"],
    "пәтуа": ["book", "scroll", "judge", "note", "document"],
    "фетва": ["book", "judge", "document"],
    "кітап": ["book", "teacher", "award"],
    "дүкен": ["shop", "bag", "shopping-cart", "box"],
    "магазин": ["shop", "bag", "shopping-cart"],
    "зауыт": ["building", "buildings", "box", "truck"],
    "фабрика": ["building", "buildings", "box"],
    "кафе": ["coffee", "cup", "reserve", "cake"],
    "мейрамхана": ["reserve", "coffee", "cake", "shop"],
    "ресторан": ["reserve", "coffee", "cake"],
    "сүт": ["milk", "cup", "drop"],
    "молоко": ["milk", "cup", "drop"],
    "су": ["drop", "coffee", "milk"],
    "вода": ["drop", "coffee", "milk"],
    "тәтті": ["cake", "candy", "coffee"],
    "сладости": ["cake", "candy"],
    "ет": ["pet", "reserve", "shop", "box"],
    "тағам": ["cake", "coffee", "milk", "reserve", "candy", "shop"],
    "байланыс": ["call", "sms", "message", "global"],
    "телефон": ["call", "mobile"],
    "жеткізу": ["truck", "box", "routing"],
    "доставка": ["truck", "box", "routing"],
    "кеңес": ["lamp", "magic-star", "info", "message-question"],
    "совет": ["lamp", "magic-star", "info"],
    "салыстыру": ["judge", "arrow-swap", "convert", "ranking"],
    "сравнение": ["judge", "arrow-swap", "ranking"],
    "баға": ["money", "coin", "wallet", "tag", "dollar", "receipt"],
    "штрихкод": ["barcode", "scan-barcode", "scan"],
    "сканер": ["scan", "scan-barcode", "camera"],
    "іздеу": ["search", "telescope", "eye"],
    "дереккөз": ["telescope", "link", "global", "book", "document"],
    "источник": ["telescope", "link", "global", "book"],
}


def main() -> None:
    args = sys.argv[1:]
    cats = INDEX["categories"]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        print(f"\nБарлығы: {INDEX['total']} Bulk иконка ({len(cats)} санат).")
        return
    if args[0] == "--cats":
        for cat, icons in sorted(cats.items()):
            print(f"{cat:32s} {len(icons)}")
        return
    if args[0] == "--cat" and len(args) > 1:
        cat = args[1]
        for name in cats.get(cat, []):
            print(f"{cat}/{name}:bulk")
        return

    raw_q = " ".join(args).strip().lower()
    terms = [raw_q]
    for k, vals in SYNONYMS.items():
        if raw_q in k or k in raw_q:
            terms.extend(vals)
    terms = list(dict.fromkeys(terms))

    hits = []
    for cat, icons in cats.items():
        for name in icons:
            ref = f"{cat}/{name}"
            if any(t in name or t in cat for t in terms):
                hits.append(f"{ref}:bulk")

    for h in hits[:60]:
        print(h)
    if len(hits) > 60:
        print(f"... тағы {len(hits) - 60} иконка")
    elif not hits:
        print(f"Табылмады: '{raw_q}'. Санаттарды көру: --cats")


if __name__ == "__main__":
    main()
