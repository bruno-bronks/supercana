"""Modelo de dados do parceiro v1 e verificador local (Sprint 9; INV-54, INV-55).

Só verifica: não grava, não importa e não usa rede. A saída traz linha, coluna e motivo,
nunca o conteúdo da célula, porque o arquivo pode ser confidencial.
"""

import csv
import io
import math
import re
from collections.abc import Collection
from typing import Any

from biogen.baseline_gate import MIN_CULTIVARS, MIN_PUBLICATIONS, PRIMARY_TARGETS
from biogen.cultivar import CultivarClass, classify
from biogen.inventory import BASES, UNITS

VERSION = 1
COLUMNS = (
    "cultivar",
    "trait",
    "value",
    "unit",
    "basis",
    "cycle",
    "age_months",
    "irrigation",
    "site",
    "year",
    "replicates",
    "trial",
    "method",
    "standard_error",
)
REQUIRED = COLUMNS[:-1]
MAX_BYTES = 5_000_000
MAX_ROWS = 20_000
MAX_TEXT = 200
IRRIGATION = frozenset({"yes", "no", "partial"})
NOTE = (
    "O gate também exige matriz de marcadores e publicações independentes: "
    "dado fenotípico de parceiro sozinho não o abre."
)
_TEXT = ("cultivar", "site", "trial", "method")
_NUMBER = re.compile(r"-?\d+(\.\d+)?")
_THOUSANDS = re.compile(r"-?\d{1,3}\.\d{3}")
_INTEGER = re.compile(r"-?\d{1,9}")
_UNIT_MAX = {"%": 100.0, "g/kg": 1000.0}
# coluna → (mínimo, máximo)
_INTEGERS = {"cycle": (1, 50), "year": (1900, 2100), "replicates": (1, 1000)}
_IDENTITY = ("trait", "unit", "basis", "cycle", "age_months", "irrigation", "site", "year", "trial")


class PartnerError(ValueError):
    """Arquivo que não pode ser verificado linha a linha."""


def template() -> str:
    return ",".join(COLUMNS) + "\n"


def _read(data: bytes) -> tuple[str, list[tuple[int, list[str]]]]:
    if len(data) > MAX_BYTES:
        raise PartnerError("arquivo maior que o limite")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise PartnerError("arquivo não está em UTF-8") from None
    if not text.strip():
        raise PartnerError("arquivo vazio")
    sep = ";" if ";" in text.split("\n", 1)[0] else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=sep, strict=True)
    rows: list[tuple[int, list[str]]] = []
    try:
        for cells in reader:
            if cells:
                rows.append((reader.line_num, [c.strip() for c in cells]))
            if len(rows) > MAX_ROWS + 1:
                raise PartnerError("linhas demais")
    except csv.Error:
        raise PartnerError("CSV malformado") from None
    return sep, rows


def _check_header(header: list[str]) -> None:
    if len(set(header)) != len(header):
        raise PartnerError("colunas repetidas")
    if set(header) - set(COLUMNS):
        raise PartnerError("colunas desconhecidas")
    if set(REQUIRED) - set(header):
        raise PartnerError("colunas ausentes")


def _number(text: str, sep: str) -> float | str:
    if sep == ";":
        if _THOUSANDS.fullmatch(text):
            return "número ambíguo"
        if "." not in text:
            text = text.replace(",", ".")
    if not text.isascii() or not _NUMBER.fullmatch(text):
        return "número inválido"
    value = float(text)
    return value if math.isfinite(value) else "número inválido"


def _number_problem(row: dict[str, str], column: str, sep: str) -> str | None:
    value = _number(row[column], sep)
    if isinstance(value, str):
        return value
    top = _UNIT_MAX.get(row["unit"], math.inf) if column == "value" else math.inf
    low_ok = value > 0 if column == "age_months" else value >= 0
    return None if low_ok and value <= top else "fora do intervalo"


def _integer_problem(text: str, low: int, high: int) -> str | None:
    if not text.isascii() or not _INTEGER.fullmatch(text):
        return "inteiro inválido"
    return None if low <= int(text) <= high else "fora do intervalo"


def _text_problem(column: str, text: str) -> str | None:
    if len(text) > MAX_TEXT:
        return "texto longo demais"
    if text[0] in "=+-@":
        return "parece fórmula"
    if column == "cultivar" and classify(text)[0] is not CultivarClass.NAMED:
        return "cultivar não identificada"
    return None


def _choice_problem(row: dict[str, str], column: str) -> str | None:
    text = row[column]
    if column == "trait":
        return None if text in UNITS else "característica fora do léxico"
    if column == "unit":
        allowed = UNITS.get(row["trait"])
        return None if allowed is None or text in allowed else "unidade não permitida"
    return None if text in (BASES if column == "basis" else IRRIGATION) else "opção inválida"


def _cell_problem(row: dict[str, str], column: str, sep: str) -> str | None:
    text = row[column]
    if not text:
        return "vazio" if column in REQUIRED else None
    if column in _TEXT:
        return _text_problem(column, text)
    if column in _INTEGERS:
        return _integer_problem(text, *_INTEGERS[column])
    if column in ("value", "age_months", "standard_error"):
        return _number_problem(row, column, sep)
    return _choice_problem(row, column)


def _groups(
    rows: list[tuple[str, dict[str, str]]], genotyped: Collection[str] | None
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], list[tuple[str, dict[str, str]]]] = {}
    for key, row in rows:
        grouped.setdefault((row["trait"], row["unit"], row["basis"]), []).append((key, row))
    out = []
    for group, members in sorted(grouped.items()):
        keys = {k for k, _ in members}
        out.append(
            {
                "trait": group[0],
                "unit": group[1],
                "basis": group[2],
                "primary": group in PRIMARY_TARGETS,
                "rows": len(members),
                "cultivars": len(keys),
                "cultivars_with_genotype": None
                if genotyped is None
                else len(keys & set(genotyped)),
                "trials": len({r["trial"] for _, r in members}),
            }
        )
    return out


def check(data: bytes, genotyped: Collection[str] | None = None) -> dict[str, Any]:
    """Relatório do arquivo; `genotyped` são as chaves com genótipo no inventário local."""
    sep, lines = _read(data)
    header = lines[0][1]
    _check_header(header)
    if len(lines) == 1:
        raise PartnerError("nenhuma linha de dados")
    problems: list[dict[str, Any]] = []
    valid: list[tuple[str, dict[str, str]]] = []
    seen: set[tuple[str, ...]] = set()

    def report(line: int, column: str, problem: str) -> None:
        problems.append({"line": line, "column": column, "problem": problem})

    for line, cells in lines[1:]:
        if len(cells) != len(header):
            report(line, "", "número de colunas errado")
            continue
        row = {"standard_error": "", **dict(zip(header, cells, strict=True))}
        bad = [(c, p) for c in COLUMNS if (p := _cell_problem(row, c, sep)) is not None]
        for column, problem in bad:
            report(line, column, problem)
        if bad:
            continue
        key = classify(row["cultivar"])[1] or ""
        identity = (key, *(row[c] for c in _IDENTITY))
        if identity in seen:
            report(line, "", "medida repetida")
            continue
        seen.add(identity)
        valid.append((key, row))
    return {
        "status": "invalid" if problems else "valid",
        "version": VERSION,
        "rows": len(lines) - 1,
        "valid_rows": len(valid),
        "problems": problems,
        "groups": _groups(valid, genotyped),
        "gate": {
            "min_cultivars": MIN_CULTIVARS,
            "min_publications": MIN_PUBLICATIONS,
            "opens_gate": False,
            "note": NOTE,
        },
    }
