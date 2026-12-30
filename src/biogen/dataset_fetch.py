"""`biogen dataset fetch`: download de conjuntos abertos com allowlist fixa (Sprint 14, etapa 2b).

Spec docs/specs/open-dataset-import.md (decisão 4); INV-77; ADR-0028. Só os hosts abaixo, fixos
no código e confirmados em 2026-12-30 por requisição HEAD sem credencial:

- `ndownloader.figshare.com` (Figshare e Ag Data Commons) responde 302 para uma URL pré-assinada
  em `s3-us-east-2.amazonaws.com`, num bucket `figshare-production-...`;
- `zenodo.org` serve o arquivo direto (200).

O host do S3 é compartilhado por qualquer cliente da AWS: ele só é aceito como destino de
redirecionamento vindo do ndownloader e com caminho no bucket de produção do Figshare. A URL
pré-assinada carrega assinatura e credencial temporária do Figshare; ela nunca é gravada no
recibo, na auditoria nem na saída (só o host final). Nenhum cookie, token ou credencial nosso é
enviado. O arquivo só é gravado se o MD5 publicado (quando houver) e o SHA-256 do manifesto
baterem, numa gravação atômica que nunca sobrescreve arquivo existente.
"""

import contextlib
import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from biogen.datasets import MAX_FILE_BYTES, RECEIPT, DatasetFile, Manifest, dataset_dir
from biogen.ingest.http import HttpError, HttpLimits, SafeHttpClient
from biogen.policy import PolicyViolation

__all__ = ["MAX_FILE_BYTES", "RECEIPT"]

FIGSHARE = "ndownloader.figshare.com"
ZENODO = "zenodo.org"
FIGSHARE_S3 = "s3-us-east-2.amazonaws.com"
FIGSHARE_BUCKET_PREFIX = "figshare-production-"
START_HOSTS = frozenset({FIGSHARE, ZENODO})
ALLOWED_HOSTS = START_HOSTS | {FIGSHARE_S3}
ACCEPT = "application/octet-stream"
FETCH_LIMITS = HttpLimits(timeout=60.0, max_bytes=MAX_FILE_BYTES, max_redirects=2, min_interval=1.0)


def redirect_ok(origin: str, target: str) -> bool:
    """Único redirecionamento aceito: ndownloader → bucket de produção do Figshare no S3."""
    src, dst = urlsplit(origin), urlsplit(target)
    if src.hostname != FIGSHARE or dst.scheme != "https" or dst.hostname != FIGSHARE_S3:
        return False
    bucket = dst.path.split("/")[1] if dst.path.startswith("/") else ""
    return bucket.startswith(FIGSHARE_BUCKET_PREFIX) and len(bucket) > len(FIGSHARE_BUCKET_PREFIX)


def make_client() -> SafeHttpClient:
    return SafeHttpClient(ALLOWED_HOSTS, limits=FETCH_LIMITS)


def _write_new(path: Path, data: bytes) -> None:
    """Grava num temporário da mesma pasta e cria o destino por link; falha se ele existir."""
    fd, tmp = tempfile.mkstemp(prefix=".fetch-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.link(tmp, path)  # FileExistsError se o destino apareceu: nunca sobrescreve
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)


class _Refused(Exception):
    """Recusa de um arquivo: nada dele é gravado; o motivo vai para o resultado."""


def _check_start(f: DatasetFile, path: Path) -> str | None:
    """Recusa antes da rede; devolve "present" se o arquivo já está lá com o hash certo."""
    host = urlsplit(f.url or "").hostname
    if host not in START_HOSTS:
        raise _Refused(f"host de início fora da allowlist: {host}")
    if path.is_symlink():
        raise _Refused("link simbólico recusado")
    if not path.exists():
        return None
    same = (
        f.sha256 != ""
        and path.stat().st_size == f.size  # só lê o arquivo se o tamanho bater
        and hashlib.sha256(path.read_bytes()).hexdigest() == f.sha256
    )
    if not same:
        raise _Refused("arquivo existente difere; não sobrescrevo")
    return "present"


def _download(f: DatasetFile, client: SafeHttpClient, out: dict[str, Any]) -> bytes:
    final: list[str] = [f.url or ""]

    def follow(origin: str, target: str) -> bool:
        allowed = redirect_ok(origin, target)
        if allowed:
            final.append(target)
        return allowed

    try:
        body = client.get(f.url or "", accept=ACCEPT, redirect_ok=follow).body
    except (HttpError, PolicyViolation) as exc:
        raise _Refused(str(exc)) from None
    sha = hashlib.sha256(body).hexdigest()
    # MD5 só confere o hash publicado pelo repositório; a integridade fica com o SHA-256.
    md5 = hashlib.md5(body, usedforsecurity=False).hexdigest()
    md5_ok = None if f.md5 is None else md5 == f.md5
    out |= {"final_host": urlsplit(final[-1]).hostname, "size": len(body), "sha256": sha,
            "md5_ok": md5_ok}  # fmt: skip
    if md5_ok is False:
        raise _Refused("MD5 difere do publicado pelo repositório")
    return body


def _one(f: DatasetFile, folder: Path, client: SafeHttpClient) -> dict[str, Any]:
    out: dict[str, Any] = {"name": f.name}
    if f.url is None:
        return {**out, "status": "manual"}
    out["host"] = urlsplit(f.url).hostname
    path = folder / f.name
    try:
        if _check_start(f, path) == "present":
            return {**out, "status": "present", "sha256": f.sha256}
        body = _download(f, client, out)
        if f.sha256 == "":
            return {**out, "status": "pending"}
        if len(body) != f.size or out["sha256"] != f.sha256:
            raise _Refused("SHA-256 baixado difere do manifesto")
        try:
            _write_new(path, body)
        except FileExistsError:
            raise _Refused("arquivo existente difere; não sobrescrevo") from None
    except _Refused as exc:
        return {**out, "status": "error", "error": str(exc)}
    return {**out, "status": "fetched"}


def fetch(
    m: Manifest, root: Path, client: SafeHttpClient, *, clock: Callable[[], str]
) -> list[dict[str, Any]]:
    """Baixa os arquivos com `url` do manifesto para a pasta do conjunto (INV-77).

    Cada arquivo é independente: erro em um não grava nada dele e não impede os outros.
    O recibo local `fetch-receipt.json` registra o que foi baixado nesta execução.
    """
    folder = dataset_dir(m, root)
    if folder.is_symlink():
        raise ValueError("pasta do conjunto: link simbólico recusado")
    folder.mkdir(parents=True, exist_ok=True)
    results = [_one(f, folder, client) for f in m.files]
    receipt = {"id": m.id, "fetched_at": clock(), "files": results}
    tmp = folder / f".{RECEIPT}.tmp"
    tmp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, folder / RECEIPT)
    return results
