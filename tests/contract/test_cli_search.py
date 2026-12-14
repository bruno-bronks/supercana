"""Contrato JSON de `biogen search` e `biogen ask` (Sprint 3)."""

import json
from pathlib import Path

import pytest

from biogen.cli import main
from biogen.ingest.raw_store import RawStore
from biogen.kg import Entity, EntityType
from biogen.kg_build import build_graph
from biogen.kg_store import save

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
        "BIOGEN_CACHE_PATH": "cache.sqlite",
    }.items():
        monkeypatch.setenv(k, str(tmp_path / v))
    return tmp_path


@pytest.fixture
def loaded(capsys: pytest.CaptureFixture[str], env: Path) -> Path:
    sha = RawStore(env / "raw").put(
        FIXTURE.read_bytes(), source="openalex", url="https://api.openalex.org/works?search=x"
    )
    assert run(capsys, "ingest", "replay", "--raw", sha)[0] == 0
    assert run(capsys, "kg", "build")[0] == 0
    return env


@pytest.mark.parametrize("mode", ["lexical", "vector", "hybrid"])
def test_search_modes(capsys: pytest.CaptureFixture[str], loaded: Path, mode: str) -> None:
    code, out = run(capsys, "search", "--query", "energy cane biomass", "--mode", mode, "--k", "2")
    assert code == 0
    assert out["status"] == "completed"
    assert out["mode"] == mode
    results = out["results"]
    assert isinstance(results, list)
    assert 1 <= len(results) <= 2
    first = results[0]
    assert set(first) == {"rank", "publication", "openalex_id", "title", "score"}
    assert first["openalex_id"] == "W100000001"
    assert first["rank"] == 1


@pytest.mark.parametrize(
    "argv",
    [("--query", "   "), ("--query", "cane", "--k", "0"), ("--query", "x" * 513)],
)
def test_search_input_errors(
    capsys: pytest.CaptureFixture[str], loaded: Path, argv: tuple[str, ...]
) -> None:
    code, out = run(capsys, "search", *argv)
    assert code == 2
    assert out["status"] == "error"


def test_ask_cache_miss_then_hit_and_no_call(
    capsys: pytest.CaptureFixture[str], loaded: Path
) -> None:
    code, first = run(capsys, "ask", "--query", "energy cane biomass")
    assert code == 0
    assert first["status"] == "answered"
    assert first["cache"] == "miss"
    synthesis = first["synthesis"]
    assert isinstance(synthesis, dict)
    assert synthesis["performed"] is False
    assert "desabilitada" in synthesis["reason"]
    code, second = run(capsys, "ask", "--query", "energy cane biomass")
    assert second["cache"] == "hit"
    assert {k: v for k, v in second.items() if k != "cache"} == {
        k: v for k, v in first.items() if k != "cache"
    }
    code, third = run(capsys, "ask", "--query", "energy cane biomass", "--no-cache")
    assert third["cache"] == "off"
    code, other = run(capsys, "ask", "--query", "energy cane biomass", "--k", "1")
    assert other["cache"] == "miss"  # parâmetro diferente, chave diferente


def test_ask_cache_invalidated_when_graph_changes(
    capsys: pytest.CaptureFixture[str], loaded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(capsys, "ask", "--query", "energy cane")[1]["cache"] == "miss"
    assert run(capsys, "ask", "--query", "energy cane")[1]["cache"] == "hit"
    monkeypatch.setenv("BIOGEN_KG_PATH", str(loaded / "kg2.sqlite"))
    g = build_graph([])
    g.add_entity(Entity("trait:x", EntityType.TRAIT, "x"))
    save(g, loaded / "kg2.sqlite", {})
    assert run(capsys, "ask", "--query", "energy cane")[1]["cache"] == "miss"


def test_ask_abstains_out_of_scope(capsys: pytest.CaptureFixture[str], loaded: Path) -> None:
    code, out = run(capsys, "ask", "--query", "malaria vaccine clinical trial")
    assert code == 0
    assert out["status"] == "abstained"
    assert out["results"] == []


def test_ask_errors(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    code, out = run(capsys, "ask", "--query", "cane")
    assert code == 5
    assert "FileNotFoundError" in str(out["error"])
    code, out = run(capsys, "ask", "--query", "cane", "--depth", "9")
    assert code == 5  # sem grafo: falha de arquivo antes da validação das opções
    assert out["status"] == "error"


def test_ask_bad_options(capsys: pytest.CaptureFixture[str], loaded: Path) -> None:
    for argv in (("--depth", "9"), ("--graph-limit", "0"), ("--k", "99")):
        code, out = run(capsys, "ask", "--query", "cane", *argv)
        assert code == 2
        assert out["status"] == "error"
    code, out = run(capsys, "ask", "--query", "cane", "--depth", "9", "--no-cache")
    assert code == 2
