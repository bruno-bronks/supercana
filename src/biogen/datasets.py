"""Manifesto de conjuntos abertos de fenótipo (Sprint 14, etapa 1; INV-73; ADR-0026).

Spec docs/specs/open-dataset-import.md. O manifesto é escrito pelo responsável: licença da
lista fechada com trecho literal, revisor humano e SHA-256 de cada arquivo. Nada aqui usa rede
nem lê o conteúdo dos arquivos além do hash. Texto do conjunto nunca vira instrução.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LICENSES = frozenset({"CC0-1.0", "CC-BY-4.0", "PDDL-1.0", "US-Gov-PD"})  # decisão 1
ROLES = frozenset({"phenotype", "genotype", "other"})
HUMAN_REVIEWER = "humano"
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TEXT = 2000
CHUNK = 1024 * 1024
FIELDS = frozenset(
    {
        "id",
        "title",
        "repository",
        "landing_url",
        "license",
        "license_excerpt",
        "related_publication",
        "files",
        "reviewer",
        "decided",
    }
)
FILE_FIELDS = frozenset({"name", "role", "sha256", "size"})
FILE_OPTIONAL = frozenset({"url", "md5"})
_DOI = re.compile(r"^10\.\d{4,9}/\S{1,200}$")
_ID = re.compile(r"^dataset:doi:(10\.\d{4,9}/\S{1,200})$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_MD5 = re.compile(r"^[0-9a-f]{32}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SLUG_OUT = re.compile(r"[^a-z0-9.]+")


class DatasetError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class DatasetFile:
    name: str
    role: str
    sha256: str
    size: int
    url: str | None = None
    md5: str | None = None


@dataclass(frozen=True, slots=True)
class Manifest:
    id: str
    doi: str
    title: str
    repository: str
    landing_url: str
    license: str
    license_excerpt: str
    related_publication: str | None
    files: tuple[DatasetFile, ...]
    reviewer: str
    decided: str


def slug(doi: str) -> str:
    """Nome de pasta seguro e determinístico para o DOI (minúsculas; separadores viram -)."""
    return _SLUG_OUT.sub("-", doi.casefold()).strip("-")


def dataset_dir(m: Manifest, root: Path) -> Path:
    return root / slug(m.doi)


def _text(row: dict[str, Any], name: str, problems: list[str]) -> str:
    value = row.get(name)
    if not isinstance(value, str):
        problems.append(f"{name}: tipo inválido")
        return ""
    if not value.strip():
        problems.append(f"{name}: texto vazio")
    elif len(value) > MAX_TEXT:
        problems.append(f"{name}: excede {MAX_TEXT} caracteres")
    return value


def _https(value: object) -> bool:
    return isinstance(value, str) and value.startswith("https://") and len(value) <= MAX_TEXT


def _file(n: int, row: object, problems: list[str]) -> DatasetFile | None:
    where = f"files[{n}]"
    if not isinstance(row, dict):
        problems.append(f"{where}: registro não é objeto")
        return None
    unknown = sorted(row.keys() - FILE_FIELDS - FILE_OPTIONAL)
    missing = sorted(FILE_FIELDS - row.keys())
    if unknown:
        problems.append(f"{where}: campos desconhecidos: {', '.join(unknown)}")
    if missing:
        problems.append(f"{where}: campos ausentes: {', '.join(missing)}")
    if unknown or missing:
        return None
    before = len(problems)
    name, role, sha, size = row["name"], row["role"], row["sha256"], row["size"]
    url, md5 = row.get("url"), row.get("md5")
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        problems.append(f"{where}.name: nome inválido")
    if role not in ROLES:
        problems.append(f"{where}.role: opção inválida")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        problems.append(f"{where}.sha256: SHA-256 inválido")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        problems.append(f"{where}.size: inteiro positivo")
    elif size > MAX_FILE_BYTES:
        problems.append(f"{where}.size: acima do limite de {MAX_FILE_BYTES} bytes")
    if url is not None and not _https(url):
        problems.append(f"{where}.url: exige HTTPS")
    if md5 is not None and (not isinstance(md5, str) or not _MD5.fullmatch(md5)):
        problems.append(f"{where}.md5: MD5 inválido")
    if len(problems) > before:
        return None
    return DatasetFile(name, role, sha, size, url, md5)


def parse_manifest(text: str) -> Manifest:
    """Valida o manifesto inteiro e relata todos os problemas de uma vez (INV-73)."""
    try:
        row = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetError("manifesto: JSON inválido") from exc
    if not isinstance(row, dict):
        raise DatasetError("manifesto: registro não é objeto")
    problems: list[str] = []
    unknown, missing = sorted(row.keys() - FIELDS), sorted(FIELDS - row.keys())
    if unknown:
        problems.append(f"campos desconhecidos: {', '.join(unknown)}")
    if missing:
        problems.append(f"campos ausentes: {', '.join(missing)}")
    if problems:
        raise DatasetError("; ".join(problems))
    match = _ID.fullmatch(row["id"]) if isinstance(row["id"], str) else None
    if match is None:
        problems.append("id: deve ser dataset:doi:<doi>")
    title = _text(row, "title", problems)
    repository = _text(row, "repository", problems)
    excerpt = _text(row, "license_excerpt", problems)
    _check_fields(row, problems)
    files = _files(row["files"], problems)
    if problems or match is None:
        raise DatasetError("; ".join(problems))
    return Manifest(
        id=row["id"],
        doi=match.group(1),
        title=title,
        repository=repository,
        landing_url=row["landing_url"],
        license=row["license"],
        license_excerpt=excerpt,
        related_publication=row["related_publication"],
        files=files,
        reviewer=row["reviewer"],
        decided=row["decided"],
    )


def _check_fields(row: dict[str, Any], problems: list[str]) -> None:
    if not _https(row["landing_url"]):
        problems.append("landing_url: exige HTTPS")
    if row["license"] not in LICENSES:
        problems.append("license: fora da lista fechada (" + ", ".join(sorted(LICENSES)) + ")")
    related = row["related_publication"]
    if related is not None and (not isinstance(related, str) or not _DOI.fullmatch(related)):
        problems.append("related_publication: DOI inválido")
    if row["reviewer"] != HUMAN_REVIEWER:
        problems.append("reviewer: exige revisor humano")
    if not isinstance(row["decided"], str) or not _DATE.fullmatch(row["decided"]):
        problems.append("decided: deve ser AAAA-MM-DD")


def _files(rows: object, problems: list[str]) -> tuple[DatasetFile, ...]:
    if not isinstance(rows, list) or not rows:
        problems.append("files: lista vazia")
        return ()
    parsed = [_file(n, f, problems) for n, f in enumerate(rows, 1)]
    files = tuple(f for f in parsed if f is not None)
    if len({f.name for f in files}) < len(files):
        problems.append("files: nomes repetidos")
    return files


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def verify_files(m: Manifest, root: Path) -> None:
    """Confere cada arquivo do manifesto na pasta do conjunto (INV-73): sem link simbólico,
    sem sair da pasta, tamanho dentro do limite e igual ao declarado, SHA-256 igual."""
    folder = dataset_dir(m, root)
    if folder.is_symlink():
        raise DatasetError("pasta do conjunto: link simbólico recusado")
    if not folder.is_dir():
        raise DatasetError(f"pasta do conjunto ausente: {folder}")
    base = folder.resolve()
    problems = []
    for f in m.files:
        path = folder / f.name
        if path.is_symlink():
            problems.append(f"{f.name}: link simbólico recusado")
            continue
        if not path.is_file():
            problems.append(f"{f.name}: arquivo ausente")
            continue
        if path.resolve().parent != base:
            problems.append(f"{f.name}: fora da pasta do conjunto")
            continue
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            problems.append(f"{f.name}: acima do limite de {MAX_FILE_BYTES} bytes")
        elif size != f.size:
            problems.append(f"{f.name}: tamanho difere do manifesto")
        elif _sha256(path) != f.sha256:
            problems.append(f"{f.name}: SHA-256 difere do manifesto")
    if problems:
        raise DatasetError("; ".join(problems))
