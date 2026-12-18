"""Orçamentos de tempo locais, generosos (SLO real a validar no hardware — docs/operations.md)."""

import random
import threading
import time
from collections.abc import Callable
from http.client import HTTPConnection
from pathlib import Path

import pytest

from biogen import dashboard
from biogen import prioritize as pz
from biogen.api import make_server
from biogen.audit import AuditLog
from biogen.router import Ambiguity, ModelRouter, Risk, TaskKind, TaskProfile
from biogen.snapshot import Snapshot
from tests.property.test_prioritize_fast import reference_ranks
from tests.snapshot_fixture import OPENAPI, TOKEN, call, cultivar, report, row, snapshot

AUTH = {"Authorization": f"Bearer {TOKEN}"}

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


def test_server_p95_under_100ms_with_8_concurrent_clients() -> None:
    snap = _big_snapshot()
    srv = make_server(snap, TOKEN, "127.0.0.1", 0, OPENAPI)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    targets = ["/v1/cultivars?limit=50", "/v1/cultivars/C01500", "/v1/search?q=cane+fiber",
               "/v1/gaps", "/v1/metrics"]  # fmt: skip
    times: list[float] = []
    errors: list[int] = []
    lock = threading.Lock()

    def client(n: int) -> None:
        for i in range(25):
            conn = HTTPConnection("127.0.0.1", port, timeout=10)
            start = time.perf_counter()
            conn.request("GET", targets[(n + i) % len(targets)], headers=AUTH)
            resp = conn.getresponse()
            resp.read()
            elapsed = time.perf_counter() - start
            conn.close()
            with lock:
                times.append(elapsed)
                if resp.status != 200:
                    errors.append(resp.status)

    workers = [threading.Thread(target=client, args=(n,)) for n in range(8)]
    try:
        for w in workers:
            w.start()
        for w in workers:
            w.join()
    finally:
        srv.shutdown()
        srv.server_close()
    assert errors == []
    times.sort()
    assert len(times) == 200
    assert times[int(0.95 * (len(times) - 1))] < 0.1, times[-5:]


def test_ranker_at_least_1_5x_faster_than_sprint6_with_same_ranks() -> None:
    """Guarda de regressão (medido: cerca de 1,9x só na ordenação; 2,4x na montagem real)."""
    x = {f"C{i:04d}": {c: ((i * 7 + j * 13) % 17) / 16 for j, c in enumerate(pz.CRITERIA)}
         for i in range(400)}  # fmt: skip
    rng = random.Random(1)  # noqa: S311  # nosec B311  # pesos de teste, sem uso criptográfico
    weights = [pz.dirichlet(rng, len(pz.CRITERIA)) for _ in range(300)]

    def best(f: Callable[[], object]) -> float:
        runs = []
        for _ in range(3):
            start = time.perf_counter()
            f()
            runs.append(time.perf_counter() - start)
        return min(runs)

    ranker = pz.Ranker(x)
    assert all(ranker(w) == reference_ranks(x, w) for w in weights[:20])
    fast = best(lambda: [ranker(w) for w in weights])
    slow = best(lambda: [reference_ranks(x, w) for w in weights])
    assert slow / fast >= 1.5, (slow, fast)
