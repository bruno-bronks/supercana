"""Adaptador ENA Portal API, só metadados (ADR-0013, INV-28, INV-29).

Formato verificado na própria API em 2026-12-14: `search` devolve uma lista JSON de
objetos com valores textuais; `offset` não é aceito, `limit=0` devolve tudo. Conteúdo da
API é dado não confiável: validado, limitado e nunca interpretado como instrução.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

from biogen.cultivar import Cultivar, resolve
from biogen.ingest.openalex import QuarantinedRecord

API_HOST = "www.ebi.ac.uk"
SEARCH_PATH = "/ena/portal/api/search"
TAXON_ROOT = 4546  # gênero Saccharum, confirmado na API (result=taxon) em 2026-12-14
MAX_FIELD = 500
SOURCE = "ena"

FIELDS: dict[str, tuple[str, ...]] = {
    "taxon": ("tax_id", "scientific_name", "rank", "lineage"),
    "study": ("study_accession", "study_title", "tax_id", "scientific_name", "first_public"),
    "sample": (
        "sample_accession",
        "tax_id",
        "scientific_name",
        "cultivar",
        "variety",
        "strain",
        "isolate",
        "country",
        "collection_date",
        "tissue_type",
        "dev_stage",
        "study_accession",
    ),
    "read_run": (
        "run_accession",
        "sample_accession",
        "study_accession",
        "tax_id",
        "scientific_name",
        "cultivar",
        "library_strategy",
        "library_source",
        "instrument_platform",
        "base_count",
        "first_public",
    ),
    "assembly": (
        "assembly_accession",
        "assembly_name",
        "assembly_level",
        "genome_representation",
        "tax_id",
        "scientific_name",
        "cultivar",
        "study_accession",
        "sample_accession",
        "base_count",
        "first_created",
    ),
}
KINDS = tuple(FIELDS)

_STUDY = re.compile(r"PRJ[EDN][A-Z]\d+|[EDS]RP\d+")
_SAMPLE = re.compile(r"SAM[EDN][A-Z]?\d+|[EDS]RS\d+")
_ACCESSION: dict[str, tuple[str, re.Pattern[str]]] = {
    "taxon": ("tax_id", re.compile(r"\d{1,9}")),
    "study": ("study_accession", _STUDY),
    "sample": ("sample_accession", _SAMPLE),
    "read_run": ("run_accession", re.compile(r"[EDS]RR\d+")),
    "assembly": ("assembly_accession", re.compile(r"GCA_\d{9}(\.\d+)?")),
}
_REFS = {"study_accession": _STUDY, "sample_accession": _SAMPLE}
_STRATEGY = {"read_run": "library_strategy", "assembly": "assembly_level"}
_TAX_ID = re.compile(r"\d{1,9}")


class EnaParseError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class EnaRecord:
    kind: str
    accession: str
    tax_id: int
    scientific_name: str | None
    cultivar: Cultivar
    study: str | None
    sample: str | None
    strategy: str | None
    fields: dict[str, str] = field(default_factory=dict)


def build_search_url(kind: str, *, tax_root: int = TAXON_ROOT) -> str:
    if kind not in FIELDS:
        raise ValueError(f"tipo ENA desconhecido: {kind!r}")
    if not 1 <= tax_root <= 999_999_999:
        raise ValueError("tax_id raiz inválido")
    params = {
        "result": kind,
        "query": f"tax_tree({tax_root})",
        "fields": ",".join(FIELDS[kind]),
        "format": "json",
        "limit": "0",
    }
    return f"https://{API_HOST}{SEARCH_PATH}?{urlencode(params)}"


def source_url(rec: EnaRecord) -> str:
    acc = f"Taxon:{rec.accession}" if rec.kind == "taxon" else rec.accession
    return f"https://{API_HOST}/ena/browser/view/{acc}"


class _Reject(Exception):
    pass


def _clean(kind: str, row: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in FIELDS[kind]:
        value = row.get(name)
        if value is None:
            continue
        if not isinstance(value, str):
            raise _Reject(f"campo não textual: {name}")
        if len(value) > MAX_FIELD:
            raise _Reject(f"campo excede tamanho: {name}")
        if value.strip():
            out[name] = value.strip()
    return out


def _build(kind: str, row: dict[str, Any]) -> EnaRecord:
    f = _clean(kind, row)
    acc_field, acc_re = _ACCESSION[kind]
    accession = f.get(acc_field, "")
    if not acc_re.fullmatch(accession):
        raise _Reject("accession inválida")
    tax = f.get("tax_id", "")
    if not _TAX_ID.fullmatch(tax):
        raise _Reject("tax_id inválido")
    for ref, ref_re in _REFS.items():
        if ref != acc_field and ref in f and not ref_re.fullmatch(f[ref]):
            raise _Reject(f"referência inválida: {ref}")
    name = f.get("scientific_name")
    return EnaRecord(
        kind=kind,
        accession=accession,
        tax_id=int(tax),
        scientific_name=name,
        cultivar=resolve(f.get("cultivar"), f.get("variety"), name),
        study=f.get("study_accession"),
        sample=f.get("sample_accession"),
        strategy=f.get(_STRATEGY.get(kind, "")),
        fields=f,
    )


def _summary(kind: str, row: object) -> dict[str, Any]:
    if not isinstance(row, dict):
        return {"kind": kind, "type": type(row).__name__}
    acc = row.get(_ACCESSION[kind][0])
    return {"kind": kind, "accession": str(acc)[:64] if acc is not None else None}


def parse_records(kind: str, body: bytes) -> tuple[list[EnaRecord], list[QuarantinedRecord]]:
    if kind not in FIELDS:
        raise ValueError(f"tipo ENA desconhecido: {kind!r}")
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EnaParseError("resposta não é JSON UTF-8 válido") from exc
    if not isinstance(data, list):
        raise EnaParseError("estrutura inesperada: a resposta não é uma lista")
    ok: list[EnaRecord] = []
    bad: list[QuarantinedRecord] = []
    for row in data:
        try:
            if not isinstance(row, dict):
                raise _Reject("registro não é objeto")
            ok.append(_build(kind, row))
        except _Reject as exc:
            bad.append(QuarantinedRecord(str(exc), _summary(kind, row)))
    return ok, bad
