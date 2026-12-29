# -*- coding: utf-8 -*-
"""Мобильді қосымшаға арналған аутентификация (Google, Telegram OIDC, Telegram бот растауы).

Барлық деректер тек жаңа бөлек коллекцияларда сақталады:
  - app_auth_config (құжат: signing_key)
  - app_users
  - app_identities
  - app_sessions
  - app_tg_logins

Негізгі бот пен ҚМДБ базасының коллекцияларына (users, companies, enriched_companies) МҮЛДЕ тимейді.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

DEFAULT_GOOGLE_WEB_CLIENT_ID = "574858688456-ls5c8i7064896durk6gh6l4jje40k42e.apps.googleusercontent.com"
DEFAULT_TG_BOT = "halaldamu_bot"
DEFAULT_TELEGRAM_LOGIN_CLIENT_ID = "8734616545"
DEFAULT_TELEGRAM_LOGIN_REDIRECT = "https://app694630658-login.tg.dev/tglogin"

ACCESS_TTL_SEC = 3600
REFRESH_TTL_SEC = 60 * 86400
RACE_WINDOW_SEC = 30
TG_LOGIN_TTL_SEC = 300
CLOCK_SKEW_SEC = 60
JWKS_TTL_SEC = 3600
JWKS_REFETCH_COOLDOWN_SEC = 30

COL_CONFIG = "app_auth_config"
COL_USERS = "app_users"
COL_IDENTITIES = "app_identities"
COL_SESSIONS = "app_sessions"
COL_TG_LOGINS = "app_tg_logins"

GOOGLE = {
    "jwks": "https://www.googleapis.com/oauth2/v3/certs",
    "issuers": ("https://accounts.google.com", "accounts.google.com"),
}
TELEGRAM = {
    "jwks": "https://oauth.telegram.org/.well-known/jwks.json",
    "issuers": ("https://oauth.telegram.org",),
}
APPLE = {
    "jwks": "https://appleid.apple.com/auth/keys",
    "issuers": ("https://appleid.apple.com",),
}

_SHA256_DER_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,80}$")
_DOC_ID_RE = re.compile(r"^[0-9a-f]{48}$")
_SID_RE = re.compile(r"^[0-9a-f]{32}$")
_TG_REDIRECT_RE = re.compile(r"^https://app[\w-]+-login\.tg\.dev/tglogin$")
_NUMERIC_RE = re.compile(r"^\d{3,20}$")

_SIGNING_KEY_LOCK = threading.Lock()
_SIGNING_KEY_CACHE = None

_JWKS_LOCK = threading.Lock()
_JWKS_CACHE = {}  # url -> {"at": float, "fetched_at": float, "keys": list}


def _reset_caches_for_tests():
    """Тек автосынақтар үшін жадтағы кэштерді тазалайды."""
    global _SIGNING_KEY_CACHE
    with _SIGNING_KEY_LOCK:
        _SIGNING_KEY_CACHE = None
    with _JWKS_LOCK:
        _JWKS_CACHE.clear()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    if not isinstance(text, str) or not text:
        raise ValueError("empty_b64")
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _clean_str(value, max_len: int = 120):
    if not isinstance(value, str):
        return None
    s = value.strip()
    return s[:max_len] if s else None


def _as_float_ts(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, datetime):
        return val.timestamp()
    if hasattr(val, "timestamp"):
        try:
            return float(val.timestamp())
        except Exception:
            return None
    return None


def _truthy(val) -> bool:
    return val is True or val == "true"


# ──────────────────────────────────────────────────────────────────────
# Конфигурация (құпия емес ашық мәндер)
# ──────────────────────────────────────────────────────────────────────

def google_client_ids():
    raw = os.environ.get("GOOGLE_CLIENT_IDS")
    if raw is not None:
        stripped = raw.strip()
        if stripped.lower() == "none":
            return []
        if stripped:
            return [x.strip() for x in stripped.split(",") if x.strip()]
    return [DEFAULT_GOOGLE_WEB_CLIENT_ID]


def apple_client_ids():
    raw = (os.environ.get("APPLE_CLIENT_IDS") or "").strip()
    return [x.strip() for x in raw.split(",") if x.strip()] if raw else []


def telegram_bot_username():
    raw = (os.environ.get("TELEGRAM_LOGIN_BOT") or "").strip().lstrip("@")
    return raw or DEFAULT_TG_BOT


def telegram_login_config():
    raw_cid = os.environ.get("TELEGRAM_LOGIN_CLIENT_ID")
    raw_redirect = os.environ.get("TELEGRAM_LOGIN_REDIRECT")
    if raw_cid is not None and raw_cid.strip().lower() == "none":
        return None
    cid = raw_cid.strip() if (raw_cid is not None and raw_cid.strip()) else DEFAULT_TELEGRAM_LOGIN_CLIENT_ID
    redirect = raw_redirect.strip() if (raw_redirect is not None and raw_redirect.strip()) else DEFAULT_TELEGRAM_LOGIN_REDIRECT
    if _NUMERIC_RE.match(cid) and _TG_REDIRECT_RE.match(redirect):
        return {"clientId": cid, "redirectUri": redirect}
    return None


def get_config():
    g_ids = google_client_ids()
    a_ids = apple_client_ids()
    return {
        "ok": True,
        "google": bool(g_ids),
        "googleClientId": g_ids[0] if g_ids else None,
        "telegram": True,
        "telegramBot": telegram_bot_username(),
        "telegramLogin": telegram_login_config(),
        "apple": bool(a_ids),
    }


# ──────────────────────────────────────────────────────────────────────
# HMAC қол қою кілті (env немесе Firestore app_auth_config/signing_key)
# ──────────────────────────────────────────────────────────────────────

def _get_signing_key(db) -> bytes:
    env_secret = (os.environ.get("APP_AUTH_SECRET") or "").strip()
    if len(env_secret) >= 16:
        return env_secret.encode("utf-8")

    global _SIGNING_KEY_CACHE
    with _SIGNING_KEY_LOCK:
        if _SIGNING_KEY_CACHE is not None:
            return _SIGNING_KEY_CACHE

        ref = db.collection(COL_CONFIG).document("signing_key")
        snap = ref.get()
        if snap.exists:
            data = snap.to_dict() or {}
            key = data.get("key")
            if isinstance(key, str) and len(key) >= 16:
                _SIGNING_KEY_CACHE = key.encode("utf-8")
                return _SIGNING_KEY_CACHE

        generated = secrets.token_urlsafe(48)
        try:
            ref.create({"key": generated, "created_at": time.time()})
            _SIGNING_KEY_CACHE = generated.encode("utf-8")
        except Exception:
            # Басқа дана бір мезетте жасап үлгерсе, соны оқимыз.
            snap = ref.get()
            data = snap.to_dict() if snap.exists else {}
            existing = (data or {}).get("key")
            if isinstance(existing, str) and len(existing) >= 16:
                _SIGNING_KEY_CACHE = existing.encode("utf-8")
            else:
                raise RuntimeError("signing_key_unavailable")
        return _SIGNING_KEY_CACHE


def _access_sig(key: bytes, sid: str, exp: int) -> str:
    digest = hmac.new(key, f"h1acc:{sid}.{exp}".encode("ascii"), hashlib.sha256).digest()
    return _b64url_encode(digest)


def _make_access_token(key: bytes, sid: str, exp: int) -> str:
    return f"h1.{sid}.{exp}.{_access_sig(key, sid, exp)}"


def parse_access_token(key: bytes, token: str, now: float = None):
    if not isinstance(token, str):
        return None
    parts = token.split(".")
    if len(parts) != 4:
        return None
    ver, sid, exp_s, sig = parts
    if ver != "h1" or not _SID_RE.match(sid) or not sig:
        return None
    try:
        exp = int(exp_s)
    except (TypeError, ValueError):
        return None
    now_ts = time.time() if now is None else now
    if exp <= now_ts:
        return None
    expected = _access_sig(key, sid, exp)
    if not hmac.compare_digest(expected, sig):
        return None
    return sid, exp


# ──────────────────────────────────────────────────────────────────────
# OIDC RS256 ID токенін тексеру (JWKS кэш + cryptography / stdlib fallback)
# ──────────────────────────────────────────────────────────────────────

def _default_jwks_fetcher(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "HalalMaAuth/1.0"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        if resp.status != 200:
            raise RuntimeError(f"jwks_http_{resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def _get_jwk(url: str, kid: str, fetcher=None, now: float = None):
    now_ts = time.time() if now is None else now
    fetch_fn = fetcher or _default_jwks_fetcher

    with _JWKS_LOCK:
        hit = _JWKS_CACHE.get(url)
        if hit and (now_ts - hit["at"] < JWKS_TTL_SEC):
            for k in hit["keys"]:
                if k.get("kid") == kid:
                    return k
            if now_ts - hit["fetched_at"] < JWKS_REFETCH_COOLDOWN_SEC:
                return None

    data = fetch_fn(url)
    keys = data.get("keys") if isinstance(data, dict) else None
    if not isinstance(keys, list):
        keys = []

    with _JWKS_LOCK:
        _JWKS_CACHE[url] = {"at": now_ts, "fetched_at": now_ts, "keys": keys}

    for k in keys:
        if isinstance(k, dict) and k.get("kid") == kid:
            return k
    return None


def _verify_rs256_stdlib(n_bytes: bytes, e_bytes: bytes, message: bytes, signature: bytes) -> bool:
    """RFC 8017 §8.2.2 RSASSA-PKCS1-v1_5 + SHA-256 таза Python тексерушісі."""
    n = int.from_bytes(n_bytes, "big")
    e = int.from_bytes(e_bytes, "big")
    if n.bit_length() < 2048 or e < 3 or (e % 2) == 0:
        return False
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    sig_int = int.from_bytes(signature, "big")
    if sig_int <= 0 or sig_int >= n:
        return False
    em = pow(sig_int, e, n).to_bytes(k, "big")
    t_bytes = _SHA256_DER_PREFIX + hashlib.sha256(message).digest()
    pad_len = k - len(t_bytes) - 3
    if pad_len < 8:
        return False
    expected = b"\x00\x01" + (b"\xff" * pad_len) + b"\x00" + t_bytes
    return hmac.compare_digest(em, expected)


def _verify_rs256(jwk: dict, message: bytes, signature: bytes, force_stdlib_rsa: bool = False) -> bool:
    if jwk.get("kty") != "RSA":
        return False
    n_s, e_s = jwk.get("n"), jwk.get("e")
    if not isinstance(n_s, str) or not isinstance(e_s, str):
        return False
    try:
        n_bytes = _b64url_decode(n_s)
        e_bytes = _b64url_decode(e_s)
    except Exception:
        return False

    if not force_stdlib_rsa:
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import padding, rsa

            n = int.from_bytes(n_bytes, "big")
            e = int.from_bytes(e_bytes, "big")
            if n.bit_length() < 2048:
                return False
            pub = rsa.RSAPublicNumbers(e, n).public_key()
            pub.verify(signature, message, padding.PKCS1v15(), hashes.SHA256())
            return True
        except ImportError:
            pass
        except Exception:
            return False

    return _verify_rs256_stdlib(n_bytes, e_bytes, message, signature)


def verify_id_token(
    token: str,
    jwks_url: str,
    issuers,
    audiences,
    nonce=None,
    key_for=None,
    fetcher=None,
    now: float = None,
    skew_sec: int = CLOCK_SKEW_SEC,
    force_stdlib_rsa: bool = False,
):
    if not isinstance(token, str):
        return False, "malformed"
    parts = token.split(".")
    if len(parts) != 3 or not all(parts):
        return False, "malformed"
    try:
        header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
        claims = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        signature = _b64url_decode(parts[2])
    except Exception:
        return False, "malformed"
    if not isinstance(header, dict) or not isinstance(claims, dict):
        return False, "malformed"
    if header.get("alg") != "RS256":
        return False, "alg"
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        return False, "kid"

    try:
        jwk = key_for(jwks_url, kid) if key_for else _get_jwk(jwks_url, kid, fetcher=fetcher, now=now)
    except Exception:
        return False, "jwks"
    if not isinstance(jwk, dict) or jwk.get("kty") != "RSA":
        return False, "kid"

    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    if not _verify_rs256(jwk, signing_input, signature, force_stdlib_rsa=force_stdlib_rsa):
        return False, "signature"

    if claims.get("iss") not in issuers:
        return False, "issuer"

    aud_raw = claims.get("aud")
    aud_list = aud_raw if isinstance(aud_raw, list) else [aud_raw]
    if not any(str(a) in audiences for a in aud_list if a is not None):
        return False, "audience"

    now_ts = time.time() if now is None else now
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or isinstance(exp, bool) or (exp + skew_sec <= now_ts):
        return False, "expired"
    iat = claims.get("iat")
    if iat is not None:
        if not isinstance(iat, (int, float)) or isinstance(iat, bool) or (iat - skew_sec > now_ts):
            return False, "expired"

    if not _clean_str(claims.get("sub"), 256):
        return False, "malformed"

    claim_nonce = claims.get("nonce")
    if nonce is not None or claim_nonce is not None:
        if not isinstance(nonce, str) or not nonce or not isinstance(claim_nonce, str) or not claim_nonce:
            return False, "nonce"
        if not hmac.compare_digest(claim_nonce, nonce) and not hmac.compare_digest(claim_nonce, _sha256_hex(nonce)):
            return False, "nonce"

    return True, claims


# ──────────────────────────────────────────────────────────────────────
# Пайдаланушы және сессия сақтау (Firestore)
# ──────────────────────────────────────────────────────────────────────

def public_user(u: dict) -> dict:
    return {
        "id": u.get("id", ""),
        "name": u.get("name") or "",
        "firstName": u.get("first_name"),
        "lastName": u.get("last_name"),
        "email": u.get("email"),
        "photoUrl": u.get("photo_url"),
        "username": u.get("username"),
        "provider": u.get("primary_provider") or "telegram",
        "providers": list(u.get("providers") or []),
    }


def _identity_doc_id(provider: str, subject: str) -> str:
    return f"{provider}_{_sha256_hex(str(subject))[:32]}"


def _full_name(first_name, last_name, fallback=None):
    joined = " ".join(p for p in [first_name, last_name] if p).strip()
    return (joined or fallback or "")[:80]


def _upsert_user(db, provider: str, subject: str, profile: dict):
    now = time.time()
    ident_ref = db.collection(COL_IDENTITIES).document(_identity_doc_id(provider, subject))
    ident_snap = ident_ref.get()

    first_name = _clean_str(profile.get("first_name"), 60)
    last_name = _clean_str(profile.get("last_name"), 60)
    display_name = _clean_str(profile.get("name"), 80) or _full_name(first_name, last_name)
    email = _clean_str(profile.get("email"), 120)
    if email:
        email = email.lower()
    photo_url = _clean_str(profile.get("photo_url"), 500)
    username = _clean_str(profile.get("username"), 64)
    tg_id = profile.get("telegram_id")

    if ident_snap.exists:
        ident = ident_snap.to_dict() or {}
        uid = ident.get("user_id")
        if uid:
            user_ref = db.collection(COL_USERS).document(uid)
            user_snap = user_ref.get()
            if user_snap.exists:
                user = dict(user_snap.to_dict() or {})
                user.setdefault("id", uid)
                updates = {"updated_at": now}
                if not user.get("name") and display_name:
                    updates["name"] = display_name
                if not user.get("first_name") and first_name:
                    updates["first_name"] = first_name
                if not user.get("last_name") and last_name:
                    updates["last_name"] = last_name
                if photo_url and user.get("photo_url") != photo_url:
                    updates["photo_url"] = photo_url
                if email and not user.get("email"):
                    updates["email"] = email
                if username and user.get("username") != username:
                    updates["username"] = username
                if tg_id and not user.get("telegram_id"):
                    updates["telegram_id"] = tg_id
                providers = list(user.get("providers") or [])
                if provider not in providers:
                    providers.append(provider)
                    updates["providers"] = providers
                user_ref.set(updates, merge=True)
                user.update(updates)
                return user, False

    uid = f"usr_{secrets.token_hex(12)}"
    user = {
        "id": uid,
        "name": display_name or (f"@{username}" if username else ""),
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "photo_url": photo_url,
        "username": username,
        "telegram_id": tg_id,
        "primary_provider": provider,
        "providers": [provider],
        "created_at": now,
        "updated_at": now,
    }
    db.collection(COL_USERS).document(uid).set(user)
    ident_ref.set({
        "provider": provider,
        "subject": str(subject),
        "user_id": uid,
        "email": email,
        "username": username,
        "created_at": now,
    })
    return user, True


def _issue_tokens(key: bytes, sid: str, now: float = None):
    now_ts = time.time() if now is None else now
    secret = _b64url_encode(secrets.token_bytes(32))
    acc_exp = int(now_ts) + ACCESS_TTL_SEC
    ref_exp = now_ts + REFRESH_TTL_SEC
    tokens = {
        "accessToken": _make_access_token(key, sid, acc_exp),
        "accessExpiresAt": _iso(acc_exp),
        "refreshToken": f"{sid}.{secret}",
        "refreshExpiresAt": _iso(ref_exp),
    }
    return tokens, _sha256_hex(secret), ref_exp


def _clean_client(data) -> dict:
    raw = data.get("client") if isinstance(data, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    platform = raw.get("platform")
    if platform not in ("ios", "android", "web"):
        platform = "unknown"
    return {
        "platform": platform,
        "device": _clean_str(raw.get("device"), 80),
        "app_version": _clean_str(raw.get("appVersion"), 20),
    }


def _create_session(db, user_id: str, provider: str, client: dict, ip: str):
    key = _get_signing_key(db)
    now = time.time()
    sid = uuid.uuid4().hex
    tokens, refresh_hash, ref_exp = _issue_tokens(key, sid, now=now)
    db.collection(COL_SESSIONS).document(sid).set({
        "id": sid,
        "user_id": user_id,
        "provider": provider,
        "refresh_hash": refresh_hash,
        "prev_hash": None,
        "platform": client.get("platform"),
        "device": client.get("device"),
        "app_version": client.get("app_version"),
        "ip": _clean_str(ip, 64),
        "created_at": now,
        "expires_at": ref_exp,
        "rotated_at": None,
        "revoked_at": None,
        "revoke_reason": None,
    })
    return tokens


def _signed_in_response(db, provider: str, subject: str, profile: dict, data: dict, ip: str):
    user, is_new = _upsert_user(db, provider, subject, profile)
    session = _create_session(db, user["id"], provider, _clean_client(data), ip)
    return 200, {"ok": True, "session": session, "user": public_user(user), "isNew": is_new}


_UID_CACHE = {}
_UID_CACHE_LOCK = threading.Lock()
_UID_CACHE_TTL_SEC = 60.0


def _invalidate_uid_cache(sid: str):
    if not sid:
        return
    with _UID_CACHE_LOCK:
        for k in [k for k in _UID_CACHE if k[1] == sid]:
            _UID_CACHE.pop(k, None)


def authenticate_uid(db, auth_header: str, now: float = None) -> str:
    """/v1/chat және /v1/feedback үшін жылдам аутентификация: тек user_id қайтарады.

    COL_USERS құжатын артық оқымайды (1 Firestore RPC үнемдейді) және расталған сессияны
    60 секундқа RAM-да кэштейді (қайталама сұрауларда 0 Firestore RPC, ~80-120 мс үнем).
    """
    if not isinstance(auth_header, str) or not auth_header.startswith("Bearer "):
        return ""
    token = auth_header[7:].strip()
    key = _get_signing_key(db)
    parsed = parse_access_token(key, token, now=now)
    if not parsed:
        return ""
    sid, token_exp = parsed
    now_ts = time.time() if now is None else now
    cache_key = (id(db), sid)
    with _UID_CACHE_LOCK:
        hit = _UID_CACHE.get(cache_key)
        if hit and hit[1] > now_ts:
            return hit[0]
    s_snap = db.collection(COL_SESSIONS).document(sid).get()
    if not s_snap.exists:
        return ""
    s = s_snap.to_dict() or {}
    if s.get("revoked_at"):
        return ""
    exp_ts = _as_float_ts(s.get("expires_at"))
    if exp_ts is None or exp_ts <= now_ts:
        return ""
    uid = str(s.get("user_id") or "")
    if not uid:
        return ""
    ttl_until = min(now_ts + _UID_CACHE_TTL_SEC, exp_ts, float(token_exp))
    with _UID_CACHE_LOCK:
        if len(_UID_CACHE) > 2048:
            _UID_CACHE.clear()
        _UID_CACHE[cache_key] = (uid, ttl_until)
    return uid


def authenticate(db, auth_header: str, now: float = None):
    if not isinstance(auth_header, str) or not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    key = _get_signing_key(db)
    parsed = parse_access_token(key, token, now=now)
    if not parsed:
        return None
    sid, _exp = parsed
    now_ts = time.time() if now is None else now
    s_snap = db.collection(COL_SESSIONS).document(sid).get()
    if not s_snap.exists:
        return None
    s = s_snap.to_dict() or {}
    if s.get("revoked_at"):
        return None
    exp_ts = _as_float_ts(s.get("expires_at"))
    if exp_ts is None or exp_ts <= now_ts:
        return None
    uid = s.get("user_id")
    if not uid:
        return None
    u_snap = db.collection(COL_USERS).document(uid).get()
    if not u_snap.exists:
        return None
    user = dict(u_snap.to_dict() or {})
    user.setdefault("id", uid)
    return user, sid


def _parse_refresh(token):
    if not isinstance(token, str) or "." not in token:
        return None
    sid, secret = token.split(".", 1)
    if not _SID_RE.match(sid) or len(secret) < 20:
        return None
    return sid, secret


# ──────────────────────────────────────────────────────────────────────
# Telegram бот растау көмекшілері (handlers_message / handlers_callback)
# ──────────────────────────────────────────────────────────────────────

def tg_login_doc_id(token: str) -> str:
    return _sha256_hex(token)[:48]


def lookup_tg_login(db, token: str, now: float = None):
    if not isinstance(token, str) or not _TOKEN_RE.match(token):
        return None
    now_ts = time.time() if now is None else now
    doc_id = tg_login_doc_id(token)
    snap = db.collection(COL_TG_LOGINS).document(doc_id).get()
    if not snap.exists:
        return None
    row = snap.to_dict() or {}
    if row.get("consumed_at") or row.get("rejected_at") or row.get("confirmed_at"):
        return None
    exp = _as_float_ts(row.get("expires_at"))
    if exp is None or exp <= now_ts:
        return None
    return doc_id


def confirm_tg_login(db, doc_id: str, tg_user: dict, now: float = None) -> bool:
    if not isinstance(doc_id, str) or not _DOC_ID_RE.match(doc_id):
        return False
    if not isinstance(tg_user, dict) or not tg_user.get("id"):
        return False
    now_ts = time.time() if now is None else now
    ref = db.collection(COL_TG_LOGINS).document(doc_id)
    snap = ref.get()
    if not snap.exists:
        return False
    row = snap.to_dict() or {}
    if row.get("consumed_at") or row.get("rejected_at") or row.get("confirmed_at"):
        return False
    exp = _as_float_ts(row.get("expires_at"))
    if exp is None or exp <= now_ts:
        return False
    clean_user = {
        "id": int(tg_user["id"]),
        "first_name": _clean_str(tg_user.get("first_name"), 60) or "",
        "last_name": _clean_str(tg_user.get("last_name"), 60),
        "username": _clean_str(tg_user.get("username"), 64),
    }
    ref.update({"confirmed_at": now_ts, "tg_user": clean_user})
    return True


def reject_tg_login(db, doc_id: str, now: float = None) -> bool:
    if not isinstance(doc_id, str) or not _DOC_ID_RE.match(doc_id):
        return False
    now_ts = time.time() if now is None else now
    ref = db.collection(COL_TG_LOGINS).document(doc_id)
    snap = ref.get()
    if not snap.exists:
        return False
    row = snap.to_dict() or {}
    if row.get("consumed_at") or row.get("rejected_at") or row.get("confirmed_at"):
        return False
    exp = _as_float_ts(row.get("expires_at"))
    if exp is None or exp <= now_ts:
        return False
    ref.update({"rejected_at": now_ts})
    return True


def _consume_tg_login(db, doc_id: str, now_ts: float):
    """Telegram растауын бір рет қана қабылдайды. Қайтаруы: ('ok', tg_user) | ('pending', None) | ('expired', None)."""
    ref = db.collection(COL_TG_LOGINS).document(doc_id)

    def _check_row(row):
        if not row or row.get("consumed_at") or row.get("rejected_at"):
            return "expired", None
        confirmed = _as_float_ts(row.get("confirmed_at"))
        exp = _as_float_ts(row.get("expires_at"))
        if not confirmed:
            if exp is None or exp <= now_ts:
                return "expired", None
            return "pending", None
        if confirmed + TG_LOGIN_TTL_SEC <= now_ts:
            return "expired", None
        tg_user = row.get("tg_user")
        if not isinstance(tg_user, dict) or not tg_user.get("id"):
            return "expired", None
        return "ok", tg_user

    if hasattr(db, "transaction"):
        try:
            from google.cloud import firestore as _fs

            tx = db.transaction()

            @_fs.transactional
            def _run(transaction):
                snap = ref.get(transaction=transaction)
                if not snap.exists:
                    return "expired", None
                st, tg_user = _check_row(snap.to_dict() or {})
                if st == "ok":
                    transaction.update(ref, {"consumed_at": now_ts})
                return st, tg_user

            return _run(tx)
        except ImportError:
            pass

    snap = ref.get()
    if not snap.exists:
        return "expired", None
    st, tg_user = _check_row(snap.to_dict() or {})
    if st == "ok":
        ref.update({"consumed_at": now_ts})
    return st, tg_user


# ──────────────────────────────────────────────────────────────────────
# HTTP өңдеушілер: (status_code, payload_dict)
# ──────────────────────────────────────────────────────────────────────

def handle_config():
    return 200, get_config()


def handle_google(db, data, ip="", key_for=None, fetcher=None, now: float = None, force_stdlib_rsa: bool = False):
    if not isinstance(data, dict):
        return 400, {"ok": False, "error": "bad_request"}
    ids = google_client_ids()
    if not ids:
        return 503, {"ok": False, "error": "google_disabled"}
    id_token = data.get("idToken")
    nonce = data.get("nonce")
    if not isinstance(id_token, str) or len(id_token) < 20 or len(id_token) > 4096:
        return 400, {"ok": False, "error": "bad_request"}
    if not isinstance(nonce, str) or len(nonce) < 8 or len(nonce) > 128:
        return 400, {"ok": False, "error": "bad_request"}

    ok, res = verify_id_token(
        id_token,
        jwks_url=GOOGLE["jwks"],
        issuers=GOOGLE["issuers"],
        audiences=ids,
        nonce=nonce,
        key_for=key_for,
        fetcher=fetcher,
        now=now,
        force_stdlib_rsa=force_stdlib_rsa,
    )
    if not ok:
        return (502 if res == "jwks" else 401), {"ok": False, "error": "bad_token", "reason": res}

    cl = res
    email = cl.get("email") if _truthy(cl.get("email_verified")) else None
    profile = {
        "name": cl.get("name"),
        "first_name": cl.get("given_name") or cl.get("name"),
        "last_name": cl.get("family_name"),
        "email": email,
        "photo_url": cl.get("picture"),
    }
    return _signed_in_response(db, "google", str(cl["sub"]), profile, data, ip)


def handle_telegram_oidc(db, data, ip="", key_for=None, fetcher=None, now: float = None, force_stdlib_rsa: bool = False):
    if not isinstance(data, dict):
        return 400, {"ok": False, "error": "bad_request"}
    cfg = telegram_login_config()
    if not cfg:
        return 503, {"ok": False, "error": "telegram_login_disabled"}
    id_token = data.get("idToken")
    nonce = data.get("nonce")
    if not isinstance(id_token, str) or len(id_token) < 20 or len(id_token) > 4096:
        return 400, {"ok": False, "error": "bad_request"}
    if nonce is not None and (not isinstance(nonce, str) or len(nonce) < 8 or len(nonce) > 128):
        return 400, {"ok": False, "error": "bad_request"}

    ok, res = verify_id_token(
        id_token,
        jwks_url=TELEGRAM["jwks"],
        issuers=TELEGRAM["issuers"],
        audiences=[cfg["clientId"]],
        nonce=nonce,
        key_for=key_for,
        fetcher=fetcher,
        now=now,
        force_stdlib_rsa=force_stdlib_rsa,
    )
    if not ok:
        return (502 if res == "jwks" else 401), {"ok": False, "error": "bad_token", "reason": res}

    cl = res
    raw_id = cl.get("id")
    if isinstance(raw_id, bool):
        return 401, {"ok": False, "error": "bad_token", "reason": "no_id"}
    try:
        tg_id = int(raw_id)
    except (TypeError, ValueError):
        return 401, {"ok": False, "error": "bad_token", "reason": "no_id"}
    if tg_id <= 0:
        return 401, {"ok": False, "error": "bad_token", "reason": "no_id"}

    profile = {
        "name": cl.get("name"),
        "first_name": cl.get("given_name") or cl.get("name"),
        "last_name": cl.get("family_name"),
        "username": cl.get("preferred_username"),
        "photo_url": cl.get("picture"),
        "telegram_id": tg_id,
    }
    return _signed_in_response(db, "telegram", str(tg_id), profile, data, ip)


def handle_telegram_link_start(db, ip="", now: float = None):
    now_ts = time.time() if now is None else now
    token = _b64url_encode(secrets.token_bytes(24))
    doc_id = tg_login_doc_id(token)
    db.collection(COL_TG_LOGINS).document(doc_id).set({
        "id": doc_id,
        "ip": _clean_str(ip, 64),
        "created_at": now_ts,
        "expires_at": now_ts + TG_LOGIN_TTL_SEC,
        "confirmed_at": None,
        "consumed_at": None,
        "rejected_at": None,
        "tg_user": None,
    })
    bot = telegram_bot_username()
    return 200, {
        "ok": True,
        "token": token,
        "bot": bot,
        "url": f"https://t.me/{bot}?start=login_{token}",
        "app": f"tg://resolve?domain={bot}&start=login_{token}",
        "expiresIn": TG_LOGIN_TTL_SEC,
    }


def handle_telegram_link_poll(db, data, ip="", now: float = None):
    if not isinstance(data, dict):
        return 400, {"ok": False, "error": "bad_request"}
    token = data.get("token")
    if not isinstance(token, str) or not _TOKEN_RE.match(token):
        return 400, {"ok": False, "error": "bad_request"}
    now_ts = time.time() if now is None else now
    doc_id = tg_login_doc_id(token)
    st, tg_user = _consume_tg_login(db, doc_id, now_ts)
    if st == "pending":
        return 202, {"ok": False, "error": "pending"}
    if st != "ok" or not tg_user:
        return 410, {"ok": False, "error": "expired"}

    tg_id = int(tg_user["id"])
    profile = {
        "first_name": tg_user.get("first_name"),
        "last_name": tg_user.get("last_name"),
        "username": tg_user.get("username"),
        "telegram_id": tg_id,
    }
    return _signed_in_response(db, "telegram", str(tg_id), profile, data, ip)


def handle_refresh(db, data, now: float = None):
    if not isinstance(data, dict):
        return 400, {"ok": False, "error": "bad_request"}
    parsed = _parse_refresh(data.get("refreshToken"))
    if not parsed:
        return 401, {"ok": False, "error": "refresh_invalid"}
    sid, secret = parsed
    now_ts = time.time() if now is None else now
    ref = db.collection(COL_SESSIONS).document(sid)
    snap = ref.get()
    if not snap.exists:
        return 401, {"ok": False, "error": "refresh_invalid"}
    s = snap.to_dict() or {}
    if s.get("revoked_at"):
        return 401, {"ok": False, "error": "refresh_revoked"}
    exp_ts = _as_float_ts(s.get("expires_at"))
    if exp_ts is None or exp_ts <= now_ts:
        return 401, {"ok": False, "error": "refresh_expired"}

    h = _sha256_hex(secret)
    cur_hash = s.get("refresh_hash") or ""
    prev_hash = s.get("prev_hash") or ""

    if cur_hash and hmac.compare_digest(h, cur_hash):
        key = _get_signing_key(db)
        tokens, new_hash, new_exp = _issue_tokens(key, sid, now=now_ts)
        ref.set({
            "prev_hash": cur_hash,
            "refresh_hash": new_hash,
            "expires_at": new_exp,
            "rotated_at": now_ts,
        }, merge=True)
        uid = s.get("user_id")
        u_snap = db.collection(COL_USERS).document(uid).get() if uid else None
        user = dict(u_snap.to_dict() or {}) if (u_snap and u_snap.exists) else {"id": uid or ""}
        user.setdefault("id", uid or "")
        return 200, {"ok": True, "session": tokens, "user": public_user(user)}

    if prev_hash and hmac.compare_digest(h, prev_hash):
        rotated_at = _as_float_ts(s.get("rotated_at"))
        if rotated_at is not None and (now_ts - rotated_at) < RACE_WINDOW_SEC:
            return 409, {"ok": False, "error": "refresh_race"}
        ref.set({"revoked_at": now_ts, "revoke_reason": "refresh_reused"}, merge=True)
        return 401, {"ok": False, "error": "refresh_reused"}

    return 401, {"ok": False, "error": "refresh_invalid"}


def handle_logout(db, data, now: float = None):
    if not isinstance(data, dict):
        return 200, {"ok": True}
    parsed = _parse_refresh(data.get("refreshToken"))
    if not parsed:
        return 200, {"ok": True}
    sid, secret = parsed
    ref = db.collection(COL_SESSIONS).document(sid)
    snap = ref.get()
    if snap.exists:
        s = snap.to_dict() or {}
        cur_hash = s.get("refresh_hash") or ""
        if cur_hash and hmac.compare_digest(_sha256_hex(secret), cur_hash):
            ref.set({"revoked_at": time.time() if now is None else now, "revoke_reason": "logout"}, merge=True)
            _invalidate_uid_cache(sid)
    return 200, {"ok": True}


def handle_me_get(db, auth_header: str, now: float = None):
    res = authenticate(db, auth_header, now=now)
    if not res:
        return 401, {"ok": False, "error": "unauthorized"}
    user, _sid = res
    return 200, {"ok": True, "user": public_user(user)}


def handle_me_patch(db, auth_header: str, data, now: float = None):
    res = authenticate(db, auth_header, now=now)
    if not res:
        return 401, {"ok": False, "error": "unauthorized"}
    user, _sid = res
    if not isinstance(data, dict):
        return 400, {"ok": False, "error": "bad_request"}
    name = data.get("name")
    if not isinstance(name, str):
        return 400, {"ok": False, "error": "bad_name"}
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 80:
        return 400, {"ok": False, "error": "bad_name"}
    now_ts = time.time() if now is None else now
    db.collection(COL_USERS).document(user["id"]).set({"name": clean_name, "updated_at": now_ts}, merge=True)
    user["name"] = clean_name
    user["updated_at"] = now_ts
    return 200, {"ok": True, "user": public_user(user)}
