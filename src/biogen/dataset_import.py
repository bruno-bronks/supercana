"""Mapeamento, verificação e importação de conjuntos abertos (Sprint 14, etapa 2a; ADR-0027).

Spec docs/specs/open-dataset-import.md, etapas B e C. Sem rede. O mapeamento declara, para um
arquivo de fenótipo registrado, a coluna da cultivar, o contexto (coluna, constante com trecho
da documentação, ou nulo) e uma entrada por característica. A máquina confere cada linha contra
o arquivo registrado (INV-73, INV-74); o humano lê o mapeamento e uma amostra sorteada.

Texto do conjunto (cabeçalho, células, documentação) é dado: nunca vira instrução nem comando.
Só entra no trecho literal. `across-env` (BLUP, BLUE, valor genotípico) é recusado (INV-75);
`plot` entra agregado por clone e ensaio. A importação é atômica e idempotente (INV-76).
"""

import csv
import hashlib
import json
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from biogen import jats
from biogen.baseline_gate import ENERGY, PRIMARY_GROUPS, PROXY, PROXY_GROUPS
from biogen.cultivar import CultivarClass, classify
from biogen.curation import CONTEXT, IRRIGATION, MAX_SHORT, MIN_EXCERPT, SCOPE
from biogen.datasets import DatasetError, DatasetFile, doi_of, read_verified
from biogen.inventory import (
    BASES,
    CANE_FRESH_ONLY,
    CANE_YIELD,
    DATASET_DRAFTER,
    HUMAN_REVIEWER,
    MAPPING_SCOPE,
    MAX_TEXT,
    UNITS,
    Inventory,
    Observation,
    classification_problems,
)
from biogen.kg import EntityType
from biogen.kg_build import LEXICON

VALUE_KINDS = frozenset({"plot", "entry-mean", "across-env"})
DELIMITERS = frozenset({",", ";", "\t"})
SAMPLE_SIZE = 20  # decisão 2 do responsável
MAX_LINES = 1_000_000
MAX_LINE_BYTES = 64 * 1024
MAX_FIELD = MAX_TEXT
MAX_TRAITS = 20
MISSING = frozenset({"", "na", "n/a", "nan", ".", "-", "null", "none"})
FIELDS = frozenset(
    {"dataset", "file", "delimiter", "doc_file", "cultivar_column", "value_kind", "context",
     "traits"}
)  # fmt: skip
TRAIT_FIELDS = frozenset(
    {"column", "trait", "unit", "basis", "tissue", "method_class", "method", "excerpt"}
)
ACROSS_ENV = "parece valor entre ambientes (BLUP/BLUE/valor genotípico); recusado (INV-75)"
_ACROSS = re.compile(
    r"blup|blue|genotypic value|valor genot[ií]pico|across[ -]env|adjusted mean|ls-?mean",
    re.IGNORECASE,
)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_NUMBER_COMMA = re.compile(r"-?\d+(?:[.,]\d+)?")
_INTEGERS = {"cycle": (1, 50), "year": (1900, 2100), "replicates": (1, 1000)}
_UNIT_MAX = {"%": 100.0, "g/kg": 1000.0}
# Conjunto não tem revisão linha a linha: a célula da cultivar precisa parecer código de clone
# (com dígito, até 3 palavras e 40 caracteres). `classify` sozinho aceita qualquer frase.
MAX_CULTIVAR = 40
MAX_CULTIVAR_TOKENS = 3


@dataclass(frozen=True, slots=True)
class Source:
    """Origem de um campo de contexto: coluna do arquivo ou constante com trecho."""

    column: str | None = None
    constant: object = None
    excerpt: str | None = None


@dataclass(frozen=True, slots=True)
class TraitColumn:
    column: str
    trait: str
    unit: str
    basis: str
    tissue: str
    method_class: str
    method: str
    excerpt: str


@dataclass(frozen=True, slots=True)
class DatasetMapping:
    dataset: str
    file: str
    delimiter: str
    doc_file: str
    cultivar_column: str
    value_kind: str
    context: dict[str, Source | None]
    traits: tuple[TraitColumn, ...]


@dataclass(frozen=True, slots=True)
class Prepared:
    mapping: DatasetMapping
    mapping_sha256: str
    manifest_sha256: str
    files: list[dict[str, str]]
    lines: int
    records: list[tuple[Observation, dict[str, object]]]
    quarantined: dict[str, int]
    groups: list[dict[str, Any]]
    seed: int
    sample: list[dict[str, Any]]
    sample_sha256: str


