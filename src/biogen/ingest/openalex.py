"""Adaptador OpenAlex (ADR-0009). Campos conforme help.openalex.org (verificado 2026-12-10).

Conteúdo da API é dado não confiável: validado, normalizado e nunca interpretado como
instrução. Metadados OpenAlex são CC0; abstracts não são armazenados.
"""

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlencode

from biogen.ingest.identifiers import normalize_doi, normalize_pmid

API_HOST = "api.openalex.org"
BASE_URL = f"https://{API_HOST}/works"
METADATA_LICENSE = "CC0-1.0"
MAX_PER_PAGE = 100
MAX_TITLE = 2000
_WORK_ID = re.compile(r"^https://openalex\.org/(W\d{1,12})$")
LicenseStatus = Literal["open", "other", "unknown"]


class ParseError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class PublicationRecord:
    openalex_id: str
    title: str
    doi: str | None
    pmid: str | None
    year: int | None
    venue: str | None
    work_type: str | None
    content_license: str | None
    license_status: LicenseStatus
    is_oa: bool | None
    source_url: str
    metadata_license: str = METADATA_LICENSE
    source: str = "openalex"

    def as_row(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class QuarantinedRecord:
    reason: str
    payload: dict[str, Any]


def build_search_url(query: str, *, per_page: int) -> str:
    if not query.strip():
        raise ValueError("consulta vazia")
    if not 1 <= per_page <= MAX_PER_PAGE:
        raise ValueError(f"per_page deve estar entre 1 e {MAX_PER_PAGE}")
    return f"{BASE_URL}?{urlencode({'search': query.strip(), 'per_page': per_page})}"


def build_doi_filter_url(raw: str) -> str:
    """Uma obra pelo DOI (filtro `doi:`; vírgula e barra vertical separam filtros)."""
    doi = normalize_doi(raw)
    if doi is None or any(c in doi for c in ',|"'):
        raise ValueError("DOI inválido")
    return f"{BASE_URL}?{urlencode({'filter': f'doi:{doi}', 'per_page': 1})}"


def _str(v: object) -> str | None:
    return v if isinstance(v, str) and v.strip() else None


def _license_status(code: str | None) -> LicenseStatus:
    if code is None:
        return "unknown"
    return "open" if code.lower().startswith("cc") else "other"


def _summary(work: object) -> dict[str, Any]:
    if not isinstance(work, dict):
        return {"type": type(work).__name__}
    return {k: work.get(k) for k in ("id", "doi", "publication_year") if k in work}


class _Reject(Exception):
    pass


def _dict(v: object) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _validated_year(work: dict[str, Any]) -> int | None:
    year = work.get("publication_year")
    if year is None:
        return None
    if not isinstance(year, int) or isinstance(year, bool):
        raise _Reject("ano com tipo inválido")
    if not 1500 <= year <= datetime.now(UTC).year + 1:
        raise _Reject("ano fora do intervalo")
    return year


def _build(work: dict[str, Any]) -> PublicationRecord:
    m = _WORK_ID.match(str(work.get("id", "")))
    if not m:
        raise _Reject("id OpenAlex inválido")
    title = _str(work.get("title")) or _str(work.get("display_name"))
    if title is None:
        raise _Reject("título ausente")
    if len(title) > MAX_TITLE:
        raise _Reject("título excede tamanho máximo")
    raw_doi = _str(work.get("doi"))
    doi = normalize_doi(raw_doi)
    if raw_doi is not None and doi is None:
        raise _Reject("DOI inválido")
    raw_pmid = _str(_dict(work.get("ids")).get("pmid"))
    pmid = normalize_pmid(raw_pmid)
    if raw_pmid is not None and pmid is None:
        raise _Reject("PMID inválido")
    loc = _dict(work.get("primary_location"))
    is_oa = _dict(work.get("open_access")).get("is_oa")
    lic = _str(loc.get("license"))
    return PublicationRecord(
        openalex_id=m.group(1),
        title=title.strip(),
        doi=doi,
        pmid=pmid,
        year=_validated_year(work),
        venue=_str(_dict(loc.get("source")).get("display_name")),
        work_type=_str(work.get("type")),
        content_license=lic,
        license_status=_license_status(lic),
        is_oa=is_oa if isinstance(is_oa, bool) else None,
        source_url=f"https://openalex.org/{m.group(1)}",
    )


def _parse_one(work: object) -> PublicationRecord | QuarantinedRecord:
    try:
        if not isinstance(work, dict):
            raise _Reject("registro não é objeto")
        return _build(work)
    except _Reject as exc:
        return QuarantinedRecord(str(exc), _summary(work))


def parse_works(body: bytes) -> tuple[list[PublicationRecord], list[QuarantinedRecord]]:
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ParseError("resposta não é JSON UTF-8 válido") from exc
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ParseError("estrutura inesperada: falta lista 'results'")
    ok: list[PublicationRecord] = []
    bad: list[QuarantinedRecord] = []
    for work in data["results"]:
        parsed = _parse_one(work)
        (ok if isinstance(parsed, PublicationRecord) else bad).append(parsed)  # type: ignore[arg-type]
    return ok, bad
