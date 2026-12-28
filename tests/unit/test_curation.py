"""Rascunho de curadoria: verificação e revisão (Sprint 10; INV-56, INV-57; T38, T39)."""

import json
from typing import Any

import pytest

from biogen import curation, jats
from biogen.inventory import CURATION_FIELDS

PUB = "pub:doi:10.1000/cana"
SHA = "a" * 64
XML = (
    b'<?xml version="1.0" encoding="UTF-8"?><article><body>'
    b"<p>The trial was rainfed at Campos, harvested in 2019 at 12 months, plant cane, "
    b"with four replicates (trial E1).</p>"
    b"<table-wrap><caption><p>Dry matter yield (t ha-1) and lignin (% dry mass)</p></caption>"
    b"<table><tr><td>RB867515</td><td>45.3</td><td>21,4</td></tr>"
    b"<tr><td>SP80-3280</td><td>38.1</td><td>19.9</td></tr></table></table-wrap>"
    b"</body></article>"
)
TEXT = jats.to_text(XML)
SOURCES = {SHA: curation.Source(PUB, TEXT)}
TRAITS = {"trait:biomass", "trait:lignin", "trait:fiber", "trait:cellulose",
          "trait:hemicellulose", "trait:sucrose"}  # fmt: skip
ROW: dict[str, Any] = {
    "cultivar": "RB867515", "trait": "trait:biomass", "value": 45.3, "unit": "t/ha",
    "basis": "dry", "environment": "Campos, rainfed", "method": "dry matter yield",
    "publication": PUB, "locator": "Table 1", "excerpt": "RB867515 | 45.3 | 21,4",
    "unit_excerpt": "Dry matter yield (t ha-1)", "cycle": 1, "age_months": 12,
    "irrigation": "no", "site": "Campos", "year": 2019, "replicates": 4, "trial": "E1",
    "context_excerpt": "rainfed at Campos, harvested in 2019 at 12 months, plant cane, "
    "with four replicates (trial E1)",
    "source_sha256": SHA, "drafted_by": "assistant",
}  # fmt: skip


def jsonl(*rows: dict[str, Any]) -> str:
    return "".join(json.dumps(r) + "\n" for r in rows)


def run(*rows: dict[str, Any]) -> dict[str, Any]:
    return curation.check(jsonl(*rows), publications={PUB}, traits=TRAITS, sources=SOURCES)


def problems(*rows: dict[str, Any]) -> list[tuple[int, str, str]]:
    return [(p["line"], p["field"], p["problem"]) for p in run(*rows)["problems"]]


def test_draft_fields_are_v1_plus_curation_fields() -> None:
    assert set(curation.DRAFT_FIELDS) == set(ROW) | curation.OPTIONAL_DRAFT_FIELDS
    assert {"header_excerpt", "method_class", "tissue"} == set(curation.OPTIONAL_DRAFT_FIELDS)
    assert set(CURATION_FIELDS) <= set(curation.DRAFT_FIELDS)


def test_valid_draft() -> None:
    lignin = {**ROW, "trait": "trait:lignin", "value": 21.4, "unit": "%",
              "unit_excerpt": "lignin (% dry mass)"}  # fmt: skip
    no_context = {**ROW, "cultivar": "SP80-3280", "value": 38.1,
                  "excerpt": "SP80-3280 | 38.1", **dict.fromkeys(curation.CONTEXT, None),
                  "context_excerpt": None}  # fmt: skip
    out = run(ROW, lignin, no_context)
    assert out == {"status": "valid", "rows": 3, "valid_rows": 3, "problems": []}


