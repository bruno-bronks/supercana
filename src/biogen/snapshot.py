"""Instantâneo imutável servido pela API e pelo dashboard (Sprint 7; INV-42).

Lê inventário, catálogo, grafo, registro de hipóteses e auditoria uma única vez, calcula
priorização e gate, e congela o resultado. Sem rede. Dados novos exigem novo instantâneo.
"""

import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from biogen import baseline_gate, hypotheses, markers, prioritize
from biogen.audit import AuditKeyError, check, load_key
from biogen.catalog import Catalog
from biogen.config import Settings
from biogen.inventory import Inventory
from biogen.inventory_report import build_report
from biogen.jsonl import lines as jsonl_lines
from biogen.kg import KnowledgeGraph
from biogen.kg_build import publication_ref
from biogen.kg_store import load as kg_load
from biogen.search import HybridSearcher, corpus_fingerprint, docs_from_rows

HYPOTHESES_PATH = "data/hypotheses/registry.jsonl"
PUBLICATION_FIELDS = (
    "title",
    "year",
    "venue",
    "work_type",
    "doi",
    "pmid",
    "openalex_id",
    "source",
    "source_url",
    "content_license",
    "license_status",
    "metadata_license",
    "is_oa",
    "raw_sha256",
)
_PAID_EVENT_PREFIXES = ("llm.", "external_api.")


@dataclass(frozen=True, slots=True)
class Snapshot:
    snapshot_id: str
    built_at: str
    report: Mapping[str, Any]
    publications: Mapping[str, Mapping[str, Any]]
    graph: KnowledgeGraph | None
    searcher: HybridSearcher
    hypotheses: tuple[Mapping[str, Any], ...]
    hypotheses_status: str
    priorities: Mapping[str, Any]
    baseline: Mapping[str, Any]
    metrics: Mapping[str, Any]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _none(value: object) -> object:
    return None if value in (None, "") else value


def publications(rows: Iterable[Mapping[str, object]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        pub_id, _ = publication_ref(row)
        out[pub_id] = {"id": pub_id, **{f: _none(row.get(f)) for f in PUBLICATION_FIELDS}}
    return dict(sorted(out.items()))


def audit_metrics(path: Path, settings: Settings) -> dict[str, Any]:
    """Custos e auditoria vistos pela trilha; não inventa custo que não foi registrado."""
    events: Counter[str] = Counter()
    if path.exists():
        for line in jsonl_lines(path.read_text(encoding="utf-8")):
            try:
                events[str(json.loads(line).get("event"))] += 1
            except (json.JSONDecodeError, AttributeError):
                events["<ilegível>"] += 1
    key_path = (
        Path(settings.audit_key_path) if settings.audit_key_path else path.with_suffix(".key")
    )
    try:
        key = load_key(key_path) if key_path.exists() else None
        verification = check(path, key)
        ok, bad = verification.ok, verification.first_invalid
    except AuditKeyError:
        ok, bad = False, None
    paid = sum(n for e, n in events.items() if e.startswith(_PAID_EVENT_PREFIXES))
    return {
        "audit_events": sum(events.values()),
        "audit_events_by_type": dict(sorted(events.items())),
        "audit_chain_ok": ok,
        "audit_first_invalid_line": bad,
        "paid_llm_events": paid,
        "external_api_enabled": settings.external_api_enabled,
        "external_budget_micro_usd": settings.external_budget_micro_usd,
        "note": (
            "Custos vêm só da trilha de auditoria; nenhum evento de chamada paga registrado "
            "significa custo externo zero nas execuções auditadas, não nas demais."
        ),
    }


def _hypotheses(
    path: Path, pubs: set[str], accessions: set[tuple[str, str]]
) -> tuple[tuple[Mapping[str, Any], ...], str, str]:
    if not path.exists():
        return (), "ausente", _sha("")
    text = path.read_text(encoding="utf-8")
    try:
        items = hypotheses.validate(hypotheses.parse(text), pubs, accessions)
    except hypotheses.HypothesisError as exc:
        return (), f"inválido: {exc}", _sha(text)
    return tuple(hypotheses.as_dict(h) for h in items), "válido", _sha(text)


def assemble(  # noqa: PLR0913  # só nomeados; montagem pura para testes
    *,
    report: Mapping[str, Any],
    catalog_rows: list[dict[str, Any]],
    graph: KnowledgeGraph | None,
    hyps: tuple[tuple[Mapping[str, Any], ...], str, str],
    observations: list[Any],
    metrics: Mapping[str, Any],
    built_at: str,
    samples: int = prioritize.SAMPLES,
    panels: Iterable[baseline_gate.Panel] = (),
    links: Iterable[baseline_gate.Link] = (),
) -> Snapshot:
    """Montagem pura (sem disco), usada pelo `build` e pelos testes."""
    searcher = HybridSearcher(docs_from_rows(catalog_rows))
    pri = prioritize.prioritize(report, samples=samples)
    base = baseline_gate.assess(report, observations, panels, links)
    graph_sha = _sha(graph.export_json()) if graph is not None else None
    inputs = {
        "inventory": pri["input_sha256"],
        "baseline": base["input_sha256"],
        "catalog": corpus_fingerprint(searcher.docs.values()),
        "graph": graph_sha,
        "hypotheses": hyps[2],
    }
    return Snapshot(
        snapshot_id=_sha(_canonical(inputs)),
        built_at=built_at,
        report=report,
        publications=publications(catalog_rows),
        graph=graph,
        searcher=searcher,
        hypotheses=hyps[0],
        hypotheses_status=hyps[1],
        priorities=pri,
        baseline=base,
        metrics=metrics,
    )


def build(
    settings: Settings,
    *,
    hypotheses_path: Path = Path(HYPOTHESES_PATH),
    clock: Callable[[], str] = _utc_now,
) -> Snapshot:
    with (
        Inventory(Path(settings.inventory_path)) as inv,
        Catalog(Path(settings.catalog_path)) as catalog,
    ):
        rows = catalog.dump()
        report = build_report(inv, rows)
        observations = inv.observations()
        accessions = inv.accessions()
        panels, links = markers.gate_inputs(inv, Path(settings.markers_dir))
    kg_path = Path(settings.kg_path)
    graph = kg_load(kg_path) if kg_path.exists() else None
    pubs = {publication_ref(r)[0] for r in rows}
    return assemble(
        report=report,
        catalog_rows=rows,
        graph=graph,
        hyps=_hypotheses(hypotheses_path, pubs, accessions),
        observations=observations,
        metrics=audit_metrics(Path(settings.audit_path), settings),
        built_at=clock(),
        panels=panels,
        links=links,
    )
