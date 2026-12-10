"""RF01/RF02 — catálogo SQLite real: dedup (INV-12), idempotência (INV-14), quarentena,
injeção SQL e proveniência."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from biogen.catalog import PUB_COLUMNS, Catalog
from biogen.ingest.openalex import PublicationRecord, QuarantinedRecord, parse_works

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openalex_works_synthetic.json"


def rec(
    oid: str,
    *,
    doi: str | None = None,
    pmid: str | None = None,
    title: str = "t",
    year: int | None = 2020,
) -> PublicationRecord:
    return PublicationRecord(
        oid,
        title,
        doi,
        pmid,
        year,
        None,
        "article",
        None,
        "unknown",
        None,
        f"https://openalex.org/{oid}",
    )


@pytest.fixture
def cat(tmp_path: Path) -> Iterator[Catalog]:
    c = Catalog(tmp_path / "catalog.sqlite")
    yield c
    c.close()


def test_fixture_ingestion_counts_and_provenance(cat: Catalog) -> None:
    ok, bad = parse_works(FIXTURE.read_bytes())
    run = cat.start_run("openalex", "q", raw_sha256="a" * 64)
    outcome = [cat.upsert(r, run) for r in ok]
    for q in bad:
        cat.quarantine(run, q)
    cat.finish_run(run, "completed")
    assert outcome.count("inserted") == 3
    assert outcome.count("duplicate") == 1  # mesmo DOI com outra caixa
    s = cat.stats()
    assert s == {"publications": 3, "quarantined": 2, "runs": 1}
    row = cat.find(doi="10.9999/synth.0001")
    assert row is not None
    assert row["raw_sha256"] == "a" * 64
    assert row["first_run_id"] == run
    assert row["metadata_license"] == "CC0-1.0"


def test_reingestion_is_idempotent(cat: Catalog) -> None:
    ok, _ = parse_works(FIXTURE.read_bytes())
    for _ in range(2):
        run = cat.start_run("openalex", "q", raw_sha256="b" * 64)
        results = [cat.upsert(r, run) for r in ok]
        cat.finish_run(run, "completed")
    assert "inserted" not in results
    assert cat.stats()["publications"] == 3


def test_match_by_pmid_then_title_year(cat: Catalog) -> None:
    run = cat.start_run("openalex", "q", raw_sha256="c" * 64)
    assert cat.upsert(rec("W1", pmid="11", title="Cana-Energia: Fibra"), run) == "inserted"
    assert cat.upsert(rec("W2", pmid="11"), run) == "duplicate"
    assert cat.upsert(rec("W3", title="cana energia fibra"), run) == "duplicate"
    assert cat.upsert(rec("W4", title="cana energia fibra", year=2021), run) == "inserted"


def test_merge_fills_missing_ids_without_overwriting(cat: Catalog) -> None:
    run = cat.start_run("openalex", "q", raw_sha256="d" * 64)
    cat.upsert(rec("W1", pmid="11"), run)
    cat.upsert(rec("W1", pmid="11", doi="10.1000/x"), run)
    row = cat.find(pmid="11")
    assert row is not None
    assert row["doi"] == "10.1000/x"


def test_identifier_conflict_goes_to_quarantine(cat: Catalog) -> None:
    run = cat.start_run("openalex", "q", raw_sha256="e" * 64)
    cat.upsert(rec("W1", doi="10.1000/a"), run)
    cat.upsert(rec("W2", pmid="22"), run)
    # mesmo DOI de W1, mas PMID de W2: unir violaria unicidade
    assert cat.upsert(rec("W1", doi="10.1000/a", pmid="22"), run) == "conflict"
    # mesmo openalex com DOI diferente
    assert cat.upsert(rec("W1", doi="10.1000/b"), run) == "conflict"
    assert cat.stats()["quarantined"] == 2
    assert cat.find(pmid="22")["openalex_id"] == "W2"  # type: ignore[index]


@pytest.mark.adversarial
def test_sql_injection_in_fields_is_inert(cat: Catalog) -> None:
    run = cat.start_run("openalex", "x'); DROP TABLE publication;--", raw_sha256="f" * 64)
    evil = "Robert'); DROP TABLE publication;--"
    cat.upsert(rec("W9", title=evil), run)
    assert cat.find(openalex_id="W9")["title"] == evil  # type: ignore[index]
    assert cat.stats()["publications"] == 1


def test_quarantine_payload_is_bounded(cat: Catalog) -> None:
    run = cat.start_run("openalex", "q", raw_sha256="0" * 64)
    cat.quarantine(run, QuarantinedRecord("x", {"id": "y" * 10_000}))
    assert len(cat.quarantined()[0]["payload"]) <= 2000


def test_find_requires_exactly_one_key(cat: Catalog) -> None:
    with pytest.raises(ValueError, match="exatamente uma"):
        cat.find(doi="a", pmid="b")


def test_regression_year_fill_does_not_break_title_match(cat: Catalog) -> None:
    """Hypothesis (2026-12-10): o merge preenchia `year` e mudava a chave título+ano,
    fazendo o mesmo registro sem ano ser reinserido na segunda passada."""
    batch = [rec("W1", title="Cana", year=None), rec("W2", title="cana!", year=2019)]
    for _ in range(2):
        run = cat.start_run("openalex", "q", raw_sha256="9" * 64)
        results = [cat.upsert(r, run) for r in batch]
    assert results == ["duplicate", "duplicate"]
    assert cat.stats()["publications"] == 1


def test_regression_record_linking_two_rows_is_always_conflict(cat: Catalog) -> None:
    """Hypothesis (2026-12-10): o registro casava pelo 1º identificador encontrado e, na
    2ª passada, fundia o DOI numa linha cujo OpenAlex pertence a outra publicação."""
    batch = [rec("W2", pmid="2"), rec("W2", doi="10.1000/a", pmid="1"), rec("W1", pmid="1")]
    outcomes = []
    for _ in range(2):
        run = cat.start_run("openalex", "q", raw_sha256="8" * 64)
        outcomes.append([cat.upsert(r, run) for r in batch])
        snapshot = cat.dump()
    assert outcomes[1][1] == "conflict"
    assert cat.find(pmid="1")["doi"] is None  # type: ignore[index]
    assert cat.dump() == snapshot


def test_absorbed_openalex_id_becomes_alias(cat: Catalog) -> None:
    run = cat.start_run("openalex", "q", raw_sha256="7" * 64)
    assert cat.upsert(rec("W1", doi="10.1000/x"), run) == "inserted"
    assert cat.upsert(rec("W9", doi="10.1000/x"), run) == "duplicate"
    # um registro futuro só com W9 casa pela alias, sem criar outra linha
    assert cat.upsert(rec("W9", title="outro título"), run) == "duplicate"
    assert cat.stats()["publications"] == 1
    assert cat.dump_aliases() == [("W9", 1)]


def test_dump_columns_match_declared_columns(cat: Catalog) -> None:
    """O SQL literal de dump (sem f-string, B608) não pode divergir de PUB_COLUMNS."""
    ok, _ = parse_works(FIXTURE.read_bytes())
    run = cat.start_run("openalex", "q", raw_sha256="c" * 64)
    for r in ok:
        cat.upsert(r, run)
    rows = cat.dump()
    assert rows
    assert tuple(rows[0]) == PUB_COLUMNS
