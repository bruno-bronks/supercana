"""REQ: RF01 — identificadores normalizados (DOI inválido, PMID, chave de título)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen.ingest.identifiers import normalize_doi, normalize_pmid, title_key


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10.1016/J.BIOMBIOE.2020.105", "10.1016/j.biombioe.2020.105"),
        ("https://doi.org/10.1186/s13068-019-1600-x", "10.1186/s13068-019-1600-x"),
        ("http://dx.doi.org/10.1000/xyz", "10.1000/xyz"),
        ("doi:10.1000/ABC ", "10.1000/abc"),
    ],
)
def test_valid_dois(raw: str, expected: str) -> None:
    assert normalize_doi(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [None, "", "10.1/x", "11.1000/x", "10.1000/", "not a doi", "10.1000/a b", "10.1000/x\n"],
)
def test_invalid_dois_rejected(raw: str | None) -> None:
    assert normalize_doi(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12345678", "12345678"),
        ("https://pubmed.ncbi.nlm.nih.gov/12345678", "12345678"),
        ("https://pubmed.ncbi.nlm.nih.gov/12345678/", "12345678"),
        ("PMID:000123", "123"),
        ("abc", None),
        (None, None),
        ("0", None),
    ],
)
def test_pmid(raw: str | None, expected: str | None) -> None:
    assert normalize_pmid(raw) == expected


def test_title_key_ignores_case_accents_punctuation() -> None:
    a = title_key("Cana-Energia: Biomassa  e  Celulose!")
    b = title_key("cana energia biomassa e celulose")
    assert a == b
    assert title_key("Ação") == title_key("acao")


@pytest.mark.property
@given(st.text(max_size=200))
def test_normalizers_idempotent(s: str) -> None:
    d = normalize_doi(s)
    if d is not None:
        assert normalize_doi(d) == d
    p = normalize_pmid(s)
    if p is not None:
        assert normalize_pmid(p) == p
    assert title_key(title_key(s)) == title_key(s)
