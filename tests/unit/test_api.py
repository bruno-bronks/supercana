"""INV-42 a INV-45 — núcleo puro da API. Instantâneo sintético; não é evidência."""

import json
from typing import Any

import pytest

from biogen import api
from biogen.api import (
    DEFAULT_LIMIT,
    MAX_TARGET,
    SECURITY_HEADERS,
    check_host,
    check_token,
    decode_cursor,
    encode_cursor,
)
from tests.snapshot_fixture import SNAP, TOKEN, call, header, snapshot


def body(resp: api.Response) -> Any:
    return json.loads(resp.body)


def test_health_needs_no_token_and_returns_no_data() -> None:
    r = call("/v1/health", token=None)
    assert r.status == 200
    assert body(r) == {"status": "ok", "api_version": "1"}
    assert call("/v1/health?x=1", token=None).status == 400


@pytest.mark.parametrize(
    "target",
    ["/v1/cultivars", "/v1/hypotheses", "/v1/metrics", "/v1/openapi.json", "/v1/nada", "/x"],
)
def test_every_route_except_health_requires_token(target: str) -> None:
    r = call(target, token=None)
    assert r.status == 401
    assert header(r, "WWW-Authenticate") == api.CHALLENGE == api.AUTH_SCHEME + ' realm="biogen"'
    assert header(r, "Content-Type") == "application/problem+json; charset=utf-8"
    assert body(r) == {
        "type": "about:blank",
        "title": "Unauthorized",
        "status": 401,
        "detail": "token portador ausente ou inválido",
    }
    assert call(target, token="t" * 39).status == 401
    assert call(target, token=TOKEN + "x").status == 401


def test_security_headers_on_success_and_error() -> None:
    for r in (call("/v1/cultivars"), call("/v1/nada"), call("/v1/health", token=None)):
        for name, value in SECURITY_HEADERS:
            assert header(r, name) == value
        assert header(r, "Content-Length") == str(len(r.body))


def test_cultivar_page_shape_and_defaults() -> None:
    page = body(call("/v1/cultivars"))
    assert page["snapshot_id"] == SNAP.snapshot_id
    assert page["total"] == 4
    assert [i["key"] for i in page["items"]] == ["Q240", "R570", "RB867515", "SP803280"]
    assert page["next_cursor"] is None
    assert page["items"][3] == {
        "key": "SP803280",
        "variants": ["X"],
        "samples": 2,
        "assemblies": 2,
        "runs": 8,
        "genotype": True,
        "expression": True,
        "literature": 0,
        "observations": 0,
        "brazil_program": "SP",
    }
    assert DEFAULT_LIMIT == 50


def test_cultivar_pages_follow_cursor_and_filter() -> None:
    first = body(call("/v1/cultivars?limit=2&genotype=true"))
    assert first["total"] == 3
    assert [i["key"] for i in first["items"]] == ["R570", "RB867515"]
    assert first["next_cursor"] == encode_cursor("RB867515")
    second = body(call(f"/v1/cultivars?limit=2&genotype=true&cursor={first['next_cursor']}"))
    assert [i["key"] for i in second["items"]] == ["SP803280"]
    assert second["next_cursor"] is None
    no_geno = body(call("/v1/cultivars?genotype=false"))
    assert [i["key"] for i in no_geno["items"]] == ["Q240"]


@pytest.mark.parametrize(
    ("query", "detail"),
    [
        ("limit=0", "limit deve ser inteiro entre 1 e 100"),
        ("limit=101", "limit deve ser inteiro entre 1 e 100"),
        ("limit=-1", "limit deve ser inteiro entre 1 e 100"),
        ("limit=%EF%BC%91", "limit deve ser inteiro entre 1 e 100"),  # dígito de largura total
        ("genotype=yes", "genotype deve ser true ou false"),
        ("cursor=!!", "cursor inválido"),
        ("cursor=cmI", "cursor inválido"),  # "rb": fora de [A-Z0-9]
        ("cursor=UkI=", "cursor inválido"),  # com preenchimento: não canônico
        ("x=1", "parâmetro desconhecido: x"),
        ("limit=1&limit=2", "parâmetro repetido: limit"),
        ("limit", "consulta malformada"),
    ],
)
def test_bad_cultivar_queries(query: str, detail: str) -> None:
    r = call(f"/v1/cultivars?{query}")
    assert r.status == 400
    assert body(r)["detail"] == detail


def test_limits_are_inclusive() -> None:
    assert len(body(call("/v1/cultivars?limit=1"))["items"]) == 1
    assert len(body(call("/v1/cultivars?limit=100"))["items"]) == 4


def test_cursor_roundtrip() -> None:
    assert encode_cursor("RB867515") == "UkI4Njc1MTU"
    assert decode_cursor("UkI4Njc1MTU") == "RB867515"


def test_cultivar_detail_and_not_found() -> None:
    d = body(call("/v1/cultivars/R570"))["data"]
    assert d["key"] == "R570"
    assert d["detail"]["assemblies"] == ["GCA_000000000"]
    r = call("/v1/cultivars/NAOEXISTE")
    assert (r.status, body(r)["detail"]) == (404, "cultivar não encontrada")
    assert call("/v1/cultivars/R570?x=1").status == 400


def test_evidence_decodes_slashes_and_lists_citing_hypotheses() -> None:
    d = body(call("/v1/evidence/pub:doi:10.1%2Fa"))["data"]
    assert d["id"] == "pub:doi:10.1/a"
    assert d["title"] == "Energy cane biomass yield in Brazil"
    assert d["cited_by_hypotheses"] == ["H-001"]
    assert d["pmid"] is None
    assert body(call("/v1/evidence/pub:pmid:123"))["data"]["cited_by_hypotheses"] == []
    assert call("/v1/evidence/pub:doi:10.1/a").status == 404  # barra crua = outra rota
    assert call("/v1/evidence/pub:doi:10.1%2Fb").status == 404


