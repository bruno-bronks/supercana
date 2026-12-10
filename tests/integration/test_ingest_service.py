"""RF01 ponta a ponta sem rede: HTTP fake → raw → parser → catálogo → auditoria."""

from pathlib import Path

import pytest

from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.ingest.http import (
    HttpError,
    HttpLimits,
    HttpResponse,
    PreparedRequest,
    SafeHttpClient,
    Timing,
)
from biogen.ingest.openalex import API_HOST
from biogen.ingest.raw_store import RawStore
from biogen.ingest.service import IngestContext, ingest_openalex, replay_raw

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"


class Transport:
    def __init__(self, resp: HttpResponse) -> None:
        self.resp = resp
        self.targets: list[str] = []

    def request(self, req: PreparedRequest) -> HttpResponse:
        self.targets.append(req.target)
        return self.resp


def setup(tmp_path: Path, resp: HttpResponse) -> tuple[SafeHttpClient, IngestContext, Transport]:
    t = Transport(resp)
    client = SafeHttpClient(
        frozenset({API_HOST}),
        transport=t,
        resolver=lambda _h: ["104.20.0.10"],
        timing=Timing(sleep=lambda _s: None),
        limits=HttpLimits(min_interval=0),
    )
    ctx = IngestContext(
        RawStore(tmp_path / "raw"),
        Catalog(tmp_path / "c.sqlite"),
        AuditLog(tmp_path / "audit.jsonl"),
    )
    return client, ctx, t


def test_end_to_end_with_fixture(tmp_path: Path) -> None:
    client, ctx, t = setup(tmp_path, HttpResponse(200, {}, FIXTURE.read_bytes()))
    with ctx.audit:
        rep = ingest_openalex("cana energia", 25, client=client, ctx=ctx)
    assert t.targets == ["/works?search=cana+energia&per_page=25"]
    assert rep["inserted"] == 3
    assert rep["duplicates"] == 1
    assert rep["quarantined"] == 2
    assert rep["status"] == "completed"
    assert ctx.store.get(rep["raw_sha256"]) == FIXTURE.read_bytes()
    assert AuditLog.verify(tmp_path / "audit.jsonl") == (True, None)
    events = (tmp_path / "audit.jsonl").read_text("utf-8")
    assert "ingest.run.completed" in events
    assert "evidence.quarantined" in events

    # replay a partir do raw: reprodutível e idempotente, sem rede
    with AuditLog(tmp_path / "audit.jsonl") as audit2:
        rep2 = replay_raw(
            rep["raw_sha256"],
            ctx=IngestContext(ctx.store, ctx.catalog, audit2),
            query="cana energia",
        )
    assert rep2["inserted"] == 0
    assert rep2["duplicates"] == 4
    assert len(t.targets) == 1
    assert AuditLog.verify(tmp_path / "audit.jsonl") == (True, None)
    ctx.catalog.close()


def test_malformed_response_marks_run_failed(tmp_path: Path) -> None:
    client, ctx, _ = setup(tmp_path, HttpResponse(200, {}, b"<html>"))
    with ctx.audit:
        rep = ingest_openalex("x", 5, client=client, ctx=ctx)
    assert rep["status"] == "failed"
    assert ctx.catalog.stats() == {"publications": 0, "quarantined": 1, "runs": 1}
    ctx.catalog.close()


def test_http_error_audited_and_raised(tmp_path: Path) -> None:
    client, ctx, _ = setup(tmp_path, HttpResponse(403, {}, b""))
    with ctx.audit, pytest.raises(HttpError):
        ingest_openalex("x", 5, client=client, ctx=ctx)
    assert "ingest.run.failed" in (tmp_path / "audit.jsonl").read_text("utf-8")
    assert ctx.catalog.stats()["runs"] == 0
    ctx.catalog.close()
