"""Propriedades: INV-23 (consulta é dado), INV-24 (determinismo), INV-25 (limites), INV-26."""

from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import given, settings
from hypothesis import strategies as st

from biogen.cache import QueryCache, cache_key
from biogen.graphrag import GraphView, Options, answer, expand, graph_ranking
from biogen.kg_build import build_graph
from biogen.search import MAX_QUERY_CHARS, HybridSearcher, docs_from_rows, fts_expression

WORDS = [
    "energy",
    "cane",
    "lignin",
    "fiber",
    "biomass",
    "saccharum",
    "spontaneum",
    "genome",
    "sugarcane",
    "bagasse",
    "yield",
    "cellulose",
    "map",
    "qtl",
    "cana-energia",
    "fibra",
]
titles = st.lists(st.sampled_from(WORDS), min_size=1, max_size=6).map(" ".join)
rows_st = st.lists(titles, min_size=1, max_size=12).map(
    lambda ts: [
        {"openalex_id": f"W{i}", "doi": None, "pmid": None, "title": t, "year": 2000 + i}
        for i, t in enumerate(ts)
    ]
)
any_text = st.text(min_size=1, max_size=MAX_QUERY_CHARS).filter(lambda t: t.strip())


@settings(max_examples=300, deadline=None)
@given(any_text)
def test_any_text_is_safe_for_fts(q: str) -> None:
    expr = fts_expression(q)
    if expr is not None:
        parts = expr.split(" OR ")
        assert all(p.startswith('"') and p.endswith('"') and p[1:-1].isalnum() for p in parts)
    s = HybridSearcher(docs_from_rows([{"openalex_id": "W1", "title": "energy cane fiber"}]))
    for mode in ("lexical", "vector", "hybrid"):
        s.search(q, 5, mode)  # nunca levanta erro de sintaxe FTS


@settings(max_examples=60, deadline=None)
@given(rows_st, st.lists(st.sampled_from(WORDS), min_size=1, max_size=4).map(" ".join))
def test_graphrag_grounded_bounded_deterministic(rows: list[dict[str, object]], q: str) -> None:
    g = build_graph(rows)
    docs = docs_from_rows(rows)
    s1, s2 = HybridSearcher(docs), HybridSearcher(list(reversed(docs)))
    opts = Options(k=5, depth=2, graph_limit=3)
    r = answer(q, g, s1, opts)
    assert r == answer(q, g, s2, opts)
    ids = {d.id for d in docs}
    assert len(r["results"]) <= 5
    for x in r["results"]:
        assert x["publication"] in ids
        assert any(e["verified"] for e in x["evidence"])
    v = GraphView.of(g)
    ents = r["entities"]
    assert len(graph_ranking(v, ents, 3, 3)) <= 3
    assert set(expand(v, ents, 3).values()) <= {1, 2, 3}


@settings(max_examples=40, deadline=None)
@given(rows_st, st.lists(st.sampled_from(WORDS), min_size=1, max_size=3).map(" ".join))
def test_cache_is_transparent(rows: list[dict[str, object]], q: str) -> None:
    g = build_graph(rows)
    s = HybridSearcher(docs_from_rows(rows))
    fresh = answer(q, g, s)
    key = cache_key({"q": q})
    with TemporaryDirectory() as d, QueryCache(Path(d) / "c.sqlite") as c:
        c.put(key, fresh)
        assert c.get(key) == fresh
