"""Saídas exatas do serviço de ingestão: auditoria, relatório e execução no catálogo."""

import json
from pathlib import Path

import pytest

from biogen import __version__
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
from biogen.ingest.openalex import API_HOST, build_search_url, parse_works
from biogen.ingest.raw_store import RawStore
from biogen.ingest.service import IngestContext, ingest_openalex, replay_raw

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"


class T:
    def __init__(self, resp: HttpResponse) -> None:
        self.resp = resp

    def request(self, req: PreparedRequest) -> HttpResponse:
        return self.resp


def client(resp: HttpResponse) -> SafeHttpClient:
    return SafeHttpClient(
        frozenset({API_HOST}),
        transport=T(resp),
        resolver=lambda _h: ["104.20.0.10"],
        timing=Timing(sleep=lambda _s: None),
        limits=HttpLimits(min_interval=0, max_retries=0),
    )


def events(path: Path) -> list[tuple[str, str, dict[str, object]]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        out.append((r["run_id"], r["event"], r["data"]))
    return out


def runs(cat: Catalog) -> list[dict[str, object]]:
    return [dict(r) for r in cat.conn.execute("SELECT * FROM ingest_run ORDER BY id")]


def test_fetch_success_exact(tmp_path: Path) -> None:
    store, apath = RawStore(tmp_path / "raw"), tmp_path / "a.jsonl"
    with Catalog(tmp_path / "c.sqlite") as cat, AuditLog(apath) as audit:
        rep = ingest_openalex(
            "q1",
            5,
            client=client(HttpResponse(200, {}, FIXTURE.read_bytes())),
            ctx=IngestContext(store, cat, audit),
        )
        sha = rep["raw_sha256"]
        assert rep == {
            "status": "completed",
            "run_id": 1,
            "raw_sha256": sha,
            "inserted": 3,
            "duplicates": 1,
            "quarantined": 2,
            "conflicts": 0,
        }
        (run,) = runs(cat)
        assert {
            k: run[k] for k in ("id", "adapter", "query", "raw_sha256", "code_version", "status")
        } == {
            "id": 1,
            "adapter": "openalex",
            "query": "q1",
            "raw_sha256": sha,
            "code_version": __version__,
            "status": "completed",
        }
        assert run["started_at"]
        assert run["finished_at"]
        _, bad = parse_works(FIXTURE.read_bytes())
        assert [(q["run_id"], q["reason"]) for q in cat.quarantined()] == [
            (1, b.reason) for b in bad
        ]
    ev = events(apath)
    assert ev[0] == (
        "ingest-1",
        "ingest.run.started",
        {"adapter": "openalex", "mode": "fetch", "raw_sha256": sha, "query": "q1"},
    )
    assert ev[1:3] == [
        ("ingest-1", "evidence.quarantined", {"reason": b.reason, **b.payload}) for b in bad
    ]
    assert ev[3] == (
        "ingest-1",
        "ingest.run.completed",
        {"inserted": 3, "duplicates": 1, "quarantined": 2, "conflicts": 0},
    )
    assert len(ev) == 4
    assert store.get(sha) == FIXTURE.read_bytes()


def test_replay_defaults_and_mode(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw")
    sha = store.put(
        FIXTURE.read_bytes(), source="openalex", url="https://api.openalex.org/works?search=x"
    )
    apath = tmp_path / "a.jsonl"
    with Catalog(tmp_path / "c.sqlite") as cat, AuditLog(apath) as audit:
        rep = replay_raw(sha, ctx=IngestContext(store, cat, audit))
        assert rep["status"] == "completed"
        assert runs(cat)[0]["query"] == "replay"
    assert events(apath)[0][2] == {
        "adapter": "openalex",
        "mode": "replay",
        "raw_sha256": sha,
        "query": "replay",
    }


def test_parse_failure_exact(tmp_path: Path) -> None:
    apath = tmp_path / "a.jsonl"
    with Catalog(tmp_path / "c.sqlite") as cat, AuditLog(apath) as audit:
        rep = ingest_openalex(
            "q",
            5,
            client=client(HttpResponse(200, {}, b"<html>")),
            ctx=IngestContext(RawStore(tmp_path / "raw"), cat, audit),
        )
        sha = rep["raw_sha256"]
        assert rep == {
            "status": "failed",
            "run_id": 1,
            "raw_sha256": sha,
            "inserted": 0,
            "duplicates": 0,
            "quarantined": 1,
            "conflicts": 0,
        }
        assert runs(cat)[0]["status"] == "failed"
        (q,) = cat.quarantined()
        assert q["reason"] == "resposta inválida: resposta não é JSON UTF-8 válido"
        assert json.loads(q["payload"]) == {"sha": sha}
    ev = events(apath)
    assert [e[1] for e in ev] == ["ingest.run.started", "ingest.run.failed"]
    assert ev[1] == (
        "ingest-1",
        "ingest.run.failed",
        {"reason": "resposta não é JSON UTF-8 válido"},
    )


def test_fetch_error_exact(tmp_path: Path) -> None:
    apath, store = tmp_path / "a.jsonl", RawStore(tmp_path / "raw")
    with (
        Catalog(tmp_path / "c.sqlite") as cat,
        AuditLog(apath) as audit,
        pytest.raises(HttpError) as info,
    ):
        ingest_openalex(
            "q", 5, client=client(HttpResponse(403, {}, b"")), ctx=IngestContext(store, cat, audit)
        )
    (ev,) = events(apath)
    assert ev == (
        "ingest-fetch",
        "ingest.run.failed",
        {"adapter": "openalex", "error": "HttpError", "detail": str(info.value)},
    )
    assert not (tmp_path / "raw" / "openalex").exists() or not any(
        (tmp_path / "raw" / "openalex").glob("*.json")
    )


def test_conflicts_are_counted(tmp_path: Path) -> None:
    def work(wid: str, **kw: object) -> dict[str, object]:
        return {"id": f"https://openalex.org/{wid}", "title": f"t {wid}", **kw}

    first = json.dumps(
        {
            "results": [
                work("W1", doi="https://doi.org/10.1234/a"),
                work("W2", ids={"pmid": "77"}),
            ]
        }
    ).encode()
    second = json.dumps(
        {"results": [work("W3", doi="https://doi.org/10.1234/a", ids={"pmid": "77"})]}
    ).encode()
    store = RawStore(tmp_path / "raw")
    with Catalog(tmp_path / "c.sqlite") as cat, AuditLog(tmp_path / "a.jsonl") as audit:
        ctx = IngestContext(store, cat, audit)
        replay_raw(
            store.put(first, source="openalex", url="https://api.openalex.org/works?search=a"),
            ctx=ctx,
        )
        rep = replay_raw(
            store.put(second, source="openalex", url="https://api.openalex.org/works?search=b"),
            ctx=ctx,
        )
    assert (rep["conflicts"], rep["inserted"], rep["duplicates"]) == (1, 0, 0)


def test_fetch_records_request_url_in_manifest(tmp_path: Path) -> None:
    """O manifesto guarda a URL exata consultada (proveniência, INV-14)."""
    store = RawStore(tmp_path / "raw")
    body = FIXTURE.read_bytes()
    with Catalog(tmp_path / "c.sqlite") as cat, AuditLog(tmp_path / "a.jsonl") as audit:
        ingest_openalex(
            "q1",
            5,
            client=client(HttpResponse(200, {}, body)),
            ctx=IngestContext(store, cat, audit),
        )
    lines = (tmp_path / "raw" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["url"] for x in lines] == [build_search_url("q1", per_page=5)]
