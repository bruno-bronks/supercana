"""CLI `biogen markers check|import|link` (Sprint 15; INV-78 a INV-80, INV-82; ADR-0029, 0030).

Painel sintético pequeno; nenhuma rede.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen.cli import main
from biogen.datasets import slug
from biogen.inventory import Inventory
from tests.unit.test_identity_links import NOTES, line
from tests.unit.test_markers import DOC, DOI, manifest_for, mapping, matrix

OBS_DOI = "10.1000/ensaio.2"
OBS = f"dataset:doi:{OBS_DOI}"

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
        ("BIOGEN_RAW_DIR", "raw"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    folder = tmp_path / "datasets" / slug(DOI)
    folder.mkdir(parents=True)
    (folder / "geno.csv").write_bytes(matrix())
    (folder / "README.txt").write_bytes(DOC)
    (folder / "notes.txt").write_bytes(NOTES)
    man = tmp_path / "manifest.json"
    man.write_text(json.dumps(manifest_for(matrix(), extra=[("notes.txt", NOTES)])), "utf-8")
    assert run(capsys, "dataset", "register", "--manifest", str(man))[0] == 0
    # fonte de observação: outro conjunto registrado, só com documentação
    obs = tmp_path / "datasets" / slug(OBS_DOI)
    obs.mkdir()
    (obs / "geno.csv").write_bytes(matrix())
    (obs / "README.txt").write_bytes(DOC)
    second = {**manifest_for(matrix()), "id": OBS, "landing_url": "https://zenodo.org/records/3"}
    man.write_text(json.dumps(second), encoding="utf-8")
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


def imported(capsys: pytest.CaptureFixture[str], env: Path) -> str:
    path = write_mapping(env, mapping())
    out = run(capsys, "markers", "check", "--mapping", path)[1]
    argv = ("--mapping", path, "--reviewer", "humano", "--sample-sha256", out["sample_sha256"])
    assert run(capsys, "markers", "import", *argv)[0] == 0
    return str(out["matrix_sha256"])


def write_links(env: Path, *rows: dict[str, Any]) -> str:
    path = env / "links.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return str(path)


def test_link_records_audits_and_is_idempotent(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    """INV-80 e INV-82: lote válido gravado uma vez, com auditoria."""
    sha = imported(capsys, env)
    path = write_links(env, line(sha, source=OBS))
    code, out = run(capsys, "markers", "link", "--file", path)
    assert (code, out["status"], out["links"], out["inserted"]) == (0, "completed", 1, 1)
    assert run(capsys, "markers", "link", "--file", path)[1]["inserted"] == 0
    first, second = events(env, "markers.linked")
    assert first["data"]["keys"] == [[OBS, "L01299", sha]]
    assert len(first["data"]["file_sha256"]) == 64
    assert second["data"]["inserted"] == 0


def test_link_batch_is_atomic(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    """Uma linha ruim e nada é gravado, nem a linha boa."""
    sha = imported(capsys, env)
    good = line(sha, source=OBS)
    bad = line(sha, source=OBS, cultivar="HoCP 96-540", sample="HoCP 96-540")
    code, out = run(capsys, "markers", "link", "--file", write_links(env, good, bad))
    assert (code, out["status"]) == (2, "invalid")
    assert {"line": 2, "field": "excerpt", "problem": "cultivar não aparece no trecho"} in out[
        "problems"
    ]
    with Inventory(env / "inv.sqlite") as inv:
        assert inv.identity_links() == []
    assert events(env, "markers.linked") == []


def test_link_file_must_exist(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    code, out = run(capsys, "markers", "link", "--file", str(env / "nada.jsonl"))
    assert (code, out["status"]) == (2, "invalid")
    assert "arquivo ausente" in out["error"]


def test_baseline_assess_reads_panels_and_links(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    """Integração: o `baseline assess` recebe o painel importado e o vínculo gravado (v5)."""
    sha = imported(capsys, env)
    path = write_links(env, line(sha, source=OBS))
    assert run(capsys, "markers", "link", "--file", path)[0] == 0
    js, md = env / "out" / "b.json", env / "out" / "b.md"
    assert run(capsys, "baseline", "assess", "--json-out", str(js), "--md-out", str(md))[0] == 0
    rec = json.loads(js.read_text("utf-8"))
    assert rec["protocol"]["version"] == "5"
    assert (rec["inputs"]["marker_panels"], rec["inputs"]["identity_links"]) == (1, 1)
    assert rec["inputs"]["marker_cultivars"] == 5
