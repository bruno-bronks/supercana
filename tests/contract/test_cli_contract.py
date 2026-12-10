"""Contrato JSON da CLI (REQ: RNF04)."""

import json

import pytest

from biogen import __version__
from biogen.cli import main

pytestmark = pytest.mark.contract


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, object]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(capsys, "version")
    assert code == 0
    assert out == {"name": "biogen", "version": __version__}


def test_check_reports_safe_defaults(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for k in ("BIOGEN_EXTERNAL_API_ENABLED", "BIOGEN_EXTERNAL_BUDGET_MICRO_USD"):
        monkeypatch.delenv(k, raising=False)
    code, out = run(capsys, "check")
    assert code == 0
    assert set(out) == {"status", "external_api_enabled", "limits", "model_max_tier"}
    assert out["external_api_enabled"] is False
    assert out["status"] == "ok"


def test_check_invalid_config_returns_2(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_MAX_LLM_CALLS", "-5")
    code, out = run(capsys, "check")
    assert code == 2
    assert out["status"] == "error"


def test_route_contract(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(
        capsys, "route", "--kind", "architecture", "--ambiguity", "high", "--input-tokens", "2000"
    )
    assert code == 0
    assert set(out) == {
        "tier",
        "model_id",
        "effort",
        "reasons",
        "estimated_cost_micro_usd",
        "escalations",
        "call_permitted",
    }
    assert out["model_id"] == "claude-fable-5-2"  # advanced + ambiguidade alta → frontier
    assert out["call_permitted"] is False  # API externa desligada por padrão


def test_route_denied_exit_code(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_MODEL_MAX_TIER", "light")
    code, out = run(capsys, "route", "--kind", "code_change", "--risk", "critical")
    assert code == 3
    assert out["status"] == "denied"