def _canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _text(value: object, where: str, problems: list[str], *, limit: int = MAX_SHORT) -> str:
    if not isinstance(value, str):
        problems.append(f"{where}: tipo inválido")
        return ""
    if not value.strip():
        problems.append(f"{where}: texto vazio")
    elif len(value) > limit:
        problems.append(f"{where}: texto longo demais")
    return value


def _excerpt(value: object, where: str, problems: list[str]) -> str:
    before = len(problems)
    text = _text(value, where, problems, limit=MAX_TEXT)
    if len(problems) == before and len(jats.normalize_space(text)) < MIN_EXCERPT:
        problems.append(f"{where}: trecho curto demais")
    return text


def _name(value: object, where: str, problems: list[str]) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        problems.append(f"{where}: nome inválido")
        return ""
    return value


def _number_problem(name: str, value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "tipo inválido"
    if name in _INTEGERS:
        low, high = _INTEGERS[name]
        ok = isinstance(value, int) and low <= value <= high
        return (
            None if ok else "tipo inválido" if not isinstance(value, int) else "fora do intervalo"
        )
    return None if math.isfinite(value) and value > 0 else "fora do intervalo"


def context_problem(name: str, value: object) -> str | None:
    """Mesmas regras de contexto da curadoria (inteiros com faixa, idade > 0, irrigação)."""
    if value is None:
        return None
    if name in _INTEGERS or name == "age_months":
        return _number_problem(name, value)
    if name == "irrigation":
        return None if value in IRRIGATION else "opção inválida"
    if not isinstance(value, str) or not value.strip():
        return "tipo inválido" if not isinstance(value, str) else "texto vazio"
    return None if len(value) <= MAX_SHORT else "texto longo demais"


def _source(name: str, raw: object, problems: list[str]) -> Source | None:
    where = f"context.{name}"
    if raw is None:
        return None
    if not isinstance(raw, dict):
        problems.append(f"{where}: tipo inválido")
        return None
    keys = set(raw)
    if keys == {"column"}:
        return Source(column=_text(raw["column"], f"{where}.column", problems))
    if "column" in keys or "constant" not in keys or keys - {"constant", "excerpt"}:
        problems.append(f"{where}: column ou constant (com excerpt), não os dois")
        return None
    if "excerpt" not in keys:
        problems.append(f"{where}: constante exige trecho")
        return None
    if problem := context_problem(name, raw["constant"]):
        problems.append(f"{where}: {problem}")
    return Source(constant=raw["constant"], excerpt=_excerpt(raw["excerpt"], where, problems))


def _trait(n: int, raw: object, problems: list[str]) -> TraitColumn | None:
    where = f"traits[{n}]"
    if not isinstance(raw, dict):
        problems.append(f"{where}: registro não é objeto")
        return None
    unknown, missing = sorted(raw.keys() - TRAIT_FIELDS), sorted(TRAIT_FIELDS - raw.keys())
    if unknown or missing:
        problems += [f"{where}: campos desconhecidos: {', '.join(unknown)}"] * bool(unknown)
        problems += [f"{where}: campos ausentes: {', '.join(missing)}"] * bool(missing)
        return None
    before = len(problems)
    column = _text(raw["column"], f"{where}.column", problems)
    method = _text(raw["method"], f"{where}.method", problems)
    excerpt = _excerpt(raw["excerpt"], f"{where}.excerpt", problems)
    trait, unit, basis = raw["trait"], raw["unit"], raw["basis"]
    lexicon = {t.entity_id for t in LEXICON if t.type is EntityType.TRAIT}
    if trait not in SCOPE or trait not in lexicon:
        problems.append(f"{where}.trait: fora do escopo")
    elif unit not in UNITS[trait]:
        problems.append(f"{where}.unit: unidade não permitida")
    elif basis not in BASES:
        problems.append(f"{where}.basis: opção inválida")
    elif trait == "trait:biomass" and basis != "dry":
        problems.append(f"{where}.basis: biomassa só em base seca")
    elif trait == CANE_YIELD and basis != "fresh":  # INV-72
        problems.append(f"{where}.basis: {CANE_FRESH_ONLY}")
    else:
        for name, problem in classification_problems(trait, raw["method_class"], raw["tissue"]):
            problems.append(f"{where}.{name}: {problem}")
    if any(_ACROSS.search(str(v)) for v in (column, method, excerpt)):
        problems.append(f"{where}: {ACROSS_ENV}")
    if len(problems) > before:
        return None
    return TraitColumn(column, trait, unit, basis, raw["tissue"], raw["method_class"], method,
                       excerpt)  # fmt: skip


def _context(raw: object, value_kind: object, problems: list[str]) -> dict[str, Source | None]:
    if not isinstance(raw, dict):
        problems.append("context: tipo inválido")
        return {}
    unknown, missing = sorted(raw.keys() - set(CONTEXT)), sorted(set(CONTEXT) - raw.keys())
    if unknown:
        problems.append(f"context: campos desconhecidos: {', '.join(unknown)}")
    if missing:
        problems.append(f"context: campos ausentes: {', '.join(missing)}")
    if unknown or missing:
        return {}
    context = {name: _source(name, raw[name], problems) for name in CONTEXT}
    if all(context[k] is None for k in ("site", "year", "trial")):
        problems.append("context: exige site, year ou trial (ambiente)")
    if value_kind == "plot" and context["replicates"] is not None:
        problems.append("context.replicates: calculado das parcelas em plot")
    if value_kind == "entry-mean" and context["replicates"] is None:
        problems.append("context.replicates: exigido em entry-mean")
    return context


def parse_mapping(text: str) -> DatasetMapping:
    """Valida o mapeamento inteiro e relata todos os problemas de uma vez."""
    try:
        row = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetError("mapeamento: JSON inválido") from exc
    if not isinstance(row, dict):
        raise DatasetError("mapeamento: registro não é objeto")
    unknown, missing = sorted(row.keys() - FIELDS), sorted(FIELDS - row.keys())
    if unknown or missing:
        problems = [f"campos desconhecidos: {', '.join(unknown)}"] * bool(unknown)
        problems += [f"campos ausentes: {', '.join(missing)}"] * bool(missing)
        raise DatasetError("; ".join(problems))
    problems = []
    try:
        doi_of(row["dataset"] if isinstance(row["dataset"], str) else "")
    except DatasetError as exc:
        problems.append(str(exc))
    file = _name(row["file"], "file", problems)
    doc_file = _name(row["doc_file"], "doc_file", problems)
    cultivar_column = _text(row["cultivar_column"], "cultivar_column", problems)
    if row["delimiter"] not in DELIMITERS:
        problems.append("delimiter: opção inválida")
    kind = row["value_kind"]
    if kind == "across-env":
        problems.append("value_kind: across-env é recusado (INV-75)")
    elif kind not in VALUE_KINDS:
        problems.append("value_kind: opção inválida")
    context = _context(row["context"], kind, problems)
    traits = _traits(row["traits"], cultivar_column, context, problems)
    if problems:
        raise DatasetError("; ".join(problems))
    return DatasetMapping(row["dataset"], file, row["delimiter"], doc_file, cultivar_column, kind,
                          context, traits)  # fmt: skip


def _traits(
    raw: object, cultivar_column: str, context: dict[str, Source | None], problems: list[str]
) -> tuple[TraitColumn, ...]:
    if not isinstance(raw, list) or not raw:
        problems.append("traits: lista vazia")
        return ()
    if len(raw) > MAX_TRAITS:
        problems.append(f"traits: mais de {MAX_TRAITS}")
        return ()
    traits = tuple(t for n, r in enumerate(raw, 1) if (t := _trait(n, r, problems)) is not None)
    if len({t.column for t in traits}) < len(traits):
        problems.append("traits: colunas repetidas")
    used = {cultivar_column} | {s.column for s in context.values() if s and s.column}
    for n, t in enumerate(traits, 1):
        if t.column in used:
            problems.append(f"traits[{n}].column: coluna já usada")
    return traits


# --- leitura do arquivo ---


def table_lines(data: bytes, name: str) -> list[str]:
    if b"\x00" in data:
        raise DatasetError(f"{name}: byte nulo")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DatasetError(f"{name}: não é UTF-8") from exc
    text = text.removeprefix("\ufeff")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) > MAX_LINES:
        raise DatasetError(f"{name}: mais de {MAX_LINES} linhas")
    out = []
    for n, raw in enumerate(lines, 1):
        line = raw.removesuffix("\r")
        if len(line.encode("utf-8")) > MAX_LINE_BYTES:
            raise DatasetError(f"{name}: linha {n}: acima de {MAX_LINE_BYTES} bytes")
        out.append(line)
    if not out or not out[0].strip():
        raise DatasetError(f"{name}: arquivo vazio ou sem cabeçalho")
    return out


