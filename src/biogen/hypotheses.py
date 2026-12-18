"""Registro de hipóteses validado contra catálogo e inventário (Sprint 6; INV-37 a INV-39).

Toda hipótese cita evidência que existe localmente, declara as fontes de incerteza e diz
como seria refutada. Revisão por IA nunca aceita uma hipótese: aceitar é decisão humana.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from biogen.jsonl import lines as jsonl_lines

CLASSES = ("documentado", "associação", "hipótese", "validação experimental")
STATUSES = ("proposed", "reviewed-ia", "accepted", "rejected")
REVIEWERS = ("none", "ia", "humano")
UNCERTAINTY = (
    "poliploidia",
    "nome≠material",
    "metadado≠genótipo",
    "ambiente",
    "base/unidade",
    "só título",
    "fonte única",
    "amostra pequena",
    "viés de seleção",
    "espécie conflitante",
)
MAX_TEXT = 2000
FIELDS = (
    "id",
    "statement",
    "class",
    "evidence",
    "uncertainty",
    "refutation",
    "status",
    "reviewer",
    "notes",
)
_ID = re.compile(r"H-\d{3}")
_ENA = re.compile(r"ena:([a-z_]+):([A-Za-z0-9_.]+)")


class HypothesisError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Hypothesis:
    id: str
    statement: str
    cls: str
    evidence: tuple[str, ...]
    uncertainty: tuple[str, ...]
    refutation: str
    status: str
    reviewer: str
    notes: str


def _text(value: object, name: str, *, empty_ok: bool = False) -> str:
    if not isinstance(value, str):
        raise HypothesisError(f"campo não textual: {name}")
    if len(value) > MAX_TEXT:
        raise HypothesisError(f"campo excede tamanho: {name}")
    if not empty_ok and not value.strip():
        raise HypothesisError(f"campo vazio: {name}")
    return value.strip()


def _enum(value: object, name: str) -> str:
    """Campos enumerados são comparados exatamente: sem aparar espaços nem trocar caixa."""
    if not isinstance(value, str):
        raise HypothesisError(f"campo não textual: {name}")
    return value


def _list(value: object, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise HypothesisError(f"lista vazia ou inválida: {name}")
    if not all(isinstance(v, str) for v in value):
        raise HypothesisError(f"item não textual: {name}")
    if len(set(value)) != len(value):
        raise HypothesisError(f"item repetido: {name}")
    return tuple(value)


def _from_obj(obj: object) -> Hypothesis:
    if not isinstance(obj, dict):
        raise HypothesisError("registro não é objeto")
    missing = sorted(set(FIELDS) - set(obj))
    if missing:
        raise HypothesisError(f"campos ausentes: {', '.join(missing)}")
    extra = sorted(set(obj) - set(FIELDS))
    if extra:
        raise HypothesisError(f"campos desconhecidos: {', '.join(extra)}")
    return Hypothesis(
        id=_enum(obj["id"], "id"),
        statement=_text(obj["statement"], "statement"),
        cls=_enum(obj["class"], "class"),
        evidence=_list(obj["evidence"], "evidence"),
        uncertainty=_list(obj["uncertainty"], "uncertainty"),
        refutation=_text(obj["refutation"], "refutation"),
        status=_enum(obj["status"], "status"),
        reviewer=_enum(obj["reviewer"], "reviewer"),
        notes=_text(obj["notes"], "notes", empty_ok=True),
    )


def parse(text: str) -> list[Hypothesis]:
    out: list[Hypothesis] = []
    for n, line in enumerate(jsonl_lines(text), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise HypothesisError(f"linha {n}: JSON inválido") from exc
        try:
            out.append(_from_obj(obj))
        except HypothesisError as exc:
            raise HypothesisError(f"linha {n}: {exc}") from exc
    return out


def _resolves(ref: str, publications: set[str], accessions: set[tuple[str, str]]) -> bool:
    if ref.startswith("pub:"):
        return ref in publications
    m = _ENA.fullmatch(ref)
    return m is not None and (m.group(1), m.group(2)) in accessions


def _check(h: Hypothesis, publications: set[str], accessions: set[tuple[str, str]]) -> None:
    if not _ID.fullmatch(h.id):
        raise HypothesisError("id inválido")
    if h.cls not in CLASSES:
        raise HypothesisError(f"classe desconhecida: {h.cls}")
    if h.status not in STATUSES:
        raise HypothesisError(f"status desconhecido: {h.status}")
    if h.reviewer not in REVIEWERS:
        raise HypothesisError(f"revisor desconhecido: {h.reviewer}")
    unknown = sorted(set(h.uncertainty) - set(UNCERTAINTY))
    if unknown:
        raise HypothesisError(f"incerteza fora do vocabulário: {', '.join(unknown)}")
    _check_rules(h, publications, accessions)


def _check_rules(h: Hypothesis, publications: set[str], accessions: set[tuple[str, str]]) -> None:
    for ref in h.evidence:
        if not _resolves(ref, publications, accessions):
            raise HypothesisError(f"evidência inexistente: {ref}")
    pubs = [r for r in h.evidence if r.startswith("pub:")]
    # documentado: fato de fonte resolvível (título no catálogo ou metadado ENA; R-24)
    if h.cls == "associação" and len(pubs) < 2:
        raise HypothesisError("associação exige 2 publicações distintas")
    if h.cls in {"documentado", "associação"} and pubs and "só título" not in h.uncertainty:
        raise HypothesisError("evidência de catálogo é só título: declarar 'só título'")
    if h.cls == "validação experimental" and (h.status, h.reviewer) != ("accepted", "humano"):
        raise HypothesisError("validação experimental exige aceite humano")
    if h.status == "accepted" and h.reviewer != "humano":
        raise HypothesisError("aceite exige revisor humano")
    if h.status == "proposed" and h.reviewer != "none":
        raise HypothesisError("proposta não tem revisor")
    if h.status == "reviewed-ia" and h.reviewer != "ia":
        raise HypothesisError("reviewed-ia exige revisor ia")


def validate(
    entries: Iterable[Hypothesis],
    publications: set[str],
    accessions: set[tuple[str, str]],
) -> list[Hypothesis]:
    """Valida o registro inteiro; qualquer erro rejeita tudo (atômico)."""
    items = list(entries)
    seen: set[str] = set()
    for h in items:
        try:
            _check(h, publications, accessions)
        except HypothesisError as exc:
            raise HypothesisError(f"{h.id}: {exc}") from exc
        if h.id in seen:
            raise HypothesisError(f"{h.id}: id repetido")
        seen.add(h.id)
    return items


def summary(items: Iterable[Hypothesis]) -> dict[str, Any]:
    hs = list(items)

    def count(attr: str, keys: tuple[str, ...]) -> dict[str, int]:
        return {k: sum(getattr(h, attr) == k for h in hs) for k in keys}

    return {
        "hypotheses": len(hs),
        "by_class": count("cls", CLASSES),
        "by_status": count("status", STATUSES),
        "ids": [h.id for h in hs],
    }


def as_dict(h: Hypothesis) -> Mapping[str, Any]:
    return {
        "id": h.id,
        "statement": h.statement,
        "class": h.cls,
        "evidence": list(h.evidence),
        "uncertainty": list(h.uncertainty),
        "refutation": h.refutation,
        "status": h.status,
        "reviewer": h.reviewer,
        "notes": h.notes,
    }
