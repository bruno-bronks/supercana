"""Contrato JSON de `biogen kg build|query|export` (Sprint 2)."""

import json
import xml.etree.ElementTree as ET  # nosec B405 - parse do próprio XML gerado
from pathlib import Path

import pytest

from biogen.cli import main
from biogen.ingest.raw_store import RawStore

pytestmark = pytest.mark.contract
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, object]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for k, v in {
        "BIOGEN_RAW_DIR": "raw",
        "BIOGEN_CATALOG_PATH": "c.sqlite",
        "BIOGEN_AUDIT_PATH": "a.jsonl",
        "BIOGEN_KG_PATH": "kg.sqlite",
    }.items():
        monkeypatch.setenv(k, str(tmp_path / v))
    return tmp_path


def test_query_before_build_fails_cleanly(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    code, out = run(capsys, "kg", "query", "--entity", "trait:cellulose")
    assert code == 5
    assert out["status"] == "error"
    assert "FileNotFoundError" in str(out["error"])


def test_build_query_export(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    sha = RawStore(env / "raw").put(
        FIXTURE.read_bytes(), source="openalex", url="https://api.openalex.org/works?search=x"
    )
    assert run(capsys, "ingest", "replay", "--raw", sha)[0] == 0
    code, out = run(capsys, "kg", "build")
    assert code == 0
    assert out == {
        "status": "completed",
        "lexicon_version": "2026-12-11.2",
        "entities": 6,  # 3 publicações + cana, biomassa, celulose
        "evidence": 3,
        "edges": 3,
    }
    code, out = run(
        capsys, "kg", "query", "--entity", "trait:biomass", "--entity", "species:saccharum_spp"
    )
    assert code == 0
    assert out["status"] == "answered"
    assert out["lexicon_version"] == "2026-12-11.2"
    results = out["results"]
    assert isinstance(results, list)
    assert [r["publication"] for r in results] == ["pub:doi:10.9999/synth.0001"]
    assert results[0]["evidence"][0]["verified"] is True
    code, out = run(capsys, "kg", "query", "--entity", "trait:nada")
    assert (code, out["status"]) == (0, "abstained")
    code, out = run(capsys, "kg", "export", "--out", str(env / "o" / "g.json"))
    assert (code, out["format"]) == (0, "json")
    data = json.loads((env / "o" / "g.json").read_text(encoding="utf-8"))
    assert len(data["edges"]) == 3
    code, out = run(capsys, "kg", "export", "--format", "graphml", "--out", str(env / "g.graphml"))
    assert code == 0
    assert out["bytes"] == (env / "g.graphml").stat().st_size
    root = ET.parse(env / "g.graphml").getroot()  # noqa: S314  # nosec B314
    assert root.tag.endswith("graphml")
