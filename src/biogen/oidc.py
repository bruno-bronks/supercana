"""OIDC (código + PKCE) contra provedor local: validação do token de identidade (ADR-0022).

Sprint 11, etapa 4 (INV-62, INV-63, T42, T43). Só RS256 e ES256, chave escolhida pelo `kid` do
JWKS do provedor configurado; cabeçalhos que apontam para chaves externas (`jku`, `jwk`, `x5u`) e
`crit` são recusados. O canal de retorno (troca do código, JWKS) só fala com loopback em http ou
com https; nunca segue redirecionamento.
"""

import base64
import binascii
import hashlib
import hmac
import ipaddress
import json
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

ALGS = {"RS256": "RSA", "ES256": "EC"}
LEEWAY = 60  # segundos de tolerância de relógio
MAX_TOKEN = 16384
MAX_SUB = 255
MIN_RSA_BITS = 2048
FORBIDDEN_HEADERS = ("crit", "jku", "jwk", "x5u", "x5c")
ENV = {
    "issuer": "BIOGEN_OIDC_ISSUER",
    "client_id": "BIOGEN_OIDC_CLIENT_ID",
    "authorize_url": "BIOGEN_OIDC_AUTHORIZE_URL",
    "token_url": "BIOGEN_OIDC_TOKEN_URL",  # nosec B105 - nome de variável, não segredo
    "jwks_url": "BIOGEN_OIDC_JWKS_URL",
    "redirect_uri": "BIOGEN_OIDC_REDIRECT_URI",
    "webauthn_acr": "BIOGEN_OIDC_WEBAUTHN_ACR",
}
Post = Callable[[str, dict[str, str]], tuple[int, bytes]]
PublicKey = rsa.RSAPublicKey | ec.EllipticCurvePublicKey


class TokenError(ValueError):
    """Token, troca ou resposta do provedor recusados; a mensagem não contém o token."""


@dataclass(frozen=True, slots=True)
class Claims:
    sub: str
    acr: str | None
    auth_time: int | None


@dataclass(frozen=True, slots=True)
class Provider:
    issuer: str
    client_id: str
    authorize_url: str  # visto pelo navegador
    token_url: str  # canal de retorno
    jwks_url: str  # canal de retorno
    redirect_uri: str
    webauthn_acr: str  # `acr` que o provedor emite após passkey com verificação do usuário

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Provider | None":
        """Nenhuma variável = login desligado; configuração parcial é erro."""
        values = {field: env.get(name, "").strip() for field, name in ENV.items()}
        if not any(values.values()):
            return None
        missing = [ENV[f] for f, v in values.items() if not v]
        if missing:
            raise ValueError("configuração OIDC incompleta: falta " + ", ".join(missing))
        for field in ("issuer", "authorize_url", "redirect_uri"):
            if urlsplit(values[field]).scheme != "https":
                raise ValueError(f"{ENV[field]} deve usar https")
        check_back_channel(values["token_url"])
        check_back_channel(values["jwks_url"])
        return cls(**values)


