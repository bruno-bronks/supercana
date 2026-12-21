"""INV-42, INV-44 e INV-45 por propriedades. Instantâneo sintético; não é evidência."""

import copy
import json

from hypothesis import given, settings
from hypothesis import strategies as st

from biogen.api import SECURITY_HEADERS
from tests.snapshot_fixture import TOKEN, call, cultivar, report, snapshot

KEYS = st.from_regex(r"[A-Z0-9]{1,8}", fullmatch=True)


@settings(deadline=None)  # verifica paginação, não tempo; falhou com a CPU saturada
@given(keys=st.sets(KEYS, max_size=30), limit=st.integers(1, 100), geno=st.booleans())
def test_cursors_partition_the_collection(keys: set[str], limit: int, geno: bool) -> None:
    extra = {k: cultivar(genotype=geno) for k in keys}
    snap = snapshot(rep=report(extra))
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        q = f"/v1/cultivars?limit={limit}" + (f"&cursor={cursor}" if cursor else "")
        page = json.loads(call(q, snap=snap).body)
        seen += [i["key"] for i in page["items"]]
        assert len(page["items"]) <= limit
        cursor = page["next_cursor"]
        pages += 1
        if cursor is None:
            break
    assert seen == sorted(snap.report["cultivars"])
    assert pages == max(1, -(-len(seen) // limit))


TARGET = st.text(alphabet=st.characters(codec="utf-8", exclude_categories=["Cs"]), max_size=80).map(
    lambda s: "/v1/" + s
)


@given(target=TARGET, method=st.sampled_from(["GET", "HEAD", "POST", "X"]),
       auth=st.booleans())  # fmt: skip
def test_handle_never_raises_and_always_secures(target: str, method: str, auth: bool) -> None:
    r = call(target, method=method, token=TOKEN if auth else None)
    assert r.status in {200, 400, 401, 404, 405, 414, 503}
    headers = dict(r.headers)
    for name, value in SECURITY_HEADERS:
        assert headers[name] == value
    if r.status >= 400 and method != "HEAD":
        assert headers["Content-Type"].startswith("application/problem+json")
        assert json.loads(r.body)["status"] == r.status


@given(target=st.sampled_from(["/v1/cultivars", "/v1/hypotheses", "/v1/priorities",
                               "/v1/metrics", "/v1/search?q=cane", "/v1/gaps"]))  # fmt: skip
def test_requests_do_not_mutate_the_snapshot(target: str) -> None:
    snap = snapshot()
    before = copy.deepcopy((snap.report, snap.priorities, snap.baseline, snap.hypotheses))
    for method in ("GET", "HEAD", "POST"):
        call(target, method=method, snap=snap)
    assert (snap.report, snap.priorities, snap.baseline, snap.hypotheses) == before
