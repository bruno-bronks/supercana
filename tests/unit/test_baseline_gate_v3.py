"""Gate v3: grupos por tecido e classe de método, fontes independentes por ensaio (INV-70).

Sprint 12, etapa 2; spec docs/specs/observation-schema-v2.md; ADR-0024. Dados sintéticos.
"""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen.baseline_gate import (
    MEASURED_CLASSES,
    NEVER_PASS,
    PRIMARY_GROUPS,
    PROTOCOL_VERSION,
    protocol,
    trial_key,
)
from tests.gate_marking import gate as assess

BIO = ("trait:biomass", "t/ha/yr", "dry", "aboveground", "plot-harvest")
CEL = ("trait:cellulose", "%", "dry", "stalk", "two-stage-acid")


def report(n: int) -> dict[str, Any]:
    return {
        "cultivars": {
            f"C{i:03d}": {"genotype": True, "assemblies": [], "runs": {}, "literature": []}
            for i in range(n)
        }
    }


def ob(key: str, pub: str, group: tuple[str, ...] = BIO, **kw: Any) -> dict[str, Any]:
    trait, unit, basis, tissue, cls = group
    base = {
        "cultivar_key": key, "trait": trait, "unit": unit, "basis": basis, "tissue": tissue,
        "method_class": cls, "publication": pub, "value": 1.0, "verified": True,
        "cycle": 1, "age_months": 12, "irrigation": "no", "site": f"site {pub}",
        "year": 2020, "replicates": 4, "trial": f"E-{pub}",
    }  # fmt: skip
    return {**base, **kw}


def spread(n: int, pubs: int, group: tuple[str, ...] = BIO, **kw: Any) -> list[dict[str, Any]]:
    return [ob(f"C{i:03d}", f"pub{i % pubs}", group, **kw) for i in range(n)]


def keys(n: int) -> set[str]:
    return {f"C{i:03d}" for i in range(n)}


def group_of(rec: dict[str, Any], g: tuple[str, ...]) -> dict[str, Any]:
    return next(
        x
        for x in rec["groups"]
        if (x["trait"], x["unit"], x["basis"], x["tissue"], x["method_class"]) == g
    )


def test_v3_primary_groups_and_never_pass_hold_in_v4() -> None:
    assert PROTOCOL_VERSION == "5"  # v4 e v5 mantêm as regras da v3 (ADR-0025, ADR-0030)
    assert PRIMARY_GROUPS == (
        BIO,
        ("trait:biomass", "t/ha/yr", "dry", "aboveground", "component-sum"),
        CEL,
        ("trait:cellulose", "%", "dry", "stalk", "detergent"),
        ("trait:cellulose", "%", "dry", "stalk", "nir-prediction"),
    )
    assert frozenset({"model-estimate", "other", "unclassified"}) == NEVER_PASS
    assert MEASURED_CLASSES.isdisjoint(NEVER_PASS)
    p = protocol()
    assert (p["version"], p["min_sources"]) == ("5", 3)
    assert p["group"] == ["trait", "unit", "basis", "tissue", "method_class"]
    assert p["never_pass"] == ["model-estimate", "other", "unclassified"]


def test_measured_class_opens_the_gate() -> None:
    rec = assess(report(30), spread(30, 3), keys(30))
    g = group_of(rec, BIO)
    assert (g["primary"], g["sources"], g["publications"], g["passes"]) == (True, 3, 3, True)
    assert rec["decision"]["train"] is True


@pytest.mark.parametrize("cls", ["model-estimate", "other", None])
def test_never_pass_classes_stay_closed_with_full_data(cls: str | None) -> None:
    """INV-70: estimativa por modelo, `other` e sem classe aparecem e nunca passam."""
    obs = spread(30, 3, BIO, method_class=cls)
    rec = assess(report(30), obs, keys(30))
    shown = cls or "unclassified"
    g = group_of(rec, ("trait:biomass", "t/ha/yr", "dry", "aboveground", shown))
    assert (g["primary"], g["eligible_cultivars"], g["sources"]) == (False, 30, 3)
    assert g["checks"]["method"] is False
    assert g["passes"] is False
    assert rec["decision"]["train"] is False


def test_missing_tissue_never_passes_nor_fills_the_target() -> None:
    rec = assess(report(30), spread(30, 3, BIO, tissue=None), keys(30))
    g = group_of(rec, ("trait:biomass", "t/ha/yr", "dry", "unclassified", "plot-harvest"))
    assert (g["primary"], g["eligible_cultivars"], g["checks"]["method"]) == (False, 30, False)
    assert group_of(rec, BIO)["eligible_cultivars"] == 0
    assert rec["decision"]["train"] is False


