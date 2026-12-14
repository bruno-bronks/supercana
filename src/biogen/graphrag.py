"""GraphRAG local: entidades → busca híbrida → vizinhança limitada → evidência ou abstenção.

INV-25: todo resultado é publicação do corpus com evidência de SHA-256 conferido, e a
expansão é limitada e termina em grafos com ciclos. INV-27: a síntese por LLM é só
planejada (router + orçamento). Nenhuma API é chamada e o ledger não é cobrado.
A resposta é extrativa: títulos citados com a evidência que os sustenta.
"""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from biogen import __version__
from biogen.budget import Ledger, Usage
from biogen.kg import ENCODING, EdgeStatus, EntityType, KnowledgeGraph
from biogen.kg_build import LEXICON_VERSION, match_terms, title_evidence_id
from biogen.router import ModelRouter, TaskKind, TaskProfile
from biogen.search import (
    CANDIDATES,
    HybridSearcher,
    QueryError,
    corpus_fingerprint,
    coverage,
    rrf,
    tokens,
    validate_k,
    validate_query,
)
from biogen.tokens import estimate_tokens

DEFAULT_DEPTH = 0  # benchmark Sprint 3: expansão por MENTIONS piorou nDCG (0,80 → 0,44)
MAX_DEPTH = 3
DEFAULT_GRAPH_LIMIT = 20
MAX_GRAPH_LIMIT = 50
MIN_COVERAGE = 0.5
SYNTHESIS_OUTPUT_TOKENS = 1000
_EXPANDABLE = frozenset({EdgeStatus.PROPOSED, EdgeStatus.APPROVED})

NOTE = (
    "Resposta extrativa: lista de títulos com evidência verificada. Menções no título não "
    "são associação nem causalidade; arestas 'proposed' não foram revisadas."
)


@dataclass(frozen=True, slots=True)
class Options:
    k: int = 10
    depth: int = DEFAULT_DEPTH
    graph_limit: int = DEFAULT_GRAPH_LIMIT

    def validated(self) -> "Options":
        validate_k(self.k)
        if not 0 <= self.depth <= MAX_DEPTH:
            raise QueryError(f"depth deve estar entre 0 e {MAX_DEPTH}")
        if not 1 <= self.graph_limit <= MAX_GRAPH_LIMIT:
            raise QueryError(f"graph_limit deve estar entre 1 e {MAX_GRAPH_LIMIT}")
        return self


@dataclass(slots=True)
class GraphView:
    """Adjacência publicação ↔ entidade das arestas expansíveis (não rejeitadas)."""

    pub_to_ent: dict[str, set[str]] = field(default_factory=dict)
    ent_to_pub: dict[str, set[str]] = field(default_factory=dict)

    @classmethod
    def of(cls, g: KnowledgeGraph) -> "GraphView":
        v = cls()
        for eid in sorted(g.edge_ids()):
            e = g.edge(eid)
            subj = g.entity(e.subject) if e is not None else None
            if e is None or subj is None or subj.type is not EntityType.PUBLICATION:
                continue
            if e.status not in _EXPANDABLE:
                continue
            v.pub_to_ent.setdefault(e.subject, set()).add(e.object)
            v.ent_to_pub.setdefault(e.object, set()).add(e.subject)
        return v


def expand(view: GraphView, seeds: Iterable[str], depth: int) -> dict[str, int]:
    """Nível (1..depth) em que cada publicação foi alcançada a partir das entidades."""
    level: dict[str, int] = {}
    frontier = sorted(set(seeds))
    seen = set(frontier)
    for lvl in range(1, depth + 1):
        pubs = sorted({p for e in frontier for p in view.ent_to_pub.get(e, ())} - level.keys())
        for p in pubs:
            level[p] = lvl
        frontier = sorted({e for p in pubs for e in view.pub_to_ent.get(p, ())} - seen)
        seen.update(frontier)
        if not frontier:
            break
    return level


def graph_ranking(view: GraphView, entities: list[str], depth: int, limit: int) -> list[str]:
    level = expand(view, entities, depth)
    wanted = set(entities)

    def key(p: str) -> tuple[int, int, str]:
        return (-len(view.pub_to_ent.get(p, set()) & wanted), level[p], p)

    return sorted(level, key=key)[:limit]


def _evidence(g: KnowledgeGraph, pub_id: str, view: GraphView) -> list[dict[str, Any]]:
    ids = {title_evidence_id(pub_id)}
    for ent in view.pub_to_ent.get(pub_id, ()):
        for e in g.edges_to(ent):
            if e.subject == pub_id:
                ids.update(e.support)
    out = []
    for ev_id in sorted(ids):
        ev = g.evidence(ev_id)
        if ev is None:
            continue
        ok = hashlib.sha256(ev.excerpt.encode(ENCODING)).hexdigest() == ev.sha256
        out.append(
            {
                "id": ev.id,
                "source": ev.source_id,
                "locator": ev.locator,
                "excerpt": ev.excerpt,
                "sha256": ev.sha256,
                "verified": ok,
            }
        )
    return out


