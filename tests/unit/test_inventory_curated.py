"""INV-56 e INV-60 — observações curadas no inventário, sem mudar o hash v1 (Sprint 10).

Valores aqui são sintéticos (fixture de teste), não dados científicos.
"""

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

import pytest

from biogen.inventory import (
    CURATION_FIELDS,
    Inventory,
    InventoryError,
    Observation,
    curated_sha,
)

PUBS = {"pub:doi:10.1/x"}
TRAITS = {"trait:biomass", "trait:fiber"}
SHA = "a" * 64
NOW = "2026-12-21T00:00:00+00:00"


def obs(**kw: object) -> Observation:
    base: dict[str, object] = {
        "cultivar": "SP80-3280",
        "trait": "trait:fiber",
        "value": 12.5,
        "unit": "%",
        "basis": "dry",
        "environment": "Campinas, 2010",
        "method": "NIR",
        "publication": "pub:doi:10.1/x",
        "locator": "Table 2",
        "excerpt": "fiber 12.5% (sintético)",
    }
    base.update(kw)
    return Observation(**base)  # type: ignore[arg-type]


def extra(**kw: object) -> dict[str, object]:
    base: dict[str, object] = dict.fromkeys(CURATION_FIELDS)
    base.update(
        age_months=10.0,
        irrigation="partial",
        site="Campinas",
        replicates=3,
        unit_excerpt="Fibre (%) (sintético)",
        context_excerpt="ten months, three replicates (sintético)",
        source_sha256=SHA,
        drafted_by="assistant",
        method_class="nir-prediction",  # esquema v2 (Sprint 12)
        tissue="stalk",
    )
    base.update(kw)
    return base


@pytest.fixture
def inv(tmp_path: Path) -> Iterator[Inventory]:
    with Inventory(tmp_path / "inv.sqlite", clock=lambda: NOW) as inv:
        yield inv


def v1_hash(o: Observation) -> str:
    """Fórmula do hash v1 (Sprint 4), escrita de novo aqui para não depender do módulo."""
    text = json.dumps(asdict(o), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_v1_hash_is_unchanged_and_v1_rows_have_no_curation(inv: Inventory) -> None:
    inv.add_observations([obs()], PUBS, TRAITS)
    assert inv.content_hashes() == {v1_hash(obs())}
    (row,) = inv.observations()
    assert all(row[f] is None for f in (*CURATION_FIELDS, "reviewer", "reviewed_at"))


def test_curated_row_records_context_reviewer_and_date(inv: Inventory) -> None:
    assert inv.add_curated([(obs(), extra())], PUBS, TRAITS, "rev-1") == 1
    (row,) = inv.observations()
    assert {f: row[f] for f in CURATION_FIELDS} == extra()
    assert (row["reviewer"], row["reviewed_at"], row["verified"]) == ("rev-1", NOW, True)
    assert inv.content_hashes() == {curated_sha(obs(), extra())}


def test_curated_hash_covers_context_but_not_reviewer(inv: Inventory) -> None:
    assert curated_sha(obs(), extra()) != v1_hash(obs())
    assert curated_sha(obs(), extra()) != curated_sha(obs(), extra(replicates=4))
    assert inv.add_curated([(obs(), extra())], PUBS, TRAITS, "rev-1") == 1
    assert inv.add_curated([(obs(), extra())], PUBS, TRAITS, "rev-2") == 0
    assert inv.add_curated([(obs(), extra(replicates=4))], PUBS, TRAITS, "rev-1") == 1


def pre_adr20_hash(o: Observation, e: dict[str, object]) -> str:
    """Fórmula do hash curado antes da ADR-0020 (sem `header_excerpt`), escrita de novo aqui.

    Classe do método e tecido (ADR-0024) não existiam e nunca entram no hash (INV-69).
    """
    old = {k: v for k, v in e.items() if k not in ("header_excerpt", "method_class", "tissue")}
    text = json.dumps({**asdict(o), **old}, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))  # fmt: skip
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_curated_hash_without_header_is_the_pre_adr20_hash() -> None:
    assert "header_excerpt" in CURATION_FIELDS
    assert extra()["header_excerpt"] is None
    assert curated_sha(obs(), extra()) == pre_adr20_hash(obs(), extra())


def test_header_enters_the_hash_and_is_stored_when_present(inv: Inventory) -> None:
    with_header = extra(header_excerpt="Genotype | SP80-3280 | RB867515 (sintético)")
    assert curated_sha(obs(), with_header) != curated_sha(obs(), extra())
    assert inv.add_curated([(obs(), with_header)], PUBS, TRAITS, "rev-1") == 1
    (row,) = inv.observations()
    assert row["header_excerpt"] == with_header["header_excerpt"]
    assert inv.content_hashes() == {curated_sha(obs(), with_header)}


@pytest.mark.parametrize("reviewer", ["", "   ", "x" * 2001])
def test_reviewer_is_required(inv: Inventory, reviewer: str) -> None:
    with pytest.raises(InventoryError, match="revisor ausente"):
        inv.add_curated([(obs(), extra())], PUBS, TRAITS, reviewer)
    assert inv.observations() == []


def test_batch_is_atomic(inv: Inventory) -> None:
    bad = obs(publication="pub:doi:10.1/outra")
    with pytest.raises(InventoryError, match="linha 2: publicação inexistente"):
        inv.add_curated([(obs(), extra()), (bad, extra())], PUBS, TRAITS, "rev-1")
    short = extra()
    del short["trial"]
    with pytest.raises(InventoryError, match="linha 1: campos de curadoria incompletos"):
        inv.add_curated([(obs(), short)], PUBS, TRAITS, "rev-1")
    with pytest.raises(InventoryError, match="campos de curadoria incompletos"):
        inv.add_curated([(obs(), {**extra(), "surplus": 1})], PUBS, TRAITS, "rev-1")
    assert inv.observations() == []


def test_v1_database_is_migrated_without_losing_rows(tmp_path: Path) -> None:
    path = tmp_path / "inv.sqlite"
    with Inventory(path) as inv:
        inv.add_observations([obs()], PUBS, TRAITS)
    with closing(sqlite3.connect(path)) as conn, conn:
        for name in (*CURATION_FIELDS, "reviewer", "reviewed_at"):
            conn.execute(f"ALTER TABLE observation DROP COLUMN {name}")
    with Inventory(path) as inv:
        assert inv.content_hashes() == {v1_hash(obs())}
        assert inv.add_curated([(obs(value=13.0), extra())], PUBS, TRAITS, "rev-1") == 1
        assert len(inv.observations()) == 2
    with Inventory(path) as inv:  # reabrir não repete a migração
        assert len(inv.observations()) == 2


def test_sources_are_recorded_once(inv: Inventory) -> None:
    meta = {"publication": "pub:doi:10.1/x", "doi": "10.1/x", "pmcid": "PMC1", "license": "cc by"}
    assert inv.add_source(SHA, **meta) is True
    assert inv.add_source(SHA, **meta) is False
    assert inv.sources() == {SHA: {"raw_sha256": SHA, **meta, "fetched_at": NOW}}
