"""Valores exatos do inventário e do relatório (lacunas apontadas pela mutação).

Dados sintéticos de teste, não dados científicos.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from biogen.ingest import ena
from biogen.ingest.ena import parse_records
from biogen.inventory import (
    MAX_TEXT,
    Inventory,
    InventoryError,
    Observation,
    _now,
    parse_observations,
)
from biogen.inventory_report import (
    CAN_TRAIN,
    GATE_V2_NOTE,
    _cell,
    brazil_program,
    build_report,
    render_markdown,
)

PUB = "pub:doi:10.1/a"


@pytest.fixture
def inv(tmp_path: Path) -> Iterator[Inventory]:
    with Inventory(tmp_path / "inv.sqlite") as inv:
        yield inv


def obs(value: float = 1.0, method: str = "m", cultivar: str = "SP80-3280") -> Observation:
    return Observation(cultivar, "trait:fiber", value, "%", "dry", "e", method, PUB, "T1", "x")


def load(inv: Inventory, kind: str, rows: list[dict[str, str]]) -> None:
    ok, bad = parse_records(kind, json.dumps(rows).encode())
    assert bad == []
    inv.upsert(ok, inv.start_harvest(kind, "https://x", "a" * 64))


def test_text_limit_is_inclusive_and_named(inv: Inventory) -> None:
    assert inv.add_observations([obs(method="m" * MAX_TEXT)], {PUB}, {"trait:fiber"}) == 1
    msg = re.escape("linha 1: campo excede tamanho: method")
    with pytest.raises(InventoryError, match=f"^{msg}$"):
        inv.add_observations([obs(method="m" * (MAX_TEXT + 1))], {PUB}, {"trait:fiber"})


def test_batch_counts_every_new_observation(inv: Inventory) -> None:
    assert inv.add_observations([obs(1.0), obs(2.0), obs(3.0)], {PUB}, {"trait:fiber"}) == 3


def test_missing_and_unknown_fields_are_listed() -> None:
    full = dict.fromkeys(Observation.__dataclass_fields__, "v")
    partial = {k: v for k, v in full.items() if k not in {"basis", "cultivar"}}
    with pytest.raises(InventoryError, match=r"^linha 1: campos ausentes: basis, cultivar$"):
        parse_observations(json.dumps(partial))
    with pytest.raises(InventoryError, match=r"^linha 1: campos desconhecidos: a, b$"):
        parse_observations(json.dumps({**full, "a": 1, "b": 2}))


def test_report_counts_species_defaults_and_order(inv: Inventory) -> None:
    hyb, sp = "Saccharum hybrid cultivar", "SP80-3280"
    load(
        inv,
        "read_run",
        [
            {"run_accession": "SRR1", "tax_id": "1", "scientific_name": hyb, "cultivar": sp,
             "library_strategy": "RNA-Seq", "library_source": "TRANSCRIPTOMIC"},
            {"run_accession": "SRR2", "tax_id": "1", "scientific_name": hyb, "cultivar": sp,
             "library_strategy": "RNA-Seq", "library_source": "TRANSCRIPTOMIC"},
            {"run_accession": "SRR3", "tax_id": "1", "scientific_name": hyb, "cultivar": sp,
             "library_strategy": "WGS", "library_source": "METAGENOMIC"},
            {"run_accession": "SRR4", "tax_id": "1", "cultivar": sp},
        ],
    )  # fmt: skip
    load(
        inv,
        "assembly",
        [{"assembly_accession": "GCA_000000002", "tax_id": "1", "cultivar": "R570"}],
    )
    inv.add_observations([obs(1.0), obs(2.0)], {PUB}, {"trait:fiber"})
    catalog = [
        {"openalex_id": "W9", "doi": "10.1/z", "title": "SP80-3280 lignin"},
        {"openalex_id": "W8", "doi": "10.1/b", "title": "SP80-3280 biomass"},
    ]
    rep = build_report(inv, catalog)
    sp = rep["cultivars"]["SP803280"]
    assert sp["species"] == [hyb]
    assert sp["runs"] == {
        "RNA-Seq (TRANSCRIPTOMIC)": 2,
        "WGS (METAGENOMIC)": 1,
        "unknown (unknown)": 1,
    }
    assert (sp["genotype"], sp["expression"]) == (False, True)  # expressão não é apagada depois
    assert sp["observations"] == [{"trait": "trait:fiber", "unit": "%", "basis": "dry", "n": 2}]
    assert [x["publication"] for x in sp["literature"]] == ["pub:doi:10.1/b", "pub:doi:10.1/z"]
    r570 = rep["cultivars"]["R570"]
    assert (r570["genotype"], r570["assemblies"]) == (True, ["GCA_000000002"])  # só montagem


def test_clock_default_is_utc() -> None:
    assert _now().endswith("+00:00")


def test_started_harvest_is_running(inv: Inventory) -> None:
    hid = inv.start_harvest("sample", "https://x", "a" * 64)
    assert [(h["id"], h["status"]) for h in inv.harvests()] == [(hid, "running")]


def test_lexicon_trait_without_units_is_rejected(inv: Inventory) -> None:
    bad = Observation("SP80-3280", "trait:yield", 1.0, "%", "dry", "e", "m", PUB, "T1", "x")
    with pytest.raises(InventoryError, match=r"^linha 1: característica fora do léxico$"):
        inv.add_observations([bad], {PUB}, {"trait:yield"})


def test_cell_placeholder_and_pipe_escape() -> None:
    assert _cell([]) == "—"
    assert _cell(["a|b", "c"]) == "a/b, c"


def test_markdown_defaults_for_missing_harvest_and_negative_decision(inv: Inventory) -> None:
    load(inv, "sample", [{"sample_accession": "SAMN1", "tax_id": "1", "cultivar": "SP80-3280"}])
    rep = build_report(inv, [])
    rep["snapshot"]["harvests"] = []
    md = render_markdown(rep)
    assert "| sample | 1 | — | `—` |" in md
    assert "Critério da Sprint 6 (≥ 1 par): **não atendido** — " in md
    assert "Elegível para baseline" not in md
    assert GATE_V2_NOTE in md


def test_pairs_never_read_as_training_authorization(inv: Inventory) -> None:
    rep = build_report(inv, [])
    rep["decision"].update(comparable_pairs=5, baseline_eligible=True, reason=CAN_TRAIN)
    md = render_markdown(rep)
    assert "Critério da Sprint 6 (≥ 1 par): **atendido** — " in md
    assert "baseline possível" not in md
    assert "não autoriza treino" in CAN_TRAIN
    assert md.count(GATE_V2_NOTE) == 1


@pytest.mark.parametrize(
    ("key", "program"),
    [
        ("RB867515", "RB"),
        ("SP803280", "SP"),
        ("IACSP933046", "IAC"),
        ("IAC911099", "IAC"),
        ("CTC4", "CTC"),
        ("RB", None),
        ("SPONT10", None),
        ("SPXYZ", None),
        ("IACSPX", None),
        ("XRB867515", None),
    ],
)
def test_brazil_program_single_criterion(key: str, program: str | None) -> None:
    assert brazil_program(key) == program


def test_markdown_lists_several_brazilian_keys(inv: Inventory) -> None:
    rows = [
        {"sample_accession": f"SAMN{i}", "tax_id": "1", "cultivar": c}
        for i, c in enumerate(["RB72454", "RB867515", "SP80-3280"])
    ]
    load(inv, "sample", rows)
    md = render_markdown(build_report(inv, []))
    assert "- Prefixo RB (Brasil): 2 — RB72454, RB867515." in md
    assert "- Prefixo SP (Brasil): 1 — SP803280." in md


def test_accessions_match_records_for_every_kind(tmp_path: Path) -> None:
    rows = [{"assembly_accession": f"GCA_00000000{i}", "tax_id": "1"} for i in range(3)]
    ok, _ = parse_records("assembly", json.dumps(rows).encode())
    with Inventory(tmp_path / "i.sqlite") as inv:
        assert inv.accessions() == set()
        inv.upsert(ok, inv.start_harvest("assembly", "https://x", "a" * 64))
        expected = {(k, r["accession"]) for k in ena.KINDS for r in inv.records(k)}
        assert inv.accessions() == expected
        assert ("assembly", "GCA_000000001") in expected
