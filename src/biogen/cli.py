"""CLI: `biogen version|check|route|ingest|catalog|kg`. Saída sempre JSON em stdout."""

import argparse
import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from biogen import __version__
from biogen.audit import AuditLog
from biogen.budget import Ledger
from biogen.catalog import Catalog
from biogen.config import ConfigError, Settings
from biogen.ingest.http import HttpError, HttpLimits, SafeHttpClient
from biogen.ingest.openalex import API_HOST
from biogen.ingest.raw_store import RawStore, RawStoreError
from biogen.ingest.service import IngestContext, ingest_openalex, replay_raw
from biogen.kg import GraphError
from biogen.kg_build import LEXICON_VERSION, build_graph, mentions_are_grounded
from biogen.kg_query import query_mentions
from biogen.kg_store import load as kg_load
from biogen.kg_store import read_meta
from biogen.kg_store import save as kg_save
from biogen.policy import PolicyViolation
from biogen.router import Ambiguity, ModelRouter, Risk, RoutingDenied, TaskKind, TaskProfile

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
    return p


def _per_page(value: str) -> int:
    n = int(value)
    if not 1 <= n <= CLI_MAX_PER_PAGE:
        raise argparse.ArgumentTypeError(f"--per-page deve estar entre 1 e {CLI_MAX_PER_PAGE}")
    return n


def _ingest(args: argparse.Namespace, settings: Settings) -> int:
    if args.ingest_cmd == "openalex" and not settings.ingest_network_enabled:
        _emit(
            {
                "status": "denied",
                "error": "rede de ingestão desabilitada (BIOGEN_INGEST_NETWORK_ENABLED=false)",
            }
        )
        return EXIT_NETWORK_OFF
    store = RawStore(Path(settings.raw_dir))
    with (
        Catalog(Path(settings.catalog_path)) as catalog,
        AuditLog(Path(settings.audit_path)) as audit,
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
    }
    return handlers[args.cmd](args, settings)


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


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
