"""Construção determinística do grafo científico a partir do catálogo (INV-19, INV-20).

Extração léxica no título: gera arestas MENTIONS (sempre `proposed`). Não é afirmação
científica; o léxico é versionado e precisa de revisão especializada antes de ser ampliado.
"""

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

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

LEXICON_VERSION = "2026-12-29.1"  # produção de colmos (Sprint 13); .2 anterior: plural de celulose


@dataclass(frozen=True, slots=True)
class Term:
    entity_id: str
    type: EntityType
    label: str
    regex: str  # aplicado com re.search (cache interno do módulo re)


# Padrões sobre o texto normalizado (minúsculas, sem acentos). \b impede, por exemplo,
# que "hemicellulose" conte como "cellulose".
LEXICON: tuple[Term, ...] = (
    Term(
        "species:saccharum_officinarum",
        EntityType.SPECIES,
        "Saccharum officinarum",
        r"\b(saccharum|s\.)\s*officinarum\b",
    ),
    Term(
        "species:saccharum_spontaneum",
        EntityType.SPECIES,
        "Saccharum spontaneum",
        r"\b(saccharum|s\.)\s*spontaneum\b",
    ),
    Term(
        "species:saccharum_robustum",
        EntityType.SPECIES,
        "Saccharum robustum",
        r"\b(saccharum|s\.)\s*robustum\b",
    ),
    Term(
        "species:saccharum_spp",
        EntityType.SPECIES,
        "Saccharum spp. (cana-de-açúcar / cana-energia)",
        r"\b(sugar\s?-?cane|energy\s?-?cane|cana[- ]de[- ]acucar|cana[- ]energia"
        r"|saccharum spp)\b",
    ),
    Term("trait:biomass", EntityType.TRAIT, "biomassa", r"\bbiomass(a|es)?\b"),
    Term("trait:cellulose", EntityType.TRAIT, "celulose", r"\b(cellulose|celulose)s?\b"),
    Term(
        "trait:hemicellulose",
        EntityType.TRAIT,
        "hemicelulose",
        r"\b(hemicellulose|hemicelulose)s?\b",
    ),
    Term("trait:lignin", EntityType.TRAIT, "lignina", r"\b(lignin|lignina)s?\b"),
    Term("trait:fiber", EntityType.TRAIT, "fibra", r"\b(fiber|fibre|fibra)s?\b"),
    Term("trait:sucrose", EntityType.TRAIT, "sacarose", r"\b(sucrose|sacarose)\b"),
    Term(  # Sprint 13 (ADR-0025): TCH, massa fresca de colmos por hectare
        "trait:cane-yield",
        EntityType.TRAIT,
        "produção de colmos",
        r"\b(cane yields?|tch|tons? of cane per hectare|produtividade de colmos"
        r"|producao de colmos)\b",
    ),
)


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def match_terms(text: str) -> list[Term]:
    norm = normalize(text)
    return [t for t in LEXICON if re.search(t.regex, norm)]


def publication_ref(row: Mapping[str, object]) -> tuple[str, str]:
    """(id da entidade, URL da fonte), preferindo DOI → PMID → OpenAlex."""
    if row.get("doi"):
        return f"pub:doi:{row['doi']}", f"https://doi.org/{row['doi']}"
    if row.get("pmid"):
        return f"pub:pmid:{row['pmid']}", f"https://pubmed.ncbi.nlm.nih.gov/{row['pmid']}/"
    oa = str(row["openalex_id"])
    return f"pub:openalex:{oa}", f"https://openalex.org/{oa}"


def title_evidence_id(pub_id: str) -> str:
    return f"ev:{pub_id}:title"


def build_graph(rows: Iterable[Mapping[str, object]]) -> KnowledgeGraph:
    g = KnowledgeGraph()
    refs = sorted((publication_ref(r), str(r["title"])) for r in rows)
    for (pub_id, source), title in refs:
        g.add_entity(Entity(pub_id, EntityType.PUBLICATION, title))
        ev_id = title_evidence_id(pub_id)
        digest = hashlib.sha256(title.encode(ENCODING)).hexdigest()
        g.add_evidence(Evidence(ev_id, source, "title", title, digest))
        for term in match_terms(title):
            g.add_entity(Entity(term.entity_id, term.type, term.label))
            g.add_edge(
                Edge(
                    f"{pub_id}|{Predicate.MENTIONS.value}|{term.entity_id}",
                    pub_id,
                    Predicate.MENTIONS,
                    term.entity_id,
                    frozenset({ev_id}),
                    EdgeStatus.PROPOSED,
                )
            )
    return g


def mentions_are_grounded(g: KnowledgeGraph) -> bool:
    """INV-19: toda MENTIONS tem evidência cujo texto casa com o termo do objeto."""
    terms = {t.entity_id: t for t in LEXICON}
    for eid in sorted(g.edge_ids()):  # ordem determinística
        edge = g.edge(eid)
        if edge is None or edge.predicate is not Predicate.MENTIONS:
            continue
        term = terms.get(edge.object)
        if term is None:
            return False
        excerpts = [ev.excerpt for s in edge.support if (ev := g.evidence(s)) is not None]
        if not any(re.search(term.regex, normalize(x)) for x in excerpts):
            return False
    return True
