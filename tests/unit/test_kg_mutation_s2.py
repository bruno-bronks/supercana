"""Sprint 2 — testes derivados de mutantes sobreviventes em kg, kg_build, kg_query e kg_store."""

import hashlib
from pathlib import Path

from biogen.kg import (
    GRAPHML_NS,
    Edge,
    EdgeStatus,
    Entity,
    EntityType,
    Evidence,
    KnowledgeGraph,
    Predicate,
)
from biogen.kg_build import build_graph, mentions_are_grounded
from biogen.kg_query import query_mentions
from biogen.kg_store import load, save


def ev(eid: str, text: str) -> Evidence:
    return Evidence(eid, "src", "title", text, hashlib.sha256(text.encode()).hexdigest())


def two_evidence_graph() -> KnowledgeGraph:
    g = KnowledgeGraph()
    g.add_entity(Entity("pub:1", EntityType.PUBLICATION, "P"))
    g.add_entity(Entity("trait:fiber", EntityType.TRAIT, "fibra"))
    g.add_evidence(ev("e1", "fiber one"))
    g.add_evidence(ev("e2", "fiber two"))
    g.add_edge(Edge("m", "pub:1", Predicate.MENTIONS, "trait:fiber", frozenset({"e2", "e1"})))
    return g


def test_default_reason_is_empty() -> None:
    g = two_evidence_graph()
    g.set_status("m", EdgeStatus.REJECTED)
    assert g.history("m")[-1].reason == ""


def test_graphml_default_namespace_attributes_and_support_separator() -> None:
    xml = two_evidence_graph().export_graphml()
    assert f'<graphml xmlns="{GRAPHML_NS}">' in xml
    assert "ns0:" not in xml
    assert '<key id="type" for="node" attr.name="type" attr.type="string" />' in xml
    assert '<data key="support">e1 e2</data>' in xml


def test_grounding_ignores_other_predicates_and_checks_all_mentions() -> None:
    g = build_graph(
        [{"doi": "10.1234/a", "pmid": None, "openalex_id": "W1", "title": "Energy cane fiber"}]
    )
    pub = "pub:doi:10.1234/a"
    ev_id = f"ev:{pub}:title"
    g.add_entity(Entity("a:outro", EntityType.TRAIT, "outro"))
    # aresta não-MENTIONS, com id que ordena antes das demais
    g.add_edge(Edge("a-first", pub, Predicate.SUPPORTED_BY, "a:outro", frozenset({ev_id})))
    assert mentions_are_grounded(g)
    g.add_entity(Entity("species:saccharum_robustum", EntityType.SPECIES, "S. robustum"))
    g._edges["z-bad"] = Edge(
        "z-bad", pub, Predicate.MENTIONS, "species:saccharum_robustum", frozenset({ev_id})
    )
    assert not mentions_are_grounded(g)  # continua após a aresta não-MENTIONS


def test_query_ignores_non_mentions_and_skips_non_publications_and_missing_evidence() -> None:
    g = two_evidence_graph()
    g.add_entity(Entity("a:not-pub", EntityType.TRAIT, "x"))
    g.add_entity(Entity("pub:2", EntityType.PUBLICATION, "P2"))
    g.add_edge(Edge("a", "a:not-pub", Predicate.MENTIONS, "trait:fiber", frozenset({"e1"})))
    g.add_edge(Edge("s", "pub:2", Predicate.SUPPORTED_BY, "trait:fiber", frozenset({"e2"})))
    del g._evidence["e1"]  # evidência ausente, ordenada antes de e2
    r = query_mentions(g, ["trait:fiber"])
    assert [x["publication"] for x in r["results"]] == ["pub:1"]
    assert [e["id"] for e in r["results"][0]["evidence"]] == ["e2"]


def test_save_creates_nested_parents(tmp_path: Path) -> None:
    g = two_evidence_graph()
    p = tmp_path / "a" / "b" / "kg.sqlite"
    save(g, p)
    assert load(p).export_json() == g.export_json()
