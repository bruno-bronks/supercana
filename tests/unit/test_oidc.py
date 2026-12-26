"""Validação do token de identidade OIDC e PKCE (Sprint 11, etapa 4; INV-62, T42; ADR-0022)."""

import base64
import hashlib
import json
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from biogen import oidc
from tests.oidc_fixture import (
    ACR,
    CLIENT,
    ISSUER,
    NONCE,
    b64,
    claims,
    ec_jwk,
    jwks,
    other_rsa_key,
    rsa_jwk,
    sign,
)

KEYS = oidc.load_jwks(jwks())


def verify(token: str, **kw: Any) -> oidc.Claims:
    args: dict[str, Any] = {
        "issuer": ISSUER,
        "audience": CLIENT,
        "nonce": NONCE,
        "now": int(time.time()),
    }
    args.update(kw)
    return oidc.verify(token, KEYS, **args)


@pytest.mark.parametrize("alg", ["RS256", "ES256"])
def test_valid_token(alg: str) -> None:
    c = verify(sign(claims(acr=ACR), alg=alg))
    assert (c.sub, c.acr) == ("user-123", ACR)
    assert isinstance(c.auth_time, int)


def test_audience_list_requires_azp() -> None:
    assert verify(sign(claims(aud=[CLIENT, "x"], azp=CLIENT))).sub == "user-123"
    with pytest.raises(oidc.TokenError, match="azp"):
        verify(sign(claims(aud=[CLIENT, "x"])))
    assert verify(sign(claims(aud=[CLIENT]))).sub == "user-123"


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"iss": "https://evil.test/realms/biogen"}, "iss"),
        ({"aud": "outro-cliente"}, "aud"),
        ({"aud": ["outro", "mais"], "azp": "outro"}, "aud"),
        # horários relativos calculados na execução, não na coleta (a suíte inteira leva minutos)
        (lambda now: {"exp": now - 120}, "expirado"),
        (lambda now: {"iat": now + 600}, "iat"),
        (lambda now: {"nbf": now + 600}, "nbf"),
        ({"nonce": "outro"}, "nonce"),
        ({"nonce": None}, "nonce"),
        ({"sub": ""}, "sub"),
        ({"sub": None}, "sub"),
        ({"sub": "x" * 256}, "sub"),
        ({"exp": "amanhã"}, "exp"),
        ({"auth_time": "agora"}, "auth_time"),
        ({"acr": 3}, "acr"),
    ],
)
def test_claims_are_checked(
    over: dict[str, Any] | Callable[[int], dict[str, Any]], reason: str
) -> None:
    fields = over(int(time.time())) if callable(over) else over
    with pytest.raises(oidc.TokenError, match=reason):
        verify(sign(claims(**fields)))


def test_leeway_of_60_seconds() -> None:
    now = int(time.time())
    assert verify(sign(claims(exp=now - 30)), now=now).sub
    with pytest.raises(oidc.TokenError, match="expirado"):
        verify(sign(claims(exp=now - 61)), now=now)


@pytest.mark.parametrize("alg", ["none", "HS256", "RS512", "PS256", "ES384"])
def test_only_rs256_and_es256(alg: str) -> None:
    with pytest.raises(oidc.TokenError, match="alg"):
        verify(sign(claims(), alg=alg, kid="rsa1"))


def test_alg_must_match_the_key() -> None:
    # chave RSA anunciada como ES256 ou vice-versa: confusão de algoritmo
    with pytest.raises(oidc.TokenError, match="alg"):
        verify(sign(claims(), alg="ES256", kid="rsa1"))
    with pytest.raises(oidc.TokenError, match="alg"):
        verify(sign(claims(), alg="RS256", kid="ec1"))


def test_signature_from_another_key_is_refused() -> None:
    with pytest.raises(oidc.TokenError, match="assinatura"):
        verify(sign(claims(), key=other_rsa_key()))


