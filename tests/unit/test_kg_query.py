"""INV-22 — consulta devolve evidência verificada ou se abstém."""

from biogen.kg import Edge, Entity, EntityType, Evidence, Predicate
from biogen.kg_build import build_graph
from biogen.kg_query import NOTE, query_mentions

ROWS = [
    {"doi": "10.1/a", "pmid": None, "openalex_id": "W1", "title": "Energy cane cellulose"},
    {"doi": "10.1/b", "pmid": None, "openalex_id": "W2", "title": "Energy cane lignin"},
    {"doi": "10.1/c", "pmid": None, "openalex_id": "W3", "title": "Cellulose from wood"},
]


def test_intersection_with_verified_evidence() -> None:
    g = build_graph(ROWS)
    r = query_mentions(g, ["trait:cellulose", "species:saccharum_spp", "trait:cellulose"])
    assert r["status"] == "answered"
    assert r["query"] == ["species:saccharum_spp", "trait:cellulose"]
    assert r["missing_entities"] == []
    assert r["note"] == NOTE
    (res,) = r["results"]
    assert res["publication"] == "pub:doi:10.1/a"
    assert res["title"] == "Energy cane cellulose"
    assert [e["id"] for e in res["edges"]] == [
        "pub:doi:10.1/a|MENTIONS|species:saccharum_spp",
        "pub:doi:10.1/a|MENTIONS|trait:cellulose",
    ]
    assert all(e["status"] == "proposed" and e["version"] == 1 for e in res["edges"])
    (ev,) = res["evidence"]
    assert ev == {
        "id": "ev:pub:doi:10.1/a:title",
        "source": "https://doi.org/10.1/a",
        "locator": "title",
        "excerpt": "Energy cane cellulose",
        "sha256": ev["sha256"],
        "verified": True,
    }


def test_single_entity_lists_all_sorted() -> None:
    r = query_mentions(build_graph(ROWS), ["trait:cellulose"])
    assert [x["publication"] for x in r["results"]] == ["pub:doi:10.1/a", "pub:doi:10.1/c"]


def test_abstains_on_unknown_or_empty() -> None:
    g = build_graph(ROWS)
    r = query_mentions(g, ["trait:cellulose", "trait:inexistente"])
    assert (r["status"], r["results"], r["missing_entities"]) == (
        "abstained",
        [],
        ["trait:inexistente"],
    )
    assert query_mentions(g, [])["status"] == "abstained"


def test_no_results_when_nothing_matches_all() -> None:
    r = query_mentions(build_graph(ROWS), ["trait:lignin", "trait:cellulose"])
    assert (r["status"], r["results"]) == ("no_results", [])


def test_tampered_evidence_is_not_returned() -> None:
    g = build_graph(ROWS)
    ev = g.evidence("ev:pub:doi:10.1/a:title")
    assert ev is not None
    g._evidence[ev.id] = Evidence(ev.id, ev.source_id, ev.locator, "trocado", ev.sha256)
    r = query_mentions(g, ["trait:cellulose"])
    assert [x["publication"] for x in r["results"]] == ["pub:doi:10.1/c"]


def test_non_publication_subjects_are_ignored() -> None:
    g = build_graph(ROWS[:1])
    g.add_entity(Entity("trait:x", EntityType.TRAIT, "x"))
    g.add_edge(
        Edge(
            "t",
            "trait:x",
            Predicate.MENTIONS,
            "trait:cellulose",
            frozenset({"ev:pub:doi:10.1/a:title"}),
        )
    )
    r = query_mentions(g, ["trait:cellulose"])
    assert [x["publication"] for x in r["results"]] == ["pub:doi:10.1/a"]
