"""Sprint 2 — léxico versionado e construção determinística (INV-19, INV-20)."""

from dataclasses import replace

import pytest

from biogen.kg import Predicate
from biogen.kg_build import (
    LEXICON,
    LEXICON_VERSION,
    build_graph,
    match_terms,
    mentions_are_grounded,
    normalize,
    publication_ref,
)


def ids(text: str) -> list[str]:
    return [t.entity_id for t in match_terms(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Energy cane biomass and cellulose",
            ["species:saccharum_spp", "trait:biomass", "trait:cellulose"],
        ),
        ("energy-cane fibre yield", ["species:saccharum_spp", "trait:fiber"]),
        ("Sugarcane bagasse lignin", ["species:saccharum_spp", "trait:lignin"]),
        ("sugar cane SUCROSE", ["species:saccharum_spp", "trait:sucrose"]),
        (
            "Cana-de-açúcar: biomassa e fibras",
            ["species:saccharum_spp", "trait:biomass", "trait:fiber"],
        ),
        ("cana energia e celulose", ["species:saccharum_spp", "trait:cellulose"]),
        (
            "Saccharum spontaneum x S. officinarum",
            ["species:saccharum_officinarum", "species:saccharum_spontaneum"],
        ),
        ("S.robustum germplasm", ["species:saccharum_robustum"]),
        ("Hemicellulose only", ["trait:hemicellulose"]),  # não conta como cellulose
        ("Bagasse Celluloses", ["trait:cellulose"]),  # plural (falso negativo real, v.2)
        ("cellulosic ethanol", []),  # adjetivo de processo: excluído de propósito
        ("lignocellulosic fibers", ["trait:fiber"]),  # "lignocellulosic" não é lignin/cellulose
        ("Biomasses compared", ["trait:biomass"]),
        ("Sorghum grain", []),
        ("", []),
    ],
)
def test_lexicon_matches(text: str, expected: list[str]) -> None:
    assert sorted(ids(text)) == sorted(expected)


def test_lexicon_ids_unique_and_version_declared() -> None:
    keys = [t.entity_id for t in LEXICON]
    assert len(keys) == len(set(keys)) == 11  # + produção de colmos (Sprint 13)
    assert LEXICON_VERSION == "2026-12-29.1"


def test_normalize_strips_accents_and_case() -> None:
    assert normalize("AÇÚCAR Fibra") == "acucar fibra"


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (
            {"doi": "10.1/x", "pmid": "9", "openalex_id": "W1"},
            ("pub:doi:10.1/x", "https://doi.org/10.1/x"),
        ),
        (
            {"doi": None, "pmid": "9", "openalex_id": "W1"},
            ("pub:pmid:9", "https://pubmed.ncbi.nlm.nih.gov/9/"),
        ),
        (
            {"doi": None, "pmid": None, "openalex_id": "W1"},
            ("pub:openalex:W1", "https://openalex.org/W1"),
        ),
    ],
)
def test_publication_ref_preference(row: dict[str, object], expected: tuple[str, str]) -> None:
    assert publication_ref(row) == expected


ROWS = [
    {"doi": "10.1/b", "pmid": None, "openalex_id": "W2", "title": "Energy cane fiber"},
    {"doi": None, "pmid": None, "openalex_id": "W1", "title": "Sorghum only"},
]


def test_build_graph_structure() -> None:
    g = build_graph(ROWS)
    d = g.to_dict()
    assert [n["id"] for n in d["entities"]] == [
        "pub:doi:10.1/b",
        "pub:openalex:W1",
        "species:saccharum_spp",
        "trait:fiber",
    ]
    assert [e["id"] for e in d["edges"]] == [
        "pub:doi:10.1/b|MENTIONS|species:saccharum_spp",
        "pub:doi:10.1/b|MENTIONS|trait:fiber",
    ]
    assert all(e["status"] == "proposed" and e["predicate"] == "MENTIONS" for e in d["edges"])
    ev = {e["id"]: e for e in d["evidence"]}
    assert ev["ev:pub:doi:10.1/b:title"]["source_id"] == "https://doi.org/10.1/b"
    assert ev["ev:pub:doi:10.1/b:title"]["locator"] == "title"
    assert ev["ev:pub:openalex:W1:title"]["excerpt"] == "Sorghum only"
    assert mentions_are_grounded(g)


def test_build_is_deterministic_and_order_independent() -> None:
    a = build_graph(ROWS).export_json()
    b = build_graph(list(reversed(ROWS))).export_json()
    assert a == b


def test_grounding_checker_detects_ungrounded_mentions() -> None:
    g = build_graph(ROWS)
    e = g.edge("pub:doi:10.1/b|MENTIONS|trait:fiber")
    assert e is not None
    assert e.predicate is Predicate.MENTIONS
    g._edges[e.id] = replace(e, object="species:saccharum_robustum")  # termo ausente no título
    assert not mentions_are_grounded(g)
    g._edges[e.id] = replace(e, object="trait:nao_lexico")
    assert not mentions_are_grounded(g)
