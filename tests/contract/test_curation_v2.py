"""Esquema de observação v2 na curadoria (Sprint 12; INV-67, INV-68, INV-69; ADR-0024).

Mesmo ambiente dos testes da CLI de curadoria: fonte sintética com transporte falso.
"""

import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from biogen import cli_curation as cc
from biogen.inventory import Inventory
from tests.contract.test_cli_curation import ERR, ROW, Fake, draft, env, fake, run  # noqa: F401
from tests.contract.test_web_review import store_for, write_draft

pytestmark = pytest.mark.contract
ROW_V1 = {k: v for k, v in ROW.items() if k not in ("method_class", "tissue")}
PUB = ROW["publication"]


@pytest.fixture
def fetched(capsys: pytest.CaptureFixture[str], env: Path, fake: Fake) -> Path:  # noqa: F811
    assert run(capsys, "curation", "fetch", "--doi", "10.1000/cana")[0] == 0
    return env


def test_row_fixture_is_v2() -> None:
    assert (ROW["method_class"], ROW["tissue"]) == ("plot-harvest", "aboveground")


def test_check_accepts_v1_and_v2(capsys: pytest.CaptureFixture[str], fetched: Path) -> None:
    for row in (ROW_V1, ROW):
        code, out = run(capsys, "curation", "check", str(draft(fetched, row)))
        assert (code, out["status"]) == (0, "valid"), out


@pytest.mark.parametrize(
    ("kw", "field", "problem"),
    [
        ({"method_class": "colorimetria"}, "method_class", "opção inválida"),
        ({"method_class": "two-stage-acid"}, "method_class", "não vale para trait:biomass"),
        ({"tissue": "raiz"}, "tissue", "opção inválida"),
        ({"method_class": 3}, "method_class", "opção inválida"),
    ],
)
def test_check_refuses_bad_classification(
    capsys: pytest.CaptureFixture[str], fetched: Path, kw: dict[str, Any], field: str, problem: str
) -> None:
    """INV-67."""
    code, out = run(capsys, "curation", "check", str(draft(fetched, {**ROW, **kw})))
    assert (code, out["status"]) == (5, "invalid")
    assert {"line": 1, "field": field, "problem": problem} in out["problems"]


def test_terminal_review_refuses_v1(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, fetched: Path
) -> None:
    """INV-68: o check aceita v1, mas a revisão exige os campos novos."""
    monkeypatch.setattr(cc, "interactive", lambda: True)
    code, out = run(capsys, "curation", "review", str(draft(fetched, ROW_V1)), "--reviewer", "BB")
    assert (code, out["status"]) == (5, "invalid")
    fields = {p["field"] for p in out["problems"]}
    assert fields == {"method_class", "tissue"}
    assert all("esquema v2" in p["problem"] for p in out["problems"])


def test_terminal_review_records_the_classification(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, fetched: Path
) -> None:
    monkeypatch.setattr(cc, "interactive", lambda: True)
    monkeypatch.setattr("sys.stdin", io.StringIO("s\n"))
    code, _ = run(capsys, "curation", "review", str(draft(fetched, ROW)), "--reviewer", "BB")
    assert code == 0
    assert "Classe do método: plot-harvest · tecido: aboveground" in ERR[0]
    with Inventory(fetched / "inv.sqlite") as inv:
        (obs,) = inv.observations()
    assert (obs["method_class"], obs["tissue"]) == ("plot-harvest", "aboveground")


def test_web_lists_v1_as_invalid_and_shows_the_classification(fetched: Path) -> None:
    write_draft(fetched, "v1.jsonl", ROW_V1)
    write_draft(fetched, "v2.jsonl", ROW)
    listed = {d["name"]: d for d in store_for(fetched).drafts()}
    assert listed["v1.jsonl"] == {"name": "v1.jsonl", "status": "invalid", "problems": 2}
    (card,) = listed["v2.jsonl"]["pending"]
    assert (card["method_class"], card["tissue"]) == ("plot-harvest", "aboveground")


def _recorded_v1(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, root: Path
) -> None:
    """Grava uma medida e apaga a classificação, como nos 87 registros anteriores à v2."""
    monkeypatch.setattr(cc, "interactive", lambda: True)
    monkeypatch.setattr("sys.stdin", io.StringIO("s\n"))
    assert run(capsys, "curation", "review", str(draft(root, ROW)), "--reviewer", "BB")[0] == 0
    with closing(sqlite3.connect(root / "inv.sqlite")) as con, con:
        con.execute("UPDATE observation SET method_class = NULL, tissue = NULL")


def decisions(root: Path, *entries: dict[str, Any]) -> Path:
    f = root / "classification.jsonl"
    f.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), "utf-8")
    return f


GOOD = {
    "publication": PUB,
    "method": ROW["method"],
    "method_class": "plot-harvest",
    "tissue": "aboveground",
    "reviewer": "humano",
    "decided": "2026-12-28",
}


def test_classify_command_applies_and_audits(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, fetched: Path
) -> None:
    """INV-69: aplica só a nulos, é idempotente e audita `curation.classified`."""
    _recorded_v1(capsys, monkeypatch, fetched)
    f = decisions(fetched, GOOD)
    code, out = run(capsys, "curation", "classify", "--file", str(f))
    assert (code, out["status"], out["entries"], out["updated"]) == (0, "completed", 1, 1)
    code, out = run(capsys, "curation", "classify", "--file", str(f))
    assert (code, out["updated"]) == (0, 0)
    with Inventory(fetched / "inv.sqlite") as inv:
        (obs,) = inv.observations()
    assert (obs["method_class"], obs["tissue"], obs["reviewer"]) == (
        "plot-harvest",
        "aboveground",
        "BB",
    )
    events = [json.loads(x) for x in (fetched / "a.jsonl").read_text("utf-8").splitlines()]
    classified = [e for e in events if e["event"] == "curation.classified"]
    assert len(classified) == 2
    assert classified[0]["data"]["updated"] == 1
    assert len(classified[0]["data"]["file_sha256"]) == 64


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"reviewer": "ia"}, "revisor humano"),
        ({"decided": "ontem"}, "decided"),
        ({"extra": 1}, "campos"),
        ({"method": "outro"}, "nenhum registro"),
    ],
)
def test_classify_command_refusals(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    fetched: Path,
    change: dict[str, Any],
    problem: str,
) -> None:
    _recorded_v1(capsys, monkeypatch, fetched)
    f = decisions(fetched, {**GOOD, **change})
    code, out = run(capsys, "curation", "classify", "--file", str(f))
    assert (code, out["status"]) == (5, "error")
    assert problem in out["error"]
    with Inventory(fetched / "inv.sqlite") as inv:
        assert {o["method_class"] for o in inv.observations()} == {None}
    assert "curation.classified" not in (fetched / "a.jsonl").read_text("utf-8")
