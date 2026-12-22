"""Orquestração da ingestão: busca → raw imutável → parse → catálogo → auditoria."""

from dataclasses import dataclass
from typing import Any

from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.ingest.http import HttpError, SafeHttpClient
from biogen.ingest.openalex import ParseError, QuarantinedRecord, build_search_url, parse_works
from biogen.ingest.raw_store import RawStore
from biogen.policy import PolicyViolation

SOURCE = "openalex"
_OUTCOME_KEY = {"inserted": "inserted", "duplicate": "duplicates", "conflict": "conflicts"}


@dataclass(frozen=True, slots=True)
class IngestContext:
    store: RawStore
    catalog: Catalog
    audit: AuditLog


def _process(body: bytes, sha: str, query: str, ctx: IngestContext, mode: str) -> dict[str, Any]:
    catalog, audit = ctx.catalog, ctx.audit
    run_id = catalog.start_run(SOURCE, query, raw_sha256=sha)
    tag = f"ingest-{run_id}"
    audit.append(
        tag,
        "ingest.run.started",
        {"adapter": SOURCE, "mode": mode, "raw_sha256": sha, "query": query},
    )
    counts = {"inserted": 0, "duplicates": 0, "quarantined": 0, "conflicts": 0}
    try:
        records, rejected = parse_works(body)
    except ParseError as exc:
        catalog.quarantine(run_id, QuarantinedRecord(f"resposta inválida: {exc}", {"sha": sha}))
        catalog.finish_run(run_id, "failed")
        audit.append(tag, "ingest.run.failed", {"reason": str(exc)})
        return {"status": "failed", "run_id": run_id, "raw_sha256": sha, **counts, "quarantined": 1}
    for rec in records:
        counts[_OUTCOME_KEY[catalog.upsert(rec, run_id)]] += 1
    for q in rejected:
        catalog.quarantine(run_id, q)
        audit.append(tag, "evidence.quarantined", {"reason": q.reason, **q.payload})
    counts["quarantined"] = len(rejected)
    catalog.finish_run(run_id, "completed")
    audit.append(tag, "ingest.run.completed", counts)
    return {"status": "completed", "run_id": run_id, "raw_sha256": sha, **counts}


def ingest_openalex(
    query: str, per_page: int, *, client: SafeHttpClient, ctx: IngestContext
) -> dict[str, Any]:
    return ingest_openalex_url(build_search_url(query, per_page=per_page), query, client, ctx)


def ingest_openalex_url(
    url: str, query: str, client: SafeHttpClient, ctx: IngestContext
) -> dict[str, Any]:
    """Coleta uma URL da OpenAlex já montada por `openalex.build_*_url`."""
    try:
        resp = client.get(url)
    except (HttpError, PolicyViolation, OSError) as exc:
        ctx.audit.append(
            "ingest-fetch",
            "ingest.run.failed",
            {"adapter": SOURCE, "error": type(exc).__name__, "detail": str(exc)},
        )
        raise
    sha = ctx.store.put(resp.body, source=SOURCE, url=url)
    return _process(resp.body, sha, query, ctx, "fetch")


def replay_raw(sha: str, *, ctx: IngestContext, query: str = "replay") -> dict[str, Any]:
    """Reprocessa um raw já armazenado, sem rede (reprodutibilidade, INV-14)."""
    return _process(ctx.store.get(sha), sha, query, ctx, "replay")
