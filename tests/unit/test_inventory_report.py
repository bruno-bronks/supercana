"""INV-32 — relatório determinístico, rastreável e conservador.

Inventário e observações sintéticos (fixture de teste), não dados científicos.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from biogen.ingest.ena import parse_records
from biogen.inventory import Inventory, Observation
from biogen.inventory_report import build_report, render_markdown

CLOCK = "2026-12-14T00:00:00+00:00"
GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "inventory_report_golden.md"
CATALOG = [
    {
        "openalex_id": "W1",
        "doi": "10.1/a",
        "pmid": None,
        "title": "Fiber and lignin of SP80-3280 in Brazil",
        "year": 2010,
    },
    {
        "openalex_id": "W2",
        "doi": None,
        "pmid": None,
        "title": "Badila canes: a history",
        "year": 1990,
    },
    {
        "openalex_id": "W3",
        "doi": None,
        "pmid": None,
        "title": "Biomass of RB 86-7515 under drought",
        "year": 2019,
    },
]


def _load(inv: Inventory, kind: str, rows: list[dict[str, str]]) -> None:
    ok, bad = parse_records(kind, json.dumps(rows).encode())
    assert bad == []
    h = inv.start_harvest(kind, f"https://www.ebi.ac.uk/{kind}", kind[0] * 64)
    counts = inv.upsert(ok, h)
    inv.finish_harvest(h, "completed", {**counts, "quarantined": 0})


@pytest.fixture
def inv(tmp_path: Path) -> Iterator[Inventory]:
    with Inventory(tmp_path / "inv.sqlite", clock=lambda: CLOCK) as inv:
        _fill(inv)
        yield inv


def _fill(inv: Inventory) -> None:
    hyb = "Saccharum hybrid cultivar"
    _load(
        inv,
        "sample",
        [
            {"sample_accession": "SAMN1", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "SP80-3280", "study_accession": "PRJNA1"},
            {"sample_accession": "SAMN2", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "SP803280", "study_accession": "PRJNA2"},
            {"sample_accession": "SAMN3", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "missing"},
            {"sample_accession": "SAMN4", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "A1234 x B5678"},
            {"sample_accession": "SAMN5", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "RB867515"},
            {"sample_accession": "SAMN6", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "Q240"},
        ],
    )  # fmt: skip
    _load(
        inv,
        "read_run",
        [
            {"run_accession": "SRR1", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "SP80-3280", "library_strategy": "WGS", "library_source": "GENOMIC",
             "sample_accession": "SAMN1"},
            {"run_accession": "SRR2", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "SP80-3280", "library_strategy": "RNA-Seq",
             "library_source": "TRANSCRIPTOMIC"},
            {"run_accession": "SRR3", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "RB867515", "library_strategy": "RNA-Seq",
             "library_source": "TRANSCRIPTOMIC"},
            {"run_accession": "SRR4", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "Q240", "library_strategy": "GBS", "library_source": "GENOMIC"},
            {"run_accession": "SRR5", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "Q240", "library_strategy": "AMPLICON",
             "library_source": "METAGENOMIC"},
            {"run_accession": "SRR6", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "CP881762", "library_strategy": "AMPLICON",
             "library_source": "GENOMIC"},
            {"run_accession": "SRR7", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "CP881762", "library_strategy": "RNA-Seq",
             "library_source": "METATRANSCRIPTOMIC"},
        ],
    )  # fmt: skip
    _load(
        inv,
        "assembly",
        [
            {"assembly_accession": "GCA_000000001", "tax_id": "1", "scientific_name": hyb,
             "cultivar": "SP80-3280", "assembly_level": "scaffold"},
        ],
    )  # fmt: skip


def _obs(cultivar: str, trait: str, unit: str, basis: str, value: float) -> Observation:
    return Observation(
        cultivar, trait, value, unit, basis, "env", "método", "pub:doi:10.1/a", "Tab. 1", "x"
    )


def test_matrix_links_genotype_literature_and_observations(inv: Inventory) -> None:
    inv.add_observations(
        [
            _obs("SP80-3280", "trait:fiber", "%", "dry", 12.0),
            _obs("SP80-3280", "trait:fiber", "%", "fresh", 13.0),
            _obs("RB867515", "trait:biomass", "t/ha", "dry", 30.0),
        ],
        {"pub:doi:10.1/a"},
        {"trait:fiber", "trait:biomass"},
    )
    rep = build_report(inv, CATALOG)
    sp = rep["cultivars"]["SP803280"]
    assert sp["variants"] == ["SP80-3280", "SP803280"]
    assert sp["samples"] == 2
    assert sp["studies"] == ["PRJNA1", "PRJNA2"]
    assert sp["assemblies"] == ["GCA_000000001"]
    assert sp["runs"] == {"RNA-Seq (TRANSCRIPTOMIC)": 1, "WGS (GENOMIC)": 1}
    assert (sp["genotype"], sp["expression"]) == (True, True)
    assert sp["literature"] == [
        {"publication": "pub:doi:10.1/a", "title": CATALOG[0]["title"],
         "traits": ["trait:fiber", "trait:lignin"]}
    ]  # fmt: skip
    assert sp["observations"] == [
        {"trait": "trait:fiber", "unit": "%", "basis": "dry", "n": 1},
        {"trait": "trait:fiber", "unit": "%", "basis": "fresh", "n": 1},
    ]
    assert sp["comparable"] == [
        {"trait": "trait:fiber", "unit": "%", "basis": "dry"},
        {"trait": "trait:fiber", "unit": "%", "basis": "fresh"},
    ]  # seca e fresca ficam separadas, nunca somadas
    rb = rep["cultivars"]["RB867515"]
    assert (rb["genotype"], rb["expression"], rb["comparable"]) == (False, True, [])
    assert [x["publication"] for x in rb["literature"]] == ["pub:openalex:W3"]
    q = rep["cultivars"]["Q240"]
    assert (q["genotype"], q["literature"], q["observations"]) == (True, [], [])
    assert "BADILA" not in rep["cultivars"]  # só cultivares do inventário
    cp = rep["cultivars"]["CP881762"]  # AMPLICON e metatranscriptoma: nem genótipo nem expressão
    assert (cp["genotype"], cp["expression"]) == (False, False)
    assert cp["runs"] == {"AMPLICON (GENOMIC)": 1, "RNA-Seq (METATRANSCRIPTOMIC)": 1}


def test_summary_quality_gaps_and_decision(inv: Inventory) -> None:
    rep = build_report(inv, CATALOG)
    assert rep["snapshot"]["records"] == {"assembly": 1, "read_run": 7, "sample": 6}
    assert [h["kind"] for h in rep["snapshot"]["harvests"]] == ["assembly", "read_run", "sample"]
    assert rep["cultivar_quality"]["sample"] == {"composite": 1, "missing": 1, "named": 4}
    assert rep["summary"] == {
        "named_cultivars": 4,
        "with_genotype": 2,
        "with_expression": 2,
        "with_literature": 2,
        "with_observations": 0,
        "with_comparable_pairs": 0,
    }
    assert rep["gaps"]["genotype_without_phenotype"] == ["Q240", "SP803280"]
    assert rep["gaps"]["traits_without_observations"] == [
        "trait:biomass",
        "trait:cane-yield",  # Sprint 13 (ADR-0025)
        "trait:cellulose",
        "trait:fiber",
        "trait:hemicellulose",
        "trait:lignin",
        "trait:sucrose",
    ]
    assert rep["gaps"]["records_without_cultivar"] == {"sample": 2}
    br = rep["brazil"]
    assert br["RB"] == ["RB867515"]
    assert br["SP"] == ["SP803280"]
    assert (br["IAC"], br["CTC"]) == ([], [])
    assert rep["decision"]["comparable_pairs"] == 0
    assert rep["decision"]["baseline_eligible"] is False
    assert "não treinar" in rep["decision"]["reason"]


def test_report_is_deterministic_and_json_serializable(inv: Inventory) -> None:
    a = build_report(inv, CATALOG)
    b = build_report(inv, list(reversed(CATALOG)))
    assert a == b
    assert json.loads(json.dumps(a)) == a


def test_unverified_observation_is_ignored(inv: Inventory, tmp_path: Path) -> None:
    inv.add_observations(
        [_obs("SP80-3280", "trait:fiber", "%", "dry", 12.0)], {"pub:doi:10.1/a"}, {"trait:fiber"}
    )
    with inv.conn:
        inv.conn.execute("UPDATE observation SET excerpt = 'adulterado'")
    rep = build_report(inv, CATALOG)
    assert rep["cultivars"]["SP803280"]["observations"] == []
    assert rep["snapshot"]["observations_unverified"] == 1


def test_markdown_has_sections_caveats_and_attribution(inv: Inventory) -> None:
    md = render_markdown(build_report(inv, CATALOG))
    for heading in (
        "# Inventário genômico e fenotípico",
        "## 1. Instantâneo",
        "## 2. Qualidade do campo cultivar",
        "## 3. Matriz por cultivar",
        "## 4. Compatibilidade",
        "## 5. Lacunas",
        "## 6. Decisão para o baseline",
        "## Ressalvas",
    ):
        assert heading in md
    assert "ENA" in md
    assert "poliploide" in md
    assert "| SP803280 |" in md
    assert md == render_markdown(build_report(inv, CATALOG))


def test_markdown_matches_reviewed_golden_file(inv: Inventory) -> None:
    """Saída exata, revisada linha a linha (2026-12-15); muda só com revisão consciente."""
    inv.add_observations(
        [_obs("SP80-3280", "trait:fiber", "%", "dry", 12.0)], {"pub:doi:10.1/a"}, {"trait:fiber"}
    )
    assert render_markdown(build_report(inv, CATALOG)) == GOLDEN.read_text(encoding="utf-8")
