"""Adaptador Europe PMC (Sprint 10; INV-59). Formato conferido numa resposta real em 2026-12-21."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from biogen.ingest import europepmc as ep
from biogen.ingest.openalex import build_doi_filter_url

RESULT = {
    "id": "43022917", "source": "MED", "pmcid": "PMC13756600", "doi": "10.1016/J.VAS.2026.100925",
    "title": "Comparison of lignin methods across sugarcane cultivars", "pubYear": "2026",
    "isOpenAccess": "Y", "inEPMC": "Y", "license": "cc by-nc",
}  # fmt: skip


def body(*results: object) -> bytes:
    return json.dumps({"hitCount": len(results), "resultList": {"result": list(results)}}).encode()


def query_of(url: str) -> dict[str, list[str]]:
    parts = urlsplit(url)
    assert (parts.scheme, parts.hostname) == ("https", ep.API_HOST)
    assert parts.path.startswith(ep.REST_PATH + "/")
    return parse_qs(parts.query)


def test_search_url_restricts_to_open_access_and_core_json() -> None:
    q = query_of(ep.build_search_url(" sugarcane dry matter ", page_size=5))
    assert q == {
        "query": ["(sugarcane dry matter) AND OPEN_ACCESS:y"],
        "format": ["json"],
        "resultType": ["core"],
        "pageSize": ["5"],
    }


@pytest.mark.parametrize("query", ["", "   ", "a\nb", "x" * 501])
def test_search_url_rejects_bad_queries(query: str) -> None:
    with pytest.raises(ValueError, match="consulta"):
        ep.build_search_url(query, page_size=5)


@pytest.mark.parametrize("size", [0, 26])
def test_search_url_rejects_page_size(size: int) -> None:
    with pytest.raises(ValueError, match="page_size"):
        ep.build_search_url("cane", page_size=size)


def test_doi_url_quotes_a_normalized_doi() -> None:
    q = query_of(ep.build_doi_url("https://doi.org/10.1016/J.VAS.2026.100925"))
    assert q["query"] == ['DOI:"10.1016/j.vas.2026.100925"']
    assert q["resultType"] == ["core"]


@pytest.mark.parametrize("doi", ["", "not a doi", '10.1000/a"b', "10.1000/a b"])
def test_doi_url_rejects_invalid_doi(doi: str) -> None:
    with pytest.raises(ValueError, match="DOI inválido"):
        ep.build_doi_url(doi)


def test_fulltext_url() -> None:
    assert ep.build_fulltext_url("PMC13756600") == (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13756600/fullTextXML"
    )
    for bad in ("13756600", "PMC", "PMC1/../x", "pmc123"):
        with pytest.raises(ValueError, match="PMCID"):
            ep.build_fulltext_url(bad)


def test_parse_search_reads_the_real_field_names() -> None:
    (c,) = ep.parse_search(body(RESULT))
    assert c == ep.Candidate(
        pmcid="PMC13756600",
        doi="10.1016/j.vas.2026.100925",
        title="Comparison of lignin methods across sugarcane cultivars",
        year=2026,
        open_access=True,
        in_epmc=True,
        license="cc by-nc",
    )
    assert (c.eligible, c.reasons()) == (True, [])


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"isOpenAccess": "N"}, "sem acesso aberto"),
        ({"inEPMC": "N"}, "texto completo fora do Europe PMC"),
        ({"pmcid": None}, "sem PMCID"),
        ({"license": None}, "licença ausente ou não Creative Commons"),
        ({"license": "other"}, "licença ausente ou não Creative Commons"),
    ],
)
def test_ineligible_reasons(change: dict[str, object], reason: str) -> None:
    (c,) = ep.parse_search(body({**RESULT, **change}))
    assert not c.eligible
    assert c.reasons() == [reason]


def test_parse_search_tolerates_odd_records_but_not_odd_envelopes() -> None:
    odd = {"pmcid": "PMC1/x", "doi": "x", "title": 3, "pubYear": "20x6", "license": 7}
    assert ep.parse_search(body("texto", odd)) == [
        ep.Candidate(None, None, "", None, False, False, None)
    ]
    for bad in (b"[]", b"{}", b'{"resultList": {}}', b"\xff", b"{"):
        with pytest.raises(ep.ParseError):
            ep.parse_search(bad)


def test_find_doi_requires_an_exact_match() -> None:
    other = {**RESULT, "doi": "10.1016/j.vas.2026.999999"}
    cands = ep.parse_search(body(other, RESULT))
    assert ep.find_doi(cands, "10.1016/j.vas.2026.100925") == cands[1]
    assert ep.find_doi(cands[:1], "10.1016/j.vas.2026.100925") is None


def test_openalex_doi_filter_url() -> None:
    parts = urlsplit(build_doi_filter_url("doi:10.1016/J.VAS.2026.100925"))
    assert (parts.hostname, parts.path) == ("api.openalex.org", "/works")
    assert parse_qs(parts.query) == {"filter": ["doi:10.1016/j.vas.2026.100925"], "per_page": ["1"]}
    with pytest.raises(ValueError, match="DOI inválido"):
        build_doi_filter_url("10.1000/a,b")
