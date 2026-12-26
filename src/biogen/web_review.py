"""Revisão de curadoria pelo navegador: lista e grava lotes (Sprint 11, etapa 4b).

INV-63 e INV-64. Os rascunhos ficam num diretório fixo; só nomes simples `*.jsonl` são aceitos.
Rascunho inválido aparece só com a contagem de problemas, nunca com linhas para confirmar. Ao
gravar, o arquivo é lido de novo e precisa ter o mesmo SHA-256 exibido e as mesmas pendências;
cada linha pendente exige uma decisão explícita (não há padrão).
"""

import hashlib
import re
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

from biogen import curation_service as svc
from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.ingest.raw_store import RawStore
from biogen.inventory import Inventory

DRAFT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.jsonl")
MAX_DRAFT_BYTES = 5 * 1024 * 1024
MAX_DRAFTS = 50
DECISIONS = ("confirmed", "rejected", "skipped")
Ctx = tuple[Inventory, Catalog, RawStore]


class ReviewError(Exception):
    def __init__(self, status: HTTPStatus, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class CurationStore:
    drafts_dir: Path
    open_ctx: Callable[[], AbstractContextManager[Ctx]]
    open_audit: Callable[[], AbstractContextManager[AuditLog]]

    def __post_init__(self) -> None:
        self._lock = threading.Lock()

    def _files(self) -> list[Path]:
        if not self.drafts_dir.is_dir():
            return []
        return sorted(p for p in self.drafts_dir.iterdir() if p.suffix == ".jsonl")[:MAX_DRAFTS]

    def _read(self, path: Path) -> bytes | None:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_DRAFT_BYTES:
            return None
        return path.read_bytes()

    def drafts(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        with self.open_ctx() as (inv, catalog, store):
            for path in self._files():
                if not DRAFT_NAME.fullmatch(path.name):
                    continue
                data = self._read(path)
                if data is None:
                    out.append({"name": path.name, "status": "unreadable"})
                    continue
                try:
                    p = svc.prepare(data, inv, catalog, store)
                except (UnicodeDecodeError, ValueError):
                    out.append({"name": path.name, "status": "invalid", "problems": 1})
                    continue
                if p.problems:  # INV-64: nada de inválido para confirmar
                    out.append(
                        {"name": path.name, "status": "invalid", "problems": len(p.problems)}
                    )
                    continue
                out.append(
                    {
                        "name": path.name,
                        "status": "valid",
                        "draft_sha256": p.draft_sha256,
                        "rows": p.total,
                        "already_recorded": p.already_recorded,
                        "pending": [svc.card(r, p.titles.get(r["publication"])) for r in p.pending],
                    }
                )
        return out

    def review(
        self, name: str, draft_sha256: str, decisions: list[str], reviewer: str
    ) -> dict[str, Any]:
        if not DRAFT_NAME.fullmatch(name):
            raise ReviewError(HTTPStatus.NOT_FOUND, "rascunho não encontrado")
        path = self.drafts_dir / name
        with self._lock, self.open_ctx() as (inv, catalog, store):
            data = self._read(path) if path.parent == self.drafts_dir else None
            if data is None:
                raise ReviewError(HTTPStatus.NOT_FOUND, "rascunho não encontrado")
            if hashlib.sha256(data).hexdigest() != draft_sha256:
                raise ReviewError(
                    HTTPStatus.CONFLICT, "o rascunho mudou desde que foi exibido; recarregue"
                )
            p = svc.prepare(data, inv, catalog, store)
            if p.problems:
                raise ReviewError(HTTPStatus.CONFLICT, "rascunho inválido não pode ser revisado")
            if len(decisions) != len(p.pending):
                raise ReviewError(
                    HTTPStatus.CONFLICT, "as pendências mudaram desde a exibição; recarregue"
                )
            if any(d not in DECISIONS for d in decisions):
                raise ReviewError(
                    HTTPStatus.BAD_REQUEST, "cada medida exige confirmed, rejected ou skipped"
                )
            confirmed = [r for r, d in zip(p.pending, decisions, strict=True) if d == "confirmed"]
            counts = {d: decisions.count(d) for d in DECISIONS} | {"not_reviewed": 0}
            with self.open_audit() as audit:
                return svc.commit(
                    p, confirmed, counts, reviewer=reviewer, channel="web", inv=inv, audit=audit
                )
