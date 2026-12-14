"""Valores exatos do GraphRAG (fecham lacunas apontadas pelo teste de mutação)."""

import hashlib
import re

import pytest

from biogen import __version__
from biogen.budget import Ledger, Limits
from biogen.graphrag import (
    DEFAULT_GRAPH_LIMIT,
    MAX_DEPTH,
    MAX_GRAPH_LIMIT,
    NOTE,
    SYNTHESIS_OUTPUT_TOKENS,
    GraphView,
    Options,
    SynthesisPlanner,
    answer,
    cache_payload,
)
from biogen.kg import (
    ENCODING,
    Edge,
    EdgeStatus,
    Entity,
    EntityType,
    Evidence,
    KnowledgeGraph,
    Predicate,
)
from biogen.kg_build import LEXICON_VERSION, build_graph
from biogen.router import ModelRouter, TaskKind, TaskProfile, Tier
from biogen.search import Doc, HybridSearcher, QueryError, corpus_fingerprint, docs_from_rows
from biogen.tokens import estimate_tokens

ROWS = [
    {"openalex_id": "W1", "doi": "10.1234/a", "pmid": None, "title": "Energy cane biomass yield",
     "year": 2014},
    {"openalex_id": "W2", "doi": "10.1234/b", "pmid": None,
     "title": "Lignin structure of sugarcane bagasse", "year": 2003},
    {"openalex_id": "W5", "doi": None, "pmid": None, "title": "Lignin and fiber of energy cane",
     "year": 2020},
    {"openalex_id": "W6", "doi": None, "pmid": None, "title": "Quantum annealing hardware",
     "year": 2019},
]  # fmt: skip

W2 = "pub:doi:10.1234/b"
ANSWER_KEYS = {"query", "entities", "options", "note", "status", "reason", "results", "synthesis"}
RESULT_KEYS = {
    "rank", "publication", "openalex_id", "title", "year", "score", "signals", "mentions",
    "evidence",
}  # fmt: skip


def exact(msg: str) -> str:
    return f"^{re.escape(msg)}$"


@pytest.fixture
def g() -> KnowledgeGraph:
    return build_graph(ROWS)


@pytest.fixture
def s() -> HybridSearcher:
    return HybridSearcher(docs_from_rows(ROWS))


def _ev(id_: str, excerpt: str) -> Evidence:
    return Evidence(id_, "src", "p1", excerpt, hashlib.sha256(excerpt.encode()).hexdigest())


# --- opções --------------------------------------------------------------------------


def test_option_bounds_are_inclusive() -> None:
    top = MAX_GRAPH_LIMIT
    bounds = [Options(depth=MAX_DEPTH), Options(graph_limit=1), Options(graph_limit=top)]
    for o in bounds:
        assert o.validated() == o


def test_option_messages() -> None:
    with pytest.raises(QueryError, match=exact(f"depth deve estar entre 0 e {MAX_DEPTH}")):
        Options(depth=-1).validated()
    msg = f"graph_limit deve estar entre 1 e {MAX_GRAPH_LIMIT}"
    with pytest.raises(QueryError, match=exact(msg)):
        Options(graph_limit=0).validated()


# --- visão do grafo ----------------------------------------------------------------


def test_graph_view_skips_without_stopping(g: KnowledgeGraph) -> None:
    before = GraphView.of(g)
    g.add_entity(Entity("trait:a", EntityType.TRAIT, "a"))
    g.add_evidence(_ev("ev:a", "a"))
    # id ordenado antes de todas as arestas de publicação, sujeito não é publicação
    g.add_edge(Edge("a-first", "trait:a", Predicate.ASSOCIATED_WITH, "trait:lignin",
                    frozenset({"ev:a"})))  # fmt: skip
    assert GraphView.of(g) == before
    first = min(e for e in g.edge_ids() if e.startswith("pub:"))
    g.set_status(first, EdgeStatus.REJECTED, "revisor")
    after = GraphView.of(g)
    pub, _, ent = first.split("|")
    assert ent not in after.pub_to_ent.get(pub, set())
    assert sum(map(len, after.pub_to_ent.values())) == sum(map(len, before.pub_to_ent.values())) - 1


