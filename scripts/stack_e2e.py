"""E2E da pilha local: Caddy (TLS interno) + Keycloak real + servidor com dados sintéticos.

Sprint 11, etapa 5 (INV-62..65; T42, T43, T46). Passos: (sobe a pilha, com --up) → espera o
Keycloak → cria um usuário de teste com senha aleatória pela API de administração em loopback →
build da interface → Playwright (web/e2e-stack) → apaga o usuário → (derruba a pilha, com --down).
Credenciais do administrador: KC_ADMIN_USER e KC_ADMIN_PASSWORD do ambiente ou de deploy/.env.
Nenhuma senha vai para a saída nem para o relatório (reports/stack-e2e-<UTC>.json).

    uv run python scripts/stack_e2e.py [--up] [--down] [--linux]
"""

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
KC = "http://127.0.0.1:8080"  # só loopback: administração nunca passa pela rede
REALM = "biogen"


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    env_file = DEPLOY / ".env"
    if env_file.exists():
        for line in env_file.read_text("utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    for key in ("KC_ADMIN_USER", "KC_ADMIN_PASSWORD", "STACK_SITE"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


def call(
    method: str, path: str, *, token: str | None = None, form: dict[str, str] | None = None,
    body: object = None,
) -> tuple[int, bytes]:  # fmt: skip
    headers: dict[str, str] = {}
    data: bytes | None = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(KC + path, data=data, headers=headers, method=method)  # noqa: S310  # URL fixa em loopback
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310  # URL fixa em loopback
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def wait_keycloak(limit: float = 600) -> float:
    start = time.monotonic()
    while time.monotonic() - start < limit:
        try:
            status, _ = call("GET", f"/realms/{REALM}/.well-known/openid-configuration")
            if status == 200:
                return round(time.monotonic() - start, 1)
        except OSError:
            pass
        time.sleep(3)
    raise SystemExit("Keycloak não ficou pronto a tempo")


def admin_token(env: dict[str, str]) -> str:
    status, raw = call(
        "POST",
        "/realms/master/protocol/openid-connect/token",
        form={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": env["KC_ADMIN_USER"],
            "password": env["KC_ADMIN_PASSWORD"],
        },
    )
    if status != 200:
        raise SystemExit(f"token de administrador recusado ({status})")
    token: str = json.loads(raw)["access_token"]
    return token


def create_user(token: str) -> tuple[str, str, str]:
    name = f"e2e-{secrets.token_hex(4)}"
    password = secrets.token_urlsafe(24)
    status, raw = call(
        "POST",
        f"/admin/realms/{REALM}/users",
        token=token,
        body={
            "username": name,
            "enabled": True,
            "email": f"{name}@biogen.test",
            "emailVerified": True,
            "firstName": "E2E",
            "lastName": "Teste",
            "credentials": [{"type": "password", "value": password, "temporary": False}],
            # passkey cadastrada no primeiro login; o step-up só autentica (ADR-0023)
            "requiredActions": ["webauthn-register-passwordless"],
        },
    )
    if status != 201:
        raise SystemExit(f"criação do usuário de teste falhou ({status}): {raw[:200]!r}")
    status, raw = call(
        "GET", f"/admin/realms/{REALM}/users?exact=true&username={name}", token=token
    )
    user_id: str = json.loads(raw)[0]["id"]
    return name, password, user_id


def oidc_env(site: str) -> dict[str, str]:
    issuer = f"https://{site}:8444/realms/{REALM}"
    back = f"{KC}/realms/{REALM}/protocol/openid-connect"
    return {
        "BIOGEN_OIDC_ISSUER": issuer,
        "BIOGEN_OIDC_CLIENT_ID": "biogen-web",
        "BIOGEN_OIDC_AUTHORIZE_URL": f"{issuer}/protocol/openid-connect/auth",
        "BIOGEN_OIDC_TOKEN_URL": f"{back}/token",
        "BIOGEN_OIDC_JWKS_URL": f"{back}/certs",
        "BIOGEN_OIDC_REDIRECT_URI": f"https://{site}:8443/auth/callback",
        "BIOGEN_OIDC_WEBAUTHN_ACR": "passkey",
    }


def compose(args: list[str], linux: bool) -> int:
    files = ["-f", str(DEPLOY / "compose.yaml")]
    if linux:
        files += ["-f", str(DEPLOY / "compose.linux.yaml")]
    env_file = ["--env-file", str(DEPLOY / ".env")] if (DEPLOY / ".env").exists() else []
    # argumentos fixos deste script; nada vindo de fora entra na linha de comando
    return subprocess.call(["docker", "compose", *files, *env_file, *args])  # noqa: S603, S607


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--up", action="store_true", help="sobe a pilha antes")
    ap.add_argument("--down", action="store_true", help="derruba a pilha depois (mantém volumes)")
    ap.add_argument("--linux", action="store_true", help="usa deploy/compose.linux.yaml")
    args = ap.parse_args()
    env = read_env()
    for key in ("KC_ADMIN_USER", "KC_ADMIN_PASSWORD"):
        if not env.get(key):
            sys.exit(f"{key} ausente (ambiente ou deploy/.env)")
    site = env.get("STACK_SITE") or "localhost"
    steps: list[dict[str, object]] = []
    npm = shutil.which("npm.cmd") or shutil.which("npm") or "npm"
    user_id = ""
    token = ""
    ok = False
    try:
        if args.up:
            up = compose(["up", "-d", "--wait"], args.linux)
            steps.append({"step": "compose-up", "ok": up == 0})
        steps.append({"step": "keycloak-ready", "ok": True, "seconds": wait_keycloak()})
        token = admin_token(env)
        name, password, user_id = create_user(token)
        steps.append({"step": "test-user", "ok": True, "username": name})
        # comandos fixos; nada vindo de fora entra na linha de comando
        build = subprocess.call([npm, "run", "-s", "build"], cwd=ROOT / "web")  # noqa: S603
        steps.append({"step": "build", "ok": build == 0})
        run_env = {
            **os.environ,
            **oidc_env(site),
            "STACK_SITE": site,
            "E2E_USER": name,
            "E2E_PASSWORD": password,
        }
        start = time.monotonic()
        code = subprocess.call(  # noqa: S603
            [npm, "run", "-s", "e2e:stack"], cwd=ROOT / "web", env=run_env
        )
        steps.append(
            {"step": "e2e-stack", "ok": code == 0, "seconds": round(time.monotonic() - start, 1)}
        )
        ok = build == 0 and code == 0
    finally:
        if user_id:
            token = admin_token(env)  # o primeiro pode ter expirado durante o teste
            status, _ = call("DELETE", f"/admin/realms/{REALM}/users/{user_id}", token=token)
            steps.append({"step": "test-user-deleted", "ok": status == 204})
        if not ok:  # diagnóstico antes de derrubar; os logs do Keycloak não trazem senha
            compose(["logs", "--no-color", "--tail", "150"], args.linux)
        if args.down:
            steps.append({"step": "compose-down", "ok": compose(["down"], args.linux) == 0})
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        (ROOT / "reports").mkdir(exist_ok=True)
        report = ROOT / "reports" / f"stack-e2e-{stamp}.json"
        report.write_text(
            json.dumps({"timestamp": stamp, "site": site, "steps": steps}, indent=2), "utf-8"
        )
        for s in steps:
            print(f"{'ok  ' if s['ok'] else 'FALHA'} {s['step']}")
        print(f"relatório: {report.relative_to(ROOT)}")
    return 0 if ok and all(s["ok"] for s in steps) else 1


if __name__ == "__main__":
    raise SystemExit(main())