@pytest.mark.parametrize(
    ("change", "field", "problem"),
    [
        ({"excerpt": "RB867515 | 45.3 | 21.4"}, "excerpt", "trecho não está na fonte"),
        ({"unit_excerpt": "Fresh matter yield"}, "unit_excerpt", "trecho não está na fonte"),
        ({"context_excerpt": "irrigated at Campos"}, "context_excerpt", "trecho não está na fonte"),
        ({"value": 45.0}, "value", "valor não aparece no trecho"),
        ({"value": 4.53}, "value", "valor não aparece no trecho"),
        ({"cultivar": "SP80-3280"}, "cultivar", "cultivar não aparece no trecho"),
        ({"excerpt": "45.3"}, "excerpt", "trecho curto demais"),
        ({"source_sha256": "b" * 64}, "source_sha256", "fonte não registrada"),
        (
            {"publication": "pub:doi:10.1000/outra"},
            "publication",
            "publicação inexistente no catálogo",
        ),
        ({"trait": "trait:sucrose", "unit": "%"}, "trait", "característica fora do escopo"),
        ({"basis": "fresh"}, "basis", "biomassa só em base seca"),
        ({"drafted_by": "model"}, "drafted_by", "opção inválida"),
        ({"cycle": 0}, "cycle", "fora do intervalo"),
        ({"cycle": 1.5}, "cycle", "tipo inválido"),
        ({"year": 1800}, "year", "fora do intervalo"),
        ({"replicates": True}, "replicates", "tipo inválido"),
        ({"age_months": 0}, "age_months", "fora do intervalo"),
        ({"irrigation": "rainfed"}, "irrigation", "opção inválida"),
        ({"context_excerpt": None}, "context_excerpt", "contexto sem trecho"),
        ({"site": ""}, "site", "texto vazio"),
        ({"value": "45.3"}, "value", "tipo inválido"),
        ({"value": -1}, "value", "fora do intervalo"),
        ({"locator": 3}, "locator", "tipo inválido"),
    ],
)
def test_each_rule(change: dict[str, Any], field: str, problem: str) -> None:
    assert problems({**ROW, **change}) == [(1, field, problem)]


def test_percent_ceiling_and_source_of_another_publication() -> None:
    over = {**ROW, "trait": "trait:lignin", "unit": "%", "value": 145.3,
            "excerpt": "RB867515 | 45.3 | 21,4"}  # fmt: skip
    assert (1, "value", "fora do intervalo") in problems(over)
    other = curation.Source("pub:doi:10.1000/outra", TEXT)
    out = curation.check(
        jsonl(ROW), publications={PUB, other.publication}, traits=TRAITS, sources={SHA: other}
    )
    assert [p["problem"] for p in out["problems"]] == ["fonte de outra publicação"]


def test_context_excerpt_may_be_a_list_of_literal_excerpts() -> None:
    spread = ["rainfed at Campos, harvested in 2019", "with four replicates (trial E1)"]
    assert problems({**ROW, "context_excerpt": spread}) == []
    cases: list[tuple[list[object], str]] = [
        ([], "número de trechos inválido"),
        (["rainfed at Campos"] * 6, "número de trechos inválido"),
        (["rainfed at Campos", 3], "tipo inválido"),
        (["rainfed at Campos", "curto"], "trecho curto demais"),
        ([spread[0], "irrigated at Campos"], "trecho não está na fonte"),
    ]
    for bad, problem in cases:
        assert problems({**ROW, "context_excerpt": bad}) == [(1, "context_excerpt", problem)]
    ((_, extra),) = curation.to_records([{**ROW, "context_excerpt": spread}])
    assert json.loads(str(extra["context_excerpt"])) == spread
    console = Console(["s"])
    curation.review([{**ROW, "context_excerpt": spread}], ask=console.ask, show=console.show,
                    titles={})  # fmt: skip
    assert " … ".join(spread) in console.shown[0]


def test_td_with_paragraph_keeps_its_text() -> None:
    xml = b"<article><table><tr><td><p>RB867515</p></td><td>1</td></tr></table></article>"
    assert jats.to_text(xml) == "RB867515 | 1"


