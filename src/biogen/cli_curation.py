"""CLI `biogen curation search|fetch|text|check|review` (Sprint 10; ADR-0019).

`search` e `fetch` usam rede (Europe PMC e OpenAlex) e exigem
BIOGEN_INGEST_NETWORK_ENABLED=true. `text`, `check` e `review` não usam rede. `review` só
roda em terminal interativo: a confirmação é humana (INV-56, T39). Os cartões e a pergunta
vão para stderr; stdout continua só com JSON.
"""

import argparse
import hashlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from biogen import curation, jats
from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.config import Settings
from biogen.ingest import europepmc as ep
from biogen.ingest.europepmc_service import FetchContext, fetch_source
from biogen.ingest.http import (
    HttpError,
    HttpLimits,
    PinnedTransport,
    SafeHttpClient,
    tls_context,
)
from biogen.ingest.openalex import API_HOST as OPENALEX_HOST
from biogen.ingest.raw_store import RawStore, RawStoreError
from biogen.inventory import Inventory, InventoryError, curated_sha
from biogen.kg import EntityType
from biogen.kg_build import LEXICON, publication_ref
from biogen.policy import PolicyViolation

EXIT_OK, EXIT_CONFIG, EXIT_DENIED, EXIT_NETWORK_OFF, EXIT_FAIL = 0, 2, 3, 4, 5
MAX_PAGE = 25
MAX_REVIEWER = 200
NETWORK_OFF = "rede de ingestão desabilitada (BIOGEN_INGEST_NETWORK_ENABLED=false)"
# Texto completo pode passar dos 5 MB padrão; o JATS aceita até 20 MB.
FETCH_LIMITS = HttpLimits(max_bytes=jats.MAX_BYTES, min_interval=1.0)
Emit = Callable[[dict[str, object]], None]
OpenAudit = Callable[[Settings], AuditLog]


