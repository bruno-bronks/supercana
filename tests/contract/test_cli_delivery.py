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
    assert set(rec["data"]) == {"snapshot_id", "host", "port", "web"}
    assert rec["data"]["web"] is False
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
