"""CLI: `biogen version|check|route|ingest|catalog|kg|search|ask|inventory|baseline|
hypotheses|prioritize|api|dashboard|export|audit|backup|partner|curation`.

Saída sempre JSON em stdout.
"""

import argparse
import contextlib
import hashlib
import json
import os
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

from biogen import (
    __version__,
    baseline_gate,
    cli_curation,
    cli_dataset,
    cli_markers,
    hypotheses,
    markers,
    oidc,
    prioritize,
    web_auth,
    web_review,
    web_session,
    web_static,
)
from biogen import api as api_mod
from biogen import backup as backup_mod
from biogen import dashboard as dashboard_mod
from biogen import export as export_mod
from biogen import partner as partner_mod
from biogen import snapshot as snapshot_mod
from biogen.audit import (
    AuditKeyError,
    AuditLog,
    check,
    load_key,
    load_or_create_key,
    make_anchor,
)
from biogen.budget import Ledger
from biogen.cache import QueryCache, cache_key
from biogen.catalog import Catalog
from biogen.config import ConfigError, Settings
from biogen.graphrag import (
    DEFAULT_DEPTH,
    DEFAULT_GRAPH_LIMIT,
    Options,
    SynthesisPlanner,
    answer,
    cache_payload,
)
from biogen.ingest import ena
from biogen.ingest.ena_service import ENA_LIMITS, EnaContext, ingest_ena, replay_ena
from biogen.ingest.http import HttpError, HttpLimits, SafeHttpClient
from biogen.ingest.openalex import API_HOST
from biogen.ingest.raw_store import RawStore, RawStoreError
from biogen.ingest.service import IngestContext, ingest_openalex, replay_raw
from biogen.inventory import Inventory, InventoryError, parse_observations
from biogen.inventory_report import build_report, render_markdown
from biogen.kg import EntityType, GraphError
from biogen.kg_build import (
    LEXICON,
    LEXICON_VERSION,
    build_graph,
    mentions_are_grounded,
    publication_ref,
)
from biogen.kg_query import query_mentions
from biogen.kg_store import load as kg_load
from biogen.kg_store import read_meta
from biogen.kg_store import save as kg_save
from biogen.policy import PolicyViolation
from biogen.router import Ambiguity, ModelRouter, Risk, RoutingDenied, TaskKind, TaskProfile
from biogen.search import MODES, HybridSearcher, QueryError, docs_from_rows

EXIT_OK, EXIT_CONFIG, EXIT_DENIED, EXIT_NETWORK_OFF, EXIT_FAIL = 0, 2, 3, 4, 5
CLI_MAX_PER_PAGE = 25  # coleta pequena por execução (Sprint 1)


