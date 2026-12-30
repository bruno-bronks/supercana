"""Cliente HTTPS seguro (stdlib): IP fixado na resolução validada, redirects
revalidados, corpo limitado, retry com teto, espaçamento entre requisições.
Implementa INV-09 e INV-15 (fecha o TOCTOU de DNS da Sprint 0, threat model T02)."""

import http.client
import socket
import ssl
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import urljoin, urlsplit

from biogen import __version__
from biogen.policy import Resolver, resolve_validated

USER_AGENT = f"biogen-research-client/{__version__}"
RETRYABLE = frozenset({429, 500, 502, 503, 504})
# Europe PMC devolve 406 ao texto completo pedido como JSON (verificado 2026-12-21).
# Arquivos de conjuntos abertos (Sprint 14, `dataset fetch`): binário opaco, conferido por hash.
ACCEPT_TYPES = frozenset({"application/json", "application/xml", "application/octet-stream"})
MAX_RETRY_AFTER_S = 60.0


class HttpError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class PreparedRequest:
    ip: str  # IP já validado (INV-15): a conexão vai para ele, sem nova resolução
    host: str  # usado para SNI, verificação de certificado e cabeçalho Host
    target: str
    headers: Mapping[str, str]
    timeout: float
    max_bytes: int


@dataclass(frozen=True, slots=True)
class HttpLimits:
    timeout: float = 15.0
    max_bytes: int = 5_000_000
    max_retries: int = 2
    max_redirects: int = 3
    min_interval: float = 0.2


@dataclass(frozen=True, slots=True)
class Timing:
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""


class Transport(Protocol):
    def request(self, req: PreparedRequest) -> HttpResponse: ...


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, ip: str, timeout: float, context: ssl.SSLContext) -> None:
        super().__init__(host, 443, timeout=timeout, context=context)
        self._pinned_ip = ip
        self._ctx = context

    def connect(self) -> None:
        sock = socket.create_connection((self._pinned_ip, 443), self.timeout)
        # SNI e verificação de certificado usam o hostname, não o IP.
        self.sock = self._ctx.wrap_socket(sock, server_hostname=self.host)


def tls_context(*, relax_x509_strict: bool = False) -> ssl.SSLContext:
    """Contexto padrão (cadeia, nome do host, certificado obrigatório).

    `relax_x509_strict` desliga só VERIFY_X509_STRICT, padrão desde o Python 3.13: uma CA
    de inspeção TLS corporativa sem Basic Constraints crítico é recusada nesse modo
    (observado em 2026-12-21; T13). Opção explícita do responsável, nunca o padrão.
    """
    ctx = ssl.create_default_context()
    if relax_x509_strict:
        ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


class PinnedTransport:
    def __init__(self, context: ssl.SSLContext | None = None) -> None:
        self.context = context or ssl.create_default_context()

    def request(self, req: PreparedRequest) -> HttpResponse:
        conn = _PinnedHTTPSConnection(req.host, req.ip, req.timeout, self.context)
        try:
            conn.request("GET", req.target, headers=dict(req.headers))
            resp = conn.getresponse()
            body = resp.read(req.max_bytes + 1)
            return HttpResponse(resp.status, {k.lower(): v for k, v in resp.getheaders()}, body)
        finally:
            conn.close()


class SafeHttpClient:
    def __init__(
        self,
        allowed_hosts: frozenset[str],
        *,
        transport: Transport | None = None,
        resolver: Resolver | None = None,
        timing: Timing | None = None,
        limits: HttpLimits | None = None,
    ) -> None:
        self.allowed_hosts = allowed_hosts
        self.transport = transport or PinnedTransport()
        self.resolver = resolver
        self.timing = timing or Timing()
        self.limits = limits or HttpLimits()
        self._last: float | None = None

    def _pace(self) -> None:
        if self._last is not None and self.limits.min_interval > 0:
            wait = self.limits.min_interval - (self.timing.clock() - self._last)
            if wait > 0:
                self.timing.sleep(wait)
        self._last = self.timing.clock()

    def _once(self, url: str, accept: str) -> HttpResponse:
        host, ips = resolve_validated(url, self.allowed_hosts, self.resolver)
        parts = urlsplit(url)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Encoding": "identity",
        }
        self._pace()
        resp = self.transport.request(
            PreparedRequest(
                ips[0], host, target, headers, self.limits.timeout, self.limits.max_bytes
            )
        )
        if len(resp.body) > self.limits.max_bytes:
            raise HttpError(f"resposta excede o tamanho máximo ({self.limits.max_bytes} bytes)")
        return resp

    def get(
        self,
        url: str,
        *,
        accept: str = "application/json",
        redirect_ok: Callable[[str, str], bool] | None = None,
    ) -> HttpResponse:
        """GET com redirecionamentos revalidados. `redirect_ok(origem, destino)` restringe,
        além da allowlist, de onde para onde um redirecionamento pode ir (Sprint 14)."""
        if accept not in ACCEPT_TYPES:
            raise HttpError(f"tipo de conteúdo não permitido: {accept}")
        retries = redirects = 0
        current = url
        while True:
            resp = self._once(current, accept)
            if resp.status in (301, 302, 303, 307, 308):
                redirects += 1
                if redirects > self.limits.max_redirects:
                    raise HttpError("excesso de redirecionamentos")
                target = urljoin(current, resp.headers.get("location", ""))
                if redirect_ok is not None and not redirect_ok(current, target):
                    raise HttpError(f"redirecionamento recusado para {urlsplit(target).hostname}")
                current = target
                continue
            if resp.status in RETRYABLE and retries < self.limits.max_retries:
                retries += 1
                self.timing.sleep(self._retry_delay(resp, retries))
                continue
            if not 200 <= resp.status < 300:
                raise HttpError(f"HTTP {resp.status} em {urlsplit(current).path}")
            return resp

    @staticmethod
    def _retry_delay(resp: HttpResponse, attempt: int) -> float:
        raw = resp.headers.get("retry-after", "")
        if raw.isdigit():
            return min(float(raw), MAX_RETRY_AFTER_S)
        return min(float(2 ** (attempt - 1)), MAX_RETRY_AFTER_S)
