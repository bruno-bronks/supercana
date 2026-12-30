"""CLI `biogen dataset fetch` (Sprint 14, etapa 2b; INV-77; ADR-0028). Transporte falso."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from biogen import dataset_fetch
from biogen.cli import main
from biogen.datasets import slug
from biogen.ingest.http import HttpLimits, SafeHttpClient
from tests.unit.test_dataset_fetch import (
    BODY,
    DOI,
    FIG,
    GLOBAL_IP,
    S3,
    Fake,
    file_entry,
    ok,
    redirect,
)
from tests.unit.test_datasets import manifest

pytestmark = pytest.mark.contract


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for key, name in (
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
        ("BIOGEN_DATASETS_DIR", "datasets"),
    ):
        monkeypatch.setenv(key, str(tmp_path / name))
    return tmp_path


def fake_client(monkeypatch: pytest.MonkeyPatch, routes: dict[str, Any]) -> Fake:
    fake = Fake(routes)
    limits = HttpLimits(max_bytes=dataset_fetch.MAX_FILE_BYTES, min_interval=0)
    client = SafeHttpClient(
        dataset_fetch.ALLOWED_HOSTS,
        transport=fake,
        resolver=lambda host: [GLOBAL_IP],
        limits=limits,
    )
    monkeypatch.setattr(dataset_fetch, "make_client", lambda: client)
    return fake


def write(env: Path, *files: dict[str, Any]) -> str:
    path = env / "manifest.json"
    path.write_text(json.dumps(manifest(files=list(files))), encoding="utf-8")
    return str(path)


def test_network_off_contacts_nothing(
    capsys: pytest.CaptureFixture[str], env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = fake_client(monkeypatch, {})
    code, out = run(capsys, "dataset", "fetch", "--manifest", write(env, file_entry()))
    assert (code, out["status"]) == (4, "error")
    assert fake.seen == []


def test_fetch_downloads_audits_and_then_registers(
    capsys: pytest.CaptureFixture[str], env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "true")
    fake_client(monkeypatch, {FIG: redirect(S3), S3: ok()})
    path = write(env, file_entry())
    code, out = run(capsys, "dataset", "fetch", "--manifest", path)
    assert (code, out["status"], out["files"][0]["status"]) == (0, "completed", "fetched")
    assert (env / "datasets" / slug(DOI) / "pheno.csv").read_bytes() == BODY
    audit = (env / "a.jsonl").read_text("utf-8")
    assert "X-Amz" not in audit
    (event,) = [e for e in map(json.loads, audit.splitlines()) if e["event"] == "dataset.fetched"]
    entry = event["data"]["files"][0]
    assert (entry["url"], entry["final_host"]) == (FIG, "s3-us-east-2.amazonaws.com")
    assert entry["sha256"] == hashlib.sha256(BODY).hexdigest()
    assert run(capsys, "dataset", "register", "--manifest", path)[1]["registered"] is True


def test_failed_file_exits_5_and_writes_nothing(
    capsys: pytest.CaptureFixture[str], env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "true")
    fake_client(monkeypatch, {FIG: redirect("https://evil.example.org/x")})
    code, out = run(capsys, "dataset", "fetch", "--manifest", write(env, file_entry()))
    assert (code, out["status"], out["files"][0]["status"]) == (5, "failed", "error")
    assert not (env / "datasets" / slug(DOI) / "pheno.csv").exists()
