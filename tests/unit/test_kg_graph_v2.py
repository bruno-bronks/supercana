"""Sprint 2 — entidades (INV-17), versão/histórico (INV-18), persistência validada (INV-21)
e GraphML. docs/specs/scientific-graph.md."""

import hashlib
import xml.etree.ElementTree as ET  # nosec B405 - parse do próprio XML gerado no teste

import pytest

from biogen.kg import (
    GRAPHML_NS,
    Edge,
    EdgeStatus,
    Entity,
    EntityType,
    Evidence,
    GraphError,
    KnowledgeGraph,
    Predicate,
)

TXT = "FIXTURE SINTÉTICA — energia"


def base() -> KnowledgeGraph:
    g = KnowledgeGraph()
    g.add_entity(Entity("pub:1", EntityType.PUBLICATION, "Título ç"))
    g.add_entity(Entity("trait:fiber", EntityType.TRAIT, "fibra"))
    g.add_evidence(Evidence("ev1", "https://doi.org/x", "title", TXT, sha(TXT)))
    return g


def sha(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def mention(eid: str = "m1", status: EdgeStatus = EdgeStatus.PROPOSED) -> Edge:
    return Edge(eid, "pub:1", Predicate.MENTIONS, "trait:fiber", frozenset({"ev1"}), status)


def test_edge_endpoints_must_exist() -> None:
    g = base()
    with pytest.raises(GraphError, match=r"^entidade inexistente: \['trait:x'\]$"):
        g.add_edge(Edge("m", "pub:1", Predicate.MENTIONS, "trait:x", frozenset({"ev1"})))
    with pytest.raises(GraphError, match=r"^entidade inexistente: \['a', 'b'\]$"):
        g.add_edge(Edge("m", "b", Predicate.MENTIONS, "a", frozenset({"ev1"})))
    assert g.edge_ids() == set()


def test_entity_is_immutable_and_idempotent() -> None:
    g = base()
    g.add_entity(Entity("pub:1", EntityType.PUBLICATION, "Título ç"))
    with pytest.raises(GraphError, match=r"^entidade pub:1 é imutável$"):
        g.add_entity(Entity("pub:1", EntityType.PUBLICATION, "outro"))


def test_versions_and_history() -> None:
    g = base()
    g.add_edge(mention())
    g.add_edge(mention())  # idêntica: sem nova versão
    e = g.edge("m1")
    assert e is not None
    assert e.version == 1
    g.set_status("m1", EdgeStatus.QUARANTINED, "revisão")
    g.add_edge(mention())  # conteúdo difere do atual (status): substituição
    hist = [(h.version, h.status.value, h.reason) for h in g.history("m1")]
    assert hist == [
        (1, "proposed", "criada"),
        (2, "quarantined", "revisão"),
        (3, "proposed", "substituída"),
    ]
    e = g.edge("m1")
    assert e is not None
    assert e.version == 3
    assert g.versions_match_history()
    assert g.history("outra") == []


def test_edge_version_from_caller_is_ignored() -> None:
    g = base()
    g.add_edge(
        Edge("m1", "pub:1", Predicate.MENTIONS, "trait:fiber", frozenset({"ev1"}), version=99)
    )
    e = g.edge("m1")
    assert e is not None
    assert e.version == 1


def test_edges_to_filters_by_object_and_predicate() -> None:
    g = base()
    g.add_entity(Entity("sp:x", EntityType.SPECIES, "x"))
    g.add_edge(mention("m2"))
    g.add_edge(mention("m1"))
    g.add_edge(Edge("s1", "pub:1", Predicate.SUPPORTED_BY, "trait:fiber", frozenset({"ev1"})))
    g.add_edge(Edge("o1", "pub:1", Predicate.MENTIONS, "sp:x", frozenset({"ev1"})))
    assert [e.id for e in g.edges_to("trait:fiber", Predicate.MENTIONS)] == ["m1", "m2"]
    assert [e.id for e in g.edges_to("trait:fiber")] == ["m1", "m2", "s1"]
    assert g.entity("sp:x") == Entity("sp:x", EntityType.SPECIES, "x")
    assert g.entity("nada") is None
    assert g.edge("nada") is None
    assert g.evidence("nada") is None


def test_roundtrip_dict_is_identity() -> None:
    g = base()
    g.add_edge(mention())
    g.set_status("m1", EdgeStatus.APPROVED, "revisor")
    g.publish("m1")
    again = KnowledgeGraph.from_dict(g.to_dict())
    assert again.export_json() == g.export_json()
    assert again.history("m1") == g.history("m1")


EXACT_INV = r"^grafo persistido viola invariantes \(INV-02/17/18\)$"


@pytest.mark.parametrize(
    ("tamper", "msg"),
    [
        (lambda d: d["evidence"][0].update(excerpt="adulterado"), "hash não confere"),
        (lambda d: d["edges"][0].update(version=5), EXACT_INV),
        (lambda d: d["edges"][0].update(object="fantasma"), "viola invariantes"),
        (lambda d: d["edges"][0].update(status="proposed"), "viola invariantes"),
        (lambda d: d["edges"][0].update(support=[]), "suporte inválido"),
        (lambda d: d["edges"][0].update(support=["ev404"]), "suporte inválido"),
        (lambda d: d["history"].pop(), "viola invariantes"),
    ],
)
def test_from_dict_rejects_tampering(tamper: object, msg: str) -> None:
    g = base()
    g.add_edge(mention())
    g.set_status("m1", EdgeStatus.APPROVED)
    g.publish("m1")
    d = g.to_dict()
    assert callable(tamper)
    tamper(d)
    with pytest.raises(GraphError, match=msg):
        KnowledgeGraph.from_dict(d)


def test_graphml_is_valid_and_complete() -> None:
    g = base()
    g.add_edge(mention())
    xml = g.export_graphml()
    assert xml.startswith("<?xml version='1.0' encoding='utf-8'?>")
    root = ET.fromstring(xml)  # noqa: S314  # nosec B314 - XML gerado pelo próprio teste
    ns = {"g": GRAPHML_NS}
    keys = {(k.get("id"), k.get("for")) for k in root.findall("g:key", ns)}
    assert keys == {
        ("type", "node"),
        ("label", "node"),
        ("predicate", "edge"),
        ("status", "edge"),
        ("version", "edge"),
        ("support", "edge"),
    }
    graph = root.find("g:graph", ns)
    assert graph is not None
    assert graph.get("edgedefault") == "directed"
    nodes = {
        n.get("id"): {d.get("key"): d.text for d in n.findall("g:data", ns)}
        for n in graph.findall("g:node", ns)
    }
    assert nodes == {
        "pub:1": {"type": "Publication", "label": "Título ç"},
        "trait:fiber": {"type": "Trait", "label": "fibra"},
    }
    (edge,) = graph.findall("g:edge", ns)
    assert (edge.get("id"), edge.get("source"), edge.get("target")) == (
        "m1",
        "pub:1",
        "trait:fiber",
    )
    data = {d.get("key"): d.text for d in edge.findall("g:data", ns)}
    assert data == {"predicate": "MENTIONS", "status": "proposed", "version": "1", "support": "ev1"}


def test_checkers_detect_internal_corruption() -> None:
    g = base()
    g.add_edge(mention())
    assert g.edges_have_valid_endpoints()
    assert g.versions_match_history()
    g._edges["x"] = Edge("x", "pub:1", Predicate.MENTIONS, "ghost", frozenset({"ev1"}))
    assert not g.edges_have_valid_endpoints()
    assert not g.versions_match_history()  # "x" não tem histórico
