# -*- coding: utf-8 -*-
"""fatwas.json-ды жаңарту: fatua.kz-тегі пәтуалар мен сұрақ-жауаптардың атауы мен сілтемесі (мәтіні емес).

python tools/fatwas_index.py   (~3 минут: сайтқа салмақ түсірмеу үшін секундына бір сұраудан артық жіберілмейді)
"""
import html
import json
import os
import re
import time
import urllib.request

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fatwas.json")


def page(url):
    for _ in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HalalDamuApp/1.0"}), timeout=25).read().decode("utf-8", "ignore")
        except OSError as e:
            error = e
            time.sleep(3)
    raise SystemExit(f"{url}: {error}")


found = {}
for kind in ("fatwas", "qa"):
    for n in range(1, 200):
        before = len(found)
        for path, title in re.findall(r'(?s)<a[^>]*href="(/kk/(?:fatwas|qa)/read/[^"]+)"[^>]*>(.*?)</a>', page(f"https://fatua.kz/kk/{kind}/?page={n}")):
            title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title))).strip()
            if title:
                found.setdefault(path, title)
        time.sleep(1)
        if len(found) == before:
            break
if len(found) < 700:
    raise SystemExit(f"тек {len(found)} пәтуа табылды: сайт өзгерген болуы мүмкін, fatwas.json өзгертілмеді")
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(sorted(map(list, found.items())), f, ensure_ascii=False, indent=0)
print(len(found), "пәтуа мен жауап")
