"""CLI `biogen dataset register|check|import|fetch` (Sprint 14; INV-73 a INV-77; ADR-0026 a 0028).

Spec docs/specs/open-dataset-import.md. Sem rede: lê o manifesto escrito pelo responsável,
confere os arquivos já colocados em BIOGEN_DATASETS_DIR/<slug do DOI>/ e registra o conjunto.
O registro é imutável (o mesmo id com outro manifesto é recusado) e cada execução bem-sucedida
deixa um evento `dataset.registered` na trilha de auditoria. Recusa não grava nada.

`check` monta as observações a partir do mapeamento sem gravar nada e mostra a amostra sorteada
de 20 linhas com o hash dela. `import` só grava com revisor humano e com o hash da amostra que o
`check` mostrou para o mesmo mapeamento e os mesmos arquivos (etapa 2a, ADR-0027).

`fetch` é o único que usa rede e exige BIOGEN_INGEST_NETWORK_ENABLED=true: baixa só de hosts
fixos no código (Figshare e Zenodo), sem credencial, e grava só arquivo com hash conferido
(etapa 2b, ADR-0028, INV-77).
"""

import argparse
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from biogen import dataset_fetch
from biogen import dataset_import as di
from biogen.audit import AuditLog
from biogen.config import Settings
from biogen.datasets import DatasetError, parse_manifest, verify_files
from biogen.inventory import Inventory, InventoryError

EXIT_OK, EXIT_INVALID, EXIT_NETWORK_OFF, EXIT_FAIL = 0, 2, 4, 5
NETWORK_OFF = "rede de ingestão desabilitada (BIOGEN_INGEST_NETWORK_ENABLED=false)"
MAX_MANIFEST_BYTES = 256 * 1024  # vale também para o mapeamento
Emit = Callable[[dict[str, object]], None]
OpenAudit = Callable[[Settings], AuditLog]


def add_parser(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    ds = sub.add_parser("dataset", help="conjuntos abertos de fenótipo (Sprint 14)")
    dsub = ds.add_subparsers(dest="dataset_cmd", required=True)
    rg = dsub.add_parser("register", help="confere arquivos e registra o manifesto (sem rede)")
    rg.add_argument("--manifest", required=True)
    ck = dsub.add_parser("check", help="monta as observações e sorteia a amostra; não grava")
    ck.add_argument("--mapping", required=True)
    im = dsub.add_parser("import", help="grava as observações conferidas (revisor humano)")
    im.add_argument("--mapping", required=True)
    im.add_argument("--reviewer", required=True)
    im.add_argument("--sample-sha256", required=True, help="hash da amostra mostrada pelo check")
    fe = dsub.add_parser("fetch", help="baixa arquivos do manifesto (rede; allowlist fixa)")
    fe.add_argument("--manifest", required=True)


def _read_json(path: Path, what: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise DatasetError(f"{what}: arquivo ausente ou link simbólico")
    if path.stat().st_size > MAX_MANIFEST_BYTES:
        raise DatasetError(f"{what}: acima de {MAX_MANIFEST_BYTES} bytes")
    data = path.read_bytes()
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DatasetError(f"{what}: não é UTF-8") from exc
    return data


def _prepare(args: argparse.Namespace, settings: Settings, inv: Inventory) -> di.Prepared:
    text = _read_json(Path(args.mapping), "mapeamento").decode("utf-8")
    return di.prepare(text, inv, Path(settings.datasets_dir))


def _check(args: argparse.Namespace, settings: Settings, emit: Emit) -> int:
    with Inventory(Path(settings.inventory_path)) as inv:
        p = _prepare(args, settings, inv)
    emit(
        {
            "status": "completed",
            "dataset": p.mapping.dataset,
            "lines": p.lines,
            "valid": len(p.records),
            "quarantined": p.quarantined,
            "groups": p.groups,
            "mapping_sha256": p.mapping_sha256,
            "seed": p.seed,
            "sample": p.sample,
            "sample_sha256": p.sample_sha256,
        }
    )
    return EXIT_OK


def _import(args: argparse.Namespace, settings: Settings, emit: Emit, audit: OpenAudit) -> int:
    with Inventory(Path(settings.inventory_path)) as inv:
        p = _prepare(args, settings, inv)
        if p.sample_sha256 != args.sample_sha256:
            raise DatasetError("amostra difere da mostrada pelo check; rode o check e leia de novo")
        inserted = di.import_records(inv, p, args.reviewer)
    summary = {"valid": len(p.records), "inserted": inserted, "quarantined": p.quarantined}
    with audit(settings) as log:
        log.append(
            f"dataset-import-{p.mapping_sha256[:12]}",
            "dataset.imported",
            {
                **summary,
                "dataset": p.mapping.dataset,
                "manifest_sha256": p.manifest_sha256,
                "mapping_sha256": p.mapping_sha256,
                "files": p.files,
            },
        )
    emit({"status": "completed", "dataset": p.mapping.dataset, **summary})
    return EXIT_OK


def _register(args: argparse.Namespace, settings: Settings, emit: Emit, audit: OpenAudit) -> int:
    data = _read_json(Path(args.manifest), "manifesto")
    m = parse_manifest(data.decode("utf-8"))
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


def _fetch(args: argparse.Namespace, settings: Settings, emit: Emit, audit: OpenAudit) -> int:
    if not settings.ingest_network_enabled:
        emit({"status": "error", "error": NETWORK_OFF})
        return EXIT_NETWORK_OFF
    data = _read_json(Path(args.manifest), "manifesto")
    m = parse_manifest(data.decode("utf-8"), pending_ok=True)
    results = dataset_fetch.fetch(
        m, Path(settings.datasets_dir), dataset_fetch.make_client(), clock=_now
    )
    urls = {f.name: f.url for f in m.files}
    with audit(settings) as log:  # URL do manifesto; nunca a pré-assinada do redirecionamento
        log.append(
            f"dataset-fetch-{hashlib.sha256(data).hexdigest()[:12]}",
            "dataset.fetched",
            {"dataset": m.id, "files": [{**r, "url": urls[r["name"]]} for r in results]},
        )
    ok = all(r["status"] != "error" for r in results)
    emit({"status": "completed" if ok else "failed", "dataset": m.id, "files": results})
    return EXIT_OK if ok else EXIT_FAIL


def _now() -> str:
    return datetime.now(UTC).isoformat()


def run(args: argparse.Namespace, settings: Settings, emit: Emit, open_audit: OpenAudit) -> int:
    try:
        if args.dataset_cmd == "check":
            return _check(args, settings, emit)
        if args.dataset_cmd == "fetch":
            return _fetch(args, settings, emit, open_audit)
        if args.dataset_cmd == "import":
            return _import(args, settings, emit, open_audit)
        return _register(args, settings, emit, open_audit)
    except (DatasetError, InventoryError) as exc:
        emit({"status": "invalid", "error": str(exc)})
        return EXIT_INVALID
    except OSError as exc:
        emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
