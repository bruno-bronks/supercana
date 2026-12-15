"""Propriedades da priorização (INV-40, INV-41). Dados gerados; não são evidência."""

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from biogen.prioritize import CRITERIA, normalize, prioritize, ranks

KEYS = [f"C{i:02d}" for i in range(12)]
vec = st.fixed_dictionaries({c: st.floats(0, 10, allow_nan=False) for c in CRITERIA})
raw_st = st.dictionaries(st.sampled_from(KEYS), vec, min_size=1, max_size=12)
EQUAL = [0.25] * 4


@given(raw_st, st.sampled_from(CRITERIA), st.floats(0.01, 5))
def test_raising_a_criterion_never_worsens_own_rank(
    raw: dict[str, dict[str, float]], crit: str, bump: float
) -> None:
    key = sorted(raw)[0]
    before = ranks(normalize(raw), EQUAL)[key]
    raised = {k: dict(v) for k, v in raw.items()}
    raised[key][crit] += bump
    assert ranks(normalize(raised), EQUAL)[key] <= before


@given(raw_st)
def test_ranks_are_a_permutation(raw: dict[str, dict[str, float]]) -> None:
    r = ranks(normalize(raw), EQUAL)
    assert sorted(r.values()) == list(range(1, len(raw) + 1))
    assert all(0.0 <= v <= 1.0 for x in normalize(raw).values() for v in x.values())


def cultivar(n: int, e: int, br: bool) -> dict[str, Any]:
    return {"genotype": True, "assemblies": [], "runs": {"WGS (GENOMIC)": n,
            "RNA-Seq (TRANSCRIPTOMIC)": e}, "literature": [{}] if br else []}  # fmt: skip


reports = st.dictionaries(
    st.sampled_from([*KEYS, "RB1", "SP2"]),
    st.builds(cultivar, st.integers(0, 50), st.integers(0, 50), st.booleans()),
    max_size=14,
).map(lambda d: {"cultivars": d})


@given(reports, st.integers(0, 2**32))
def test_prioritize_bounds_and_determinism(rep: dict[str, Any], seed: int) -> None:
    rec = prioritize(rep, seed=seed, samples=20)
    assert rec == prioritize(rep, seed=seed, samples=20)
    n = rec["candidates"]
    for r in rec["top"]:
        assert 1 <= r["rank_p5"] <= r["rank_p95"] <= n
        assert 1 <= r["mean_rank"] <= n
        assert 0 <= r["p_top10"] <= 1
    assert set(rec["stable_top"]) <= {r["cultivar"] for r in rec["top"]} | set(rep["cultivars"])
