"""Valores exatos de busca e cache (fecham lacunas apontadas pelo teste de mutação)."""

import hashlib
import math
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest

from biogen.cache import CacheError, QueryCache, cache_key
from biogen.search import (
    CANDIDATES,
    MAX_K,
    MAX_QUERY_CHARS,
    Doc,
    Hit,
    HybridSearcher,
    QueryError,
    VectorIndex,
    _grams,
    docs_from_rows,
    rrf,
    validate_k,
    validate_query,
)

DOCS = [
    Doc("d1", "Lignin structure of sugarcane bagasse", "W1", 2003),
    Doc("d2", "Fiber content in energy cane", "W2", 2014),
    Doc("d3", "Sugarcane fiber and lignin", "W3", 2020),
]


def exact(msg: str) -> str:
    return f"^{re.escape(msg)}$"


# --- busca ---------------------------------------------------------------------------


def test_query_and_k_messages_and_bounds() -> None:
    with pytest.raises(QueryError, match=exact("consulta vazia")):
        validate_query("  ")
    with pytest.raises(QueryError, match=exact(f"consulta acima de {MAX_QUERY_CHARS} caracteres")):
        validate_query("x" * (MAX_QUERY_CHARS + 1))
    assert validate_k(MAX_K) == MAX_K
    with pytest.raises(QueryError, match=exact(f"k deve estar entre 1 e {MAX_K}")):
        validate_k(0)
    with pytest.raises(QueryError, match=exact("modo desconhecido: 'semantic'")):
        HybridSearcher(DOCS).search("cane", 5, "semantic")


def test_default_mode_is_hybrid_and_vector_respects_k() -> None:
    s = HybridSearcher(DOCS)
    assert s.search("sugarcane lignin", 3) == s.search("sugarcane lignin", 3, "hybrid")
    assert len(s.search("sugarcane", 1, "vector")) == 1


def test_non_integer_year_becomes_none() -> None:
    rows = [{"openalex_id": "W1", "doi": None, "pmid": None, "title": "t", "year": "2014"}]
    assert docs_from_rows(rows)[0].year is None


def test_rrf_tie_is_broken_by_id_regardless_of_insertion() -> None:
    assert [h.doc_id for h in rrf([["b"], ["a"]])] == ["a", "b"]


def test_char_ngrams_exact() -> None:
    assert _grams("ab") == Counter({" ab": 1, "ab ": 1, " ab ": 1})
    want = {" ab": 1, "abc": 1, "bc ": 1, " abc": 1, "abc ": 1, " abc ": 1}
    assert _grams("abc") == Counter(want)


def test_idf_and_unit_vector_exact() -> None:
    v = VectorIndex([Doc("a", "xy", "W1", None), Doc("b", "xy xz", "W2", None)])
    idf_common = math.log(3 / 3) + 1.0  # df = 2, n = 2
    idf_rare = math.log(3 / 2) + 1.0  # df = 1, n = 2
    assert v.idf[" xy"] == pytest.approx(idf_common)
    assert v.idf[" xz"] == pytest.approx(idf_rare)
    u = v._unit(Counter({" xy": 1, " xz": 1, "fora": 1}))  # fora do vocabulário: ignorado
    norm = math.hypot(idf_common, idf_rare)
    assert u == {" xy": pytest.approx(idf_common / norm), " xz": pytest.approx(idf_rare / norm)}


# --- cache ---------------------------------------------------------------------------


def test_cache_key_is_sha256_of_compact_utf8_json() -> None:
    expected = hashlib.sha256('{"a":[1,2],"b":"ç"}'.encode()).hexdigest()
    assert cache_key({"b": "ç", "a": [1, 2]}) == expected


def test_cache_messages_and_minimum_size(tmp_path: Path) -> None:
    with pytest.raises(CacheError, match=exact("max_entries deve ser >= 1")):
        QueryCache(tmp_path / "c.sqlite", max_entries=0)
    with QueryCache(tmp_path / "a" / "b" / "c.sqlite", max_entries=1) as c:
        with pytest.raises(CacheError, match=exact("chave de cache inválida")):
            c.get("x")
        c.put(cache_key({"i": 1}), {"i": 1})
        c.put(cache_key({"i": 2}), {"i": 2})
        assert c.stats()["entries"] == 1
        assert c.get(cache_key({"i": 2})) == {"i": 2}


def test_cache_counters_accumulate(tmp_path: Path) -> None:
    p = tmp_path / "c.sqlite"
    keys = [cache_key({"i": i}) for i in range(2)]
    with QueryCache(p) as c:
        for k in keys:
            c.put(k, {"v": 1})
    with closing(sqlite3.connect(p)) as raw, raw:
        raw.execute("UPDATE entry SET value = ?", ('{"v": 666}',))
    with QueryCache(p) as c:
        assert [c.get(k) for k in keys] == [None, None]
        assert c.get(cache_key({"i": 9})) is None
        c.put(keys[0], {"v": 2})
        assert [c.get(keys[0]), c.get(keys[0])] == [{"v": 2}, {"v": 2}]
        assert c.stats() == {"hits": 2, "misses": 3, "discarded": 2, "entries": 1}


def test_hybrid_and_graphrag_bound_vector_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    """T24: a fusão só considera os CANDIDATES primeiros de cada lista."""
    from biogen.graphrag import answer  # noqa: PLC0415
    from biogen.kg_build import build_graph  # noqa: PLC0415

    asked: list[int | None] = []
    original = VectorIndex.search

    def spy(self: VectorIndex, q: str, k: int) -> list[Hit]:
        asked.append(k)
        return original(self, q, k)

    monkeypatch.setattr(VectorIndex, "search", spy)
    s = HybridSearcher(DOCS)
    s.search("sugarcane lignin", 2, "hybrid")
    rows = [{"openalex_id": "W1", "doi": None, "pmid": None, "title": DOCS[0].title, "year": 2003}]
    answer("sugarcane lignin", build_graph(rows), s)
    assert asked == [CANDIDATES, CANDIDATES]
