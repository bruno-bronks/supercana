"""Contrato do grafo científico (docs/graphify.md §ontologia; INV-01, INV-02, INV-06).

Armazenamento em memória e somente biblioteca padrão. Persistência, NetworkX e GraphRAG
ficam para as Sprints 2–3 (ADR-0002). Associação não implica causalidade.
"""

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum

ENCODING = "utf-8"  # pragma: no mutate  (variação de caixa é equivalente)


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


class EdgeStatus(StrEnum):
    PROPOSED = "proposed"
    QUARANTINED = "quarantined"
    APPROVED = "approved"
    REJECTED = "rejected"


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


class KnowledgeGraph:
    def __init__(self) -> None:
        self._evidence: dict[str, Evidence] = {}
        self._edges: dict[str, Edge] = {}
        self._published: set[str] = set()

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
        if edge.id in self._published:
            raise GraphError(f"aresta publicada {edge.id} não pode ser substituída")
        self._edges[edge.id] = edge

    def set_status(self, edge_id: str, status: EdgeStatus) -> None:
        if edge_id not in self._edges:
            raise GraphError(f"aresta inexistente {edge_id}")
        if edge_id in self._published and status is not EdgeStatus.APPROVED:
            raise GraphError("aresta publicada exige processo de retratação")
        old = self._edges[edge_id]
        self._edges[edge_id] = Edge(
            old.id, old.subject, old.predicate, old.object, old.support, status
        )

    def publish(self, edge_id: str) -> None:
        edge = self._edges.get(edge_id)
        if edge is None or edge.status is not EdgeStatus.APPROVED:
            raise GraphError("somente arestas aprovadas podem ser publicadas")
        self._published.add(edge_id)

    def edge_ids(self) -> set[str]:
        return set(self._edges)

    def edges_have_valid_support(self) -> bool:
        return all(e.support and e.support <= self._evidence.keys() for e in self._edges.values())

    def published_within_verified(self) -> bool:
        return all(self._edges[i].status is EdgeStatus.APPROVED for i in self._published)

    def export_json(self) -> str:
        return json.dumps(
            {
                "evidence": [vars_ev(e) for e in sorted(self._evidence.values(), key=_id)],
                "edges": [
                    {
                        "id": e.id,
                        "subject": e.subject,
                        "predicate": e.predicate.value,
                        "object": e.object,
                        "support": sorted(e.support),
                        "status": e.status.value,
                    }
                    for e in sorted(self._edges.values(), key=_id)
                ],
                "published": sorted(self._published),
            },
            ensure_ascii=False,
            sort_keys=True,
        )


def _id(x: Evidence | Edge) -> str:
    return x.id


def vars_ev(e: Evidence) -> dict[str, str]:
    return {
        "id": e.id,
        "source_id": e.source_id,
        "locator": e.locator,
        "excerpt": e.excerpt,
        "sha256": e.sha256,
    }
