"""Chaves e tokens OIDC SINTÉTICOS, gerados na memória a cada sessão de teste (nada em disco)."""

import base64
import json
import time
from functools import cache
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

ISSUER = "https://idp.test/realms/biogen"
CLIENT = "biogen-web"
NONCE = "n-0123456789abcdef"
ACR = "passkey"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _int(n: int, size: int | None = None) -> str:
    return b64(n.to_bytes(size or (n.bit_length() + 7) // 8, "big"))


@cache
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@cache
def ec_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@cache
def other_rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def rsa_jwk(key: rsa.RSAPrivateKey | None = None, kid: str = "rsa1") -> dict[str, Any]:
    pub = (key or rsa_key()).public_key().public_numbers()
    return {
        "kty": "RSA",
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
        "n": _int(pub.n),
        "e": _int(pub.e),
    }


def ec_jwk(kid: str = "ec1") -> dict[str, Any]:
    pub = ec_key().public_key().public_numbers()
    return {
        "kty": "EC", "kid": kid, "use": "sig", "alg": "ES256", "crv": "P-256",
        "x": _int(pub.x, 32), "y": _int(pub.y, 32),
    }  # fmt: skip


def jwks() -> dict[str, Any]:
    return {"keys": [rsa_jwk(), ec_jwk()]}


def claims(**over: Any) -> dict[str, Any]:
    now = int(time.time())
    base: dict[str, Any] = {
        "iss": ISSUER, "aud": CLIENT, "sub": "user-123", "iat": now, "exp": now + 300,
        "nonce": NONCE, "auth_time": now, "acr": "1",
    }  # fmt: skip
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def sign(
    body: dict[str, Any],
    *,
    alg: str = "RS256",
    kid: str | None = None,
    header: dict[str, Any] | None = None,
    key: Any = None,
) -> str:
    head: dict[str, Any] = {
        "alg": alg,
        "typ": "JWT",
        "kid": kid or ("ec1" if alg == "ES256" else "rsa1"),
    }
    head.update(header or {})
    signing = (b64(json.dumps(head).encode()) + "." + b64(json.dumps(body).encode())).encode()
    if alg == "RS256":
        sig = (key or rsa_key()).sign(signing, padding.PKCS1v15(), hashes.SHA256())
    elif alg == "ES256":
        r, s = decode_dss_signature((key or ec_key()).sign(signing, ec.ECDSA(hashes.SHA256())))
        sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    else:
        sig = b""
    return signing.decode() + "." + b64(sig)
