"""INV-25 e INV-27 — GraphRAG fundamentado, limitado e sem chamada externa."""

import hashlib

import pytest

from biogen.budget import Ledger, Limits
from biogen.graphrag import (
    MAX_DEPTH,
    GraphView,
    Options,
    SynthesisPlanner,
    answer,
    expand,
    graph_ranking,
)
from biogen.kg import (
    Edge,
    EdgeStatus,
    Entity,
    EntityType,
    Evidence,
    KnowledgeGraph,
    Predicate,
)
from biogen.kg_build import build_graph
from biogen.router import ModelRouter, Tier
from biogen.search import Doc, HybridSearcher, QueryError, docs_from_rows

ROWS = [
    {
        "openalex_id": "W1",
        "doi": "10.1234/a",
        "pmid": None,
        "title": "Energy cane biomass yield",
        "year": 2014,
    },
    {
        "openalex_id": "W2",
        "doi": "10.1234/b",
        "pmid": None,
        "title": "Lignin structure of sugarcane bagasse",
        "year": 2003,
    },
    {
        "openalex_id": "W3",
        "doi": None,
        "pmid": None,
        "title": "Saccharum spontaneum genome",
        "year": 2018,
    },
    {
        "openalex_id": "W4",
        "doi": None,
        "pmid": None,
        "title": "Fiber content QTL in sugarcane",
        "year": 2008,
    },
    {
        "openalex_id": "W5",
        "doi": None,
        "pmid": None,
        "title": "Lignin and fiber of energy cane",
        "year": 2020,
    },
]


@pytest.fixture
def g() -> KnowledgeGraph:
    return build_graph(ROWS)


@pytest.fixture
def s() -> HybridSearcher:
    return HybridSearcher(docs_from_rows(ROWS))


def test_answers_with_verified_evidence_and_signals(g: KnowledgeGraph, s: HybridSearcher) -> None:
    r = answer("lignin in sugarcane bagasse", g, s)
    assert r["status"] == "answered"
    assert r["entities"] == ["species:saccharum_spp", "trait:lignin"]
    top = r["results"][0]
    assert top["openalex_id"] == "W2"
    assert top["mentions"] == ["species:saccharum_spp", "trait:lignin"]
    assert top["signals"]["lexical"] == 1
    assert top["evidence"][0]["locator"] == "title"
    assert top["evidence"][0]["excerpt"] == "Lignin structure of sugarcane bagasse"
    assert all(any(e["verified"] for e in x["evidence"]) for x in r["results"])
    assert [x["rank"] for x in r["results"]] == list(range(1, len(r["results"]) + 1))
    assert r["synthesis"] is None


@pytest.mark.parametrize(
    ("q", "reason"),
    [
        ("of the and", "consulta sem termos úteis"),
        ("malaria vaccine clinical trial", "fora do escopo"),
    ],
)
def test_abstains(g: KnowledgeGraph, s: HybridSearcher, q: str, reason: str) -> None:
    r = answer(q, g, s)
    assert r["status"] == "abstained"
    assert reason in r["reason"]
    assert r["results"] == []


def test_portuguese_entity_answers_and_graph_signal_by_depth(
    g: KnowledgeGraph, s: HybridSearcher
) -> None:
    d0 = answer("cana-energia", g, s)  # padrão: sem expansão (benchmark da Sprint 3)
    assert d0["status"] == "answered"
    assert d0["entities"] == ["species:saccharum_spp"]
    assert d0["options"]["depth"] == 0
    assert all(x["signals"]["graph"] is None for x in d0["results"])
    d1 = answer("cana-energia", g, s, Options(depth=1))
    assert {x["openalex_id"] for x in d1["results"]} >= {"W1", "W5"}
    assert any(x["signals"]["graph"] is not None for x in d1["results"])


def test_doc_outside_graph_is_never_returned(g: KnowledgeGraph) -> None:
    extra = Doc("pub:openalex:W9", "Lignin lignin lignin bagasse", "W9", 2001)
    s = HybridSearcher([*docs_from_rows(ROWS), extra])
    r = answer("lignin bagasse", g, s)
    assert "W9" not in {x["openalex_id"] for x in r["results"]}


def test_graph_pub_outside_corpus_is_never_returned(g: KnowledgeGraph) -> None:
    s = HybridSearcher(docs_from_rows(ROWS[:2]))
    r = answer("energy cane lignin fiber", g, s)
    assert {x["openalex_id"] for x in r["results"]} <= {"W1", "W2"}


def test_k_limits_results(g: KnowledgeGraph, s: HybridSearcher) -> None:
    r = answer("sugarcane energy cane", g, s, Options(k=2))
    assert len(r["results"]) == 2


