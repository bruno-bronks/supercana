"""INV-R1 monotonicidade, INV-R2 teto, INV-R3 crítico ≥ ADVANCED, INV-R4 determinismo."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen.router import Ambiguity, ModelRouter, Risk, RoutingDenied, TaskKind, TaskProfile, Tier

pytestmark = pytest.mark.property

profiles = st.builds(
    TaskProfile,
    kind=st.sampled_from(TaskKind),
    ambiguity=st.sampled_from(Ambiguity),
    risk=st.sampled_from(Risk),
    input_tokens=st.integers(0, 900_000),
    max_output_tokens=st.integers(0, 64_000),
)


def _route(r: ModelRouter, p: TaskProfile) -> Tier | None:
    try:
        return r.route(p).tier
    except RoutingDenied:
        return None


@given(profiles, st.sampled_from(Tier))
def test_ceiling_respected_and_deterministic(p: TaskProfile, ceiling: Tier) -> None:
    r = ModelRouter(max_tier=ceiling)
    t1, t2 = _route(r, p), _route(r, p)
    assert t1 == t2
    if t1 is not None:
        assert t1 <= ceiling
        if p.risk is Risk.CRITICAL:
            assert t1 >= Tier.ADVANCED


@given(profiles)
def test_more_ambiguity_or_risk_never_lowers_tier(p: TaskProfile) -> None:
    r = ModelRouter(max_tier=Tier.FRONTIER)
    base = r.route(p).tier
    for amb in Ambiguity:
        if amb >= p.ambiguity:
            assert r.route(p.with_(ambiguity=amb)).tier >= base
    for risk in Risk:
        if risk >= p.risk:
            assert r.route(p.with_(risk=risk)).tier >= base


@given(profiles, st.integers(0, 900_000))
def test_more_context_never_lowers_tier(p: TaskProfile, extra: int) -> None:
    r = ModelRouter(max_tier=Tier.FRONTIER)
    assert r.route(p.with_(input_tokens=p.input_tokens + extra)).tier >= r.route(p).tier
