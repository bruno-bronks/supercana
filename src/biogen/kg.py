"""Contrato do grafo científico (docs/specs/scientific-graph.md; ADR-0002, ADR-0011).

INV-01, INV-02, INV-06, INV-17, INV-18. Somente biblioteca padrão. Associação não implica
causalidade; MENTIONS é extração léxica, não afirmação científica.
"""

import hashlib
import json

# Só gera GraphML; nunca faz parse de XML (B405 não se aplica).
import xml.etree.ElementTree as ET  # nosec B405
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

ENCODING = "utf-8"  # pragma: no mutate  (variação de caixa é equivalente)
GRAPHML_NS = "http://graphml.graphdrawing.org/xmlns"


class GraphError(Exception):
    pass


class EntityType(StrEnum):
    SPECIES = "Species"
    CULTIVAR = "Cultivar"
    GENE = "Gene"
    MARKER = "Marker"
    SEQUENCE = "Sequence"
    TRAIT = "Trait"
    OBSERVATION = "Observation"
    EXPERIMENT = "Experiment"
    PUBLICATION = "Publication"
    DATASET = "Dataset"


class Predicate(StrEnum):
    DERIVED_FROM = "DERIVED_FROM"
    HAS_MARKER = "HAS_MARKER"
    ASSOCIATED_WITH = "ASSOCIATED_WITH"
    MEASURED_IN = "MEASURED_IN"
    SUPPORTED_BY = "SUPPORTED_BY"
    CONTRADICTED_BY = "CONTRADICTED_BY"
    MENTIONS = "MENTIONS"  # léxico no texto da fonte; não é afirmação científica


class EdgeStatus(StrEnum):
    PROPOSED = "proposed"
    QUARANTINED = "quarantined"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class Entity:
    id: str
    type: EntityType
    label: str


@dataclass(frozen=True, slots=True)
class Evidence:
    id: str
    source_id: str
    locator: str
    excerpt: str
    sha256: str


@dataclass(frozen=True, slots=True)
class Edge:
    id: str
    subject: str
    predicate: Predicate
    object: str
    support: frozenset[str]
    status: EdgeStatus = EdgeStatus.PROPOSED
    version: int = 1


@dataclass(frozen=True, slots=True)
class StatusChange:
    edge_id: str
    version: int
    status: EdgeStatus
    reason: str


def _content(e: Edge) -> tuple[object, ...]:
    return (e.subject, e.predicate, e.object, e.support, e.status)


