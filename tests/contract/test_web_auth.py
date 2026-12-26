"""Fluxo web: login OIDC, step-up com passkey, sessão, CSRF e leitura por sessão.

Sprint 11, etapa 4 (INV-62, INV-63, T42, T43; ADR-0022). Provedor falso: a troca do código devolve
um token assinado na hora com as chaves sintéticas de tests/oidc_fixture.py.
"""

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from biogen import oidc, web_auth
from biogen import web_session as ws
from biogen.api import Request, Response, handle
from tests.oidc_fixture import ACR, CLIENT, ISSUER, claims, jwks, sign
from tests.snapshot_fixture import OPENAPI, SNAP, TOKEN, header

ORIGIN = "https://biogen.lan"
PROVIDER = oidc.Provider(
    issuer=ISSUER,
    client_id=CLIENT,
    authorize_url=f"{ISSUER}/protocol/openid-connect/auth",
    token_url="http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/token",
    jwks_url="http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/certs",
    redirect_uri=f"{ORIGIN}/auth/callback",
    webauthn_acr=ACR,
)


class Idp:
    """Provedor falso: guarda o último pedido de autorização e responde à troca do código."""

    def __init__(self) -> None:
        self.claims: dict[str, Any] = {}
        self.forms: list[dict[str, str]] = []
        self.jwks_calls = 0
        self.keys: dict[str, Any] = jwks()
        self.kid: str | None = None

    def post(self, url: str, form: dict[str, str]) -> tuple[int, bytes]:
        assert url == PROVIDER.token_url
        self.forms.append(form)
        token = sign(claims(**self.claims), kid=self.kid)
        return 200, json.dumps({"id_token": token, "token_type": "Bearer"}).encode()

    def get_jwks(self) -> dict[str, Any]:
        self.jwks_calls += 1
        return self.keys


class Env:
    def __init__(self) -> None:
        self.idp = Idp()
        self.events: list[tuple[str, dict[str, object]]] = []
        self.web = web_auth.WebAuth(
            provider=PROVIDER,
            keys=web_auth.KeySource(self.idp.get_jwks),
            store=ws.SessionStore(),
            post=self.idp.post,
            events=lambda name, data: self.events.append((name, data)),
        )

    def req(self, method: str, target: str, headers: dict[str, str] | None = None) -> Response:
        return handle(SNAP, TOKEN, Request(method, target, headers or {}), OPENAPI, web=self.web)

    def start(self, path: str = "/auth/login", cookie: str | None = None) -> dict[str, str]:
        r = self.req("GET", path, {"cookie": cookie} if cookie else {})
        assert r.status == 302, r.body
        return {k: v[0] for k, v in parse_qs(urlsplit(header(r, "Location") or "").query).items()}

    def finish(self, q: dict[str, str], cookie: str | None = None, **over: Any) -> Response:
        self.idp.claims = {"nonce": q["nonce"], **over}
        h = {"cookie": cookie} if cookie else {}
        return self.req("GET", f"/auth/callback?code=c1&state={q['state']}", h)

    def login(self, **over: Any) -> str:
        r = self.finish(self.start(), **over)
        assert r.status == 302, r.body
        return cookie_of(r)

    def stepup(self, cookie: str, **over: Any) -> Response:
        q = self.start("/auth/stepup", cookie)
        return self.finish(q, cookie, **({"acr": ACR} | over))

    def session(self, cookie: str) -> dict[str, Any]:
        r = self.req("GET", "/v1/session", {"cookie": cookie})
        assert r.status == 200, r.body
        return dict(json.loads(r.body))


def cookie_of(r: Response) -> str:
    value = header(r, "Set-Cookie") or ""
    return value.split(";", 1)[0]


@pytest.fixture
def env() -> Env:
    return Env()


def test_login_redirects_with_pkce_state_and_nonce(env: Env) -> None:
    r = env.req("GET", "/auth/login")
    assert r.status == 302
    loc = header(r, "Location") or ""
    assert loc.startswith(PROVIDER.authorize_url + "?")
    q = {k: v[0] for k, v in parse_qs(urlsplit(loc).query).items()}
    assert q["code_challenge_method"] == "S256"
    assert len(q["state"]) >= 43
    assert len(q["nonce"]) >= 43
    assert "acr_values" not in q
    assert header(r, "Set-Cookie") is None
    assert header(r, "Cache-Control") == "no-store"


