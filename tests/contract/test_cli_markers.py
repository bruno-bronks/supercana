"""CLI `biogen markers check|import` (Sprint 15, etapa 1; INV-78, INV-79, INV-82; ADR-0029).

Painel sintético pequeno; nenhuma rede.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.cli import main
from biogen.datasets import slug
from biogen.inventory import Inventory
from tests.unit.test_markers import DOC, DOI, manifest_for, mapping, matrix

pytestmark = pytest.mark.contract


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Path:
    for key, name in (
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
        ("BIOGEN_DATASETS_DIR", "datasets"),
        ("BIOGEN_MARKERS_DIR", "markers"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    folder = tmp_path / "datasets" / slug(DOI)
    folder.mkdir(parents=True)
    (folder / "geno.csv").write_bytes(matrix())
    (folder / "README.txt").write_bytes(DOC)
    man = tmp_path / "manifest.json"
    man.write_text(json.dumps(manifest_for(matrix())), encoding="utf-8")
    assert run(capsys, "dataset", "register", "--manifest", str(man))[0] == 0
    return tmp_path


def write_mapping(env: Path, data: dict[str, Any]) -> str:
    path = env / "markers.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def events(env: Path, name: str) -> list[dict[str, Any]]:
    lines = (env / "a.jsonl").read_text("utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["event"] == name]


def panels(env: Path) -> list[dict[str, Any]]:
    with Inventory(env / "inv.sqlite") as inv:
        return inv.marker_panels()


def test_check_reports_and_writes_nothing(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    code, out = run(capsys, "markers", "check", "--mapping", write_mapping(env, mapping()))
    assert (code, out["status"]) == (0, "completed")
    assert out["counts"]["markers_after_maf"] == 4
    assert out["dropped"] == {"m2": "frequência do alelo menor", "m3": "faltantes"}
    assert out["qc"]["min_minor_allele_frequency"] == "1/20"
    assert (out["reference"], out["reference_version"], out["ploidy"]) == ("R570", "2.1", 4)
    assert len(out["sample_sha256"]) == 64
    assert panels(env) == []
    assert not (env / "markers").exists()
    assert events(env, "markers.imported") == []


def test_import_requires_the_sample_that_was_shown(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    path = write_mapping(env, mapping())
    sha = run(capsys, "markers", "check", "--mapping", path)[1]["sample_sha256"]
    for reviewer, sample, problem in (
        ("humano", "0" * 64, "amostra difere da mostrada pelo check"),
        ("assistente", sha, "exige revisor humano"),
    ):
        code, out = run(capsys, "markers", "import", "--mapping", path, "--reviewer", reviewer,
                        "--sample-sha256", sample)  # fmt: skip
        assert (code, out["status"]) == (2, "invalid")
        assert problem in out["error"]
    assert panels(env) == []


def test_import_records_audits_and_is_idempotent(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    path = write_mapping(env, mapping())
    sha = run(capsys, "markers", "check", "--mapping", path)[1]["sample_sha256"]
    argv = ("markers", "import", "--mapping", path, "--reviewer", "humano", "--sample-sha256", sha)
    code, out = run(capsys, *argv)
    assert (code, out["status"], out["panel_id"], out["new"]) == (0, "completed", 1, True)
    assert run(capsys, *argv)[1]["new"] is False
    (first, second) = events(env, "markers.imported")
    data = first["data"]
    assert (data["panel_id"], data["new"], data["counts"]["markers_after_maf"]) == (1, True, 4)
    assert len(data["manifest_sha256"]) == 64
    assert len(data["file_sha256"]) == 64
    assert second["data"]["new"] is False
    (panel,) = panels(env)
    stored = env / "markers" / slug(DOI) / f"{panel['matrix_sha256']}.tsv"
    assert stored.is_file()


def test_invalid_mapping_is_refused(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    bad = mapping(ploidy={"value": 6, "excerpt": "Dosage calls assume ploidy 4"})
    code, out = run(capsys, "markers", "check", "--mapping", write_mapping(env, bad))
    assert (code, out["status"]) == (2, "invalid")
    assert "ploidy: o trecho não traz o valor 6" in out["error"]