def test_tampered_payload_is_refused() -> None:
    head, _, sig = sign(claims()).split(".")
    forged = b64(json.dumps(claims(sub="admin")).encode())
    with pytest.raises(oidc.TokenError, match="assinatura"):
        verify(f"{head}.{forged}.{sig}")


def _drop_kid(token: str) -> str:
    head, body, sig = token.split(".")
    h = json.loads(base64.urlsafe_b64decode(head + "=" * (-len(head) % 4)))
    h.pop("kid")
    return f"{b64(json.dumps(h).encode())}.{body}.{sig}"


def test_kid_is_required_and_known() -> None:
    with pytest.raises(oidc.TokenError, match="kid"):
        verify(sign(claims(), kid="desconhecida"))
    with pytest.raises(oidc.TokenError, match="kid"):
        verify(_drop_kid(sign(claims())))


@pytest.mark.parametrize(
    ("header", "reason"),
    [({"crit": ["exp"]}, "crit"), ({"jku": "https://evil.test/jwks"}, "jku"),
     ({"jwk": {"kty": "RSA"}}, "jwk"), ({"x5u": "https://evil.test/x5u"}, "x5u"),
     ({"typ": "at+jwt"}, "typ")],
)  # fmt: skip
def test_header_rules(header: dict[str, Any], reason: str) -> None:
    with pytest.raises(oidc.TokenError, match=reason):
        verify(sign(claims(), header=header))


@pytest.mark.parametrize(
    "token",
    ["", "a.b", "a.b.c.d", "!!!.e30.sig", "e30.e30.", "x" * (oidc.MAX_TOKEN + 1),
     b64(b"[1]") + ".e30.c2ln", b64(b'{"alg":"RS256","kid":"rsa1"}') + "." + b64(b"[]") + ".c2ln"],
)  # fmt: skip
def test_malformed_tokens(token: str) -> None:
    with pytest.raises(oidc.TokenError):
        verify(token)


def test_padding_in_base64url_is_refused() -> None:
    head, body, sig = sign(claims()).split(".")
    with pytest.raises(oidc.TokenError):
        verify(f"{head}=.{body}.{sig}")


def test_load_jwks_rules() -> None:
    assert set(KEYS) == {"rsa1", "ec1"}
    small = rsa_jwk(kid="small")
    small["n"] = b64((2**1023 + 1).to_bytes(128, "big"))
    with pytest.raises(ValueError, match="2048"):
        oidc.load_jwks({"keys": [small]})
    with pytest.raises(ValueError, match="kid repetido"):
        oidc.load_jwks({"keys": [rsa_jwk(), rsa_jwk()]})
    enc = rsa_jwk(kid="enc") | {"use": "enc"}
    other_curve = ec_jwk(kid="p384") | {"crv": "P-384"}
    oct_key = {"kty": "oct", "kid": "h", "k": "c2VjcmV0"}
    assert oidc.load_jwks({"keys": [enc, other_curve, oct_key, rsa_jwk()]}).keys() == {"rsa1"}
    with pytest.raises(ValueError, match="nenhuma chave"):
        oidc.load_jwks({"keys": [oct_key]})
    with pytest.raises(ValueError, match="keys"):
        oidc.load_jwks({"chaves": []})


def test_pkce_s256() -> None:
    v = oidc.new_verifier()
    assert 43 <= len(v) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    assert oidc.challenge(v) == expected
    assert oidc.new_verifier() != v


def provider() -> oidc.Provider:
    return oidc.Provider(
        issuer=ISSUER,
        client_id=CLIENT,
        authorize_url=f"{ISSUER}/protocol/openid-connect/auth",
        token_url="http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/token",
        jwks_url="http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/certs",
        redirect_uri="https://biogen.lan/auth/callback",
        webauthn_acr=ACR,
    )