class KnowledgeGraph:
    def __init__(self) -> None:
        self._entities: dict[str, Entity] = {}
        self._evidence: dict[str, Evidence] = {}
        self._edges: dict[str, Edge] = {}
        self._published: set[str] = set()
        self._history: list[StatusChange] = []

    # --- escrita -------------------------------------------------------------------
    def add_entity(self, e: Entity) -> None:
        current = self._entities.get(e.id)
        if current is not None and current != e:
            raise GraphError(f"entidade {e.id} é imutável")
        self._entities[e.id] = e

    def add_evidence(self, e: Evidence) -> None:
        if hashlib.sha256(e.excerpt.encode(ENCODING)).hexdigest() != e.sha256:
            raise GraphError(f"hash não confere para evidência {e.id}")
        current = self._evidence.get(e.id)
        if current is not None and current != e:
            raise GraphError(f"evidência {e.id} é imutável")
        self._evidence[e.id] = e

    def add_edge(self, edge: Edge) -> None:
        if not edge.support:
            raise GraphError(f"aresta {edge.id} sem evidência")
        missing = edge.support - self._evidence.keys()
        if missing:
            raise GraphError(f"evidência inexistente: {sorted(missing)}")
        absent = sorted({edge.subject, edge.object} - self._entities.keys())
        if absent:
            raise GraphError(f"entidade inexistente: {absent}")
        old = self._edges.get(edge.id)
        if old is not None and _content(old) == _content(edge):
            return  # idempotente (INV-20)
        if edge.id in self._published:
            raise GraphError(f"aresta publicada {edge.id} não pode ser substituída")
        version = 1 if old is None else old.version + 1
        self._edges[edge.id] = replace(edge, version=version)
        reason = "criada" if old is None else "substituída"
        self._history.append(StatusChange(edge.id, version, edge.status, reason))

    def set_status(self, edge_id: str, status: EdgeStatus, reason: str = "") -> None:
        if edge_id not in self._edges:
            raise GraphError(f"aresta inexistente {edge_id}")
        if edge_id in self._published and status is not EdgeStatus.APPROVED:
            raise GraphError("aresta publicada exige processo de retratação")
        old = self._edges[edge_id]
        new = replace(old, status=status, version=old.version + 1)
        self._edges[edge_id] = new
        self._history.append(StatusChange(edge_id, new.version, status, reason))

    def publish(self, edge_id: str) -> None:
        edge = self._edges.get(edge_id)
        if edge is None or edge.status is not EdgeStatus.APPROVED:
            raise GraphError("somente arestas aprovadas podem ser publicadas")
        self._published.add(edge_id)

    # --- leitura -------------------------------------------------------------------
    def edge_ids(self) -> set[str]:
        return set(self._edges)

    def entity(self, entity_id: str) -> Entity | None:
        return self._entities.get(entity_id)

    def edge(self, edge_id: str) -> Edge | None:
        return self._edges.get(edge_id)

    def evidence(self, evidence_id: str) -> Evidence | None:
        return self._evidence.get(evidence_id)

    def edges_to(self, object_id: str, predicate: Predicate | None = None) -> list[Edge]:
        return sorted(
            (
                e
                for e in self._edges.values()
                if e.object == object_id and (predicate is None or e.predicate is predicate)
            ),
            key=_id,
        )

    def history(self, edge_id: str) -> list[StatusChange]:
        return [h for h in self._history if h.edge_id == edge_id]

    # --- verificadores de invariantes ----------------------------------------------
    def edges_have_valid_support(self) -> bool:
        return all(e.support and e.support <= self._evidence.keys() for e in self._edges.values())

    def edges_have_valid_endpoints(self) -> bool:
        return all(
            e.subject in self._entities and e.object in self._entities for e in self._edges.values()
        )

    def versions_match_history(self) -> bool:
        return all(e.version == len(self.history(e.id)) for e in self._edges.values())

    def published_within_verified(self) -> bool:
        return all(self._edges[i].status is EdgeStatus.APPROVED for i in self._published)

    # --- serialização --------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "entities": [
                {"id": n.id, "type": n.type.value, "label": n.label}
                for n in sorted(self._entities.values(), key=_id)
            ],
            "evidence": [vars_ev(e) for e in sorted(self._evidence.values(), key=_id)],
            "edges": [
                {
                    "id": e.id,
                    "subject": e.subject,
                    "predicate": e.predicate.value,
                    "object": e.object,
                    "support": sorted(e.support),
                    "status": e.status.value,
                    "version": e.version,
                }
                for e in sorted(self._edges.values(), key=_id)
            ],
            "history": [
                {
                    "edge_id": h.edge_id,
                    "version": h.version,
                    "status": h.status.value,
                    "reason": h.reason,
                }
                for h in self._history
            ],
            "published": sorted(self._published),
        }

    def export_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeGraph":
        """Reconstrói e revalida tudo: hashes, endpoints, suporte, versões e publicação."""
        g = cls()
        for n in data["entities"]:
            g.add_entity(Entity(n["id"], EntityType(n["type"]), n["label"]))
        for e in data["evidence"]:
            g.add_evidence(Evidence(**e))
        g._history = [
            StatusChange(h["edge_id"], h["version"], EdgeStatus(h["status"]), h["reason"])
            for h in data["history"]
        ]
        for e in data["edges"]:
            edge = Edge(
                e["id"],
                e["subject"],
                Predicate(e["predicate"]),
                e["object"],
                frozenset(e["support"]),
                EdgeStatus(e["status"]),
                e["version"],
            )
            if not edge.support or not edge.support <= g._evidence.keys():
                raise GraphError(f"aresta {edge.id} com suporte inválido")
            g._edges[edge.id] = edge
        g._published = set(data["published"])
        if not (
            g.edges_have_valid_endpoints()
            and g.versions_match_history()
            and g.published_within_verified()
        ):
            raise GraphError("grafo persistido viola invariantes (INV-02/17/18)")
        return g

    def export_graphml(self) -> str:
        ET.register_namespace("", GRAPHML_NS)
        root = ET.Element(f"{{{GRAPHML_NS}}}graphml")
        for key, target in (
            ("type", "node"),
            ("label", "node"),
            ("predicate", "edge"),
            ("status", "edge"),
            ("version", "edge"),
            ("support", "edge"),
        ):
            ET.SubElement(
                root,
                f"{{{GRAPHML_NS}}}key",
                {"id": key, "for": target, "attr.name": key, "attr.type": "string"},
            )
        graph = ET.SubElement(root, f"{{{GRAPHML_NS}}}graph", {"edgedefault": "directed"})
        for n in sorted(self._entities.values(), key=_id):
            node = ET.SubElement(graph, f"{{{GRAPHML_NS}}}node", {"id": n.id})
            _data(node, "type", n.type.value)
            _data(node, "label", n.label)
        for e in sorted(self._edges.values(), key=_id):
            el = ET.SubElement(
                graph,
                f"{{{GRAPHML_NS}}}edge",
                {"id": e.id, "source": e.subject, "target": e.object},
            )
            _data(el, "predicate", e.predicate.value)
            _data(el, "status", e.status.value)
            _data(el, "version", str(e.version))
            _data(el, "support", " ".join(sorted(e.support)))
        return ET.tostring(root, encoding="unicode", xml_declaration=True)


def _data(parent: ET.Element, key: str, value: str) -> None:
    ET.SubElement(parent, f"{{{GRAPHML_NS}}}data", {"key": key}).text = value


def _id(x: Entity | Evidence | Edge) -> str:
    return x.id


def vars_ev(e: Evidence) -> dict[str, str]:
    return {
        "id": e.id,
        "source_id": e.source_id,
        "locator": e.locator,
        "excerpt": e.excerpt,
        "sha256": e.sha256,
    }
