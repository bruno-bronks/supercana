"""INV-44 e INV-47 — contrato OpenAPI 3.1 e esquema de exportação. Dados sintéticos."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from biogen import api, export
from tests.contract.schema_check import errors
from tests.snapshot_fixture import OPENAPI, SNAP, call

pytestmark = pytest.mark.contract

EXPORT_SCHEMA = json.loads(
    (Path(__file__).parents[2] / "docs" / "contracts" / "export-v1.schema.json").read_text(
        encoding="utf-8"
    )
)
GENERIC = {405, 414, 500}  # válidos para qualquer rota; descritos na especificação

# (alvo, status esperado) — ao menos um 2xx por rota e os erros declarados
CASES = [
    ("/v1/health", 200),
    ("/v1/cultivars", 200),
    ("/v1/cultivars?limit=1", 200),
    ("/v1/cultivars?limit=0", 400),
    ("/v1/cultivars/SP803280", 200),
    ("/v1/cultivars/NADA", 404),
    ("/v1/evidence/pub:doi:10.1%2Fa", 200),
    ("/v1/evidence/pub:openalex:W3", 200),
    ("/v1/evidence/pub:x", 404),
    ("/v1/graph?entity_id=trait:biomass", 200),
    ("/v1/graph?entity_id=trait:nada", 200),
    ("/v1/graph", 400),
    ("/v1/search?q=sugarcane", 200),
    ("/v1/search", 400),
    ("/v1/hypotheses", 200),
    ("/v1/priorities", 200),
    ("/v1/baseline", 200),
    ("/v1/gaps", 200),
    ("/v1/metrics", 200),
    ("/v1/openapi.json", 200),
]


def template(target: str) -> str:
    path = target.split("?", maxsplit=1)[0]
    for route in api.ROUTES:
        prefix = route.split("{")[0]
        if route == path or ("{" in route and path.startswith(prefix) and path != prefix[:-1]):
            return route
    raise AssertionError(target)


def test_implemented_routes_match_openapi_paths() -> None:
    assert set(OPENAPI["paths"]) == set(api.ROUTES)
    assert OPENAPI["openapi"] == "3.1.0"
    for item in OPENAPI["paths"].values():
        assert set(item) == {"get"}  # somente leitura no contrato também


def test_cases_cover_every_route() -> None:
    assert {template(t) for t, _ in CASES} == set(api.ROUTES)


@pytest.mark.parametrize(("target", "status"), CASES)
def test_response_conforms_to_declared_schema(target: str, status: int) -> None:
    r = call(target)
    assert r.status == status
    route = OPENAPI["paths"][template(target)]["get"]
    declared = route["responses"]
    assert str(status) in declared
    resp = declared[str(status)]
    if "$ref" in resp:
        resp = OPENAPI["components"]["responses"][resp["$ref"].rsplit("/", 1)[1]]
    media = "application/json" if status < 400 else "application/problem+json"
    assert dict(r.headers)["Content-Type"].startswith(media)
    schema = resp["content"][media]["schema"]
    assert errors(json.loads(r.body), schema, OPENAPI) == []


@pytest.mark.parametrize(
    ("target", "method"),
    [("/v1/cultivars", "POST"), ("/v1/search?q=" + "a" * 2100, "GET"), ("/v1/nada", "GET")],
)
def test_errors_are_problem_json_with_matching_status(target: str, method: str) -> None:
    r = call(target, method=method)
    data = json.loads(r.body)
    assert errors(data, OPENAPI["components"]["schemas"]["Problem"], OPENAPI) == []
    assert data["status"] == r.status
    assert r.status in GENERIC | {404}


def test_unauthorized_is_declared_for_protected_routes() -> None:
    for route, item in OPENAPI["paths"].items():
        responses = item["get"]["responses"]
        if route == "/v1/health":
            assert item["get"]["security"] == []
        else:
            assert "401" in responses


def test_export_envelope_conforms_and_verifies() -> None:
    env = export.envelope(SNAP, occurred_at="2026-12-16T00:00:00Z")
    assert errors(env, EXPORT_SCHEMA, EXPORT_SCHEMA) == []
    assert export.verify(env)


def test_tampered_envelope_fails_verification() -> None:
    env: dict[str, Any] = export.envelope(SNAP, occurred_at="t")
    bad = copy.deepcopy(env)
    bad["payload"]["baseline"]["train"] = True
    assert not export.verify(bad)
    extra = copy.deepcopy(env)
    extra["payload"]["raw"] = "x"
    assert not export.verify(extra)
    assert errors(extra, EXPORT_SCHEMA, EXPORT_SCHEMA) == ["$.payload: campo não declarado raw"]
    ver = copy.deepcopy(env)
    ver["schema_version"] = "2"
    assert not export.verify(ver)


def test_validator_rejects_unsupported_keywords() -> None:
    with pytest.raises(ValueError, match="não suportadas"):
        errors(1, {"oneOf": []}, {})