def test_full_login_creates_session_and_reads_with_cookie(env: Env) -> None:
    q = env.start()
    r = env.finish(q)
    assert (r.status, header(r, "Location")) == (302, "/#/")
    set_cookie = header(r, "Set-Cookie") or ""
    assert set_cookie.startswith(ws.COOKIE + "=")
    assert all(a in set_cookie for a in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/"))
    # o verificador PKCE enviado na troca corresponde ao desafio do pedido
    assert oidc.challenge(env.idp.forms[0]["code_verifier"]) == q["code_challenge"]
    cookie = cookie_of(r)
    assert env.req("GET", "/v1/cultivars", {"cookie": cookie}).status == 200
    s = env.session(cookie)
    assert s["sub"] == "user-123"
    assert len(s["csrf"]) >= 43
    assert (s["review_allowed"], s["review_until"]) == (False, None)
    assert ("auth.login", {"sub": "user-123"}) in env.events


def test_reads_without_token_or_session_are_refused(env: Env) -> None:
    assert env.req("GET", "/v1/cultivars").status == 401
    assert env.req("GET", "/v1/cultivars", {"cookie": f"{ws.COOKIE}={'A' * 43}"}).status == 401
    assert env.req("GET", "/v1/session").status == 401
    assert env.req("GET", "/v1/cultivars", {"authorization": f"Bearer {TOKEN}"}).status == 200


def test_state_is_single_use_and_must_exist(env: Env) -> None:
    q = env.start()
    assert env.finish(q).status == 302
    assert env.finish(q).status == 400
    assert env.finish({"state": "x" * 43, "nonce": "n"}).status == 400


@pytest.mark.parametrize(
    ("over", "reason"),
    [({"nonce": "outro"}, "nonce"), ({"aud": "outro"}, "aud"),
     ({"iss": "https://evil.test"}, "iss"),
     ({"exp": 1}, "expirado")],
)  # fmt: skip
def test_bad_token_creates_no_session(env: Env, over: dict[str, Any], reason: str) -> None:
    q = env.start()
    env.idp.claims = {"nonce": q["nonce"], **over}
    r = env.req("GET", f"/auth/callback?code=c1&state={q['state']}")
    assert r.status == 400
    assert header(r, "Set-Cookie") is None
    name, data = env.events[-1]
    assert name == "auth.failed"
    assert reason in str(data["reason"])
    assert all("eyJ" not in str(v) for _, d in env.events for v in d.values())  # nunca o token


def test_callback_query_rules(env: Env) -> None:
    q = env.start()
    s = q["state"]
    assert env.req("GET", f"/auth/callback?state={s}").status == 400
    q = env.start()
    assert env.req("GET", f"/auth/callback?code=c&state={q['state']}&x=1").status == 400
    q = env.start()
    assert (
        env.req("GET", f"/auth/callback?code=c&state={q['state']}&iss=https://evil.test").status
        == 400
    )
    q = env.start()
    env.idp.claims = {"nonce": q["nonce"]}
    ok = env.req("GET", f"/auth/callback?code=c&state={q['state']}&session_state=abc&iss={ISSUER}")
    assert ok.status == 302
    q = env.start()
    r = env.req("GET", f"/auth/callback?error=access_denied&state={q['state']}")
    assert r.status == 400
    assert env.events[-1] == ("auth.failed", {"reason": "provedor recusou: access_denied"})


def test_login_always_issues_a_new_session_id(env: Env) -> None:
    first = env.login()
    q = env.start()
    second = cookie_of(env.finish(q, cookie=first))
    assert second != first
    assert env.req("GET", "/v1/session", {"cookie": first}).status == 401


def test_stepup_requires_a_session_and_asks_for_passkey(env: Env) -> None:
    assert env.req("GET", "/auth/stepup").status == 401
    q = env.start("/auth/stepup", env.login())
    assert (q["acr_values"], q["max_age"], q["prompt"]) == (ACR, "0", "login")


def test_stepup_allows_review_for_five_minutes(env: Env) -> None:
    cookie = env.login()
    before = env.session(cookie)["csrf"]
    r = env.stepup(cookie)
    assert (r.status, header(r, "Location")) == (302, "/#/curadoria")
    assert header(r, "Set-Cookie") is None  # mesma sessão
    s = env.session(cookie)
    assert s["review_allowed"] is True
    assert isinstance(s["review_until"], int)
    assert s["csrf"] != before
    assert ("auth.stepup", {"sub": "user-123", "acr": ACR}) in env.events


def test_stepup_without_passkey_acr_does_not_allow_review(env: Env) -> None:
    cookie = env.login()
    assert env.stepup(cookie, acr="1").status == 302
    assert env.session(cookie)["review_allowed"] is False


def test_stepup_by_another_user_is_refused(env: Env) -> None:
    cookie = env.login()
    r = env.stepup(cookie, sub="outra-pessoa")
    assert r.status == 403
    assert env.session(cookie)["review_allowed"] is False


def test_stepup_finished_in_another_session_is_refused(env: Env) -> None:
    a, b = env.login(), env.login()
    q = env.start("/auth/stepup", a)
    r = env.finish(q, b, acr=ACR)
    assert r.status == 403
    assert env.session(a)["review_allowed"] is False
    assert env.session(b)["review_allowed"] is False


def test_logout_needs_csrf_and_same_origin(env: Env) -> None:
    cookie = env.login()
    csrf = env.session(cookie)["csrf"]
    base = {"cookie": cookie, "origin": ORIGIN, "x-csrf-token": csrf}
    assert (
        env.req(
            "POST", "/auth/logout", {k: v for k, v in base.items() if k != "x-csrf-token"}
        ).status
        == 403
    )
    assert env.req("POST", "/auth/logout", base | {"x-csrf-token": "errado"}).status == 403
    assert env.req("POST", "/auth/logout", base | {"origin": "https://evil.test"}).status == 403
    assert (
        env.req("POST", "/auth/logout", {k: v for k, v in base.items() if k != "origin"}).status
        == 403
    )
    assert env.req("POST", "/auth/logout", base | {"sec-fetch-site": "cross-site"}).status == 403
    r = env.req("POST", "/auth/logout", base)
    assert r.status == 204
    assert header(r, "Set-Cookie") == ws.clear_cookie()
    assert env.req("GET", "/v1/session", {"cookie": cookie}).status == 401
    assert ("auth.logout", {"sub": "user-123"}) in env.events


@pytest.mark.parametrize(
    ("method", "path"),
    [("POST", "/auth/login"), ("GET", "/auth/logout"), ("POST", "/auth/callback"),
     ("POST", "/v1/session"), ("PUT", "/auth/stepup")],
)  # fmt: skip
def test_methods(env: Env, method: str, path: str) -> None:
    assert env.req(method, path).status == 405


def test_unknown_auth_route_is_404(env: Env) -> None:
    assert env.req("GET", "/auth/nada").status == 404
    assert env.req("GET", "/auth/login?x=1").status == 400


def test_unknown_kid_refreshes_jwks_once(env: Env) -> None:
    env.login()
    calls = env.idp.jwks_calls
    env.idp.kid = "nova"
    q = env.start()
    assert env.finish(q).status == 400  # kid continua desconhecido após recarregar
    assert env.idp.jwks_calls == calls + 1
    q = env.start()
    assert env.finish(q).status == 400
    assert env.idp.jwks_calls == calls + 1  # não recarrega de novo antes do intervalo mínimo


def test_without_web_auth_routes_do_not_exist() -> None:
    r = handle(SNAP, TOKEN, Request("GET", "/auth/login", {}), OPENAPI)
    assert r.status == 401  # como qualquer rota desconhecida sem token
    r = handle(
        SNAP, TOKEN, Request("GET", "/auth/login", {"authorization": f"Bearer {TOKEN}"}), OPENAPI
    )
    assert r.status == 404