def test_context_all_null_must_not_carry_an_excerpt() -> None:
    row = {**ROW, **dict.fromkeys(curation.CONTEXT, None)}
    assert problems(row) == [(1, "context_excerpt", "trecho sem contexto")]


def test_structure_problems_stop_the_row() -> None:
    extra = {**ROW, "note": "x"}
    missing = {k: v for k, v in ROW.items() if k != "trial"}
    text = jsonl(extra, missing) + "[1]\n{\n"
    out = curation.check(text, publications={PUB}, traits=TRAITS, sources=SOURCES)
    assert [(p["line"], p["problem"]) for p in out["problems"]] == [
        (1, "campos desconhecidos: note"),
        (2, "campos ausentes: trial"),
        (3, "registro não é objeto"),
        (4, "JSON inválido"),
    ]
    assert (out["status"], out["rows"], out["valid_rows"]) == ("invalid", 4, 0)


def test_repeated_row_and_empty_or_huge_file() -> None:
    assert problems(ROW, ROW) == [(2, "", "medida repetida")]
    with pytest.raises(curation.CurationError):
        curation.check("\n", publications={PUB}, traits=TRAITS, sources=SOURCES)
    with pytest.raises(curation.CurationError):
        curation.check(jsonl(ROW) * (curation.MAX_ROWS + 1), publications={PUB},
                       traits=TRAITS, sources=SOURCES)  # fmt: skip


def test_value_matching_is_exact_decimal() -> None:
    assert curation.value_in("RB867515 | 45.30 | x", 45.3)
    assert curation.value_in("21,4 %", 21.4)
    assert not curation.value_in("RB867515 | 145.3", 45.3)
    assert not curation.value_in("45.31", 45.3)
    assert curation.value_in("12 months", 12)


def test_cultivar_matching_uses_adjacent_tokens() -> None:
    assert curation.mentions("SP 80-3280 | 38.1", "SP803280")
    assert curation.mentions("cv. RB867515 had", "RB867515")
    assert not curation.mentions("RB8675150 | 1", "RB867515")
    assert not curation.mentions("RB 86 75 15", "RB867515")


def test_to_records_splits_observation_and_curation_fields() -> None:
    ((obs, extra),) = curation.to_records([ROW])
    assert (obs.cultivar, obs.excerpt) == ("RB867515", ROW["excerpt"])
    assert set(extra) == set(CURATION_FIELDS)
    assert extra["trial"] == "E1"


class Console:
    def __init__(self, answers: list[str]) -> None:
        self.answers = answers
        self.shown: list[str] = []
        self.prompts: list[str] = []

    def ask(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.answers.pop(0)

    def show(self, text: str) -> None:
        self.shown.append(text)


def test_review_records_each_decision() -> None:
    rows = [ROW, {**ROW, "value": 38.1, "cultivar": "SP80-3280", "excerpt": "SP80-3280 | 38.1"},
            {**ROW, "locator": "Table 2"}]  # fmt: skip
    console = Console(["talvez", "S", "n", "q"])
    confirmed, counts = curation.review(rows, ask=console.ask, show=console.show, titles={})
    assert confirmed == [ROW]
    assert counts == {"confirmed": 1, "rejected": 1, "skipped": 0, "not_reviewed": 1}
    assert len(console.prompts) == 4  # resposta inválida repete a pergunta
    assert "RB867515 | 45.3 | 21,4" in console.shown[0]
    assert "Dry matter yield (t ha-1)" in console.shown[0]


def test_review_skip_and_end_of_input() -> None:
    console = Console(["p"])

    def ask(prompt: str) -> str:
        if console.answers:
            return console.ask(prompt)
        raise EOFError

    confirmed, counts = curation.review([ROW, ROW], ask=ask, show=console.show, titles={PUB: "T"})
    assert confirmed == []
    assert counts == {"confirmed": 0, "rejected": 0, "skipped": 1, "not_reviewed": 1}
    assert "T" in console.shown[0]
