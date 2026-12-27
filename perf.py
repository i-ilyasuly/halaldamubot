# -*- coding: utf-8 -*-
"""Жауап жолының әр қадамын миллисекундпен өлшеу (қосымша сервері).

Тек құпия белгісі дұрыс сұрауда іске қосылады: басқа сұрауларда ешбір өзгеріс жоқ. Кодта белгінің өзі емес, тек хэші тұр.
"""
import hashlib
import hmac
import time

KEY_HASH = "d54aa50c822f56f82c16b62448ce7f368ffabd16fef825a8c66ad00b1eb51888"
BOOT = time.time()     # данасы қашан іске қосылды
SERVED = [0]           # осы дана неше сұрауға жауап берді


class Trace:
    def __init__(self, model="", level="low"):
        self.t0 = time.perf_counter()
        self.model, self.level = model, level  # тегін модельдерді бір-бірімен салыстыруға: осы сұрауға ғана қолданылады
        self.marks = []
        self.info = {"uptime_s": round(time.time() - BOOT, 1), "served": SERVED[0]}

    def __call__(self, name, **extra):
        self.marks.append([round((time.perf_counter() - self.t0) * 1000, 1), name, extra] if extra else [round((time.perf_counter() - self.t0) * 1000, 1), name])

    def dump(self):
        import base_pack
        from db_core import CACHE
        return {**self.info, "base": base_pack.STATUS, "size": [len(CACHE["companies"]), len(CACHE["ingredients"])], "marks": list(self.marks)}


def open_trace(data):
    """data["trace"] = {"key": ...} дұрыс болса, Trace; әйтпесе None."""
    req = data.get("trace") if isinstance(data, dict) else None
    key = req.get("key") if isinstance(req, dict) else None
    if not isinstance(key, str) or not hmac.compare_digest(hashlib.sha256(key.encode("utf-8")).hexdigest(), KEY_HASH):
        return None
    return Trace(str(req.get("model") or ""), str(req.get("level") or "low"))


def probe(req):
    """Тегін модельдердің жылдамдығы мен лимиті (тек өлшеу кілтімен): [{model, n: [мс не қате]}]. Кілттің өзі ешқайда шықпайды."""
    import os
    import re
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=(os.environ.get("GEMINI_API_KEY") or "").strip(), http_options={"timeout": 20000})
    if req.get("list"):
        return [m.name for m in client.models.list()]
    out = []
    for model, level in (req.get("models") or [])[:12]:
        got = []
        for _ in range(min(int(req.get("n") or 1), 30)):
            t = time.perf_counter()
            try:
                cfg = types.GenerateContentConfig(max_output_tokens=60, thinking_config=types.ThinkingConfig(thinking_level=level) if level else None)
                client.models.generate_content(model=model, contents="Сәлем! Бір сөзбен жауап бер.", config=cfg)
                got.append(round((time.perf_counter() - t) * 1000))
            except Exception as e:
                s = re.sub(r"AIza[\w-]+", "***", str(e))
                got.append({"ms": round((time.perf_counter() - t) * 1000), "code": getattr(e, "code", type(e).__name__),
                            "quota": re.findall(r"'quotaId': '([^']+)'.*?'quotaValue': '(\d+)'", s) or re.findall(r"limit: \d+[^\n]{0,60}", s)[:3], "text": s[:260]})
                if req.get("stop"):
                    break
        out.append({"model": model, "got": got})
    return out


def usage(chunk):
    """Модель есептеген токендер: кіріс, кэштен, ойлану, шығыс."""
    u = getattr(chunk, "usage_metadata", None)
    if u is None:
        return {}
    names = {"in": "prompt_token_count", "cached": "cached_content_token_count", "think": "thoughts_token_count", "out": "candidates_token_count"}
    return {k: getattr(u, v, None) or 0 for k, v in names.items()}
