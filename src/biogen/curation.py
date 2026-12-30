"""Curadoria de fenótipos publicados: rascunho, verificação e revisão (Sprint 10; ADR-0019).

O rascunho pode ser escrito pelo assistente, mas não é observação. `check` confere, sem
rede, que cada trecho é subsequência literal do texto guardado da publicação e que valor
e cultivar aparecem no trecho (INV-57). `review` pede confirmação humana linha a linha;
só as confirmadas seguem para o inventário (INV-56).
"""

import json
import math
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from biogen import jats
from biogen.cultivar import CultivarClass, classify, cultivar_key
from biogen.inventory import (
    CANE_FRESH_ONLY,
    CANE_YIELD,
    CLASSIFICATION_FIELDS,
    CURATION_FIELDS,
    MAX_TEXT,
    UNITS,
    Observation,
    classification_problems,
)
from biogen.jsonl import lines as jsonl_lines

OBSERVATION_FIELDS = (
    "cultivar",
    "trait",
    "value",
    "unit",
    "basis",
    "environment",
    "method",
    "publication",
    "locator",
    "excerpt",
)
DRAFT_FIELDS = (*OBSERVATION_FIELDS, *CURATION_FIELDS)
CONTEXT = ("cycle", "age_months", "irrigation", "site", "year", "replicates", "trial")
SCOPE = frozenset(
    {
        "trait:biomass",
        "trait:fiber",
        "trait:cellulose",
        "trait:hemicellulose",
        "trait:lignin",
        CANE_YIELD,  # Sprint 13 (ADR-0025)
    }
)
DRAFTERS = frozenset({"assistant", "human"})
IRRIGATION = frozenset({"yes", "no", "partial"})
EXCERPTS = ("excerpt", "unit_excerpt", "context_excerpt", "header_excerpt")
# Ausente = null: cabeçalho (ADR-0020); classe e tecido, que a revisão exige (ADR-0024).
OPTIONAL_DRAFT_FIELDS = frozenset({"header_excerpt", *CLASSIFICATION_FIELDS})
V2_REQUIRED = "campo exigido na revisão (esquema v2)"
CELL = " | "
MAX_HEADER_GAP = 50  # linhas entre o cabeçalho e a linha do valor (INV-61)
COLUMN_MISMATCH = "coluna da cultivar não confere"
MIN_EXCERPT = 10
MAX_SHORT = 200
MAX_ROWS = 5000
MAX_CONTEXT_EXCERPTS = 5
_INTEGERS = {"cycle": (1, 50), "year": (1900, 2100), "replicates": (1, 1000)}
_UNIT_MAX = {"%": 100.0, "g/kg": 1000.0}
_REQUIRED_TEXT = ("cultivar", "trait", "unit", "basis", "method", "publication", "locator")
_OPTIONAL_TEXT = ("site", "trial")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_NUMBER = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)?(?!\d)")
_TOKEN = re.compile(r"[A-Z0-9]+")
MAX_CODE_TOKENS = 3
ANSWERS = {"s": "confirmed", "n": "rejected", "p": "skipped"}
PROMPT = "Confirmar esta medida? [s]im, [n]ão, [p]ular, [q] encerrar: "


class CurationError(ValueError):
    """Rascunho que não pode ser verificado linha a linha."""


@dataclass(frozen=True, slots=True)
class Source:
    publication: str
    text: str  # texto normalizado (jats.to_text)


def value_in(excerpt: str, value: float) -> bool:
    """O valor aparece escrito no trecho (ponto ou vírgula decimal; igualdade decimal)."""
    target = Decimal(str(value))
    for token in _NUMBER.findall(excerpt):
        try:
            if Decimal(token.replace(",", ".")) == target:
                return True
        except InvalidOperation:  # pragma: no cover - o padrão só casa números
            continue
    return False


def mentions(excerpt: str, key: str) -> bool:
    """A cultivar aparece no trecho: 1 a 3 tokens adjacentes com a mesma chave."""
    tokens = [t for t in (cultivar_key(part) for part in excerpt.split()) if t]
    return any(
        "".join(tokens[i : i + n]) == key
        for i in range(len(tokens))
        for n in range(1, MAX_CODE_TOKENS + 1)
        if i + n <= len(tokens)
    )


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v: object) -> bool:
    return (_is_int(v) or isinstance(v, float)) and math.isfinite(float(v))  # type: ignore[arg-type]


