"""REQ: RF06, RNF07 — orçamento multidimensional (INV-03, INV-04)."""

import pytest

from biogen.budget import BudgetExceeded, Ledger, Limits, Usage
from biogen.tokens import estimate_tokens


def limits(**kw: int) -> Limits:
    base = {
        "steps": 10,
        "llm_calls": 3,
        "input_tokens": 1000,
        "output_tokens": 500,
        "retries": 2,
        "cost_micro_usd": 0,
    }
    base.update(kw)
    return Limits(**base)


def test_charge_within_limits_accumulates() -> None:
    ledger = Ledger(limits())
    ledger.charge(Usage(steps=1, llm_calls=1, input_tokens=100, output_tokens=50))
    ledger.charge(Usage(steps=1, input_tokens=100))
    assert ledger.spent == Usage(steps=2, llm_calls=1, input_tokens=200, output_tokens=50)


def test_exceeding_any_dimension_denies_without_state_change() -> None:
    ledger = Ledger(limits(llm_calls=1))
    ledger.charge(Usage(llm_calls=1))
    before = ledger.spent
    with pytest.raises(BudgetExceeded) as exc:
        ledger.charge(Usage(steps=1, llm_calls=1))
    assert exc.value.dimension == "llm_calls"
    assert ledger.spent == before


def test_zero_money_budget_blocks_any_paid_call() -> None:
    ledger = Ledger(limits(cost_micro_usd=0))
    with pytest.raises(BudgetExceeded):
        ledger.charge(Usage(cost_micro_usd=1))


def test_negative_usage_rejected() -> None:
    with pytest.raises(ValueError, match="negativ"):
        Usage(input_tokens=-1)


def test_remaining_and_can_afford() -> None:
    ledger = Ledger(limits(input_tokens=100))
    ledger.charge(Usage(input_tokens=60))
    assert ledger.remaining().input_tokens == 40
    assert ledger.can_afford(Usage(input_tokens=40))
    assert not ledger.can_afford(Usage(input_tokens=41))


def test_estimated_flag_is_tracked() -> None:
    ledger = Ledger(limits())
    ledger.charge(Usage(input_tokens=10), estimated=True)
    ledger.charge(Usage(input_tokens=10), estimated=False)
    assert ledger.estimated_charges == 1
    assert ledger.measured_charges == 1


def test_token_estimate_is_conservative_and_monotonic() -> None:
    assert estimate_tokens("") == 0
    text = "biomassa seca por hectare " * 40
    # Heurística conservadora: nunca abaixo de bytes/4 (≈ média de tokenizers BPE).
    assert estimate_tokens(text) >= len(text.encode()) // 4
    assert estimate_tokens(text + "x") >= estimate_tokens(text)


# --- Testes derivados de mutantes sobreviventes (mutmut, 2026-12-10) ---
def test_charge_counters_default_to_measured_and_accumulate() -> None:
    led = Ledger(limits())
    led.charge(Usage(steps=1))
    led.charge(Usage(steps=1))
    led.charge(Usage(steps=1), estimated=True)
    led.charge(Usage(steps=1), estimated=True)
    assert (led.measured_charges, led.estimated_charges) == (2, 2)


def test_budget_exceeded_carries_details() -> None:
    led = Ledger(limits())
    led.charge(Usage(steps=7))
    with pytest.raises(BudgetExceeded) as info:
        led.charge(Usage(steps=4))
    exc = info.value
    assert (exc.dimension, exc.requested, exc.limit) == ("steps", 11, 10)
    assert str(exc) == "orçamento excedido em steps: 11 > 10"
