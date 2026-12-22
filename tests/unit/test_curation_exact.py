"""Fronteiras e mensagens exatas da curadoria (Sprint 10; lacunas achadas por mutação).

Valores aqui são sintéticos (fixture de teste), não dados científicos.
"""

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from biogen import curation, jats
from biogen.ingest import europepmc as ep
from tests.unit.test_curation import PUB, ROW, SHA, SOURCES, TRAITS, Console, jsonl, problems


def check(text: str) -> dict[str, Any]:
    return curation.check(text, publications={PUB}, traits=TRAITS, sources=SOURCES)


@pytest.mark.parametrize(
    ("change", "field", "problem"),
    [
        ({"cultivar": "unknown"}, "cultivar", "cultivar não identificada"),
        ({"trait": "trait:height"}, "trait", "característica fora do léxico"),
        ({"unit": "kg"}, "unit", "unidade não permitida"),
        ({"basis": "wet"}, "basis", "opção inválida"),
        ({"source_sha256": "A" * 64}, "source_sha256", "SHA-256 inválido"),
        ({"method": None}, "method", "tipo inválido"),
        ({"method": "m" * 201}, "method", "texto longo demais"),
        ({"environment": "e" * 2001}, "environment", "texto longo demais"),
        ({"excerpt": "x" * 2001}, "excerpt", "texto longo demais"),
        ({"context_excerpt": ["rainfed at Campos", None]}, "context_excerpt", "tipo inválido"),
    ],
)
def test_each_field_rule_is_exact(change: dict[str, Any], field: str, problem: str) -> None:
    assert problems({**ROW, **change}) == [(1, field, problem)]


def test_trait_with_units_but_outside_the_lexicon_is_refused() -> None:
    lignin = {**ROW, "trait": "trait:lignin", "unit": "%", "value": 21.4}
    out = curation.check(
        jsonl(lignin), publications={PUB}, traits={"trait:biomass"}, sources=SOURCES
    )
    assert out["problems"] == [
        {"line": 1, "field": "trait", "problem": "característica fora do léxico"}
    ]


def test_boundaries_are_inclusive() -> None:
    ok: list[dict[str, Any]] = [
        {"method": "m" * 200},
        {"environment": "e" * 2000},
        {"cycle": 50},
        {"year": 2100},
        {"age_months": 0.5},
        {"age_months": 10.5},
        {"context_excerpt": ["rainfed at Campos"] * 5},
        {"unit_excerpt": "Dry matter"},  # exatamente 10 caracteres
    ]
    for change in ok:
        assert problems({**ROW, **change}) == [], change
    zero = {**ROW, "value": 0, "excerpt": "SP80-3280 | 38.1 | 0"}
    assert ("value", "valor não aparece no trecho") not in [(f, p) for _, f, p in problems(zero)]
    assert ("value", "fora do intervalo") not in [(f, p) for _, f, p in problems(zero)]
    hundred = {**ROW, "trait": "trait:lignin", "unit": "%", "value": 100}
    assert (1, "value", "fora do intervalo") not in problems(hundred)


def test_source_of_another_publication_names_the_field() -> None:
    other = curation.Source("pub:doi:10.1000/outra", SOURCES[SHA].text)
    out = curation.check(
        jsonl(ROW), publications={PUB, other.publication}, traits=TRAITS, sources={SHA: other}
    )
    assert out["problems"] == [
        {"line": 1, "field": "source_sha256", "problem": "fonte de outra publicação"}
    ]


def test_cultivar_code_at_the_end_of_the_excerpt() -> None:
    assert curation.mentions("yield of RB867515", "RB867515")
    assert curation.mentions("yield of SP 80-3280", "SP803280")


def test_parsing_continues_after_blank_and_bad_lines() -> None:
    out = check("\n" + "{\n" + jsonl(ROW))
    assert out["problems"] == [{"line": 2, "field": "", "problem": "JSON inválido"}]
    assert (out["rows"], out["valid_rows"]) == (2, 1)
    two = {**ROW, "a": 1, "b": 2}
    assert check(jsonl(two))["problems"][0]["problem"] == "campos desconhecidos: a, b"
    short = {k: v for k, v in ROW.items() if k not in ("site", "trial")}
    assert check(jsonl(short))["problems"][0]["problem"] == "campos ausentes: site, trial"
    with pytest.raises(curation.CurationError, match=r"^rascunho vazio$"):
        check("\n")
    with pytest.raises(curation.CurationError, match=r"^linhas demais$"):
        check(jsonl(ROW) * (curation.MAX_ROWS + 1))


def test_validation_continues_after_bad_and_repeated_rows() -> None:
    other = {**ROW, "cultivar": "SP80-3280", "value": 38.1, "excerpt": "SP80-3280 | 38.1"}
    reordered = dict(reversed(list(ROW.items())))
    out = check(jsonl({**ROW, "value": 1.0}, ROW, reordered, other))
    assert [(p["line"], p["problem"]) for p in out["problems"]] == [
        (1, "valor não aparece no trecho"),
        (3, "medida repetida"),
    ]
    assert out["valid_rows"] == 2


