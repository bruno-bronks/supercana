"""Contrato JSON de `biogen hypotheses check` e `biogen prioritize` (Sprint 6). Sem rede."""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.cli import main
from biogen.ingest.ena import parse_records
from biogen.inventory import Inventory

pytestmark = pytest.mark.contract


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for key, name in (
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    rows = [{"assembly_accession": "GCA_000000001", "tax_id": "1", "cultivar": "SP80-3280"}]
    ok, _ = parse_records("assembly", json.dumps(rows).encode())
    with Inventory(tmp_path / "inv.sqlite") as inv:
        inv.upsert(ok, inv.start_harvest("assembly", "https://x", "a" * 64))
    return tmp_path


def entry(**kw: Any) -> str:
    base = {"id": "H-001", "statement": "s", "class": "hipótese",
            "evidence": ["ena:assembly:GCA_000000001"], "uncertainty": ["metadado≠genótipo"],
            "refutation": "r", "status": "proposed", "reviewer": "none", "notes": ""}  # fmt: skip
    return json.dumps({**base, **kw}, ensure_ascii=False)


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_check_valid_registry(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = env / "h.jsonl"
    f.write_text(entry() + "\n", encoding="utf-8")
    code, out = run(capsys, "hypotheses", "check", "--file", str(f))
    assert code == 0
    assert (out["status"], out["hypotheses"], out["ids"]) == ("valid", 1, ["H-001"])


def test_check_invalid_registry_exit_2(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = env / "h.jsonl"
    f.write_text(entry(status="accepted", reviewer="ia") + "\n", encoding="utf-8")
    code, out = run(capsys, "hypotheses", "check", "--file", str(f))
    assert code == 2
    assert out == {"status": "invalid", "error": "H-001: aceite exige revisor humano"}


def test_check_missing_file_exit_5(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(capsys, "hypotheses", "check", "--file", str(env / "nao.jsonl"))
    assert (code, out["status"]) == (5, "error")


def test_prioritize_writes_outputs_and_audit(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    js, md = env / "p.json", env / "p.md"
    code, out = run(capsys, "prioritize", "--json-out", str(js), "--md-out", str(md))
    assert code == 0
    assert out == {"status": "completed", "json": str(js), "markdown": str(md),
                   "candidates": 1, "stable_top": ["SP803280"]}  # fmt: skip
    rec = json.loads(js.read_text("utf-8"))
    [event] = [json.loads(x) for x in (env / "a.jsonl").read_text("utf-8").splitlines()]
    assert (event["event"], event["run_id"]) == (
        "prioritize.completed",
        f"prioritize-{rec['input_sha256'][:12]}",
    )
    assert event["data"] == {"input_sha256": rec["input_sha256"], "seed": 20261215,
                             "samples": 2000, "stable_top": ["SP803280"]}  # fmt: skip
    assert md.read_text("utf-8").startswith("# Priorização")


def test_prioritize_unwritable_exit_5(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (env / "f").write_text("x", encoding="utf-8")
    code, out = run(capsys, "prioritize", "--json-out", str(env / "f" / "p.json"))
    assert (code, out["status"]) == (5, "error")
    assert not (env / "a.jsonl").exists()
