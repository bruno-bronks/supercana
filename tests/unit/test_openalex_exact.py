"""Saídas exatas do parser OpenAlex (derivado de mutantes sobreviventes, Sprint 2)."""

import json
from datetime import UTC, datetime

import pytest

from biogen.ingest.openalex import (
    PublicationRecord,
    QuarantinedRecord,
    build_search_url,
    parse_works,
)

NOW = datetime.now(UTC).year


def body(*works: object) -> bytes:
    return json.dumps({"results": list(works)}).encode()


FULL = {
    "id": "https://openalex.org/W123",
    "doi": "https://doi.org/10.1234/ABC",
    "title": "  Título  ",
    "display_name": "ignorado",
    "publication_year": 2020,
    "type": "article",
    "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/0042"},
    "primary_location": {"license": "cc-by", "source": {"display_name": "Revista X"}},
    "open_access": {"is_oa": True},
}


def test_full_record_exact() -> None:
    (rec,), bad = parse_works(body(FULL))
    assert bad == []
    assert rec == PublicationRecord(
        openalex_id="W123",
        title="Título",
        doi="10.1234/abc",
        pmid="42",
        year=2020,
        venue="Revista X",
        work_type="article",
        content_license="cc-by",
        license_status="open",
        is_oa=True,
        source_url="https://openalex.org/W123",
    )


def test_minimal_record_defaults() -> None:
    w = {
        "id": "https://openalex.org/W9",
        "display_name": "Só nome",
        "open_access": {"is_oa": "sim"},
    }
    (rec,), _ = parse_works(body(w))
    assert rec == PublicationRecord(
        openalex_id="W9",
        title="Só nome",
        doi=None,
        pmid=None,
        year=None,
        venue=None,
        work_type=None,
        content_license=None,
        license_status="unknown",
        is_oa=None,
        source_url="https://openalex.org/W9",
    )


def test_proprietary_license_is_other() -> None:
    w = {**FULL, "primary_location": {"license": "publisher-specific"}}
    (rec,), _ = parse_works(body(w))
    assert (rec.license_status, rec.content_license, rec.venue) == (
        "other",
        "publisher-specific",
        None,
    )


@pytest.mark.parametrize(
    ("year", "ok"), [(1500, True), (1499, False), (NOW + 1, True), (NOW + 2, False)]
)
def test_year_bounds(year: int, ok: bool) -> None:
    good, bad = parse_works(body({**FULL, "publication_year": year}))
    if ok:
        assert good[0].year == year
    else:
        assert bad == [
            QuarantinedRecord(
                "ano fora do intervalo",
                {"id": FULL["id"], "doi": FULL["doi"], "publication_year": year},
            )
        ]


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        ({"publication_year": True}, "ano com tipo inválido"),
        ({"publication_year": "2020"}, "ano com tipo inválido"),
        ({"id": "W123"}, "id OpenAlex inválido"),
        ({"title": " ", "display_name": None}, "título ausente"),
        ({"title": "x" * 2001}, "título excede tamanho máximo"),
        ({"doi": "nao-e-doi"}, "DOI inválido"),
        ({"ids": {"pmid": "abc"}}, "PMID inválido"),
    ],
)
def test_rejection_reasons_and_summary(patch: dict[str, object], reason: str) -> None:
    w = {**FULL, **patch}
    good, (q,) = parse_works(body(w))
    assert good == []
    assert q.reason == reason
    assert q.payload == {k: w[k] for k in ("id", "doi", "publication_year")}


def test_non_object_record_summary() -> None:
    _, (q,) = parse_works(body([1, 2]))
    assert q == QuarantinedRecord("registro não é objeto", {"type": "list"})
    _, (q2,) = parse_works(body({"id": "x"}))
    assert q2.payload == {"id": "x"}  # só chaves presentes


def test_title_boundary_2000_ok() -> None:
    (rec,), _ = parse_works(body({**FULL, "title": "y" * 2000}))
    assert len(rec.title) == 2000


def test_search_url_exact() -> None:
    assert build_search_url("  cana energia ", per_page=1) == (
        "https://api.openalex.org/works?search=cana+energia&per_page=1"
    )
    assert build_search_url("x", per_page=100).endswith("per_page=100")
    with pytest.raises(ValueError, match=r"^per_page deve estar entre 1 e 100$"):
        build_search_url("x", per_page=0)
    with pytest.raises(ValueError, match=r"^per_page deve estar entre 1 e 100$"):
        build_search_url("x", per_page=101)
    with pytest.raises(ValueError, match=r"^consulta vazia$"):
        build_search_url("   ", per_page=5)
