"""INV-61 — tabela transposta: cultivar no cabeçalho, coluna conferida por máquina (ADR-0020).

Valores aqui são sintéticos (fixture de teste), não dados científicos.
"""

from typing import Any

import pytest

from biogen import curation, jats
from tests.unit.test_curation import PUB, SHA, TRAITS, jsonl

HEADER = "Genotype | FIJI_62 | MQ239 | Q208"
LEAF = "Total fiber | 51.5 ± 2.1 | 55.9 ± 6.3 | 54.2 ± 3.7"
CULM = "Total fiber | 25.3 ± 2.0 | 30 ± 4.5 | 27.3 ± 5.9"
ORPHAN = "Total fiber | 9.9 | 8.8 | 7.7"


def _table(label: str, caption: str, rows: list[list[str]]) -> str:
    trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return (
        f"<table-wrap><label>{label}</label><caption><p>{caption}</p></caption>"
        f"<table>{trs}</table></table-wrap>"
    )


def _cells(line: str) -> list[str]:
    return line.split(" | ")


XML = (
    "<article><body><p>Plants were 12 months old, harvested in 2017 in triplicate.</p>"
    + _table("Table 1", "Leaf composition (% dry matter, DM)", [_cells(HEADER), _cells(LEAF)])
    + _table(
        "Table 2",
        "Culm composition (% dry matter, DM)",
        [_cells(HEADER), ["Clone", "Q208", "Q208", "MQ239"], _cells(CULM)],
    )
    + _table("Table 3", "Culm without header (% dry matter, DM)", [_cells(ORPHAN)])
    + "</body></article>"
).encode()
TEXT = jats.to_text(XML)
SOURCES = {SHA: curation.Source(PUB, TEXT)}
ROW: dict[str, Any] = {
    "cultivar": "MQ239", "trait": "trait:fiber", "value": 30, "unit": "%", "basis": "dry",
    "environment": "sintético", "method": "glucan + xylan + AIL + ASL",
    "publication": PUB, "locator": "Table 2, Total fiber", "excerpt": CULM,
    "unit_excerpt": "Culm composition (% dry matter, DM)",
    **dict.fromkeys(curation.CONTEXT), "context_excerpt": None,
    "header_excerpt": HEADER, "source_sha256": SHA, "drafted_by": "assistant",
}  # fmt: skip
MISMATCH = ("header_excerpt", "coluna da cultivar não confere")


def problems(*rows: dict[str, Any], sources: dict[str, curation.Source] = SOURCES) -> list[Any]:
    out = curation.check(jsonl(*rows), publications={PUB}, traits=TRAITS, sources=sources)
    return [(p["line"], p["field"], p["problem"]) for p in out["problems"]]


def test_fixture_lines_are_whole_table_rows() -> None:
    lines = TEXT.splitlines()
    assert lines.count(HEADER) == 2
    assert {CULM, LEAF, ORPHAN, "Table 2", "Table 3"} <= set(lines)


def test_aligned_columns_pass_in_each_table() -> None:
    fiji = {**ROW, "cultivar": "FIJI_62", "value": 25.3}
    q208 = {**ROW, "cultivar": "Q208", "value": 27.3}
    leaf = {**ROW, "value": 55.9, "excerpt": LEAF, "locator": "Table 1, Total fiber",
            "unit_excerpt": "Leaf composition (% dry matter, DM)"}  # fmt: skip
    assert problems(ROW, fiji, q208, leaf) == []


@pytest.mark.parametrize(
    "change",
    [
        {"cultivar": "Q208"},  # valor de outra coluna
        {"cultivar": "FIJI_62"},
        {"header_excerpt": "Genotype | FIJI_62 | MQ239"},  # pedaço de linha, não linha inteira
        {"excerpt": "fiber | 25.3 ± 2.0 | 30 ± 4.5"},  # pedaço de linha, mesmo sem deslocar
        {"excerpt": "25.3 ± 2.0 | 30 ± 4.5 | 27.3 ± 5.9"},  # pedaço que desloca as posições
        {"excerpt": ORPHAN, "value": 8.8},  # cabeçalho de outra tabela (Table 3 no meio)
    ],
)
def test_misaligned_or_foreign_header_is_refused(change: dict[str, Any]) -> None:
    assert problems({**ROW, **change}) == [(1, *MISMATCH)]


def test_cultivar_named_twice_in_header_is_refused() -> None:
    # 25.3 está na coluna da primeira Q208: só a regra de cultivar única recusa.
    row = {
        **ROW,
        "cultivar": "Q208",
        "value": 25.3,
        "header_excerpt": "Clone | Q208 | Q208 | MQ239",
    }
    assert problems(row) == [(1, *MISMATCH)]


