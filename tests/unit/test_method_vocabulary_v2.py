"""Vocabulário de método v2 e produção de colmos (Sprint 13, etapa 1; INV-72; ADR-0025).

Valores sintéticos (fixture de teste), não dados científicos.
"""

from pathlib import Path
from typing import Any

import pytest

from biogen import curation
from biogen.inventory import (
    METHOD_CLASSES,
    UNITS,
    Inventory,
    InventoryError,
    classification_problems,
)
from biogen.kg import EntityType
from biogen.kg_build import LEXICON, match_terms
from tests.unit import test_curation as tc
from tests.unit.test_inventory_curated import NOW, PUBS, extra, obs

CANE = "trait:cane-yield"
TRAITS = {"trait:biomass", "trait:fiber", CANE}


def cane(**kw: object) -> Any:
    base: dict[str, object] = {
        "trait": CANE,
        "value": 85.0,
        "unit": "t/ha",
        "basis": "fresh",
        "method": "pesagem dos colmos da parcela",
        "excerpt": "TCH 85.0 t/ha (sintético)",
    }
    base.update(kw)
    return obs(**base)


def cane_extra(**kw: object) -> dict[str, object]:
    return extra(**{"method_class": "plot-weighing", "tissue": "stalk", **kw})


def test_cane_yield_is_fresh_stalk_tonnes_per_harvest() -> None:
    assert UNITS[CANE] == frozenset({"t/ha"})


def test_vocabulary_v2_classes() -> None:
    assert METHOD_CLASSES["plot-weighing"] == frozenset({CANE})
    assert METHOD_CLASSES["press-method"] == frozenset({"trait:fiber"})
    assert METHOD_CLASSES["direct-wash"] == frozenset({"trait:fiber"})
    assert CANE in METHOD_CLASSES["model-estimate"]
    assert CANE in METHOD_CLASSES["other"]
    for cls in ("plot-harvest", "component-sum", "two-stage-acid", "detergent", "nir-prediction"):
        assert CANE not in METHOD_CLASSES[cls]  # classes da v1 não mudam
    assert "trait:biomass" not in METHOD_CLASSES["plot-weighing"]  # massa fresca ≠ seca


@pytest.mark.parametrize("tissue", ["aboveground", "leaf", "other"])
def test_cane_yield_only_in_stalk(tissue: str) -> None:
    """INV-72: produção de colmos é medida só no colmo."""
    assert classification_problems(CANE, "plot-weighing", tissue) == [
        ("tissue", f"não vale para {CANE}")
    ]
    assert classification_problems(CANE, "plot-weighing", "stalk") == []


def test_cane_yield_is_recorded(tmp_path: Path) -> None:
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        assert inv.add_curated([(cane(), cane_extra())], PUBS, TRAITS, "BB") == 1
        (row,) = inv.observations()
    assert (row["trait"], row["basis"], row["method_class"], row["tissue"]) == (
        CANE,
        "fresh",
        "plot-weighing",
        "stalk",
    )


@pytest.mark.parametrize(
    ("o_kw", "e_kw", "problem"),
    [
        ({"basis": "dry"}, {}, "produção de colmos só em base fresca"),
        ({"unit": "t/ha/yr"}, {}, "unidade não permitida"),
        ({}, {"tissue": "aboveground"}, "não vale para"),
        ({}, {"method_class": "plot-harvest"}, "não vale para"),
        ({}, {"method_class": "press-method"}, "não vale para"),
    ],
)
def test_cane_yield_refusals(
    tmp_path: Path, o_kw: dict[str, object], e_kw: dict[str, object], problem: str
) -> None:
    """INV-72 na gravação: nada fora da regra entra no inventário."""
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        with pytest.raises(InventoryError, match=problem):
            inv.add_curated([(cane(**o_kw), cane_extra(**e_kw))], PUBS, TRAITS, "BB")
        assert inv.observations() == []


def test_cane_yield_dry_refused_on_the_v1_path(tmp_path: Path) -> None:
    with (
        Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv,
        pytest.raises(InventoryError, match="só em base fresca"),
    ):
        inv.add_observations([cane(basis="dry")], PUBS, TRAITS)


@pytest.mark.parametrize("cls", ["press-method", "direct-wash"])
def test_fresh_fiber_classes_are_recorded(tmp_path: Path, cls: str) -> None:
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        n = inv.add_curated([(obs(basis="fresh"), extra(method_class=cls))], PUBS, TRAITS, "BB")
        assert n == 1


def test_draft_rules_for_cane_yield() -> None:
    """INV-72 no `check`: TCH seco é recusado; TCH fresco no colmo é válido."""
    row = {**tc.ROW, "trait": CANE, "basis": "fresh",
           "method_class": "plot-weighing", "tissue": "stalk"}  # fmt: skip
    traits = {*tc.TRAITS, CANE}

    def found(r: dict[str, Any]) -> list[tuple[int, str, str]]:
        out = curation.check(tc.jsonl(r), publications={tc.PUB}, traits=traits, sources=tc.SOURCES)
        return [(p["line"], p["field"], p["problem"]) for p in out["problems"]]

    assert found(row) == []
    assert found({**row, "basis": "dry"}) == [(1, "basis", "produção de colmos só em base fresca")]
    assert found({**row, "tissue": "leaf"}) == [(1, "tissue", f"não vale para {CANE}")]


def test_lexicon_has_cane_yield() -> None:
    (term,) = [t for t in LEXICON if t.entity_id == CANE]
    assert term.type is EntityType.TRAIT
    for text in ("TCH of 85 t/ha", "cane yield was higher", "tons of cane per hectare",
                 "produtividade de colmos", "produção de colmos"):  # fmt: skip
        assert CANE in {t.entity_id for t in match_terms(text)}, text
    for text in ("fibre content", "tchau", "biomass yield"):
        assert CANE not in {t.entity_id for t in match_terms(text)}, text