def test_list_excerpts_are_stored_as_utf8_json() -> None:
    row = {**ROW, "context_excerpt": ["Karnal, Índia (sintético)", "três repetições"]}
    ((_, extra),) = curation.to_records([row])
    assert extra["context_excerpt"] == '["Karnal, Índia (sintético)", "três repetições"]'


def test_review_card_is_exact() -> None:
    bare = {**ROW, **dict.fromkeys(curation.CONTEXT, None), "context_excerpt": None}
    console = Console(["s", "s"])
    confirmed, counts = curation.review(
        [ROW, bare], ask=console.ask, show=console.show, titles={PUB: "Título"}
    )
    assert counts == {"confirmed": 2, "rejected": 0, "skipped": 0, "not_reviewed": 0}
    assert confirmed == [ROW, bare]
    assert console.shown[0] == "\n".join(
        [
            "--- Medida 1/2 (rascunho: assistant) ---",
            f"Publicação: {PUB} — Título",
            "Localização: Table 1",
            "Cultivar: RB867515",
            "Medida: trait:biomass = 45.3 t/ha (base dry)",
            "Método: dry matter yield",
            "Contexto: cycle=1, age_months=12, irrigation=no, site=Campos, year=2019, "
            "replicates=4, trial=E1",
            "Trecho: RB867515 | 45.3 | 21,4",
            "Trecho da unidade: Dry matter yield (t ha-1)",
            "Trecho(s) do contexto: " + ROW["context_excerpt"],
        ]
    )
    assert console.shown[1].splitlines()[0] == "--- Medida 2/2 (rascunho: assistant) ---"
    assert "Contexto: não informado" in console.shown[1].splitlines()
    assert console.shown[1].splitlines()[-1] == "Trecho(s) do contexto: —"
    untitled = Console(["n"])
    curation.review([ROW], ask=untitled.ask, show=untitled.show, titles={})
    assert untitled.shown[0].splitlines()[1] == f"Publicação: {PUB}"


def test_jats_namespaces_inline_tails_and_nested_cells() -> None:
    xml = (
        b'<article xmlns="http://jats.example/ns"><body>'
        b"<p>Yield of <italic>cane</italic></p>"
        b"<table><tr><td><bold>4</bold>5.3</td></tr></table></body></article>"
    )
    assert jats.to_text(xml) == "Yield of cane\n45.3"


@pytest.mark.parametrize(
    ("inner", "expected"),
    [
        (b"<tr><td>a</td></tr>", "A B\na"),
        (b"<table>loose <tr><td>a</td></tr></table>", "A B\na"),
        (b"<table-wrap>loose words</table-wrap>", "A B"),
    ],
)
def test_jats_table_parts_never_merge_into_the_paragraph(inner: bytes, expected: str) -> None:
    assert jats.to_text(b"<article><p>A " + inner + b" B</p></article>") == expected


def test_jats_refusals_are_exact() -> None:
    edge = b"<a>" + b" " * (jats.MAX_BYTES - 7) + b"</a>"
    assert len(edge) == jats.MAX_BYTES
    assert jats.to_text(edge) == ""
    cases = [
        (edge + b" ", "^XML excede o tamanho máximo$"),
        (b"<a>\xff</a>", "^XML não está em UTF-8$"),
        (b'<!ENTITY x "y"><a/>', "^XML com declaração de entidade ou subconjunto interno$"),
        (b"<!DOCTYPE a [ ]><a/>", "^XML com declaração de entidade ou subconjunto interno$"),
        (b"<a>", "^XML inválido$"),
    ]
    for data, message in cases:
        with pytest.raises(jats.JatsError, match=message):
            jats.to_text(data)


def test_europepmc_limits_are_inclusive_and_messages_exact() -> None:
    assert ep.build_search_url("c" * ep.MAX_QUERY, page_size=1)
    assert ep.build_search_url("cane", page_size=ep.MAX_PAGE)
    with pytest.raises(ValueError, match=r"^consulta vazia, longa ou com caractere de controle$"):
        ep.build_search_url("c" * (ep.MAX_QUERY + 1), page_size=1)
    with pytest.raises(ValueError, match=r"^DOI inválido$"):
        ep.safe_doi("not a doi")
    with pytest.raises(ValueError, match=r"^PMCID inválido$"):
        ep.build_fulltext_url("PMC")
    query = parse_qs(urlsplit(ep.build_doi_url("10.1000/x")).query)
    assert query["pageSize"] == ["2"]


def test_europepmc_title_limit_and_parse_messages() -> None:
    def parse(title: str) -> str:
        body = json.dumps({"resultList": {"result": [{"title": title}]}}).encode()
        return ep.parse_search(body)[0].title

    assert parse("t" * ep.MAX_TITLE) == "t" * ep.MAX_TITLE
    assert parse("t" * (ep.MAX_TITLE + 1)) == ""
    with pytest.raises(ep.ParseError, match=r"^resposta não é JSON UTF-8 válido$"):
        ep.parse_search(b"\xff")
    with pytest.raises(ep.ParseError, match=r"^estrutura inesperada: falta resultList.result$"):
        ep.parse_search(b"{}")
