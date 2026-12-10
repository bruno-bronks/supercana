"""REQ: RF09 — roteamento de modelo por complexidade (INV-R1…R5)."""

import pytest

from biogen.budget import Ledger, Limits
from biogen.router import (
    MODELS,
    Ambiguity,
    ModelRouter,
    Risk,
    RoutingDenied,
    TaskKind,
    TaskProfile,
    Tier,
)


def router(max_tier: Tier = Tier.FRONTIER) -> ModelRouter:
    return ModelRouter(max_tier=max_tier)


def test_model_catalog_ids_and_order() -> None:
    assert MODELS[Tier.LIGHT].model_id == "claude-haiku-5-5"
    assert MODELS[Tier.STANDARD].model_id == "claude-sonnet-5-5"
    assert MODELS[Tier.ADVANCED].model_id == "claude-opus-5-5"
    assert MODELS[Tier.FRONTIER].model_id == "claude-fable-5-2"


@pytest.mark.parametrize(
    ("kind", "tier"),
    [
        (TaskKind.CLASSIFY, Tier.LIGHT),
        (TaskKind.FORMAT_DOC, Tier.LIGHT),
        (TaskKind.SUMMARIZE, Tier.LIGHT),
        (TaskKind.CODE_CHANGE, Tier.STANDARD),
        (TaskKind.TEST_DESIGN, Tier.STANDARD),
        (TaskKind.ARCHITECTURE, Tier.ADVANCED),
        (TaskKind.THREAT_MODEL, Tier.ADVANCED),
        (TaskKind.SCIENTIFIC_SYNTHESIS, Tier.ADVANCED),
        (TaskKind.HYPOTHESIS_REVIEW, Tier.FRONTIER),
    ],
)
def test_base_tier_by_kind(kind: TaskKind, tier: Tier) -> None:
    assert router().route(TaskProfile(kind=kind)).tier == tier


def test_high_ambiguity_and_risk_escalate() -> None:
    d = router().route(
        TaskProfile(kind=TaskKind.CLASSIFY, ambiguity=Ambiguity.HIGH, risk=Risk.HIGH)
    )
    assert d.tier == Tier.ADVANCED
    assert any("ambiguidade" in r for r in d.reasons)
    assert any("risco" in r for r in d.reasons)


def test_critical_risk_requires_at_least_advanced() -> None:
    d = router().route(TaskProfile(kind=TaskKind.SUMMARIZE, risk=Risk.CRITICAL))
    assert d.tier >= Tier.ADVANCED


def test_critical_task_denied_when_ceiling_too_low_no_silent_downgrade() -> None:
    with pytest.raises(RoutingDenied, match="teto"):
        router(Tier.STANDARD).route(TaskProfile(kind=TaskKind.CODE_CHANGE, risk=Risk.CRITICAL))


def test_non_critical_clamped_to_ceiling_with_reason() -> None:
    d = router(Tier.STANDARD).route(TaskProfile(kind=TaskKind.ARCHITECTURE))
    assert d.tier == Tier.STANDARD
    assert any("teto" in r for r in d.reasons)


def test_effort_levels() -> None:
    assert router().route(TaskProfile(kind=TaskKind.CLASSIFY)).effort == "low"
    assert router().route(TaskProfile(kind=TaskKind.CODE_CHANGE)).effort == "medium"
    hard = TaskProfile(kind=TaskKind.ARCHITECTURE, ambiguity=Ambiguity.HIGH)
    assert router().route(hard).effort == "high"
    assert router().route(TaskProfile(kind=TaskKind.HYPOTHESIS_REVIEW)).effort == "high"


def test_cost_estimate_micro_usd() -> None:
    # Sonnet 5.5: US$2/MTok entrada, US$10/MTok saída → tokens × US$/MTok = µUSD
    d = router().route(
        TaskProfile(kind=TaskKind.CODE_CHANGE, input_tokens=1000, max_output_tokens=500)
    )
    assert d.estimated_cost_micro_usd == 1000 * 2 + 500 * 10


def test_haiku_long_prompt_price_tier() -> None:
    d = router().route(
        TaskProfile(kind=TaskKind.CLASSIFY, input_tokens=150_000, max_output_tokens=100)
    )
    # >100K tokens de entrada: US$0.50/US$2.50 por MTok; contexto grande também força ≥ STANDARD
    assert d.tier == Tier.STANDARD
    assert any("contexto" in r for r in d.reasons)


def test_escalate_moves_one_tier_up_until_ceiling() -> None:
    r = router(Tier.ADVANCED)
    d = r.route(TaskProfile(kind=TaskKind.CODE_CHANGE))
    up = r.escalate(d, "teste falhou")
    assert up.tier == Tier.ADVANCED
    assert up.escalations == 1
    with pytest.raises(RoutingDenied):
        r.escalate(up, "falhou de novo")


def test_escalation_limit() -> None:
    r = ModelRouter(max_tier=Tier.FRONTIER, max_escalations=1)
    d = r.escalate(r.route(TaskProfile(kind=TaskKind.CLASSIFY)), "x")
    with pytest.raises(RoutingDenied, match="escalonamento"):
        r.escalate(d, "y")


def test_external_disabled_means_no_call_permitted() -> None:
    lim = Limits(
        steps=10,
        llm_calls=3,
        input_tokens=10_000,
        output_tokens=2000,
        retries=2,
        cost_micro_usd=10**9,
    )
    d = router().route(TaskProfile(kind=TaskKind.CODE_CHANGE, input_tokens=100))
    assert ModelRouter.authorize_call(d, Ledger(lim), external_enabled=False) is False


def test_authorize_call_charges_budget_atomically() -> None:
    lim = Limits(
        steps=10,
        llm_calls=1,
        input_tokens=10_000,
        output_tokens=2000,
        retries=2,
        cost_micro_usd=10**9,
    )
    ledger = Ledger(lim)
    d = router().route(
        TaskProfile(kind=TaskKind.CODE_CHANGE, input_tokens=100, max_output_tokens=100)
    )
    assert ModelRouter.authorize_call(d, ledger, external_enabled=True) is True
    assert ledger.spent.llm_calls == 1
    assert ledger.spent.cost_micro_usd == d.estimated_cost_micro_usd
    assert ModelRouter.authorize_call(d, ledger, external_enabled=True) is False
    assert ledger.spent.llm_calls == 1


def test_zero_money_budget_blocks_call() -> None:
    lim = Limits(
        steps=10, llm_calls=3, input_tokens=10_000, output_tokens=2000, retries=2, cost_micro_usd=0
    )
    d = router().route(TaskProfile(kind=TaskKind.CLASSIFY, input_tokens=10))
    assert ModelRouter.authorize_call(d, Ledger(lim), external_enabled=True) is False
