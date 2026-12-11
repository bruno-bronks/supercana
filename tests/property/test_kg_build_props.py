"""INV-19/20/21 sob catálogos arbitrários."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from biogen.kg_build import build_graph, mentions_are_grounded
from biogen.kg_store import load, save

pytestmark = pytest.mark.property

WORDS = [
    "energy cane",
    "Sugarcane",
    "biomass",
    "celulose",
    "hemicellulose",
    "lignin",
    "fibre",
    "S. spontaneum",
    "sorghum",
    "ç",
    "x",
]
title = st.lists(st.sampled_from(WORDS), min_size=1, max_size=6).map(" ".join)
row = st.builds(
    lambda n, t, has_doi: {
        "doi": f"10.1/{n}" if has_doi else None,
        "pmid": None,
        "openalex_id": f"W{n}",
        "title": t,
    },
    st.integers(1, 10**6),
    title,
    st.booleans(),
)
rows = st.lists(row, max_size=12, unique_by=lambda r: (r["openalex_id"], r["doi"]))


def _dedup(rs: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        r for i, r in enumerate(rs) if all(r["openalex_id"] != o["openalex_id"] for o in rs[:i])
    ]


@settings(max_examples=150, deadline=None)
@given(rows, st.randoms(use_true_random=False))
def test_build_grounded_and_deterministic(rs: list[dict[str, object]], rnd: object) -> None:
    rs = _dedup(rs)
    g = build_graph(rs)
    assert g.edges_have_valid_endpoints()
    assert g.versions_match_history()
    assert mentions_are_grounded(g)  # INV-19
    shuffled = list(rs)
    rnd.shuffle(shuffled)  # type: ignore[attr-defined]
    assert build_graph(shuffled).export_json() == g.export_json()  # INV-20


@settings(max_examples=15, deadline=None)
@given(rows)
def test_store_roundtrip(rs: list[dict[str, object]]) -> None:
    g = build_graph(_dedup(rs))
    with TemporaryDirectory() as d:
        p = Path(d) / "kg.sqlite"
        save(g, p)
        save(g, p)  # idempotente
        assert load(p).export_json() == g.export_json()  # INV-21
