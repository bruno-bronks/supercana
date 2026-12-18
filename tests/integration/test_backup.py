"""Backup, verificação e restauração em pasta nova (Sprint 8, INV-50, INV-51). Sem rede."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from biogen import backup, kg_store
from biogen.audit import AuditLog
from biogen.backup import BackupError
from biogen.catalog import Catalog
from biogen.config import Settings
from biogen.ingest.ena import parse_records
from biogen.inventory import Inventory
from biogen.kg import KnowledgeGraph
from biogen.snapshot import build
from tests.integration.test_catalog_exact import SHA, rec


def stamp() -> str:
    return "20261217T120000Z"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    src = tmp_path / "src"
    rows = [{"assembly_accession": "GCA_000000001", "tax_id": "1", "cultivar": "SP80-3280"}]
    ok, _ = parse_records("assembly", json.dumps(rows).encode())
    with Inventory(src / "var" / "inventory.sqlite") as inv:
        inv.upsert(ok, inv.start_harvest("assembly", "https://x", "a" * 64))
    with Catalog(src / "var" / "catalog.sqlite") as cat:
        cat.upsert(rec(doi="10.1/a"), cat.start_run("openalex", "q", raw_sha256=SHA))
    kg_store.save(KnowledgeGraph(), src / "var" / "kg.sqlite")
    raw = src / "data" / "raw" / "openalex"
    raw.mkdir(parents=True)
    (raw / "ab.json").write_bytes(b'{"x": 1}')
    with AuditLog(src / "var" / "audit.jsonl", clock=lambda: "T") as log:
        log.append("r", "e", {"t": "a b"})
    return Settings(
        audit_path=str(src / "var" / "audit.jsonl"),
        catalog_path=str(src / "var" / "catalog.sqlite"),
        inventory_path=str(src / "var" / "inventory.sqlite"),
        kg_path=str(src / "var" / "kg.sqlite"),
        cache_path=str(src / "var" / "cache.sqlite"),  # ausente: fica fora do backup
        raw_dir=str(src / "data" / "raw"),
    )


def test_create_writes_manifest_last_and_verifies(settings: Settings, tmp_path: Path) -> None:
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    assert dest == tmp_path / "bk" / "backup-20261217T120000Z"
    paths = [f["path"] for f in manifest["files"]]
    assert paths == sorted(paths)
    assert paths == [
        "audit/audit.jsonl",
        "raw/openalex/ab.json",
        "stores/catalog.sqlite",
        "stores/inventory.sqlite",
        "stores/kg.sqlite",
    ]
    for f in manifest["files"]:
        data = (dest / f["path"]).read_bytes()
        assert (f["bytes"], f["sha256"]) == (len(data), hashlib.sha256(data).hexdigest())
    assert manifest["version"] == 1
    assert manifest["created_at"] == "20261217T120000Z"
    assert manifest["audit"]["events"] == 1
    on_disk = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk == manifest
    report = backup.verify(dest)
    assert (report.ok, report.problems, report.files) == (True, [], 5)
    assert (
        report.manifest_sha256 == hashlib.sha256((dest / "manifest.json").read_bytes()).hexdigest()
    )


def test_key_is_never_copied(settings: Settings, tmp_path: Path) -> None:
    Path(settings.audit_path).with_suffix(".key").write_text("segredo", encoding="utf-8")
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    assert all("key" not in f["path"] for f in manifest["files"])
    assert b"segredo" not in b"".join(p.read_bytes() for p in dest.rglob("*") if p.is_file())


def test_existing_destination_is_refused(settings: Settings, tmp_path: Path) -> None:
    backup.create(settings, tmp_path / "bk", clock=stamp)
    with pytest.raises(BackupError, match="já existe"):
        backup.create(settings, tmp_path / "bk", clock=stamp)


def test_partial_last_audit_line_is_not_copied(settings: Settings, tmp_path: Path) -> None:
    with Path(settings.audit_path).open("a", encoding="utf-8") as fh:
        fh.write('{"incompleto": ')
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    assert manifest["audit"]["events"] == 1
    assert (dest / "audit" / "audit.jsonl").read_bytes().endswith(b"\n")
    assert backup.verify(dest).ok


@pytest.mark.parametrize(
    ("mutate", "problem"),
    [
        (lambda d: (d / "raw/openalex/ab.json").write_bytes(b"{}"), "SHA-256 diverge"),
        (lambda d: (d / "raw/openalex/ab.json").unlink(), "arquivo ausente"),
        (lambda d: (d / "extra.txt").write_text("x"), "arquivo fora do manifesto: extra.txt"),
    ],
)
def test_tampering_is_detected(
    settings: Settings, tmp_path: Path, mutate: object, problem: str
) -> None:
    dest, _ = backup.create(settings, tmp_path / "bk", clock=stamp)
    mutate(dest)  # type: ignore[operator]
    report = backup.verify(dest)
    assert not report.ok
    assert any(problem in p for p in report.problems)


def test_corrupt_database_and_broken_chain_are_detected(settings: Settings, tmp_path: Path) -> None:
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    db = dest / "stores" / "catalog.sqlite"
    data = bytearray(db.read_bytes())
    data[100:4096] = b"\x00" * (4096 - 100)
    db.write_bytes(bytes(data))
    audit = dest / "audit" / "audit.jsonl"
    audit.write_text(audit.read_text(encoding="utf-8").replace('"e"', '"x"'), encoding="utf-8")
    for f in manifest["files"]:  # adulterador que também refaz o manifesto
        f["sha256"] = hashlib.sha256((dest / f["path"]).read_bytes()).hexdigest()
        f["bytes"] = (dest / f["path"]).stat().st_size
    (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    problems = backup.verify(dest).problems
    assert any(p.startswith("banco corrompido: stores/catalog.sqlite") for p in problems)
    assert "trilha de auditoria quebrada na linha 0" in problems


def test_restore_reproduces_the_snapshot(settings: Settings, tmp_path: Path) -> None:
    dest, _ = backup.create(settings, tmp_path / "bk", clock=stamp)
    target = tmp_path / "novo"
    out = backup.restore(dest, target)
    assert out["files"] == 5
    env = out["env"]
    assert env == {
        "BIOGEN_AUDIT_PATH": str(target / "var" / "audit.jsonl"),
        "BIOGEN_CATALOG_PATH": str(target / "var" / "catalog.sqlite"),
        "BIOGEN_INVENTORY_PATH": str(target / "var" / "inventory.sqlite"),
        "BIOGEN_KG_PATH": str(target / "var" / "kg.sqlite"),
        "BIOGEN_RAW_DIR": str(target / "data" / "raw"),
    }
    restored = Settings(
        audit_path=env["BIOGEN_AUDIT_PATH"],
        catalog_path=env["BIOGEN_CATALOG_PATH"],
        inventory_path=env["BIOGEN_INVENTORY_PATH"],
        kg_path=env["BIOGEN_KG_PATH"],
        raw_dir=env["BIOGEN_RAW_DIR"],
    )
    hyp = tmp_path / "h.jsonl"
    original = build(settings, hypotheses_path=hyp, clock=lambda: "T")
    again = build(restored, hypotheses_path=hyp, clock=lambda: "T")
    assert again.snapshot_id == original.snapshot_id
    assert (target / "data" / "raw" / "openalex" / "ab.json").read_bytes() == b'{"x": 1}'
    with closing(sqlite3.connect(target / "var" / "catalog.sqlite")) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_restore_refuses_non_empty_target_and_invalid_backup(
    settings: Settings, tmp_path: Path
) -> None:
    dest, _ = backup.create(settings, tmp_path / "bk", clock=stamp)
    busy = tmp_path / "ocupado"
    busy.mkdir()
    (busy / "f").write_text("meu", encoding="utf-8")
    with pytest.raises(BackupError, match="destino não vazio"):
        backup.restore(dest, busy)
    assert (busy / "f").read_text(encoding="utf-8") == "meu"
    empty = tmp_path / "vazio"
    empty.mkdir()
    assert backup.restore(dest, empty)["files"] == 5  # pasta vazia é aceita
    (dest / "raw/openalex/ab.json").write_bytes(b"{}")
    with pytest.raises(BackupError, match="backup inválido"):
        backup.restore(dest, tmp_path / "outro")
    assert not (tmp_path / "outro").exists()


# --- Comportamentos exatos apontados pela mutação da Sprint 8 ---


def test_manifest_format_audit_summary_and_nested_raw(settings: Settings, tmp_path: Path) -> None:
    raw = Path(settings.raw_dir) / "openalex"
    (raw / "ção.json").write_bytes(b"[]")  # segundo arquivo na mesma pasta, nome não ASCII
    with AuditLog(Path(settings.audit_path), clock=lambda: "T") as log:
        log.append("r", "e2", {})
    last = json.loads(Path(settings.audit_path).read_text(encoding="utf-8").splitlines()[-1])
    Path(settings.cache_path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(settings.cache_path)) as conn:
        conn.execute("CREATE TABLE t (x)")
        conn.commit()
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    assert manifest["audit"] == {"events": 2, "last_hash": last["hash"]}
    text = (dest / "manifest.json").read_bytes().decode("utf-8")
    assert text == json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    assert "raw/openalex/ção.json" in text
    assert "stores/cache.sqlite" in [f["path"] for f in manifest["files"]]
    out = backup.restore(dest, tmp_path / "novo")
    assert out["target"] == str(tmp_path / "novo")
    assert out["env"]["BIOGEN_CACHE_PATH"] == str(tmp_path / "novo" / "var" / "cache.sqlite")
    restored = tmp_path / "novo" / "var" / "audit.jsonl"
    assert restored.read_bytes() == Path(settings.audit_path).read_bytes()
    assert (tmp_path / "novo" / "data" / "raw" / "openalex" / "ção.json").read_bytes() == b"[]"


def test_backup_without_audit_log(settings: Settings, tmp_path: Path) -> None:
    Path(settings.audit_path).unlink()
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    assert manifest["audit"] == {"events": 0, "last_hash": None}
    out = backup.restore(dest, tmp_path / "novo")
    assert "BIOGEN_AUDIT_PATH" not in out["env"]


def test_every_problem_is_reported(settings: Settings, tmp_path: Path) -> None:
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    first = {"path": "../fora", "bytes": 0, "sha256": "0" * 64}
    manifest["files"] = [first, first, *manifest["files"]]
    (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (dest / "raw/openalex/ab.json").write_bytes(b"{}")
    (dest / "extra.txt").write_text("x", encoding="utf-8")
    problems = backup.verify(dest).problems
    assert problems == [
        "caminho inseguro: '../fora'",
        "caminho inseguro: '../fora'",
        "SHA-256 diverge: raw/openalex/ab.json",
        "arquivo fora do manifesto: extra.txt",
    ]
    with pytest.raises(BackupError) as err:
        backup.restore(dest, tmp_path / "novo")
    assert str(err.value) == "backup inválido: " + "; ".join(problems)


def test_corrupt_database_message_carries_sqlite_reason(settings: Settings, tmp_path: Path) -> None:
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    db = dest / "stores" / "kg.sqlite"
    db.write_bytes(b"isto nao e um banco" * 300)
    for f in manifest["files"]:
        f["sha256"] = hashlib.sha256((dest / f["path"]).read_bytes()).hexdigest()
        f["bytes"] = (dest / f["path"]).stat().st_size
    (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (problem,) = backup.verify(dest).problems
    assert problem == "banco corrompido: stores/kg.sqlite (file is not a database)"


def test_duplicate_entry_does_not_stop_the_check(settings: Settings, tmp_path: Path) -> None:
    dest, manifest = backup.create(settings, tmp_path / "bk", clock=stamp)
    manifest["files"] = [manifest["files"][0], *manifest["files"]]
    (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (dest / "raw/openalex/ab.json").write_bytes(b"{}")
    assert backup.verify(dest).problems == [
        "caminho repetido: audit/audit.jsonl",
        "SHA-256 diverge: raw/openalex/ab.json",
    ]
