"""Ataques ao login web e à sessão (Sprint 11, etapa 4; T42, T43; INV-62, INV-63)."""

import base64
import hashlib
import hmac
import json

from biogen import web_session as ws
from tests.contract.test_web_auth import ORIGIN, Env, cookie_of
from tests.oidc_fixture import b64, claims, rsa_key


def _write(env: Env, cookie: str, csrf: str) -> int:
    headers = {"cookie": cookie, "origin": ORIGIN, "x-csrf-token": csrf}
    return env.req("POST", "/auth/logout", headers).status


def test_csrf_of_another_session_is_refused() -> None:
    env = Env()
    a, b = env.login(), env.login()
    assert _write(env, a, env.session(b)["csrf"]) == 403
    assert env.req("GET", "/v1/session", {"cookie": a}).status == 200


def test_old_csrf_stops_working_after_stepup() -> None:
    env = Env()
    cookie = env.login()
    old = env.session(cookie)["csrf"]
    env.stepup(cookie)
    assert _write(env, cookie, old) == 403
    assert _write(env, cookie, env.session(cookie)["csrf"]) == 204


def _callback_with(env: Env, token: str) -> int:
    q = env.start()
    env.web.post = lambda url, form: (200, json.dumps({"id_token": token}).encode())
    return env.req("GET", f"/auth/callback?code=c&state={q['state']}").status


def test_unsigned_token_is_refused() -> None:
    env = Env()
    head = b64(json.dumps({"alg": "none", "typ": "JWT", "kid": "rsa1"}).encode())
    body = b64(json.dumps(claims(nonce="qualquer")).encode())
    assert _callback_with(env, f"{head}.{body}.") == 400
    assert not any(name == "auth.login" for name, _ in env.events)


def test_hmac_with_the_public_key_is_refused() -> None:
    """Confusão de algoritmo: HS256 assinado com a chave pública RSA como segredo."""
    env = Env()
    pub = rsa_key().public_key().public_numbers()
    secret = pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": "rsa1"}).encode())
    body = b64(json.dumps(claims(nonce="qualquer")).encode())
    sig = hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest()
    assert _callback_with(env, f"{head}.{body}.{b64(sig)}") == 400


def test_no_open_redirect_through_the_callback() -> None:
    env = Env()
    q = env.start()
    env.idp.claims = {"nonce": q["nonce"]}
    r = env.req("GET", f"/auth/callback?code=c&state={q['state']}&redirect=https://evil.test")
    assert r.status == 400
    q = env.start()
    r = env.finish(q)
    assert dict(r.headers)["Location"] == "/#/"


def test_forged_or_oversized_cookies_never_authenticate() -> None:
    env = Env()
    env.login()
    forged = base64.urlsafe_b64encode(b"x" * 32).rstrip(b"=").decode()
    for value in (forged, "A" * 43, "A" * 5000, "../../etc", ""):
        r = env.req("GET", "/v1/cultivars", {"cookie": f"{ws.COOKIE}={value}"})
        assert r.status == 401


def test_session_cookie_is_never_readable_by_scripts() -> None:
    env = Env()
    q = env.start()
    set_cookie = dict(env.finish(q).headers)["Set-Cookie"]
    assert "HttpOnly" in set_cookie
    assert "SameSite=Strict" in set_cookie
    assert set_cookie.startswith("__Host-")
    assert "Domain=" not in set_cookie
    assert cookie_of(env.finish(env.start())) != set_cookie.split(";", 1)[0]