def test_authorize_url_for_login_and_stepup() -> None:
    p = provider()
    login = urlsplit(oidc.authorize_url(p, state="s", nonce="n", challenge="c"))
    q = {k: v[0] for k, v in parse_qs(login.query).items()}
    assert f"{login.scheme}://{login.netloc}{login.path}" == p.authorize_url
    assert q == {
        "response_type": "code", "client_id": CLIENT, "redirect_uri": p.redirect_uri,
        "scope": "openid", "state": "s", "nonce": "n", "code_challenge": "c",
        "code_challenge_method": "S256",
    }  # fmt: skip
    step = {
        k: v[0]
        for k, v in parse_qs(
            urlsplit(oidc.authorize_url(p, state="s", nonce="n", challenge="c", stepup=True)).query
        ).items()
    }
    assert (step["acr_values"], step["max_age"], step["prompt"]) == (ACR, "0", "login")


@pytest.mark.parametrize(
    "url",
    ["http://idp.lan/token", "ftp://127.0.0.1/x", "http://127.0.0.1.evil.test/x", "http://user@127.0.0.1/x",
     "https://", "file:///etc/passwd"],
)  # fmt: skip
def test_back_channel_urls_are_loopback_http_or_https(url: str) -> None:
    with pytest.raises(ValueError, match="URL"):
        oidc.check_back_channel(url)


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8080/x", "http://[::1]:8080/x", "https://idp.lan/x"]
)
def test_back_channel_urls_accepted(url: str) -> None:
    assert oidc.check_back_channel(url) == url


def test_provider_from_env() -> None:
    assert oidc.Provider.from_env({}) is None
    env = {
        "BIOGEN_OIDC_ISSUER": ISSUER, "BIOGEN_OIDC_CLIENT_ID": CLIENT,
        "BIOGEN_OIDC_AUTHORIZE_URL": f"{ISSUER}/protocol/openid-connect/auth",
        "BIOGEN_OIDC_TOKEN_URL": "http://127.0.0.1:8080/t", "BIOGEN_OIDC_JWKS_URL": "http://127.0.0.1:8080/k",
        "BIOGEN_OIDC_REDIRECT_URI": "https://biogen.lan/auth/callback",
        "BIOGEN_OIDC_WEBAUTHN_ACR": ACR,
    }  # fmt: skip
    assert oidc.Provider.from_env(env) == oidc.Provider(
        ISSUER, CLIENT, env["BIOGEN_OIDC_AUTHORIZE_URL"], env["BIOGEN_OIDC_TOKEN_URL"],
        env["BIOGEN_OIDC_JWKS_URL"], env["BIOGEN_OIDC_REDIRECT_URI"], ACR,
    )  # fmt: skip
    with pytest.raises(ValueError, match="BIOGEN_OIDC_TOKEN_URL"):
        oidc.Provider.from_env({k: v for k, v in env.items() if k != "BIOGEN_OIDC_TOKEN_URL"})
    with pytest.raises(ValueError, match="https"):
        oidc.Provider.from_env(
            env | {"BIOGEN_OIDC_REDIRECT_URI": "http://biogen.lan/auth/callback"}
        )


def test_exchange_posts_code_and_verifier_and_returns_id_token() -> None:
    sent: dict[str, Any] = {}

    def post(url: str, form: dict[str, str]) -> tuple[int, bytes]:
        sent.update(url=url, form=form)
        return 200, json.dumps(
            {"id_token": "abc", "access_token": "x", "token_type": "Bearer"}
        ).encode()

    assert oidc.exchange(provider(), "code-1", "verifier-1", post) == "abc"
    assert sent["url"] == provider().token_url
    assert sent["form"] == {
        "grant_type": "authorization_code", "code": "code-1",
        "redirect_uri": provider().redirect_uri,
        "client_id": CLIENT, "code_verifier": "verifier-1",
    }  # fmt: skip


@pytest.mark.parametrize(
    "reply",
    [(400, b'{"error":"invalid_grant"}'), (200, b"nao-json"), (200, b'{"access_token":"x"}'),
     (200, b'{"id_token": 5}'), (200, b"[]")],
)  # fmt: skip
def test_exchange_failures(reply: tuple[int, bytes]) -> None:
    with pytest.raises(oidc.TokenError, match="troca"):
        oidc.exchange(provider(), "c", "v", lambda url, form: reply)
