"""CLI `biogen markers check|import|link` (Sprint 15; INV-78 a INV-80, INV-82; ADR-0029, 0030).

Spec docs/specs/marker-panel.md. Sem rede. `check` lê a matriz de genótipo de um conjunto já
registrado (Sprint 14), aplica o controle de qualidade pré-registrado e mostra as contagens de
cada etapa, os descartes, a quarentena e a amostra sorteada com o hash dela; não grava nada.
`import` só grava com revisor humano e com o hash da amostra que o `check` mostrou para o mesmo
mapeamento e a mesma matriz. Grava a matriz canônica em BIOGEN_MARKERS_DIR/<slug>/<sha>.tsv, o
painel e os clones no inventário, e deixa um evento `markers.imported` na trilha de auditoria.

`link` (etapa 2, ADR-0030) valida o arquivo de vínculos de identidade por evidência inteiro e só
grava se todas as linhas passarem: trecho literal conferido no texto guardado ou no arquivo de
conjunto registrado, cultivar citada no trecho, amostra do mesmo clone no painel e revisor humano.
Audita `markers.linked`.
"""

import argparse
import hashlib
from pathlib import Path

from biogen import identity_links as il
from biogen import markers as mk
from biogen.catalog import Catalog
from biogen.cli_dataset import EXIT_FAIL, EXIT_INVALID, EXIT_OK, Emit, OpenAudit, _read_json
from biogen.config import Settings
from biogen.curation_service import sources
from biogen.datasets import DatasetError
from biogen.ingest.raw_store import RawStore
from biogen.inventory import Inventory, InventoryError
from biogen.kg_build import publication_ref


def add_parser(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    mp = sub.add_parser("markers", help="matrizes de marcadores (Sprint 15)")
    msub = mp.add_subparsers(dest="markers_cmd", required=True)
    ck = msub.add_parser("check", help="lê a matriz e aplica o controle de qualidade; não grava")
    ck.add_argument("--mapping", required=True)
    im = msub.add_parser("import", help="grava o painel conferido (revisor humano)")
    im.add_argument("--mapping", required=True)
    im.add_argument("--reviewer", required=True)
    im.add_argument("--sample-sha256", required=True, help="hash da amostra mostrada pelo check")
    lk = msub.add_parser("link", help="grava vínculos de identidade por evidência (lote atômico)")
    lk.add_argument("--file", required=True, help="JSON Lines, ex.: data/identity/links.jsonl")


def _prepare(args: argparse.Namespace, settings: Settings, inv: Inventory) -> mk.Prepared:
    text = _read_json(Path(args.mapping), "mapeamento").decode("utf-8")
    return mk.prepare(text, inv, Path(settings.datasets_dir))


def _summary(p: mk.Prepared) -> dict[str, object]:
    return {
        "dataset": p.mapping.dataset,
        "reference": p.mapping.reference,
        "reference_version": p.mapping.reference_version,
        "ploidy": p.mapping.ploidy,
        "qc": mk.protocol(),
        "counts": p.counts,
        "quarantined": p.quarantined,
        "matrix_sha256": p.matrix_sha256,
        "mapping_sha256": p.mapping_sha256,
    }


def _check(args: argparse.Namespace, settings: Settings, emit: Emit) -> int:
    with Inventory(Path(settings.inventory_path)) as inv:
        p = _prepare(args, settings, inv)
    emit(
        {
            "status": "completed",
            **_summary(p),
            "dropped": p.dropped,
            "dropped_clones": p.dropped_clones,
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
        panel_id, new = mk.import_panel(inv, p, Path(settings.markers_dir), args.reviewer)
    summary = {**_summary(p), "panel_id": panel_id, "new": new}
    with audit(settings) as log:
        log.append(
            f"markers-import-{p.matrix_sha256[:12]}",
            "markers.imported",
            {**summary, "manifest_sha256": p.manifest_sha256, "file_sha256": p.file_sha256},
        )
    emit({"status": "completed", **summary})
    return EXIT_OK


def _read_links(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise DatasetError("vínculos: arquivo ausente ou link simbólico")
    if path.stat().st_size > il.MAX_BYTES:
        raise DatasetError(f"vínculos: acima de {il.MAX_BYTES} bytes")
    return path.read_bytes()


def _link(args: argparse.Namespace, settings: Settings, emit: Emit, audit: OpenAudit) -> int:
    data = _read_links(Path(args.file))
    with (
        Inventory(Path(settings.inventory_path)) as inv,
        Catalog(Path(settings.catalog_path)) as catalog,
    ):
        pubs = {publication_ref(r)[0] for r in catalog.dump()} | inv.dataset_ids()
        ctx = il.Context(
            frozenset(pubs),
            sources(inv, RawStore(Path(settings.raw_dir))),
            Path(settings.datasets_dir),
        )
        links, problems = il.validate(data, inv, ctx)
        if problems:
            emit({"status": "invalid", "problems": problems})
            return EXIT_INVALID
        inserted = il.record(inv, links)
    sha = hashlib.sha256(data).hexdigest()
    summary = {"links": len(links), "inserted": inserted, "file_sha256": sha}
    with audit(settings) as log:
        log.append(
            f"markers-link-{sha[:12]}",
            "markers.linked",
            {**summary, "keys": [list(x.key) for x in links]},
        )
    emit({"status": "completed", **summary})
    return EXIT_OK


def run(args: argparse.Namespace, settings: Settings, emit: Emit, open_audit: OpenAudit) -> int:
    try:
        if args.markers_cmd == "check":
            return _check(args, settings, emit)
        if args.markers_cmd == "link":
            return _link(args, settings, emit, open_audit)
        return _import(args, settings, emit, open_audit)
    except (DatasetError, InventoryError) as exc:
        emit({"status": "invalid", "error": str(exc)})
        return EXIT_INVALID
    except OSError as exc:
        emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAIL
