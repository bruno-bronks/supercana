"""Orçamentos de tempo locais, generosos (SLO real a validar no hardware — docs/operations.md)."""

import time
from pathlib import Path

import pytest

from biogen.audit import AuditLog
from biogen.router import Ambiguity, ModelRouter, Risk, TaskKind, TaskProfile

pytestmark = pytest.mark.performance


def test_router_10k_decisions_under_2s() -> None:
    r = ModelRouter()
    profiles = [
        TaskProfile(kind=k, ambiguity=a, risk=x, input_tokens=i * 1000)
        for k in TaskKind
        for a in Ambiguity
        for x in Risk
        for i in range(70)
    ]
    start = time.perf_counter()
    for p in profiles:
        r.route(p)
    elapsed = time.perf_counter() - start
    assert len(profiles) >= 10_000
    assert elapsed < 2.0, elapsed


def test_audit_1000_appends_and_verify_under_5s(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.jsonl")
    start = time.perf_counter()
    for i in range(1000):
        log.append("run", "evt", {"i": i, "msg": "biomassa"})
    log.close()
    assert AuditLog.verify(tmp_path / "a.jsonl") == (True, None)
    assert time.perf_counter() - start < 5.0