def split_cells(line: str, delimiter: str) -> list[str]:
    return next(csv.reader([line], delimiter=delimiter, strict=False))


def _header(line: str, mp: DatasetMapping) -> dict[str, int]:
    names = [c.strip() for c in split_cells(line, mp.delimiter)]
    if len(set(names)) < len(names):
        raise DatasetError(f"{mp.file}: cabeçalho com colunas repetidas")
    index = {c: i for i, c in enumerate(names)}
    wanted = [mp.cultivar_column]
    wanted += [s.column for k in CONTEXT if (s := mp.context[k]) is not None and s.column]
    wanted += [t.column for t in mp.traits]
    for column in wanted:
        if column not in index:
            raise DatasetError(f"{mp.file}: coluna ausente no cabeçalho: {column}")
    return index


def _check_documentation(mp: DatasetMapping, doc: str) -> None:
    problems = []
    for name in CONTEXT:
        s = mp.context[name]
        if s is not None and s.excerpt is not None and not jats.contains(doc, s.excerpt):
            problems.append(f"context.{name}: trecho ausente da documentação")
    for n, t in enumerate(mp.traits, 1):
        if not jats.contains(doc, t.excerpt):
            problems.append(f"traits[{n}].excerpt: trecho ausente da documentação")
    if problems:
        raise DatasetError("; ".join(problems))


