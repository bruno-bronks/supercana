"""Vínculos de identidade por evidência (Sprint 15, etapa 2; INV-80, INV-82; ADR-0030).

Spec docs/specs/marker-panel.md, Etapa B. Um vínculo liga a cultivar de uma fonte de observação
(publicação ou conjunto) a uma amostra de um painel importado de outra fonte. Cada linha de
`data/identity/links.jsonl` traz um trecho literal que liga os dois materiais; o trecho é
conferido contra um texto guardado (camada bruta da curadoria) ou um arquivo de conjunto
registrado, e tem de citar a cultivar. Nome igual sozinho não é evidência: quem decide é o
revisor humano, e a máquina só confere que o trecho existe, cita o clone e aponta para uma
amostra desse clone no painel. Vínculo do mesmo conjunto do painel é automático e é recusado
aqui. O lote é atômico: um problema em qualquer linha e nada é gravado. Texto é dado.
"""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from biogen import jats
from biogen.cultivar import CultivarClass, classify
from biogen.curation import Source, mentions
from biogen.dataset_import import looks_like_code, registered_file
from biogen.datasets import DatasetError, read_verified
from biogen.inventory import HUMAN_REVIEWER, Inventory

MAX_BYTES = 1024 * 1024
MAX_LINKS = 10_000
MIN_EXCERPT, MAX_EXCERPT, MAX_SHORT = 10, 2000, 200
FIELDS = frozenset(
    {"source", "cultivar", "panel", "sample", "evidence", "excerpt", "locator", "reviewer",
     "decided"}
)  # fmt: skip
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True, slots=True)
class Link:
    source: str
    cultivar_key: str
    matrix_sha256: str
    sample: str
    evidence_kind: str  # "source" (texto guardado) ou "dataset" (arquivo registrado)
    evidence_ref: str
    excerpt: str
    locator: str
    reviewer: str
    decided: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.source, self.cultivar_key, self.matrix_sha256)

    @property
    def content_sha256(self) -> str:
        fields = [self.sample, self.evidence_kind, self.evidence_ref, self.excerpt, self.locator,
                  self.reviewer, self.decided, *self.key]  # fmt: skip
        return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Context:
    """O que a validação consulta; montado pelo CLI a partir do inventário e da camada bruta."""

    publications: frozenset[str]
    sources: Mapping[str, Source]
    datasets_root: Path


class _Panels:
    def __init__(self, inv: Inventory) -> None:
        self.datasets: dict[str, set[str]] = {}
        self.samples: dict[str, dict[str, str]] = {}  # matriz → amostra → chave
        for row in inv.marker_panels():
            sha = str(row["matrix_sha256"])
            self.datasets.setdefault(sha, set()).add(str(row["dataset"]))
            for c in inv.marker_clones(int(row["id"])):
                self.samples.setdefault(sha, {})[str(c["sample"])] = str(c["cultivar_key"])


def _text(row: Mapping[str, Any], name: str, lo: int, hi: int, out: list[tuple[str, str]]) -> str:
    v = row[name]
    if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
        out.append((name, f"texto de {lo} a {hi} caracteres"))
        return ""
    return v


def _decided(v: object, out: list[tuple[str, str]]) -> None:
    try:
        ok = isinstance(v, str) and bool(_DATE.fullmatch(v)) and bool(date.fromisoformat(v))
    except ValueError:
        ok = False
    if not ok:
        out.append(("decided", "data AAAA-MM-DD inválida"))


def _cultivar(v: object, out: list[tuple[str, str]]) -> str:
    cls, key = classify(v) if isinstance(v, str) else (None, None)
    if cls is not CultivarClass.NAMED or key is None or not looks_like_code(str(v)):
        out.append(("cultivar", "cultivar não identificada"))
        return ""
    return key


def _panel(row: Mapping[str, Any], key: str, panels: _Panels, out: list[tuple[str, str]]) -> str:
    sha, sample = row["panel"], row["sample"]
    if not isinstance(sha, str) or sha not in panels.samples:  # só hashes importados
        out.append(("panel", "painel não importado"))
        return ""
    if row["source"] in panels.datasets[sha]:
        out.append(("source", "mesmo conjunto do painel: o vínculo é automático"))
    clone = panels.samples[sha].get(sample) if isinstance(sample, str) else None
    if clone is None:
        out.append(("sample", "amostra fora do painel"))
    elif key and clone != key:
        out.append(("sample", "amostra é de outro clone no painel"))
    return sha


