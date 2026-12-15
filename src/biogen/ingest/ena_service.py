"""Coleta ENA: busca → bruto imutável → validação → inventário → auditoria (ADR-0013).

Uma requisição por tipo, sem redirecionamento, corpo ≤ 20 MB e ≥ 1 s entre requisições.
O bruto é gravado antes da interpretação; `replay_ena` reprocessa sem rede (INV-14).
"""

from dataclasses import dataclass
from typing import Any

from biogen.audit import AuditLog
from biogen.ingest.ena import SOURCE, EnaParseError, build_search_url, parse_records
from biogen.ingest.http import HttpError, HttpLimits, SafeHttpClient
from biogen.ingest.openalex import QuarantinedRecord
from biogen.ingest.raw_store import RawStore
from biogen.inventory import Inventory
from biogen.policy import PolicyViolation

ENA_LIMITS = HttpLimits(
    timeout=120.0, max_bytes=20_000_000, max_retries=2, max_redirects=0, min_interval=1.0
)


@dataclass(frozen=True, slots=True)
class EnaContext:
    store: RawStore
    inventory: Inventory
    audit: AuditLog


def _process(kind: str, body: bytes, sha: str, ctx: EnaContext, *, mode: str) -> dict[str, Any]:
    inv = ctx.inventory
    url = build_search_url(kind)
    hid = inv.start_harvest(kind, url, sha)
    tag = f"ena-{hid}"
    ctx.audit.append(tag, "ingest.ena.started", {"kind": kind, "mode": mode, "raw_sha256": sha})
    base = {"kind": kind, "harvest_id": hid, "raw_sha256": sha}
    try:
        records, rejected = parse_records(kind, body)
    except EnaParseError as exc:
        inv.quarantine(hid, QuarantinedRecord(f"resposta inválida: {exc}", {"sha": sha}))
        inv.finish_harvest(hid, "failed", {"quarantined": 1})
        ctx.audit.append(tag, "ingest.ena.failed", {"reason": str(exc)})
        failed = {"inserted": 0, "updated": 0, "unchanged": 0, "quarantined": 1}
        return {"status": "failed", **base, **failed}
    counts: dict[str, int] = {**inv.upsert(records, hid), "quarantined": len(rejected)}
    for q in rejected:
        inv.quarantine(hid, q)
        ctx.audit.append(tag, "evidence.quarantined", {"reason": q.reason, **q.payload})
    inv.finish_harvest(hid, "completed", counts)
    ctx.audit.append(tag, "ingest.ena.completed", counts)
    return {"status": "completed", **base, **counts}


def ingest_ena(kind: str, *, client: SafeHttpClient, ctx: EnaContext) -> dict[str, Any]:
    url = build_search_url(kind)
    try:
        resp = client.get(url)
    except (HttpError, PolicyViolation, OSError) as exc:
        ctx.audit.append(
            "ena-fetch",
            "ingest.ena.failed",
            {"kind": kind, "error": type(exc).__name__, "detail": str(exc)},
        )
        raise
    sha = ctx.store.put(resp.body, source=SOURCE, url=url)
    return _process(kind, resp.body, sha, ctx, mode="fetch")


def replay_ena(kind: str, sha: str, *, ctx: EnaContext) -> dict[str, Any]:
    """Reprocessa um bruto já armazenado, sem rede (reprodutibilidade)."""
    return _process(kind, ctx.store.get(sha), sha, ctx, mode="replay")
