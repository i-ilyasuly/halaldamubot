# -*- coding: utf-8 -*-
"""Қабылдау терезесінің сынақтары: Firestore мен бакеттің орнында жадтағы көшірме.  python -m unittest test_intake -v"""
import copy
import io
import json
import os
import tempfile
import unittest

from PIL import Image

import audit
import main
import pasport


class Memory:
    """Firestore-дың нағыз шектері тексеріледі: 1 МБ, тізім ішінде тізім жоқ, жолдың бөлік саны жұп."""

    def __init__(self):
        self.docs, self.private, self.public = {}, {}, {}

    def _ok(self, path, v, inside=False):
        assert path.count("/") % 2 == 1, path
        if isinstance(v, list):
            assert not inside, f"{path}: тізім ішінде тізім"
            for x in v:
                self._ok(path, x, True)
        elif isinstance(v, dict):
            for k, x in v.items():
                assert isinstance(k, str) and k, path
                self._ok(path, x)

    def get(self, path):
        return copy.deepcopy(self.docs.get(path))

    def set(self, path, data):
        self._ok(path, data)
        assert len(json.dumps(data, ensure_ascii=False).encode()) < 1_048_576, path
        self.docs[path] = copy.deepcopy(data)

    def update(self, path, data):
        self.set(path, self.docs[path] | data)

    def set_many(self, docs):
        for p, d in docs:
            self.set(p, d)

    def list(self, coll, field=None, value=None):
        n = coll.count("/") + 1
        return [(p.rsplit("/", 1)[1], copy.deepcopy(d)) for p, d in self.docs.items()
                if p.startswith(coll + "/") and p.count("/") == n and (not field or d.get(field) == value)]

    def put_file(self, name, data, ctype, cache=None):
        self.private[name] = (data, ctype, cache)

    def read_file(self, name):
        return self.private[name][0]

    def publish_file(self, name):
        self.public[name] = self.private["review/" + name]


class Req:
    def __init__(self, method, path, body=None, key=None, admin=None, **args):
        self.method, self.path, self.args = method, path, args
        self._b = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b""
        self.content_length = len(self._b)
        self.headers = {k: v for k, v in (("X-Intake-Key", key), ("X-Intake-Admin-Key", admin)) if v}

    def get_json(self, silent=True):
        try:
            return json.loads(self._b)
        except ValueError:
            return None

    def get_data(self):
        return self._b


def pic(color, fmt="PNG", size=(1600, 900)):
    im = Image.new("RGB", size, color)
    im.paste("white", (100, 100, 400, 700))
    b = io.BytesIO()
    im.save(b, fmt)
    return b.getvalue()


def passport(**kw):
    ph = lambda f, **k: {"file": f, "product": "Айран 1,2%", "seller_name": "", "barcode": "", "kind": "ресми", "source": "сайты", "url": "https://x.kz", "use": True, "flag": ""} | k
    pr = lambda n, **k: {"name": n, "category": "сүт", "weight": "", "price": "", "barcode": "", "halal": pasport.HALAL[0], "note": "", "qmdb_id": 101} | k
    return {"key": "synaq", "title": "Сынақ", "qmdb_ids": [101, 102], "researched_at": "2026-12-28", "researcher": "Claude Duet",
            "desc_kz": ["Сынақ сүт зауыты. " * 15], "desc_ru": ["Пробный молочный завод. " * 12],
            "fields": [{"group": "Негізгі мәлімет", "name": "Заңды атауы", "value": "«Сынақ» ЖШС", "source": "ҚМДБ", "date": "2026-12-28", "confidence": "жоғары"}],
            "branches": [["Зауыт", "Қарағанды"]], "certified_list": [["Сүт", "Айран 1,2%"]], "faq": [["Халал ма?", "Иә"]], "conflicts": [], "missing": [],
            "products": [pr("Айран 1,2%"), pr("Кефир", barcode="4870003750273", halal=pasport.HALAL[3], qmdb_id=102), pr("Coca-Cola", halal=pasport.HALAL[4], qmdb_id=None)],
            "photos": [ph("ayran.png"), ph("sub/kefir.jpg", product="Кефир", barcode="4870003750273"), ph("ai.png", use=False, flag="ЖИ салған")]} | kw


class Base(unittest.TestCase):
    def setUp(self):
        self.st = main._STORE = Memory()
        self.env = {"INTAKE_KEY": "k1", "INTAKE_ADMIN_KEY": "a1"}
        os.environ.update(self.env)

    def tearDown(self):
        main._STORE = None
        for k in self.env:
            os.environ.pop(k, None)

    def call(self, *a, **k):
        body, code, _ = main.intake(Req(*a, **k))
        return code, body if isinstance(body, bytes) else json.loads(body)

    def upload(self, d, skip=()):
        code, r = self.call("POST", "/passport", d, key="k1")
        self.assertEqual(code, 200, r)
        for i, p in enumerate(d["photos"]):
            name = p["file"].rsplit("/", 1)[-1]
            if name not in skip:
                self.assertEqual(self.call("POST", "/photo", pic((40 * i, 90, 160), "JPEG" if name.endswith("jpg") else "PNG"), key="k1", org=d["key"], file=name)[0], 200)
        return self.call("POST", "/finish", b"", key="k1", org=d["key"])


