"""Ataques ao gate de baseline: trecho adulterado, fonte repetida, base trocada (T30)."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from biogen.baseline_gate import assess
from biogen.ingest.ena import parse_records
from biogen.inventory import Classification, Inventory, Observation
from biogen.inventory_report import build_report

PUB = "pub:doi:10.1/a"
TRAITS = {"trait:biomass"}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "inv.sqlite"


def obs(cultivar: str, value: float, basis: str = "dry", pub: str = PUB) -> Observation:
    return Observation(cultivar, "trait:biomass", value, "t/ha/yr", basis, "e", "m", pub,
                       "Tab. 1", f"{cultivar} {value}")  # fmt: skip


def measured(inv: Inventory, pubs: set[str]) -> None:
    """Classe medida e tecido do alvo (gate v3), para o ataque valer contra grupo que passa."""
    inv.classify(
        [Classification(p, "m", "plot-harvest", "aboveground", "humano") for p in sorted(pubs)]
    )


def genotype(inv: Inventory, cultivars: list[str]) -> None:
    rows = [
        {"run_accession": f"SRR{i}", "tax_id": "1", "cultivar": c,
         "library_strategy": "WGS", "library_source": "GENOMIC"}
        for i, c in enumerate(cultivars)
    ]  # fmt: skip
    ok, bad = parse_records("read_run", json.dumps(rows).encode())
    assert bad == []
    inv.upsert(ok, inv.start_harvest("read_run", "https://x", "a" * 64))


def test_tampered_excerpt_is_excluded_from_the_gate(path: Path) -> None:
    with Inventory(path) as inv:
        inv.add_observations([obs("RB867515", 40.0)], {PUB}, TRAITS)
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute("UPDATE observation SET value = 400.0, excerpt = 'RB867515 400'")
    with Inventory(path) as inv:
        rec = assess(build_report(inv, []), inv.observations())
    assert rec["inputs"]["verified_observations"] == 0
    assert rec["inputs"]["unverified_excluded"] == 1
    assert all(g["cultivars_with_phenotype"] == 0 for g in rec["groups"])


def test_one_source_repeated_cannot_fake_independence(path: Path) -> None:
    pubs = {PUB}
    names = [f"RB{86 * 10000 + i}" for i in range(60)]
    batch = [obs(n, 30.0 + i) for i, n in enumerate(names)]
    with Inventory(path) as inv:
        genotype(inv, names)
        inv.add_observations(batch, pubs, TRAITS)
        measured(inv, pubs)
        rec = assess(build_report(inv, []), inv.observations())
    bio = rec["groups"][0]
    assert (bio["method_class"], bio["primary"]) == ("plot-harvest", True)
    assert (bio["cultivars_with_phenotype"], bio["sources"], bio["folds"]) == (60, 1, 1)
    assert (bio["eligible_cultivars"], bio["checks"]["sources"]) == (60, False)
    assert rec["decision"]["train"] is False


def test_fresh_mass_cannot_fill_the_dry_target(path: Path) -> None:
    pubs = {f"pub:doi:10.1/{i}" for i in range(3)}
    batch = [obs(f"SP{800000 + i}", 80.0, "fresh", f"pub:doi:10.1/{i % 3}") for i in range(45)]
    with Inventory(path) as inv:
        inv.add_observations(batch, pubs, TRAITS)
        measured(inv, pubs)
        rec = assess(build_report(inv, []), inv.observations())
    dry = rec["groups"][0]
    (fresh,) = [  # v4: fibra fresca também aparece, como alvo substituto
        g for g in rec["groups"] if g["basis"] == "fresh" and g["trait"] == "trait:biomass"
    ]
    assert (dry["basis"], dry["cultivars_with_phenotype"]) == ("dry", 0)
    assert (fresh["basis"], fresh["cultivars_with_phenotype"], fresh["primary"]) == (
        "fresh",
        45,
        False,
    )
