"""CLI `biogen curation search|fetch|text|check|review|classify` (Sprint 10; ADR-0019).

`search` e `fetch` usam rede (Europe PMC e OpenAlex) e exigem
BIOGEN_INGEST_NETWORK_ENABLED=true. `text`, `check` e `review` não usam rede. `review` só
roda em terminal interativo: a confirmação é humana (INV-56, T39). Os cartões e a pergunta
vão para stderr; stdout continua só com JSON. `classify` aplica o arquivo versionado de
decisões humanas de classe do método e tecido às medidas anteriores à v2 (Sprint 12; INV-69).
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

from biogen import curation, jats
from biogen import curation_service as svc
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
from biogen.inventory import Classification, Inventory, InventoryError
from biogen.kg_build import publication_ref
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
    cl = csub.add_parser("classify", help="aplica decisões humanas de classe e tecido (v2)")
    cl.add_argument("--file", required=True)


CLASSIFY_FIELDS = frozenset(
    {"publication", "method", "method_class", "tissue", "reviewer", "decided"}
)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _decisions(text: str) -> list[Classification]:
    """JSONL de decisões → entradas; vocabulário e casamento são conferidos pelo inventário."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or set(row) != CLASSIFY_FIELDS:
            names = ", ".join(sorted(CLASSIFY_FIELDS))
            raise InventoryError(f"entrada {n}: campos devem ser exatamente {names}")
        if not all(isinstance(v, str) for v in row.values()):
            raise InventoryError(f"entrada {n}: valores devem ser texto")
        if not _DATE.match(row.pop("decided")):
            raise InventoryError(f"entrada {n}: decided deve ser AAAA-MM-DD")
        out.append(Classification(**row))
    if not out:
        raise InventoryError("arquivo de decisões vazio")
    return out


def _classify(args: argparse.Namespace, inv: Inventory, emit: Emit, audit: AuditLog) -> int:
    data = Path(args.file).read_bytes()
    try:
        entries = _decisions(data.decode("utf-8"))
        updated = inv.classify(entries)
    except (InventoryError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        emit({"status": "error", "error": str(exc)})
        return EXIT_FAIL
    summary = {"entries": len(entries), "updated": updated}
    sha = hashlib.sha256(data).hexdigest()
    audit.append(f"classify-{sha[:12]}", "curation.classified", {**summary, "file_sha256": sha})
    emit({"status": "completed", **summary})
    return EXIT_OK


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


_traits = svc.traits
_sources = svc.sources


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
    # mesmo núcleo da revisão pelo navegador (INV-64; curation_service)
    p = svc.prepare(Path(args.file).read_bytes(), inv, catalog, store)
    if p.problems:
        emit({"status": "invalid", "rows": p.total, "problems": p.problems})
        return EXIT_FAIL
    confirmed, counts = curation.review(p.pending, ask=_ask, show=_show, titles=p.titles)
    summary = svc.commit(
        p, confirmed, counts, reviewer=reviewer, channel="terminal", inv=inv, audit=audit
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
        if args.curation_cmd == "classify":
            with open_audit(settings) as audit:
                return _classify(args, inv, emit, audit)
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