class Intake(Base):
    def test_keys(self):
        self.assertEqual(self.call("GET", "/health")[0], 200)
        for method, path in (("POST", "/passport"), ("POST", "/photo"), ("POST", "/finish"), ("GET", "/status"), ("GET", "/draft"), ("GET", "/photo"), ("POST", "/approve"), ("POST", "/return")):
            self.assertEqual(self.call(method, path, {}, org="synaq")[0], 401, path)
            self.assertEqual(self.call(method, path, {}, key="қате", admin="қате", org="synaq")[0], 401, path)
        self.assertEqual(self.call("POST", "/approve", {}, key="k1", org="synaq")[0], 401)  # зерттеуші өзі бекіте алмайды
        os.environ["INTAKE_KEY"] = ""
        self.assertEqual(self.call("GET", "/status", key="")[0], 401)  # кілт қойылмаса, есік жабық

    def test_whole_way(self):
        d = passport()
        self.assertEqual(self.upload(d, skip=("ai.png",))[0], 409)
        self.assertEqual(self.call("GET", "/status", key="k1", org="synaq")[1]["missing"], ["ai.png"])
        self.assertEqual(self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude")[0], 409)
        code, r = self.upload(d)
        self.assertEqual((code, r["status"], r["photos"]), (200, "review", 3))
        self.assertEqual(self.call("GET", "/draft", key="k1", org="synaq")[1]["products"][1]["name"], "Кефир")
        self.assertEqual(max(Image.open(io.BytesIO(self.call("GET", "/photo", key="k1", org="synaq", file="ai.png")[1])).size), 320)
        self.assertEqual(self.call("GET", "/photo", key="k1", org="synaq", file="joq.png")[0], 404)
        self.assertFalse(self.st.public or [p for p in self.st.docs if p.startswith(("orgs/", "org_products/"))])  # бекітілгенше ештеңе ашық емес

        code, r = self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude Code")
        self.assertEqual((code, r["version"], r["products"], r["photos_public"]), (200, 1, 3, 2), r)
        org, kefir = self.st.docs["orgs/synaq"], self.st.docs["org_products/4870003750273"]
        self.assertEqual(org["faq"], [{"q": "Халал ма?", "a": "Иә"}])
        self.assertEqual(org["halal_counts"], {pasport.HALAL[0]: 1, pasport.HALAL[3]: 1, pasport.HALAL[4]: 1})
        self.assertEqual((kefir["qmdb_id"], len(kefir["photos"]), kefir["org"]), (102, 1, "synaq"))
        self.assertEqual(len(self.st.public), 4)  # 2 сурет × 2 өлшем; ЖИ салғаны ашылмайды
        for name, (data, ctype, cache) in self.st.public.items():
            im = Image.open(io.BytesIO(data))
            self.assertEqual((im.format, max(im.size), ctype), ("WEBP", int(name.rsplit("_", 1)[1][:-5]), "image/webp"))
            self.assertIn("immutable", cache)
        self.assertEqual(len([n for n in self.st.private if n.startswith("originals/")]), 3)

    def test_second_version(self):
        self.upload(passport())
        self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude")
        d = passport()
        d["products"], d["photos"] = d["products"][:1], d["photos"][:1]
        code, r = self.call("POST", "/passport", d, key="k1")
        self.assertEqual(len(r["have"]), 1)  # бар сурет қайта сұралмайды
        self.assertEqual(self.st.docs["orgs/synaq"]["version"], 1)  # жаңасы бекітілгенше ескісі тұра береді
        self.call("POST", "/finish", b"", key="k1", org="synaq")
        r = self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude")[1]
        self.assertEqual((r["version"], r["gone"]), (2, 2))
        self.assertTrue(self.st.docs["org_products/4870003750273"]["gone"])  # өшірілмейді, белгіленеді
        self.assertEqual(len(self.st.docs["orgs/synaq/history/1"]["products"]), 3)

    def test_same_barcode_in_two_orgs(self):
        for key in ("synaq", "basqa"):
            self.upload(passport(key=key))
            r = self.call("POST", "/approve", b"", admin="a1", org=key, by="Claude")[1]
        self.assertEqual(r["barcode_clash"], [{"barcode": "4870003750273", "name": "Кефир", "org": "synaq"}])
        self.assertEqual(self.st.docs["org_products/4870003750273"]["org"], "synaq")
        self.assertIn("org_products/basqa-4870003750273", self.st.docs)

    def test_one_photo_under_two_names(self):
        d = passport()
        self.call("POST", "/passport", d, key="k1")
        for name in ("ayran.png", "kefir.jpg", "ai.png"):
            self.assertEqual(self.call("POST", "/photo", pic("blue"), key="k1", org="synaq", file=name)[0], 200)
        self.assertEqual(self.call("POST", "/finish", b"", key="k1", org="synaq")[0], 200)
        self.assertEqual(len(self.call("POST", "/passport", d, key="k1")[1]["have"]), 3)
        self.call("POST", "/photo", pic("red"), key="k1", org="synaq", file="ayran.png")  # суретті ауыстырды: соңғысы алынады
        self.call("POST", "/finish", b"", key="k1", org="synaq")
        self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude")
        ayran = next(p for p in self.st.docs["orgs/synaq"]["photos"] if p["file"] == "ayran.png")
        self.assertNotEqual(ayran["id"], self.st.docs["org_products/4870003750273"]["photos"][0])

    def test_return(self):
        self.upload(passport())
        self.assertEqual(self.call("POST", "/return", {}, admin="a1", org="synaq", by="Claude")[0], 400)
        self.call("POST", "/return", {"reason": "бағасы ескі"}, admin="a1", org="synaq", by="Claude")
        self.assertEqual(self.call("GET", "/status", key="k1")[1]["orgs"][0]["reason"], "бағасы ескі")
        self.assertEqual(self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude")[0], 409)

    def test_rules(self):
        def bad(change):
            d = passport()
            change(d)
            code, r = self.call("POST", "/passport", d, key="k1")
            self.assertEqual(code, 422, r)
            return " ".join(r["errors"])
        self.assertIn("мақтау", bad(lambda d: d["desc_kz"].append("Ең дәмді айран.")))
        self.assertIn("дереккөзі", bad(lambda d: d["fields"][0].update(source="")))
        self.assertIn("мәртебесі", bad(lambda d: d["products"][0].update(halal="халал")))
        self.assertIn("qmdb_id", bad(lambda d: d["products"][0].pop("qmdb_id")))
        self.assertIn("штрих-код", bad(lambda d: d["products"][1].update(barcode="4870003750274")))
        self.assertIn("key", bad(lambda d: d.update(key="Сынақ/../x")))
        self.assertIn("бұзылған", bad(lambda d: d["products"].append("мәтін")))
        self.assertFalse(self.st.docs)

    def test_pork_in_the_name(self):
        """Атауында шошқа еті жазылған тауар «жарамды» не «анықтау керек» болып өтпейді; сақтанып жазылған атаулар қате танылмайды."""
        def errors(name, halal):
            d = passport(); d["products"][0].update(name=name, halal=halal, qmdb_id=101)
            return [e for e in pasport.check_text(d)[0] if "шошқа" in e]
        for name in ("Пельмени говядина/свинина", "Манты гов/свин", "Стейк свиной", "Шошқа еті қосылған тұшпара"):
            self.assertTrue(errors(name, pasport.HALAL[2]), name)
            self.assertTrue(errors(name, "Анықтау керек"), name)
            self.assertFalse(errors(name, pasport.PORK), name)
        for name in ("Колбаса без свинины", "Печенье «Свинка Пеппа»", "Пельмени говяжьи"):
            self.assertFalse(errors(name, pasport.HALAL[2]), name)

    def test_photos(self):
        self.call("POST", "/passport", passport(), key="k1")
        send = lambda raw, file="ayran.png": self.call("POST", "/photo", raw, key="k1", org="synaq", file=file)
        self.assertEqual(send(b"<html>One moment, please")[1]["error"], "not_image")
        self.assertEqual(send(pic("blue"), "basqa.png")[1]["error"], "unknown_file")
        half = Image.new("RGB", (800, 800), "blue")
        half.paste((128, 128, 128), (0, 500, 800, 800))
        b = io.BytesIO()
        half.save(b, "PNG")
        self.assertEqual(send(b.getvalue())[1]["error"], "half_image")
        self.assertEqual(send(pic("blue")[:-2000])[1]["error"], "not_image")
        self.assertFalse(self.st.private)
        b, im = io.BytesIO(), Image.new("RGB", (600, 400), "blue")
        exif = Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "Телефон"
        im.save(b, "JPEG", exif=exif)
        r = send(b.getvalue())[1]
        self.assertEqual((r["w"], r["h"]), (400, 600))  # телефон бұрып түсіргені түзеледі
        small = [v[0] for n, v in self.st.private.items() if n.startswith("review/")]
        self.assertFalse(any(Image.open(io.BytesIO(x)).getexif() for x in small))


class Audit(Base):
    """Техникалық тексергіш жоғалған суретті, ашық қалған бакетті, ескірген мәртебені көре ме."""

    def run_audit(self, expires=None, fetch=None):
        st = self.st
        files = {"hd-photos": st.public, "hd-originals": st.private}

        class View:
            public, private, list = "hd-photos", "hd-originals", staticmethod(st.list)
            names = staticmethod(lambda b, pre: [n for n in files[b] if n.startswith(pre)])
        ok = lambda url: (200, "image/webp", "immutable") if "hd-photos" in url else (403, None, None)
        return audit.audit(View, st.list("orgs"), expires or {101: "2027-01-01", 102: "2026-01-01"}, "2026-12-28", fetch=fetch or ok)

    def test_audit(self):
        self.upload(passport())
        self.call("POST", "/approve", b"", admin="a1", org="synaq", by="Claude")
        self.assertEqual(self.run_audit(), [])
        self.assertIn("өткен", self.run_audit({101: "2026-12-27", 102: "2026-01-01"})[0])
        self.assertIn("енді", self.run_audit({101: "2027-01-01", 102: "2027-05-01"})[0])
        self.assertIn("базада жоқ", self.run_audit({101: "2027-01-01"})[0])
        self.assertIn("АШЫҚ", self.run_audit(fetch=lambda url: (200, "image/webp", "immutable"))[0])
        self.st.public.pop(next(iter(self.st.public)))
        self.assertIn("жоқ сурет", self.run_audit()[0])

    def test_transparent_photo_is_not_taken_for_a_broken_one(self):
        """Мөлдір фонның астында сұр түс жасырынып тұрған сурет бүтін, ал астыңғы жағы шынымен сұр сурет бүлінген."""
        clear = Image.new("RGBA", (100, 100), (128, 128, 128, 0)); clear.paste((200, 30, 30, 255), (20, 20, 80, 60))
        self.assertFalse(pasport.broken(clear))
        self.assertTrue(pasport.broken(clear.convert("RGB")))


PAGE = """<section class="reestr-single"><span>{status}</span><p>Тіркеу нөмірі № 000702</p><p>Алынған күні 16.01.2026</p>
<p>Аяқталу күні {to}</p><p>Заңды атауы «Сынақ» ЖК</p><p>Кәсіпорынның өнімдері</p><p>1. Айран 2,5%</p><p>2. Сүт 3,2%</p></section>"""


class Check(unittest.TestCase):
    """tekseru.py: паспортты ҚМДБ бетімен салыстыратын құрал қателікті көре ме."""
    def run_on(self, d, status="Белсенді", to="15.01.2099"):
        import contextlib, tekseru
        old, tekseru.get = tekseru.get, lambda url: PAGE.format(status=status, to=to).encode()
        try:
            with tempfile.TemporaryDirectory() as w, contextlib.redirect_stdout(io.StringIO()) as out:
                with open(f"{w}/x.json", "w", encoding="utf-8") as f:
                    json.dump(d, f)
                tekseru.compare(w, [f"{w}/x.json"])
            return out.getvalue()
        finally:
            tekseru.get = old

    def one(self, name="Айран 2,5%", to="15.01.2099"):
        say = lambda n, v: dict(group="Сертификат", name=n, value=v, source="halaldamu.kz", date="2026-12-29", confidence="жоғары")
        return dict(key="synaq", title="Сынақ", desc_kz=[], branches=[], conflicts=[], certified_list=[["", "Сүт 3,2%"]],
                    fields=[say("Куәлік", f"№ 000702, 16.01.2026 – {to}, «Сынақ» ЖК"), say("Беті", "https://halaldamu.kz/kz/company/synaq/")],
                    products=[dict(name=name, halal=pasport.HALAL[0], note="", barcode="")])

    def test_compare(self):
        self.assertIn("САЙ", self.run_on(self.one()))
        self.assertIn("бітетін күні", self.run_on(self.one(to="15.01.2098")))
        self.assertIn("сенім аз", self.run_on(self.one(name="Чипсы со вкусом краба")))
        self.assertIn("айтылмаған", self.run_on(self.one(), status="Тоқтатылған"))
        self.assertIn("соңғы мерзім", self.run_on(self.one(to="15.01.2020"), to="15.01.2020"))


class TestDecisionQC(unittest.TestCase):
    def test_dedicated_key_isolation_and_flag(self):
        """Қолданушылардың GEMINI_API_KEY кілтіне ЕШҚАШАН сүйенбейді — тек INTAKE_GEMINI_API_KEY."""
        import qc_decision
        old = {k: os.environ.get(k) for k in ("GEMINI_API_KEY", "INTAKE_GEMINI_API_KEY", "INTAKE_DECISION_QC")}
        try:
            os.environ["GEMINI_API_KEY"] = "user-key-must-never-be-used"
            os.environ.pop("INTAKE_GEMINI_API_KEY", None)
            os.environ.pop("INTAKE_DECISION_QC", None)
            self.assertFalse(qc_decision.is_enabled())

            os.environ["INTAKE_GEMINI_API_KEY"] = "intake-dedicated-key"
            self.assertTrue(qc_decision.is_enabled())

            os.environ["INTAKE_DECISION_QC"] = "0"
            self.assertFalse(qc_decision.is_enabled())
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_strict_three_zone_photo_classification(self):
        """Қатаң шек (p>=0.92 жасыл, haram>=0.25 сары, >=0.90 қызыл)."""
        import qc_decision
        c = qc_decision._classify_photo_probs
        self.assertEqual(c({"match": 0.95, "ai": 0.02, "promo": 0.01, "mismatch": 0.02, "haram": 0.01})[0], "green")
        # 0.90 < 0.92 қатаң шегі -> жасыл емес, сары (Neon қарайды)
        self.assertEqual(c({"match": 0.90, "ai": 0.02, "promo": 0.01, "mismatch": 0.02, "haram": 0.01})[0], "yellow")
        # Қаптамада шошқа/желатин/спирт күмәні >= 0.25 -> ЕШҚАШАН жасыл болмайды
        z_h, r_h = c({"match": 0.98, "ai": 0.01, "promo": 0.01, "mismatch": 0.01, "haram": 0.30})
        self.assertEqual(z_h, "yellow")
        self.assertIn("шошқа", r_h)
        # Сенімді ЖИ / баннер / бөтен тауар -> қызыл
        self.assertEqual(c({"match": 0.80, "ai": 0.94, "promo": 0.02, "mismatch": 0.02, "haram": 0.01})[0], "red")
        self.assertEqual(c({"match": 0.80, "ai": 0.02, "promo": 0.93, "mismatch": 0.02, "haram": 0.01})[0], "red")
        self.assertEqual(c({"match": 0.05, "ai": 0.02, "promo": 0.02, "mismatch": 0.10, "haram": 0.01})[0], "red")

    def test_text_qc_and_semantic_qmdb_match(self):
        import contextlib, qc_decision, tekseru
        res = qc_decision.check_passport_text(
            {"title": "Сынақ", "desc_kz": ["Ең сүйікті таңдау, жақында жаңа цех ашылады."], "desc_ru": [], "products": [{"name": "Бекон нарезка", "halal": pasport.HALAL[4], "note": ""}]},
            call_fn=lambda inp, qs: {
                "has_promotional_tone": {"noul": 0.91},
                "has_time_relative_phrase": {"noul": 0.88},
                "has_own_halal_verdict": {"noul": 0.10},
                "has_unflagged_pork_or_alcohol": {"noul": 0.94},
            },
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["warnings"]), 3)

        # tekseru.compare: стемминг өтпеген KZ↔RU атауды decision-2 растап, жалған «сенім аз»-ды алып тастайды
        old_get, old_en, old_m, old_t = tekseru.get, qc_decision.is_enabled, qc_decision.match_qmdb_product, qc_decision.check_passport_text
        try:
            tekseru.get = lambda url: PAGE.format(status="Жарамды", to="15.01.2099").encode()
            qc_decision.is_enabled = lambda: True
            qc_decision.match_qmdb_product = lambda name, note, lst: {"ok": True, "matched": "говяжья" in name.lower(), "prob": 0.93}
            qc_decision.check_passport_text = lambda d: {"ok": True, "warnings": [], "probs": {}}
            say = lambda n, v: dict(group="Сертификат", name=n, value=v, source="halaldamu.kz", date="2026-12-29", confidence="жоғары")
            d = dict(
                key="synaq", title="Сынақ", desc_kz=[], branches=[], conflicts=[], certified_list=[["", "Сүт 3,2%"]],
                fields=[say("Куәлік", "№ 000702, 16.01.2026 – 15.01.2099, «Сынақ» ЖК"), say("Беті", "https://halaldamu.kz/kz/company/synaq/")],
                products=[dict(name="Колбаса говяжья", halal=pasport.HALAL[0], note="", barcode="")],
            )
            with tempfile.TemporaryDirectory() as w, contextlib.redirect_stdout(io.StringIO()) as out:
                with open(f"{w}/x.json", "w", encoding="utf-8") as f:
                    json.dump(d, f)
                tekseru.compare(w, [f"{w}/x.json"])
            txt = out.getvalue()
            self.assertIn("САЙ", txt)
            self.assertIn("decision-2 растады 1", txt)
            self.assertNotIn("сенім аз", txt)
        finally:
            tekseru.get, qc_decision.is_enabled, qc_decision.match_qmdb_product, qc_decision.check_passport_text = old_get, old_en, old_m, old_t

    def test_qc_org_photos_traffic_light_cache_and_filtered_sheet(self):
        """3-түсті светофор + 5% бақылау + хэш-кэш + шешімдер.json қорғауы + сүзілген парақ."""
        import contextlib, qc_decision, tekseru
        with tempfile.TemporaryDirectory() as w:
            os.makedirs(f"{w}/in", exist_ok=True)
            os.makedirs(f"{w}/img", exist_ok=True)
            links, seen_img = [], {}
            # 16 жасыл + 2 қызыл + 2 сары = 20 сурет
            for i in range(20):
                fname = f"p_{i:02d}.jpg"
                url = f"https://shop.kz/{fname}"
                raw = pic((20 + i * 10, 120, 180), fmt="JPEG", size=(300, 300))
                with open(f"{w}/img/{fname}", "wb") as f:
                    f.write(raw)
                seen_img[url] = {"file": fname, "w": 300, "h": 300, "bytes": len(raw)}
                links.append({"product": f"Өнім {i:02d}", "url": url, "barcode": ""})

            d = passport(
                products=[{"name": f"Өнім {i:02d}", "category": "сүт", "weight": "", "price": "", "barcode": "", "halal": pasport.HALAL[0], "note": "", "qmdb_id": 101} for i in range(20)],
                photos=[],
                photo_links=links,
            )
            with open(f"{w}/in/synaq.json", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            with open(f"{w}/суреттер.json", "w", encoding="utf-8") as f:
                json.dump(seen_img, f, ensure_ascii=False)
            # Оператордың қолмен жазған шешімі басылып кетпеуі тиіс
            with open(f"{w}/шешімдер.json", "w", encoding="utf-8") as f:
                json.dump({"synaq": {"p_16.jpg": {"use": False, "flag": "қолмен белгіленген"}}}, f, ensure_ascii=False)

            photo_calls = []

            def fake_call(inp, qs):
                if "has_promotional_tone" in qs:
                    return {k: {"noul": 0.05} for k in qs}
                text_block = inp[0]["text"]
                photo_calls.append(text_block)
                # p_17 -> red (AI), p_18 & p_19 -> yellow (mismatch), қалғаны -> green
                if "Өнім 17" in text_block:
                    return {"matches_product_name": {"noul": 0.80}, "is_ai_generated": {"noul": 0.95}, "is_promo_or_logo_only": {"noul": 0.02}, "packaging_mismatch": {"noul": 0.02}, "has_haram_label_visible": {"noul": 0.01}}
                if "Өнім 18" in text_block or "Өнім 19" in text_block:
                    return {"matches_product_name": {"noul": 0.85}, "is_ai_generated": {"noul": 0.02}, "is_promo_or_logo_only": {"noul": 0.02}, "packaging_mismatch": {"noul": 0.65}, "has_haram_label_visible": {"noul": 0.01}}
                return {"matches_product_name": {"noul": 0.97}, "is_ai_generated": {"noul": 0.01}, "is_promo_or_logo_only": {"noul": 0.01}, "packaging_mismatch": {"noul": 0.02}, "has_haram_label_visible": {"noul": 0.01}}

            with contextlib.redirect_stdout(io.StringIO()):
                st1 = qc_decision.qc_org_photos(w, ["synaq"], tekseru.build, max_workers=4, call_fn=fake_call)
            # p_16 қолмен use=False болғандықтан, 19 сурет тексеріледі: 16 жасыл + 1 қызыл (p_17) + 2 сары (p_18, p_19)
            self.assertEqual(len(photo_calls), 19)
            self.assertEqual((st1["synaq"]["green"], st1["synaq"]["red"], st1["synaq"]["yellow"]), (16, 1, 2))
            self.assertGreaterEqual(st1["synaq"]["spot_check"], 1)  # 16 жасылдың кемі 1-еуі 5% бақылауға түседі

            with open(f"{w}/шешімдер.json", encoding="utf-8") as f:
                decs = json.load(f)["synaq"]
            self.assertEqual(decs["p_16.jpg"]["flag"], "қолмен белгіленген")  # қолмен жазғаны сақталды
            self.assertFalse(decs["p_17.jpg"]["use"])
            self.assertIn("ЖИ салған", decs["p_17.jpg"]["flag"])
            self.assertNotIn("auto_qc", decs["p_17.jpg"])  # канондық схема сақталған

            # 2-ші іске қосу: кэштен оқиды, сурет API-іне 0 сұрау!
            photo_calls.clear()
            with contextlib.redirect_stdout(io.StringIO()):
                qc_decision.qc_org_photos(w, ["synaq"], tekseru.build, max_workers=4, call_fn=fake_call)
            self.assertEqual(len(photo_calls), 0)

            # tekseru.sheet: тек 🟡 сары + 🔍 5% бақылауды параққа шығарады
            with contextlib.redirect_stdout(io.StringIO()) as out:
                tekseru.sheet(w, ["synaq"])
            s_out = out.getvalue()
            self.assertIn("p_18.jpg", s_out)
            self.assertIn("p_19.jpg", s_out)
            self.assertIn("5% бақылау", s_out)
            self.assertNotIn("p_17.jpg", s_out)  # 🔴 авто-жасырылған параққа түспейді

    def test_photo_links_quality_warnings(self):
        """Төмен ажыратымдылықты photo_links (w300/300x300) пен өнім көп болып сурет аз болса жұмсақ ескерту шығады (қате емес)."""
        d = passport()
        d["photos"] = []
        d["products"] = [dict(d["products"][0], name=f"Өнім {i}") for i in range(6)]
        d["photo_links"] = [
            {"product": "Өнім 0", "url": "https://images.satu.kz/231239334_w300_h300_syr.jpg"},
            {"product": "Өнім 1", "url": "https://media.shop.anvar.kz/x/300x300/pic.jpg"},
        ]
        err, warn = pasport.check_text(d)
        self.assertEqual(err, [])
        joined = "\n".join(warn)
        self.assertIn("төмен ажыратымдылықтағы", joined)
        self.assertIn("сурет сілтемесі аз", joined)

        # Жоғары сапалы >=3 сурет болса ескерту шықпайды
        d["photo_links"] = [
            {"product": f"Өнім {i}", "url": f"https://images.satu.kz/img_{i}_w640_h640_ok.jpg"}
            for i in range(3)
        ]
        err2, warn2 = pasport.check_text(d)
        self.assertEqual((err2, warn2), ([], []))


class TestRadar(Base):
    """ҚМДБ жаңару радары: топтау, 4 санаттағы diff, авто-жабу, құжат мәтіні және POST /radar."""

    def test_group_records_html_unescape_and_twins(self):
        import radar
        recs = [
            {"id": 28726, "title": "«N&#8217;MEDOV»", "legal_name": "ИП N’MEDOV", "slug": "n-medov", "certificate_status": "active", "region": {"name": "Алматы", "slug": "almaty-ru"}, "category_type": "food"},
            {"id": 28728, "title": "«N’MEDOV»", "legal_name": "ЖК N’MEDOV", "slug": "n-medov-kz", "certificate_status": "active", "region": {"name": "Алматы қ.", "slug": "almaty"}, "category_type": "food"},
        ]
        groups = radar.group_records(recs)
        self.assertEqual(len(groups), 1)
        g = next(iter(groups.values()))
        self.assertEqual(g["ids"], [28726, 28728])
        self.assertTrue(g["is_active"])
        self.assertIn("https://halaldamu.kz/company/n-medov/", g["urls"])
        self.assertIn("https://halaldamu.kz/kz/company/n-medov-kz/", g["urls"])

    def test_compute_diff_four_buckets_guard_and_autoresolve(self):
        import datetime
        import radar

        dt = datetime.datetime(2026, 12, 31, 6, 0, tzinfo=datetime.timezone.utc)
        # 1. API тым аз қайтарса, жалған «жоғалды» бермейді
        prev = {"baseline_ids": [100], "last_active": {"100": {"title": "Ескі", "region": "Алматы", "url": ""}}}
        st_bad, rep_bad = radar.compute_diff([{"id": 100, "title": "Ескі"}], prev_state=prev, min_live=50)
        self.assertFalse(rep_bad["ok"])
        self.assertEqual(rep_bad["error"], "live_too_small")
        self.assertEqual(st_bad, prev)

        # 2. 4 санаттың бәрі бір уақытта: жаңа бренд, бар брендтің жаңа ID-і, қайта белсенді 5-топ, жоғалған белсенді
        prev_full = {
            "baseline_ids": [100, 200, 300],
            "baseline_brands": {
                "бар бренд": {"title": "Бар бренд", "key": "bar-brend", "was_active": True, "group": "1"},
                "ескі мекеме": {"title": "Ескі мекеме", "key": "eski-mekeme", "was_active": False, "group": "5"},
                "жоғалған": {"title": "Жоғалған", "key": "zhogalgan", "was_active": True, "group": "1"},
            },
            "last_active": {
                "100": {"title": "Бар бренд", "region": "Алматы", "url": "https://halaldamu.kz/company/bar/"},
                "300": {"title": "Жоғалған", "region": "Астана", "url": "https://halaldamu.kz/company/gone/"},
            },
        }
        live = [
            {"id": 100, "title": "Бар бренд", "slug": "bar", "certificate_status": "active", "region": {"name": "Алматы", "slug": "almaty-ru"}},
            {"id": 105, "title": "Бар бренд", "slug": "bar-2", "certificate_status": "active", "region": {"name": "Шымкент", "slug": "shymkent-ru"}},
            {"id": 200, "title": "Ескі мекеме", "slug": "eski", "certificate_status": "active", "region": {"name": "Атырау", "slug": "atyrau-ru"}},
            {"id": 400, "title": "«Тайпа МК»", "slug": "taipa-mk", "legal_name": "ТОО Тайпа", "certificate_status": "active", "region": {"name": "Алматы", "slug": "almaty-ru"}},
            {"id": 401, "title": "«Тайпа МК»", "slug": "taipa-mk-kz", "legal_name": "ЖШС Тайпа", "certificate_status": "active", "region": {"name": "Алматы қ.", "slug": "almaty"}},
        ]
        state1, rep1 = radar.compute_diff(live, prev_state=prev_full, orgs_list=[], drafts_list=[], now=dt, min_live=3)
        self.assertTrue(rep1["ok"])
        self.assertEqual(rep1["pending_new"], 1)
        self.assertEqual(rep1["pending_brand_ids"], 1)
        self.assertEqual(rep1["pending_reactivated"], 1)
        self.assertEqual(rep1["disappeared"], 1)
        self.assertEqual(state1["pending_new"][0]["ids"], [400, 401])
        self.assertEqual(state1["pending_brand_ids"][0]["new_ids"], [105])
        self.assertEqual(state1["pending_reactivated"][0]["title"], "Ескі мекеме")
        self.assertEqual(state1["disappeared"][0]["ids"], [300])

        txt = radar.render_doc_text(state1)
        self.assertIn("14. ҚМДБ жаңару радары", txt)
        self.assertIn("«Тайпа МК»", txt)
        self.assertIn("105", txt)
        self.assertIn("Ескі мекеме", txt)
        self.assertIn("Жоғалған", txt)

        # 3. «Тайпа МК» жарияланған соң orgs ішінде пайда болады → авто-жабылып архивке түседі
        orgs = [("taipa-mk", {"title": "Тайпа МК", "qmdb_ids": [400, 401], "halal_counts": {"Жарамды": 5}, "approved_at": "2026-12-31T10:00:00+00:00"})]
        state2, rep2 = radar.compute_diff(live, prev_state=state1, orgs_list=orgs, drafts_list=[], now=dt, min_live=3)
        self.assertEqual(rep2["pending_new"], 0)
        self.assertEqual(len(state2["resolved"]), 1)
        self.assertEqual(state2["resolved"][0]["kind"], "new_brand")

    def test_http_radar_auth_seed_and_scan(self):
        import radar
        # Кілтсіз және қарапайым кілтпен — 401, GET — 405
        self.assertEqual(self.call("POST", "/radar", {})[0], 401)
        self.assertEqual(self.call("POST", "/radar", {}, key="k1")[0], 401)
        self.assertEqual(self.call("GET", "/radar", admin="a1")[0], 405)

        # Seed арқылы бастапқы тірек пен doc_id сақтау
        code, res = self.call(
            "POST",
            "/radar",
            {"doc_id": "doc-radar-14", "seed": {"baseline_ids": [10, 20], "baseline_brands": {"сынақ": {"title": "Сынақ", "was_active": True}}}},
            admin="a1",
        )
        self.assertEqual(code, 200, res)
        self.assertEqual(res["seeded_ids"], 2)
        self.assertEqual(res["doc_id"], "doc-radar-14")

        # Scan: Firestore-да сақталған doc_id автоматты қолданылады
        synced = []
        old_fetch, old_sync, old_min = radar.fetch_live_companies, radar.sync_google_doc, radar.MIN_LIVE_RECORDS
        try:
            radar.MIN_LIVE_RECORDS = 1
            radar.fetch_live_companies = lambda: [
                {"id": 10, "title": "Сынақ", "slug": "synaq", "certificate_status": "active", "region": {"name": "Алматы", "slug": "almaty-ru"}},
                {"id": 99, "title": "Жаңа мекеме", "slug": "zhana", "certificate_status": "active", "region": {"name": "Астана", "slug": "astana-ru"}},
            ]
            radar.sync_google_doc = lambda did, txt: (synced.append((did, txt)) or {"synced": True, "doc_id": did, "chars": len(txt)})
            code2, rep = self.call("POST", "/radar", {}, admin="a1")
        finally:
            radar.fetch_live_companies, radar.sync_google_doc, radar.MIN_LIVE_RECORDS = old_fetch, old_sync, old_min

        self.assertEqual(code2, 200, rep)
        self.assertEqual(rep["pending_new"], 1)
        self.assertTrue(rep["doc"]["synced"])
        self.assertEqual(synced[0][0], "doc-radar-14")
        self.assertIn("Жаңа мекеме", synced[0][1])
        # Firestore 40 000 индекс шегіне соғылмауы үшін ірі анықтамалықтар JSON-жол ретінде сақталуы тиіс
        raw_doc = self.st.docs["intake_radar/state"]
        self.assertIsInstance(raw_doc["baseline_ids_json"], str)
        self.assertIsInstance(raw_doc["baseline_brands_json"], str)
        self.assertIsInstance(raw_doc["last_active_json"], str)
        self.assertNotIn("baseline_ids", raw_doc)
        self.assertNotIn("last_active", raw_doc)


if __name__ == "__main__":
    unittest.main()
