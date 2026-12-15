"""INV-28 e INV-29 — valores exatos do adaptador ENA (mensagens, limites, resumos).

Complementa test_ena.py fixando mensagens de quarentena, limites inclusivos e o resumo
gravado em quarentena. Corpos sintéticos; não são evidência.
"""

import json

import pytest

from biogen.cultivar import CultivarClass
from biogen.ingest.ena import (
    MAX_FIELD,
    EnaParseError,
    build_search_url,
    parse_records,
    source_url,
)


def body(rows: object) -> bytes:
    return json.dumps(rows).encode()


def sample(**extra: object) -> dict[str, object]:
    return {"sample_accession": "SAMN00000001", "tax_id": "4547", **extra}


def test_search_url_is_exact() -> None:
    assert build_search_url("taxon", tax_root=1) == (
        "https://www.ebi.ac.uk/ena/portal/api/search?result=taxon"
        "&query=tax_tree%281%29&fields=tax_id%2Cscientific_name%2Crank%2Clineage"
        "&format=json&limit=0"
    )


@pytest.mark.parametrize("root", [1, 999_999_999])
def test_tax_root_bounds_are_inclusive(root: int) -> None:
    assert f"tax_tree%28{root}%29" in build_search_url("study", tax_root=root)


@pytest.mark.parametrize("root", [0, 1_000_000_000])
def test_tax_root_out_of_range_message(root: int) -> None:
    with pytest.raises(ValueError, match=r"^tax_id raiz inválido$"):
        build_search_url("study", tax_root=root)


def test_unknown_kind_messages() -> None:
    with pytest.raises(ValueError, match=r"^tipo ENA desconhecido: 'gene'$"):
        build_search_url("gene")
    with pytest.raises(ValueError, match=r"^tipo ENA desconhecido: 'gene'$"):
        parse_records("gene", b"[]")


def test_source_url_taxon_and_other_kinds() -> None:
    (taxon,), _ = parse_records("taxon", body([{"tax_id": "4546"}]))
    (smp,), _ = parse_records("sample", body([sample()]))
    assert source_url(taxon) == "https://www.ebi.ac.uk/ena/browser/view/Taxon:4546"
    assert source_url(smp) == "https://www.ebi.ac.uk/ena/browser/view/SAMN00000001"


def test_field_length_limit_is_inclusive() -> None:
    ok, bad = parse_records("sample", body([sample(country="a" * MAX_FIELD)]))
    assert bad == []
    assert ok[0].fields["country"] == "a" * MAX_FIELD
    ok, bad = parse_records("sample", body([sample(country="a" * (MAX_FIELD + 1))]))
    assert ok == []
    assert [b.reason for b in bad] == ["campo excede tamanho: country"]


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (sample(country=7), "campo não textual: country"),
        ({"tax_id": "4547"}, "accession inválida"),
        ({"sample_accession": "SAMN1"}, "tax_id inválido"),
        (sample(study_accession="XYZ"), "referência inválida: study_accession"),
    ],
)
def test_quarantine_reasons_are_exact(row: dict[str, object], reason: str) -> None:
    ok, bad = parse_records("sample", body([row]))
    assert ok == []
    assert [b.reason for b in bad] == [reason]


def test_quarantine_summary_is_exact() -> None:
    long_acc = "S" * 100
    _, bad = parse_records("sample", body([[1], {"sample_accession": long_acc}, {}]))
    assert [b.reason for b in bad] == [
        "registro não é objeto",
        "accession inválida",
        "accession inválida",
    ]
    assert [b.payload for b in bad] == [
        {"kind": "sample", "type": "list"},
        {"kind": "sample", "accession": "S" * 64},
        {"kind": "sample", "accession": None},
    ]


def test_parse_error_messages_are_exact() -> None:
    with pytest.raises(EnaParseError, match=r"^resposta não é JSON UTF-8 válido$"):
        parse_records("sample", b"\xff")
    with pytest.raises(EnaParseError, match=r"^estrutura inesperada: a resposta não é uma lista$"):
        parse_records("sample", b"{}")


def test_record_carries_name_variety_and_strategy() -> None:
    (smp,), _ = parse_records(
        "sample",
        body([sample(scientific_name="Saccharum hybrid cultivar", variety="RB867515")]),
    )
    assert smp.scientific_name == "Saccharum hybrid cultivar"
    assert smp.cultivar.cls is CultivarClass.NAMED
    assert smp.cultivar.key == "RB867515"
    assert smp.strategy is None
    (run,), _ = parse_records(
        "read_run",
        body([{"run_accession": "SRR1", "tax_id": "4547", "library_strategy": "WGS"}]),
    )
    assert run.strategy == "WGS"