def test_expand_levels_and_termination_on_cycles(g: KnowledgeGraph) -> None:
    v = GraphView.of(g)
    lvl1 = expand(v, ["trait:lignin"], 1)
    assert lvl1 == {"pub:doi:10.1234/b": 1, "pub:openalex:W5": 1}
    lvl2 = expand(v, ["trait:lignin"], 2)
    assert lvl2["pub:doi:10.1234/b"] == 1
    assert lvl2["pub:doi:10.1234/a"] == 2  # via energy cane (saccharum_spp)
    assert expand(v, ["trait:lignin"], 0) == {}
    assert expand(v, ["nada"], 3) == {}
    assert expand(v, ["trait:lignin"], MAX_DEPTH) == expand(v, ["trait:lignin"], 50)


def test_graph_ranking_prefers_more_entities_then_level(g: KnowledgeGraph) -> None:
    v = GraphView.of(g)
    ranked = graph_ranking(v, ["trait:lignin", "trait:fiber"], 2, 20)
    assert ranked[0] == "pub:openalex:W5"  # menciona as duas
    assert len(graph_ranking(v, ["species:saccharum_spp"], 2, 2)) == 2


def test_rejected_edges_are_not_expanded() -> None:
    g = build_graph(ROWS)
    eid = "pub:doi:10.1234/b|MENTIONS|trait:lignin"
    g.set_status(eid, EdgeStatus.REJECTED, "revisor")
    assert "pub:doi:10.1234/b" not in expand(GraphView.of(g), ["trait:lignin"], 1)


def test_graph_view_ignores_non_publication_subjects() -> None:
    g = KnowledgeGraph()
    g.add_entity(Entity("trait:a", EntityType.TRAIT, "a"))
    g.add_entity(Entity("trait:b", EntityType.TRAIT, "b"))
    g.add_evidence(Evidence("ev1", "src", "p1", "x", hashlib.sha256(b"x").hexdigest()))
    g.add_edge(Edge("a-b", "trait:a", Predicate.ASSOCIATED_WITH, "trait:b", frozenset({"ev1"})))
    v = GraphView.of(g)
    assert v.pub_to_ent == {}
    assert v.ent_to_pub == {}


@pytest.mark.parametrize(
    "opts",
    [
        Options(k=0),
        Options(depth=-1),
        Options(depth=MAX_DEPTH + 1),
        Options(graph_limit=0),
        Options(graph_limit=51),
    ],
)
def test_rejects_bad_options(g: KnowledgeGraph, s: HybridSearcher, opts: Options) -> None:
    with pytest.raises(QueryError):
        answer("lignin", g, s, opts)


def test_deterministic(g: KnowledgeGraph, s: HybridSearcher) -> None:
    s2 = HybridSearcher(list(reversed(docs_from_rows(ROWS))))
    assert answer("energy cane fiber", g, s) == answer("energy cane fiber", g, s2)


def _planner(enabled: bool, budget: int, max_tier: Tier = Tier.FRONTIER) -> SynthesisPlanner:
    ledger = Ledger(
        Limits(
            steps=10,
            llm_calls=3,
            input_tokens=24000,
            output_tokens=6000,
            retries=2,
            cost_micro_usd=budget,
        )
    )
    return SynthesisPlanner(ModelRouter(max_tier=max_tier), ledger, enabled)


@pytest.mark.parametrize(
    "case",
    [
        (False, 10_000_000, "API externa desabilitada", True),
        (True, 0, "orçamento insuficiente", False),
        (True, 10_000_000, "cliente de LLM não implementado", True),
    ],
)
def test_synthesis_is_planned_never_performed(
    g: KnowledgeGraph, s: HybridSearcher, case: tuple[bool, int, str, bool]
) -> None:
    enabled, budget, reason, fits = case
    p = _planner(enabled, budget)
    before = p.ledger.remaining()
    r = answer("lignin bagasse", g, s, planner=p)
    syn = r["synthesis"]
    assert syn["performed"] is False
    assert reason in syn["reason"]
    assert syn["fits_budget"] is fits
    assert syn["routing"]["model_id"] == "claude-opus-5-5"  # síntese científica → advanced
    assert p.ledger.remaining() == before  # INV-27: nada é cobrado


def test_synthesis_respects_tier_ceiling(g: KnowledgeGraph, s: HybridSearcher) -> None:
    p = _planner(True, 10_000_000, max_tier=Tier.LIGHT)
    syn = answer("lignin bagasse", g, s, planner=p)["synthesis"]
    assert syn["performed"] is False
    assert syn["routing"]["model_id"] == "claude-haiku-5-5"
    assert any("teto" in r for r in syn["routing"]["reasons"])
