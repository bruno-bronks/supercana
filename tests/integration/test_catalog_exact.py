"""Saídas exatas do catálogo: inserção, fusão, aliases, avistamentos e quarentena
(derivado de mutantes sobreviventes, Sprint 2)."""

import json
from dataclasses import replace
from pathlib import Path

from biogen import __version__
from biogen.catalog import MAX_PAYLOAD, Catalog
from biogen.ingest.openalex import PublicationRecord, QuarantinedRecord

SHA = "d" * 64


def rec(oa: str = "W1", **kw: object) -> PublicationRecord:
    base: dict[str, object] = {
        "openalex_id": oa,
        "title": "Cana Energia",
        "doi": None,
        "pmid": None,
        "year": None,
        "venue": None,
        "work_type": None,
        "content_license": None,
        "license_status": "unknown",
        "is_oa": None,
        "source_url": f"https://openalex.org/{oa}",
    }
    base.update(kw)
    return PublicationRecord(**base)  # type: ignore[arg-type]


def sightings(cat: Catalog) -> list[tuple[int, int]]:
    return [
        tuple(r)
        for r in cat.conn.execute("SELECT run_id, publication_id FROM sighting ORDER BY 1, 2")
    ]


def test_runs_and_inserted_row_exact(tmp_path: Path) -> None:
    with Catalog(tmp_path / "a" / "b" / "c.sqlite") as cat:  # cria diretórios
        assert cat.start_run("openalex", "q", raw_sha256=SHA) == 1
        r2 = cat.start_run("openalex", "q2", raw_sha256="e" * 64)
        assert r2 == 2
        cat.finish_run(r2, "failed")
        r = rec(
            doi="10.1234/x",
            pmid="5",
            year=2001,
            venue="V",
            work_type="article",
            content_license="cc-by",
            license_status="open",
            is_oa=False,
        )
        assert cat.upsert(r, 1) == "inserted"
        row = cat.find(doi="10.1234/x")
        assert row is not None
        del row["id"]
        assert row == {
            "openalex_id": "W1",
            "doi": "10.1234/x",
            "pmid": "5",
            "title": "Cana Energia",
            "title_key": "cana energia",
            "year": 2001,
            "venue": "V",
            "work_type": "article",
            "content_license": "cc-by",
            "license_status": "open",
            "is_oa": 0,
            "metadata_license": "CC0-1.0",
            "source": "openalex",
            "source_url": "https://openalex.org/W1",
            "raw_sha256": SHA,
            "first_run_id": 1,
        }
        runs = [dict(x) for x in cat.conn.execute("SELECT * FROM ingest_run ORDER BY id")]
        assert [(x["status"], x["code_version"], x["finished_at"] is None) for x in runs] == [
            ("running", __version__, True),
            ("failed", __version__, False),
        ]
        assert cat.stats() == {"publications": 1, "quarantined": 0, "runs": 2}
        assert cat.find(pmid="5") is not None
        assert cat.find(openalex_id="W1") is not None
        assert cat.find(openalex_id="W404") is None
    with Catalog(str(tmp_path / "s.sqlite")) as cat2:  # caminho str também funciona
        assert cat2.stats() == {"publications": 0, "quarantined": 0, "runs": 0}