def test_methods_and_tissues_never_pool() -> None:
    """INV-70: 15 cultivares por classe nunca somam 30."""
    half = [ob(f"C{i:03d}", f"pub{i % 3}", CEL) for i in range(15)]
    half += [
        ob(f"C{i:03d}", f"pub{i % 3}", ("trait:cellulose", "%", "dry", "stalk", "detergent"))
        for i in range(15, 30)
    ]
    rec = assess(report(30), half, keys(30))
    assert group_of(rec, CEL)["eligible_cultivars"] == 15
    assert rec["decision"]["train"] is False
    leaf = spread(30, 3, ("trait:cellulose", "%", "dry", "leaf", "two-stage-acid"))
    rec = assess(report(30), leaf, keys(30))
    g = group_of(rec, ("trait:cellulose", "%", "dry", "leaf", "two-stage-acid"))
    assert (g["primary"], g["eligible_cultivars"]) == (False, 30)
    assert group_of(rec, CEL)["eligible_cultivars"] == 0


def test_same_trial_in_two_publications_is_one_source() -> None:
    """INV-70 (R-18): local, ano e ensaio iguais ligam publicações numa fonte só."""
    obs = spread(30, 3)
    for o in obs:
        if o["publication"] == "pub1":
            o.update(site=" Site   PUB0 ", trial="e-pub0")  # normalizado = ensaio da pub0
    g = group_of(assess(report(30), obs, keys(30)), BIO)
    assert (g["publications"], g["sources"], g["folds"]) == (3, 2, 2)
    assert g["checks"]["sources"] is False


def test_trial_link_is_transitive_and_cross_group() -> None:
    obs = spread(30, 4)
    # pub1 compartilha ensaio com pub0 numa observação de celulose; pub2 com pub1 em biomassa
    obs.append(ob("C000", "pub1", CEL, site="site pub0", trial="E-pub0"))
    obs.append(ob("C001", "pub2", site="site pub1", trial="E-pub1"))
    g = group_of(assess(report(30), obs, keys(30)), BIO)
    assert (g["publications"], g["sources"]) == (4, 2)


def test_incomplete_trial_identity_falls_back_to_the_publication() -> None:
    obs = spread(30, 3, site="mesmo", year=2020, trial=None)
    g = group_of(assess(report(30), obs, keys(30)), BIO)
    assert g["sources"] == 3


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ({"site": " Campos  dos Goytacazes ", "year": 2019, "trial": "E1"},
         "campos dos goytacazes|2019|e1"),
        ({"site": "Campos", "year": 2019.0, "trial": " e1 "}, "campos|2019|e1"),
        ({"site": "Campos", "year": "2019", "trial": "E1"}, "campos|2019|e1"),
        ({"site": "Campos", "year": None, "trial": "E1"}, None),
        ({"site": "", "year": 2019, "trial": "E1"}, None),
        ({"site": "Campos", "year": 2019}, None),
        ({"site": "Campos", "year": True, "trial": "E1"}, None),
    ],
)  # fmt: skip
def test_trial_key_normalization(row: dict[str, Any], expected: str | None) -> None:
    assert trial_key(row) == expected


def test_empty_inventory_lists_every_primary_group_with_reasons() -> None:
    rec = assess({"cultivars": {}}, [])
    assert [
        (g["trait"], g["unit"], g["basis"], g["tissue"], g["method_class"]) for g in rec["groups"]
    ][:5] == list(PRIMARY_GROUPS)  # v4: seguidos dos 7 alvos substitutos
    assert rec["decision"]["reasons"][0] == (
        "trait:biomass (t/ha/yr, dry, aboveground, plot-harvest): 0/30 cultivares com genótipo "
        "e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; "
        "0/30 com contexto de ensaio; painel: nenhum painel ligado"
    )


SITES = st.sampled_from(["a", "b"])
obs_st = st.builds(
    lambda k, p, s, t: ob(k, p, site=s, trial=t),
    st.sampled_from(sorted(keys(30))),
    st.sampled_from([f"pub{i}" for i in range(5)]),
    SITES,
    st.sampled_from(["E1", "E2", None]),
)


@given(st.lists(obs_st, max_size=60), st.randoms(use_true_random=False))
def test_sources_never_exceed_publications_and_ignore_order(
    obs: list[dict[str, Any]], rnd: Any
) -> None:
    rec = assess(report(30), obs, keys(30))
    shuffled = list(obs)
    rnd.shuffle(shuffled)
    assert rec == assess(report(30), shuffled, keys(30))
    for g in rec["groups"]:
        assert g["sources"] <= g["publications"]
        assert g["folds"] <= g["sources"]