def check_back_channel(url: str) -> str:
    """Canal de retorno: https, ou http só para endereço literal de loopback (Keycloak local)."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.username is not None or parts.password is not None or not host:
        raise ValueError(f"URL do canal de retorno não permitida: {url!r}")
    if parts.scheme == "https":
        return url
    if parts.scheme == "http":
        try:
            if ipaddress.ip_address(host).is_loopback:
                return url
        except ValueError:
            pass
    raise ValueError(f"URL do canal de retorno não permitida: {url!r}")


def _b64decode(part: str) -> bytes:
    if not part or "=" in part:
        raise TokenError("base64url inválido")
    try:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    except (binascii.Error, ValueError) as exc:
        raise TokenError("base64url inválido") from exc


def _b64int(value: object) -> int:
    if not isinstance(value, str):
        raise ValueError("inteiro da chave ausente")
    try:
        return int.from_bytes(_b64decode(value), "big")
    except TokenError as exc:
        raise ValueError("inteiro da chave inválido") from exc


def load_jwks(doc: Mapping[str, Any]) -> dict[str, tuple[str, PublicKey]]:
    """`kid` → (alg, chave). Ignora chaves de cifra, de outra curva ou simétricas."""
    keys = doc.get("keys") if isinstance(doc, Mapping) else None
    if not isinstance(keys, list):
        raise ValueError("JWKS sem lista 'keys'")
    out: dict[str, tuple[str, PublicKey]] = {}
    for jwk in keys:
        if not isinstance(jwk, Mapping) or jwk.get("use", "sig") != "sig":
            continue
        kid = jwk.get("kid")
        if not isinstance(kid, str) or not kid:
            continue
        key: PublicKey
        if jwk.get("kty") == "RSA" and jwk.get("alg", "RS256") == "RS256":
            key = rsa.RSAPublicNumbers(_b64int(jwk.get("e")), _b64int(jwk.get("n"))).public_key()
            if key.key_size < MIN_RSA_BITS:
                raise ValueError(f"chave RSA {kid!r} abaixo de {MIN_RSA_BITS} bits")
            alg = "RS256"
        elif (
            jwk.get("kty") == "EC"
            and jwk.get("crv") == "P-256"
            and jwk.get("alg", "ES256") == "ES256"
        ):
            numbers = ec.EllipticCurvePublicNumbers(
                _b64int(jwk.get("x")), _b64int(jwk.get("y")), ec.SECP256R1()
            )
            key = numbers.public_key()
            alg = "ES256"
        else:
            continue
        if kid in out:
            raise ValueError(f"kid repetido no JWKS: {kid!r}")
        out[kid] = (alg, key)
    if not out:
        raise ValueError("nenhuma chave RS256 ou ES256 utilizável no JWKS")
    return out


def _json_object(raw: bytes, what: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise TokenError(f"{what} não é JSON") from exc
    if not isinstance(value, dict):
        raise TokenError(f"{what} não é objeto JSON")
    return value


def _check_signature(alg: str, key: PublicKey, signing: bytes, sig: bytes) -> None:
    try:
        if alg == "RS256" and isinstance(key, rsa.RSAPublicKey):
            key.verify(sig, signing, padding.PKCS1v15(), hashes.SHA256())
        elif alg == "ES256" and isinstance(key, ec.EllipticCurvePublicKey) and len(sig) == 64:
            der = encode_dss_signature(
                int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
            )
            key.verify(der, signing, ec.ECDSA(hashes.SHA256()))
        else:
            raise TokenError("assinatura inválida")
    except InvalidSignature as exc:
        raise TokenError("assinatura inválida") from exc


def _int_claim(body: Mapping[str, Any], name: str, *, required: bool) -> int | None:
    value = body.get(name)
    if value is None and not required:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise TokenError(f"{name} ausente ou não inteiro")
    return value


def _check_audience(body: Mapping[str, Any], audience: str) -> None:
    aud = body.get("aud")
    if isinstance(aud, str):
        if aud != audience:
            raise TokenError("aud não confere")
        return
    if not isinstance(aud, list) or audience not in aud:
        raise TokenError("aud não confere")
    if len(aud) > 1 and body.get("azp") != audience:
        raise TokenError("azp ausente ou diferente do cliente")


def _check_header(
    header: Mapping[str, Any], keys: Mapping[str, tuple[str, PublicKey]]
) -> tuple[str, PublicKey]:
    alg = header.get("alg")
    if alg not in ALGS:
        raise TokenError("alg não permitido")
    for name in FORBIDDEN_HEADERS:
        if name in header:
            raise TokenError(f"cabeçalho {name} não permitido")
    if header.get("typ", "JWT") != "JWT":
        raise TokenError("typ não é JWT")
    kid = header.get("kid")
    if not isinstance(kid, str) or kid not in keys:
        raise TokenError("kid ausente ou desconhecido")
    key_alg, key = keys[kid]
    if key_alg != alg:
        raise TokenError("alg não confere com a chave")
    return key_alg, key


def _check_times(body: Mapping[str, Any], now: int, leeway: int) -> None:
    exp = _int_claim(body, "exp", required=True)
    iat = _int_claim(body, "iat", required=True)
    nbf = _int_claim(body, "nbf", required=False)
    if exp is None or exp + leeway < now:
        raise TokenError("token expirado")
    if iat is None or iat - leeway > now:
        raise TokenError("iat no futuro")
    if nbf is not None and nbf - leeway > now:
        raise TokenError("nbf no futuro")


def _check_claims(body: Mapping[str, Any], *, issuer: str, audience: str, nonce: str) -> Claims:
    if body.get("iss") != issuer:
        raise TokenError("iss não confere")
    _check_audience(body, audience)
    got_nonce = body.get("nonce")
    if not isinstance(got_nonce, str) or not hmac.compare_digest(
        got_nonce.encode(), nonce.encode()
    ):
        raise TokenError("nonce não confere")
    sub = body.get("sub")
    if not isinstance(sub, str) or not sub or len(sub) > MAX_SUB:
        raise TokenError("sub ausente ou inválido")
    acr = body.get("acr")
    if acr is not None and not isinstance(acr, str):
        raise TokenError("acr não é texto")
    return Claims(sub=sub, acr=acr, auth_time=_int_claim(body, "auth_time", required=False))


def verify(  # noqa: PLR0913  # todos nomeados e obrigatórios
    token: str,
    keys: Mapping[str, tuple[str, PublicKey]],
    *,
    issuer: str,
    audience: str,
    nonce: str,
    now: int,
    leeway: int = LEEWAY,
) -> Claims:
    """Assinatura primeiro; só depois o conteúdo é lido (iss, aud, tempos, nonce, sub)."""
    if not isinstance(token, str) or len(token) > MAX_TOKEN:
        raise TokenError("token ausente ou grande demais")
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("token não tem três partes")
    alg, key = _check_header(_json_object(_b64decode(parts[0]), "cabeçalho"), keys)
    _check_signature(alg, key, f"{parts[0]}.{parts[1]}".encode("ascii"), _b64decode(parts[2]))
    body = _json_object(_b64decode(parts[1]), "conteúdo")
    claims = _check_claims(body, issuer=issuer, audience=audience, nonce=nonce)
    _check_times(body, now, leeway)
    return claims


def new_verifier() -> str:
    return secrets.token_urlsafe(48)  # 64 caracteres (RFC 7636: 43 a 128)


def challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def authorize_url(
    p: Provider, *, state: str, nonce: str, challenge: str, stepup: bool = False
) -> str:
    params = {
        "response_type": "code",
        "client_id": p.client_id,
        "redirect_uri": p.redirect_uri,
        "scope": "openid",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if stepup:  # força nova autenticação com passkey agora (ADR-0022, item 3)
        params |= {"acr_values": p.webauthn_acr, "max_age": "0", "prompt": "login"}
    return f"{p.authorize_url}?{urlencode(params)}"


def exchange(p: Provider, code: str, verifier: str, post: Post) -> str:
    """Troca o código pelo token de identidade (cliente público com PKCE, sem segredo)."""
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": p.redirect_uri,
        "client_id": p.client_id,
        "code_verifier": verifier,
    }
    status, raw = post(p.token_url, form)
    if status != 200:
        raise TokenError(f"troca do código recusada pelo provedor (HTTP {status})")
    try:
        body = _json_object(raw, "resposta da troca")
    except TokenError as exc:
        raise TokenError("troca do código: resposta inválida") from exc
    token = body.get("id_token")
    if not isinstance(token, str) or not token:
        raise TokenError("troca do código: resposta sem id_token")
    return token
