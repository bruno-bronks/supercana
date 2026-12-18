"""Contrato JSON de `biogen audit verify|anchor` (Sprint 8, T09b). Sem rede."""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.audit import AuditLog, load_key
from biogen.cli import main
from biogen.config import Settings

pytestmark = pytest.mark.contract


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BIOGEN_AUDIT_PATH", str(tmp_path / "a.jsonl"))
    monkeypatch.delenv("BIOGEN_AUDIT_KEY_PATH", raising=False)
    return tmp_path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_key_path_defaults_next_to_the_audit_log() -> None:
    assert Settings().audit_key() == Path("var/audit.key")
    assert Settings(audit_path="x/y.jsonl").audit_key() == Path("x/y.key")
    assert Settings(audit_key_path="k/z.key").audit_key() == Path("k/z.key")
    assert Settings.from_env({"BIOGEN_AUDIT_KEY_PATH": "q.key"}).audit_key() == Path("q.key")


def test_verify_without_key_checks_chain_only(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(capsys, "audit", "verify")
    assert code == 0
    assert out == {
        "status": "ok",
        "events": 0,
        "legacy": 0,
        "mac": "sem chave",
        "anchor": None,
        "first_invalid": None,
        "reason": None,
    }
    assert not (env / "a.key").exists()  # verificar não cria chave


def test_commands_write_macs_and_verify_passes(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(capsys, "audit", "anchor", "--out", str(env / "anc" / "a1.json"))
    assert code == 0
    key = load_key(env / "a.key")
    assert key.first_seq == 0
    assert out["status"] == "completed"
    assert out["count"] == 0
    anchor = json.loads((env / "anc" / "a1.json").read_text(encoding="utf-8"))
    assert anchor["count"] == 0
    lines = (env / "a.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["event"] for x in lines] == ["audit.anchored"]
    assert all("mac" in json.loads(x) for x in lines)
    code, out = run(capsys, "audit", "verify", "--anchor", str(env / "anc" / "a1.json"))
    assert (code, out["status"], out["mac"], out["anchor"], out["events"]) == (
        0,
        "ok",
        "verificado",
        "confere",
        1,
    )


def test_verify_detects_truncation_with_anchor(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(capsys, "audit", "anchor", "--out", str(env / "x.json"))
    run(capsys, "audit", "anchor", "--out", str(env / "y.json"))
    run(capsys, "audit", "anchor", "--out", str(env / "z.json"))  # cobre 2 eventos
    path = env / "a.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text(lines[0] + "\n", encoding="utf-8")
    code, out = run(capsys, "audit", "verify", "--anchor", str(env / "z.json"))
    assert code == 5
    assert (out["status"], out["reason"], out["first_invalid"]) == (
        "invalid",
        "trilha mais curta que a âncora",
        1,
    )


def test_anchor_never_overwrites(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = env / "x.json"
    target.write_text("antes", encoding="utf-8")
    code, out = run(capsys, "audit", "anchor", "--out", str(target))
    assert code == 5
    assert out["status"] == "error"
    assert "já existe" in out["error"]
    assert target.read_text(encoding="utf-8") == "antes"


def test_unreadable_anchor_file(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (env / "x.json").write_text("{", encoding="utf-8")
    run(capsys, "audit", "anchor", "--out", str(env / "ok.json"))
    code, out = run(capsys, "audit", "verify", "--anchor", str(env / "x.json"))
    assert (code, out["status"], out["reason"]) == (5, "invalid", "âncora ilegível")
    code, out = run(capsys, "audit", "verify", "--anchor", str(env / "nada.json"))
    assert (code, out["reason"]) == (5, "âncora ilegível")


def test_malformed_key_is_config_error_and_not_echoed(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "f" * 63
    (env / "a.key").write_text(
        json.dumps({"version": 1, "key": secret, "first_seq": 0}), encoding="utf-8"
    )
    code, out = run(capsys, "audit", "verify")
    assert (code, out["status"]) == (2, "error")
    assert secret not in json.dumps(out)
    code, out = run(capsys, "audit", "anchor", "--out", str(env / "z.json"))
    assert code == 2
    assert not (env / "z.json").exists()


def test_legacy_events_are_reported(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with AuditLog(env / "a.jsonl") as log:
        log.append("r", "antigo", {})
    run(capsys, "audit", "anchor", "--out", str(env / "x.json"))
    code, out = run(capsys, "audit", "verify")
    assert (code, out["events"], out["legacy"], out["mac"]) == (0, 2, 1, "verificado")