def test_graph_requires_one_to_five_entities() -> None:
    d = body(call("/v1/graph?entity_id=trait:biomass"))["data"]
    assert d["status"] == "answered"
    assert [x["publication"] for x in d["results"]] == ["pub:doi:10.1/a"]
    for q in ("", "entity_id=", "&".join(["entity_id=a"] * 6), "entity_id=" + "a" * 201):
        r = call(f"/v1/graph?{q}")
        assert r.status == 400
        assert body(r)["detail"] == "entity_id: de 1 a 5 valores com 1 a 200 caracteres"
    assert call("/v1/graph?" + "&".join(["entity_id=a"] * 5)).status == 200
    assert call("/v1/graph?entity_id=" + "a" * 200).status == 200


def test_graph_unavailable_without_built_graph() -> None:
    r = call("/v1/graph?entity_id=trait:biomass", snap=snapshot(graph=False))
    assert r.status == 503
    assert body(r)["detail"] == "grafo não construído (biogen kg build)"


def test_search_modes_and_validation() -> None:
    d = body(call("/v1/search?q=lignin&k=1&mode=lexical"))
    assert d["mode"] == "lexical"
    assert [x["publication"] for x in d["results"]] == ["pub:pmid:123"]
    assert d["results"][0]["rank"] == 1
    assert d["results"][0]["title"] == "Sugarcane fiber and lignin content"
    assert body(call("/v1/search?q=sucrose"))["mode"] == "hybrid"
    for q, detail in [
        ("k=1", "parâmetro obrigatório: q"),
        ("q=a&mode=x", "mode deve ser um de: hybrid, lexical, vector"),
        ("q=a&k=0", "k deve ser inteiro entre 1 e 50"),
        ("q=a&k=51", "k deve ser inteiro entre 1 e 50"),
        ("q=+", "consulta vazia"),
    ]:
        r = call(f"/v1/search?{q}")
        assert (r.status, body(r)["detail"]) == (400, detail)


def test_collection_payloads() -> None:
    hy = body(call("/v1/hypotheses"))["data"]
    assert hy == {"status": "válido", "items": [dict(SNAP.hypotheses[0])]}
    assert body(call("/v1/priorities"))["data"] == SNAP.priorities
    assert body(call("/v1/baseline"))["data"] == SNAP.baseline
    gaps = body(call("/v1/gaps"))["data"]
    assert set(gaps) == {"summary", "gaps", "caveats"}
    m = body(call("/v1/metrics"))["data"]
    assert m["snapshot_built_at"] == "2026-12-16T00:00:00Z"
    assert m["paid_llm_events"] == 0
    assert body(call("/v1/openapi.json"))["openapi"] == "3.1.0"
    assert call("/v1/priorities?x=1").status == 400


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE"])
def test_only_get_and_head(method: str) -> None:
    r = call("/v1/cultivars", method=method)
    assert r.status == 405
    assert header(r, "Allow") == "GET, HEAD"
    assert body(r)["detail"] == "API somente leitura"


def test_head_has_get_headers_and_no_body() -> None:
    get, head = call("/v1/cultivars"), call("/v1/cultivars", method="HEAD")
    assert head.status == 200
    assert head.body == b""
    assert head.headers == get.headers
    bad = call("/v1/nada", method="HEAD")
    assert (bad.status, bad.body) == (404, b"")


def test_body_and_target_limits() -> None:
    assert call("/v1/cultivars", body=1).status == 400
    assert call("/v1/cultivars", headers={"transfer-encoding": "chunked"}).status == 400
    long = "/v1/search?q=" + "a" * (MAX_TARGET - len("/v1/search?q="))
    assert call(long).status != 414
    r = call(long + "a")
    assert (r.status, body(r)["detail"]) == (414, "alvo acima de 2048 bytes")


@pytest.mark.parametrize(
    "target",
    ["/v1", "/v1/", "/v1/cultivars/", "/v1//cultivars", "/v1/cultivars/R570/x", "/v2/cultivars"],
)
def test_unknown_routes_are_404(target: str) -> None:
    assert call(target).status == 404


def test_invalid_percent_encoding_is_400() -> None:
    r = call("/v1/cultivars/%FF")
    assert (r.status, body(r)["detail"]) == (400, "codificação inválida no caminho")


def test_internal_error_is_generic(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object) -> None:
        raise RuntimeError("segredo interno /caminho")

    monkeypatch.setitem(api._COLLECTIONS, "gaps", ({}, boom))
    r = call("/v1/gaps")
    assert r.status == 500
    assert body(r) == {
        "type": "about:blank",
        "title": "Internal Server Error",
        "status": 500,
        "detail": "erro interno",
    }


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "127.0.0.2"])
def test_loopback_hosts_allowed(host: str) -> None:
    assert check_host(host) == host


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.0.1", "localhost", "::", "", "10.0.0.1"])  # noqa: S104
def test_other_hosts_refused(host: str) -> None:
    with pytest.raises(ValueError, match="endereço não permitido"):
        check_host(host)


def test_token_rules() -> None:
    assert check_token("a" * 32) == "a" * 32
    for bad in (None, "a" * 31, "a" * 31 + " ", "á" * 32, "a" * 16 + "\n" + "a" * 16):
        with pytest.raises(ValueError, match=r"^BIOGEN_API_TOKEN ausente ou fraco: mínimo 32 "):
            check_token(bad)
