"""REQ: RF03 — grafo científico com evidência obrigatória (INV-01, INV-02, INV-06)."""

import hashlib
import json

import pytest

from biogen.kg import (
    Edge,
    EdgeStatus,
    Evidence,
    GraphError,
    KnowledgeGraph,
    Predicate,
)

FIXTURE_NOTE = "FIXTURE SINTÉTICA — não é evidência científica"


def ev(eid: str, text: str = FIXTURE_NOTE) -> Evidence:
    return Evidence(eid, "src-fixture", "p.1", text, hashlib.sha256(text.encode()).hexdigest())


def edge(eid: str, support: frozenset[str]) -> Edge:
    return Edge(eid, "cultivar:X", Predicate.ASSOCIATED_WITH, "trait:fibra", support)


def test_edge_requires_existing_non_empty_support() -> None:
    g = KnowledgeGraph()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    with pytest.raises(GraphError, match="sem evidência"):
        g.add_edge(edge("r2", frozenset()))
    with pytest.raises(GraphError, match="inexistente"):
        g.add_edge(edge("r3", frozenset({"e1", "e404"})))
    assert g.edge_ids() == {"r1"}


def test_evidence_hash_must_match_excerpt() -> None:
    bad = Evidence("e1", "s", "p.1", "texto", "0" * 64)
    with pytest.raises(GraphError, match="hash"):
        KnowledgeGraph().add_evidence(bad)


def test_evidence_is_immutable() -> None:
    g = KnowledgeGraph()
    g.add_evidence(ev("e1"))
    g.add_evidence(ev("e1"))  # idempotente
    with pytest.raises(GraphError, match="imutável"):
        g.add_evidence(ev("e1", "outro texto"))


def test_only_approved_edges_can_be_published() -> None:
    g = KnowledgeGraph()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    with pytest.raises(GraphError, match="aprovad"):
        g.publish("r1")
    g.set_status("r1", EdgeStatus.APPROVED)
    g.publish("r1")
    assert g.published_within_verified()


def test_export_json_roundtrip_keys() -> None:
    g = KnowledgeGraph()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    data = json.loads(g.export_json())
    assert set(data) == {"evidence", "edges", "published"}
    assert data["edges"][0]["support"] == ["e1"]
    assert data["edges"][0]["predicate"] == "ASSOCIATED_WITH"


def test_published_edge_cannot_be_silently_retracted() -> None:
    g = KnowledgeGraph()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    g.set_status("r1", EdgeStatus.APPROVED)
    g.publish("r1")
    with pytest.raises(GraphError, match="retratação"):
        g.set_status("r1", EdgeStatus.REJECTED)
    with pytest.raises(GraphError, match="não pode ser substituída"):
        g.add_edge(edge("r1", frozenset({"e1"})))
    with pytest.raises(GraphError, match="inexistente"):
        g.set_status("r404", EdgeStatus.APPROVED)
