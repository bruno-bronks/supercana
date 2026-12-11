"""REQ: RF03 — grafo científico com evidência obrigatória (INV-01, INV-02, INV-06)."""

import hashlib
import json

import pytest

from biogen.kg import (
    Edge,
    EdgeStatus,
    Entity,
    EntityType,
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


def kg() -> KnowledgeGraph:
    g = KnowledgeGraph()
    g.add_entity(Entity("cultivar:X", EntityType.CULTIVAR, "X"))
    g.add_entity(Entity("trait:fibra", EntityType.TRAIT, "fibra"))
    return g


def test_edge_requires_existing_non_empty_support() -> None:
    g = kg()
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
    g = kg()
    g.add_evidence(ev("e1"))
    g.add_evidence(ev("e1"))  # idempotente
    with pytest.raises(GraphError, match="imutável"):
        g.add_evidence(ev("e1", "outro texto"))


def test_only_approved_edges_can_be_published() -> None:
    g = kg()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    with pytest.raises(GraphError, match="aprovad"):
        g.publish("r1")
    g.set_status("r1", EdgeStatus.APPROVED)
    g.publish("r1")
    assert g.published_within_verified()


def test_export_json_roundtrip_keys() -> None:
    g = kg()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    data = json.loads(g.export_json())
    assert set(data) == {"entities", "evidence", "edges", "history", "published"}
    assert data["edges"][0]["support"] == ["e1"]
    assert data["edges"][0]["predicate"] == "ASSOCIATED_WITH"


def test_published_edge_cannot_be_silently_retracted() -> None:
    g = kg()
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


# --- Testes derivados de mutantes sobreviventes (mutmut, 2026-12-10) ---
def test_unpublished_edge_status_can_change_and_fields_preserved() -> None:
    g = kg()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    g.set_status("r1", EdgeStatus.REJECTED)  # não publicada: permitido
    (out,) = json.loads(g.export_json())["edges"]
    assert out == {
        "id": "r1",
        "subject": "cultivar:X",
        "predicate": "ASSOCIATED_WITH",
        "object": "trait:fibra",
        "support": ["e1"],
        "status": "rejected",
        "version": 2,
    }


def test_error_messages_are_exact() -> None:
    g = kg()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))
    with pytest.raises(GraphError, match=r"^somente arestas aprovadas podem ser publicadas$"):
        g.publish("r1")
    g.set_status("r1", EdgeStatus.APPROVED)
    g.publish("r1")
    with pytest.raises(GraphError, match=r"^aresta publicada exige processo de retratação$"):
        g.set_status("r1", EdgeStatus.PROPOSED)


def test_support_checker_accepts_exact_and_detects_corruption() -> None:
    g = kg()
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r1", frozenset({"e1"})))  # suporte == todas as evidências
    assert g.edges_have_valid_support()
    # Corrupção interna simulada: o verificador existe justamente para detectá-la.
    g._edges["rx"] = edge("rx", frozenset({"e404"}))
    assert not g.edges_have_valid_support()


def test_export_is_sorted_canonical_and_keeps_unicode() -> None:
    g = kg()
    g.add_evidence(ev("e2", "fibra ção"))
    g.add_evidence(ev("e1"))
    g.add_edge(edge("r2", frozenset({"e2"})))
    g.add_edge(edge("r1", frozenset({"e1"})))
    raw = g.export_json()
    assert "ção" in raw  # sem escape \\u
    assert raw == json.dumps(json.loads(raw), ensure_ascii=False, sort_keys=True)
    data = json.loads(raw)
    assert [e["id"] for e in data["evidence"]] == ["e1", "e2"]
    assert [e["id"] for e in data["edges"]] == ["r1", "r2"]
    assert data["evidence"][1] == {
        "id": "e2",
        "source_id": "src-fixture",
        "locator": "p.1",
        "excerpt": "fibra ção",
        "sha256": hashlib.sha256("fibra ção".encode()).hexdigest(),
    }
