"""Camada raw imutável e endereçada por conteúdo (INV-13, docs/data.md)."""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

_SOURCE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_HASH = re.compile(r"^[0-9a-f]{64}$")


class RawStoreError(Exception):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat()


class RawStore:
    def __init__(self, root: Path, clock: Callable[[], str] = _now) -> None:
        self.root = root
        self.clock = clock

    def put(self, body: bytes, *, source: str, url: str) -> str:
        if not _SOURCE.match(source):
            raise RawStoreError(f"nome de fonte inválido: {source!r}")
        digest = hashlib.sha256(body).hexdigest()
        folder = self.root / source
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{digest}.json"
        if not path.exists():
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(body)
            tmp.replace(path)  # escrita atômica; nunca sobrescreve conteúdo diferente
        entry = {
            "sha256": digest,
            "source": source,
            "url": url,
            "retrieved_at": self.clock(),
            "bytes": len(body),
        }
        with (self.root / "manifest.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return digest

    def get(self, digest: str) -> bytes:
        if not _HASH.match(digest):
            raise RawStoreError("identificador raw inválido")
        for path in self.root.glob(f"*/{digest}.json"):
            body = path.read_bytes()
            if hashlib.sha256(body).hexdigest() != digest:
                raise RawStoreError(f"falha de integridade em {path.name}")
            return body
        raise RawStoreError(f"raw {digest} não encontrado")
