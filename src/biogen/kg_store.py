"""Persistência do grafo científico em SQLite próprio (ADR-0002, ADR-0011; INV-21).

O grafo é um artefato derivado do catálogo: `save` substitui o conteúdo numa única
transação. `load` revalida tudo via `KnowledgeGraph.from_dict` (hashes, endpoints,
versões, publicação), de modo que adulteração no arquivo é detectada na leitura.
"""

import sqlite3
from pathlib import Path
from typing import Any

from biogen.kg import KnowledgeGraph

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entity (id TEXT PRIMARY KEY, type TEXT NOT NULL, label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidence (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL, locator TEXT NOT NULL,
  excerpt TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS edge (
  id TEXT PRIMARY KEY, subject TEXT NOT NULL REFERENCES entity(id),
  predicate TEXT NOT NULL, object TEXT NOT NULL REFERENCES entity(id),
  status TEXT NOT NULL, version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS edge_support (
  edge_id TEXT NOT NULL REFERENCES edge(id), evidence_id TEXT NOT NULL REFERENCES evidence(id),
  PRIMARY KEY (edge_id, evidence_id)
);
CREATE TABLE IF NOT EXISTS history (
  seq INTEGER PRIMARY KEY, edge_id TEXT NOT NULL, version INTEGER NOT NULL,
  status TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS published (edge_id TEXT PRIMARY KEY REFERENCES edge(id));
"""
_FK_ON = "PRAGMA foreign_keys = ON"
_INS_META = "INSERT INTO meta VALUES (?, ?)"
_INS_ENTITY = "INSERT INTO entity VALUES (?, ?, ?)"
_INS_EVIDENCE = "INSERT INTO evidence VALUES (?, ?, ?, ?, ?)"
_INS_EDGE = "INSERT INTO edge VALUES (?, ?, ?, ?, ?, ?)"
_INS_SUPPORT = "INSERT INTO edge_support VALUES (?, ?)"
_INS_HISTORY = "INSERT INTO history VALUES (?, ?, ?, ?, ?)"
_INS_PUBLISHED = "INSERT INTO published VALUES (?)"
_SEL_SUPPORT = "SELECT edge_id, evidence_id FROM edge_support"
_SEL_ENTITY = "SELECT id, type, label FROM entity ORDER BY id"
_SEL_EVIDENCE = "SELECT id, source_id, locator, excerpt, sha256 FROM evidence ORDER BY id"
_SEL_EDGE = "SELECT id, subject, predicate, object, status, version FROM edge ORDER BY id"
_SEL_HISTORY = "SELECT edge_id, version, status, reason FROM history ORDER BY seq"
_SEL_PUBLISHED = "SELECT edge_id FROM published ORDER BY 1"
_SEL_META = "SELECT key, value FROM meta ORDER BY key"
_CLEAR = (  # SQL literal (sem montagem dinâmica; bandit B608); ordem respeita as FKs
    "DELETE FROM published",
    "DELETE FROM history",
    "DELETE FROM edge_support",
    "DELETE FROM edge",
    "DELETE FROM evidence",
    "DELETE FROM entity",
    "DELETE FROM meta",
)


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute(_FK_ON)
    conn.executescript(SCHEMA)
    return conn


def save(g: KnowledgeGraph, path: Path, meta: dict[str, str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    d = g.to_dict()
    conn = _connect(path)
    try:
        with conn:  # transação única: tudo ou nada
            for stmt in _CLEAR:
                conn.execute(stmt)
            conn.executemany(_INS_META, sorted((meta or {}).items()))
            conn.executemany(
                _INS_ENTITY,
                [(n["id"], n["type"], n["label"]) for n in d["entities"]],
            )
            conn.executemany(
                _INS_EVIDENCE,
                [
                    (e["id"], e["source_id"], e["locator"], e["excerpt"], e["sha256"])
                    for e in d["evidence"]
                ],
            )
            conn.executemany(
                _INS_EDGE,
                [
                    (e["id"], e["subject"], e["predicate"], e["object"], e["status"], e["version"])
                    for e in d["edges"]
                ],
            )
            conn.executemany(
                _INS_SUPPORT,
                [(e["id"], s) for e in d["edges"] for s in e["support"]],
            )
            conn.executemany(
                _INS_HISTORY,
                [
                    (i, h["edge_id"], h["version"], h["status"], h["reason"])
                    for i, h in enumerate(d["history"])
                ],
            )
            conn.executemany(_INS_PUBLISHED, [(p,) for p in d["published"]])
    finally:
        conn.close()


def load(path: Path) -> KnowledgeGraph:
    if not path.exists():
        raise FileNotFoundError(f"grafo inexistente: {path} (rode `biogen kg build`)")
    conn = _connect(path)
    try:
        support: dict[str, list[str]] = {}
        for edge_id, ev in conn.execute(_SEL_SUPPORT):
            support.setdefault(edge_id, []).append(ev)
        data: dict[str, Any] = {
            "entities": [
                {"id": i, "type": t, "label": lb} for i, t, lb in conn.execute(_SEL_ENTITY)
            ],
            "evidence": [
                {"id": i, "source_id": s, "locator": lo, "excerpt": x, "sha256": h}
                for i, s, lo, x, h in conn.execute(_SEL_EVIDENCE)
            ],
            "edges": [
                {
                    "id": i,
                    "subject": su,
                    "predicate": p,
                    "object": o,
                    "support": sorted(support.get(i, [])),
                    "status": st,
                    "version": v,
                }
                for i, su, p, o, st, v in conn.execute(_SEL_EDGE)
            ],
            "history": [
                {"edge_id": e, "version": v, "status": st, "reason": r}
                for e, v, st, r in conn.execute(_SEL_HISTORY)
            ],
            "published": [p for (p,) in conn.execute(_SEL_PUBLISHED)],
        }
    finally:
        conn.close()
    return KnowledgeGraph.from_dict(data)


def read_meta(path: Path) -> dict[str, str]:
    conn = _connect(path)
    try:
        return dict(conn.execute(_SEL_META).fetchall())
    finally:
        conn.close()
