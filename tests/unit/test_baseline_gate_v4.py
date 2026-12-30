"""Gate v4: alvos substitutos (fibra e TCH), nível do alvo e elegibilidade por marcadores.

Sprint 13, etapa 2; spec docs/specs/baseline-gate-v4.md; ADR-0025; INV-71. Dados sintéticos.
"""

import pytest

from biogen.baseline_gate import (
    ENERGY,
    PRIMARY_GROUPS,
    PROTOCOL_VERSION,
    PROXY,
    PROXY_GROUPS,
    TARGET_GROUPS,
    TRAIN,
    TRAIN_PROXY,
    protocol,
    render_markdown,
)
from tests.gate_marking import gate as assess
from tests.unit.test_baseline_gate_v3 import BIO, group_of, keys, report, spread

CANE = ("trait:cane-yield", "t/ha", "fresh", "stalk", "plot-weighing")
FIB_FRESH = ("trait:fiber", "%", "fresh", "stalk", "press-method")
FIB_DRY = ("trait:fiber", "%", "dry", "stalk", "two-stage-acid")
LIGNIN = ("trait:lignin", "%", "dry", "stalk", "detergent")


def test_protocol_is_v4_with_seven_proxy_groups() -> None:
    assert PROTOCOL_VERSION == "5"  # v5 mantém os alvos da v4 (ADR-0030)
    assert PROXY_GROUPS == (
        CANE,
        FIB_FRESH,
        ("trait:fiber", "%", "fresh", "stalk", "direct-wash"),
        ("trait:fiber", "%", "fresh", "stalk", "nir-prediction"),
        FIB_DRY,
        ("trait:fiber", "%", "dry", "stalk", "detergent"),
        ("trait:fiber", "%", "dry", "stalk", "nir-prediction"),
    )
    assert TARGET_GROUPS == PRIMARY_GROUPS + PROXY_GROUPS
    assert len(set(TARGET_GROUPS)) == 12
    p = protocol()
    assert p["version"] == "5"
    assert p["proxy_targets"] == [list(g) for g in PROXY_GROUPS]
    assert "painel de marcadores" in p["eligibility"]  # v5: vínculo de identidade
    for key in ("min_cultivars", "min_sources", "min_fold_cultivars", "min_folds"):
        assert p[key] == {"min_cultivars": 30, "min_sources": 3,
                          "min_fold_cultivars": 10, "min_folds": 2}[key]  # fmt: skip


def test_empty_inventory_lists_the_twelve_targets_with_tiers_and_reasons() -> None:
    """INV-71: os 12 grupos aparecem sempre, energia primeiro, cada um com o nível."""
    rec = assess({"cultivars": {}}, [])
    shown = [
        (g["trait"], g["unit"], g["basis"], g["tissue"], g["method_class"]) for g in rec["groups"]
    ]
    assert shown == list(TARGET_GROUPS)
    assert [g["tier"] for g in rec["groups"]] == [ENERGY] * 5 + [PROXY] * 7
    assert [g["primary"] for g in rec["groups"]] == [True] * 5 + [False] * 7
    assert rec["decision"]["target_tier"] is None
    assert len([r for r in rec["decision"]["reasons"] if "cultivares com genótipo" in r]) == 12
    assert rec["decision"]["reasons"][5].startswith(
        "trait:cane-yield (t/ha, fresh, stalk, plot-weighing)"
    )


@pytest.mark.parametrize("group", [CANE, FIB_FRESH, FIB_DRY])
def test_proxy_group_opens_a_proxy_baseline(group: tuple[str, ...]) -> None:
    """INV-71: grupo substituto que passa treina só baseline substituto, com aviso."""
    rec = assess(report(30), spread(30, 3, group), keys(30))
    g = group_of(rec, group)
    assert (g["tier"], g["passes"]) == (PROXY, True)
    assert rec["decision"] == {
        "train": True,
        "outcome": TRAIN_PROXY,
        "target_tier": PROXY,
        "reasons": [],
    }
    assert "não prevê biomassa seca nem celulose" in TRAIN_PROXY


def test_energy_wins_when_both_tiers_pass() -> None:
    obs = spread(30, 3, BIO) + spread(30, 3, CANE)
    dec = assess(report(30), obs, keys(30))["decision"]
    assert (dec["train"], dec["outcome"], dec["target_tier"]) == (True, TRAIN, ENERGY)


def test_non_target_group_never_opens_the_gate() -> None:
    """v4: só grupo-alvo (energia ou substituto) decide; os demais são informativos."""
    rec = assess(report(30), spread(30, 3, LIGNIN), keys(30))
    g = group_of(rec, LIGNIN)
    assert (g["tier"], g["passes"]) == (None, True)
    assert (rec["decision"]["train"], rec["decision"]["target_tier"]) == (False, None)


@pytest.mark.parametrize("cls", ["model-estimate", "other", None])
def test_cane_yield_estimates_never_pass(cls: str | None) -> None:
    rec = assess(report(30), spread(30, 3, CANE, method_class=cls), keys(30))
    g = group_of(rec, (*CANE[:4], cls or "unclassified"))
    assert (g["tier"], g["checks"]["method"], g["passes"]) == (None, False, False)
    assert rec["decision"]["train"] is False


def test_fresh_and_dry_fiber_never_pool() -> None:
    obs = spread(15, 3, FIB_FRESH)
    obs += [{**o, "basis": "dry", "method_class": "two-stage-acid"}
            for o in spread(30, 3, FIB_FRESH)[15:]]  # fmt: skip
    rec = assess(report(30), obs, keys(30))
    assert group_of(rec, FIB_FRESH)["eligible_cultivars"] == 15
    assert group_of(rec, FIB_DRY)["eligible_cultivars"] == 15
    assert rec["decision"]["train"] is False


def test_marker_matrix_makes_a_clone_eligible_without_ena_genotype() -> None:
    """Decisão 4: elegível = genótipo ENA ou vínculo a um painel de marcadores (v5)."""
    no_ena = {
        "cultivars": {k: {**c, "genotype": False} for k, c in report(30)["cultivars"].items()}
    }
    rec = assess(no_ena, spread(30, 3, CANE), keys(30))
    g = group_of(rec, CANE)
    assert (g["eligible_cultivars"], g["cultivars_with_markers"], g["passes"]) == (30, 30, True)
    without_markers = group_of(assess(no_ena, spread(30, 3, CANE)), CANE)
    assert without_markers["eligible_cultivars"] == 0


def test_marker_only_clone_outside_the_report_is_eligible() -> None:
    """Clone de programa de melhoramento: ausente do catálogo ENA, com marcadores próprios."""
    rec = assess({"cultivars": {}}, spread(30, 3, CANE), keys(30))
    assert group_of(rec, CANE)["eligible_cultivars"] == 30
    assert rec["decision"]["target_tier"] == PROXY


def test_markdown_shows_tier_and_proxy_warning() -> None:
    md = render_markdown(assess(report(30), spread(30, 3, CANE), keys(30)))
    assert "# Decisão de baseline preditivo (protocolo v5)" in md
    assert "| Grupo | Nível |" in md
    assert "| trait:cane-yield (t/ha, fresh, stalk, plot-weighing) | substituto |" in md
    assert "| trait:biomass (t/ha/yr, dry, aboveground, plot-harvest) | energia |" in md
    assert "Nível do alvo que passou: substituto." in md
    assert "docs/specs/baseline-gate-v4.md" in md
