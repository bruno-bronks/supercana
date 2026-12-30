"""Propriedades do gate de baseline: determinismo, monotonia e independência (INV-33..36).

Dados gerados pelo Hypothesis; não são evidência científica.
"""

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from tests.gate_marking import gate as assess

GROUPS = [
    ("trait:biomass", "t/ha/yr", "dry"),
    ("trait:biomass", "t/ha/yr", "fresh"),
    ("trait:cellulose", "%", "dry"),
]
KEYS = [f"C{i:02d}" for i in range(40)]
REPORT = {"cultivars": {k: {"genotype": i % 4 != 0, "assemblies": [], "runs": {}, "literature": []}
                        for i, k in enumerate(KEYS)}}  # fmt: skip


CONTEXT = {"cycle": "planta", "age_months": 12, "irrigation": "não", "site": "s",
           "year": 2020, "replicates": 4, "trial": "t"}  # fmt: skip


def _flat(d: dict[str, Any]) -> dict[str, Any]:
    trait, unit, basis = d["group"]
    return {
        "cultivar_key": d["cultivar_key"],
        "trait": trait,
        "unit": unit,
        "basis": basis,
        "publication": d["publication"],
        "value": 1.0,
        "verified": d["verified"],
        "tissue": "aboveground" if trait == "trait:biomass" else "stalk",
        "method_class": "plot-harvest" if trait == "trait:biomass" else "two-stage-acid",
        # ensaio próprio de cada publicação: a ligação entre publicações por ensaio comum
        # (gate v3, R-18) tem propriedades próprias em tests/unit/test_baseline_gate_v3.py
        **({**CONTEXT, "trial": f"t-{d['publication']}"} if d["context"] else {}),
    }


obs_st = st.fixed_dictionaries(
    {
        "cultivar_key": st.sampled_from(KEYS),
        "group": st.sampled_from(GROUPS),
        "publication": st.sampled_from([f"pub{i}" for i in range(6)]),
        "verified": st.booleans(),
        "context": st.booleans(),
    }
).map(_flat)
obs_list = st.lists(obs_st, max_size=120)
markers_st = st.sets(st.sampled_from(KEYS))


def passing(rec: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(g["trait"], g["unit"], g["basis"]) for g in rec["groups"] if g["passes"]}


@given(obs_list, markers_st, st.randoms(use_true_random=False))
def test_assess_is_deterministic_and_order_free(
    obs: list[dict[str, Any]], markers: set[str], rnd: Any
) -> None:
    shuffled = list(obs)
    rnd.shuffle(shuffled)
    assert assess(REPORT, obs, markers) == assess(REPORT, shuffled, sorted(markers))


def _group(o: dict[str, Any]) -> tuple[str, str, str]:
    return (o["trait"], o["unit"], o["basis"])


@given(obs_list, obs_list, markers_st, markers_st)
def test_more_evidence_never_closes_an_open_gate(
    obs: list[dict[str, Any]], extra: list[dict[str, Any]], markers: set[str], more: set[str]
) -> None:
    """INV-35 (v3): marcadores novos e cultivares novas no grupo nunca fecham o gate.

    Nova observação de cultivar já presente pode revelar que ela não é exclusiva de uma
    fonte e fechar uma dobra; nova observação que revele ensaio comum a duas publicações
    junta as duas numa fonte (INV-70). As duas coisas são corretas e ficam fora da monotonia.
    """
    present = {(_group(o), o["cultivar_key"]) for o in obs if o["verified"]}
    new = [o for o in extra if o["verified"] and (_group(o), o["cultivar_key"]) not in present]
    before = assess(REPORT, obs, markers)
    after = assess(REPORT, obs + new, markers | more)
    assert passing(before) <= passing(after)
    assert before["decision"]["train"] <= after["decision"]["train"]
    for b, a in zip(before["groups"], after["groups"], strict=False):
        if (b["trait"], b["unit"], b["basis"]) == (a["trait"], a["unit"], a["basis"]):
            assert b["eligible_cultivars"] <= a["eligible_cultivars"]


@given(obs_list, markers_st, st.integers(1, 5))
def test_repeating_observations_adds_no_independence(
    obs: list[dict[str, Any]], markers: set[str], times: int
) -> None:
    once = assess(REPORT, obs, markers)
    many = assess(REPORT, obs * times, markers)
    assert once["groups"] == many["groups"]
    assert once["decision"] == many["decision"]


@given(obs_list, markers_st)
def test_unverified_observations_never_change_the_groups(
    obs: list[dict[str, Any]], markers: set[str]
) -> None:
    verified = [o for o in obs if o["verified"]]
    assert assess(REPORT, obs, markers)["groups"] == assess(REPORT, verified, markers)["groups"]
    train = assess(REPORT, obs, markers)["decision"]["train"]
    assert not train or any(g["passes"] for g in assess(REPORT, verified, markers)["groups"])


@given(obs_list, markers_st)
def test_dry_and_fresh_are_never_pooled(obs: list[dict[str, Any]], markers: set[str]) -> None:
    rec = assess(REPORT, obs, markers)
    for g in rec["groups"]:
        expected = {
            o["cultivar_key"]
            for o in obs
            if o["verified"]
            and (o["trait"], o["unit"], o["basis"], o["tissue"], o["method_class"])
            == (g["trait"], g["unit"], g["basis"], g["tissue"], g["method_class"])
        }
        assert g["cultivars_with_phenotype"] == len(expected)


def _dense() -> list[dict[str, Any]]:
    genotyped = [k for i, k in enumerate(KEYS) if i % 4 != 0]
    return [
        _flat({"cultivar_key": k, "group": GROUPS[0], "publication": f"pub{i % 3}",
               "verified": True, "context": True})
        for i, k in enumerate(genotyped)
    ]  # fmt: skip


@given(st.lists(obs_st, max_size=30), markers_st)
def test_open_gate_stays_open_with_new_cultivars_and_markers(
    extra: list[dict[str, Any]], more: set[str]
) -> None:
    base = _dense()
    markers = set(KEYS)
    assert assess(REPORT, base, markers)["decision"]["train"] is True
    present = {(_group(o), o["cultivar_key"]) for o in base}
    new = [o for o in extra if o["verified"] and (_group(o), o["cultivar_key"]) not in present]
    assert assess(REPORT, base + new, markers | more)["decision"]["train"] is True