def _parse_context(name: str, cell: str) -> object:
    """Célula → valor do contexto; `ValueError` se não for do tipo do campo."""
    cell = cell.strip()
    if cell.casefold() in MISSING:
        return None
    if name in _INTEGERS:
        if not cell.isdigit():
            raise ValueError(name)
        return int(cell)
    if name == "age_months":
        if not _NUMBER.fullmatch(cell):
            raise ValueError(name)
        return float(cell)
    if name == "irrigation":
        return cell.casefold()
    return cell


def _parse_value(cell: str, delimiter: str) -> float:
    pattern = _NUMBER if delimiter == "," else _NUMBER_COMMA
    if not pattern.fullmatch(cell):
        raise ValueError(cell)
    return float(Decimal(cell.replace(",", ".")))


# --- montagem ---


@dataclass(frozen=True, slots=True)
class _Row:
    n: int
    line: str
    cultivar: str
    context: dict[str, object]


def _rows(lines: list[str], mp: DatasetMapping, quarantine: Counter[str]) -> list[_Row]:
    index = _header(lines[0], mp)
    out = []
    for n, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        cells = split_cells(line, mp.delimiter)
        if len(cells) != len(index):
            quarantine["colunas diferentes do cabeçalho"] += 1
            continue
        if any(len(c) > MAX_FIELD for c in cells):
            quarantine["campo longo demais"] += 1
            continue
        cultivar = cells[index[mp.cultivar_column]].strip()
        cls, key = classify(cultivar)
        if cls is not CultivarClass.NAMED or key is None or not looks_like_code(cultivar):
            quarantine["cultivar não identificada"] += 1
            continue
        context, bad = _row_context(cells, index, mp)
        if bad:
            quarantine[f"contexto inválido: {bad}"] += 1
            continue
        if all(context[k] is None for k in ("site", "year", "trial")):
            quarantine["ambiente ausente"] += 1
            continue
        out.append(_Row(n, line, cultivar, context))
    return out


def _row_context(
    cells: list[str], index: dict[str, int], mp: DatasetMapping
) -> tuple[dict[str, object], str | None]:
    """Contexto da linha; devolve também o primeiro campo inválido, se houver."""
    context: dict[str, object] = {}
    for name in CONTEXT:
        s = mp.context[name]
        if s is None or s.column is None:
            context[name] = None if s is None else s.constant
            continue
        try:
            context[name] = _parse_context(name, cells[index[s.column]])
        except ValueError:
            return context, name
        if context_problem(name, context[name]):
            return context, name
    return context, None


