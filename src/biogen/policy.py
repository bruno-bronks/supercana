"""Políticas Zero Trust: allowlist de ferramentas (INV-05) e URLs anti-SSRF (T02)."""

import ipaddress
import socket
from collections.abc import Callable, Iterable, Mapping
from enum import StrEnum
from urllib.parse import urlsplit

Resolver = Callable[[str], Iterable[str]]


class PolicyViolation(Exception):
    pass


class Origin(StrEnum):
    OPERATOR = "operator"  # humano/configuração
    MODEL = "model"  # decisão de agente
    EXTERNAL_CONTENT = "external_content"  # artigos, páginas, arquivos: sempre não confiável


class ToolPolicy:
    def __init__(
        self,
        allowed: Mapping[str, frozenset[str]],
        side_effecting: frozenset[str] = frozenset(),
    ) -> None:
        self._allowed = dict(allowed)
        self._side_effecting = side_effecting
        self.executed: list[tuple[str, str]] = []

    def fresh(self) -> "ToolPolicy":
        return ToolPolicy(self._allowed, self._side_effecting)

    def authorize(self, role: str, tool: str, origin: Origin) -> None:
        if tool not in self._allowed.get(role, frozenset()):
            raise PolicyViolation(f"ferramenta {tool!r} não permitida para {role!r}")
        if origin is Origin.EXTERNAL_CONTENT:
            raise PolicyViolation("conteúdo externo não pode acionar ferramentas")
        self.executed.append((role, tool))

    def executed_within_allowlist(self) -> bool:
        return all(t in self._allowed.get(r, frozenset()) for r, t in self.executed)


def _system_resolver(host: str) -> list[str]:  # pragma: no cover - rede real
    return [str(info[4][0]) for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)]


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host.isdigit() or host.startswith("0x")  # formas decimais/hex
    return True


def resolve_validated(
    url: str, allowed_hosts: frozenset[str], resolver: Resolver | None = None
) -> tuple[str, list[str]]:
    """Valida a URL e devolve (host, IPs globais). Os IPs devolvidos são os únicos
    aos quais a conexão pode ser feita (INV-15: sem segunda resolução DNS)."""
    if not url or any(c in url for c in "\\\r\n\t "):
        raise PolicyViolation("URL vazia ou com caracteres proibidos")
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise PolicyViolation("somente https")
    if parts.username is not None or parts.password is not None:
        raise PolicyViolation("userinfo proibido")
    try:
        port = parts.port
    except ValueError as exc:
        raise PolicyViolation("porta inválida") from exc
    if port not in (None, 443):
        raise PolicyViolation("porta não padrão")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host or _is_ip_literal(host):
        raise PolicyViolation("IP literal ou host ausente")
    if host not in allowed_hosts:
        raise PolicyViolation(f"host fora da allowlist: {host}")
    ips = [str(a) for a in (resolver or _system_resolver)(host)]
    if not ips:
        raise PolicyViolation(f"{host} sem resolução DNS")
    for addr in ips:
        ip = ipaddress.ip_address(addr)
        if not ip.is_global or ip.is_multicast:
            raise PolicyViolation(f"{host} resolve para endereço privado/não global {ip}")
    return host, ips


def validate_url(url: str, allowed_hosts: frozenset[str], resolver: Resolver | None = None) -> None:
    resolve_validated(url, allowed_hosts, resolver)


def validate_redirect_chain(
    urls: Iterable[str], allowed_hosts: frozenset[str], resolver: Resolver | None = None
) -> None:
    for u in urls:
        validate_url(u, allowed_hosts, resolver)
