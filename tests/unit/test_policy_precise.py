"""Checagens anti-SSRF isoladas: cada vetor é aceito por todas as outras regras,
de modo que só a regra testada pode rejeitá-lo (derivado de mutantes sobreviventes)."""

import socket

import pytest

from biogen import policy
from biogen.policy import (
    Origin,
    PolicyViolation,
    ToolPolicy,
    resolve_validated,
    validate_redirect_chain,
    validate_url,
)

HOST = "api.openalex.org"
PUBLIC = "104.18.0.1"


def pub(_h: str) -> list[str]:
    return [PUBLIC]


def deny(url: str, msg: str, allowed: frozenset[str] = frozenset({HOST})) -> None:
    with pytest.raises(PolicyViolation, match=msg):
        resolve_validated(url, allowed, pub)


@pytest.mark.parametrize("ch", ["\\", "\r", "\n", "\t", " "])
def test_each_forbidden_character(ch: str) -> None:
    deny(f"https://{HOST}/a{ch}b", r"^URL vazia ou com caracteres proibidos$")


def test_empty_url() -> None:
    deny("", r"^URL vazia ou com caracteres proibidos$")


def test_scheme_must_be_https() -> None:
    deny(f"http://{HOST}/", r"^somente https$")
    deny(f"HTTPS://{HOST}/".replace("HTTPS", "ftp"), r"^somente https$")


@pytest.mark.parametrize("ui", ["user@", "user:pw@", ":pw@", "@"])
def test_userinfo_forms(ui: str) -> None:
    deny(f"https://{ui}{HOST}/", r"^userinfo proibido$")


def test_port_rules() -> None:
    deny(f"https://{HOST}:8443/", r"^porta não padrão$")
    deny(f"https://{HOST}:99999/", r"^porta inválida$")
    assert resolve_validated(f"https://{HOST}:443/x", frozenset({HOST}), pub) == (HOST, [PUBLIC])


@pytest.mark.parametrize("lit", ["1.2.3.4", "2130706433", "0x7f000001", "[2606:4700::1]"])
def test_ip_literal_denied_even_if_allowlisted(lit: str) -> None:
    allowed = frozenset({lit.strip("[]").lower(), HOST})
    deny(f"https://{lit}/", r"^IP literal ou host ausente$", allowed)


def test_missing_host() -> None:
    deny("https:///x", r"^IP literal ou host ausente$")


def test_host_normalized_and_allowlist_exact() -> None:
    assert resolve_validated("https://API.OpenAlex.org./w", frozenset({HOST}), pub) == (
        HOST,
        [PUBLIC],
    )
    deny("https://evil.example/", r"^host fora da allowlist: evil\.example$")


def test_resolver_receives_normalized_host_and_order_is_kept() -> None:
    seen: list[str] = []

    def res(h: str) -> list[str]:
        seen.append(h)
        return ["8.8.8.8", "2606:4700::1"]

    assert resolve_validated(f"https://{HOST.upper()}/", frozenset({HOST}), res) == (
        HOST,
        ["8.8.8.8", "2606:4700::1"],
    )
    assert seen == [HOST]


@pytest.mark.parametrize(
    "bad", ["10.0.0.1", "100.64.0.1", "224.0.1.1", "ff0e::1", "169.254.169.254", "::1"]
)
def test_any_non_global_or_multicast_answer_denies(bad: str) -> None:
    with pytest.raises(PolicyViolation, match=rf"^{HOST} resolve para endereço privado/não global"):
        resolve_validated(f"https://{HOST}/", frozenset({HOST}), lambda _h: [PUBLIC, bad])


def test_empty_answer_message() -> None:
    with pytest.raises(PolicyViolation, match=rf"^{HOST} sem resolução DNS$"):
        resolve_validated(f"https://{HOST}/", frozenset({HOST}), lambda _h: [])


def test_validate_wrappers_forward_resolver() -> None:
    """Se o resolver não fosse repassado, o DNS do sistema seria consultado."""
    private = lambda _h: ["10.9.9.9"]  # noqa: E731
    with pytest.raises(PolicyViolation, match="privado"):
        validate_url(f"https://{HOST}/", frozenset({HOST}), private)
    with pytest.raises(PolicyViolation, match="privado"):
        validate_redirect_chain([f"https://{HOST}/a"], frozenset({HOST}), private)
    validate_redirect_chain([f"https://{HOST}/a", f"https://{HOST}/b"], frozenset({HOST}), pub)


def test_system_resolver_uses_tcp_443(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []

    def fake(host: str, port: int, *, proto: int) -> list[tuple[object, ...]]:
        calls.append((host, port, proto))
        return [
            (socket.AF_INET, socket.SOCK_STREAM, proto, "", ("104.18.0.1", 443)),
            (socket.AF_INET6, socket.SOCK_STREAM, proto, "", ("2606:4700::1", 443, 0, 0)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    assert policy._system_resolver(HOST) == ["104.18.0.1", "2606:4700::1"]
    assert calls == [(HOST, 443, socket.IPPROTO_TCP)]


def test_tool_policy_messages_and_fresh_copy() -> None:
    p = ToolPolicy({"dev": frozenset({"t"})})
    with pytest.raises(PolicyViolation, match=r"^ferramenta 'x' não permitida para 'dev'$"):
        p.authorize("dev", "x", Origin.OPERATOR)
    with pytest.raises(PolicyViolation, match=r"^conteúdo externo não pode acionar ferramentas$"):
        p.authorize("dev", "t", Origin.EXTERNAL_CONTENT)
    p.authorize("dev", "t", Origin.MODEL)
    q = p.fresh()
    assert q.executed == []
    q.authorize("dev", "t", Origin.OPERATOR)  # mesma allowlist
    assert p.executed == [("dev", "t")]


def test_allowlist_checker_detects_corrupted_history() -> None:
    p = ToolPolicy({"dev": frozenset({"t"})})
    p.authorize("dev", "t", Origin.OPERATOR)
    assert p.executed_within_allowlist()
    p.executed.append(("ghost", "t"))  # corrupção simulada
    assert not p.executed_within_allowlist()
