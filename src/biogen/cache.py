"""Cache local de respostas (INV-26).

A chave é o SHA-256 do JSON canônico de tudo que determina a resposta: consulta,
parâmetros e impressões digitais de corpus, grafo, léxico e código. Mudou algo, mudou a
chave. O valor guarda o próprio hash e é conferido na leitura; entrada adulterada é
descartada. O tamanho é limitado e as entradas mais antigas saem primeiro.
"""

import hashlib
import json
import re
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from types import TracebackType
from typing import Any

DEFAULT_MAX_ENTRIES = 1000
_KEY = re.compile(r"[0-9a-f]{64}")

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS entry ("
    " key TEXT PRIMARY KEY, value TEXT NOT NULL, value_sha256 TEXT NOT NULL,"
    " seq INTEGER NOT NULL)"
)
_GET = "SELECT value, value_sha256 FROM entry WHERE key = ?"
_DELETE = "DELETE FROM entry WHERE key = ?"
_NEXT_SEQ = "SELECT COALESCE(MAX(seq), 0) + 1 FROM entry"
_UPSERT = (
    "INSERT INTO entry (key, value, value_sha256, seq) VALUES (?, ?, ?, ?)"
    " ON CONFLICT(key) DO UPDATE SET value = excluded.value,"
    " value_sha256 = excluded.value_sha256, seq = excluded.seq"
)
_EVICT = "DELETE FROM entry WHERE key NOT IN (SELECT key FROM entry ORDER BY seq DESC LIMIT ?)"
_COUNT = "SELECT COUNT(*) FROM entry"


class CacheError(ValueError):
    pass


def _canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cache_key(payload: Mapping[str, object]) -> str:
    return _sha(_canonical(payload))


def _check_key(key: str) -> None:
    if not _KEY.fullmatch(key):
        raise CacheError("chave de cache inválida")


class QueryCache:
    def __init__(self, path: Path, *, max_entries: int = DEFAULT_MAX_ENTRIES) -> None:
        if max_entries < 1:
            raise CacheError("max_entries deve ser >= 1")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.max_entries = max_entries
        self.conn = sqlite3.connect(path)
        self.conn.execute(_SCHEMA)
        self.hits = self.misses = self.discarded = 0

    def get(self, key: str) -> dict[str, Any] | None:
        _check_key(key)
        row = self.conn.execute(_GET, (key,)).fetchone()
        if row is None:
            self.misses += 1
            return None
        value, digest = str(row[0]), str(row[1])
        if _sha(value) != digest:
            with self.conn:
                self.conn.execute(_DELETE, (key,))
            self.discarded += 1
            self.misses += 1
            return None
        self.hits += 1
        out: dict[str, Any] = json.loads(value)
        return out

    def put(self, key: str, value: Mapping[str, Any]) -> None:
        _check_key(key)
        text = _canonical(value)
        with self.conn:
            seq = int(self.conn.execute(_NEXT_SEQ).fetchone()[0])
            self.conn.execute(_UPSERT, (key, text, _sha(text), seq))
            self.conn.execute(_EVICT, (self.max_entries,))

    def stats(self) -> dict[str, int]:
        entries = int(self.conn.execute(_COUNT).fetchone()[0])
        return {
            "hits": self.hits,
            "misses": self.misses,
            "discarded": self.discarded,
            "entries": entries,
        }

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "QueryCache":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
