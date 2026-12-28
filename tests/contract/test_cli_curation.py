"""Contrato JSON de `biogen curation` (Sprint 10). Sem rede: transporte e DNS falsos."""

import hashlib
import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

import biogen.cli_curation as cc
from biogen import baseline_gate
from biogen.cli import main
from biogen.ingest import europepmc as ep
from biogen.ingest.http import (
    HttpLimits,
    HttpResponse,
    PinnedTransport,
    PreparedRequest,
    SafeHttpClient,
    Timing,
)
from biogen.ingest.openalex import API_HOST as OPENALEX
from biogen.inventory import Inventory

pytestmark = pytest.mark.contract

DOI = "10.1000/cana"
PUB = f"pub:doi:{DOI}"
XML = (
    b'<?xml version="1.0" encoding="UTF-8"?><article><body>'
    b"<p>The trial was rainfed at Campos, harvested in 2019 at 12 months, plant cane, "
    b"with four replicates (trial E1).</p>"
    b"<table-wrap><caption><p>Dry matter yield (t ha-1)</p></caption>"
    b"<table><tr><td>RB867515</td><td>45.3</td></tr></table></table-wrap>"
    b"</body></article>"
)
SHA = hashlib.sha256(XML).hexdigest()
HIT = {"pmcid": "PMC1", "doi": DOI, "title": "Dry matter", "pubYear": "2020",
       "isOpenAccess": "Y", "inEPMC": "Y", "license": "cc by"}  # fmt: skip
WORK = {"id": "https://openalex.org/W9", "doi": f"https://doi.org/{DOI}",
        "title": "Dry matter of sugarcane cultivars", "publication_year": 2020}  # fmt: skip
ROW: dict[str, Any] = {
    "cultivar": "RB867515", "trait": "trait:biomass", "value": 45.3, "unit": "t/ha",
    "basis": "dry", "environment": "Campos", "method": "dry matter yield", "publication": PUB,
    "locator": "Table 1", "excerpt": "RB867515 | 45.3", "unit_excerpt": "Dry matter yield (t ha-1)",
    "cycle": 1, "age_months": 12, "irrigation": "no", "site": "Campos", "year": 2019,
    "replicates": 4, "trial": "E1",
    "context_excerpt": "rainfed at Campos, harvested in 2019 at 12 months, plant cane, "
    "with four replicates (trial E1)",
    "source_sha256": SHA, "drafted_by": "assistant",
    "method_class": "plot-harvest", "tissue": "aboveground",  # esquema v2 (Sprint 12)
}  # fmt: skip


ERR: list[str] = []


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    captured = capsys.readouterr()
    ERR[:] = [captured.err]
    return code, json.loads(captured.out)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for key, name in (
        ("BIOGEN_RAW_DIR", "raw"),
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    monkeypatch.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "true")
    return tmp_path


class Fake:
    def __init__(self, hit: dict[str, Any], xml: bytes) -> None:
        self.hit, self.xml = hit, xml
        self.seen: list[tuple[str, str, str]] = []

    def request(self, req: PreparedRequest) -> HttpResponse:
        path = urlsplit(req.target).path
        self.seen.append((req.host, path, req.headers["Accept"]))
        if req.host == OPENALEX:
            return HttpResponse(200, {}, json.dumps({"results": [WORK]}).encode())
        assert (req.host, path.startswith(ep.REST_PATH + "/")) == (ep.API_HOST, True)
        if path.endswith("/fullTextXML"):
            return HttpResponse(200, {}, self.xml)
        query = parse_qs(urlsplit(req.target).query)["query"][0]
        results = [self.hit] if DOI in query or "OPEN_ACCESS" in query else []
        return HttpResponse(200, {}, json.dumps({"resultList": {"result": results}}).encode())


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Fake:
    fake_transport = Fake(HIT, XML)
    real = SafeHttpClient

    def factory(
        hosts: frozenset[str], *, limits: HttpLimits | None = None, transport: object = None
    ) -> SafeHttpClient:
        assert hosts <= {ep.API_HOST, OPENALEX}
        assert isinstance(transport, PinnedTransport)  # contexto TLS montado pelo CLI
        return real(hosts, transport=fake_transport, resolver=lambda _h: ["193.62.193.80"],
                    timing=Timing(sleep=lambda _s: None), limits=limits)  # fmt: skip

    monkeypatch.setattr(cc, "SafeHttpClient", factory)
    return fake_transport


def draft(env: Path, *rows: dict[str, Any]) -> Path:
    f = env / "draft.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return f


def test_network_commands_are_denied_when_disabled(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, env: Path
) -> None:
    monkeypatch.delenv("BIOGEN_INGEST_NETWORK_ENABLED")
    assert run(capsys, "curation", "search", "--query", "cane")[0] == 4
    assert run(capsys, "curation", "fetch", "--doi", DOI)[0] == 4


