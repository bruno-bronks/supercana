"""Busca lexical (FTS5), vetorial esparsa e híbrida (RRF) — INV-23, INV-24."""

import threading

import pytest

from biogen.search import (
    MAX_K,
    MAX_QUERY_CHARS,
    Doc,
    HybridSearcher,
    LexicalIndex,
    QueryError,
    VectorIndex,
    corpus_fingerprint,
    coverage,
    docs_from_rows,
    fts_expression,
    rrf,
    tokens,
    validate_query,
)

DOCS = [
    Doc("d1", "Energy cane breeding in Brazil", "W1", 2019),
    Doc("d2", "Sugarcane bagasse lignin structure", "W2", 2003),
    Doc("d3", "Fiber content of sugarcane cultivars", "W3", 2011),
    Doc("d4", "Fibers and fibre composites", "W4", 2006),
    Doc("d5", "Melhoramento genético da cana-energia", "W5", 2020),
]


def ids(hits: list) -> list[str]:  # type: ignore[type-arg]
    return [h.doc_id for h in hits]


def test_tokens_normalize_drop_stopwords_and_short() -> None:
    assert tokens("The Fiber-content OF Açúcar, a 2x b") == ["fiber", "content", "acucar", "2x"]
    assert tokens("de da do e em para com") == []


@pytest.mark.parametrize(
    ("q", "expr"),
    [
        ("energy cane", '"energy" OR "cane"'),
        ('cane" OR "x', '"cane"'),
        ('fiber" OR content*', '"fiber" OR "content"'),
        ("NEAR(a b) AND NOT c*", '"near" OR "not"'),
        ("of the", None),
        ("^^^ ::: ()", None),
    ],
)
def test_fts_expression_only_quoted_tokens(q: str, expr: str | None) -> None:
    assert fts_expression(q) == expr


def test_validate_query_limits() -> None:
    assert validate_query("  cane  ") == "cane"
    for bad in ["", "   ", "x" * (MAX_QUERY_CHARS + 1)]:
        with pytest.raises(QueryError):
            validate_query(bad)
    assert validate_query("x" * MAX_QUERY_CHARS) == "x" * MAX_QUERY_CHARS


def test_lexical_bm25_with_stemming_and_accents() -> None:
    idx = LexicalIndex(DOCS)
    assert ids(idx.search("fibers", 10)) == ["d4", "d3"]  # porter: fibers ~ fiber
    assert ids(idx.search("lignin", 10)) == ["d2"]
    assert ids(idx.search("melhoramento genetico", 10)) == ["d5"]  # sem acento casa
    assert idx.search("of the", 10) == []
    assert idx.search("zzzz", 10) == []


def test_lexical_scores_descending_and_k() -> None:
    idx = LexicalIndex(DOCS)
    hits = idx.search("sugarcane fiber", 10)
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
    assert len(idx.search("sugarcane fiber", 1)) == 1


def test_vector_char_ngrams_match_morphology() -> None:
    idx = VectorIndex(DOCS)
    hits = idx.search("fibra", 10)
    assert ids(hits)[:1] in (["d3"], ["d4"])  # "fibra" ~ "fiber"/"fibre" por n-gramas
    assert all(0 < h.score <= 1.0 + 1e-9 for h in hits)
    assert idx.search("of the", 10) == []
    assert idx.search("qqqqqq", 10) == []


def test_rrf_fuses_and_breaks_ties_by_id() -> None:
    fused = rrf([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert ids(fused)[:2] == ["a", "b"]  # empate a/b → id
    assert fused[0].score == pytest.approx(1 / 61 + 1 / 62)
    assert ids(fused)[2:] == ["c", "d"]
    assert rrf([], k=60) == []


@pytest.mark.parametrize("mode", ["lexical", "vector", "hybrid"])
def test_hybrid_searcher_modes_are_deterministic(mode: str) -> None:
    s = HybridSearcher(DOCS)
    a = s.search("sugarcane fiber content", 5, mode)
    b = HybridSearcher(list(reversed(DOCS))).search("sugarcane fiber content", 5, mode)
    assert ids(a) == ids(b)
    assert len(a) <= 5


def test_hybrid_rejects_bad_mode_and_k() -> None:
    s = HybridSearcher(DOCS)
    with pytest.raises(QueryError):
        s.search("cane", 5, "semantic")
    for k in (0, MAX_K + 1):
        with pytest.raises(QueryError):
            s.search("cane", k, "hybrid")


def test_coverage_by_stem_prefix() -> None:
    assert coverage(tokens("fiber content sugarcane"), "Fibers content of Sugarcanes") == 1.0
    assert coverage(tokens("maize kernel oil"), "Fiber content of sugarcane") == 0.0
    assert coverage([], "anything") == 0.0
    assert coverage(tokens("lignin rice"), "Lignin structure") == 0.5


def test_docs_from_rows_use_publication_ref_ids() -> None:
    rows: list[dict[str, object]] = [
        {"openalex_id": "W9", "doi": "10.1234/x", "pmid": None, "title": "T", "year": 2000},
        {"openalex_id": "W8", "doi": None, "pmid": None, "title": "U", "year": None},
    ]
    assert docs_from_rows(rows) == [
        Doc("pub:doi:10.1234/x", "T", "W9", 2000),
        Doc("pub:openalex:W8", "U", "W8", None),
    ]


def test_corpus_fingerprint_order_independent_and_content_sensitive() -> None:
    f = corpus_fingerprint(DOCS)
    assert f == corpus_fingerprint(list(reversed(DOCS)))
    changed = [Doc("d1", "Energy cane breeding", "W1", 2019), *DOCS[1:]]
    assert corpus_fingerprint(changed) != f
    assert len(f) == 64


def test_lexical_index_is_usable_from_other_threads() -> None:
    """A API serve buscas em threads de trabalho; a conexão em memória é compartilhada."""
    docs = [
        Doc("pub:1", "energy cane biomass", "W1", 2020),
        Doc("pub:2", "sugarcane fiber", "W2", None),
    ]
    idx = LexicalIndex(docs)
    expected = idx.search("cane", 5)
    results: list[object] = []

    def worker() -> None:
        for _ in range(20):
            results.append(idx.search("cane", 5))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 160
    assert all(r == expected for r in results)
