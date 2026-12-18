"""Inventário genômico e fenotípico em SQLite (spec da Sprint 4; INV-29, INV-31).

Registros ENA são só metadados e são regravados de forma idempotente. Observações
fenotípicas entram só por curadoria, com publicação do catálogo, trecho com SHA-256,
característica do léxico, unidade permitida e base de massa explícita. O lote é atômico.
"""

import hashlib
import json
import math
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any

from biogen.cultivar import CultivarClass, classify
from biogen.ingest.ena import EnaRecord
from biogen.ingest.openalex import QuarantinedRecord
from biogen.jsonl import lines as jsonl_lines

COMPOSITION_UNITS = frozenset({"%", "g/kg"})
UNITS: dict[str, frozenset[str]] = {
    "trait:biomass": frozenset({"t/ha", "t/ha/yr"}),
    "trait:fiber": COMPOSITION_UNITS,
    "trait:cellulose": COMPOSITION_UNITS,
    "trait:hemicellulose": COMPOSITION_UNITS,
    "trait:lignin": COMPOSITION_UNITS,
    "trait:sucrose": COMPOSITION_UNITS,
}
BASES = frozenset({"dry", "fresh"})
MAX_TEXT = 2000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS harvest (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, url TEXT NOT NULL, raw_sha256 TEXT NOT NULL,
  started_at TEXT NOT NULL, status TEXT NOT NULL, counts TEXT);
CREATE TABLE IF NOT EXISTS record (
  kind TEXT NOT NULL, accession TEXT NOT NULL, tax_id INTEGER NOT NULL, scientific_name TEXT,
  cultivar_class TEXT NOT NULL, cultivar_key TEXT, cultivar_raw TEXT NOT NULL,
  cultivar_origin TEXT NOT NULL, study TEXT, sample TEXT, strategy TEXT,
  fields TEXT NOT NULL, content_sha256 TEXT NOT NULL, harvest_id INTEGER NOT NULL,
  PRIMARY KEY (kind, accession));
