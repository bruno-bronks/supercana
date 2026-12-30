"""CLI `biogen dataset check|import` (Sprint 14, etapa 2a; INV-74 a INV-76; ADR-0027).

Conjunto sintético pequeno; nenhuma rede.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from biogen import baseline_gate
from biogen.cli import main
from biogen.datasets import slug
from biogen.inventory import Inventory
from biogen.inventory_report import build_report
from tests.unit.test_dataset_import import DOC, DOI, FIB, manifest_for, mapping, table, trait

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
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    folder = tmp_path / "datasets" / slug(DOI)
    folder.mkdir(parents=True)
    (folder / "pheno.csv").write_bytes(table())
    (folder / "README.txt").write_bytes(DOC)
    man = tmp_path / "manifest.json"
    man.write_text(json.dumps(manifest_for(table())), encoding="utf-8")
    assert run(capsys, "dataset", "register", "--manifest", str(man))[0] == 0
    return tmp_path


def write_mapping(env: Path, data: dict[str, Any]) -> str:
    path = env / "mapping.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def events(env: Path, name: str) -> list[dict[str, Any]]:
    lines = (env / "a.jsonl").read_text("utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["event"] == name]


def observations(env: Path) -> list[dict[str, Any]]:
    with Inventory(env / "inv.sqlite") as inv:
        return inv.observations()


def test_check_reports_and_writes_nothing(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    path = write_mapping(env, mapping(traits=[trait(), FIB]))
    code, out = run(capsys, "dataset", "check", "--mapping", path)
    assert (code, out["status"], out["valid"]) == (0, "completed", 4)
    assert out["quarantined"] == {"valor ausente": 1}
    assert len(out["sample"]) == 4
    assert len(out["sample_sha256"]) == 64
    assert {g["tier"] for g in out["groups"]} == {"substituto"}
    assert observations(env) == []
    assert events(env, "dataset.imported") == []


def test_import_requires_the_sample_that_was_shown(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    path = write_mapping(env, mapping(traits=[trait(), FIB]))
    sha = run(capsys, "dataset", "check", "--mapping", path)[1]["sample_sha256"]
    for reviewer, sample, problem in (
        ("humano", "0" * 64, "amostra difere da mostrada pelo check"),
        ("assistente", sha, "exige revisor humano"),
    ):
        code, out = run(capsys, "dataset", "import", "--mapping", path, "--reviewer", reviewer,
                        "--sample-sha256", sample)  # fmt: skip
        assert (code, out["status"]) == (2, "invalid")
        assert problem in out["error"]
    assert observations(env) == []


def test_import_records_audits_and_is_idempotent(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    path = write_mapping(env, mapping(traits=[trait(), FIB]))
    sha = run(capsys, "dataset", "check", "--mapping", path)[1]["sample_sha256"]
    argv = ("dataset", "import", "--mapping", path, "--reviewer", "humano", "--sample-sha256", sha)
    code, out = run(capsys, *argv)
    assert (code, out["status"], out["inserted"], out["valid"]) == (0, "completed", 4, 4)
    assert run(capsys, *argv)[1]["inserted"] == 0
    (first, second) = events(env, "dataset.imported")
    data = first["data"]
    assert (data["inserted"], data["valid"], data["quarantined"]) == (4, 4, {"valor ausente": 1})
    assert len(data["mapping_sha256"]) == 64
    assert len(data["manifest_sha256"]) == 64
    assert [f["name"] for f in data["files"]] == ["pheno.csv", "README.txt"]
    assert second["data"]["inserted"] == 0
    assert len(observations(env)) == 4


def test_invalid_mapping_is_refused(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    path = write_mapping(env, mapping(value_kind="across-env"))
    code, out = run(capsys, "dataset", "check", "--mapping", path)
    assert (code, out["status"]) == (2, "invalid")
    assert "across-env" in out["error"]


def test_import_changes_only_the_right_gate_groups(
    capsys: pytest.CaptureFixture[str], env: Path
) -> None:
    """Integração: o conjunto altera os grupos de TCH e fibra pela prensa, e nenhum outro."""

    def gate() -> dict[tuple[str, ...], int]:
        with Inventory(env / "inv.sqlite") as inv:
            rec = baseline_gate.assess(build_report(inv, []), inv.observations())
        return {
            (g["trait"], g["unit"], g["basis"], g["tissue"], g["method_class"]): g[
                "cultivars_with_phenotype"
            ]
            for g in rec["groups"]
        }

    before = gate()
    path = write_mapping(env, mapping(traits=[trait(), FIB]))
    sha = run(capsys, "dataset", "check", "--mapping", path)[1]["sample_sha256"]
    assert run(capsys, "dataset", "import", "--mapping", path, "--reviewer", "humano",
               "--sample-sha256", sha)[0] == 0  # fmt: skip
    after = gate()
    changed = {g for g in after if after[g] != before.get(g, 0)}
    assert changed == {
        ("trait:cane-yield", "t/ha", "fresh", "stalk", "plot-weighing"),
        ("trait:fiber", "%", "fresh", "stalk", "press-method"),
    }
    assert after[("trait:cane-yield", "t/ha", "fresh", "stalk", "plot-weighing")] == 2