@dataclass(frozen=True, slots=True)
class SynthesisPlanner:
    """Planeja a síntese por LLM sem executá-la (INV-27)."""

    router: ModelRouter
    ledger: Ledger
    external_enabled: bool

    def plan(self, context: str) -> dict[str, Any]:
        profile = TaskProfile(
            TaskKind.SCIENTIFIC_SYNTHESIS,
            input_tokens=estimate_tokens(context),
            max_output_tokens=SYNTHESIS_OUTPUT_TOKENS,
        )
        d = self.router.route(profile)  # risco baixo: o teto limita, nunca nega
        usage = Usage(
            llm_calls=1,
            input_tokens=profile.input_tokens,
            output_tokens=profile.max_output_tokens,
            cost_micro_usd=d.estimated_cost_micro_usd,
        )
        fits = self.ledger.can_afford(usage)
        if not self.external_enabled:
            reason = "API externa desabilitada (BIOGEN_EXTERNAL_API_ENABLED=false)"
        elif not fits:
            reason = "orçamento insuficiente para a estimativa"
        else:
            reason = "cliente de LLM não implementado (Sprint 3): resposta só extrativa"
        return {
            "performed": False,
            "reason": reason,
            "fits_budget": fits,
            "routing": d.as_dict(),
        }


def answer(
    query: str,
    g: KnowledgeGraph,
    searcher: HybridSearcher,
    opts: Options | None = None,
    planner: SynthesisPlanner | None = None,
) -> dict[str, Any]:
    text = validate_query(query)
    opts = (opts or Options()).validated()
    view = GraphView.of(g)
    q_tokens = tokens(text)
    entities = sorted({t.entity_id for t in match_terms(text) if g.entity(t.entity_id)})
    base: dict[str, Any] = {
        "query": text,
        "entities": entities,
        "options": {"k": opts.k, "depth": opts.depth, "graph_limit": opts.graph_limit},
        "note": NOTE,
    }

    def abstain(reason: str) -> dict[str, Any]:
        return {**base, "status": "abstained", "reason": reason, "results": [], "synthesis": None}

    if not q_tokens:
        return abstain("consulta sem termos úteis")
    lex = [h.doc_id for h in searcher.lexical.search(text, CANDIDATES)]
    vec = [h.doc_id for h in searcher.vector.search(text, CANDIDATES)]
    gra = graph_ranking(view, entities, opts.depth, opts.graph_limit)
    fused = [h for h in rrf([lex, vec, gra]) if h.doc_id in searcher.docs]
    if not entities:
        top = [searcher.docs[h.doc_id].title for h in fused[: opts.k]]
        if max((coverage(q_tokens, t) for t in top), default=0.0) < MIN_COVERAGE:
            return abstain("fora do escopo do corpus (nenhuma entidade e cobertura baixa)")
    rank = {
        name: {d: i for i, d in enumerate(lst, 1)}
        for name, lst in (("lexical", lex), ("vector", vec), ("graph", gra))
    }
    results: list[dict[str, Any]] = []
    for h in fused:
        evidence = _evidence(g, h.doc_id, view)
        if not any(e["verified"] for e in evidence):
            continue  # sem evidência verificada não há resposta (INV-25)
        doc = searcher.docs[h.doc_id]
        results.append(
            {
                "rank": len(results) + 1,
                "publication": doc.id,
                "openalex_id": doc.openalex_id,
                "title": doc.title,
                "year": doc.year,
                "score": round(h.score, 6),
                "signals": {n: rank[n].get(doc.id) for n in ("lexical", "vector", "graph")},
                "mentions": sorted(view.pub_to_ent.get(doc.id, set()) & set(entities)),
                "evidence": evidence,
            }
        )
        if len(results) == opts.k:
            break
    if not results:
        return abstain("nenhum resultado com evidência verificada")
    context = "\n".join(str(r["title"]) for r in results)
    synthesis = planner.plan(context) if planner is not None else None
    return {
        **base,
        "status": "answered",
        "reason": None,
        "results": results,
        "synthesis": synthesis,
    }


def cache_payload(
    query: str,
    g: KnowledgeGraph,
    searcher: HybridSearcher,
    opts: Options,
    planner: SynthesisPlanner | None,
) -> dict[str, object]:
    """Tudo que determina a resposta (INV-26): mudou algo, muda a chave do cache."""
    return {
        "kind": "graphrag.answer",
        "query": validate_query(query),
        "options": [opts.k, opts.depth, opts.graph_limit],
        "corpus": corpus_fingerprint(searcher.docs.values()),
        "graph": hashlib.sha256(g.export_json().encode(ENCODING)).hexdigest(),
        "lexicon": LEXICON_VERSION,
        "code": __version__,
        "planner": None
        if planner is None
        else [
            planner.external_enabled,
            planner.router.max_tier.name,
            planner.ledger.remaining().cost_micro_usd,
        ],
    }
