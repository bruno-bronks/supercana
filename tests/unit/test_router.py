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


# --- Testes derivados de mutantes sobreviventes (mutmut, 2026-12-10) ---
def test_exact_reasons_and_effort_for_single_bumps() -> None:
    r = router()
    d = r.route(TaskProfile(TaskKind.CLASSIFY, risk=Risk.HIGH))
    assert (d.tier, d.effort) == (Tier.STANDARD, "high")
    assert d.reasons == ("tipo classify → light", "risco high (+1)")
    d = r.route(TaskProfile(TaskKind.CLASSIFY, ambiguity=Ambiguity.HIGH))
    assert (d.tier, d.effort) == (Tier.STANDARD, "high")
    assert d.reasons == ("tipo classify → light", "ambiguidade alta (+1)")
    d = r.route(TaskProfile(TaskKind.CLASSIFY, ambiguity=Ambiguity.HIGH, risk=Risk.HIGH))
    assert d.tier == Tier.ADVANCED  # bumps somam


def test_critical_reason_only_when_raised() -> None:
    r = router()
    d = r.route(TaskProfile(TaskKind.CLASSIFY, risk=Risk.CRITICAL))
    assert d.reasons == (
        "tipo classify → light",
        "risco critical (+1)",
        "risco crítico exige ≥ advanced",
    )
    d = r.route(TaskProfile(TaskKind.CODE_CHANGE, risk=Risk.CRITICAL))
    assert d.tier == Tier.ADVANCED
    assert d.reasons == ("tipo code_change → standard", "risco critical (+1)")


def test_large_context_boundaries() -> None:
    r = router()
    at = r.route(TaskProfile(TaskKind.CLASSIFY, input_tokens=100_000))
    assert at.tier == Tier.LIGHT
    above = r.route(TaskProfile(TaskKind.CLASSIFY, input_tokens=100_001))
    assert above.tier == Tier.STANDARD
    assert above.reasons[-1] == "contexto > 100000 tokens exige ≥ standard"
    std = r.route(TaskProfile(TaskKind.CODE_CHANGE, input_tokens=200_000))
    assert std.reasons == ("tipo code_change → standard",)


def test_effort_high_for_advanced_and_frontier_exact() -> None:
    r = router()
    assert r.route(TaskProfile(TaskKind.ARCHITECTURE)).effort == "high"
    assert r.route(TaskProfile(TaskKind.HYPOTHESIS_REVIEW)).effort == "high"
    assert r.route(TaskProfile(TaskKind.CODE_CHANGE)).effort == "medium"


def test_long_input_price_boundary_exact() -> None:
    haiku = MODELS[Tier.LIGHT]
    assert haiku.cost_micro_usd(100_000, 1000) == 10_000 + 500  # no limiar: preço base
    assert haiku.cost_micro_usd(200_000, 1000) == 100_000 + 2_500  # acima: preço longo


def test_profile_with_and_decision_dict() -> None:
    p = TaskProfile(TaskKind.CLASSIFY).with_(risk=Risk.HIGH, input_tokens=5)
    assert (p.risk, p.input_tokens) == (Risk.HIGH, 5)
    assert router().route(TaskProfile(TaskKind.CLASSIFY)).as_dict()["tier"] == "light"


def test_messages_are_exact() -> None:
    with pytest.raises(RoutingDenied) as info:
        router(Tier.STANDARD).route(TaskProfile(TaskKind.THREAT_MODEL, risk=Risk.CRITICAL))
    assert str(info.value) == (
        "tarefa crítica exige frontier, acima do teto standard; sem rebaixamento silencioso"
    )
    d = router(Tier.STANDARD).route(TaskProfile(TaskKind.ARCHITECTURE))
    assert d.reasons[-1] == "limitado ao teto standard"
    with pytest.raises(RoutingDenied) as info:
        router(Tier.STANDARD).escalate(d, "x")
    assert str(info.value) == "já no teto standard"
    up = router().escalate(router().route(TaskProfile(TaskKind.CLASSIFY)), "falhou")
    assert up.reasons[-1] == "escalonado para standard: falhou"


def test_default_escalation_limit_is_two() -> None:
    r = ModelRouter()
    d = r.route(TaskProfile(TaskKind.CLASSIFY))
    d = r.escalate(r.escalate(d, "a"), "b")
    with pytest.raises(RoutingDenied, match=r"limite de escalonamento \(2\)"):
        r.escalate(d, "c")


def test_authorize_call_reserves_estimated_usage() -> None:
    led = Ledger(
        Limits(
            steps=0,
            llm_calls=1,
            input_tokens=1000,
            output_tokens=1000,
            retries=0,
            cost_micro_usd=10**6,
        )
    )
    d = router().route(TaskProfile(TaskKind.CLASSIFY, input_tokens=300, max_output_tokens=200))
    assert ModelRouter.authorize_call(d, led, external_enabled=True)
    assert (led.spent.input_tokens, led.spent.output_tokens, led.spent.llm_calls) == (300, 200, 1)
    assert (led.estimated_charges, led.measured_charges) == (1, 0)
