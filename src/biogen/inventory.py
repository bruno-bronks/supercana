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
from biogen.datasets import Manifest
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
    # Produção de colmos (TCH): massa fresca por colheita (Sprint 13; ADR-0025; INV-72).
    "trait:cane-yield": frozenset({"t/ha"}),
}
BASES = frozenset({"dry", "fresh"})
CANE_YIELD = "trait:cane-yield"
MAX_TEXT = 2000
# Esquema de observação v2 (Sprint 12; ADR-0024; INV-67, INV-68): classe do método analítico
# e tecido medido. Vocabulário v1 aprovado pelo responsável em 2026-12-28; v2 (produção de
# colmos e fibra industrial) aprovado em 2026-12-29 (ADR-0025).
_BIOMASS = frozenset({"trait:biomass"})
_CANE = frozenset({CANE_YIELD})
_FIBER = frozenset({"trait:fiber"})
_COMPOSITION = frozenset({"trait:fiber", "trait:cellulose", "trait:hemicellulose", "trait:lignin"})
METHOD_CLASSES: dict[str, frozenset[str]] = {
    "plot-harvest": _BIOMASS,
    "component-sum": _BIOMASS,
    "model-estimate": _BIOMASS | _CANE,
    "plot-weighing": _CANE,
    "two-stage-acid": _COMPOSITION,
    "detergent": _COMPOSITION,
    "nir-prediction": _COMPOSITION,
    "press-method": _FIBER,
    "direct-wash": _FIBER,
    "other": _BIOMASS | _CANE | _COMPOSITION,
}
TISSUES = frozenset({"aboveground", "stalk", "leaf", "other"})
# Tecidos permitidos por característica; ausente = qualquer tecido do vocabulário.
TRAIT_TISSUES: dict[str, frozenset[str]] = {CANE_YIELD: frozenset({"stalk"})}
CANE_FRESH_ONLY = "produção de colmos só em base fresca"
CLASSIFICATION_FIELDS = ("method_class", "tissue")
HUMAN_REVIEWER = "humano"


