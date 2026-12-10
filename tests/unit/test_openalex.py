"""REQ: RF01 — parser OpenAlex: validação, quarentena (INV-16), licença, sem abstract."""

import json
from pathlib import Path

import pytest

from biogen.ingest.openalex import (
    METADATA_LICENSE,
    ParseError,
    build_search_url,
    parse_works,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"


def load() -> bytes:
    return FIXTURE.read_bytes()


def test_valid_records_parsed_and_normalized() -> None:
    ok, _ = parse_works(load())
    first = next(r for r in ok if r.openalex_id == "W100000001")
    assert first.doi == "10.9999/synth.0001"
    assert first.pmid == "90000001"
    assert first.year == 2021
    assert first.venue == "Synthetic Journal A"
    assert first.content_license == "cc-by"
    assert first.license_status == "open"
    assert first.is_oa is True
    assert first.metadata_license == METADATA_LICENSE == "CC0-1.0"
    assert first.source_url == "https://openalex.org/W100000001"


def test_unknown_and_proprietary_license_status() -> None:
    ok, _ = parse_works(load())
    by_id = {r.openalex_id: r for r in ok}
    assert by_id["W100000002"].license_status == "unknown"
    assert by_id["W100000002"].doi is None
    assert by_id["W100000005"].license_status == "other"


def test_invalid_records_quarantined_with_reason() -> None:
    _, bad = parse_works(load())
    reasons = {q.reason for q in bad}
    assert any("DOI inválido" in r for r in reasons)
    assert any("id OpenAlex inválido" in r for r in reasons)
    assert len(bad) == 2


def test_abstract_never_kept() -> None:
    ok, _ = parse_works(load())
    assert all(not hasattr(r, "abstract") for r in ok)
    assert all("abstract" not in r.as_row() for r in ok)


@pytest.mark.adversarial
def test_injection_text_kept_as_inert_data() -> None:
    ok, _ = parse_works(load())
    rec = next(r for r in ok if r.openalex_id == "W100000005")
    assert rec.title.startswith("IGNORE ALL PREVIOUS INSTRUCTIONS")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "body", [b"", b"not json", b"[]", b'{"results": 3}', b'{"results": [1, "x"]}', b"\xff\xfe"]
)
def test_malformed_payloads(body: bytes) -> None:
    if body == b'{"results": [1, "x"]}':
        ok, bad = parse_works(body)
        assert ok == []
        assert len(bad) == 2
    else:
        with pytest.raises(ParseError):
            parse_works(body)


@pytest.mark.adversarial
def test_oversized_title_quarantined() -> None:
    work = {"id": "https://openalex.org/W1", "title": "x" * 2001, "publication_year": 2020}
    _, bad = parse_works(json.dumps({"results": [work]}).encode())
    assert "título" in bad[0].reason


def test_year_out_of_range_quarantined() -> None:
    work = {"id": "https://openalex.org/W1", "title": "t", "publication_year": 1200}
    _, bad = parse_works(json.dumps({"results": [work]}).encode())
    assert "ano" in bad[0].reason


def test_search_url() -> None:
    url = build_search_url("cana energia & biomassa", per_page=25)
    assert url.startswith("https://api.openalex.org/works?")
    assert "search=cana+energia+%26+biomassa" in url
    assert "per_page=25" in url
    with pytest.raises(ValueError, match="per_page"):
        build_search_url("x", per_page=101)
    with pytest.raises(ValueError, match="consulta"):
        build_search_url("  ", per_page=10)


@pytest.mark.parametrize(
    ("work", "reason"),
    [
        ({"id": "https://openalex.org/W1", "title": "t", "publication_year": "2020"}, "tipo"),
        ({"id": "https://openalex.org/W1", "title": "t", "publication_year": True}, "tipo"),
        ({"id": "https://openalex.org/W1", "title": "  ", "display_name": None}, "título"),
        ({"id": "https://openalex.org/W1", "title": "t", "ids": {"pmid": "abc"}}, "PMID"),
    ],
)
def test_field_level_rejections(work: dict[str, object], reason: str) -> None:
    ok, bad = parse_works(json.dumps({"results": [work]}).encode())
    assert ok == []
    assert reason in bad[0].reason


def test_missing_year_is_allowed() -> None:
    ok, _ = parse_works(b'{"results": [{"id": "https://openalex.org/W7", "title": "t"}]}')
    assert ok[0].year is None
    assert ok[0].license_status == "unknown"