def test_search_lists_candidates(capsys: pytest.CaptureFixture[str], env: Path, fake: Fake) -> None:
    code, out = run(capsys, "curation", "search", "--query", "sugarcane dry matter")
    assert code == 0
    assert out["eligible"] == 1
    assert out["results"][0]["pmcid"] == "PMC1"
    assert "curation.searched" in (env / "a.jsonl").read_text("utf-8")


def test_fetch_then_text_check_and_refusals(
    capsys: pytest.CaptureFixture[str], env: Path, fake: Fake
) -> None:
    code, out = run(capsys, "curation", "fetch", "--doi", f"https://doi.org/{DOI}")
    assert (code, out["status"], out["publication"], out["raw_sha256"]) == (
        0,
        "completed",
        PUB,
        SHA,
    )
    assert (out["new"], out["pmcid"], out["license"]) == (True, "PMC1", "cc by")
    assert (
        "www.ebi.ac.uk",
        "/europepmc/webservices/rest/PMC1/fullTextXML",
        "application/xml",
    ) in fake.seen
    assert run(capsys, "curation", "fetch", "--doi", DOI)[1]["new"] is False
    with Inventory(env / "inv.sqlite") as inv:
        assert inv.sources()[SHA]["publication"] == PUB

    out_file = env / "t" / "text.txt"
    code, out = run(capsys, "curation", "text", "--doi", DOI, "--out", str(out_file))
    assert (code, out["lines"]) == (0, 3)
    assert "RB867515 | 45.3" in out_file.read_text("utf-8")
    assert run(capsys, "curation", "text", "--doi", DOI, "--out", str(out_file))[0] == 5
    assert (
        run(capsys, "curation", "text", "--doi", "10.1000/outro", "--out", str(env / "x"))[0] == 5
    )

    code, out = run(capsys, "curation", "check", str(draft(env, ROW)))
    assert (code, out["status"], out["valid_rows"]) == (0, "valid", 1)
    code, out = run(capsys, "curation", "check", str(draft(env, {**ROW, "value": 45.0})))
    assert (code, out["status"]) == (5, "invalid")
    assert out["problems"] == [
        {"line": 1, "field": "value", "problem": "valor não aparece no trecho"}
    ]


def test_ineligible_and_hostile_sources_are_not_stored(
    capsys: pytest.CaptureFixture[str], env: Path, fake: Fake
) -> None:
    fake.hit = {**HIT, "license": None}
    code, out = run(capsys, "curation", "fetch", "--doi", DOI)
    assert (code, out["status"]) == (5, "ineligible")
    fake.hit = HIT
    fake.xml = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>'
    code, out = run(capsys, "curation", "fetch", "--doi", DOI)
    assert (code, out["status"]) == (2, "error")
    assert not (env / "raw" / "europepmc").exists()
    with Inventory(env / "inv.sqlite") as inv:
        assert inv.sources() == {}


def test_review_requires_an_interactive_terminal(
    capsys: pytest.CaptureFixture[str], env: Path, fake: Fake
) -> None:
    run(capsys, "curation", "fetch", "--doi", DOI)
    code, out = run(capsys, "curation", "review", str(draft(env, ROW)), "--reviewer", "BB")
    assert (code, out["status"]) == (3, "denied")
    assert run(capsys, "curation", "review", str(draft(env, ROW)), "--reviewer", " ")[0] == 2
    with Inventory(env / "inv.sqlite") as inv:
        assert inv.observations() == []


def test_review_confirms_and_the_gate_sees_the_context(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    env: Path,
    fake: Fake,
) -> None:
    run(capsys, "curation", "fetch", "--doi", DOI)
    monkeypatch.setattr(cc, "interactive", lambda: True)
    monkeypatch.setattr("sys.stdin", io.StringIO("s\n"))
    code, out = run(capsys, "curation", "review", str(draft(env, ROW)), "--reviewer", "BB")
    assert code == 0
    assert (out["confirmed"], out["inserted"], out["already_recorded"]) == (1, 1, 0)
    assert "Confirmar esta medida?" in ERR[0]
    assert "RB867515 | 45.3" in ERR[0]
    with Inventory(env / "inv.sqlite") as inv:
        (obs,) = inv.observations()
    assert (obs["trial"], obs["reviewer"], obs["drafted_by"], obs["verified"]) == (
        "E1",
        "BB",
        "assistant",
        True,
    )
    assert all(obs[f] not in (None, "") for f in baseline_gate.CONTEXT_FIELDS)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    code, out = run(capsys, "curation", "review", str(draft(env, ROW)), "--reviewer", "BB")
    assert (code, out["already_recorded"], out["inserted"]) == (0, 1, 0)
    assert "curation.reviewed" in (env / "a.jsonl").read_text("utf-8")


def test_review_refuses_an_invalid_draft(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, env: Path, fake: Fake
) -> None:
    run(capsys, "curation", "fetch", "--doi", DOI)
    monkeypatch.setattr(cc, "interactive", lambda: True)
    code, out = run(capsys, "curation", "review", str(draft(env, {**ROW, "excerpt": "x" * 20})),
                    "--reviewer", "BB")  # fmt: skip
    assert (code, out["status"]) == (5, "invalid")