def classification_problems(
    trait: str, method_class: object, tissue: object
) -> list[tuple[str, str]]:
    """Problemas de classe do método e tecido já preenchidos (INV-67)."""
    out = []
    if not isinstance(method_class, str) or method_class not in METHOD_CLASSES:
        out.append(("method_class", "opção inválida"))
    elif trait not in METHOD_CLASSES[method_class]:
        out.append(("method_class", f"não vale para {trait}"))
    if not isinstance(tissue, str) or tissue not in TISSUES:
        out.append(("tissue", "opção inválida"))
    elif tissue not in TRAIT_TISSUES.get(trait, TISSUES):  # INV-72
        out.append(("tissue", f"não vale para {trait}"))
    return out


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
CREATE TABLE IF NOT EXISTS source (
  raw_sha256 TEXT PRIMARY KEY, publication TEXT NOT NULL, doi TEXT NOT NULL,
  pmcid TEXT NOT NULL, license TEXT NOT NULL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dataset (
  id TEXT PRIMARY KEY, license TEXT NOT NULL, manifest_sha256 TEXT NOT NULL,
  files TEXT NOT NULL, registered_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS marker_panel (
  id INTEGER PRIMARY KEY, dataset TEXT NOT NULL, file TEXT NOT NULL, reference TEXT NOT NULL,
  reference_version TEXT NOT NULL, ploidy INTEGER NOT NULL, markers INTEGER NOT NULL,
  clones INTEGER NOT NULL, matrix_sha256 TEXT NOT NULL, mapping_sha256 TEXT NOT NULL,
  qc_version TEXT NOT NULL, imported_at TEXT NOT NULL,
  UNIQUE (mapping_sha256, matrix_sha256));
CREATE TABLE IF NOT EXISTS marker_clone (
  panel_id INTEGER NOT NULL REFERENCES marker_panel(id), cultivar_key TEXT NOT NULL,
  sample TEXT NOT NULL, missing REAL NOT NULL, PRIMARY KEY (panel_id, cultivar_key));
CREATE TABLE IF NOT EXISTS identity_link (
  source TEXT NOT NULL, cultivar_key TEXT NOT NULL, matrix_sha256 TEXT NOT NULL,
  sample TEXT NOT NULL, evidence_kind TEXT NOT NULL, evidence_ref TEXT NOT NULL,
  excerpt TEXT NOT NULL, locator TEXT NOT NULL, reviewer TEXT NOT NULL, decided TEXT NOT NULL,
  content_sha256 TEXT NOT NULL, linked_at TEXT NOT NULL,
  PRIMARY KEY (source, cultivar_key, matrix_sha256));
"""
# Colunas da curadoria (Sprint 10; INV-56, INV-60). Opcionais: observação v1 fica com NULL.
CONTEXT_COLUMNS = (
    ("cycle", "INTEGER"),
    ("age_months", "REAL"),
    ("irrigation", "TEXT"),
    ("site", "TEXT"),
    ("year", "INTEGER"),
    ("replicates", "INTEGER"),
    ("trial", "TEXT"),
)
CURATION_COLUMNS = (
    *CONTEXT_COLUMNS,
    ("unit_excerpt", "TEXT"),
    ("context_excerpt", "TEXT"),
    ("header_excerpt", "TEXT"),  # ADR-0020: cabeçalho de tabela transposta; opcional
    ("source_sha256", "TEXT"),
    ("drafted_by", "TEXT"),
    ("method_class", "TEXT"),  # ADR-0024: fora do hash de conteúdo
    ("tissue", "TEXT"),
)
# review_scope (ADR-0026): NULL = revisão linha a linha; "mapping" = conjunto aberto revisado
# por mapeamento de colunas e amostra. Fora do hash de conteúdo, como o revisor.
REVIEW_COLUMNS = (("reviewer", "TEXT"), ("reviewed_at", "TEXT"), ("review_scope", "TEXT"))
DATASET_DRAFTER = "dataset"
MAPPING_SCOPE = "mapping"
REVIEW_SCOPES = frozenset({MAPPING_SCOPE})
DATASET_PREFIX = "dataset:doi:"
CURATION_FIELDS = tuple(name for name, _ in CURATION_COLUMNS)
_EXTRA = tuple(name for name, _ in (*CURATION_COLUMNS, *REVIEW_COLUMNS))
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
# Só nomes de coluna constantes deste módulo; valores sempre por parâmetro (?).
_SELECT_OBS = (
    "SELECT cultivar, trait, value, unit, basis, environment, method, publication, locator, "  # noqa: S608  # nosec B608
    f"excerpt, cultivar_key, excerpt_sha256, {', '.join(_EXTRA)} FROM observation ORDER BY id"
)
_INSERT_CURATED = (
    "INSERT OR IGNORE INTO observation (cultivar, trait, value, unit, basis, environment, "  # noqa: S608
    "method, publication, locator, excerpt, cultivar_key, excerpt_sha256, content_sha256, "
    f"{', '.join(_EXTRA)}) VALUES ({', '.join('?' * (13 + len(_EXTRA)))})"
)


class InventoryError(ValueError):
    pass


def _scope_problem(o: "Observation", extra: Mapping[str, object], scope: str | None) -> str:
    """Revisão por mapeamento só para linha de conjunto aberto, e vice-versa (ADR-0026)."""
    from_dataset = extra["drafted_by"] == DATASET_DRAFTER
    if scope is None:
        return "drafted_by dataset exige revisão por mapeamento" if from_dataset else ""
    if not from_dataset:
        return "revisão por mapeamento exige drafted_by dataset"
    if not o.publication.startswith(DATASET_PREFIX):
        return "revisão por mapeamento exige conjunto"
    return ""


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


# Campos de curadoria criados depois da primeira gravação: entram no hash só quando
# preenchidos, para que observações já gravadas mantenham o hash (INV-61).
_HASH_IF_SET = frozenset({"header_excerpt"})
# Classificação descreve a medida, não a muda: nunca entra no hash (INV-69, ADR-0024).
_NOT_HASHED = frozenset(CLASSIFICATION_FIELDS)


def curated_sha(o: Observation, extra: Mapping[str, object]) -> str:
    """Hash de conteúdo da observação curada: campos v1 + curadoria, sem revisor nem data."""
    kept = {
        f: extra[f]
        for f in CURATION_FIELDS
        if f not in _NOT_HASHED and (f not in _HASH_IF_SET or extra[f] is not None)
    }
    return _sha(_canonical({**asdict(o), **kept}))


@dataclass(frozen=True, slots=True)
class Classification:
    """Decisão humana que classifica medidas gravadas antes da v2 (INV-69)."""

    publication: str
    method: str  # texto exato do campo `method` gravado
    method_class: str
    tissue: str
    reviewer: str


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
    if o.trait == CANE_YIELD and o.basis != "fresh":  # INV-72
        raise InventoryError(CANE_FRESH_ONLY)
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
            have = {r[1] for r in self.conn.execute("PRAGMA table_info(observation)")}
            for name, kind in (*CURATION_COLUMNS, *REVIEW_COLUMNS):
                if name not in have:  # migração aditiva: nomes e tipos são constantes do módulo
                    self.conn.execute(f"ALTER TABLE observation ADD COLUMN {name} {kind}")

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

    def add_curated(
        self,
        batch: Iterable[tuple[Observation, Mapping[str, object]]],
        publications: set[str],
        traits: set[str],
        reviewer: str,
        review_scope: str | None = None,
    ) -> int:
        """Grava observações curadas e confirmadas (INV-56); o lote é atômico.

        A conferência dos trechos com a fonte é de `curation.check`; aqui só as regras v1,
        o conjunto exato de campos extras e o revisor.
        """
        if not reviewer.strip() or len(reviewer) > MAX_TEXT:
            raise InventoryError("revisor ausente")
        if review_scope is not None and review_scope not in REVIEW_SCOPES:
            raise InventoryError("review_scope: opção inválida")
        reviewed_at = self.clock()
        rows = []
        for n, (o, extra) in enumerate(batch, 1):
            try:
                key = _check(o, publications, traits)
            except InventoryError as exc:
                raise InventoryError(f"linha {n}: {exc}") from None
            if set(extra) != set(CURATION_FIELDS):
                raise InventoryError(f"linha {n}: campos de curadoria incompletos")
            for name in CLASSIFICATION_FIELDS:  # INV-68: v1 não se grava mais
                if extra[name] is None:
                    raise InventoryError(f"linha {n}: {name}: ausente (esquema v2)")
            for name, problem in classification_problems(
                o.trait, extra["method_class"], extra["tissue"]
            ):
                raise InventoryError(f"linha {n}: {name}: {problem}")
            if problem := _scope_problem(o, extra, review_scope):
                raise InventoryError(f"linha {n}: {problem}")
            data = {**asdict(o), **{f: extra[f] for f in CURATION_FIELDS}}
            rows.append(
                (
                    *(data[f] for f in _OBS_FIELDS),
                    key,
                    _sha(o.excerpt),
                    curated_sha(o, extra),
                    *(data[f] for f in CURATION_FIELDS),
                    reviewer,
                    reviewed_at,
                    review_scope,
                )
            )
        inserted = 0
        with self.conn:
            for row in rows:
                inserted += self.conn.execute(_INSERT_CURATED, row).rowcount
        return inserted

    def classify(self, entries: Iterable[Classification]) -> int:
        """Preenche classe e tecido só onde são nulos (INV-69); lote atômico.

        Casa por publicação e texto exato do método. Recusa revisor não humano, valor fora do
        vocabulário, classe incompatível com a característica e entrada que não casa nada.
        Valor, trecho, hash e revisor da medida não mudam. Devolve quantas linhas mudaram.
        """
        checked = []
        for n, e in enumerate(entries, 1):
            if e.reviewer != HUMAN_REVIEWER:
                raise InventoryError(f"entrada {n}: exige revisor humano")
            matched = [
                str(r[0])
                for r in self.conn.execute(
                    "SELECT DISTINCT trait FROM observation WHERE publication = ? AND method = ?",
                    (e.publication, e.method),
                )
            ]
            if not matched:
                raise InventoryError(f"entrada {n}: nenhum registro com essa publicação e método")
            for trait in sorted(matched):
                for name, problem in classification_problems(trait, e.method_class, e.tissue):
                    raise InventoryError(f"entrada {n}: {name}: {problem}")
            checked.append(e)
        updated = 0
        with self.conn:
            for e in checked:
                updated += self.conn.execute(
                    "UPDATE observation SET method_class = COALESCE(method_class, ?), "
                    "tissue = COALESCE(tissue, ?) WHERE publication = ? AND method = ? "
                    "AND (method_class IS NULL OR tissue IS NULL)",
                    (e.method_class, e.tissue, e.publication, e.method),
                ).rowcount
        return updated

    def register_dataset(self, m: Manifest, manifest_sha256: str) -> bool:
        """Registra o conjunto (INV-73); devolve se era novo. Imutável: o mesmo id com outro
        manifesto é recusado, nunca sobrescrito."""
        old = self.conn.execute(
            "SELECT manifest_sha256 FROM dataset WHERE id = ?", (m.id,)
        ).fetchone()
        if old is not None:
            if old[0] != manifest_sha256:
                raise InventoryError(f"{m.id}: já registrado com outro manifesto")
            return False
        files = [
            {"name": f.name, "role": f.role, "sha256": f.sha256, "size": f.size, "url": f.url,
             "md5": f.md5}
            for f in m.files
        ]  # fmt: skip
        with self.conn:
            self.conn.execute(
                "INSERT INTO dataset (id, license, manifest_sha256, files, registered_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (m.id, m.license, manifest_sha256, json.dumps(files), self.clock()),
            )
        return True

    def dataset_ids(self) -> set[str]:
        return {str(r[0]) for r in self.conn.execute("SELECT id FROM dataset")}

    def datasets(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, license, manifest_sha256, files, registered_at FROM dataset ORDER BY id"
        ).fetchall()
        return [{**dict(r), "files": json.loads(r["files"])} for r in rows]

    def add_marker_panel(
        self, panel: dict[str, Any], clones: list[tuple[str, str, float]]
    ) -> tuple[int, bool]:
        """Grava o painel e seus clones numa transação (INV-82); devolve (id, se era novo).
        O mesmo mapeamento com a mesma matriz reaproveita o painel; nunca sobrescreve."""
        old = self.conn.execute(
            "SELECT id FROM marker_panel WHERE mapping_sha256 = ? AND matrix_sha256 = ?",
            (panel["mapping_sha256"], panel["matrix_sha256"]),
        ).fetchone()
        if old is not None:
            return int(old[0]), False
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO marker_panel (dataset, file, reference, reference_version, ploidy, "
                "markers, clones, matrix_sha256, mapping_sha256, qc_version, imported_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (panel["dataset"], panel["file"], panel["reference"], panel["reference_version"],
                 panel["ploidy"], panel["markers"], panel["clones"], panel["matrix_sha256"],
                 panel["mapping_sha256"], panel["qc_version"], self.clock()),
            )  # fmt: skip
            panel_id = int(cur.lastrowid or 0)
            self.conn.executemany(
                "INSERT INTO marker_clone (panel_id, cultivar_key, sample, missing) "
                "VALUES (?, ?, ?, ?)",
                [(panel_id, key, sample, missing) for key, sample, missing in clones],
            )
        return panel_id, True

    def marker_panels(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM marker_panel ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def marker_clones(self, panel_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT cultivar_key, sample, missing FROM marker_clone WHERE panel_id = ? "
            "ORDER BY cultivar_key",
            (panel_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def add_identity_links(self, rows: list[dict[str, Any]]) -> int:
        """Grava vínculos de identidade numa transação (INV-82); devolve quantos eram novos.
        O mesmo vínculo é ignorado; a mesma chave com outro conteúdo recusa o lote inteiro."""
        new = []
        for r in rows:
            old = self.conn.execute(
                "SELECT content_sha256 FROM identity_link WHERE source = ? AND cultivar_key = ? "
                "AND matrix_sha256 = ?",
                (r["source"], r["cultivar_key"], r["matrix_sha256"]),
            ).fetchone()
            if old is None:
                new.append(r)
            elif old[0] != r["content_sha256"]:
                raise InventoryError(
                    f"{r['source']} {r['cultivar_key']}: vínculo já existe com outro conteúdo"
                )
        now = self.clock()
        with self.conn:
            self.conn.executemany(
                "INSERT INTO identity_link (source, cultivar_key, matrix_sha256, sample, "
                "evidence_kind, evidence_ref, excerpt, locator, reviewer, decided, "
                "content_sha256, linked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(r["source"], r["cultivar_key"], r["matrix_sha256"], r["sample"],
                  r["evidence_kind"], r["evidence_ref"], r["excerpt"], r["locator"],
                  r["reviewer"], r["decided"], r["content_sha256"], now) for r in new],
            )  # fmt: skip
        return len(new)

    def identity_links(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM identity_link ORDER BY source, cultivar_key, matrix_sha256"
        ).fetchall()
        return [dict(r) for r in rows]

    def content_hashes(self) -> set[str]:
        return {str(r[0]) for r in self.conn.execute("SELECT content_sha256 FROM observation")}

    def add_source(
        self, raw_sha256: str, *, publication: str, doi: str, pmcid: str, license: str
    ) -> bool:
        """Registra o texto completo guardado na camada bruta; devolve se era novo."""
        with self.conn:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO source (raw_sha256, publication, doi, pmcid, license, "
                "fetched_at) VALUES (?, ?, ?, ?, ?, ?)",
                (raw_sha256, publication, doi, pmcid, license, self.clock()),
            )
        return cur.rowcount == 1

    def sources(self) -> dict[str, dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT raw_sha256, publication, doi, pmcid, license, fetched_at FROM source "
            "ORDER BY raw_sha256"
        ).fetchall()
        return {r["raw_sha256"]: dict(r) for r in rows}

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
