"""Contrato JSON de `biogen partner template|check` (Sprint 9). Sem rede."""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.cli import main
from tests.unit.test_partner import ROW, csv_of

pytestmark = pytest.mark.contract


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BIOGEN_AUDIT_PATH", str(tmp_path / "var" / "a.jsonl"))
    monkeypatch.setenv("BIOGEN_INVENTORY_PATH", str(tmp_path / "var" / "i.sqlite"))
    monkeypatch.delenv("BIOGEN_AUDIT_KEY_PATH", raising=False)
    return tmp_path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_template_never_overwrites(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = env / "sub" / "modelo.csv"
    assert run(capsys, "partner", "template", "--out", str(out))[0] == 0
    before = out.read_bytes()
    assert before.startswith(b"cultivar,trait,value")
    assert b"\r" not in before
    code, body = run(capsys, "partner", "template", "--out", str(out))
    assert (code, body["status"]) == (5, "error")
    assert out.read_bytes() == before


def test_check_valid_does_not_store_or_leak(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = env / "dados.csv"
    f.write_bytes(csv_of({**ROW, "site": "LocalSigiloso"}))
    code, body = run(capsys, "partner", "check", str(f))
    assert (code, body["status"]) == (0, "valid")
    assert body["groups"][0]["cultivars_with_genotype"] is None
    assert not (env / "var" / "i.sqlite").exists()
    trail = (env / "var" / "a.jsonl").read_text(encoding="utf-8")
    assert "partner.checked" in trail
    assert "LocalSigiloso" not in trail
    assert "RB867515" not in trail


def test_check_reads_genotype_from_inventory(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from biogen.inventory import Inventory  # noqa: PLC0415

    (env / "var").mkdir(exist_ok=True)
    Inventory(env / "var" / "i.sqlite").close()
    f = env / "dados.csv"
    f.write_bytes(csv_of(ROW))
    assert run(capsys, "partner", "check", str(f))[1]["groups"][0]["cultivars_with_genotype"] == 0


def test_check_invalid_and_unreadable(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = env / "dados.csv"
    f.write_bytes(csv_of({**ROW, "basis": "x"}))
    code, body = run(capsys, "partner", "check", str(f))
    assert (code, body["status"]) == (5, "invalid")
    assert body["problems"] == [{"line": 2, "column": "basis", "problem": "opção inválida"}]
    f.write_bytes(b"")
    code, body = run(capsys, "partner", "check", str(f))
    assert (code, body) == (5, {"status": "error", "error": "arquivo vazio"})
    code, body = run(capsys, "partner", "check", str(env / "nada.csv"))
    assert (code, body["status"]) == (5, "error")