def _emit(obj: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")  # ASCII: robusto a cp1252


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="biogen")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version")
    sub.add_parser("check")
    r = sub.add_parser("route", help="decide modelo/esforço sem chamar API")
    r.add_argument("--kind", required=True, choices=[k.value for k in TaskKind])
    r.add_argument("--ambiguity", default="low", choices=[a.name.lower() for a in Ambiguity])
    r.add_argument("--risk", default="low", choices=[x.name.lower() for x in Risk])
    r.add_argument("--input-tokens", type=int, default=0)
    r.add_argument("--max-output-tokens", type=int, default=2000)
    ing = sub.add_parser("ingest", help="ingestão de fontes públicas")
    isub = ing.add_subparsers(dest="ingest_cmd", required=True)
    oa = isub.add_parser("openalex", help="busca uma página na OpenAlex (rede)")
    oa.add_argument("--query", required=True)
    oa.add_argument("--per-page", type=_per_page, default=10)
    rp = isub.add_parser("replay", help="reprocessa raw armazenado (sem rede)")
    rp.add_argument("--raw", required=True)
    _add_ena(isub)
    cat = sub.add_parser("catalog", help="consultas ao catálogo")
    csub = cat.add_subparsers(dest="catalog_cmd", required=True)
    csub.add_parser("stats")
    kg = sub.add_parser("kg", help="grafo científico (Sprint 2)")
    ksub = kg.add_subparsers(dest="kg_cmd", required=True)
    ksub.add_parser("build", help="reconstrói o grafo a partir do catálogo")
    kq = ksub.add_parser("query", help="publicações que mencionam todas as entidades")
    kq.add_argument("--entity", action="append", required=True)
    ke = ksub.add_parser("export", help="exporta o grafo (JSON canônico ou GraphML)")
    ke.add_argument("--format", choices=["json", "graphml"], default="json")
    ke.add_argument("--out", required=True, help="arquivo de saída")
    se = sub.add_parser("search", help="busca nos títulos do catálogo (Sprint 3)")
    se.add_argument("--query", required=True)
    se.add_argument("--mode", choices=list(MODES), default="hybrid")
    se.add_argument("--k", type=int, default=10)
    ask = sub.add_parser("ask", help="GraphRAG: resposta citada com evidência ou abstenção")
    ask.add_argument("--query", required=True)
    ask.add_argument("--k", type=int, default=10)
    ask.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    ask.add_argument("--graph-limit", type=int, default=DEFAULT_GRAPH_LIMIT)
    ask.add_argument("--no-cache", action="store_true")
    _add_inventory(sub)
    _add_evidence(sub)
    _add_delivery(sub)
    _add_audit(sub)
    _add_backup(sub)
    _add_partner(sub)
    cli_curation.add_parser(sub)
    cli_dataset.add_parser(sub)
    cli_markers.add_parser(sub)
    return p


