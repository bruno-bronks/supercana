"""INV-29 e INV-31 — inventário idempotente e observações só com evidência.

Valores de observação aqui são sintéticos (fixture de teste), não dados científicos.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from biogen.ingest.ena import parse_records
from biogen.ingest.openalex import QuarantinedRecord
from biogen.inventory import (
    Inventory,
    InventoryError,
    Observation,
    parse_observations,
)

PUBS = {"pub:doi:10.1/x"}
TRAITS = {"trait:biomass", "trait:fiber", "trait:lignin"}

SAMPLE = {
    "sample_accession": "SAMN1",
    "tax_id": "193079",
    "scientific_name": "Saccharum hybrid cultivar SP80-3280",
    "cultivar": "SP80-3280",
    "study_accession": "PRJNA1",
}


def recs(*rows: dict[str, str]) -> list:  # type: ignore[type-arg]
    ok, bad = parse_records("sample", json.dumps(list(rows)).encode())
    assert bad == []
    return ok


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


@pytest.fixture
def inv(tmp_path: Path) -> Iterator[Inventory]:
    with Inventory(tmp_path / "sub" / "inv.sqlite") as inv:
        yield inv


def test_upsert_is_idempotent_and_detects_updates(inv: Inventory) -> None:
    h1 = inv.start_harvest("sample", "https://u", "a" * 64)
    assert inv.upsert(recs(SAMPLE), h1) == {"inserted": 1, "updated": 0, "unchanged": 0}
    assert inv.upsert(recs(SAMPLE), h1) == {"inserted": 0, "updated": 0, "unchanged": 1}
    changed = {**SAMPLE, "cultivar": "RB867515"}
    assert inv.upsert(recs(changed), h1) == {"inserted": 0, "updated": 1, "unchanged": 0}
    [row] = inv.records("sample")
    assert (row["accession"], row["cultivar_key"], row["cultivar_class"]) == (
        "SAMN1",
        "RB867515",
        "named",
    )
    assert row["fields"]["cultivar"] == "RB867515"
    assert (row["study"], row["tax_id"], row["cultivar_origin"]) == ("PRJNA1", 193079, "cultivar")


def test_harvests_and_quarantine_are_recorded(inv: Inventory) -> None:
    h = inv.start_harvest("sample", "https://u", "b" * 64)
    inv.quarantine(h, QuarantinedRecord("accession inválida", {"kind": "sample"}))
    inv.finish_harvest(h, "completed", {"inserted": 0, "quarantined": 1})
    [hv] = inv.harvests()
    assert (hv["kind"], hv["raw_sha256"], hv["status"]) == ("sample", "b" * 64, "completed")
    assert hv["counts"] == {"inserted": 0, "quarantined": 1}
    assert inv.stats()["quarantined"] == 1
    assert inv.records() == []


def test_records_filter_by_kind(inv: Inventory) -> None:
    h = inv.start_harvest("sample", "https://u", "c" * 64)
    inv.upsert(recs(SAMPLE, {**SAMPLE, "sample_accession": "SAMN2"}), h)
    assert [r["accession"] for r in inv.records("sample")] == ["SAMN1", "SAMN2"]
    assert inv.records("read_run") == []
    assert inv.stats()["records"] == {"sample": 2}


def test_observation_roundtrip_with_verified_excerpt(inv: Inventory) -> None:
    assert inv.add_observations([obs()], PUBS, TRAITS) == 1
    assert inv.add_observations([obs()], PUBS, TRAITS) == 0  # idêntica: não duplica
    [o] = inv.observations()
    assert (o["cultivar_key"], o["trait"], o["value"], o["unit"], o["basis"]) == (
        "SP803280",
        "trait:fiber",
        12.5,
        "%",
        "dry",
    )
    assert o["verified"] is True


def test_tampered_observation_excerpt_is_flagged(inv: Inventory, tmp_path: Path) -> None:
    inv.add_observations([obs()], PUBS, TRAITS)
    inv.close()
    with closing(sqlite3.connect(tmp_path / "sub" / "inv.sqlite")) as raw, raw:
        raw.execute("UPDATE observation SET excerpt = 'fiber 99%'")
    with Inventory(tmp_path / "sub" / "inv.sqlite") as again:
        [o] = again.observations()
    assert o["verified"] is False


@pytest.mark.parametrize(
    ("patch", "msg"),
    [
        ({"publication": "pub:doi:10.1/nao"}, "publicação inexistente no catálogo"),
        ({"excerpt": "  "}, "trecho vazio"),
        ({"trait": "trait:nada"}, "característica fora do léxico"),
        ({"unit": "kg"}, "unidade não permitida para trait:fiber"),
        ({"trait": "trait:biomass", "unit": "%"}, "unidade não permitida para trait:biomass"),
        ({"basis": "wet"}, "base deve ser dry ou fresh"),
        ({"value": float("nan")}, "valor não finito"),
        ({"value": float("inf")}, "valor não finito"),
        ({"value": True}, "valor não numérico"),
        ({"value": "12"}, "valor não numérico"),
        ({"cultivar": "missing"}, "cultivar não identificada: missing"),
        ({"cultivar": "A x B"}, "cultivar não identificada: composite"),
    ],
)
def test_invalid_observation_rejects_whole_batch(
    inv: Inventory, patch: dict[str, object], msg: str
) -> None:
    with pytest.raises(InventoryError, match=f"^linha 2: {msg}$"):
        inv.add_observations([obs(), obs(**patch)], PUBS, TRAITS)
    assert inv.observations() == []  # lote atômico


def test_parse_observations_jsonl() -> None:
    line = json.dumps(
        {
            "cultivar": "RB867515",
            "trait": "trait:biomass",
            "value": 30,
            "unit": "t/ha",
            "basis": "dry",
            "environment": "e",
            "method": "m",
            "publication": "pub:doi:10.1/x",
            "locator": "Fig. 1",
            "excerpt": "30 t/ha",
        }
    )
    [o] = parse_observations(f"\n{line}\n\n")
    assert (o.cultivar, o.value, o.unit) == ("RB867515", 30, "t/ha")
    with pytest.raises(InventoryError, match=r"^linha 1: JSON inválido$"):
        parse_observations("{x")
    with pytest.raises(InventoryError, match=r"^linha 1: campos ausentes: basis$"):
        parse_observations(json.dumps({k: v for k, v in json.loads(line).items() if k != "basis"}))
    with pytest.raises(InventoryError, match=r"^linha 1: campos desconhecidos: extra$"):
        parse_observations(json.dumps({**json.loads(line), "extra": 1}))
    with pytest.raises(InventoryError, match=r"^linha 1: registro não é objeto$"):
        parse_observations("[1]")
