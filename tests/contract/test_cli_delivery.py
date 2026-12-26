"""Contrato JSON de `biogen dashboard|export|api` (Sprint 7). Sem rede; armazéns vazios."""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen import api as api_mod
from biogen import export
from biogen.audit import AuditLog
from biogen.cli import main

pytestmark = pytest.mark.contract

TOKEN = "k" * 40


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)  # registro de hipóteses ausente
    for key, name in (
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
        ("BIOGEN_KG_PATH", "kg.sqlite"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    monkeypatch.delenv("BIOGEN_API_TOKEN", raising=False)
    return tmp_path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_dashboard_build(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(capsys, "dashboard", "build", "--out", str(env / "d" / "x.html"))
    assert code == 0
    assert set(out) == {"status", "html", "snapshot_id"}
    assert out["status"] == "completed"
    html = (env / "d" / "x.html").read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert out["snapshot_id"] in html


def test_export_bundle_writes_verified_envelope_and_audits(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(capsys, "export", "bundle", "--out", str(env / "e.json"))
    assert code == 0
    assert out["transmitted"] is False
    env_json = json.loads((env / "e.json").read_text(encoding="utf-8"))
    assert export.verify(env_json)
    assert out["payload_sha256"] == env_json["payload_sha256"]
    lines = (env / "a.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[-1])
    assert rec["event"] == "export.written"
    assert rec["data"] == {
        "payload_sha256": env_json["payload_sha256"],
        "path": str(env / "e.json"),
        "schema_version": "1",
    }
    assert AuditLog.verify(env / "a.jsonl") == (True, None)


def test_api_serve_refuses_without_token(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(capsys, "api", "serve")
    assert code == 2
    assert out["status"] == "error"
    assert out["error"].startswith("BIOGEN_API_TOKEN ausente ou fraco")


def test_api_serve_refuses_public_host(
    env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)
    code, out = run(capsys, "api", "serve", "--host", "0.0.0.0")  # noqa: S104
    assert code == 2
    assert out["error"] == "endereço não permitido: '0.0.0.0' (use 127.0.0.1 ou ::1)"


def test_api_serve_starts_audits_and_stops(
    env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)

    def interrupt(self: object) -> None:
        raise KeyboardInterrupt

    original = api_mod.make_server

    def spy(*args: Any, **kw: Any) -> Any:
        srv = original(*args, **kw)
        monkeypatch.setattr(type(srv), "serve_forever", interrupt)
        return srv

    monkeypatch.setattr(api_mod, "make_server", spy)
    code, out = run(capsys, "api", "serve", "--port", "0")
    assert code == 0
    assert out["status"] == "serving"
    assert out["url"].startswith("http://127.0.0.1:")
    assert out["url"].endswith("/v1/")
    rec = json.loads((env / "a.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["event"] == "api.started"
    assert set(rec["data"]) == {"snapshot_id", "host", "port", "web", "login"}
    assert rec["data"]["web"] is False
    assert rec["data"]["login"] is False
    assert TOKEN not in (env / "a.jsonl").read_text(encoding="utf-8")


def test_api_serve_refuses_invalid_web_dir(
    env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)
    code, out = run(capsys, "api", "serve", "--web-dir", str(tmp_path / "nada"))
    assert code == 2
    assert out["error"].startswith("diretório do build não encontrado")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "index.html").write_bytes(b"x")
    (tmp_path / "dist" / "app.js.map").write_bytes(b"x")
    code, out = run(capsys, "api", "serve", "--web-dir", str(tmp_path / "dist"))
    assert (code, out["error"]) == (2, "extensão não permitida no build: app.js.map")


def test_api_serve_with_web_dir_passes_the_build(
    env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)
    (tmp_path / "index.html").write_bytes(b"<!doctype html>")
    seen: dict[str, Any] = {}

    def interrupt(self: object) -> None:
        raise KeyboardInterrupt

    original = api_mod.make_server

    def spy(*args: Any, **kw: Any) -> Any:
        seen.update(kw)
        srv = original(*args, **kw)
        monkeypatch.setattr(type(srv), "serve_forever", interrupt)
        return srv

    monkeypatch.setattr(api_mod, "make_server", spy)
    code, out = run(capsys, "api", "serve", "--port", "0", "--web-dir", str(tmp_path))
    assert (code, out["status"]) == (0, "serving")
    assert set(seen["static"]) == {"/", "/index.html"}
    rec = json.loads((env / "a.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["data"]["web"] is True


def test_token_env_is_known_but_not_in_settings(
    env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)
    code, out = run(capsys, "check")
    assert code == 0
    assert TOKEN not in json.dumps(out)


OIDC_ENV = {
    "BIOGEN_OIDC_ISSUER": "https://idp.lan/realms/biogen",
    "BIOGEN_OIDC_CLIENT_ID": "biogen-web",
    "BIOGEN_OIDC_AUTHORIZE_URL": "https://idp.lan/realms/biogen/protocol/openid-connect/auth",
    "BIOGEN_OIDC_TOKEN_URL": "http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/token",
    "BIOGEN_OIDC_JWKS_URL": "http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/certs",
    "BIOGEN_OIDC_REDIRECT_URI": "https://biogen.lan/auth/callback",
    "BIOGEN_OIDC_WEBAUTHN_ACR": "passkey",
}


def test_oidc_env_names_are_known_settings() -> None:
    from biogen import config, oidc  # noqa: PLC0415

    assert set(oidc.ENV.values()) == config.OIDC_KEYS


def test_api_serve_refuses_partial_oidc_or_login_without_web_dir(
    env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)
    monkeypatch.setenv("BIOGEN_OIDC_ISSUER", OIDC_ENV["BIOGEN_OIDC_ISSUER"])
    code, out = run(capsys, "api", "serve")
    assert code == 2
    assert out["error"].startswith("configuração OIDC incompleta: falta BIOGEN_OIDC_CLIENT_ID")
    for k, v in OIDC_ENV.items():
        monkeypatch.setenv(k, v)
    code, out = run(capsys, "api", "serve")
    assert (code, out["error"]) == (2, "login web (BIOGEN_OIDC_*) exige --web-dir")


def test_api_serve_with_login_passes_web_auth_and_audits(
    env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_API_TOKEN", TOKEN)
    for k, v in OIDC_ENV.items():
        monkeypatch.setenv(k, v)
    (tmp_path / "index.html").write_bytes(b"<!doctype html>")
    seen: dict[str, Any] = {}

    def interrupt(self: object) -> None:
        raise KeyboardInterrupt

    original = api_mod.make_server

    def spy(*args: Any, **kw: Any) -> Any:
        seen.update(kw)
        srv = original(*args, **kw)
        monkeypatch.setattr(type(srv), "serve_forever", interrupt)
        return srv

    monkeypatch.setattr(api_mod, "make_server", spy)
    code, out = run(capsys, "api", "serve", "--port", "0", "--web-dir", str(tmp_path))
    assert (code, out["status"]) == (0, "serving")
    assert seen["web"].provider.client_id == "biogen-web"
    assert seen["web"].origin == "https://biogen.lan"
    rec = json.loads((env / "a.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["data"]["login"] is True
    seen["web"].events("auth.login", {"sub": "u1"})
    last = json.loads((env / "a.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert (last["event"], last["data"]) == ("auth.login", {"sub": "u1"})
