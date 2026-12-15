"""INV-28/29 ponta a ponta sem rede: HTTP fake → bruto → validação → inventário → auditoria."""

import json
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from biogen.audit import AuditLog
from biogen.ingest.ena import API_HOST, build_search_url
from biogen.ingest.ena_service import ENA_LIMITS, EnaContext, ingest_ena, replay_ena
from biogen.ingest.http import HttpError, HttpResponse, PreparedRequest, SafeHttpClient, Timing
from biogen.ingest.raw_store import RawStore
from biogen.inventory import Inventory

ROWS = [
    {
        "sample_accession": "SAMN1",
        "tax_id": "193079",
        "scientific_name": "Saccharum hybrid cultivar SP80-3280",
        "cultivar": "SP80-3280",
    },
    {"sample_accession": "BAD", "tax_id": "1"},
    {
        "sample_accession": "SAMN2",
        "tax_id": "62335",
        "scientific_name": "Saccharum spontaneum",
        "cultivar": "missing",
    },
]
BODY = json.dumps(ROWS).encode()


class Transport:
    def __init__(self, resp: HttpResponse) -> None:
        self.resp = resp
        self.reqs: list[PreparedRequest] = []

    def request(self, req: PreparedRequest) -> HttpResponse:
        self.reqs.append(req)
        return self.resp


@pytest.fixture
def stack() -> Iterator[ExitStack]:
    with ExitStack() as st:
        yield st


def setup(
    tmp_path: Path, resp: HttpResponse, stack: ExitStack
) -> tuple[SafeHttpClient, EnaContext, Transport]:
    t = Transport(resp)
    client = SafeHttpClient(
        frozenset({API_HOST}),
        transport=t,
        resolver=lambda _h: ["193.62.193.80"],
        timing=Timing(sleep=lambda _s: None),
        limits=ENA_LIMITS,
    )
    ctx = EnaContext(
        RawStore(tmp_path / "raw"),
        stack.enter_context(Inventory(tmp_path / "inv.sqlite")),
        AuditLog(tmp_path / "audit.jsonl"),
    )
    return client, ctx, t


def test_limits_are_polite_and_bounded() -> None:
    assert ENA_LIMITS.min_interval >= 1.0
    assert ENA_LIMITS.max_bytes == 20_000_000
    assert ENA_LIMITS.max_redirects == 0


def test_end_to_end_and_replay(tmp_path: Path, stack: ExitStack) -> None:
    client, ctx, t = setup(tmp_path, HttpResponse(200, {}, BODY), stack)
    with ctx.audit:
        rep = ingest_ena("sample", client=client, ctx=ctx)
    url = build_search_url("sample")
    assert [r.target for r in t.reqs] == [url.removeprefix(f"https://{API_HOST}")]
    assert t.reqs[0].host == API_HOST
    assert t.reqs[0].max_bytes == 20_000_000
    assert rep == {
        "status": "completed",
        "kind": "sample",
        "harvest_id": 1,
        "raw_sha256": rep["raw_sha256"],
        "inserted": 2,
        "updated": 0,
        "unchanged": 0,
        "quarantined": 1,
    }
    assert ctx.store.get(rep["raw_sha256"]) == BODY
    assert [r["accession"] for r in ctx.inventory.records("sample")] == ["SAMN1", "SAMN2"]
    [hv] = ctx.inventory.harvests()
    assert (hv["url"], hv["status"]) == (url, "completed")
    assert AuditLog.verify(tmp_path / "audit.jsonl") == (True, None)
    events = (tmp_path / "audit.jsonl").read_text("utf-8")
    assert "ingest.ena.completed" in events
    assert "evidence.quarantined" in events

    with AuditLog(tmp_path / "audit.jsonl") as audit2:
        rep2 = replay_ena(
            "sample", rep["raw_sha256"], ctx=EnaContext(ctx.store, ctx.inventory, audit2)
        )
    assert (rep2["inserted"], rep2["unchanged"], rep2["quarantined"]) == (0, 2, 1)
    assert AuditLog.verify(tmp_path / "audit.jsonl") == (True, None)


def test_invalid_body_marks_harvest_failed(tmp_path: Path, stack: ExitStack) -> None:
    client, ctx, _ = setup(tmp_path, HttpResponse(200, {}, b'{"message": "Invalid"}'), stack)
    with ctx.audit:
        rep = ingest_ena("sample", client=client, ctx=ctx)
    assert (rep["status"], rep["quarantined"]) == ("failed", 1)
    assert ctx.inventory.harvests()[0]["status"] == "failed"
    assert ctx.inventory.records() == []


def test_http_error_is_audited_and_nothing_stored(tmp_path: Path, stack: ExitStack) -> None:
    client, ctx, _ = setup(tmp_path, HttpResponse(400, {}, b"bad"), stack)
    with ctx.audit, pytest.raises(HttpError):
        ingest_ena("sample", client=client, ctx=ctx)
    assert ctx.inventory.harvests() == []
    assert not (tmp_path / "raw" / "ena").exists()
    assert "ingest.ena.failed" in (tmp_path / "audit.jsonl").read_text("utf-8")


def test_redirect_is_refused(tmp_path: Path, stack: ExitStack) -> None:
    resp = HttpResponse(302, {"location": "https://docs.google.com/x"}, b"")
    client, ctx, _ = setup(tmp_path, resp, stack)
    with ctx.audit, pytest.raises(HttpError, match="excesso de redirecionamentos"):
        ingest_ena("sample", client=client, ctx=ctx)


def test_oversized_body_is_refused(tmp_path: Path, stack: ExitStack) -> None:
    client, ctx, _ = setup(tmp_path, HttpResponse(200, {}, b"[" + b" " * 20_000_001 + b"]"), stack)
    with ctx.audit, pytest.raises(HttpError, match="tamanho máximo"):
        ingest_ena("sample", client=client, ctx=ctx)
    assert ctx.inventory.harvests() == []