def _text_problem(row: Mapping[str, Any], name: str, *, optional: bool) -> str | None:
    v = row[name]
    if v is None and optional:
        return None
    if not isinstance(v, str):
        return "tipo inválido"
    if not v.strip():
        return "texto vazio"
    limit = MAX_TEXT if name in EXCERPTS or name in ("environment",) else MAX_SHORT
    if len(v) > limit:
        return "texto longo demais"
    if name in EXCERPTS and len(jats.normalize_space(v)) < MIN_EXCERPT:
        return "trecho curto demais"
    return None


def _value_problem(row: Mapping[str, Any]) -> str | None:
    v = row["value"]
    if not _is_number(v):
        return "tipo inválido"
    top = _UNIT_MAX.get(row["unit"], math.inf)
    return None if 0 <= v <= top else "fora do intervalo"


def _number_problem(v: object, *, integer: bool, ok: Callable[[float], bool]) -> str | None:
    if not (_is_int(v) if integer else _is_number(v)):
        return "tipo inválido"
    return None if ok(v) else "fora do intervalo"  # type: ignore[arg-type]


def _context_problem(row: Mapping[str, Any], name: str) -> str | None:
    v = row[name]
    if v is None:
        return None
    if name in _INTEGERS:
        low, high = _INTEGERS[name]
        return _number_problem(v, integer=True, ok=lambda x: low <= x <= high)
    if name == "age_months":
        return _number_problem(v, integer=False, ok=lambda x: x > 0)
    if name == "irrigation":
        return None if v in IRRIGATION else "opção inválida"
    return _text_problem(row, name, optional=True)


def _choice_problems(
    row: Mapping[str, Any], publications: set[str], traits: set[str]
) -> list[tuple[str, str]]:
    out = []
    cls, _ = classify(row["cultivar"])
    if cls is not CultivarClass.NAMED:
        out.append(("cultivar", "cultivar não identificada"))
    if row["trait"] not in traits or row["trait"] not in UNITS:
        out.append(("trait", "característica fora do léxico"))
    elif row["trait"] not in SCOPE:
        out.append(("trait", "característica fora do escopo"))
    elif row["unit"] not in UNITS[row["trait"]]:
        out.append(("unit", "unidade não permitida"))
    if row["basis"] not in ("dry", "fresh"):
        out.append(("basis", "opção inválida"))
    elif row["trait"] == "trait:biomass" and row["basis"] != "dry":
        out.append(("basis", "biomassa só em base seca"))
    elif row["trait"] == CANE_YIELD and row["basis"] != "fresh":  # INV-72
        out.append(("basis", CANE_FRESH_ONLY))
    if row["publication"] not in publications:
        out.append(("publication", "publicação inexistente no catálogo"))
    if row["drafted_by"] not in DRAFTERS:
        out.append(("drafted_by", "opção inválida"))
    if not _SHA.match(row["source_sha256"]):
        out.append(("source_sha256", "SHA-256 inválido"))
    if row["method_class"] is not None or row["tissue"] is not None:  # INV-67
        out += [
            (name, problem)
            for name, problem in classification_problems(
                row["trait"], row["method_class"], row["tissue"]
            )
            if row[name] is not None
        ]
    return out


