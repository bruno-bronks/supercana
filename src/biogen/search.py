"""Busca local sobre títulos do catálogo: lexical (FTS5/BM25), vetorial esparsa e híbrida.

ADR-0012. Texto de consulta é dado: só tokens `[a-z0-9]+` entre aspas chegam ao FTS5
(INV-23). Ordem determinística, com empates desfeitos pelo id (INV-24).
"""

import hashlib
import math
import re
import sqlite3
import threading
import weakref
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from biogen.kg_build import normalize, publication_ref

MAX_QUERY_CHARS = 512
MAX_K = 50
RRF_K = 60
CANDIDATES = 50  # profundidade de cada lista antes da fusão
NGRAMS = (3, 4, 5)
STEM = 5  # prefixo usado como radical na cobertura
Mode = Literal["lexical", "vector", "hybrid"]
MODES: tuple[Mode, ...] = ("lexical", "vector", "hybrid")

STOPWORDS = frozenset(
    (  # inglês e português
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "based",
        "by",
        "com",
        "da",
        "das",
        "de",
        "do",
        "dos",
        "e",
        "em",
        "for",
        "from",
        "in",
        "into",
        "is",
        "its",
        "na",
        "nas",
        "no",
        "nos",
        "o",
        "of",
        "on",
        "or",
        "os",
        "para",
        "por",
        "sobre",
        "the",
        "their",
        "this",
        "to",
        "um",
        "uma",
        "using",
        "via",
        "with",
    )
)
_TOKEN = re.compile(r"[a-z0-9]+")

_FTS_SCHEMA = (
    "CREATE VIRTUAL TABLE doc USING fts5("
    "id UNINDEXED, title, tokenize = 'porter unicode61 remove_diacritics 2')"
)
_FTS_INSERT = "INSERT INTO doc (id, title) VALUES (?, ?)"
_FTS_SEARCH = "SELECT id, bm25(doc) AS s FROM doc WHERE doc MATCH ? ORDER BY s ASC, id ASC LIMIT ?"


class QueryError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Doc:
    id: str
    title: str
    openalex_id: str
    year: int | None


@dataclass(frozen=True, slots=True)
class Hit:
    doc_id: str
    score: float


def docs_from_rows(rows: Iterable[Mapping[str, object]]) -> list[Doc]:
    out = []
    for r in rows:
        year = r.get("year")
        out.append(
            Doc(
                publication_ref(r)[0],
                str(r["title"]),
                str(r["openalex_id"]),
                year if isinstance(year, int) else None,
            )
        )
    return out


def corpus_fingerprint(docs: Iterable[Doc]) -> str:
    h = hashlib.sha256()
    for d in sorted(docs, key=lambda d: d.id):
        h.update(f"{d.id}\x1f{d.openalex_id}\x1f{d.year}\x1f{d.title}\x1e".encode())
    return h.hexdigest()


def validate_query(q: str) -> str:
    text = q.strip()
    if not text:
        raise QueryError("consulta vazia")
    if len(text) > MAX_QUERY_CHARS:
        raise QueryError(f"consulta acima de {MAX_QUERY_CHARS} caracteres")
    return text


def validate_k(k: int) -> int:
    if not 1 <= k <= MAX_K:
        raise QueryError(f"k deve estar entre 1 e {MAX_K}")
    return k


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(normalize(text)) if len(t) >= 2 and t not in STOPWORDS]


def fts_expression(q: str) -> str | None:
    """Expressão FTS5 só com tokens entre aspas unidos por OR (INV-23)."""
    toks = list(dict.fromkeys(tokens(q)))
    return " OR ".join(f'"{t}"' for t in toks) if toks else None


def coverage(query_tokens: Sequence[str], title: str) -> float:
    """Fração dos tokens da consulta cujo radical aparece no título."""
    wanted = {t[:STEM] for t in query_tokens}
    if not wanted:
        return 0.0
    have = {t[:STEM] for t in tokens(title)}
    return len(wanted & have) / len(wanted)


def rrf(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> list[Hit]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return [Hit(d, s) for d, s in sorted(scores.items(), key=lambda x: (-x[1], x[0]))]


class LexicalIndex:
    def __init__(self, docs: Iterable[Doc]) -> None:
        # Compartilhada entre threads da API (Sprint 7): só leitura após a carga, e a trava
        # serializa o uso da conexão.
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._lock = threading.Lock()
        weakref.finalize(self, self.conn.close)
        self.conn.execute(_FTS_SCHEMA)
        self.conn.executemany(_FTS_INSERT, sorted((d.id, d.title) for d in docs))

    def search(self, q: str, k: int) -> list[Hit]:
        expr = fts_expression(q)
        if expr is None:
            return []
        with self._lock:
            rows = self.conn.execute(_FTS_SEARCH, (expr, k)).fetchall()
        return [Hit(str(i), -float(s)) for i, s in rows]


def _grams(text: str) -> Counter[str]:
    c: Counter[str] = Counter()
    for tok in tokens(text):
        padded = f" {tok} "
        for n in NGRAMS:
            c.update(padded[i : i + n] for i in range(len(padded) - n + 1))
    return c


class VectorIndex:
    """TF-IDF esparso de n-gramas de caracteres com cosseno (não é semântico)."""

    def __init__(self, docs: Iterable[Doc]) -> None:
        raw = {d.id: _grams(d.title) for d in docs}
        n = len(raw)
        df: Counter[str] = Counter()
        for grams in raw.values():
            df.update(grams.keys())
        self.idf = {g: math.log((n + 1) / (c + 1)) + 1.0 for g, c in df.items()}
        self.vectors = {i: self._unit(g) for i, g in raw.items()}

    def _unit(self, grams: Counter[str]) -> dict[str, float]:
        v = {g: tf * self.idf[g] for g, tf in grams.items() if g in self.idf}
        norm = math.sqrt(sum(x * x for x in v.values()))
        return {g: x / norm for g, x in v.items()} if norm else {}

    def search(self, q: str, k: int) -> list[Hit]:
        qv = self._unit(_grams(q))
        if not qv:
            return []
        scored = []
        for doc_id, dv in self.vectors.items():
            s = sum(w * dv[g] for g, w in qv.items() if g in dv)
            if s > 0:
                scored.append(Hit(doc_id, s))
        scored.sort(key=lambda h: (-h.score, h.doc_id))
        return scored[:k]


class HybridSearcher:
    def __init__(self, docs: Iterable[Doc]) -> None:
        self.docs = {d.id: d for d in docs}
        self.lexical = LexicalIndex(self.docs.values())
        self.vector = VectorIndex(self.docs.values())

    def search(self, q: str, k: int, mode: str = "hybrid") -> list[Hit]:
        text, k = validate_query(q), validate_k(k)
        if mode == "lexical":
            return self.lexical.search(text, k)
        if mode == "vector":
            return self.vector.search(text, k)
        if mode == "hybrid":
            lists = [
                [h.doc_id for h in self.lexical.search(text, CANDIDATES)],
                [h.doc_id for h in self.vector.search(text, CANDIDATES)],
            ]
            return rrf(lists)[:k]
        raise QueryError(f"modo desconhecido: {mode!r}")