# --- evidência ----------------------------------------------------------------------


def test_title_evidence_alone_supports_publication_without_mentions(
    g: KnowledgeGraph, s: HybridSearcher
) -> None:
    r = answer("quantum annealing hardware", g, s)
    assert r["status"] == "answered"
    assert r["entities"] == []
    top = r["results"][0]
    assert top["openalex_id"] == "W6"
    assert top["mentions"] == []
    assert [e["id"] for e in top["evidence"]] == ["ev:pub:openalex:W6:title"]


def test_evidence_records_are_exact_and_include_edge_support(
    g: KnowledgeGraph, s: HybridSearcher
) -> None:
    g.add_evidence(_ev("ev:extra", "lignin quantified by NMR"))
    g.add_edge(Edge("extra", W2, Predicate.MENTIONS, "trait:lignin", frozenset({"ev:extra"})))
    r = answer("lignin sugarcane bagasse", g, s)
    top = r["results"][0]
    assert top["publication"] == W2
    title = "Lignin structure of sugarcane bagasse"
    assert top["evidence"] == [
        {
            "id": "ev:extra",
            "source": "src",
            "locator": "p1",
            "excerpt": "lignin quantified by NMR",
            "sha256": hashlib.sha256(b"lignin quantified by NMR").hexdigest(),
            "verified": True,
        },
        {
            "id": f"ev:{W2}:title",
            "source": "https://doi.org/10.1234/b",
            "locator": "title",
            "excerpt": title,
            "sha256": hashlib.sha256(title.encode()).hexdigest(),
            "verified": True,
        },
    ]


# --- resposta -----------------------------------------------------------------------


def test_answer_shape_options_score_and_mentions(g: KnowledgeGraph, s: HybridSearcher) -> None:
    r = answer("lignin", g, s)
    assert set(r) == ANSWER_KEYS
    assert r["options"] == {"k": 10, "depth": 0, "graph_limit": DEFAULT_GRAPH_LIMIT}
    assert r["note"] == NOTE
    assert r["entities"] == ["trait:lignin"]
    for x in r["results"]:
        assert set(x) == RESULT_KEYS
        assert x["mentions"] == ["trait:lignin"]  # interseção, não união
        ranks = [v for v in x["signals"].values() if v is not None]
        assert x["score"] == round(sum(1 / (60 + v) for v in ranks), 6)
    w2 = next(x for x in r["results"] if x["publication"] == W2)
    assert w2["year"] == 2003


@pytest.mark.parametrize(
    ("q", "reason"),
    [
        ("of the and", "consulta sem termos úteis"),
        ("zzqv wwkx", "fora do escopo do corpus (nenhuma entidade e cobertura baixa)"),
    ],
)
def test_abstention_shape_and_exact_reason(
    g: KnowledgeGraph, s: HybridSearcher, q: str, reason: str
) -> None:
    r = answer(q, g, s)
    assert set(r) == ANSWER_KEYS
    got = (r["status"], r["reason"], r["results"], r["synthesis"])
    assert got == ("abstained", reason, [], None)


def test_coverage_exactly_at_threshold_answers(g: KnowledgeGraph, s: HybridSearcher) -> None:
    r = answer("structure zzqv", g, s)  # 1 de 2 termos no título de W2: cobertura 0,5
    assert r["entities"] == []
    assert r["status"] == "answered"


def test_unsupported_hit_is_skipped_not_fatal(g: KnowledgeGraph) -> None:
    extra = Doc("pub:openalex:W9", "Lignin lignin lignin bagasse", "W9", 2001)
    s = HybridSearcher([extra, *docs_from_rows(ROWS)])
    r = answer("lignin bagasse", g, s)
    assert r["status"] == "answered"
    ids = [x["openalex_id"] for x in r["results"]]
    assert "W9" not in ids
    assert "W2" in ids


