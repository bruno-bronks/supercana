"""Manifesto hostil na restauração (T35): travessia, caminho absoluto, unidade, link."""

import hashlib
import json
from pathlib import Path

import pytest

from biogen import backup
from biogen.backup import BackupError

pytestmark = pytest.mark.adversarial


def forge(root: Path, files: dict[str, bytes], manifest_paths: list[str] | None = None) -> Path:
    """Backup forjado à mão; o manifesto lista `manifest_paths` com o hash de `files`."""
    root.mkdir(parents=True)
    entries = []
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for rel in manifest_paths or list(files):
        data = files.get(rel, b"")
        entries.append(
            {"path": rel, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        )
    manifest = {"version": 1, "created_at": "T", "files": entries, "audit": {"events": 0}}
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


@pytest.mark.parametrize(
    "bad",
    [
        "../fora.txt",
        "raw/../../fora.txt",
        "/etc/passwd",
        "C:/Windows/x",
        "c:x",
        "raw\\..\\..\\fora.txt",
        "",
        ".",
        "raw//a",
        "raw/./a",
        "stores/../stores/kg.sqlite",
        "outro/a.txt",
        "raw/",
    ],
)
def test_unsafe_manifest_path_is_rejected(tmp_path: Path, bad: str) -> None:
    dest = forge(tmp_path / "bk", {}, [bad])
    report = backup.verify(dest)
    assert not report.ok
    assert any("caminho inseguro" in p for p in report.problems)
    with pytest.raises(BackupError, match="backup inválido"):
        backup.restore(dest, tmp_path / "alvo")
    assert not (tmp_path / "fora.txt").exists()
    assert not (tmp_path / "alvo").exists()


@pytest.mark.parametrize(
    "manifest",
    [
        "{",
        "[]",
        json.dumps({"version": 2, "files": []}),
        json.dumps({"version": 1, "files": "x"}),
        json.dumps({"version": 1, "files": [{"path": "raw/a", "bytes": 1}]}),
        json.dumps({"version": 1, "files": [{"path": 3, "bytes": 1, "sha256": "0" * 64}]}),
    ],
)
def test_malformed_manifest_is_invalid(tmp_path: Path, manifest: str) -> None:
    root = tmp_path / "bk"
    root.mkdir()
    (root / "manifest.json").write_text(manifest, encoding="utf-8")
    report = backup.verify(root)
    assert not report.ok
    assert report.problems[0].startswith("manifesto inválido")


def test_missing_manifest(tmp_path: Path) -> None:
    (tmp_path / "bk").mkdir()
    report = backup.verify(tmp_path / "bk")
    assert (report.ok, report.problems) == (False, ["manifesto ausente"])


def test_duplicate_manifest_entries_are_rejected(tmp_path: Path) -> None:
    dest = forge(tmp_path / "bk", {"raw/a": b"1"}, ["raw/a", "raw/a"])
    assert "caminho repetido: raw/a" in backup.verify(dest).problems


def test_symlink_inside_backup_is_rejected(tmp_path: Path) -> None:
    dest = forge(tmp_path / "bk", {"raw/a": b"1"})
    secret = tmp_path / "segredo.txt"
    secret.write_text("x", encoding="utf-8")
    try:
        (dest / "raw" / "link").symlink_to(secret)
    except OSError:
        pytest.skip("criar link simbólico exige privilégio neste sistema")
    problems = backup.verify(dest).problems
    assert any("link simbólico" in p for p in problems)


@pytest.mark.parametrize(
    "rel", ["raw/a\\b", "raw/c:x", "stores/foo.sqlite", "stores/kg.sqlite/x", "audit/outro.jsonl"]
)
def test_more_unsafe_paths(rel: str) -> None:
    assert backup.safe_path(rel) is False


@pytest.mark.parametrize(
    "rel", ["raw/a", "raw/x/y.json", "stores/kg.sqlite", "stores/cache.sqlite", "audit/audit.jsonl"]
)
def test_safe_paths(rel: str) -> None:
    assert backup.safe_path(rel) is True


def test_malformed_manifest_message_is_exact(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{", encoding="utf-8")
    assert backup.verify(tmp_path).problems == ["manifesto inválido: JSON ilegível"]
