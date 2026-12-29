# -*- coding: utf-8 -*-
"""mobile_auth.py автосынақтары (FakeFirestore + RSA-2048 JWKS + cryptography және таза Python fallback)."""
import base64
import hashlib
import json
import os
import time
import unittest

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import mobile_auth


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _int_b64u(n: int) -> str:
    length = (n.bit_length() + 7) // 8
    return _b64u(n.to_bytes(length, "big"))


class FakeSnap:
    def __init__(self, data):
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocRef:
    def __init__(self, store, col, doc_id):
        self._store = store
        self._col = col
        self._id = doc_id

    def get(self, transaction=None):
        return FakeSnap(self._store.get(self._col, {}).get(self._id))

    def set(self, data, merge=False):
        bucket = self._store.setdefault(self._col, {})
        if merge and self._id in bucket:
            merged = dict(bucket[self._id])
            merged.update(data)
            bucket[self._id] = merged
        else:
            bucket[self._id] = dict(data)

    def create(self, data):
        bucket = self._store.setdefault(self._col, {})
        if self._id in bucket:
            raise FileExistsError("already exists")
        bucket[self._id] = dict(data)

    def update(self, data):
        bucket = self._store.setdefault(self._col, {})
        if self._id not in bucket:
            raise KeyError("not found")
        merged = dict(bucket[self._id])
        merged.update(data)
        bucket[self._id] = merged


class FakeCollection:
    def __init__(self, store, name):
        self._store = store
        self._name = name

    def document(self, doc_id):
        return FakeDocRef(self._store, self._name, doc_id)


class FakeFirestore:
    def __init__(self):
        self.data = {}

    def collection(self, name):
        return FakeCollection(self.data, name)


class MobileAuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pub_nums = cls.priv.public_key().public_numbers()
        cls.kid = "test-key-1"
        cls.jwk = {
            "kty": "RSA",
            "kid": cls.kid,
            "alg": "RS256",
            "use": "sig",
            "n": _int_b64u(pub_nums.n),
            "e": _int_b64u(pub_nums.e),
        }
        cls.key_for = lambda self_or_none, url, kid: cls.jwk if kid == cls.kid else None

    def setUp(self):
        mobile_auth._reset_caches_for_tests()
        self.db = FakeFirestore()
        self.now = 1_800_000_000.0
        self._orig_env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._orig_env)

    def _sign_jwt(self, claims, kid=None, alg="RS256"):
        header = {"alg": alg, "typ": "JWT", "kid": kid or self.kid}
        h = _b64u(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        p = _b64u(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
        sig = self.priv.sign(f"{h}.{p}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
        return f"{h}.{p}.{_b64u(sig)}"

    def test_config_defaults(self):
        os.environ.pop("GOOGLE_CLIENT_IDS", None)
        os.environ.pop("TELEGRAM_LOGIN_CLIENT_ID", None)
        os.environ.pop("TELEGRAM_LOGIN_REDIRECT", None)
        os.environ.pop("APPLE_CLIENT_IDS", None)
        status, cfg = mobile_auth.handle_config()
        self.assertEqual(status, 200)
        self.assertTrue(cfg["ok"])
        self.assertTrue(cfg["google"])
        self.assertEqual(cfg["googleClientId"], mobile_auth.DEFAULT_GOOGLE_WEB_CLIENT_ID)
        self.assertTrue(cfg["telegram"])
        self.assertEqual(cfg["telegramBot"], "halaldamu_bot")
        self.assertEqual(cfg["telegramLogin"], {
            "clientId": mobile_auth.DEFAULT_TELEGRAM_LOGIN_CLIENT_ID,
            "redirectUri": mobile_auth.DEFAULT_TELEGRAM_LOGIN_REDIRECT,
        })
        self.assertFalse(cfg["apple"])

    def test_verify_id_token_crypto_and_stdlib(self):
        nonce = "nonce_1234567890"
        claims = {
            "iss": "https://accounts.google.com",
            "aud": mobile_auth.DEFAULT_GOOGLE_WEB_CLIENT_ID,
            "sub": "google-sub-1",
            "exp": int(self.now) + 300,
            "iat": int(self.now) - 10,
            "nonce": hashlib.sha256(nonce.encode("utf-8")).hexdigest(),
            "email": "User@Example.com",
            "email_verified": True,
        }
        tok = self._sign_jwt(claims)
        kf = lambda url, kid: self.jwk if kid == self.kid else None

        for use_stdlib in (False, True):
            ok, res = mobile_auth.verify_id_token(
                tok,
                jwks_url=mobile_auth.GOOGLE["jwks"],
                issuers=mobile_auth.GOOGLE["issuers"],
                audiences=[mobile_auth.DEFAULT_GOOGLE_WEB_CLIENT_ID],
                nonce=nonce,
                key_for=kf,
                now=self.now,
                force_stdlib_rsa=use_stdlib,
            )
            self.assertTrue(ok, msg=f"stdlib={use_stdlib} res={res}")
            self.assertEqual(res["sub"], "google-sub-1")

        # Wrong audience
        ok, err = mobile_auth.verify_id_token(tok, mobile_auth.GOOGLE["jwks"], mobile_auth.GOOGLE["issuers"], ["other"], nonce=nonce, key_for=kf, now=self.now)
        self.assertFalse(ok)
        self.assertEqual(err, "audience")

        # Bad signature (tampered payload)
        parts = tok.split(".")
        bad_payload = _b64u(json.dumps({**claims, "sub": "evil"}).encode("utf-8"))
        tampered = f"{parts[0]}.{bad_payload}.{parts[2]}"
        for use_stdlib in (False, True):
            ok, err = mobile_auth.verify_id_token(tampered, mobile_auth.GOOGLE["jwks"], mobile_auth.GOOGLE["issuers"], [claims["aud"]], nonce=nonce, key_for=kf, now=self.now, force_stdlib_rsa=use_stdlib)
            self.assertFalse(ok)
            self.assertEqual(err, "signature")

        # Expired
        expired_tok = self._sign_jwt({**claims, "exp": int(self.now) - 120})
        ok, err = mobile_auth.verify_id_token(expired_tok, mobile_auth.GOOGLE["jwks"], mobile_auth.GOOGLE["issuers"], [claims["aud"]], nonce=nonce, key_for=kf, now=self.now)
        self.assertFalse(ok)
        self.assertEqual(err, "expired")

        # Bad issuer
        bad_iss = self._sign_jwt({**claims, "iss": "https://evil.example"})
        ok, err = mobile_auth.verify_id_token(bad_iss, mobile_auth.GOOGLE["jwks"], mobile_auth.GOOGLE["issuers"], [claims["aud"]], nonce=nonce, key_for=kf, now=self.now)
        self.assertFalse(ok)
        self.assertEqual(err, "issuer")

        # Bad nonce
        ok, err = mobile_auth.verify_id_token(tok, mobile_auth.GOOGLE["jwks"], mobile_auth.GOOGLE["issuers"], [claims["aud"]], nonce="wrong_nonce_1234", key_for=kf, now=self.now)
        self.assertFalse(ok)
        self.assertEqual(err, "nonce")

    def test_google_login_upsert(self):
        nonce = "google_nonce_12345"
        claims = {
            "iss": "https://accounts.google.com",
            "aud": mobile_auth.DEFAULT_GOOGLE_WEB_CLIENT_ID,
            "sub": "g-123",
            "exp": int(time.time()) + 300,
            "iat": int(time.time()) - 5,
            "nonce": nonce,
            "given_name": "Айбек",
            "family_name": "Серіков",
            "email": "Aibek@Example.kz",
            "email_verified": True,
            "picture": "https://lh3.googleusercontent.com/pic",
        }
        tok = self._sign_jwt(claims)
        kf = lambda url, kid: self.jwk if kid == self.kid else None

        st, body1 = mobile_auth.handle_google(self.db, {"idToken": tok, "nonce": nonce, "client": {"platform": "android"}}, "1.2.3.4", key_for=kf)
        self.assertEqual(st, 200)
        self.assertTrue(body1["isNew"])
        self.assertEqual(body1["user"]["name"], "Айбек Серіков")
        self.assertEqual(body1["user"]["email"], "aibek@example.kz")
        self.assertEqual(body1["user"]["provider"], "google")

        st2, body2 = mobile_auth.handle_google(self.db, {"idToken": tok, "nonce": nonce, "client": {"platform": "android"}}, "1.2.3.4", key_for=kf)
        self.assertEqual(st2, 200)
        self.assertFalse(body2["isNew"])
        self.assertEqual(body2["user"]["id"], body1["user"]["id"])

    def test_telegram_oidc_numeric_id_required(self):
        os.environ["TELEGRAM_LOGIN_CLIENT_ID"] = "123456789"
        os.environ["TELEGRAM_LOGIN_REDIRECT"] = "https://app123-login.tg.dev/tglogin"
        kf = lambda url, kid: self.jwk if kid == self.kid else None
        nonce = "tg_nonce_123456"

        base = {
            "iss": "https://oauth.telegram.org",
            "aud": "123456789",
            "sub": "opaque-sub",
            "exp": int(time.time()) + 300,
            "iat": int(time.time()) - 5,
            "nonce": nonce,
            "given_name": "Нұрлан",
            "preferred_username": "nurlan",
        }
        bad_tok = self._sign_jwt(base)
        st_bad, body_bad = mobile_auth.handle_telegram_oidc(self.db, {"idToken": bad_tok, "nonce": nonce}, key_for=kf)
        self.assertEqual(st_bad, 401)
        self.assertEqual(body_bad["reason"], "no_id")

        good_tok = self._sign_jwt({**base, "id": 777001})
        st_ok, body_ok = mobile_auth.handle_telegram_oidc(self.db, {"idToken": good_tok, "nonce": nonce}, key_for=kf)
        self.assertEqual(st_ok, 200)
        self.assertEqual(body_ok["user"]["name"], "Нұрлан")
        self.assertEqual(body_ok["user"]["username"], "nurlan")
        self.assertEqual(body_ok["user"]["provider"], "telegram")

    def test_telegram_link_confirm_and_reject(self):
        st, start = mobile_auth.handle_telegram_link_start(self.db, "1.1.1.1", now=self.now)
        self.assertEqual(st, 200)
        tok = start["token"]
        self.assertIn("t.me/halaldamu_bot?start=login_", start["url"])

        # Pending
        st_p, _ = mobile_auth.handle_telegram_link_poll(self.db, {"token": tok}, now=self.now + 5)
        self.assertEqual(st_p, 202)

        # Lookup + confirm
        doc_id = mobile_auth.lookup_tg_login(self.db, tok, now=self.now + 10)
        self.assertEqual(len(doc_id), 48)
        self.assertLessEqual(len(f"tl:{doc_id}".encode("utf-8")), 64)
        self.assertTrue(mobile_auth.confirm_tg_login(self.db, doc_id, {"id": 555, "first_name": "Асан", "username": "asan"}, now=self.now + 12))

        # Poll succeeds once
        st_ok, signed = mobile_auth.handle_telegram_link_poll(self.db, {"token": tok}, now=self.now + 15)
        self.assertEqual(st_ok, 200)
        self.assertTrue(signed["ok"])
        self.assertEqual(signed["user"]["name"], "Асан")

        # Second poll is expired (one-time)
        st_rep, _ = mobile_auth.handle_telegram_link_poll(self.db, {"token": tok}, now=self.now + 16)
        self.assertEqual(st_rep, 410)

        # Reject flow
        _, start2 = mobile_auth.handle_telegram_link_start(self.db, "1.1.1.1", now=self.now)
        doc2 = mobile_auth.lookup_tg_login(self.db, start2["token"], now=self.now + 1)
        self.assertTrue(mobile_auth.reject_tg_login(self.db, doc2, now=self.now + 2))
        st_rej, _ = mobile_auth.handle_telegram_link_poll(self.db, {"token": start2["token"]}, now=self.now + 3)
        self.assertEqual(st_rej, 410)

    def test_refresh_rotation_reuse_me_and_logout(self):
        st, start = mobile_auth.handle_telegram_link_start(self.db, now=self.now)
        doc_id = mobile_auth.lookup_tg_login(self.db, start["token"], now=self.now)
        mobile_auth.confirm_tg_login(self.db, doc_id, {"id": 999, "first_name": "Дана"}, now=self.now)
        _, signed = mobile_auth.handle_telegram_link_poll(self.db, {"token": start["token"]}, now=self.now)
        acc1 = signed["session"]["accessToken"]
        ref1 = signed["session"]["refreshToken"]

        # GET / PATCH me (use real time for access token because _create_session uses time.time())
        st_me, me_body = mobile_auth.handle_me_get(self.db, f"Bearer {acc1}")
        self.assertEqual(st_me, 200)
        self.assertEqual(me_body["user"]["name"], "Дана")

        st_patch, patch_body = mobile_auth.handle_me_patch(self.db, f"Bearer {acc1}", {"name": "Дана С."})
        self.assertEqual(st_patch, 200)
        self.assertEqual(patch_body["user"]["name"], "Дана С.")

        # Refresh rotation
        t_ref = time.time()
        st_r, r_body = mobile_auth.handle_refresh(self.db, {"refreshToken": ref1}, now=t_ref)
        self.assertEqual(st_r, 200)
        ref2 = r_body["session"]["refreshToken"]
        acc2 = r_body["session"]["accessToken"]
        self.assertNotEqual(ref1, ref2)

        # Within race window -> 409
        st_race, race_body = mobile_auth.handle_refresh(self.db, {"refreshToken": ref1}, now=t_ref + 5)
        self.assertEqual(st_race, 409)
        self.assertEqual(race_body["error"], "refresh_race")

        # After race window -> 401 refresh_reused and session revoked
        st_reuse, reuse_body = mobile_auth.handle_refresh(self.db, {"refreshToken": ref1}, now=t_ref + 60)
        self.assertEqual(st_reuse, 401)
        self.assertEqual(reuse_body["error"], "refresh_reused")

        st_after, _ = mobile_auth.handle_me_get(self.db, f"Bearer {acc2}")
        self.assertEqual(st_after, 401)

        # Separate logout test
        _, start2 = mobile_auth.handle_telegram_link_start(self.db)
        doc2 = mobile_auth.lookup_tg_login(self.db, start2["token"])
        mobile_auth.confirm_tg_login(self.db, doc2, {"id": 999, "first_name": "Дана"})
        _, signed2 = mobile_auth.handle_telegram_link_poll(self.db, {"token": start2["token"]})
        st_lo, _ = mobile_auth.handle_logout(self.db, {"refreshToken": signed2["session"]["refreshToken"]})
        self.assertEqual(st_lo, 200)
        st_lo_me, _ = mobile_auth.handle_me_get(self.db, f"Bearer {signed2['session']['accessToken']}")
        self.assertEqual(st_lo_me, 401)

    def test_authenticate_uid_caches_and_invalidates_on_logout(self):
        from unittest import mock
        _, start = mobile_auth.handle_telegram_link_start(self.db)
        doc = mobile_auth.lookup_tg_login(self.db, start["token"])
        mobile_auth.confirm_tg_login(self.db, doc, {"id": 55501, "first_name": "Айдос"})
        st, signed = mobile_auth.handle_telegram_link_poll(self.db, {"token": start["token"]})
        self.assertEqual(st, 200)
        hdr = f"Bearer {signed['session']['accessToken']}"
        uid = signed["user"]["id"]

        # 1-шақыру: сессиядан оқып user_id қайтарады (COL_USERS оқылмайды)
        self.assertEqual(mobile_auth.authenticate_uid(self.db, hdr), uid)
        # 2-шақыру: RAM кэштен 0 Firestore оқуымен қайтарады
        with mock.patch.object(self.db, "collection", side_effect=AssertionError("кэштен қайтуы керек")):
            self.assertEqual(mobile_auth.authenticate_uid(self.db, hdr), uid)
        # Logout кезінде кэш бірден тазаланады
        mobile_auth.handle_logout(self.db, {"refreshToken": signed["session"]["refreshToken"]})
        self.assertEqual(mobile_auth.authenticate_uid(self.db, hdr), "")


if __name__ == "__main__":
    unittest.main()
