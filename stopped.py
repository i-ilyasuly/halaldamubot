"""ҚМДБ «Тоқтатылған» деп белгілеген мекемелер.

ҚМДБ API-і мұны айтпайды: тоқтатылғанды да «expired» деп береді, нақты мәртебесі тек сайттағы мекеме бетінде тұр
(2026-12-28 тексерілді). Сондықтан мерзімі өткендердің беттері оқылып, нөмірлері stopped_ids.json ішіне жиналды.
Тізім тек «мерзімі өткен» дегенді нақтылайды: API мекемені жарамды десе, оған сенеміз, сертификаты жаңарған болуы мүмкін.
"""
import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "stopped_ids.json"), encoding="utf-8") as _f:
    IDS = frozenset(str(i) for i in json.load(_f)["ids"])


def is_stopped(key):
    """key — «16611», «c_16611» не филиал нөмірімен «c_16611#2»."""
    return str(key or "").split("#")[0].removeprefix("c_") in IDS


def refine(status, key):
    return "revoked" if status == "expired" and is_stopped(key) else status
