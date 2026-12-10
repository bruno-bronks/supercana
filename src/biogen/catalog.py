"""Catálogo bibliográfico em SQLite (ADR-0001) com deduplicação e proveniência.

INV-12: doi, pmid e openalex_id únicos (UNIQUE no banco + lógica de merge).
INV-14: reingerir os mesmos registros não altera `publication` (avistamentos vão para
`sighting`). INV-16: conflitos e inválidos vão para `quarantine`, nunca para o catálogo.
Somente consultas parametrizadas.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from biogen import __version__
from biogen.ingest.identifiers import title_key
from biogen.ingest.openalex import PublicationRecord, QuarantinedRecord

Outcome = Literal["inserted", "duplicate", "conflict"]
MAX_PAYLOAD = 2000

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS ingest_run (
  id INTEGER PRIMARY KEY,
  adapter TEXT NOT NULL,
  query TEXT NOT NULL,
  raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
  code_version TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed'))
);
CREATE TABLE IF NOT EXISTS publication (
  id INTEGER PRIMARY KEY,
  openalex_id TEXT NOT NULL UNIQUE,
  doi TEXT UNIQUE,
  pmid TEXT UNIQUE,
  title TEXT NOT NULL,
  title_key TEXT NOT NULL,
  year INTEGER,
  venue TEXT,
  work_type TEXT,
  content_license TEXT,
  license_status TEXT NOT NULL CHECK (license_status IN ('open', 'other', 'unknown')),
  is_oa INTEGER,
  metadata_license TEXT NOT NULL,
  source TEXT NOT NULL,
  source_url TEXT NOT NULL,
  raw_sha256 TEXT NOT NULL,
  first_run_id INTEGER NOT NULL REFERENCES ingest_run(id)
);
CREATE INDEX IF NOT EXISTS ix_publication_title ON publication(title_key, year);
CREATE TABLE IF NOT EXISTS publication_alias (
  openalex_id TEXT PRIMARY KEY,
  publication_id INTEGER NOT NULL REFERENCES publication(id)
);
CREATE TABLE IF NOT EXISTS sighting (
  run_id INTEGER NOT NULL REFERENCES ingest_run(id),
  publication_id INTEGER NOT NULL REFERENCES publication(id),
  PRIMARY KEY (run_id, publication_id)
);
CREATE TABLE IF NOT EXISTS quarantine (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES ingest_run(id),
  reason TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""

PUB_COLUMNS = (
    "id",
    "openalex_id",
    "doi",
    "pmid",
    "title",
    "title_key",
    "year",
    "venue",
    "work_type",
    "content_license",
    "license_status",
    "is_oa",
    "metadata_license",
    "source",
    "source_url",
    "raw_sha256",
    "first_run_id",
)

# SQL literal (sem montagem dinâmica): bandit B608 e defesa em profundidade.
_DUMP_SQL = (
    "SELECT id, openalex_id, doi, pmid, title, title_key, year, venue, work_type,"
    " content_license, license_status, is_oa, metadata_license, source, source_url,"
    " raw_sha256, first_run_id FROM publication ORDER BY id"
)
_FIND_SQL = {
    "doi": "SELECT * FROM publication WHERE doi = ?",
    "pmid": "SELECT * FROM publication WHERE pmid = ?",
    "openalex_id": "SELECT * FROM publication WHERE openalex_id = ?",
}


def _now() -> str:
    return datetime.now(UTC).isoformat()


class Catalog:
    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Catalog":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # --- execuções -------------------------------------------------------------
    def start_run(self, adapter: str, query: str, *, raw_sha256: str) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO ingest_run (adapter, query, raw_sha256, code_version, started_at,"
                " status) VALUES (?, ?, ?, ?, ?, 'running')",
                (adapter, query, raw_sha256, __version__, _now()),
            )
        return int(cur.lastrowid or 0)

    def finish_run(self, run_id: int, status: Literal["completed", "failed"]) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE ingest_run SET status = ?, finished_at = ? WHERE id = ?",
                (status, _now(), run_id),
            )

    # --- deduplicação ----------------------------------------------------------
    def _candidates(self, r: PublicationRecord) -> set[int]:
        """Linhas apontadas por QUALQUER identificador do registro (DOI, PMID, OpenAlex
        principal ou alias). Mais de uma linha = o registro liga obras distintas."""
        ids: set[int] = set()
        for sql, val in (
            ("SELECT id FROM publication WHERE doi = ?", r.doi),
            ("SELECT id FROM publication WHERE pmid = ?", r.pmid),
            ("SELECT id FROM publication WHERE openalex_id = ?", r.openalex_id),
            ("SELECT publication_id FROM publication_alias WHERE openalex_id = ?", r.openalex_id),
        ):
            if val is not None:
                ids.update(int(row[0]) for row in self.conn.execute(sql, (val,)))
        return ids

    def _match(self, r: PublicationRecord) -> sqlite3.Row | None:
        ids = self._candidates(r)
        if len(ids) > 1:
            raise sqlite3.IntegrityError("identificadores apontam para publicações distintas")
        if ids:
            row = self.conn.execute(
                "SELECT * FROM publication WHERE id = ?", (ids.pop(),)
            ).fetchone()
            return row  # type: ignore[no-any-return]
        if r.doi is None and r.pmid is None:
            # Ano ausente (no registro ou na linha) é compatível com qualquer ano; a escolha
            # é determinística (menor id). Como o merge só troca NULL por valor, a linha
            # escolhida na 1ª passada continua sendo a escolhida depois (INV-14).
            row = self.conn.execute(
                "SELECT * FROM publication WHERE title_key = ?"
                " AND (year IS ? OR year IS NULL OR ? IS NULL) ORDER BY id LIMIT 1",
                (title_key(r.title), r.year, r.year),
            ).fetchone()
            return row  # type: ignore[no-any-return]
        return None

    def upsert(self, r: PublicationRecord, run_id: int) -> Outcome:
        try:
            with self.conn:
                row = self._match(r)
                if row is None:
                    pub_id = self._insert(r, run_id)
                    outcome: Outcome = "inserted"
                else:
                    for col in ("doi", "pmid"):
                        mine = getattr(r, col)
                        if mine is not None and row[col] is not None and row[col] != mine:
                            raise sqlite3.IntegrityError(f"{col} divergente")
                    self._merge(int(row["id"]), r)
                    pub_id, outcome = int(row["id"]), "duplicate"
                    if r.openalex_id != row["openalex_id"]:
                        # Obra duplicada na própria OpenAlex: o ID absorvido vira alias,
                        # senão um registro futuro com esse ID criaria outra linha.
                        self.conn.execute(
                            "INSERT OR IGNORE INTO publication_alias (openalex_id,"
                            " publication_id) VALUES (?, ?)",
                            (r.openalex_id, pub_id),
                        )
                self.conn.execute(
                    "INSERT OR IGNORE INTO sighting (run_id, publication_id) VALUES (?, ?)",
                    (run_id, pub_id),
                )
        except sqlite3.IntegrityError as exc:
            self.quarantine(
                run_id,
                QuarantinedRecord(
                    f"conflito de identificador: {exc}",
                    {"openalex_id": r.openalex_id, "doi": r.doi, "pmid": r.pmid},
                ),
            )
            return "conflict"
        return outcome

    def _insert(self, r: PublicationRecord, run_id: int) -> int:
        raw = self.conn.execute(
            "SELECT raw_sha256 FROM ingest_run WHERE id = ?", (run_id,)
        ).fetchone()
        cur = self.conn.execute(
            "INSERT INTO publication (openalex_id, doi, pmid, title, title_key, year, venue,"
            " work_type, content_license, license_status, is_oa, metadata_license, source,"
            " source_url, raw_sha256, first_run_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r.openalex_id,
                r.doi,
                r.pmid,
                r.title,
                title_key(r.title),
                r.year,
                r.venue,
                r.work_type,
                r.content_license,
                r.license_status,
                None if r.is_oa is None else int(r.is_oa),
                r.metadata_license,
                r.source,
                r.source_url,
                raw["raw_sha256"],
                run_id,
            ),
        )
        return int(cur.lastrowid or 0)

    def _merge(self, pub_id: int, r: PublicationRecord) -> None:
        """Preenche apenas campos nulos; nunca sobrescreve valor existente."""
        self.conn.execute(
            "UPDATE publication SET doi = COALESCE(doi, ?), pmid = COALESCE(pmid, ?),"
            " year = COALESCE(year, ?), venue = COALESCE(venue, ?),"
            " work_type = COALESCE(work_type, ?),"
            " license_status = CASE WHEN content_license IS NULL AND ? IS NOT NULL"
            "   THEN ? ELSE license_status END,"
            " content_license = COALESCE(content_license, ?),"
            " is_oa = COALESCE(is_oa, ?) WHERE id = ?",
            (
                r.doi,
                r.pmid,
                r.year,
                r.venue,
                r.work_type,
                r.content_license,
                r.license_status,
                r.content_license,
                None if r.is_oa is None else int(r.is_oa),
                pub_id,
            ),
        )

    # --- quarentena e consultas ------------------------------------------------
    def quarantine(self, run_id: int, q: QuarantinedRecord) -> None:
        payload = json.dumps(q.payload, ensure_ascii=False, sort_keys=True, default=str)
        with self.conn:
            self.conn.execute(
                "INSERT INTO quarantine (run_id, reason, payload, created_at) VALUES (?,?,?,?)",
                (run_id, q.reason, payload[:MAX_PAYLOAD], _now()),
            )

    def find(
        self, *, doi: str | None = None, pmid: str | None = None, openalex_id: str | None = None
    ) -> dict[str, Any] | None:
        keys = {
            k: v
            for k, v in (("doi", doi), ("pmid", pmid), ("openalex_id", openalex_id))
            if v is not None
        }
        if len(keys) != 1:
            raise ValueError("informe exatamente uma chave")
        ((col, val),) = keys.items()
        row = self.conn.execute(_FIND_SQL[col], (val,)).fetchone()
        return dict(row) if row else None

    def dump(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(_DUMP_SQL)
        return [dict(r) for r in rows]

    def dump_aliases(self) -> list[tuple[str, int]]:
        rows = self.conn.execute(
            "SELECT openalex_id, publication_id FROM publication_alias ORDER BY openalex_id"
        )
        return [(str(r[0]), int(r[1])) for r in rows]

    def quarantined(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM quarantine ORDER BY id")]

    def stats(self) -> dict[str, int]:
        one = self.conn.execute
        return {
            "publications": int(one("SELECT COUNT(*) FROM publication").fetchone()[0]),
            "quarantined": int(one("SELECT COUNT(*) FROM quarantine").fetchone()[0]),
            "runs": int(one("SELECT COUNT(*) FROM ingest_run").fetchone()[0]),
        }
