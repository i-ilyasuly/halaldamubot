# -*- coding: utf-8 -*-
"""Жауап жолының әр қадамын миллисекундпен өлшеу (қосымша сервері).

Тек құпия белгісі дұрыс сұрауда іске қосылады: басқа сұрауларда ешбір өзгеріс жоқ. Кодта белгінің өзі емес, тек хэші тұр.
exp — «осылай жасасақ, қанша болады?» деген сынақ нұсқалары: пайдаланушыға әсер етпей, шын серверде салыстыруға арналған.
"""
import hashlib
import hmac
import time

KEY_HASH = "d54aa50c822f56f82c16b62448ce7f368ffabd16fef825a8c66ad00b1eb51888"
BOOT = time.time()     # данасы қашан іске қосылды
SERVED = [0]           # осы дана неше сұрауға жауап берді


class Trace:
    def __init__(self, exp=None):
        self.t0 = time.perf_counter()
        self.exp = exp if isinstance(exp, dict) else {}
        self.marks = []
        self.info = {"uptime_s": round(time.time() - BOOT, 1), "served": SERVED[0]}

    def __call__(self, name, **extra):
        self.marks.append([round((time.perf_counter() - self.t0) * 1000, 1), name, extra] if extra else [round((time.perf_counter() - self.t0) * 1000, 1), name])

    def dump(self):
        return {**self.info, "exp": self.exp, "marks": list(self.marks)}


def open_trace(data):
    """data["trace"] = {"key": ..., "exp": {...}} дұрыс болса, Trace; әйтпесе None."""
    req = data.get("trace") if isinstance(data, dict) else None
    key = req.get("key") if isinstance(req, dict) else None
    if not isinstance(key, str) or not hmac.compare_digest(hashlib.sha256(key.encode("utf-8")).hexdigest(), KEY_HASH):
        return None
    return Trace(req.get("exp"))


def usage(chunk):
    """Модель есептеген токендер: кіріс, кэштен, ойлану, шығыс."""
    u = getattr(chunk, "usage_metadata", None)
    if u is None:
        return {}
    names = {"in": "prompt_token_count", "cached": "cached_content_token_count", "think": "thoughts_token_count", "out": "candidates_token_count"}
    return {k: getattr(u, v, None) or 0 for k, v in names.items()}
