"""CLI `biogen dataset register` (Sprint 14, etapa 1; INV-73; ADR-0026).

Spec docs/specs/open-dataset-import.md. Sem rede: lê o manifesto escrito pelo responsável,
confere os arquivos já colocados em BIOGEN_DATASETS_DIR/<slug do DOI>/ e registra o conjunto.
O registro é imutável (o mesmo id com outro manifesto é recusado) e cada execução bem-sucedida
deixa um evento `dataset.registered` na trilha de auditoria. Recusa não grava nada.
"""

import argparse
import hashlib
from collections.abc import Callable
from pathlib import Path

from biogen.audit import AuditLog
from biogen.config import Settings
from biogen.datasets import DatasetError, parse_manifest, verify_files
from biogen.inventory import Inventory, InventoryError

EXIT_OK, EXIT_INVALID, EXIT_FAIL = 0, 2, 5
MAX_MANIFEST_BYTES = 256 * 1024
Emit = Callable[[dict[str, object]], None]
OpenAudit = Callable[[Settings], AuditLog]


def add_parser(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    ds = sub.add_parser("dataset", help="conjuntos abertos de fenótipo (Sprint 14)")
    dsub = ds.add_subparsers(dest="dataset_cmd", required=True)
    rg = dsub.add_parser("register", help="confere arquivos e registra o manifesto (sem rede)")
    rg.add_argument("--manifest", required=True)


def _register(args: argparse.Namespace, settings: Settings, emit: Emit, audit: OpenAudit) -> int:
    path = Path(args.manifest)
    if path.is_symlink() or not path.is_file():
        raise DatasetError("manifesto: arquivo ausente ou link simbólico")
    if path.stat().st_size > MAX_MANIFEST_BYTES:
        raise DatasetError(f"manifesto: acima de {MAX_MANIFEST_BYTES} bytes")
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DatasetError("manifesto: não é UTF-8") from exc
    m = parse_manifest(text)
    verify_files(m, Path(settings.datasets_dir))
    sha = hashlib.sha256(data).hexdigest()
    with Inventory(Path(settings.inventory_path)) as inv:
        registered = inv.register_dataset(m, sha)
    files = [{"name": f.name, "role": f.role, "sha256": f.sha256} for f in m.files]
    payload = {"registered": registered, "license": m.license, "manifest_sha256": sha}
    with audit(settings) as log:
        log.append(f"dataset-{sha[:12]}", "dataset.registered", {**payload, "files": files})
    emit({"status": "completed", "id": m.id, "registered": registered})
    return EXIT_OK


def run(args: argparse.Namespace, settings: Settings, emit: Emit, open_audit: OpenAudit) -> int:
    try:
        return _register(args, settings, emit, open_audit)
    except (DatasetError, InventoryError) as exc:
        emit({"status": "invalid", "error": str(exc)})
        return EXIT_INVALID
    except OSError as exc:
        emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