def test_no_verified_result_abstains_with_exact_reason(g: KnowledgeGraph) -> None:
    s = HybridSearcher([Doc("pub:openalex:W9", "Lignin bagasse", "W9", 2001)])
    r = answer("lignin bagasse", g, s)
    assert (r["status"], r["reason"]) == ("abstained", "nenhum resultado com evidência verificada")


def test_graph_limit_bounds_graph_signal(g: KnowledgeGraph, s: HybridSearcher) -> None:
    r = answer("energy cane", g, s, Options(depth=1, graph_limit=1))
    assert sum(x["signals"]["graph"] is not None for x in r["results"]) == 1


# --- planejamento da síntese --------------------------------------------------------


def _profile_for(r: dict[str, object]) -> TaskProfile:
    results = r["results"]
    assert isinstance(results, list)
    context = "\n".join(str(x["title"]) for x in results)
    return TaskProfile(
        TaskKind.SCIENTIFIC_SYNTHESIS,
        input_tokens=estimate_tokens(context),
        max_output_tokens=SYNTHESIS_OUTPUT_TOKENS,
    )


def _limits(prof: TaskProfile, cost: int, **minus: int) -> Limits:
    base = {
        "steps": 0,
        "llm_calls": 1,
        "input_tokens": prof.input_tokens,
        "output_tokens": prof.max_output_tokens,
        "retries": 0,
        "cost_micro_usd": cost,
    }
    return Limits(**{k: v - minus.get(k, 0) for k, v in base.items()})


@pytest.mark.parametrize(
    "dim", [None, "llm_calls", "input_tokens", "output_tokens", "cost_micro_usd"]
)
def test_plan_estimates_from_cited_titles_and_fits_exactly(
    g: KnowledgeGraph, s: HybridSearcher, dim: str | None
) -> None:
    router = ModelRouter(max_tier=Tier.FRONTIER)
    prof = _profile_for(answer("lignin bagasse", g, s))
    assert prof.input_tokens > 0
    cost = router.route(prof).estimated_cost_micro_usd
    assert cost > 0
    limits = _limits(prof, cost, **({dim: 1} if dim else {}))
    p = SynthesisPlanner(router, Ledger(limits), external_enabled=True)
    syn = answer("lignin bagasse", g, s, planner=p)["synthesis"]
    assert syn["routing"]["estimated_cost_micro_usd"] == cost
    assert syn["fits_budget"] is (dim is None)
    assert syn["reason"] == (
        "cliente de LLM não implementado (Sprint 3): resposta só extrativa"
        if dim is None
        else "orçamento insuficiente para a estimativa"
    )


def test_plan_reason_when_disabled_is_exact(g: KnowledgeGraph, s: HybridSearcher) -> None:
    p = SynthesisPlanner(ModelRouter(), Ledger(Limits(llm_calls=1)), external_enabled=False)
    syn = answer("lignin", g, s, planner=p)["synthesis"]
    assert syn["reason"] == "API externa desabilitada (BIOGEN_EXTERNAL_API_ENABLED=false)"


# --- chave do cache -----------------------------------------------------------------


def test_cache_payload_is_exact(g: KnowledgeGraph, s: HybridSearcher) -> None:
    opts = Options(k=5, depth=1, graph_limit=7)
    common = {
        "kind": "graphrag.answer",
        "query": "lignin",
        "options": [5, 1, 7],
        "corpus": corpus_fingerprint(s.docs.values()),
        "graph": hashlib.sha256(g.export_json().encode(ENCODING)).hexdigest(),
        "lexicon": LEXICON_VERSION,
        "code": __version__,
    }
    assert cache_payload(" lignin ", g, s, opts, None) == {**common, "planner": None}
    ledger = Ledger(Limits(cost_micro_usd=42))
    p = SynthesisPlanner(ModelRouter(max_tier=Tier.STANDARD), ledger, external_enabled=True)
    assert cache_payload("lignin", g, s, opts, p) == {**common, "planner": [True, "STANDARD", 42]}
