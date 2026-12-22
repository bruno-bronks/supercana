"""Coleta de texto completo para curadoria (Sprint 10; ADR-0019; INV-59).

DOI → Europe PMC (elegibilidade) → XML JATS (validado antes de guardar) → camada bruta →
catálogo pela OpenAlex → fonte registrada no inventário → auditoria.
"""

from dataclasses import dataclass
from typing import Any

from biogen import jats
from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.ingest import europepmc as ep
from biogen.ingest.http import SafeHttpClient
from biogen.ingest.openalex import build_doi_filter_url
from biogen.ingest.raw_store import RawStore
from biogen.ingest.service import IngestContext, ingest_openalex_url
from biogen.inventory import Inventory
from biogen.kg_build import publication_ref

SOURCE = "europepmc"


@dataclass(frozen=True, slots=True)
class FetchContext:
    store: RawStore
    catalog: Catalog
    inventory: Inventory
    audit: AuditLog


def fetch_source(raw_doi: str, *, client: SafeHttpClient, ctx: FetchContext) -> dict[str, Any]:
    doi = ep.safe_doi(raw_doi)
    cand = ep.find_doi(ep.parse_search(client.get(ep.build_doi_url(doi)).body), doi)
    if cand is None:
        return {"status": "not_found", "doi": doi}
    if not cand.eligible or cand.pmcid is None or cand.license is None:
        return {"status": "ineligible", "doi": doi, "reasons": cand.reasons()}
    url = ep.build_fulltext_url(cand.pmcid)
    body = client.get(url, accept="application/xml").body
    lines = jats.to_text(body).count("\n") + 1  # recusa XML hostil antes de guardar (T40)
    sha = ctx.store.put(body, source=SOURCE, url=url)
    ingest = IngestContext(ctx.store, ctx.catalog, ctx.audit)
    run = ingest_openalex_url(build_doi_filter_url(doi), f"doi:{doi}", client, ingest)
    row = ctx.catalog.find(doi=doi)
    if row is None:
        return {"status": "not_cataloged", "doi": doi, "raw_sha256": sha, "catalog": run}
    pub, _ = publication_ref(row)
    new = ctx.inventory.add_source(
        sha, publication=pub, doi=doi, pmcid=cand.pmcid, license=cand.license
    )
    payload = {
        "doi": doi,
        "pmcid": cand.pmcid,
        "license": cand.license,
        "publication": pub,
        "raw_sha256": sha,
        "new": new,
    }
    ctx.audit.append(f"curation-{sha[:12]}", "curation.fetched", payload)
    return {"status": "completed", **payload, "text_lines": lines, "title": row["title"]}
