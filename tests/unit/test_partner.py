"""Modelo de dados do parceiro v1 (Sprint 9; INV-54, INV-55)."""

import pytest

from biogen import partner
from biogen.baseline_gate import CONTEXT_FIELDS

ROW = {
    "cultivar": "RB867515", "trait": "trait:biomass", "value": "30.5", "unit": "t/ha/yr",
    "basis": "dry", "cycle": "1", "age_months": "12", "irrigation": "no",
    "site": "Local A", "year": "2020", "replicates": "4", "trial": "E1",
    "method": "estufa 65C", "standard_error": "",
}  # fmt: skip


def csv_of(*rows: dict[str, str], sep: str = ",") -> bytes:
    lines = [sep.join(partner.COLUMNS)]
    lines += [sep.join(r[c] for c in partner.COLUMNS) for r in rows]
    return ("\n".join(lines) + "\n").encode()


def problems(data: bytes) -> list[tuple[int, str, str]]:
    return [(p["line"], p["column"], p["problem"]) for p in partner.check(data)["problems"]]


def test_columns_cover_the_gate_context() -> None:
    assert set(CONTEXT_FIELDS) <= set(partner.REQUIRED)
    assert partner.template() == ",".join(partner.COLUMNS) + "\n"


def test_valid_file_groups_and_gate_distance() -> None:
    second = {**ROW, "cultivar": "SP80-3280", "trial": "E2"}
    out = partner.check(csv_of(ROW, second), genotyped={"SP803280"})
    assert (out["status"], out["rows"], out["problems"]) == ("valid", 2, [])
    assert out["groups"] == [
        {"trait": "trait:biomass", "unit": "t/ha/yr", "basis": "dry", "primary": True, "rows": 2,
         "cultivars": 2, "cultivars_with_genotype": 1, "trials": 2}
    ]  # fmt: skip
    assert out["gate"]["min_cultivars"] == 30
    assert out["gate"]["opens_gate"] is False
    assert "marcadores" in out["gate"]["note"]


def test_genotype_unknown_without_inventory() -> None:
    assert partner.check(csv_of(ROW))["groups"][0]["cultivars_with_genotype"] is None


@pytest.mark.parametrize(
    ("column", "value", "problem"),
    [
        ("cultivar", "", "vazio"),
        ("cultivar", "Saccharum officinarum", "cultivar não identificada"),
        ("cultivar", "RB867515 x SP803280", "cultivar não identificada"),
        ("trait", "trait:height", "característica fora do léxico"),
        ("value", "", "vazio"),
        ("value", "abc", "número inválido"),
        ("value", "nan", "número inválido"),
        ("value", "inf", "número inválido"),
        ("value", "1e999", "número inválido"),
        ("value", "-1", "fora do intervalo"),
        ("value", "1_000", "número inválido"),
        ("unit", "%", "unidade não permitida"),
        ("basis", "seca", "opção inválida"),
        ("irrigation", "talvez", "opção inválida"),
        ("cycle", "0", "fora do intervalo"),
        ("cycle", "1.5", "inteiro inválido"),
        ("age_months", "0", "fora do intervalo"),
        ("year", "20", "fora do intervalo"),
        ("year", "2101", "fora do intervalo"),
        ("replicates", "0", "fora do intervalo"),
        ("site", " ", "vazio"),
        ("trial", "=1+1", "parece fórmula"),
        ("method", "@x", "parece fórmula"),
        ("site", "x" * 201, "texto longo demais"),
        ("standard_error", "-0.1", "fora do intervalo"),
    ],
)
def test_each_rule(column: str, value: str, problem: str) -> None:
    assert problems(csv_of({**ROW, column: value})) == [(2, column, problem)]


@pytest.mark.parametrize(
    ("unit", "value", "ok"),
    [("%", "100", True), ("%", "100.1", False), ("g/kg", "1000", True), ("g/kg", "1001", False)],
)
def test_composition_limits(unit: str, value: str, ok: bool) -> None:
    row = {**ROW, "trait": "trait:cellulose", "unit": unit, "value": value}
    assert problems(csv_of(row)) == ([] if ok else [(2, "value", "fora do intervalo")])


def test_semicolon_accepts_decimal_comma_and_refuses_ambiguous_thousands() -> None:
    assert problems(csv_of({**ROW, "value": "30,5"}, sep=";")) == []
    ambiguous = problems(csv_of({**ROW, "value": "1.234"}, sep=";"))
    assert ambiguous == [(2, "value", "número ambíguo")]
    assert problems(csv_of({**ROW, "value": "1.234"})) == []
    assert problems(csv_of({**ROW, "value": "1.234,5"}, sep=";")) == [
        (2, "value", "número inválido")
    ]