def test_single_cell_row_is_not_a_table_row() -> None:
    xml = (
        "<article><body>"
        + _table("Table 9", "Culm (% dry matter, DM)", [["MQ239", "Q208"], ["Mean value 30"]])
        + "</body></article>"
    ).encode()
    sources = {SHA: curation.Source(PUB, jats.to_text(xml))}
    row = {**ROW, "unit_excerpt": "Culm (% dry matter, DM)", "header_excerpt": "MQ239 | Q208",
           "excerpt": "Mean value 30"}  # fmt: skip
    assert problems(row, sources=sources) == [(1, *MISMATCH)]


def test_rule_checks_the_column_not_the_role_of_the_number() -> None:
    # Resíduo (T41): 4.5 é o desvio-padrão, mas está na célula certa; só a revisão humana pega.
    assert problems({**ROW, "value": 4.5}) == []


def test_header_must_precede_the_row() -> None:
    xml = (
        "<article><body>"
        + _table("Table 9", "Culm (% dry matter, DM)", [_cells(CULM), _cells(HEADER)])
        + "</body></article>"
    ).encode()
    sources = {SHA: curation.Source(PUB, jats.to_text(xml))}
    row = {**ROW, "unit_excerpt": "Culm (% dry matter, DM)"}
    assert problems(row, sources=sources) == [(1, *MISMATCH)]


@pytest.mark.parametrize(("gap", "ok"), [(49, True), (50, False)])
def test_header_at_most_50_lines_above(gap: int, ok: bool) -> None:
    rows = [_cells(HEADER), *([["Filler", "1", "2", "3"]] * gap), _cells(CULM)]
    xml = ("<article><body>" + _table("Table 9", "Culm (% dry matter, DM)", rows)
           + "</body></article>").encode()  # fmt: skip
    text = jats.to_text(xml)
    lines = text.splitlines()
    assert lines.index(CULM) - lines.index(HEADER) == gap + 1
    sources = {SHA: curation.Source(PUB, text)}
    row = {**ROW, "unit_excerpt": "Culm (% dry matter, DM)"}
    assert problems(row, sources=sources) == ([] if ok else [(1, *MISMATCH)])


def test_non_table_excerpt_with_header_is_refused() -> None:
    row = {**ROW, "excerpt": "Plants were 12 months old, harvested in 2017 in triplicate.",
           "value": 12}  # fmt: skip
    assert problems(row) == [(1, *MISMATCH)]


@pytest.mark.parametrize(
    ("header", "problem"),
    [
        ("Genotype | FIJI_62 | MQ239 | Q240", "trecho não está na fonte"),
        ("Genotype", "trecho curto demais"),
        (["Genotype"], "tipo inválido"),
        ("   ", "texto vazio"),
    ],
)
def test_header_excerpt_text_rules(header: object, problem: str) -> None:
    assert problems({**ROW, "header_excerpt": header}) == [(1, "header_excerpt", problem)]


def test_without_header_a_transposed_row_still_fails_on_cultivar() -> None:
    assert problems({**ROW, "header_excerpt": None}) == [
        (1, "cultivar", "cultivar não aparece no trecho")
    ]
    missing = {k: v for k, v in ROW.items() if k != "header_excerpt"}
    assert problems(missing) == [(1, "cultivar", "cultivar não aparece no trecho")]


def test_header_is_optional_and_stored() -> None:
    assert "header_excerpt" in curation.DRAFT_FIELDS
    ((_, extra),) = curation.to_records([ROW])
    assert extra["header_excerpt"] == HEADER
    missing = {k: v for k, v in ROW.items() if k != "header_excerpt"}
    valid, _, _ = curation.validate(
        jsonl({**missing, "cultivar": "MQ239", "excerpt": CULM}),
        publications={PUB}, traits=TRAITS, sources=SOURCES,
    )  # fmt: skip
    assert valid == []  # sem cabeçalho a cultivar não está no trecho


def test_review_card_shows_the_header() -> None:
    shown: list[str] = []
    curation.review([ROW], ask=lambda _: "p", show=shown.append, titles={})
    assert f"Trecho do cabeçalho: {HEADER}" in shown[0]
    plain = {**ROW, "header_excerpt": None}
    shown.clear()
    curation.review([plain], ask=lambda _: "p", show=shown.append, titles={})
    assert "Trecho do cabeçalho" not in shown[0]
