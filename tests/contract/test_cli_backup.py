"""Contrato JSON de `biogen backup create|verify|restore` (Sprint 8). Sem rede."""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.audit import AuditLog
from biogen.cli import main

pytestmark = pytest.mark.contract


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)
    for key, rel in (
        ("BIOGEN_AUDIT_PATH", "var/a.jsonl"),
        ("BIOGEN_CATALOG_PATH", "var/c.sqlite"),
        ("BIOGEN_INVENTORY_PATH", "var/i.sqlite"),
        ("BIOGEN_KG_PATH", "var/kg.sqlite"),
        ("BIOGEN_CACHE_PATH", "var/cache.sqlite"),
        ("BIOGEN_RAW_DIR", "data/raw"),
    ):
        monkeypatch.setenv(key, str(tmp_path / rel))
    monkeypatch.delenv("BIOGEN_AUDIT_KEY_PATH", raising=False)
    with AuditLog(tmp_path / "var" / "a.jsonl") as log:
        log.append("r", "antes", {})
    (tmp_path / "data" / "raw").mkdir(parents=True)
    (tmp_path / "data" / "raw" / "x.json").write_text("{}", encoding="utf-8")
    return tmp_path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_create_verify_restore(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(capsys, "backup", "create", "--out", str(env / "bk"))
    assert code == 0
    assert set(out) == {"status", "backup", "files", "manifest_sha256"}
    assert (out["status"], out["files"]) == ("completed", 2)
    dest = Path(out["backup"])
    code, ver = run(capsys, "backup", "verify", str(dest))
    assert (code, ver["status"], ver["files"], ver["problems"]) == (0, "ok", 2, [])
    assert ver["manifest_sha256"] == out["manifest_sha256"]
    code, res = run(capsys, "backup", "restore", str(dest), "--to", str(env / "novo"))
    assert (code, res["status"], res["files"]) == (0, "completed", 2)
    assert res["env"]["BIOGEN_RAW_DIR"] == str(env / "novo" / "data" / "raw")
    events = [
        json.loads(x)["event"]
        for x in (env / "var" / "a.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert events == ["antes", "backup.created", "backup.verified", "backup.restored"]
    assert (env / "var" / "a.key").exists()  # trilha com HMAC desde o primeiro comando
    assert not any("key" in p.name for p in dest.rglob("*"))


def test_verify_reports_tampering_with_exit_5(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, out = run(capsys, "backup", "create", "--out", str(env / "bk"))
    dest = Path(out["backup"])
    (dest / "raw" / "x.json").write_text("[]", encoding="utf-8")
    code, ver = run(capsys, "backup", "verify", str(dest))
    assert (code, ver["status"]) == (5, "invalid")
    assert ver["problems"] == ["SHA-256 diverge: raw/x.json"]


def test_restore_errors_exit_5_and_write_nothing(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, out = run(capsys, "backup", "create", "--out", str(env / "bk"))
    busy = env / "ocupado"
    busy.mkdir()
    (busy / "f").write_text("x", encoding="utf-8")
    code, res = run(capsys, "backup", "restore", out["backup"], "--to", str(busy))
    assert (code, res["status"]) == (5, "error")
    assert "destino não vazio" in res["error"]
    assert sorted(p.name for p in busy.iterdir()) == ["f"]
