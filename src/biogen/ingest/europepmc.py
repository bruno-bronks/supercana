"""Adaptador Europe PMC (Sprint 10; ADR-0019; INV-59).

A documentação web recusou acesso automatizado em 2026-12-21. Os nomes de campo e os
caminhos foram conferidos em respostas reais da API nessa data: `pmcid`, `doi`, `title`,
`pubYear`, `isOpenAccess` e `inEPMC` ("Y"/"N"), `license`; texto completo em
`/{PMCID}/fullTextXML`, que exige `Accept: application/xml`. Conteúdo é dado não confiável.
"""

import json
import re
from dataclasses import dataclass
from urllib.parse import urlencode

from biogen.ingest.identifiers import normalize_doi

API_HOST = "www.ebi.ac.uk"
REST_PATH = "/europepmc/webservices/rest"
MAX_PAGE = 25
MAX_QUERY = 500
MAX_TITLE = 2000
_PMCID = re.compile(r"^PMC\d{1,12}$")
_YEAR = re.compile(r"^\d{4}$")
_UNSAFE_DOI = re.compile(r'[\s"]')


class ParseError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Candidate:
    pmcid: str | None
    doi: str | None
    title: str
    year: int | None
    open_access: bool
    in_epmc: bool
    license: str | None

    def reasons(self) -> list[str]:
        """Motivos de inelegibilidade para guardar texto completo (vazio = elegível)."""
        out = []
        if not self.open_access:
            out.append("sem acesso aberto")
        if not self.in_epmc:
            out.append("texto completo fora do Europe PMC")
        if self.pmcid is None:
            out.append("sem PMCID")
        if self.license is None or not self.license.startswith("cc"):
            out.append("licença ausente ou não Creative Commons")
        return out

    @property
    def eligible(self) -> bool:
        return not self.reasons()


def _search(query: str, page_size: int) -> str:
    params = {"query": query, "format": "json", "resultType": "core", "pageSize": page_size}
    return f"https://{API_HOST}{REST_PATH}/search?{urlencode(params)}"


def build_search_url(query: str, *, page_size: int) -> str:
    q = query.strip()
    if not q or len(q) > MAX_QUERY or any(ord(c) < 32 for c in q):
        raise ValueError("consulta vazia, longa ou com caractere de controle")
    if not 1 <= page_size <= MAX_PAGE:
        raise ValueError(f"page_size deve estar entre 1 e {MAX_PAGE}")
    return _search(f"({q}) AND OPEN_ACCESS:y", page_size)


def safe_doi(raw: str) -> str:
    doi = normalize_doi(raw)
    if doi is None or _UNSAFE_DOI.search(doi):
        raise ValueError("DOI inválido")
    return doi


def build_doi_url(raw: str) -> str:
    return _search(f'DOI:"{safe_doi(raw)}"', 2)


def build_fulltext_url(pmcid: str) -> str:
    if not _PMCID.match(pmcid):
        raise ValueError("PMCID inválido")
    return f"https://{API_HOST}{REST_PATH}/{pmcid}/fullTextXML"


def _text(v: object) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def _candidate(item: dict[str, object]) -> Candidate:
    pmcid = _text(item.get("pmcid"))
    year = _text(item.get("pubYear"))
    lic = _text(item.get("license"))
    title = _text(item.get("title")) or ""
    return Candidate(
        pmcid=pmcid if pmcid and _PMCID.match(pmcid) else None,
        doi=normalize_doi(_text(item.get("doi"))),
        title=title if len(title) <= MAX_TITLE else "",
        year=int(year) if year and _YEAR.match(year) else None,
        open_access=item.get("isOpenAccess") == "Y",
        in_epmc=item.get("inEPMC") == "Y",
        license=lic.lower() if lic else None,
    )


def parse_search(body: bytes) -> list[Candidate]:
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ParseError("resposta não é JSON UTF-8 válido") from exc
    envelope = data.get("resultList") if isinstance(data, dict) else None
    result = envelope.get("result") if isinstance(envelope, dict) else None
    if not isinstance(result, list):
        raise ParseError("estrutura inesperada: falta resultList.result")
    return [_candidate(item) for item in result if isinstance(item, dict)]


def find_doi(candidates: list[Candidate], doi: str) -> Candidate | None:
    return next((c for c in candidates if c.doi == doi), None)