CREATE TABLE IF NOT EXISTS quarantine (
  id INTEGER PRIMARY KEY, harvest_id INTEGER NOT NULL, reason TEXT NOT NULL,
  payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS observation (
  id INTEGER PRIMARY KEY, cultivar TEXT NOT NULL, cultivar_key TEXT NOT NULL,
  trait TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL, basis TEXT NOT NULL,
  environment TEXT NOT NULL, method TEXT NOT NULL, publication TEXT NOT NULL,
  locator TEXT NOT NULL, excerpt TEXT NOT NULL, excerpt_sha256 TEXT NOT NULL,
  content_sha256 TEXT NOT NULL UNIQUE);
"""
_UPSERT = (
    "INSERT INTO record (kind, accession, tax_id, scientific_name, cultivar_class, "
    "cultivar_key, cultivar_raw, cultivar_origin, study, sample, strategy, fields, "
    "content_sha256, harvest_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
    "ON CONFLICT(kind, accession) DO UPDATE SET tax_id=excluded.tax_id, "
    "scientific_name=excluded.scientific_name, cultivar_class=excluded.cultivar_class, "
    "cultivar_key=excluded.cultivar_key, cultivar_raw=excluded.cultivar_raw, "
    "cultivar_origin=excluded.cultivar_origin, study=excluded.study, sample=excluded.sample, "
    "strategy=excluded.strategy, fields=excluded.fields, "
    "content_sha256=excluded.content_sha256, harvest_id=excluded.harvest_id"
)
_SELECT_RECORDS = (
    "SELECT kind, accession, tax_id, scientific_name, cultivar_class, cultivar_key, "
    "cultivar_raw, cultivar_origin, study, sample, strategy, fields, harvest_id FROM record "
    "WHERE (? IS NULL OR kind = ?) ORDER BY kind, accession"
)
_INSERT_OBS = (
    "INSERT OR IGNORE INTO observation (cultivar, trait, value, unit, basis, environment, "
    "method, publication, locator, excerpt, cultivar_key, excerpt_sha256, content_sha256) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)"
)
_SELECT_OBS = (
    "SELECT cultivar, trait, value, unit, basis, environment, method, publication, locator, "
    "excerpt, cultivar_key, excerpt_sha256 FROM observation ORDER BY id"
)


class InventoryError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Observation:
    cultivar: str
    trait: str
    value: float
    unit: str
    basis: str
    environment: str
    method: str
    publication: str
    locator: str
    excerpt: str


_OBS_FIELDS = tuple(f.name for f in fields(Observation))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _check(o: Observation, publications: set[str], traits: set[str]) -> str:
    """Valida uma observação (INV-31) e devolve a chave da cultivar."""
    cls, key = classify(o.cultivar)
    if cls is not CultivarClass.NAMED or key is None:
        raise InventoryError(f"cultivar não identificada: {cls.value}")
    if o.trait not in traits or o.trait not in UNITS:
        raise InventoryError("característica fora do léxico")
    if isinstance(o.value, bool) or not isinstance(o.value, (int, float)):
        raise InventoryError("valor não numérico")
    if not math.isfinite(o.value):
        raise InventoryError("valor não finito")
    if o.unit not in UNITS[o.trait]:
        raise InventoryError(f"unidade não permitida para {o.trait}")
    if o.basis not in BASES:
        raise InventoryError("base deve ser dry ou fresh")
    if o.publication not in publications:
        raise InventoryError("publicação inexistente no catálogo")
    if not o.excerpt.strip():
        raise InventoryError("trecho vazio")
    for name in _OBS_FIELDS:
        value = getattr(o, name)
        if isinstance(value, str) and len(value) > MAX_TEXT:
            raise InventoryError(f"campo excede tamanho: {name}")
    return key


def parse_observations(text: str) -> list[Observation]:
    """JSONL de curadoria → observações (validação de conteúdo em `add_observations`)."""
    out: list[Observation] = []
    for n, line in enumerate(jsonl_lines(text), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise InventoryError(f"linha {n}: JSON inválido") from exc
        if not isinstance(row, dict):
            raise InventoryError(f"linha {n}: registro não é objeto")
        missing = sorted(set(_OBS_FIELDS) - row.keys())
        if missing:
            raise InventoryError(f"linha {n}: campos ausentes: {', '.join(missing)}")
        extra = sorted(row.keys() - set(_OBS_FIELDS))
        if extra:
            raise InventoryError(f"linha {n}: campos desconhecidos: {', '.join(extra)}")
        out.append(Observation(**row))
    return out


def _record_row(rec: EnaRecord, harvest_id: int) -> tuple[object, ...]:
    content = {
        "tax_id": rec.tax_id,
        "scientific_name": rec.scientific_name,
        "cultivar": [
            rec.cultivar.cls.value,
            rec.cultivar.key,
            rec.cultivar.raw,
            rec.cultivar.origin,
        ],
        "study": rec.study,
        "sample": rec.sample,
        "strategy": rec.strategy,
        "fields": rec.fields,
    }
    return (
        rec.kind,
        rec.accession,
        rec.tax_id,
        rec.scientific_name,
        rec.cultivar.cls.value,
        rec.cultivar.key,
        rec.cultivar.raw,
        rec.cultivar.origin,
        rec.study,
        rec.sample,
        rec.strategy,
        _canonical(rec.fields),
        _sha(_canonical(content)),
        harvest_id,
    )


class Inventory:
    def __init__(self, path: Path, clock: Callable[[], str] = _now) -> None:
        self.clock = clock
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript(_SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Inventory":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def start_harvest(self, kind: str, url: str, raw_sha256: str) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO harvest (kind, url, raw_sha256, started_at, status) "
                "VALUES (?, ?, ?, ?, 'running')",
                (kind, url, raw_sha256, self.clock()),
            )
        return int(cur.lastrowid or 0)

    def finish_harvest(self, harvest_id: int, status: str, counts: Mapping[str, int]) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE harvest SET status = ?, counts = ? WHERE id = ?",
                (status, _canonical(dict(counts)), harvest_id),
            )

    def quarantine(self, harvest_id: int, q: QuarantinedRecord) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO quarantine (harvest_id, reason, payload) VALUES (?, ?, ?)",
                (harvest_id, q.reason, _canonical(q.payload)),
            )

    def upsert(self, records: Iterable[EnaRecord], harvest_id: int) -> dict[str, int]:
        counts = {"inserted": 0, "updated": 0, "unchanged": 0}
        with self.conn:
            for rec in records:
                row = _record_row(rec, harvest_id)
                old = self.conn.execute(
                    "SELECT content_sha256 FROM record WHERE kind = ? AND accession = ?",
                    (rec.kind, rec.accession),
                ).fetchone()
                if old is not None and old[0] == row[12]:
                    counts["unchanged"] += 1
                    continue
                self.conn.execute(_UPSERT, row)
                counts["inserted" if old is None else "updated"] += 1
        return counts

    def records(self, kind: str | None = None) -> list[dict[str, Any]]:
        out = []
        for r in self.conn.execute(_SELECT_RECORDS, (kind, kind)).fetchall():
            d = dict(r)
            d["fields"] = json.loads(d["fields"])
            out.append(d)
        return out

    def accessions(self) -> set[tuple[str, str]]:
        """Pares (tipo, accession) sem decodificar os campos JSON (Sprint 8, desempenho)."""
        return {
            (str(k), str(a)) for k, a in self.conn.execute("SELECT kind, accession FROM record")
        }

    def harvests(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, kind, url, raw_sha256, started_at, status, counts FROM harvest ORDER BY id"
        ).fetchall()
        return [{**dict(r), "counts": json.loads(r["counts"] or "{}")} for r in rows]

    def quarantined(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT harvest_id, reason, payload FROM quarantine ORDER BY id"
        ).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def add_observations(
        self, batch: Iterable[Observation], publications: set[str], traits: set[str]
    ) -> int:
        """Valida o lote inteiro antes de gravar (INV-31); devolve quantas eram novas."""
        rows = []
        for n, o in enumerate(batch, 1):
            try:
                key = _check(o, publications, traits)
            except InventoryError as exc:
                raise InventoryError(f"linha {n}: {exc}") from None
            data = asdict(o)
            rows.append(
                (
                    *(data[f] for f in _OBS_FIELDS),
                    key,
                    _sha(o.excerpt),
                    _sha(_canonical(data)),
                )
            )
        inserted = 0
        with self.conn:
            for row in rows:
                inserted += self.conn.execute(_INSERT_OBS, row).rowcount
        return inserted

    def observations(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(_SELECT_OBS).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["verified"] = _sha(d["excerpt"]) == d.pop("excerpt_sha256")
            out.append(d)
        return out

    def stats(self) -> dict[str, Any]:
        by_kind = dict(self.conn.execute("SELECT kind, COUNT(*) FROM record GROUP BY kind"))
        q = int(self.conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0])
        o = int(self.conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0])
        return {"records": by_kind, "quarantined": q, "observations": o}
