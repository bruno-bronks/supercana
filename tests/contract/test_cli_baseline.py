"""Contrato JSON de `biogen baseline assess` (Sprint 5). Sem rede; inventário vazio."""

import json
from pathlib import Path

import pytest

from biogen.baseline_gate import NO_TRAIN, PROTOCOL_VERSION
from biogen.cli import main

pytestmark = pytest.mark.contract


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for key, name in (
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    return tmp_path


def test_assess_writes_decision_files_and_audit(
    env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    js, md = env / "out" / "b.json", env / "out" / "b.md"
    code = main(["baseline", "assess", "--json-out", str(js), "--md-out", str(md)])
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert set(out) == {"status", "json", "markdown", "input_sha256", "decision"}
    assert (out["status"], out["decision"]["train"], out["decision"]["outcome"]) == (
        "completed",
        False,
        NO_TRAIN,
    )
    rec = json.loads(js.read_text("utf-8"))
    assert rec["input_sha256"] == out["input_sha256"]
    assert rec["decision"] == out["decision"]
    assert md.read_text("utf-8").startswith("# Decisão de baseline preditivo (protocolo v2)")
    [event] = [json.loads(x) for x in (env / "a.jsonl").read_text("utf-8").splitlines()]
    assert event["run_id"] == f"baseline-{out['input_sha256'][:12]}"
    assert event["event"] == "baseline.assessed"
    assert event["data"] == {
        "input_sha256": out["input_sha256"],
        "protocol": PROTOCOL_VERSION,
        "train": False,
        "outcome": NO_TRAIN,
    }


def test_assess_is_reproducible(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["baseline", "assess", "--json-out", str(env / "b.json"), "--md-out", str(env / "b.md")]
    main(args)
    first = (env / "b.json").read_text("utf-8")
    main(args)
    capsys.readouterr()
    assert (env / "b.json").read_text("utf-8") == first


def test_unwritable_output_is_reported(env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    blocker = env / "file"
    blocker.write_text("x", encoding="utf-8")
    code = main(["baseline", "assess", "--json-out", str(blocker / "b.json"), "--md-out", "x.md"])
    out = json.loads(capsys.readouterr().out)
    assert code == 5
    assert out["status"] == "error"
    assert not (env / "a.jsonl").exists()


def test_subcommand_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as err:
        main(["baseline"])
    assert err.value.code == 2
    capsys.readouterr()