def test_bom_and_crlf_are_accepted() -> None:
    assert problems(b"\xef\xbb\xbf" + csv_of(ROW).replace(b"\n", b"\r\n")) == []


def test_duplicate_measurement() -> None:
    again = {**ROW, "cultivar": "RB 86-7515", "value": "31"}
    assert problems(csv_of(ROW, again)) == [(3, "", "medida repetida")]
    assert problems(csv_of(ROW, {**ROW, "cycle": "2"})) == []


def test_wrong_number_of_cells() -> None:
    assert problems(csv_of(ROW) + b"a,b\n") == [(3, "", "número de colunas errado")]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "arquivo vazio"),
        (csv_of(), "nenhuma linha de dados"),
        ("local;é".encode("cp1252"), "arquivo não está em UTF-8"),
        (b"cultivar,trait\n", "colunas ausentes"),
        (csv_of(ROW).replace(b"standard_error", b"telefone"), "colunas desconhecidas"),
        (csv_of(ROW).replace(b"standard_error", b"method", 1), "colunas repetidas"),
        (csv_of(ROW) + b'"aberta', "CSV malformado"),
        (b"x" * (partner.MAX_BYTES + 1), "arquivo maior que o limite"),
    ],
)
def test_unreadable_files(data: bytes, message: str) -> None:
    with pytest.raises(partner.PartnerError) as exc:
        partner.check(data)
    assert str(exc.value) == message


def test_too_many_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(partner, "MAX_ROWS", 1)
    assert partner.check(csv_of(ROW))["status"] == "valid"
    with pytest.raises(partner.PartnerError) as exc:
        partner.check(csv_of(ROW, {**ROW, "cycle": "2"}))
    assert str(exc.value) == "linhas demais"


def test_size_limit_is_inclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    data = csv_of(ROW)
    monkeypatch.setattr(partner, "MAX_BYTES", len(data))
    assert partner.check(data)["status"] == "valid"


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("value", "0"),
        ("value", "0.5"),
        ("age_months", "0.5"),
        ("age_months", "150"),
        ("standard_error", "0"),
        ("cycle", "50"),
        ("year", "1900"),
        ("year", "2100"),
        ("replicates", "1000"),
        ("site", "x" * 200),
        ("site", "Xapuri"),
    ],
)
def test_accepted_limits(column: str, value: str) -> None:
    assert problems(csv_of({**ROW, column: value})) == []


def test_percent_limit_applies_only_to_the_value() -> None:
    row = {**ROW, "trait": "trait:fiber", "unit": "%", "value": "15", "age_months": "150"}
    assert problems(csv_of(row)) == []


def test_number_that_overflows_to_infinity() -> None:
    assert problems(csv_of({**ROW, "value": "9" * 400})) == [(2, "value", "número inválido")]


def test_semicolon_file_accepts_plain_decimal_point() -> None:
    assert problems(csv_of({**ROW, "value": "30.5"}, sep=";")) == []


def test_separator_comes_from_the_whole_header_line_only() -> None:
    assert problems(csv_of({**ROW, "site": "Campos; RJ"}, {**ROW, "cycle": "2"})) == []
    spaced = csv_of(ROW, sep=";").replace(b"cultivar;", b"cultivar ; ", 1)
    assert problems(spaced) == []


def test_every_bad_line_is_reported() -> None:
    data = csv_of(ROW, {**ROW, "basis": "x"}, ROW)
    data += b"a,b\n" + csv_of({**ROW, "year": "1"}).split(b"\n", 1)[1]
    out = partner.check(data)
    assert [(p["line"], p["problem"]) for p in out["problems"]] == [
        (3, "opção inválida"),
        (4, "medida repetida"),
        (5, "número de colunas errado"),
        (6, "fora do intervalo"),
    ]
    assert (out["rows"], out["valid_rows"], out["version"]) == (5, 1, 1)


def test_standard_error_column_is_optional() -> None:
    lines = csv_of(ROW).decode().split("\n")
    data = "\n".join(line.rpartition(",")[0] for line in lines[:2]).encode()
    assert problems(data) == []


def test_report_shape() -> None:
    out = partner.check(csv_of(ROW))
    assert set(out) == {
        "status", "version", "rows", "valid_rows", "problems", "groups", "gate",
    }  # fmt: skip
    assert out["gate"] == {
        "min_cultivars": 30, "min_publications": 3, "opens_gate": False, "note": partner.NOTE,
    }  # fmt: skip
