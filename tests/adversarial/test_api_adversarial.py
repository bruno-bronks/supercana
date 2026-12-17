"""T32, T33 e T34 — ataques à API, ao dashboard e à exportação. Dados sintéticos."""

import json
import re

import pytest

from biogen import dashboard, export
from tests.snapshot_fixture import HYPOTHESIS, ROWS, TOKEN, call, row, snapshot

pytestmark = pytest.mark.adversarial


@pytest.mark.parametrize(
    "authorization",
    [
        f"bearer {TOKEN}",
        f"Bearer  {TOKEN}",
        f"Bearer {TOKEN} ",
        f"Basic {TOKEN}",
        TOKEN,
        f"Bearer {TOKEN.upper()}",
        "Bearer ",
        f"Bearer {TOKEN[:-1]}",
        f"Bearer {TOKEN}\x00",
    ],
)
def test_auth_bypass_attempts(authorization: str) -> None:
    assert call("/v1/metrics", token=None, headers={"authorization": authorization}).status == 401


def test_token_in_query_or_other_header_is_not_accepted() -> None:
    assert call(f"/v1/metrics?access_token={TOKEN}", token=None).status == 401
    assert call("/v1/metrics", token=None, headers={"x-api-key": TOKEN}).status == 401
    assert call("/v1/metrics", token=None, headers={"cookie": f"token={TOKEN}"}).status == 401


@pytest.mark.parametrize(
    "target",
    [
        "/v1/../v1/metrics",
        "/v1/cultivars/..%2F..%2Fetc%2Fpasswd",
        "/v1/evidence/..%2F..%2Fvar%2Fcatalog.sqlite",
        "/v1/%2E%2E/metrics",
        "/v1/cultivars/R570%00",
        "/v1/cultivars/r570",
        "//v1/metrics",
        "http://evil.example/v1/metrics",
    ],
)
def test_traversal_and_smuggling_paths_find_nothing(target: str) -> None:
    assert call(target).status in {400, 404}


@pytest.mark.parametrize("target", ["http://evil.example/v1/metrics", "//v1/metrics", "v1/metrics"])
def test_only_origin_form_targets(target: str) -> None:
    r = call(target)
    assert (r.status, json.loads(r.body)["detail"]) == (400, "alvo deve estar na forma de origem")
    assert call(target, token=None).status == 400


def test_method_override_headers_are_ignored() -> None:
    r = call("/v1/cultivars", method="POST", headers={"x-http-method-override": "GET"})
    assert r.status == 405


def test_problem_detail_does_not_reflect_attacker_text_unbounded() -> None:
    r = call("/v1/cultivars?" + "<script>" * 20 + "=1")
    detail = json.loads(r.body)["detail"]
    assert r.status == 400
    assert len(detail) <= len("parâmetro desconhecido: ") + 64
    assert r.headers[0] == ("Content-Type", "application/problem+json; charset=utf-8")


def test_no_internal_paths_or_stack_in_errors() -> None:
    for target in ("/v1/nada", "/v1/cultivars?limit=x", "/v1/graph"):
        text = call(target).body.decode()
        assert "Traceback" not in text
        assert "var/" not in text
        assert ".sqlite" not in text


XSS = "<script>alert(1)</script><img src=x onerror=alert(2)>\"'&"


def test_dashboard_escapes_hostile_titles_and_statements() -> None:
    hostile = {**HYPOTHESIS, "statement": XSS, "evidence": ["pub:openalex:W9"]}
    snap = snapshot(rows=[*ROWS, row("W9", XSS + " sugarcane biomass")], hyps=(hostile,))
    html = dashboard.render(snap)
    assert "<script" not in html.lower()
    assert "<img" not in html.lower()
    assert "&lt;img src=x onerror=alert(2)&gt;&quot;&#x27;&amp;" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert re.search(r"<[a-z]+[^>]*\son\w+=", html) is None  # nenhum atributo de evento


def test_dashboard_has_no_external_resources_or_unsafe_csp() -> None:
    html = dashboard.render(snapshot())
    assert re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", html) is None
    assert "unsafe-" not in html
    assert "<script" not in html.lower()
    assert "<link" not in html.lower()


def test_export_carries_no_raw_text_from_third_parties() -> None:
    snap = snapshot(rows=[*ROWS, row("W9", XSS)])
    text = json.dumps(export.envelope(snap, occurred_at="t"), ensure_ascii=False)
    assert XSS not in text
    assert "source_url" not in text
    assert "raw_sha256" not in text


def test_export_module_has_no_network_code() -> None:
    src = export.__file__
    with open(src, encoding="utf-8") as f:
        code = f.read()
    for forbidden in ("socket", "urllib", "http.client", "requests", "SafeHttpClient"):
        assert forbidden not in code
