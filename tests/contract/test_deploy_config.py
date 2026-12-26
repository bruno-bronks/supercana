"""Configuração da pilha local (Sprint 11, etapa 5; INV-65, T42, T43, T46; ADR-0023).

Lê os arquivos versionados em deploy/ sem subir nada: imagens por digest, portas só em loopback
ou no endereço escolhido, nenhum segredo, Caddy como único ouvinte na rede, console de
administração fora da rede e cliente OIDC público com PKCE S256, sem fluxos legados.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.contract
DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
COMPOSE = DEPLOY / "compose.yaml"
LINUX = DEPLOY / "compose.linux.yaml"
CADDY = DEPLOY / "Caddyfile"
REALM = DEPLOY / "keycloak" / "biogen-realm.json"
ENV_EXAMPLE = DEPLOY / ".env.example"
IMAGE = re.compile(r"^\s*image:\s*(\S+)\s*$", re.M)
PINNED = re.compile(r"^[a-z0-9./-]+:[\w.-]+@sha256:[0-9a-f]{64}$")


def text(p: Path) -> str:
    return p.read_text("utf-8")


def realm() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(text(REALM))
    return data


def client() -> dict[str, Any]:
    (c,) = [c for c in realm()["clients"] if c["clientId"] == "biogen-web"]
    found: dict[str, Any] = c
    return found


def test_images_are_pinned_by_digest() -> None:
    images = IMAGE.findall(text(COMPOSE))
    assert len(images) == 2
    assert all(PINNED.fullmatch(i) for i in images), images
    assert any(i.startswith("quay.io/keycloak/keycloak:") for i in images)
    assert any(i.startswith("caddy:") for i in images)


def test_published_ports_never_default_to_all_interfaces() -> None:
    ports = re.findall(r'^\s*-\s*"([^"]+:\d+:\d+)"\s*$', text(COMPOSE), re.M)
    assert ports, "nenhuma porta publicada encontrada"
    for p in ports:
        host = p.rsplit(":", 2)[0]
        # Keycloak só em loopback (canal de retorno e administração); Caddy no endereço escolhido,
        # com loopback como padrão
        assert host in {"127.0.0.1", "${STACK_BIND:-127.0.0.1}"}, p
    assert '"127.0.0.1:8080:8080"' in text(COMPOSE)


def test_no_secret_in_versioned_files() -> None:
    for p in (COMPOSE, LINUX, CADDY, REALM, ENV_EXAMPLE):
        body = text(p)
        assert not re.search(r"(?i)password\s*[:=]\s*[\"']?[^\s\"'$?{]{4,}", body), p
        assert not re.search(r"(?i)secret\s*[:=]\s*[\"']?[^\s\"'$?{]{4,}", body), p
    compose = text(COMPOSE)
    # senha do administrador obrigatória e vinda do .env, sem valor padrão
    assert "${KC_ADMIN_PASSWORD:?" in compose
    assert "${KC_ADMIN_USER:?" in compose
    assert "deploy/.env" in text(DEPLOY.parent / ".gitignore")


def test_containers_drop_privileges() -> None:
    compose = text(COMPOSE)
    assert compose.count("no-new-privileges:true") == 2
    assert compose.count("cap_drop: [ALL]") == 2


def test_caddy_is_the_only_network_listener_and_hides_admin() -> None:
    caddy = text(CADDY)
    assert "admin off" in caddy
    assert caddy.count("tls internal") >= 1
    assert re.search(r"@admin path /admin /admin/\*\s+respond @admin 403", caddy)
    assert re.search(r"@master path /realms/master /realms/master/\*\s+respond @master 403", caddy)
    # só Keycloak (loopback) e Caddy publicam porta; o Python fica fora do Docker, em loopback
    ports = re.findall(r'^\s*-\s*"[^"]+:(\d+):\d+"\s*$', text(COMPOSE), re.M)
    assert sorted(ports) == ["8080", "8443", "8444"]


def test_linux_override_uses_host_network_only_for_caddy() -> None:
    linux = text(LINUX)
    assert "network_mode: host" in linux
    assert "STACK_UPSTREAM: 127.0.0.1:8765" in linux
    assert "STACK_LISTEN" in linux


def test_realm_hardening() -> None:
    r = realm()
    assert r["realm"] == "biogen"
    assert r["registrationAllowed"] is False
    assert r["bruteForceProtected"] is True
    assert r["sslRequired"] in {"external", "all"}
    assert r["webAuthnPolicyPasswordlessUserVerificationRequirement"] == "required"
    assert r["browserFlow"] == "browser-passkey"


def test_client_is_public_with_pkce_and_exact_redirect() -> None:
    c = client()
    assert c["publicClient"] is True
    assert c["standardFlowEnabled"] is True
    assert c["implicitFlowEnabled"] is False
    assert c["directAccessGrantsEnabled"] is False
    assert c.get("serviceAccountsEnabled", False) is False
    assert c["attributes"]["pkce.code.challenge.method"] == "S256"
    (uri,) = c["redirectUris"]
    assert uri.startswith("https://")
    assert uri.endswith(":8443/auth/callback")
    assert "*" not in uri
    assert all("*" not in o for o in c["webOrigins"])


def test_passkey_acr_is_level_two_and_always_fresh() -> None:
    loa = json.loads(client()["attributes"]["acr.loa.map"])
    assert loa == {"pwd": 1, "passkey": 2}
    configs = {a["alias"]: a["config"] for a in realm()["authenticatorConfig"]}
    level2 = next(c for c in configs.values() if c["loa-condition-level"] == "2")
    assert level2["loa-max-age"] == "0"  # passkey de novo a cada step-up
    flows = {f["alias"]: f for f in realm()["authenticationFlows"]}
    steps = [e.get("authenticator") for f in flows.values() for e in f["authenticationExecutions"]]
    assert "webauthn-authenticator-passwordless" in steps
    # nada de cadastrar credencial no meio do step-up: a passkey vem do primeiro login
    executions = [e for f in flows.values() for e in f["authenticationExecutions"]]
    assert all(not e["userSetupAllowed"] for e in executions)
