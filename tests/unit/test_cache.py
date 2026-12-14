"""INV-26 — cache transparente, invalidado por impressão digital, íntegro e limitado."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from biogen.cache import CacheError, QueryCache, cache_key


def test_key_is_canonical_and_sensitive() -> None:
    a = cache_key({"q": "cane", "k": 10, "fp": "x"})
    assert a == cache_key({"fp": "x", "k": 10, "q": "cane"})
    assert len(a) == 64
    assert a != cache_key({"q": "cane", "k": 11, "fp": "x"})
    assert a != cache_key({"q": "cane", "k": 10, "fp": "y"})


def test_roundtrip_and_stats(tmp_path: Path) -> None:
    with QueryCache(tmp_path / "c.sqlite") as c:
        k = cache_key({"q": 1})
        assert c.get(k) is None
        c.put(k, {"status": "answered", "results": [1, "ç"]})
        assert c.get(k) == {"status": "answered", "results": [1, "ç"]}
        assert c.stats() == {"hits": 1, "misses": 1, "discarded": 0, "entries": 1}


def test_persists_across_instances_and_overwrites(tmp_path: Path) -> None:
    p = tmp_path / "sub" / "c.sqlite"
    k = cache_key({"q": 1})
    with QueryCache(p) as c:
        c.put(k, {"v": 1})
        c.put(k, {"v": 2})
    with QueryCache(p) as c:
        assert c.get(k) == {"v": 2}
        assert c.stats()["entries"] == 1


def test_tampered_entry_is_discarded(tmp_path: Path) -> None:
    p = tmp_path / "c.sqlite"
    k = cache_key({"q": 1})
    with QueryCache(p) as c:
        c.put(k, {"v": 1})
    with closing(sqlite3.connect(p)) as raw, raw:
        raw.execute("UPDATE entry SET value = ? WHERE key = ?", ('{"v": 666}', k))
    with QueryCache(p) as c:
        assert c.get(k) is None
        assert c.stats()["discarded"] == 1
        assert c.stats()["entries"] == 0


def test_eviction_keeps_most_recent(tmp_path: Path) -> None:
    with QueryCache(tmp_path / "c.sqlite", max_entries=3) as c:
        keys = [cache_key({"i": i}) for i in range(5)]
        for i, k in enumerate(keys):
            c.put(k, {"i": i})
        assert c.get(keys[0]) is None
        assert c.get(keys[1]) is None
        assert [c.get(k) for k in keys[2:]] == [{"i": 2}, {"i": 3}, {"i": 4}]
        c.put(keys[2], {"i": 22})  # regravar renova a entrada
        c.put(cache_key({"i": 9}), {"i": 9})
        assert c.get(keys[2]) == {"i": 22}
        assert c.get(keys[3]) is None


def test_rejects_bad_key_and_limits(tmp_path: Path) -> None:
    with pytest.raises(CacheError):
        QueryCache(tmp_path / "c.sqlite", max_entries=0)
    with QueryCache(tmp_path / "c.sqlite") as c:
        for bad in ["", "abc", "G" * 64, "a" * 63]:
            with pytest.raises(CacheError):
                c.get(bad)
            with pytest.raises(CacheError):
                c.put(bad, {})
