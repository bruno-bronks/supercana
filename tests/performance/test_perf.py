"""Orçamentos de tempo locais, generosos (SLO real a validar no hardware — docs/operations.md)."""

import time
from pathlib import Path

import pytest

from biogen import dashboard
from biogen.audit import AuditLog
from biogen.router import Ambiguity, ModelRouter, Risk, TaskKind, TaskProfile
from biogen.snapshot import Snapshot
from tests.snapshot_fixture import call, cultivar, report, row, snapshot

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


def _big_snapshot() -> Snapshot:
    extra = {f"C{i:05d}": cultivar(assemblies=i % 3, runs={"WGS (GENOMIC)": i % 7})
             for i in range(3000)}  # fmt: skip
    rows = [row(f"W{i}", f"Energy cane biomass study {i} sugarcane fiber") for i in range(500)]
    return snapshot(rep=report(extra), rows=rows)


def test_api_p95_under_50ms_on_3000_cultivars() -> None:
    snap = _big_snapshot()
    targets = ["/v1/cultivars?limit=100", "/v1/cultivars/C01500", "/v1/evidence/pub:openalex:W7",
               "/v1/graph?entity_id=trait:biomass", "/v1/search?q=cane+fiber", "/v1/metrics",
               "/v1/gaps", "/v1/priorities"]  # fmt: skip
    for target in targets:
        times = []
        for _ in range(40):
            start = time.perf_counter()
            assert call(target, snap=snap).status == 200
            times.append(time.perf_counter() - start)
        times.sort()
        assert times[int(0.95 * (len(times) - 1))] < 0.05, (target, times[-1])


def test_dashboard_render_under_2s_on_3000_cultivars() -> None:
    snap = _big_snapshot()
    start = time.perf_counter()
    html = dashboard.render(snap)
    assert time.perf_counter() - start < 2.0
    assert "C00000" in html