def _field_problems(
    row: Mapping[str, Any], publications: set[str], traits: set[str]
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for name in (*_REQUIRED_TEXT, "environment", "excerpt", "unit_excerpt", "source_sha256",
                 "drafted_by"):  # fmt: skip
        problem = _text_problem(row, name, optional=False)
        if problem:
            out.append((name, problem))
    if out:
        return out
    if (problem := _text_problem(row, "header_excerpt", optional=True)) is not None:
        out.append(("header_excerpt", problem))
    if (problem := _value_problem(row)) is not None:
        out.append(("value", problem))
    for name in CONTEXT:
        if (problem := _context_problem(row, name)) is not None:
            out.append((name, problem))
    has_context = any(row[name] is not None for name in CONTEXT)
    ctx = row["context_excerpt"]
    if has_context and ctx is None:
        out.append(("context_excerpt", "contexto sem trecho"))
    elif not has_context and ctx is not None:
        out.append(("context_excerpt", "trecho sem contexto"))
    elif ctx is not None and (problem := _context_excerpt_problem(ctx)):
        out.append(("context_excerpt", problem))
    return out + _choice_problems(row, publications, traits)


def _context_excerpt_problem(ctx: object) -> str | None:
    """Um trecho ou uma lista de 1 a MAX_CONTEXT_EXCERPTS trechos (contexto espalhado)."""
    items = ctx if isinstance(ctx, list) else [ctx]
    if not 1 <= len(items) <= MAX_CONTEXT_EXCERPTS:
        return "número de trechos inválido"
    for item in items:
        if problem := _text_problem({"context_excerpt": item}, "context_excerpt", optional=False):
            return problem
    return None


def context_excerpts(row: Mapping[str, Any]) -> list[str]:
    ctx = row["context_excerpt"]
    return [] if ctx is None else list(ctx) if isinstance(ctx, list) else [ctx]


def _source_problems(
    row: Mapping[str, Any], sources: Mapping[str, Source]
) -> list[tuple[str, str]]:
    out = []
    header = row["header_excerpt"]
    src = sources.get(row["source_sha256"])
    if src is None:
        out.append(("source_sha256", "fonte não registrada"))
    elif src.publication != row["publication"]:
        out.append(("source_sha256", "fonte de outra publicação"))
    else:
        for name in ("excerpt", "unit_excerpt", "header_excerpt"):
            if row[name] is not None and not jats.contains(src.text, row[name]):
                out.append((name, "trecho não está na fonte"))
        if not all(jats.contains(src.text, e) for e in context_excerpts(row)):
            out.append(("context_excerpt", "trecho não está na fonte"))
    if not value_in(row["excerpt"], row["value"]):
        out.append(("value", "valor não aparece no trecho"))
    key = classify(row["cultivar"])[1] or ""
    if header is None:
        if not mentions(row["excerpt"], key):
            out.append(("cultivar", "cultivar não aparece no trecho"))
    elif src is not None and not out and not column_matches(src.text, row, key):
        out.append(("header_excerpt", COLUMN_MISMATCH))
    return out


def column_matches(text: str, row: Mapping[str, Any], key: str) -> bool:
    """INV-61: cabeçalho e linha são linhas inteiras da mesma tabela, e a coluna confere.

    A célula do cabeçalho na posição i é a única que nomeia a cultivar; a célula da linha
    na mesma posição contém o valor; o cabeçalho é o último antes da linha, a no máximo
    MAX_HEADER_GAP linhas, sem título de tabela (`Table ...`) entre os dois.
    """
    header = jats.normalize_space(row["header_excerpt"])
    excerpt = jats.normalize_space(row["excerpt"])
    head_cells, row_cells = header.split(CELL), excerpt.split(CELL)
    named = [i for i, cell in enumerate(head_cells) if mentions(cell, key)]
    if len(named) != 1 or len(row_cells) < 2:
        return False
    i = named[0]
    if i >= len(row_cells) or not value_in(row_cells[i], row["value"]):
        return False
    lines = text.split("\n")
    for at, line in enumerate(lines):
        if line != excerpt:
            continue
        for prev in reversed(lines[max(0, at - MAX_HEADER_GAP) : at]):
            if prev.startswith("Table"):
                break
            if prev == header:
                return True
    return False


def _parse(text: str) -> list[tuple[int, dict[str, Any] | str]]:
    out: list[tuple[int, dict[str, Any] | str]] = []
    for n, line in enumerate(jsonl_lines(text), 1):
        if not line.strip():
            continue
        if len(out) >= MAX_ROWS:
            raise CurationError("linhas demais")
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            out.append((n, "JSON inválido"))
            continue
        if not isinstance(row, dict):
            out.append((n, "registro não é objeto"))
            continue
        for name in OPTIONAL_DRAFT_FIELDS:
            row.setdefault(name, None)
        missing = sorted(set(DRAFT_FIELDS) - row.keys())
        extra = sorted(row.keys() - set(DRAFT_FIELDS))
        if extra:
            out.append((n, f"campos desconhecidos: {', '.join(extra)}"))
        elif missing:
            out.append((n, f"campos ausentes: {', '.join(missing)}"))
        else:
            out.append((n, row))
    if not out:
        raise CurationError("rascunho vazio")
    return out


def _canonical(row: Mapping[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def validate(
    text: str,
    *,
    publications: set[str],
    traits: set[str],
    sources: Mapping[str, Source],
    require_v2: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """(linhas válidas, problemas, total de linhas).

    `check` aceita rascunho v1; a revisão passa `require_v2` e exige classe e tecido (INV-68).
    """
    parsed = _parse(text)
    problems: list[dict[str, Any]] = []
    valid: list[dict[str, Any]] = []
    seen: set[str] = set()

    def report(line: int, field: str, problem: str) -> None:
        problems.append({"line": line, "field": field, "problem": problem})

    for line, row in parsed:
        if isinstance(row, str):
            report(line, "", row)
            continue
        bad = _field_problems(row, publications, traits) or _source_problems(row, sources)
        if require_v2:
            bad += [(name, V2_REQUIRED) for name in CLASSIFICATION_FIELDS if row[name] is None]
        for field, problem in bad:
            report(line, field, problem)
        if bad:
            continue
        identity = _canonical(row)
        if identity in seen:
            report(line, "", "medida repetida")
            continue
        seen.add(identity)
        valid.append(row)
    return valid, problems, len(parsed)


def check(
    text: str,
    *,
    publications: set[str],
    traits: set[str],
    sources: Mapping[str, Source],
) -> dict[str, Any]:
    valid, problems, total = validate(
        text, publications=publications, traits=traits, sources=sources
    )
    return {
        "status": "invalid" if problems else "valid",
        "rows": total,
        "valid_rows": len(valid),
        "problems": problems,
    }


def _stored(row: Mapping[str, Any], name: str) -> object:
    """Lista de trechos de contexto vira JSON (coluna TEXT do inventário)."""
    v = row.get(name) if name in OPTIONAL_DRAFT_FIELDS else row[name]
    return json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v


def to_records(rows: Iterable[Mapping[str, Any]]) -> list[tuple[Observation, dict[str, object]]]:
    return [
        (
            Observation(**{f: row[f] for f in OBSERVATION_FIELDS}),
            {f: _stored(row, f) for f in CURATION_FIELDS},
        )
        for row in rows
    ]


def _card(n: int, total: int, row: Mapping[str, Any], title: str | None) -> str:
    context = ", ".join(f"{k}={row[k]}" for k in CONTEXT if row[k] is not None) or "não informado"
    return "\n".join(
        [
            f"--- Medida {n}/{total} (rascunho: {row['drafted_by']}) ---",
            f"Publicação: {row['publication']}" + (f" — {title}" if title else ""),
            f"Localização: {row['locator']}",
            f"Cultivar: {row['cultivar']}",
            f"Medida: {row['trait']} = {row['value']} {row['unit']} (base {row['basis']})",
            f"Método: {row['method']}",
            f"Contexto: {context}",
            f"Trecho: {row['excerpt']}",
            f"Trecho da unidade: {row['unit_excerpt']}",
            "Trecho(s) do contexto: " + (" … ".join(context_excerpts(row)) or "—"),
            *([f"Trecho do cabeçalho: {h}"] if (h := row.get("header_excerpt")) else []),
            *(
                [f"Classe do método: {row['method_class']} · tecido: {row['tissue']}"]
                if row.get("method_class") or row.get("tissue")
                else []
            ),
        ]
    )


def review(
    rows: list[dict[str, Any]],
    *,
    ask: Callable[[str], str],
    show: Callable[[str], None],
    titles: Mapping[str, str],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Pergunta linha a linha; devolve as confirmadas e a contagem de cada decisão."""
    counts = {"confirmed": 0, "rejected": 0, "skipped": 0, "not_reviewed": 0}
    confirmed: list[dict[str, Any]] = []
    for i, row in enumerate(rows, 1):
        show(_card(i, len(rows), row, titles.get(row["publication"])))
        decision = None
        while decision is None:
            try:
                answer = ask(PROMPT).strip().lower()
            except EOFError:
                answer = "q"
            if answer == "q":
                counts["not_reviewed"] = len(rows) - i + 1
                return confirmed, counts
            decision = ANSWERS.get(answer)
        counts[decision] += 1
        if decision == "confirmed":
            confirmed.append(row)
    return confirmed, counts
