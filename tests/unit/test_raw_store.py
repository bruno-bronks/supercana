"""INV-13 — camada raw imutável, endereçada por conteúdo, com manifest."""

import hashlib
import json
from pathlib import Path

import pytest

from biogen.ingest.raw_store import RawStore, RawStoreError


def test_put_is_content_addressed_and_idempotent(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    body = b'{"results": []}'
    h1 = store.put(body, source="openalex", url="https://api.openalex.org/works?x=1")
    h2 = store.put(body, source="openalex", url="https://api.openalex.org/works?x=1")
    assert h1 == h2 == hashlib.sha256(body).hexdigest()
    assert store.get(h1) == body
    files = list((tmp_path / "openalex").iterdir())
    assert len(files) == 1
    manifest = (tmp_path / "manifest.jsonl").read_text("utf-8").splitlines()
    assert len(manifest) == 2  # cada coleta é registrada; o conteúdo é armazenado uma vez
    rec = json.loads(manifest[0])
    assert {"sha256", "source", "url", "retrieved_at", "bytes"} <= set(rec)


@pytest.mark.adversarial
def test_tampered_raw_file_detected(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    h = store.put(b"original", source="openalex", url="https://api.openalex.org/w")
    (tmp_path / "openalex" / f"{h}.json").write_bytes(b"adulterado")
    with pytest.raises(RawStoreError, match="integridade"):
        store.get(h)


@pytest.mark.adversarial
@pytest.mark.parametrize("bad", ["../etc", "openalex/../../x", "OPEN ALEX", ""])
def test_source_name_cannot_escape(tmp_path: Path, bad: str) -> None:
    with pytest.raises(RawStoreError, match="fonte"):
        RawStore(tmp_path).put(b"x", source=bad, url="https://api.openalex.org/")


@pytest.mark.adversarial
@pytest.mark.parametrize("bad", ["../x", "a" * 64 + "/..", "zz"])
def test_get_rejects_non_hash_names(tmp_path: Path, bad: str) -> None:
    with pytest.raises(RawStoreError):
        RawStore(tmp_path).get(bad)


def test_missing_raw_reported(tmp_path: Path) -> None:
    with pytest.raises(RawStoreError, match="não encontrado"):
        RawStore(tmp_path).get("a" * 64)