def _add_evidence(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    bl = sub.add_parser("baseline", help="gate de suficiência e decisão de baseline (Sprint 5)")
    bsub = bl.add_subparsers(dest="baseline_cmd", required=True)
    ba = bsub.add_parser("assess", help="avalia o gate e grava a decisão (sem rede, sem treino)")
    ba.add_argument("--json-out", default="reports/baseline-v4.json")
    ba.add_argument("--md-out", default="docs/reports/baseline-decision-v4.md")
    hy = sub.add_parser("hypotheses", help="registro de hipóteses (Sprint 6)")
    hsub = hy.add_subparsers(dest="hypotheses_cmd", required=True)
    hc = hsub.add_parser("check", help="valida o registro contra catálogo e inventário")
    hc.add_argument("--file", default="data/hypotheses/registry.jsonl")
    pr = sub.add_parser("prioritize", help="alvos de curadoria sob incerteza (Sprint 6)")
    pr.add_argument("--json-out", default="reports/priorities-sprint6.json")
    pr.add_argument("--md-out", default="docs/reports/priorities-sprint6.md")


def _add_delivery(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    ap = sub.add_parser("api", help="API local somente leitura (Sprint 7; ADR-0016)")
    asub = ap.add_subparsers(dest="api_cmd", required=True)
    sv = asub.add_parser("serve", help="serve /v1 em loopback; exige BIOGEN_API_TOKEN")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--web-dir", default=None, help="build do front-end (web/dist) a servir em /")
    sv.add_argument(
        "--drafts-dir",
        default="var/curation/drafts",
        help="rascunhos de curadoria revisáveis pelo navegador (com login web)",
    )
    db = sub.add_parser("dashboard", help="dashboard estático (Sprint 7; RF07)")
    dsub = db.add_subparsers(dest="dashboard_cmd", required=True)
    dsub.add_parser("build", help="gera HTML sem script").add_argument(
        "--out", default="reports/dashboard.html"
    )
    ex = sub.add_parser("export", help="envelope de exportação v1, sem transmissão (Sprint 7)")
    esub = ex.add_subparsers(dest="export_cmd", required=True)
    esub.add_parser("bundle", help="grava o envelope em disco").add_argument(
        "--out", default="reports/export-v1.json"
    )


def _add_audit(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    au = sub.add_parser("audit", help="integridade da trilha: HMAC e âncora (Sprint 8)")
    ausub = au.add_subparsers(dest="audit_cmd", required=True)
    ausub.add_parser("verify", help="cadeia, MAC e, se dada, âncora").add_argument("--anchor")
    ausub.add_parser("anchor", help="grava âncora; guarde-a fora desta máquina").add_argument(
        "--out", required=True
    )


def _add_backup(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    bk = sub.add_parser("backup", help="backup verificável; restaura só em pasta nova (Sprint 8)")
    bsub = bk.add_subparsers(dest="backup_cmd", required=True)
    bsub.add_parser("create", help="copia bases, trilha e camada bruta").add_argument(
        "--out", default="backups"
    )
    bsub.add_parser("verify", help="confere manifesto, SHA-256 e integridade").add_argument("dir")
    rs = bsub.add_parser("restore", help="restaura numa pasta vazia; nunca sobrescreve var/")
    rs.add_argument("dir")
    rs.add_argument("--to", required=True)


def _add_partner(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    pa = sub.add_parser("partner", help="modelo e verificação de dados de parceiro (Sprint 9)")
    psub = pa.add_subparsers(dest="partner_cmd", required=True)
    psub.add_parser("template", help="grava o cabeçalho CSV; nunca sobrescreve").add_argument(
        "--out", required=True
    )
    psub.add_parser("check", help="verifica o CSV sem importar nem usar rede").add_argument("file")


def _add_ena(isub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    en = isub.add_parser("ena", help="metadados ENA de Saccharum (rede; ADR-0013)")
    en.add_argument("--kind", required=True, choices=[*ena.KINDS, "all"])
    er = isub.add_parser("ena-replay", help="reprocessa bruto ENA armazenado (sem rede)")
    er.add_argument("--kind", required=True, choices=list(ena.KINDS))
    er.add_argument("--raw", required=True)


def _add_inventory(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    inv = sub.add_parser("inventory", help="inventário genômico e fenotípico (Sprint 4)")
    vsub = inv.add_subparsers(dest="inventory_cmd", required=True)
    vsub.add_parser("stats")
    ob = vsub.add_parser("observe", help="registra observações curadas (JSONL)")
    ob.add_argument("--file", required=True)
    rr = vsub.add_parser("report", help="relatório de compatibilidade e lacunas (sem rede)")
    rr.add_argument("--json-out", default="reports/inventory-sprint6.json")
    rr.add_argument("--md-out", default="docs/reports/inventory-sprint6.md")


def _per_page(value: str) -> int:
    n = int(value)
    if not 1 <= n <= CLI_MAX_PER_PAGE:
        raise argparse.ArgumentTypeError(f"--per-page deve estar entre 1 e {CLI_MAX_PER_PAGE}")
    return n


def _ingest(args: argparse.Namespace, settings: Settings) -> int:
    if args.ingest_cmd in {"openalex", "ena"} and not settings.ingest_network_enabled:
        _emit(
            {
                "status": "denied",
                "error": "rede de ingestão desabilitada (BIOGEN_INGEST_NETWORK_ENABLED=false)",
            }
        )
        return EXIT_NETWORK_OFF
    store = RawStore(Path(settings.raw_dir))
    if args.ingest_cmd in {"ena", "ena-replay"}:
        return _ingest_ena(args, settings, store)
    with (
        Catalog(Path(settings.catalog_path)) as catalog,
        _open_audit(settings) as audit,
    ):
        ctx = IngestContext(store, catalog, audit)
        try:
            if args.ingest_cmd == "openalex":
                client = SafeHttpClient(
                    frozenset({API_HOST}), limits=HttpLimits(max_retries=settings.max_retries)
                )
                report = ingest_openalex(args.query, args.per_page, client=client, ctx=ctx)
            else:
                report = replay_raw(args.raw, ctx=ctx)
        except (HttpError, PolicyViolation, RawStoreError, OSError) as exc:
            _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
            return EXIT_FAIL
    _emit(report)
    return EXIT_OK if report["status"] == "completed" else EXIT_FAIL


def _ingest_ena(args: argparse.Namespace, settings: Settings, store: RawStore) -> int:
    with (
        Inventory(Path(settings.inventory_path)) as inv,
        _open_audit(settings) as audit,
    ):
        ctx = EnaContext(store, inv, audit)
        try:
            if args.ingest_cmd == "ena-replay":
                reports = [replay_ena(args.kind, args.raw, ctx=ctx)]
            else:
                client = SafeHttpClient(frozenset({ena.API_HOST}), limits=ENA_LIMITS)
                kinds = ena.KINDS if args.kind == "all" else (args.kind,)
                reports = [ingest_ena(k, client=client, ctx=ctx) for k in kinds]
        except (HttpError, PolicyViolation, RawStoreError, OSError) as exc:
            _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
            return EXIT_FAIL
    ok = all(r["status"] == "completed" for r in reports)
    _emit({"status": "completed" if ok else "failed", "harvests": reports})
    return EXIT_OK if ok else EXIT_FAIL


def _inventory(args: argparse.Namespace, settings: Settings) -> int:
    try:
        with (
            Inventory(Path(settings.inventory_path)) as inv,
            Catalog(Path(settings.catalog_path)) as catalog,
        ):
            rows = catalog.dump()
            if args.inventory_cmd == "stats":
                _emit({"status": "completed", **inv.stats()})
                return EXIT_OK
            if args.inventory_cmd == "observe":
                batch = parse_observations(Path(args.file).read_text(encoding="utf-8"))
                # conjunto aberto registrado também é publicação válida (ADR-0026)
                pubs = {publication_ref(r)[0] for r in rows} | inv.dataset_ids()
                traits = {t.entity_id for t in LEXICON if t.type is EntityType.TRAIT}
                added = inv.add_observations(batch, pubs, traits)
                _emit({"status": "completed", "read": len(batch), "inserted": added})
                return EXIT_OK
            rep = build_report(inv, rows)
        for out, text in (
            (Path(args.json_out), json.dumps(rep, ensure_ascii=False, indent=2) + "\n"),
            (Path(args.md_out), render_markdown(rep)),
        ):
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
        _emit(
            {
                "status": "completed",
                "json": args.json_out,
                "markdown": args.md_out,
                "summary": rep["summary"],
                "decision": rep["decision"],
            }
        )
        return EXIT_OK
    except InventoryError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL


def _baseline(args: argparse.Namespace, settings: Settings) -> int:
    try:
        with (
            Inventory(Path(settings.inventory_path)) as inv,
            Catalog(Path(settings.catalog_path)) as catalog,
        ):
            panels, links = markers.gate_inputs(inv, Path(settings.markers_dir))
            report = build_report(inv, catalog.dump())
            rec = baseline_gate.assess(report, inv.observations(), panels, links)
        for out, text in (
            (Path(args.json_out), json.dumps(rec, ensure_ascii=False, indent=2) + "\n"),
            (Path(args.md_out), baseline_gate.render_markdown(rec)),
        ):
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
        dec = rec["decision"]
        with _open_audit(settings) as audit:
            audit.append(
                f"baseline-{rec['input_sha256'][:12]}",
                "baseline.assessed",
                {
                    "input_sha256": rec["input_sha256"],
                    "protocol": baseline_gate.PROTOCOL_VERSION,
                    "train": dec["train"],
                    "outcome": dec["outcome"],
                },
            )
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    _emit(
        {
            "status": "completed",
            "json": args.json_out,
            "markdown": args.md_out,
            "input_sha256": rec["input_sha256"],
            "decision": dec,
        }
    )
    return EXIT_OK


def _hypotheses(args: argparse.Namespace, settings: Settings) -> int:
    try:
        text = Path(args.file).read_text(encoding="utf-8")
        with (
            Inventory(Path(settings.inventory_path)) as inv,
            Catalog(Path(settings.catalog_path)) as catalog,
        ):
            pubs = {publication_ref(r)[0] for r in catalog.dump()}
            accessions = {(k, r["accession"]) for k in ena.KINDS for r in inv.records(k)}
        items = hypotheses.validate(hypotheses.parse(text), pubs, accessions)
    except hypotheses.HypothesisError as exc:
        _emit({"status": "invalid", "error": str(exc)})
        return EXIT_CONFIG
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    _emit({"status": "valid", **hypotheses.summary(items)})
    return EXIT_OK


def _prioritize(args: argparse.Namespace, settings: Settings) -> int:
    try:
        with (
            Inventory(Path(settings.inventory_path)) as inv,
            Catalog(Path(settings.catalog_path)) as catalog,
        ):
            rec = prioritize.prioritize(build_report(inv, catalog.dump()))
        for out, text in (
            (Path(args.json_out), json.dumps(rec, ensure_ascii=False, indent=2) + "\n"),
            (Path(args.md_out), prioritize.render_markdown(rec)),
        ):
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
        with _open_audit(settings) as audit:
            audit.append(
                f"prioritize-{rec['input_sha256'][:12]}",
                "prioritize.completed",
                {
                    "input_sha256": rec["input_sha256"],
                    "seed": rec["method"]["seed"],
                    "samples": rec["method"]["samples"],
                    "stable_top": rec["stable_top"],
                },
            )
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    _emit(
        {
            "status": "completed",
            "json": args.json_out,
            "markdown": args.md_out,
            "candidates": rec["candidates"],
            "stable_top": rec["stable_top"],
        }
    )
    return EXIT_OK


def _catalog(_args: argparse.Namespace, settings: Settings) -> int:
    with Catalog(Path(settings.catalog_path)) as catalog:
        _emit(dict(catalog.stats()))
    return EXIT_OK


def _kg(args: argparse.Namespace, settings: Settings) -> int:
    kg_path = Path(settings.kg_path)
    try:
        if args.kg_cmd == "build":
            with Catalog(Path(settings.catalog_path)) as catalog:
                g = build_graph(catalog.dump())
            if not mentions_are_grounded(g):  # pragma: no cover - defesa em profundidade
                _emit({"status": "error", "error": "MENTIONS sem evidência textual (INV-19)"})
                return EXIT_FAIL
            kg_save(g, kg_path, {"lexicon_version": LEXICON_VERSION})
            d = g.to_dict()
            _emit(
                {
                    "status": "completed",
                    "lexicon_version": LEXICON_VERSION,
                    "entities": len(d["entities"]),
                    "evidence": len(d["evidence"]),
                    "edges": len(d["edges"]),
                }
            )
            return EXIT_OK
        g = kg_load(kg_path)
        if args.kg_cmd == "query":
            result = query_mentions(g, args.entity)
            _emit({**result, "lexicon_version": read_meta(kg_path).get("lexicon_version")})
            return EXIT_OK
        out = Path(args.out)
        text = g.export_graphml() if args.format == "graphml" else g.export_json()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        _emit(
            {
                "status": "completed",
                "format": args.format,
                "out": str(out),
                "bytes": out.stat().st_size,
            }
        )
        return EXIT_OK
    except (GraphError, FileNotFoundError, OSError, ValueError) as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL


def _searcher(settings: Settings) -> HybridSearcher:
    with Catalog(Path(settings.catalog_path)) as catalog:
        return HybridSearcher(docs_from_rows(catalog.dump()))


def _search(args: argparse.Namespace, settings: Settings) -> int:
    try:
        searcher = _searcher(settings)
        hits = searcher.search(args.query, args.k, args.mode)
    except QueryError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
    results = [
        {
            "rank": i,
            "publication": h.doc_id,
            "openalex_id": searcher.docs[h.doc_id].openalex_id,
            "title": searcher.docs[h.doc_id].title,
            "score": round(h.score, 6),
        }
        for i, h in enumerate(hits, 1)
    ]
    _emit({"status": "completed", "mode": args.mode, "query": args.query, "results": results})
    return EXIT_OK


def _ask(args: argparse.Namespace, settings: Settings) -> int:
    opts = Options(args.k, args.depth, args.graph_limit)
    planner = SynthesisPlanner(
        ModelRouter(max_tier=settings.model_max_tier),
        Ledger(settings.limits()),
        settings.external_api_enabled,
    )
    try:
        g = kg_load(Path(settings.kg_path))
        searcher = _searcher(settings)
        if args.no_cache:
            _emit({**answer(args.query, g, searcher, opts, planner), "cache": "off"})
            return EXIT_OK
        key = cache_key(cache_payload(args.query, g, searcher, opts.validated(), planner))
        with QueryCache(Path(settings.cache_path)) as cache:
            hit = cache.get(key)
            if hit is not None:
                _emit({**hit, "cache": "hit"})
                return EXIT_OK
            result = answer(args.query, g, searcher, opts, planner)
            cache.put(key, result)
        _emit({**result, "cache": "miss"})
        return EXIT_OK
    except QueryError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
    except (GraphError, FileNotFoundError, OSError) as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.cmd == "version":
        _emit({"name": "biogen", "version": __version__})
        return EXIT_OK
    try:
        settings = Settings.from_env(os.environ)
    except ConfigError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
    if args.cmd == "check":
        _emit(
            {
                "status": "ok",
                "external_api_enabled": settings.external_api_enabled,
                "limits": settings.limits().__repr__(),
                "model_max_tier": settings.model_max_tier.name.lower(),
            }
        )
        return EXIT_OK
    handlers: dict[str, Callable[[argparse.Namespace, Settings], int]] = {
        "ingest": _ingest,
        "catalog": _catalog,
        "route": _route,
        "kg": _kg,
        "search": _search,
        "ask": _ask,
        "inventory": _inventory,
        "baseline": _baseline,
        "hypotheses": _hypotheses,
        "prioritize": _prioritize,
        "api": _api,
        "dashboard": _dashboard,
        "export": _export,
        "audit": _audit,
        "backup": _backup,
        "partner": _partner,
        "curation": lambda a, s: cli_curation.run(a, s, _emit, _open_audit),
        "dataset": lambda a, s: cli_dataset.run(a, s, _emit, _open_audit),
        "markers": lambda a, s: cli_markers.run(a, s, _emit, _open_audit),
    }
    try:
        return handlers[args.cmd](args, settings)
    except AuditKeyError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG


def _open_audit(settings: Settings) -> AuditLog:
    """Trilha com HMAC; a chave é criada na primeira abertura (ADR-0017)."""
    path = Path(settings.audit_path)
    return AuditLog(path, key=load_or_create_key(settings.audit_key(), path))


def _route(args: argparse.Namespace, settings: Settings) -> int:
    profile = TaskProfile(
        kind=TaskKind(args.kind),
        ambiguity=Ambiguity[args.ambiguity.upper()],
        risk=Risk[args.risk.upper()],
        input_tokens=max(0, args.input_tokens),
        max_output_tokens=max(0, args.max_output_tokens),
    )
    router = ModelRouter(max_tier=settings.model_max_tier)
    try:
        decision = router.route(profile)
    except RoutingDenied as exc:
        _emit({"status": "denied", "error": str(exc)})
        return EXIT_DENIED
    permitted = ModelRouter.authorize_call(
        decision, Ledger(settings.limits()), external_enabled=settings.external_api_enabled
    )
    _emit({**decision.as_dict(), "call_permitted": permitted})
    return EXIT_OK


def _curation_store(settings: Settings, drafts_dir: Path) -> web_review.CurationStore:
    @contextlib.contextmanager
    def ctx() -> Iterator[tuple[Inventory, Catalog, RawStore]]:
        with (
            Inventory(Path(settings.inventory_path)) as inv,
            Catalog(Path(settings.catalog_path)) as catalog,
        ):
            yield inv, catalog, RawStore(Path(settings.raw_dir))

    @contextlib.contextmanager
    def audit() -> Iterator[AuditLog]:
        with _open_audit(settings) as log:
            yield log

    return web_review.CurationStore(drafts_dir, ctx, audit)


def _web_auth(settings: Settings, drafts_dir: Path) -> web_auth.WebAuth | None:
    """Login OIDC ligado só com BIOGEN_OIDC_* completo; eventos vão para a trilha de auditoria."""
    provider = oidc.Provider.from_env(os.environ)
    if provider is None:
        return None
    lock = threading.Lock()

    def events(name: str, data: dict[str, object]) -> None:
        with lock, _open_audit(settings) as audit:
            audit.append("web-auth", name, data)

    jwks_url = provider.jwks_url
    return web_auth.WebAuth(
        provider=provider,
        keys=web_auth.KeySource(lambda: web_auth.http_get_json(jwks_url)),
        store=web_session.SessionStore(),
        events=events,
        curation=_curation_store(settings, drafts_dir),
    )


def _api(args: argparse.Namespace, settings: Settings) -> int:
    try:
        api_mod.check_host(args.host)
        token = api_mod.check_token(os.environ.get("BIOGEN_API_TOKEN"))
        static = web_static.load(Path(args.web_dir)) if args.web_dir else None
        web = _web_auth(settings, Path(args.drafts_dir))
        if web is not None and static is None:
            raise ValueError("login web (BIOGEN_OIDC_*) exige --web-dir")
    except ValueError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
    try:
        snap = snapshot_mod.build(settings)
        server = api_mod.make_server(snap, token, args.host, args.port, static=static, web=web)
        with _open_audit(settings) as audit:
            audit.append(
                f"api-{snap.snapshot_id[:12]}",
                "api.started",
                {
                    "snapshot_id": snap.snapshot_id,
                    "host": args.host,
                    "port": args.port,
                    "web": static is not None,
                    "login": web is not None,
                },
            )
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    port = server.server_address[1]
    url = f"http://{args.host}:{port}/v1/"
    _emit({"status": "serving", "url": url, "snapshot_id": snap.snapshot_id})
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return EXIT_OK


def _write(path: str, text: str) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")


def _dashboard(args: argparse.Namespace, settings: Settings) -> int:
    try:
        snap = snapshot_mod.build(settings)
        _write(args.out, dashboard_mod.render(snap))
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    _emit({"status": "completed", "html": args.out, "snapshot_id": snap.snapshot_id})
    return EXIT_OK


def _export(args: argparse.Namespace, settings: Settings) -> int:
    try:
        snap = snapshot_mod.build(settings)
        env = export_mod.envelope(snap, occurred_at=snap.built_at)
        _write(args.out, json.dumps(env, ensure_ascii=False, indent=2) + "\n")
        with _open_audit(settings) as audit:
            audit.append(
                env["run_id"],
                "export.written",
                {
                    "payload_sha256": env["payload_sha256"],
                    "path": args.out,
                    "schema_version": env["schema_version"],
                },
            )
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    _emit(
        {
            "status": "completed",
            "json": args.out,
            "payload_sha256": env["payload_sha256"],
            "transmitted": False,
        }
    )
    return EXIT_OK


def _audit(args: argparse.Namespace, settings: Settings) -> int:
    path, key_path = Path(settings.audit_path), settings.audit_key()
    if args.audit_cmd == "anchor":
        out = Path(args.out)
        if out.exists():
            _emit({"status": "error", "error": f"âncora já existe: {out}"})
            return EXIT_FAIL
        new_key = load_or_create_key(key_path, path)
        anchor = make_anchor(path, new_key, created_at=_utc_now())
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(anchor, indent=2) + "\n")
        with AuditLog(path, key=new_key) as audit:
            audit.append(
                f"anchor-{anchor['count']}",
                "audit.anchored",
                {"count": anchor["count"], "last_hash": anchor["last_hash"], "path": str(out)},
            )
        _emit({"status": "completed", "anchor": str(out), "count": anchor["count"]})
        return EXIT_OK
    key = load_key(key_path) if key_path.exists() else None
    anchor_doc = None
    if args.anchor is not None:
        try:
            anchor_doc = json.loads(Path(args.anchor).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            anchor_doc = None
        if not isinstance(anchor_doc, dict):
            _emit({"status": "invalid", "reason": "âncora ilegível", "anchor": args.anchor})
            return EXIT_FAIL
    v = check(path, key, anchor_doc)
    _emit(
        {
            "status": "ok" if v.ok else "invalid",
            "events": v.events,
            "legacy": v.legacy,
            "mac": "sem chave" if key is None else ("verificado" if v.ok else "falhou"),
            "anchor": None if anchor_doc is None else ("confere" if v.ok else "falhou"),
            "first_invalid": v.first_invalid,
            "reason": v.reason,
        }
    )
    return EXIT_OK if v.ok else EXIT_FAIL


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _backup(args: argparse.Namespace, settings: Settings) -> int:
    try:
        if args.backup_cmd == "create":
            stamp = _utc_now().replace("-", "").replace(":", "")
            dest, manifest = backup_mod.create(settings, Path(args.out), clock=lambda: stamp)
            digest = backup_mod.verify(dest).manifest_sha256
            out: dict[str, object] = {
                "status": "completed",
                "backup": str(dest),
                "files": len(manifest["files"]),
                "manifest_sha256": digest,
            }
            event = "backup.created"
            data: dict[str, object] = {"path": str(dest), "manifest_sha256": digest}
        elif args.backup_cmd == "verify":
            report = backup_mod.verify(Path(args.dir))
            out = {
                "status": "ok" if report.ok else "invalid",
                "files": report.files,
                "manifest_sha256": report.manifest_sha256,
                "problems": report.problems,
            }
            event = "backup.verified"
            data = {"path": args.dir, "ok": report.ok, "manifest_sha256": report.manifest_sha256}
        else:
            result = backup_mod.restore(Path(args.dir), Path(args.to))
            out = {"status": "completed", **result}
            event, data = "backup.restored", {"from": args.dir, "to": args.to}
    except (backup_mod.BackupError, OSError) as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    with _open_audit(settings) as audit:
        audit.append(f"backup-{_utc_now()}", event, data)
    _emit(out)
    return EXIT_OK if out["status"] != "invalid" else EXIT_FAIL


def _genotyped(settings: Settings) -> set[str] | None:
    """Chaves com genótipo (metadado) no inventário; None se não há inventário local."""
    path = Path(settings.inventory_path)
    if not path.exists():
        return None
    with Inventory(path) as inv:
        cultivars = build_report(inv, [])["cultivars"]
    return {k for k, c in cultivars.items() if c["genotype"]}


def _partner(args: argparse.Namespace, settings: Settings) -> int:
    try:
        if args.partner_cmd == "template":
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with out_path.open("x", encoding="utf-8", newline="\n") as fh:
                fh.write(partner_mod.template())
            _emit({"status": "completed", "template": str(out_path)})
            return EXIT_OK
        with Path(args.file).open("rb") as src:
            data = src.read(partner_mod.MAX_BYTES + 1)
        out = partner_mod.check(data, _genotyped(settings))
    except partner_mod.PartnerError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_FAIL
    except OSError as exc:
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
    with _open_audit(settings) as audit:
        event = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "status": out["status"],
            "rows": out["rows"],
            "problems": len(out["problems"]),
        }
        audit.append(f"partner-{_utc_now()}", "partner.checked", event)
    _emit(out)
    return EXIT_OK if out["status"] == "valid" else EXIT_FAIL


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