def add_parser(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    cu = sub.add_parser("curation", help="curadoria de fenótipos publicados (Sprint 10)")
    csub = cu.add_subparsers(dest="curation_cmd", required=True)
    se = csub.add_parser("search", help="candidatos de acesso aberto no Europe PMC (rede)")
    se.add_argument("--query", required=True)
    se.add_argument("--page-size", type=_page_size, default=10)
    csub.add_parser("fetch", help="guarda texto completo e cataloga o DOI (rede)").add_argument(
        "--doi", required=True
    )
    tx = csub.add_parser("text", help="grava o texto normalizado de uma fonte; não sobrescreve")
    tx.add_argument("--doi", required=True)
    tx.add_argument("--out", required=True)
    csub.add_parser("check", help="verifica o rascunho sem gravar nada").add_argument("file")
    rv = csub.add_parser("review", help="confirmação humana linha a linha (terminal interativo)")
    rv.add_argument("file")
    rv.add_argument("--reviewer", required=True)


def _page_size(value: str) -> int:
    n = int(value)
    if not 1 <= n <= MAX_PAGE:
        raise argparse.ArgumentTypeError(f"--page-size deve estar entre 1 e {MAX_PAGE}")
    return n


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stderr.isatty()


def _ask(prompt: str) -> str:
    sys.stderr.write(prompt)
    sys.stderr.flush()
    line = sys.stdin.readline()
    if not line:
        raise EOFError
    return line


def _show(text: str) -> None:
    sys.stderr.write(text + "\n")


def _traits() -> set[str]:
    return {t.entity_id for t in LEXICON if t.type is EntityType.TRAIT}


def _sources(inv: Inventory, store: RawStore) -> dict[str, curation.Source]:
    return {
        sha: curation.Source(src["publication"], jats.to_text(store.get(sha)))
        for sha, src in inv.sources().items()
    }


def _client(settings: Settings, hosts: frozenset[str]) -> SafeHttpClient:
    limits = HttpLimits(
        max_bytes=FETCH_LIMITS.max_bytes,
        min_interval=FETCH_LIMITS.min_interval,
        max_retries=settings.max_retries,
    )
    ctx = tls_context(relax_x509_strict=settings.tls_relax_x509_strict)
    return SafeHttpClient(hosts, limits=limits, transport=PinnedTransport(ctx))


def _search(args: argparse.Namespace, settings: Settings, emit: Emit, audit: AuditLog) -> int:
    url = ep.build_search_url(args.query, page_size=args.page_size)
    cands = ep.parse_search(_client(settings, frozenset({ep.API_HOST})).get(url).body)
    results = [
        {
            "doi": c.doi,
            "pmcid": c.pmcid,
            "year": c.year,
            "title": c.title,
            "license": c.license,
            "eligible": c.eligible,
            "reasons": c.reasons(),
        }
        for c in cands
    ]
    eligible = sum(c.eligible for c in cands)
    audit.append(
        "curation-search",
        "curation.searched",
        {"query": args.query, "results": len(cands), "eligible": eligible},
    )
    emit({"status": "completed", "query": args.query, "eligible": eligible, "results": results})
    return EXIT_OK


def _text(args: argparse.Namespace, inv: Inventory, store: RawStore, emit: Emit) -> int:
    doi = ep.safe_doi(args.doi)
    shas = [sha for sha, src in inv.sources().items() if src["doi"] == doi]
    if not shas:
        emit({"status": "error", "error": "fonte não registrada para este DOI"})
        return EXIT_FAIL
    out = Path(args.out)
    if out.exists():
        emit({"status": "error", "error": "arquivo de saída já existe; nada foi sobrescrito"})
        return EXIT_FAIL
    text = jats.to_text(store.get(shas[0]))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8", newline="\n")
    emit({"status": "completed", "doi": doi, "raw_sha256": shas[0], "out": str(out),
          "lines": text.count("\n") + 1})  # fmt: skip
    return EXIT_OK


def _review(
    args: argparse.Namespace,
    ctx: tuple[Inventory, Catalog, RawStore],
    emit: Emit,
    audit: AuditLog,
) -> int:
    inv, catalog, store = ctx
    reviewer = args.reviewer.strip()
    if not reviewer or len(reviewer) > MAX_REVIEWER:
        emit({"status": "error", "error": "--reviewer vazio ou longo demais"})
        return EXIT_CONFIG
    if not interactive():
        emit({"status": "denied", "error": "a revisão exige terminal interativo (INV-56)"})
        return EXIT_DENIED
    data = Path(args.file).read_bytes()
    rows = catalog.dump()
    pubs = {publication_ref(r)[0] for r in rows}
    valid, problems, total = curation.validate(
        data.decode("utf-8"), publications=pubs, traits=_traits(), sources=_sources(inv, store)
    )
    if problems:
        emit({"status": "invalid", "rows": total, "problems": problems})
        return EXIT_FAIL
    existing = inv.content_hashes()
    pending = [r for (o, e), r in zip(curation.to_records(valid), valid, strict=True)
               if curated_sha(o, e) not in existing]  # fmt: skip
    titles = {publication_ref(r)[0]: str(r["title"]) for r in rows}
    confirmed, counts = curation.review(pending, ask=_ask, show=_show, titles=titles)
    inserted = inv.add_curated(curation.to_records(confirmed), pubs, _traits(), reviewer)
    summary: dict[str, Any] = {
        "draft_sha256": hashlib.sha256(data).hexdigest(),
        "rows": total,
        "already_recorded": len(valid) - len(pending),
        **counts,
        "inserted": inserted,
    }
    audit.append(
        f"curation-{summary['draft_sha256'][:12]}",
        "curation.reviewed",
        {**summary, "reviewer": reviewer},
    )
    emit({"status": "completed", **summary})
    return EXIT_OK


def _offline(
    args: argparse.Namespace, settings: Settings, emit: Emit, open_audit: OpenAudit
) -> int:
    store = RawStore(Path(settings.raw_dir))
    with (
        Inventory(Path(settings.inventory_path)) as inv,
        Catalog(Path(settings.catalog_path)) as catalog,
    ):
        if args.curation_cmd == "text":
            return _text(args, inv, store, emit)
        if args.curation_cmd == "review":
            with open_audit(settings) as audit:
                return _review(args, (inv, catalog, store), emit, audit)
        pubs = {publication_ref(r)[0] for r in catalog.dump()}
        text = Path(args.file).read_bytes().decode("utf-8")
        out = curation.check(
            text, publications=pubs, traits=_traits(), sources=_sources(inv, store)
        )
    emit(out)
    return EXIT_OK if out["status"] == "valid" else EXIT_FAIL


def _online(args: argparse.Namespace, settings: Settings, emit: Emit, open_audit: OpenAudit) -> int:
    if not settings.ingest_network_enabled:
        emit({"status": "denied", "error": NETWORK_OFF})
        return EXIT_NETWORK_OFF
    with open_audit(settings) as audit:
        if args.curation_cmd == "search":
            return _search(args, settings, emit, audit)
        with (
            Inventory(Path(settings.inventory_path)) as inv,
            Catalog(Path(settings.catalog_path)) as catalog,
        ):
            ctx = FetchContext(RawStore(Path(settings.raw_dir)), catalog, inv, audit)
            client = _client(settings, frozenset({ep.API_HOST, OPENALEX_HOST}))
            report = fetch_source(args.doi, client=client, ctx=ctx)
    emit(report)
    return EXIT_OK if report["status"] == "completed" else EXIT_FAIL


def run(args: argparse.Namespace, settings: Settings, emit: Emit, open_audit: OpenAudit) -> int:
    try:
        if args.curation_cmd in ("search", "fetch"):
            return _online(args, settings, emit, open_audit)
        return _offline(args, settings, emit, open_audit)
    # Antes de ValueError: ssl.SSLCertVerificationError herda de OSError e de ValueError.
    except (HttpError, PolicyViolation, RawStoreError, ep.ParseError, OSError) as exc:
        emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    except (curation.CurationError, InventoryError, ValueError) as exc:
        emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
