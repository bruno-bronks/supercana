"""Contrato JSON da CLI do inventário (Sprint 4). Sem rede: transporte e DNS falsos."""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import biogen.cli as cli_mod
from biogen.cli import main
from biogen.ingest import ena
from biogen.ingest.http import HttpLimits, HttpResponse, PreparedRequest, SafeHttpClient, Timing
from biogen.ingest.raw_store import RawStore

pytestmark = pytest.mark.contract

ROWS: dict[str, list[dict[str, str]]] = {
    "taxon": [{"tax_id": "4546", "scientific_name": "Saccharum", "rank": "genus"}],
    "study": [{"study_accession": "PRJNA1", "tax_id": "4546", "study_title": "t"}],
    "sample": [
        {"sample_accession": "SAMN1", "tax_id": "1", "cultivar": "SP80-3280"},
        {"sample_accession": "BAD", "tax_id": "1"},
    ],
    "read_run": [
        {
            "run_accession": "SRR1",
            "tax_id": "1",
            "cultivar": "SP80-3280",
            "library_strategy": "WGS",
            "library_source": "GENOMIC",
        }
    ],
    "assembly": [],
}
OBS = {
    "cultivar": "SP80-3280",
    "trait": "trait:fiber",
    "value": 12.5,
    "unit": "%",
    "basis": "dry",
    "environment": "e",
    "method": "m",
    "publication": "pub:openalex:W1",
    "locator": "Tab. 1",
    "excerpt": "sintético",
}


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, object]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for key, name in (
        ("BIOGEN_RAW_DIR", "raw"),
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    return tmp_path


@pytest.fixture
def fake_ena(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    class Fake:
        def request(self, req: PreparedRequest) -> HttpResponse:
            assert req.host == ena.API_HOST
            kind = parse_qs(urlsplit(req.target).query)["result"][0]
            seen.append(kind)
            return HttpResponse(200, {}, json.dumps(ROWS[kind]).encode())

    real = SafeHttpClient

    def factory(hosts: frozenset[str], *, limits: HttpLimits | None = None) -> SafeHttpClient:
        assert hosts == frozenset({ena.API_HOST})
        return real(
            hosts,
            transport=Fake(),
            resolver=lambda _h: ["193.62.193.80"],
            timing=Timing(sleep=lambda _s: None),
            limits=limits,
        )

    monkeypatch.setattr(cli_mod, "SafeHttpClient", factory)
    monkeypatch.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "true")
    return seen


def test_ena_denied_when_network_disabled(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, env: Path
) -> None:
    monkeypatch.delenv("BIOGEN_INGEST_NETWORK_ENABLED", raising=False)
    code, out = run(capsys, "ingest", "ena", "--kind", "sample")
    assert (code, out["status"]) == (4, "denied")


def test_ena_all_kinds_then_stats_and_replay(
    capsys: pytest.CaptureFixture[str], env: Path, fake_ena: list[str]
) -> None:
    code, out = run(capsys, "ingest", "ena", "--kind", "all")
    assert code == 0
    assert fake_ena == list(ena.KINDS)
    harvests = out["harvests"]
    assert isinstance(harvests, list)
    assert [h["kind"] for h in harvests] == list(ena.KINDS)
    assert [h["quarantined"] for h in harvests] == [0, 0, 1, 0, 0]
    code, out = run(capsys, "inventory", "stats")
    assert code == 0
    assert out == {
        "status": "completed",
        "records": {"read_run": 1, "sample": 1, "study": 1, "taxon": 1},
        "quarantined": 1,
        "observations": 0,
    }
    sha = harvests[2]["raw_sha256"]
    code, out = run(capsys, "ingest", "ena-replay", "--kind", "sample", "--raw", sha)
    assert code == 0
    assert out["harvests"][0]["unchanged"] == 1  # type: ignore[index]


def test_ena_replay_unknown_raw_fails(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    code, out = run(capsys, "ingest", "ena-replay", "--kind", "sample", "--raw", "c" * 64)
    assert (code, out["status"]) == (5, "error")


def test_ena_replay_bad_body_reports_failure(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    sha = RawStore(env / "raw").put(b"{}", source="ena", url="https://x")
    code, out = run(capsys, "ingest", "ena-replay", "--kind", "sample", "--raw", sha)
    assert (code, out["status"]) == (5, "failed")


def _catalog_with_w1(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    body = {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "title": "Fiber of SP80-3280 sugarcane",
                "publication_year": 2010,
            }
        ]
    }
    sha = RawStore(env / "raw").put(json.dumps(body).encode(), source="openalex", url="https://x")
    assert run(capsys, "ingest", "replay", "--raw", sha)[0] == 0


def test_observe_and_report(
    capsys: pytest.CaptureFixture[str], env: Path, fake_ena: list[str]
) -> None:
    run(capsys, "ingest", "ena", "--kind", "all")
    _catalog_with_w1(capsys, env)
    f = env / "obs.jsonl"
    f.write_text(json.dumps(OBS) + "\n", encoding="utf-8")
    code, out = run(capsys, "inventory", "observe", "--file", str(f))
    assert (code, out) == (0, {"status": "completed", "read": 1, "inserted": 1})
    jo, mo = env / "r" / "rep.json", env / "d" / "rep.md"
    code, out = run(capsys, "inventory", "report", "--json-out", str(jo), "--md-out", str(mo))
    assert code == 0
    assert out["decision"] == {
        "comparable_pairs": 1,
        "baseline_eligible": True,
        "reason": json.loads(jo.read_text("utf-8"))["decision"]["reason"],
    }
    rep = json.loads(jo.read_text("utf-8"))
    assert rep["cultivars"]["SP803280"]["comparable"] == [
        {"trait": "trait:fiber", "unit": "%", "basis": "dry"}
    ]
    assert [x["publication"] for x in rep["cultivars"]["SP803280"]["literature"]] == [
        "pub:openalex:W1"
    ]
    assert "## 6. Decisão para o baseline" in mo.read_text("utf-8")


def test_observe_rejects_invalid_batch(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    f = env / "obs.jsonl"
    f.write_text(json.dumps(OBS) + "\n", encoding="utf-8")  # catálogo vazio
    code, out = run(capsys, "inventory", "observe", "--file", str(f))
    assert (code, out) == (
        2,
        {"status": "error", "error": "linha 1: publicação inexistente no catálogo"},
    )


def test_observe_missing_file_fails(capsys: pytest.CaptureFixture[str], env: Path) -> None:
    code, out = run(capsys, "inventory", "observe", "--file", str(env / "nada.jsonl"))
    assert (code, out["status"]) == (5, "error")
