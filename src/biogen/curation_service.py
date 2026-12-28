"""Núcleo comum da revisão de curadoria, usado pelo terminal e pelo navegador (INV-64).

Sprint 11, etapa 4b. `prepare` aplica o mesmo `check` (INV-57, INV-61) e o mesmo controle de
duplicidade; `commit` grava só as linhas confirmadas, com o revisor e o canal, e registra o mesmo
evento de auditoria `curation.reviewed` (ADR-0022, item 4).
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from biogen import curation, jats
from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.ingest.raw_store import RawStore
from biogen.inventory import Inventory, curated_sha
from biogen.kg import EntityType
from biogen.kg_build import LEXICON, publication_ref

Channel = Literal["terminal", "web"]


@dataclass(frozen=True, slots=True)
class Prepared:
    draft_sha256: str
    total: int
    valid: list[dict[str, Any]]
    problems: list[dict[str, Any]]
    pending: list[dict[str, Any]]  # válidas e ainda não gravadas, na ordem do arquivo
    titles: Mapping[str, str]
    pubs: frozenset[str]

    @property
    def already_recorded(self) -> int:
        return len(self.valid) - len(self.pending)


def traits() -> set[str]:
    return {t.entity_id for t in LEXICON if t.type is EntityType.TRAIT}


def sources(inv: Inventory, store: RawStore) -> dict[str, curation.Source]:
    return {
        sha: curation.Source(src["publication"], jats.to_text(store.get(sha)))
        for sha, src in inv.sources().items()
    }


def prepare(data: bytes, inv: Inventory, catalog: Catalog, store: RawStore) -> Prepared:
    rows = catalog.dump()
    pubs = frozenset(publication_ref(r)[0] for r in rows)
    valid, problems, total = curation.validate(
        data.decode("utf-8"),
        publications=set(pubs),
        traits=traits(),
        sources=sources(inv, store),
        require_v2=True,
    )
    pending: list[dict[str, Any]] = []
    if not problems:
        existing = inv.content_hashes()
        pending = [
            r
            for (o, e), r in zip(curation.to_records(valid), valid, strict=True)
            if curated_sha(o, e) not in existing
        ]
    return Prepared(
        draft_sha256=hashlib.sha256(data).hexdigest(),
        total=total,
        valid=valid,
        problems=problems,
        pending=pending,
        titles={publication_ref(r)[0]: str(r["title"]) for r in rows},
        pubs=pubs,
    )


def commit(  # noqa: PLR0913  # todos nomeados
    p: Prepared,
    confirmed: list[dict[str, Any]],
    counts: Mapping[str, int],
    *,
    reviewer: str,
    channel: Channel,
    inv: Inventory,
    audit: AuditLog,
) -> dict[str, Any]:
    if p.problems:
        raise curation.CurationError("rascunho inválido não pode ser gravado")
    inserted = inv.add_curated(curation.to_records(confirmed), set(p.pubs), traits(), reviewer)
    summary: dict[str, Any] = {
        "draft_sha256": p.draft_sha256,
        "rows": p.total,
        "already_recorded": p.already_recorded,
        **counts,
        "inserted": inserted,
    }
    audit.append(
        f"curation-{p.draft_sha256[:12]}",
        "curation.reviewed",
        {**summary, "reviewer": reviewer, "channel": channel},
    )
    return summary


def card(row: Mapping[str, Any], title: str | None) -> dict[str, Any]:
    """Os mesmos campos do cartão do terminal (`curation._card`), como dados."""
    return {
        "drafted_by": row["drafted_by"],
        "publication": row["publication"],
        "title": title,
        "locator": row["locator"],
        "cultivar": row["cultivar"],
        "trait": row["trait"],
        "value": row["value"],
        "unit": row["unit"],
        "basis": row["basis"],
        "method": row["method"],
        "context": {k: row[k] for k in curation.CONTEXT if row[k] is not None},
        "excerpt": row["excerpt"],
        "unit_excerpt": row["unit_excerpt"],
        "context_excerpts": curation.context_excerpts(row),
        "header_excerpt": row.get("header_excerpt"),
        "method_class": row.get("method_class"),
        "tissue": row.get("tissue"),
    }
