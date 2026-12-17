"""Comportamentos exatos da API apontados pela mutação da Sprint 7 (mensagens, limites, cursor)."""

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest

from biogen import api, search
from biogen.api import ApiError, decode_cursor, encode_cursor, problem
from tests.snapshot_fixture import SNAP, call, header


def detail(target: str, **kwargs: Any) -> tuple[int, str]:
    resp = call(target, **kwargs)
    body = json.loads(resp.body)
    return resp.status, body["detail"]


def test_api_error_message_is_detail() -> None:
    assert str(ApiError(HTTPStatus.BAD_REQUEST, "x")) == "x"


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("/v1/cultivars?cursor=!!", (400, "cursor inválido")),
        ("/v1/cultivars?cursor=gA", (400, "cursor inválido")),
        ("/v1/cultivars/", (404, "rota não encontrada")),
        ("/v1/evidence/W999", (404, "publicação não encontrada")),
        ("/v2/cultivars", (404, "rota não encontrada")),
        ("/v1/cultivars/a/b", (404, "rota não encontrada")),
        ("/v1/nada", (404, "rota não encontrada")),
        ("/v1/health?x=1", (400, "parâmetro desconhecido: x")),
        ("/v1/openapi.json?x=1", (400, "parâmetro desconhecido: x")),
        ("/v1/cultivars?genotype=", (400, "genotype deve ser true ou false")),
    ],
)
def test_exact_problem_details(target: str, expected: tuple[int, str]) -> None:
    assert detail(target) == expected


def test_body_and_method_details() -> None:
    assert detail("/v1/cultivars", body=1) == (400, "GET e HEAD não aceitam corpo")
    status, text = detail("/v1/cultivars", method="POST")
    assert (status, text) == (405, "API somente leitura")


def test_query_field_limit() -> None:
    query = "&".join(f"k{i}=1" for i in range(api.MAX_QUERY_FIELDS + 1))
    assert detail(f"/v1/cultivars?{query}") == (400, "consulta malformada")


def test_body_is_utf8_not_escaped() -> None:
    resp = call("/v1/nada")
    assert "rota não encontrada".encode() in resp.body
    assert b"\\u" not in resp.body


def test_problem_default_has_body() -> None:
    resp = problem(HTTPStatus.BAD_REQUEST, "x")
    assert json.loads(resp.body)["detail"] == "x"
    assert header(resp, "content-length") == str(len(resp.body))


def test_internal_error_on_head_has_no_body(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: object) -> None:
        raise RuntimeError("falha")

    monkeypatch.setattr(api, "_route", boom)
    head = call("/v1/cultivars", method="HEAD")
    get = call("/v1/cultivars")
    assert (head.status, head.body) == (500, b"")
    assert header(head, "content-length") == str(len(get.body))
    assert json.loads(get.body)["detail"] == "erro interno"


@pytest.mark.parametrize("size", range(1, 40))
def test_cursor_round_trip_every_length(size: int) -> None:
    for fill in ("A", "X", "Z9", "C0", "9"):
        key = (fill * size)[:size]
        token = encode_cursor(key)
        assert "=" not in token
        assert decode_cursor(token) == key


@pytest.mark.parametrize("mode", ["lexical", "vector", "hybrid"])
def test_search_passes_mode_and_rounds_score(mode: str) -> None:
    hits = SNAP.searcher.search("sugarcane biomass", 3, mode)
    resp = call(f"/v1/search?q=sugarcane+biomass&k=3&mode={mode}")
    results = json.loads(resp.body)["results"]
    assert [r["score"] for r in results] == [round(h.score, 6) for h in hits]
    assert all(r["score"] == round(r["score"], 6) for r in results)


def test_search_mode_changes_scores() -> None:
    lexical = SNAP.searcher.search("sugarcane biomass", 3, "lexical")
    hybrid = SNAP.searcher.search("sugarcane biomass", 3, "hybrid")
    assert [h.score for h in lexical] != [h.score for h in hybrid]


def test_cursor_whose_encoding_ends_in_x() -> None:
    # 'W' (0x57) em posição múltipla de 3 termina a codificação em 'X'
    assert encode_cursor("AAW") == "QUFX"
    assert decode_cursor("QUFX") == "AAW"


def test_hybrid_asks_each_index_for_the_candidate_depth(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []
    original = search.VectorIndex.search

    def spy(self: search.VectorIndex, q: str, k: int) -> list[search.Hit]:
        seen.append(k)
        return original(self, q, k)

    monkeypatch.setattr(search.VectorIndex, "search", spy)
    SNAP.searcher.search("sugarcane", 2, "hybrid")
    assert seen == [search.CANDIDATES]


def test_openapi_is_decoded_as_utf8() -> None:
    raw = (Path(api.__file__).parent / "openapi.json").read_bytes()
    assert api.load_openapi() == json.loads(raw.decode("utf-8"))
