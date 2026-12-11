"""Consulta ao grafo científico com evidência verificável ou abstenção (INV-22, RF03/RF04)."""

import hashlib
from typing import Any

from biogen.kg import ENCODING, EntityType, KnowledgeGraph, Predicate

NOTE = (
    "MENTIONS indica que o termo aparece no título da fonte; não é evidência de associação "
    "nem de causalidade. Arestas 'proposed' não foram revisadas."
)


def query_mentions(g: KnowledgeGraph, entity_ids: list[str]) -> dict[str, Any]:
    """Publicações que mencionam TODAS as entidades pedidas, cada uma com evidência."""
    wanted = sorted(set(entity_ids))
    missing = [i for i in wanted if g.entity(i) is None]
    base: dict[str, Any] = {"query": wanted, "missing_entities": missing, "note": NOTE}
    if not wanted or missing:
        return {**base, "status": "abstained", "results": []}
    by_pub: dict[str, list[str]] = {}
    for ent in wanted:
        for edge in g.edges_to(ent, Predicate.MENTIONS):
            by_pub.setdefault(edge.subject, []).append(edge.id)
    results = []
    for pub_id in sorted(p for p, edges in by_pub.items() if len(edges) == len(wanted)):
        pub = g.entity(pub_id)
        if pub is None or pub.type is not EntityType.PUBLICATION:
            continue
        edges = [e for eid in sorted(by_pub[pub_id]) if (e := g.edge(eid)) is not None]
        evidence = []
        for ev_id in sorted({s for e in edges for s in e.support}):
            ev = g.evidence(ev_id)
            if ev is None:
                continue
            ok = hashlib.sha256(ev.excerpt.encode(ENCODING)).hexdigest() == ev.sha256
            evidence.append(
                {
                    "id": ev.id,
                    "source": ev.source_id,
                    "locator": ev.locator,
                    "excerpt": ev.excerpt,
                    "sha256": ev.sha256,
                    "verified": ok,
                }
            )
        if not any(x["verified"] for x in evidence):
            continue  # sem evidência verificada, não há resposta (INV-22)
        results.append(
            {
                "publication": pub_id,
                "title": pub.label,
                "edges": [
                    {"id": e.id, "status": e.status.value, "version": e.version} for e in edges
                ],
                "evidence": evidence,
            }
        )
    return {**base, "status": "answered" if results else "no_results", "results": results}
