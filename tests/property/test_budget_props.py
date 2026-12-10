"""INV-03 spent ≤ budget; INV-04 negação não altera estado; monotonicidade de spent."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen.budget import DIMENSIONS, BudgetExceeded, Ledger, Limits, Usage

pytestmark = pytest.mark.property

nat = st.integers(min_value=0, max_value=10_000)
usages = st.builds(
    Usage,
    steps=nat,
    llm_calls=nat,
    input_tokens=nat,
    output_tokens=nat,
    retries=nat,
    cost_micro_usd=nat,
)
limit_s = st.builds(
    Limits,
    steps=nat,
    llm_calls=nat,
    input_tokens=nat,
    output_tokens=nat,
    retries=nat,
    cost_micro_usd=nat,
)


@given(limit_s, st.lists(usages, max_size=30))
def test_spent_never_exceeds_limits(lim: Limits, seq: list[Usage]) -> None:
    ledger = Ledger(lim)
    for u in seq:
        before = ledger.spent
        try:
            ledger.charge(u)
        except BudgetExceeded:
            assert ledger.spent == before  # INV-04
        for d in DIMENSIONS:
            assert getattr(ledger.spent, d) <= getattr(lim, d)  # INV-03
            assert getattr(ledger.spent, d) >= getattr(before, d)  # monotônico


@given(limit_s, usages)
def test_can_afford_agrees_with_charge(lim: Limits, u: Usage) -> None:
    ledger = Ledger(lim)
    expected = ledger.can_afford(u)
    try:
        ledger.charge(u)
        assert expected
    except BudgetExceeded:
        assert not expected
