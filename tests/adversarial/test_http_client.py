"""INV-09/INV-15 — cliente HTTP com IP fixado, redirects validados, limites e retry."""

import ssl

import pytest

from biogen.ingest.http import (
    HttpError,
    HttpLimits,
    HttpResponse,
    PreparedRequest,
    SafeHttpClient,
    Timing,
    tls_context,
)
from biogen.policy import PolicyViolation

pytestmark = pytest.mark.adversarial
ALLOWED = frozenset({"api.openalex.org"})
PUBLIC_IP = "104.20.0.10"


class FakeTransport:
    def __init__(self, responses: list[HttpResponse]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, str, str]] = []

    def request(self, req: PreparedRequest) -> HttpResponse:
        self.calls.append((req.ip, req.host, req.target))
        assert req.headers["Accept-Encoding"] == "identity"
        assert "@" not in req.headers["User-Agent"]  # sem e-mail/identidade pessoal
        return self.responses.pop(0)


class Resolver:
    def __init__(self, answers: dict[str, list[str]]) -> None:
        self.answers = answers
        self.calls: list[str] = []

    def __call__(self, host: str) -> list[str]:
        self.calls.append(host)
        return self.answers[host]


def ok(body: bytes = b"{}") -> HttpResponse:
    return HttpResponse(200, {"content-type": "application/json"}, body)


def client(t: FakeTransport, r: Resolver, **kw: int) -> tuple[SafeHttpClient, list[float]]:
    slept: list[float] = []
    c = SafeHttpClient(
        ALLOWED,
        transport=t,
        resolver=r,
        timing=Timing(sleep=slept.append),
        limits=HttpLimits(min_interval=0.0, **kw),
    )
    return c, slept


def test_connects_to_the_validated_ip_only() -> None:
    t = FakeTransport([ok(b'{"a": 1}')])
    r = Resolver({"api.openalex.org": [PUBLIC_IP]})
    c, _ = client(t, r)
    resp = c.get("https://api.openalex.org/works?search=cana")
    assert resp.body == b'{"a": 1}'
    assert r.calls == ["api.openalex.org"]  # uma resolução por requisição
    assert t.calls == [(PUBLIC_IP, "api.openalex.org", "/works?search=cana")]


def test_accept_header_is_json_by_default_and_only_from_the_allowlist() -> None:
    seen: list[str] = []

    class Recording(FakeTransport):
        def request(self, req: PreparedRequest) -> HttpResponse:
            seen.append(req.headers["Accept"])
            return super().request(req)

    t = Recording([ok(), ok()])
    c, _ = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}))
    c.get("https://api.openalex.org/a")
    c.get("https://api.openalex.org/b", accept="application/xml")
    assert seen == ["application/json", "application/xml"]
    with pytest.raises(HttpError, match="não permitido"):
        c.get("https://api.openalex.org/c", accept="text/html\r\nX-Evil: 1")
    assert len(t.calls) == 2


def test_tls_context_is_strict_unless_explicitly_relaxed() -> None:
    strict, relaxed = tls_context(), tls_context(relax_x509_strict=True)
    for ctx in (strict, relaxed):
        assert ctx.check_hostname
        assert ctx.verify_mode is ssl.CERT_REQUIRED
    assert strict.verify_flags & ssl.VERIFY_X509_STRICT
    assert not relaxed.verify_flags & ssl.VERIFY_X509_STRICT
    assert relaxed.verify_flags | ssl.VERIFY_X509_STRICT == strict.verify_flags


def test_private_resolution_never_reaches_transport() -> None:
    t = FakeTransport([ok()])
    c, _ = client(t, Resolver({"api.openalex.org": ["192.168.0.10"]}))
    with pytest.raises(PolicyViolation):
        c.get("https://api.openalex.org/works")
    assert t.calls == []


def test_redirect_to_disallowed_host_blocked() -> None:
    t = FakeTransport([HttpResponse(302, {"location": "https://evil.example.com/x"}, b"")])
    c, _ = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}))
    with pytest.raises(PolicyViolation):
        c.get("https://api.openalex.org/works")
    assert len(t.calls) == 1


def test_relative_redirect_followed_and_revalidated() -> None:
    t = FakeTransport([HttpResponse(301, {"location": "/works/W1"}, b""), ok(b"[]")])
    r = Resolver({"api.openalex.org": [PUBLIC_IP]})
    c, _ = client(t, r)
    assert c.get("https://api.openalex.org/works").body == b"[]"
    assert r.calls == ["api.openalex.org", "api.openalex.org"]


def test_redirect_loop_limited() -> None:
    t = FakeTransport([HttpResponse(302, {"location": "/a"}, b"")] * 10)
    c, _ = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}), max_redirects=3)
    with pytest.raises(HttpError, match="redirecionamentos"):
        c.get("https://api.openalex.org/works")
    assert len(t.calls) == 4


def test_429_retries_with_retry_after_then_succeeds() -> None:
    t = FakeTransport([HttpResponse(429, {"retry-after": "2"}, b""), ok()])
    c, slept = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}))
    assert c.get("https://api.openalex.org/works").status == 200
    assert slept == [2.0]


def test_retry_after_is_capped_and_retries_bounded() -> None:
    t = FakeTransport([HttpResponse(503, {"retry-after": "99999"}, b"")] * 5)
    c, slept = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}), max_retries=2)
    with pytest.raises(HttpError, match="503"):
        c.get("https://api.openalex.org/works")
    assert slept == [60.0, 60.0]
    assert len(t.calls) == 3


def test_backoff_without_retry_after() -> None:
    t = FakeTransport([HttpResponse(503, {}, b""), HttpResponse(503, {}, b""), ok()])
    c, slept = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}), max_retries=2)
    c.get("https://api.openalex.org/works")
    assert slept == [1.0, 2.0]


def test_client_error_not_retried() -> None:
    t = FakeTransport([HttpResponse(404, {}, b"")])
    c, slept = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}))
    with pytest.raises(HttpError, match="404"):
        c.get("https://api.openalex.org/works")
    assert slept == []


def test_oversized_body_rejected() -> None:
    t = FakeTransport([ok(b"x" * 11)])
    c, _ = client(t, Resolver({"api.openalex.org": [PUBLIC_IP]}), max_bytes=10)
    with pytest.raises(HttpError, match="tamanho"):
        c.get("https://api.openalex.org/works")


def test_rate_limit_spacing() -> None:
    now = [0.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    t = FakeTransport([ok(), ok()])
    c = SafeHttpClient(
        ALLOWED,
        transport=t,
        resolver=Resolver({"api.openalex.org": [PUBLIC_IP]}),
        timing=Timing(sleep=sleep, clock=lambda: now[0]),
        limits=HttpLimits(min_interval=0.5),
    )
    c.get("https://api.openalex.org/a")
    c.get("https://api.openalex.org/b")
    assert slept == [0.5]