def looks_like_code(cell: str) -> bool:
    """Código de clone ou cultivar: tem dígito, até 3 palavras e até 40 caracteres."""
    return (
        len(cell) <= MAX_CULTIVAR
        and len(cell.split()) <= MAX_CULTIVAR_TOKENS
        and any(c.isdigit() for c in cell)
    )


def value_in_line(line: str, delimiter: str, value: float) -> bool:
    """INV-74: alguma célula da linha literal é o valor gravado (igualdade decimal)."""
    target = Decimal(str(value))
    for cell in split_cells(line, delimiter):
        try:
            if Decimal(cell.strip().replace(",", ".")) == target:
                return True
        except InvalidOperation:
            continue
    return False


def _environment(context: dict[str, object]) -> str:
    return ", ".join(str(context[k]) for k in ("site", "year", "trial") if context[k] is not None)


def _context_excerpt(header: str, mp: DatasetMapping) -> str:
    items = [header] + [
        s.excerpt for k in CONTEXT if (s := mp.context[k]) is not None and s.excerpt is not None
    ]
    return items[0] if len(items) == 1 else json.dumps(items, ensure_ascii=False)


def _record(  # noqa: PLR0913  # todos nomeados na chamada
    *,
    mp: DatasetMapping,
    t: TraitColumn,
    rows: list[tuple[_Row, float]],
    header: str,
    file_sha: str,
    replicates: object,
) -> tuple[Observation, dict[str, object]]:
    first = rows[0][0]
    value = rows[0][1] if len(rows) == 1 else round(statistics.fmean(v for _, v in rows), 6)
    numbers = ", ".join(str(r.n) for r, _ in rows)
    o = Observation(
        cultivar=first.cultivar,
        trait=t.trait,
        value=value,
        unit=t.unit,
        basis=t.basis,
        environment=_environment(first.context),
        method=t.method,
        publication=mp.dataset,
        locator=f"{mp.file}:{'linha' if len(rows) == 1 else 'linhas'} {numbers}",
        excerpt="\n".join(r.line for r, _ in rows),
    )
    extra: dict[str, object] = {
        **{k: first.context[k] for k in CONTEXT},
        "replicates": replicates,
        "unit_excerpt": t.excerpt,
        "context_excerpt": _context_excerpt(header, mp),
        "header_excerpt": header,
        "source_sha256": file_sha,
        "drafted_by": DATASET_DRAFTER,
        "method_class": t.method_class,
        "tissue": t.tissue,
    }
    return o, extra


def _values(
    rows: list[_Row], index: dict[str, int], mp: DatasetMapping, t: TraitColumn,
    quarantine: Counter[str],
) -> list[tuple[_Row, float]]:  # fmt: skip
    out = []
    top = _UNIT_MAX.get(t.unit, math.inf)
    for r in rows:
        cell = split_cells(r.line, mp.delimiter)[index[t.column]].strip()
        if cell.casefold() in MISSING:
            quarantine["valor ausente"] += 1
            continue
        try:
            value = _parse_value(cell, mp.delimiter)
        except ValueError:
            quarantine["valor não numérico"] += 1
            continue
        if not 0 <= value <= top:
            quarantine["valor fora do intervalo"] += 1
            continue
        if not value_in_line(r.line, mp.delimiter, value):  # pragma: no cover - INV-74
            quarantine["valor ausente do trecho"] += 1
            continue
        out.append((r, value))
    return out


def build(
    mp: DatasetMapping, data: bytes, file_sha: str
) -> tuple[int, list[tuple[Observation, dict[str, object]]], Counter[str]]:
    """Arquivo conferido → (linhas lidas, registros, quarentena por motivo)."""
    lines = table_lines(data, mp.file)
    quarantine: Counter[str] = Counter()
    index = _header(lines[0], mp)
    rows = _rows(lines, mp, quarantine)
    header = lines[0]
    records = []
    for t in mp.traits:
        values = _values(rows, index, mp, t, quarantine)
        if mp.value_kind == "entry-mean":
            groups = [[rv] for rv in values]
        else:  # plot: média por clone e ensaio (INV-75)
            by_entry: dict[tuple[object, ...], list[tuple[_Row, float]]] = defaultdict(list)
            for r, v in values:
                key = (classify(r.cultivar)[1], *(r.context[k] for k in CONTEXT))
                by_entry[key].append((r, v))
            groups = list(by_entry.values())
        for g in groups:
            replicates = g[0][0].context["replicates"] if mp.value_kind == "entry-mean" else len(g)
            rec = _record(mp=mp, t=t, rows=g, header=header, file_sha=file_sha,
                          replicates=replicates)  # fmt: skip
            if len(rec[0].excerpt) > MAX_TEXT:
                quarantine["parcelas demais para o trecho"] += 1
                continue
            records.append(rec)
    return len(lines) - 1, records, quarantine


