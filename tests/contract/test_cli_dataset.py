"""CLI `biogen dataset register` (Sprint 14, etapa 1; INV-73; ADR-0026). Dados sintéticos."""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.cli import main
from biogen.datasets import slug
from biogen.inventory import Inventory
from tests.unit.test_datasets import CSV, DID, DOI, manifest

pytestmark = pytest.mark.contract


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for key, name in (
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
        ("BIOGEN_DATASETS_DIR", "datasets"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    return tmp_path


def write(env: Path, data: dict[str, Any], csv: bytes = CSV) -> Path:
    folder = env / "datasets" / slug(DOI)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pheno.csv").write_bytes(csv)
    path = env / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def events(env: Path, name: str) -> list[dict[str, Any]]:
    lines = (env / "a.jsonl").read_text("utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["event"] == name]


def test_register_records_audits_and_is_idempotent(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    path = write(env, manifest())
    code, out = run(capsys, "dataset", "register", "--manifest", str(path))
    assert (code, out["status"], out["id"], out["registered"]) == (0, "completed", DID, True)
    code, out = run(capsys, "dataset", "register", "--manifest", str(path))
    assert (code, out["registered"]) == (0, False)
    with Inventory(env / "inv.sqlite") as inv:
        assert inv.dataset_ids() == {DID}
    (first, second) = events(env, "dataset.registered")
    assert first["data"]["registered"] is True
    assert first["data"]["license"] == "CC0-1.0"
    assert len(first["data"]["manifest_sha256"]) == 64
    assert first["data"]["files"] == [
        {"name": "pheno.csv", "role": "phenotype", "sha256": manifest()["files"][0]["sha256"]}
    ]
    assert second["data"]["registered"] is False


@pytest.mark.parametrize(
    ("data", "csv", "problem"),
    [
        (manifest(license="CC-BY-NC-4.0"), CSV, "license: fora da lista fechada"),
        (manifest(), CSV + b"x", "pheno.csv: tamanho difere do manifesto"),
    ],
)
def test_register_refusals_record_nothing(
    capsys: pytest.CaptureFixture[str], env: Path, data: dict[str, Any], csv: bytes, problem: str
) -> None:
    """INV-73: nada é registrado sem licença da lista fechada e arquivo igual ao do disco."""
    code, out = run(capsys, "dataset", "register", "--manifest", str(write(env, data, csv)))
    assert (code, out["status"]) == (2, "invalid")
    assert problem in out["error"]
    with Inventory(env / "inv.sqlite") as inv:
        assert inv.dataset_ids() == set()
    assert not (env / "a.jsonl").exists() or events(env, "dataset.registered") == []


def test_changed_manifest_for_the_same_id_is_refused(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    assert run(capsys, "dataset", "register", "--manifest", str(write(env, manifest())))[0] == 0
    changed = write(env, manifest(title="outro título"))
    code, out = run(capsys, "dataset", "register", "--manifest", str(changed))
    assert (code, out["status"]) == (2, "invalid")
    assert "já registrado com outro manifesto" in out["error"]


def test_registered_dataset_is_a_valid_publication(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    """Conjunto registrado entra no conjunto de publicações válidas (Etapa A)."""
    row = {"cultivar": "L 01-299", "trait": "trait:cane-yield", "value": 85.2, "unit": "t/ha",
           "basis": "fresh", "environment": "Houma, 2019", "method": "pesagem dos colmos",
           "publication": DID, "locator": "pheno.csv:linha 2",
           "excerpt": "L 01-299,Houma,2019,85.2"}  # fmt: skip
    f = env / "obs.jsonl"
    f.write_text(json.dumps(row) + "\n", encoding="utf-8")
    code, out = run(capsys, "inventory", "observe", "--file", str(f))
    assert (code, out["status"]) == (2, "error")
    assert "publicação inexistente" in out["error"]
    assert run(capsys, "dataset", "register", "--manifest", str(write(env, manifest())))[0] == 0
    code, out = run(capsys, "inventory", "observe", "--file", str(f))
    assert (code, out["status"], out["inserted"]) == (0, "completed", 1)
