"""INV-12 unicidade de identificadores e INV-14 idempotência sob entradas arbitrárias."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from biogen.catalog import Catalog
from biogen.ingest.openalex import PublicationRecord

pytestmark = pytest.mark.property

records = st.builds(
    lambda oid, doi, pmid, title, year: PublicationRecord(
        f"W{oid}",
        title,
        doi,
        pmid,
        year,
        None,
        None,
        None,
        "unknown",
        None,
        f"https://openalex.org/W{oid}",
    ),
    st.integers(1, 6),
    st.one_of(st.none(), st.sampled_from(["10.1000/a", "10.1000/b", "10.1000/c"])),
    st.one_of(st.none(), st.sampled_from(["1", "2", "3"])),
    st.sampled_from(["Cana", "cana!", "Fibra", "Celulose"]),
    st.one_of(st.none(), st.sampled_from([2019, 2020])),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(records, max_size=25))
def test_unique_ids_and_idempotent(batch: list[PublicationRecord]) -> None:
    cat = Catalog(":memory:")
    try:
        run = cat.start_run("openalex", "q", raw_sha256="a" * 64)
        for r in batch:
            cat.upsert(r, run)
        snapshot = cat.dump()
        aliases = cat.dump_aliases()
        for col in ("doi", "pmid", "openalex_id"):
            vals = [row[col] for row in snapshot if row[col] is not None]
            assert len(vals) == len(set(vals))  # INV-12
        run2 = cat.start_run("openalex", "q", raw_sha256="a" * 64)
        assert all(cat.upsert(r, run2) != "inserted" for r in batch)  # INV-14
        assert cat.dump() == snapshot
        assert cat.dump_aliases() == aliases
    finally:
        cat.close()
