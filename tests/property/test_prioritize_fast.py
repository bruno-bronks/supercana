"""INV-52: a ordenação otimizada da Sprint 8 é idêntica, bit a bit, à da Sprint 6."""

from collections.abc import Mapping, Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen import prioritize as pz
from tests.unit.test_prioritize_exact import report

pytestmark = pytest.mark.property


def reference_ranks(
    x: Mapping[str, Mapping[str, float]], weights: Sequence[float]
) -> dict[str, int]:
    """Cópia literal de `prioritize.ranks` no commit 45a292f (Sprint 6)."""
    scored = sorted(
        x, key=lambda k: (-sum(w * x[k][c] for w, c in zip(weights, pz.CRITERIA, strict=True)), k)
    )
    return {k: i for i, k in enumerate(scored, start=1)}


unit = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)
grid = st.sampled_from([0.0, 0.25, 0.5, 1.0])  # valores repetidos forçam empates
vectors = st.fixed_dictionaries({c: st.one_of(unit, grid) for c in pz.CRITERIA})


@given(
    x=st.dictionaries(st.text(min_size=1, max_size=6), vectors, min_size=1, max_size=40),
    weights=st.lists(unit, min_size=len(pz.CRITERIA), max_size=len(pz.CRITERIA)),
)
def test_fast_ranks_equal_reference(x: dict[str, dict[str, float]], weights: list[float]) -> None:
    assert pz.ranks(x, weights) == reference_ranks(x, weights)
    ranker = pz.Ranker(x)
    assert ranker(weights) == reference_ranks(x, weights)
    assert ranker(weights) == ranker(weights)  # reutilizável entre amostras


def test_prioritize_matches_reference_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    rep = report()  # relatório sintético conferido à mão na Sprint 6
    fast = pz.prioritize(rep, samples=200)
    monkeypatch.setattr(pz, "Ranker", lambda x: lambda w: reference_ranks(x, w))
    assert pz.prioritize(rep, samples=200) == fast
