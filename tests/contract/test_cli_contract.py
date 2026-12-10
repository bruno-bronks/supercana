"""Contrato JSON da CLI (REQ: RNF04)."""

import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

import biogen.cli as cli_mod
from biogen import __version__
from biogen.cli import main
from biogen.ingest.http import HttpLimits, HttpResponse, PreparedRequest, SafeHttpClient, Timing
from biogen.ingest.raw_store import RawStore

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


def test_cli_output_survives_legacy_console_encoding() -> None:
    """Regressão: no Windows, stdout em pipe usa cp1252 e quebrava com '→' (2026-12-10)."""
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    env.pop("BIOGEN_MODEL_MAX_TIER", None)
    proc = subprocess.run(  # nosec B603 - interpretador atual, args fixos
        [sys.executable, "-m", "biogen.cli", "route", "--kind", "code_review", "--risk", "high"],
        capture_output=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    out = json.loads(proc.stdout.decode("ascii"))
    assert "→" in " ".join(out["reasons"])


def test_ingest_denied_when_network_disabled(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("BIOGEN_INGEST_NETWORK_ENABLED", raising=False)
    code, out = run(capsys, "ingest", "openalex", "--query", "cana")
    assert code == 4
    assert out["status"] == "denied"
    assert "BIOGEN_INGEST_NETWORK_ENABLED" in str(out["error"])


def test_ingest_per_page_capped(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["ingest", "openalex", "--query", "cana", "--per-page", "26"])


def test_replay_and_stats_contract(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"
    sha = RawStore(tmp_path / "raw").put(
        fixture.read_bytes(), source="openalex", url="https://api.openalex.org/works?search=x"
    )
    monkeypatch.setenv("BIOGEN_RAW_DIR", str(tmp_path / "raw"))
    monkeypatch.setenv("BIOGEN_CATALOG_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("BIOGEN_AUDIT_PATH", str(tmp_path / "a.jsonl"))
    code, out = run(capsys, "ingest", "replay", "--raw", sha)
    assert code == 0
    assert set(out) >= {
        "status",
        "run_id",
        "inserted",
        "duplicates",
        "quarantined",
        "conflicts",
        "raw_sha256",
    }
    code, out = run(capsys, "catalog", "stats")
    assert code == 0
    assert out == {"publications": 3, "quarantined": 2, "runs": 1}


def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BIOGEN_RAW_DIR", str(tmp_path / "raw"))
    monkeypatch.setenv("BIOGEN_CATALOG_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("BIOGEN_AUDIT_PATH", str(tmp_path / "a.jsonl"))


def test_ingest_openalex_path_offline_with_fake_transport(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Exercita o caminho de rede da CLI sem rede: transporte e DNS falsos."""
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"

    class Fake:
        def request(self, req: PreparedRequest) -> HttpResponse:
            assert req.target == "/works?search=cana&per_page=5"
            return HttpResponse(200, {}, fixture.read_bytes())

    real = SafeHttpClient

    def factory(hosts: frozenset[str], *, limits: HttpLimits | None = None) -> SafeHttpClient:
        return real(
            hosts,
            transport=Fake(),
            resolver=lambda _h: ["104.20.0.10"],
            timing=Timing(sleep=lambda _s: None),
            limits=limits,
        )

    monkeypatch.setattr(cli_mod, "SafeHttpClient", factory)
    monkeypatch.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "true")
    _env(monkeypatch, tmp_path)
    code, out = run(capsys, "ingest", "openalex", "--query", "cana", "--per-page", "5")
    assert code == 0
    assert out["inserted"] == 3


def test_replay_unknown_raw_fails_cleanly(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _env(monkeypatch, tmp_path)
    code, out = run(capsys, "ingest", "replay", "--raw", "b" * 64)
    assert code == 5
    assert out["status"] == "error"
    assert "RawStoreError" in str(out["error"])
