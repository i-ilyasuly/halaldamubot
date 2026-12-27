# -*- coding: utf-8 -*-
"""Жарияланған паспорттардың техникалық тексеруі. Тек ОҚИДЫ, ештеңе өзгертпейді.

  ORIGINALS_BUCKET=... PUBLIC_BUCKET=... python3 audit.py [мекеме кілті ...]      кілтсіз: бәрі

Не қаралады: тауар саны, әр суреттің екі өлшемі ашық бакетте тұр ма, түпнұсқасы жабықта сақталған ба, сілтемесі шынымен
ашыла ма, жабық бакет сырттан жабық па, тауардың мәртебесі ҚМДБ базасындағы бүгінгі мерзіміне сай ма.
Соңғы жолы «БӘРІ ДҰРЫС» не «ҚАТЕ: N» (шығу коды 1).
"""
import datetime
import os
import sys
import urllib.error
import urllib.request

from main import SIZES, Store
from pasport import HALAL


def head(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as r:
            return r.status, r.headers.get("Content-Type"), r.headers.get("Cache-Control")
    except urllib.error.HTTPError as e:
        return e.code, None, None


def wrong_status(p, expires, today):
    """Паспорттағы мәртебе базадағы мерзімге қайшы ма. -> түсініктеме не ''"""
    i = p.get("qmdb_id")
    if i is None:
        return ""
    if i not in expires:
        return f"qmdb_id {i} базада жоқ"
    live = expires[i] >= today
    if p["halal"] in HALAL[:3] and not live:
        return f"«жарамды» делінген, бірақ {i} мерзімі {expires[i]} күні өткен"
    if p["halal"] == HALAL[3] and live:
        return f"«мерзімі өткен» делінген, бірақ {i} енді {expires[i]} дейін жарамды"
    return ""


def audit(st, orgs, expires, today, base="https://storage.googleapis.com", fetch=head):
    bad = []
    for key, org in orgs:
        products = [p for _, p in st.list("org_products", "org", key) if not p.get("gone")]
        public, private = st.names(st.public, f"{key}/"), st.names(st.private, f"originals/{key}/")
        ids = [p["id"] for p in org["photos"]]
        mine = []
        if len(products) != org["products_count"]:
            mine.append(f"тауар саны {len(products)}, паспортта {org['products_count']}")
        lost = [f"{i}_{s}" for i in dict.fromkeys(ids) for s in SIZES if f"{key}/{i}_{s}.webp" not in public]
        if lost:
            mine.append(f"ашық бакетте жоқ сурет: {len(lost)} ({', '.join(lost[:3])})")
        saved = {n.rsplit("/", 1)[1].split(".")[0] for n in private}
        if set(ids) - saved:
            mine.append(f"түпнұсқасы жоқ сурет: {len(set(ids) - saved)}")
        for i in ids[:1] + ids[-1:]:
            code, ctype, cache = fetch(f"{base}/{st.public}/{key}/{i}_{SIZES[1]}.webp")
            if (code, ctype) != (200, "image/webp") or "immutable" not in (cache or ""):
                mine.append(f"сілтеме ашылмайды не баптауы қате: {i} -> {code} {ctype} {cache}")
        for n in private[:1]:
            code = fetch(f"{base}/{st.private}/{n}")[0]
            if code == 200:
                mine.append("ЖАБЫҚ БАКЕТ СЫРТҚА АШЫҚ ТҰР")
        mine += [f"{p['name']}: {w}" for p in products for w in [wrong_status(p, expires, today)] if w]
        bad += mine
        print(f"{key}: нұсқа {org['version']}, тауар {len(products)}, ашық сурет {len(ids)}, түпнұсқа {len(private)}", "| ДҰРЫС" if not mine else "")
        for m in mine[:20]:
            print("   ҚАТЕ:", m)
    return bad


class Reader(Store):
    def names(self, bucket, prefix):
        return [b.name for b in self.gcs.list_blobs(bucket, prefix=prefix)]


def main():
    st, want = Reader(), set(sys.argv[1:])
    orgs = [(k, o) for k, o in st.list("orgs") if not want or k in want]
    if want - {k for k, _ in orgs}:
        sys.exit(f"жарияланбаған кілт: {', '.join(want - {k for k, _ in orgs})}")
    expires = {}
    for s in st.db.collection("enriched_companies").select(["source_ids", "certificate_expires_iso"]).stream():
        d = s.to_dict()
        for i in d.get("source_ids") or [s.id]:
            expires[int(i)] = d.get("certificate_expires_iso") or ""
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5)).date().isoformat()
    bad = audit(st, orgs, expires, today, os.environ.get("STORAGE_EMULATOR_HOST") or "https://storage.googleapis.com")
    print(f"мекеме {len(orgs)}, ҚМДБ жазбасы {len(expires)}, күні {today}")
    print("БӘРІ ДҰРЫС" if not bad else f"ҚАТЕ: {len(bad)}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