# --- amostra, grupos e preparação ---


def _tier(group: tuple[str, ...]) -> str | None:
    return ENERGY if group in PRIMARY_GROUPS else PROXY if group in PROXY_GROUPS else None


def _groups(records: list[tuple[Observation, dict[str, object]]]) -> list[dict[str, Any]]:
    counts: Counter[tuple[str, str, str, str, str]] = Counter(
        (o.trait, o.unit, o.basis, str(e["tissue"]), str(e["method_class"])) for o, e in records
    )
    return [{"group": list(g), "tier": _tier(g), "records": n} for g, n in sorted(counts.items())]


def _shown(o: Observation, e: dict[str, object]) -> dict[str, Any]:
    return {
        "locator": o.locator,
        "excerpt": o.excerpt,
        "cultivar": o.cultivar,
        "trait": o.trait,
        "value": o.value,
        "unit": o.unit,
        "basis": o.basis,
        "environment": o.environment,
        "method": o.method,
        "method_class": e["method_class"],
        "tissue": e["tissue"],
        "context": {k: e[k] for k in CONTEXT},
    }


def registered_file(registered: dict[str, Any], name: str) -> DatasetFile:
    for f in registered["files"]:
        if f["name"] == name:
            return DatasetFile(**f)
    raise DatasetError(f"{name} fora do manifesto")


def prepare(mapping_text: str, inv: Inventory, root: Path) -> Prepared:
    """Valida o mapeamento, lê os arquivos registrados e monta tudo; não grava nada."""
    mp = parse_mapping(mapping_text)
    registered = next((d for d in inv.datasets() if d["id"] == mp.dataset), None)
    if registered is None:
        raise DatasetError(f"{mp.dataset}: conjunto não registrado")
    try:
        pheno, doc = registered_file(registered, mp.file), registered_file(registered, mp.doc_file)
    except DatasetError as exc:
        field = "file" if str(exc).startswith(mp.file) else "doc_file"
        raise DatasetError(f"{field}: {exc}") from None
    if pheno.role != "phenotype":
        raise DatasetError(f"file: {mp.file} não é arquivo de fenótipo")
    data = read_verified(root, mp.dataset, pheno)
    doc_bytes = read_verified(root, mp.dataset, doc)
    try:
        doc_text = doc_bytes.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as exc:
        raise DatasetError(f"{mp.doc_file}: não é UTF-8") from exc
    _check_documentation(mp, doc_text)
    lines, records, quarantine = build(mp, data, pheno.sha256)
    mapping_sha = hashlib.sha256(mapping_text.encode("utf-8")).hexdigest()
    seed = int(mapping_sha[:16], 16)
    picked = sorted(random.Random(seed).sample(range(len(records)), min(SAMPLE_SIZE, len(records))))  # noqa: S311  # nosec B311 - sorteio reprodutível, não segredo
    sample = [_shown(*records[i]) for i in picked]
    return Prepared(
        mapping=mp,
        mapping_sha256=mapping_sha,
        manifest_sha256=str(registered["manifest_sha256"]),
        files=[{"name": f.name, "sha256": f.sha256} for f in (pheno, doc)],
        lines=lines,
        records=records,
        quarantined=dict(sorted(quarantine.items())),
        groups=_groups(records),
        seed=seed,
        sample=sample,
        sample_sha256=hashlib.sha256(
            _canonical({"mapping": mapping_sha, "sample": sample}).encode("utf-8")
        ).hexdigest(),
    )


def import_records(inv: Inventory, p: Prepared, reviewer: str = HUMAN_REVIEWER) -> int:
    """Grava os registros montados num lote atômico (INV-76); devolve quantos eram novos."""
    if reviewer != HUMAN_REVIEWER:
        raise DatasetError("reviewer: exige revisor humano")
    pubs = inv.dataset_ids()
    traits = {t.entity_id for t in LEXICON if t.type is EntityType.TRAIT}
    return inv.add_curated(p.records, pubs, traits, reviewer, review_scope=MAPPING_SCOPE)