def _evidence_text(
    ev: object, inv: Inventory, ctx: Context, out: list[tuple[str, str]]
) -> tuple[str, str, str | None]:
    """(tipo, referência, texto) da evidência; texto None se não foi possível conferir."""
    if isinstance(ev, dict) and set(ev) == {"source_sha256"}:
        sha = ev["source_sha256"]
        src = ctx.sources.get(sha) if isinstance(sha, str) else None
        if src is None:
            out.append(("evidence", "texto não guardado na camada bruta"))
            return "source", str(sha), None
        return "source", sha, src.text
    if isinstance(ev, dict) and set(ev) == {"dataset", "file"}:
        ref = f"{ev['dataset']}#{ev['file']}"
        reg = next((d for d in inv.datasets() if d["id"] == ev["dataset"]), None)
        try:
            if reg is None:
                raise DatasetError("conjunto não registrado")
            data = read_verified(ctx.datasets_root, reg["id"], registered_file(reg, ev["file"]))
            return "dataset", ref, data.decode("utf-8").removeprefix("\ufeff")
        except (DatasetError, UnicodeDecodeError, OSError) as exc:
            out.append(("evidence", f"arquivo de conjunto: {exc}"))
            return "dataset", ref, None
    out.append(("evidence", "exige source_sha256, ou dataset e file"))
    return "", "", None


def _line(row: object, inv: Inventory, ctx: Context, panels: _Panels
          ) -> tuple[Link | None, list[tuple[str, str]]]:  # fmt: skip
    if not isinstance(row, dict):
        return None, [("", "linha não é objeto JSON")]
    unknown, missing = sorted(row.keys() - FIELDS), sorted(FIELDS - row.keys())
    if unknown or missing:
        return None, [("", f"campos desconhecidos: {', '.join(unknown)}")] * bool(unknown) + [
            ("", f"campos ausentes: {', '.join(missing)}")
        ] * bool(missing)
    out: list[tuple[str, str]] = []
    if row["reviewer"] != HUMAN_REVIEWER:
        out.append(("reviewer", "exige revisor humano"))
    _decided(row["decided"], out)
    if row["source"] not in ctx.publications:
        out.append(("source", "publicação ou conjunto desconhecido"))
    key = _cultivar(row["cultivar"], out)
    sha = _panel(row, key, panels, out)
    excerpt = _text(row, "excerpt", MIN_EXCERPT, MAX_EXCERPT, out)
    locator = _text(row, "locator", 1, MAX_SHORT, out)
    kind, ref, text = _evidence_text(row["evidence"], inv, ctx, out)
    if excerpt and text is not None and not jats.contains(text, excerpt):
        out.append(("excerpt", "trecho não está na evidência"))
    if excerpt and key and not mentions(excerpt, key):
        out.append(("excerpt", "cultivar não aparece no trecho"))
    if out:
        return None, out
    link = Link(row["source"], key, sha, row["sample"], kind, ref, excerpt, locator,
                row["reviewer"], row["decided"])  # fmt: skip
    return link, []


def validate(data: bytes, inv: Inventory, ctx: Context) -> tuple[list[Link], list[dict[str, Any]]]:
    """Valida o arquivo inteiro; devolve (vínculos, problemas com linha e campo)."""
    if len(data) > MAX_BYTES:
        raise DatasetError(f"vínculos: acima de {MAX_BYTES} bytes")
    try:
        text = data.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as exc:
        raise DatasetError("vínculos: não é UTF-8") from exc
    lines = [(n, raw) for n, raw in enumerate(text.splitlines(), 1) if raw.strip()]
    if not lines:
        raise DatasetError("vínculos: arquivo vazio")
    if len(lines) > MAX_LINKS:
        raise DatasetError(f"vínculos: mais de {MAX_LINKS} linhas")
    panels = _Panels(inv)
    links: list[Link] = []
    problems: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for n, raw in lines:
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            problems.append({"line": n, "field": "", "problem": "JSON inválido"})
            continue
        link, bad = _line(row, inv, ctx, panels)
        problems += [{"line": n, "field": f, "problem": p} for f, p in bad]
        if link is None:
            continue
        if link.key in seen:
            problems.append({"line": n, "field": "", "problem": "vínculo repetido no arquivo"})
            continue
        seen.add(link.key)
        links.append(link)
    return links, problems


def record(inv: Inventory, links: list[Link]) -> int:
    """Grava o lote numa transação (INV-82); devolve quantos eram novos. Nunca sobrescreve."""
    rows = [
        {"source": x.source, "cultivar_key": x.cultivar_key, "matrix_sha256": x.matrix_sha256,
         "sample": x.sample, "evidence_kind": x.evidence_kind, "evidence_ref": x.evidence_ref,
         "excerpt": x.excerpt, "locator": x.locator, "reviewer": x.reviewer,
         "decided": x.decided, "content_sha256": x.content_sha256}
        for x in links
    ]  # fmt: skip
    return inv.add_identity_links(rows)