def test_merge_fills_every_null_field_and_keeps_existing(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        run = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.upsert(rec(pmid="9"), run)
        full = rec(
            "W2",
            pmid="9",
            doi="10.1234/y",
            year=1999,
            venue="V",
            work_type="review",
            content_license="cc0",
            license_status="open",
            is_oa=False,
        )
        assert cat.upsert(full, run) == "duplicate"
        row = cat.find(pmid="9")
        assert row is not None
        assert {
            k: row[k]
            for k in (
                "openalex_id",
                "doi",
                "year",
                "venue",
                "work_type",
                "content_license",
                "license_status",
                "is_oa",
            )
        } == {
            "openalex_id": "W1",
            "doi": "10.1234/y",
            "year": 1999,
            "venue": "V",
            "work_type": "review",
            "content_license": "cc0",
            "license_status": "open",
            "is_oa": 0,
        }
        other = replace(
            full,
            openalex_id="W3",
            year=2020,
            venue="Z",
            work_type="x",
            content_license="proprietary",
            license_status="other",
            is_oa=True,
        )
        cat.upsert(other, run)
        row2 = cat.find(pmid="9")
        assert row2 is not None
        assert (
            row2["year"],
            row2["venue"],
            row2["content_license"],
            row2["license_status"],
            row2["is_oa"],
        ) == (
            1999,
            "V",
            "cc0",
            "open",
            0,
        )
        assert cat.dump_aliases() == [("W2", 1), ("W3", 1)]
        assert sightings(cat) == [(1, 1)]  # mesmo run: um avistamento só


def test_sighting_per_run_and_alias_not_duplicated(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        r1 = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.upsert(rec(doi="10.1234/z"), r1)
        r2 = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.upsert(rec("W9", doi="10.1234/z"), r2)
        cat.upsert(rec("W9", doi="10.1234/z"), r2)
        assert sightings(cat) == [(1, 1), (2, 1)]
        assert cat.dump_aliases() == [("W9", 1)]


def test_conflict_quarantine_exact(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        run = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.upsert(rec(doi="10.1234/a"), run)
        cat.upsert(rec("W2", pmid="7"), run)
        assert cat.upsert(rec("W3", doi="10.1234/a", pmid="7"), run) == "conflict"
        assert cat.upsert(rec("W1", doi="10.1234/b"), run) == "conflict"  # mesmo W1, DOI diferente
        q = cat.quarantined()
        assert [(x["run_id"], x["reason"]) for x in q] == [
            (1, "conflito de identificador: identificadores apontam para publicações distintas"),
            (1, "conflito de identificador: doi divergente"),
        ]
        assert json.loads(q[0]["payload"]) == {"openalex_id": "W3", "doi": "10.1234/a", "pmid": "7"}
        assert q[0]["created_at"]
        assert cat.stats() == {"publications": 2, "quarantined": 2, "runs": 1}


def test_pmid_divergence_is_conflict(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        run = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.upsert(rec(doi="10.1234/a", pmid="1"), run)
        assert cat.upsert(rec("W2", doi="10.1234/a", pmid="2"), run) == "conflict"
        assert cat.quarantined()[0]["reason"] == "conflito de identificador: pmid divergente"


def test_title_year_matching_rules(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        run = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.upsert(rec(year=2000), run)
        assert cat.upsert(rec("W2", title="CANA, energia!", year=2001), run) == "inserted"
        assert cat.upsert(rec("W3", title="cana energia", year=2000), run) == "duplicate"
        assert cat.upsert(rec("W4", title="cana energia", year=None), run) == "duplicate"
        assert (
            cat.upsert(rec("W5", title="cana energia", doi="10.1234/q", year=2000), run)
            == "inserted"
        )


def test_quarantine_payload_serialization(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        run = cat.start_run("openalex", "q", raw_sha256=SHA)
        cat.quarantine(run, QuarantinedRecord("r", {"b": "ç", "a": 1}))
        cat.quarantine(run, QuarantinedRecord("big", {"x": "y" * 5000}))
        q = cat.quarantined()
        assert q[0]["payload"] == '{"a": 1, "b": "ç"}'
        assert len(q[1]["payload"]) == MAX_PAYLOAD == 2000


def test_run_timestamps_are_utc(tmp_path: Path) -> None:
    """Instantes do catálogo são ISO-8601 em UTC (comparáveis entre máquinas)."""
    with Catalog(tmp_path / "c.sqlite") as cat:
        rid = cat.start_run("openalex", "q", raw_sha256="0" * 64)
        cat.finish_run(rid, "completed")
        row = cat.conn.execute(
            "SELECT started_at, finished_at FROM ingest_run WHERE id = ?", (rid,)
        ).fetchone()
    assert all(str(v).endswith("+00:00") for v in row)
