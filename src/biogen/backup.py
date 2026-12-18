"""Backup verificável e restauração só em pasta nova (Sprint 8, ADR-0017, INV-50, INV-51).

Nada aqui apaga ou sobrescreve: `create` exige destino novo, `restore` exige pasta vazia
ou inexistente e nunca toca `var/`. A chave de auditoria não entra no backup.
"""

import hashlib
import json
import shutil
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from biogen.audit import AuditLog
from biogen.config import Settings
from biogen.jsonl import lines as jsonl_lines

VERSION = 1
MANIFEST = "manifest.json"
STORES = ("catalog", "inventory", "kg", "cache")
AUDIT_FILE = "audit/audit.jsonl"
_CHUNK = 1 << 20


class BackupError(ValueError):
    """Backup inválido, destino ocupado ou caminho inseguro."""


@dataclass(frozen=True, slots=True)
class Report:
    ok: bool
    problems: list[str] = field(default_factory=list)
    files: int = 0
    manifest_sha256: str | None = None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def _store_paths(settings: Settings) -> dict[str, Path]:
    return {
        "catalog": Path(settings.catalog_path),
        "inventory": Path(settings.inventory_path),
        "kg": Path(settings.kg_path),
        "cache": Path(settings.cache_path),
    }


def _copy_sqlite(src: Path, dst: Path) -> None:
    """Cópia consistente pela API de backup do SQLite; a origem é aberta só para leitura."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"{src.resolve().as_uri()}?mode=ro", uri=True)
    target = sqlite3.connect(dst)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def _copy_audit(src: Path, dst: Path) -> None:
    """Até a última linha completa: uma escrita em curso não entra pela metade."""
    data = src.read_bytes()
    end = data.rfind(b"\n") + 1
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data[:end])


def _copy_tree(src: Path, dst: Path) -> None:
    for path in sorted(src.rglob("*")):
        if path.is_symlink():
            raise BackupError(f"link simbólico na camada bruta: {path}")
        if path.is_file():
            out = dst / path.relative_to(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out)


def _listing(root: Path) -> list[str]:
    return sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if (p.is_file() or p.is_symlink()) and p.relative_to(root).as_posix() != MANIFEST
    )


def _audit_summary(path: Path) -> dict[str, Any]:
    recs = jsonl_lines(path.read_text(encoding="utf-8")) if path.exists() else []
    last = json.loads(recs[-1]).get("hash") if recs else None
    return {"events": len(recs), "last_hash": last}


def create(
    settings: Settings, out_dir: Path, clock: Callable[[], str]
) -> tuple[Path, dict[str, Any]]:
    dest = out_dir / f"backup-{clock()}"
    try:
        dest.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise BackupError(f"destino já existe: {dest}") from exc
    for name, src in _store_paths(settings).items():
        if src.exists():
            _copy_sqlite(src, dest / "stores" / f"{name}.sqlite")
    audit = Path(settings.audit_path)
    if audit.exists():
        _copy_audit(audit, dest / AUDIT_FILE)
    raw = Path(settings.raw_dir)
    if raw.exists():
        _copy_tree(raw, dest / "raw")
    files = [
        {"path": rel, "bytes": (dest / rel).stat().st_size, "sha256": _sha256(dest / rel)}
        for rel in _listing(dest)
    ]
    manifest = {
        "version": VERSION,
        "created_at": clock(),
        "files": files,
        "audit": _audit_summary(dest / AUDIT_FILE),
    }
    with (dest / MANIFEST).open("x", encoding="utf-8", newline="\n") as fh:  # por último, LF
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return dest, manifest


def safe_path(rel: object) -> bool:
    """Relativo, em barra normal, sem `.`/`..`/unidade, e só nas pastas do formato."""
    if not isinstance(rel, str) or "\\" in rel or ":" in rel:
        return False
    parts = rel.split("/")
    if len(parts) < 2 or any(p in {"", ".", ".."} for p in parts):
        return False
    top = parts[0]
    if top == "audit":
        return rel == AUDIT_FILE
    if top == "stores":
        return len(parts) == 2 and parts[1] in {f"{s}.sqlite" for s in STORES}
    return top == "raw"


def _entries(root: Path) -> tuple[list[Mapping[str, Any]], str] | str:
    path = root / MANIFEST
    if not path.exists():
        return "manifesto ausente"
    raw = path.read_bytes()
    try:
        doc = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "manifesto inválido: JSON ilegível"
    if not isinstance(doc, dict) or doc.get("version") != VERSION:
        return "manifesto inválido: versão"
    files = doc.get("files")
    if not isinstance(files, list) or not all(
        isinstance(f, dict)
        and isinstance(f.get("path"), str)
        and isinstance(f.get("bytes"), int)
        and isinstance(f.get("sha256"), str)
        for f in files
    ):
        return "manifesto inválido: lista de arquivos"
    return files, hashlib.sha256(raw).hexdigest()


def _integrity(path: Path) -> str:
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0])
    except sqlite3.DatabaseError as exc:
        return str(exc)
    finally:
        conn.close()


def _check_file(root: Path, entry: Mapping[str, Any]) -> str | None:
    rel = entry["path"]
    path = root / rel
    if path.is_symlink():
        return f"link simbólico: {rel}"
    if not path.is_file():
        return f"arquivo ausente: {rel}"
    if path.stat().st_size != entry["bytes"] or _sha256(path) != entry["sha256"]:
        return f"SHA-256 diverge: {rel}"
    if rel.startswith("stores/"):
        result = _integrity(path)
        if result != "ok":
            return f"banco corrompido: {rel} ({result})"
    if rel == AUDIT_FILE:
        ok, bad = AuditLog.verify(path)
        if not ok:
            return f"trilha de auditoria quebrada na linha {bad}"
    return None


def verify(root: Path) -> Report:
    parsed = _entries(root)
    if isinstance(parsed, str):
        return Report(False, [parsed])
    entries, digest = parsed
    problems: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        rel = entry["path"]
        if not safe_path(rel):
            problems.append(f"caminho inseguro: {rel!r}")
            continue
        if rel in seen:
            problems.append(f"caminho repetido: {rel}")
            continue
        seen.add(rel)
        if (problem := _check_file(root, entry)) is not None:
            problems.append(problem)
    problems += [f"arquivo fora do manifesto: {rel}" for rel in _listing(root) if rel not in seen]
    for rel in _listing(root):
        if (root / rel).is_symlink() and rel not in seen:
            problems.append(f"link simbólico: {rel}")
    return Report(not problems, problems, len(entries), digest)


def _destination(target: Path, rel: str) -> tuple[Path, str]:
    top, rest = rel.split("/", 1)
    if top == "stores":
        return target / "var" / rest, "stores"
    if top == "audit":
        return target / "var" / "audit.jsonl", "audit"
    return target / "data" / "raw" / rest, "raw"


def restore(root: Path, target: Path) -> dict[str, Any]:
    report = verify(root)
    if not report.ok:
        raise BackupError(f"backup inválido: {'; '.join(report.problems)}")
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise BackupError(f"destino não vazio: {target}")
    parsed = _entries(root)
    if isinstance(parsed, str):  # pragma: no cover  # verify acabou de aceitar
        raise BackupError(f"backup inválido: {parsed}")
    base = target.resolve()
    kinds: set[str] = set()
    for entry in parsed[0]:
        out, kind = _destination(target, entry["path"])
        if not out.resolve().is_relative_to(base):  # defesa em profundidade (INV-51)
            raise BackupError(f"caminho inseguro: {entry['path']!r}")
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / entry["path"], out)
        if _sha256(out) != entry["sha256"]:
            raise BackupError(f"cópia divergente: {entry['path']}")
        kinds.add(entry["path"].split("/")[1] if kind == "stores" else kind)
    env = {"BIOGEN_AUDIT_PATH": str(target / "var" / "audit.jsonl")} if "audit" in kinds else {}
    for name in STORES:
        if f"{name}.sqlite" in kinds:
            env[f"BIOGEN_{name.upper()}_PATH"] = str(target / "var" / f"{name}.sqlite")
    if "raw" in kinds:
        env["BIOGEN_RAW_DIR"] = str(target / "data" / "raw")
    return {"target": str(target), "files": len(parsed[0]), "env": dict(sorted(env.items()))}
