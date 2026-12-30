"""Esquema de observação v2: método analítico e tecido (Sprint 12; INV-67, INV-68, INV-69).

Valores sintéticos (fixture de teste), não dados científicos.
"""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen import inventory as inv_mod
from biogen.inventory import (
    METHOD_CLASSES,
    TISSUES,
    Classification,
    Inventory,
    InventoryError,
    curated_sha,
)
from tests.unit.test_inventory_curated import NOW, PUBS, TRAITS, extra, obs

COMPOSITION = {"trait:fiber", "trait:cellulose", "trait:hemicellulose", "trait:lignin"}


def test_vocabulary_is_the_approved_one() -> None:
    """Vocabulário v2 (ADR-0025): v1 intacto mais produção de colmos e fibra industrial."""
    assert set(METHOD_CLASSES) == {
        "plot-harvest",
        "component-sum",
        "model-estimate",
        "plot-weighing",
        "two-stage-acid",
        "detergent",
        "nir-prediction",
        "press-method",
        "direct-wash",
        "other",
    }
    assert frozenset({"aboveground", "stalk", "leaf", "other"}) == TISSUES
    for cls in ("plot-harvest", "component-sum"):
        assert METHOD_CLASSES[cls] == frozenset({"trait:biomass"})
    assert METHOD_CLASSES["model-estimate"] == frozenset({"trait:biomass", "trait:cane-yield"})
    for cls in ("two-stage-acid", "detergent", "nir-prediction"):
        assert METHOD_CLASSES[cls] == frozenset(COMPOSITION)
    assert METHOD_CLASSES["other"] == frozenset({"trait:biomass", "trait:cane-yield", *COMPOSITION})


@given(
    cls=st.sampled_from(sorted(METHOD_CLASSES)),
    tissue=st.sampled_from(sorted(TISSUES)),
)
def test_hash_ignores_classification(cls: str, tissue: str) -> None:
    """INV-69: classificar não muda a identidade da medida."""
    o = obs()
    assert curated_sha(o, extra(method_class=cls, tissue=tissue)) == curated_sha(
        o, extra(method_class=None, tissue=None)
    )


@pytest.mark.parametrize(
    ("kw", "problem"),
    [
        ({"method_class": None}, r"method_class: ausente \(esquema v2\)"),
        ({"tissue": None}, r"tissue: ausente \(esquema v2\)"),
        ({"method_class": "colorimetria"}, "method_class"),
        ({"tissue": "raiz"}, "tissue"),
        ({"method_class": "plot-harvest"}, "não vale para"),  # classe de biomassa em fibra
    ],
)
def test_recording_requires_valid_classification(
    tmp_path: Path, kw: dict[str, object], problem: str
) -> None:
    """INV-68: nada gravado depois da v2 fica sem classe de método e tecido válidos."""
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        with pytest.raises(InventoryError, match=problem):
            inv.add_curated([(obs(), extra(**kw))], PUBS, TRAITS, "BB")
        assert inv.observations() == []


def test_recorded_classification_is_returned(tmp_path: Path) -> None:
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        assert inv.add_curated([(obs(), extra())], PUBS, TRAITS, "BB") == 1
        (row,) = inv.observations()
    assert (row["method_class"], row["tissue"]) == ("nir-prediction", "stalk")


def test_old_database_gains_the_columns(tmp_path: Path) -> None:
    """Migração aditiva: banco da Sprint 10 abre e ganha as colunas, com NULL."""
    path = tmp_path / "old.sqlite"
    with Inventory(path, clock=lambda: NOW) as inv:
        inv.add_curated([(obs(), extra())], PUBS, TRAITS, "BB")
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("UPDATE observation SET method_class = NULL, tissue = NULL")
        con.execute("ALTER TABLE observation DROP COLUMN method_class")
        con.execute("ALTER TABLE observation DROP COLUMN tissue")
    with Inventory(path, clock=lambda: NOW) as inv:
        (row,) = inv.observations()
    assert (row["method_class"], row["tissue"]) == (None, None)


def _legacy(tmp_path: Path) -> Path:
    """Inventário com 2 medidas gravadas antes da v2 (classe e tecido nulos)."""
    path = tmp_path / "i.sqlite"
    with Inventory(path, clock=lambda: NOW) as inv:
        inv.add_curated(
            [(obs(), extra()), (obs(value=13.0, excerpt="fiber 13.0% (sintético)"), extra())],
            PUBS,
            TRAITS,
            "BB",
        )
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("UPDATE observation SET method_class = NULL, tissue = NULL")
    return path


def entry(**kw: object) -> Classification:
    base: dict[str, object] = {
        "publication": "pub:doi:10.1/x",
        "method": "NIR",
        "method_class": "nir-prediction",
        "tissue": "stalk",
        "reviewer": "humano",
    }
    base.update(kw)
    return Classification(**base)  # type: ignore[arg-type]


def test_classify_fills_only_nulls_and_keeps_the_measure(tmp_path: Path) -> None:
    """INV-69: só campos nulos; valor, trecho, hash e revisor intactos; idempotente."""
    path = _legacy(tmp_path)
    with Inventory(path, clock=lambda: NOW) as inv:
        before, hashes = inv.observations(), inv.content_hashes()
        assert inv.classify([entry()]) == 2
        assert inv.classify([entry()]) == 0  # já classificadas
        after = inv.observations()
        assert inv.content_hashes() == hashes
    assert len(after) == len(before) == 2
    for old, row in zip(before, after, strict=True):
        assert (row["method_class"], row["tissue"]) == ("nir-prediction", "stalk")
        for f in ("value", "excerpt", "reviewer", "reviewed_at", "verified"):
            assert row[f] == old[f]


def test_classify_never_overwrites(tmp_path: Path) -> None:
    path = _legacy(tmp_path)
    with Inventory(path, clock=lambda: NOW) as inv:
        inv.classify([entry()])
        assert inv.classify([entry(method_class="detergent")]) == 0
        assert {r["method_class"] for r in inv.observations()} == {"nir-prediction"}


def test_classify_fills_the_missing_field_and_keeps_the_other(tmp_path: Path) -> None:
    path = _legacy(tmp_path)
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("UPDATE observation SET method_class = 'detergent'")
    with Inventory(path, clock=lambda: NOW) as inv:
        assert inv.classify([entry()]) == 2
        rows = {(r["method_class"], r["tissue"]) for r in inv.observations()}
    assert rows == {("detergent", "stalk")}


@pytest.mark.parametrize(
    ("kw", "problem"),
    [
        ({"reviewer": "ia"}, "revisor humano"),
        ({"method_class": "colorimetria"}, "method_class"),
        ({"tissue": "raiz"}, "tissue"),
        ({"method_class": "plot-harvest"}, "não vale para"),
        ({"method": "NIR "}, "nenhum registro"),  # casamento exato do texto
        ({"publication": "pub:doi:10.9/outra"}, "nenhum registro"),
    ],
)
def test_classify_refusals_are_atomic(tmp_path: Path, kw: dict[str, object], problem: str) -> None:
    path = _legacy(tmp_path)
    with Inventory(path, clock=lambda: NOW) as inv:
        with pytest.raises(InventoryError, match=problem):
            inv.classify([entry(), entry(**kw)])  # a primeira casa; a segunda é recusada
        assert {r["method_class"] for r in inv.observations()} == {None}


def test_classification_columns_are_constants() -> None:
    """A migração interpola só nomes e tipos constantes do módulo."""
    assert ("method_class", "TEXT") in inv_mod.CURATION_COLUMNS
    assert ("tissue", "TEXT") in inv_mod.CURATION_COLUMNS
