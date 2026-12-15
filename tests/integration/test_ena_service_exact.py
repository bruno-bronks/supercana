"""Auditoria e contagens exatas da coleta ENA (lacunas apontadas pela mutação)."""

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

GOOD = [{"sample_accession": "SAMN1", "tax_id": "1"}, {"sample_accession": "X", "tax_id": "1"}]


class Fixed:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def request(self, _req: PreparedRequest) -> HttpResponse:
        return HttpResponse(200, {}, self.body)


@pytest.fixture
def stack() -> Iterator[ExitStack]:
    with ExitStack() as st:
        yield st


def _ctx(tmp_path: Path, stack: ExitStack) -> EnaContext:
    return EnaContext(
        RawStore(tmp_path / "raw"),
        stack.enter_context(Inventory(tmp_path / "inv.sqlite")),
        stack.enter_context(AuditLog(tmp_path / "audit.jsonl")),
    )


def _client(body: bytes) -> SafeHttpClient:
    return SafeHttpClient(
        frozenset({API_HOST}),
        transport=Fixed(body),
        resolver=lambda _h: ["193.62.193.80"],
        timing=Timing(sleep=lambda _s: None),
        limits=ENA_LIMITS,
    )


def _events(tmp_path: Path) -> list[tuple[object, object, object]]:
    lines = (tmp_path / "audit.jsonl").read_text("utf-8").splitlines()
    return [(r["run_id"], r["event"], r["data"]) for r in map(json.loads, lines)]


def test_audit_trail_is_exact_for_fetch_and_replay(tmp_path: Path, stack: ExitStack) -> None:
    ctx = _ctx(tmp_path, stack)
    rep = ingest_ena("sample", client=_client(json.dumps(GOOD).encode()), ctx=ctx)
    sha = rep["raw_sha256"]
    replay_ena("sample", sha, ctx=ctx)
    counts1 = {"inserted": 1, "updated": 0, "unchanged": 0, "quarantined": 1}
    counts2 = {"inserted": 0, "updated": 0, "unchanged": 1, "quarantined": 1}
    q = {"reason": "accession inválida", "kind": "sample", "accession": "X"}
    assert _events(tmp_path) == [
        ("ena-1", "ingest.ena.started", {"kind": "sample", "mode": "fetch", "raw_sha256": sha}),
        ("ena-1", "evidence.quarantined", q),
        ("ena-1", "ingest.ena.completed", counts1),
        ("ena-2", "ingest.ena.started", {"kind": "sample", "mode": "replay", "raw_sha256": sha}),
        ("ena-2", "evidence.quarantined", q),
        ("ena-2", "ingest.ena.completed", counts2),
    ]


def test_failed_parse_is_exact(tmp_path: Path, stack: ExitStack) -> None:
    ctx = _ctx(tmp_path, stack)
    rep = ingest_ena("sample", client=_client(b"{}"), ctx=ctx)
    sha = rep["raw_sha256"]
    reason = "estrutura inesperada: a resposta não é uma lista"
    assert rep == {
        "status": "failed",
        "kind": "sample",
        "harvest_id": 1,
        "raw_sha256": sha,
        "inserted": 0,
        "updated": 0,
        "unchanged": 0,
        "quarantined": 1,
    }
    assert ctx.inventory.harvests()[0]["counts"] == {"quarantined": 1}
    assert ctx.inventory.quarantined() == [
        {"harvest_id": 1, "reason": f"resposta inválida: {reason}", "payload": {"sha": sha}}
    ]
    assert _events(tmp_path)[1:] == [("ena-1", "ingest.ena.failed", {"reason": reason})]


class Status:
    def __init__(self, code: int) -> None:
        self.code = code

    def request(self, _req: PreparedRequest) -> HttpResponse:
        return HttpResponse(self.code, {}, b"bad")


def test_fetch_failure_audit_is_exact(tmp_path: Path, stack: ExitStack) -> None:
    ctx = _ctx(tmp_path, stack)
    client = SafeHttpClient(
        frozenset({API_HOST}),
        transport=Status(400),
        resolver=lambda _h: ["193.62.193.80"],
        timing=Timing(sleep=lambda _s: None),
        limits=ENA_LIMITS,
    )
    with pytest.raises(HttpError) as err:
        ingest_ena("sample", client=client, ctx=ctx)
    assert _events(tmp_path) == [
        (
            "ena-fetch",
            "ingest.ena.failed",
            {"kind": "sample", "error": "HttpError", "detail": str(err.value)},
        )
    ]
    assert str(err.value)


def test_raw_manifest_records_search_url(tmp_path: Path, stack: ExitStack) -> None:
    ctx = _ctx(tmp_path, stack)
    rep = ingest_ena("sample", client=_client(json.dumps(GOOD).encode()), ctx=ctx)
    lines = (tmp_path / "raw" / "manifest.jsonl").read_text("utf-8").splitlines()
    entry = json.loads(lines[-1])
    assert (entry["sha256"], entry["source"], entry["url"]) == (
        rep["raw_sha256"],
        "ena",
        build_search_url("sample"),
    )
