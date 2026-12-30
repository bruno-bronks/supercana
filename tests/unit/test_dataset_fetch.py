"""`dataset fetch`: download com allowlist fixa (Sprint 14, etapa 2b; INV-77; ADR-0028).

Transporte e DNS falsos: nenhum teste contata a internet. Hosts confirmados em 2026-12-30.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from biogen import dataset_fetch as df
from biogen.datasets import DatasetError, parse_manifest, slug
from biogen.ingest.http import HttpError, HttpLimits, HttpResponse, PreparedRequest, SafeHttpClient
from biogen.policy import PolicyViolation
from tests.unit.test_datasets import manifest

DOI = "10.15482/USDA.ADC/32806406.v1"
BODY = b"clone,tch\nL 01-299,85.2\n"
FIG = "https://ndownloader.figshare.com/files/1"
S3 = (
    "https://s3-us-east-2.amazonaws.com/figshare-production-eu-usda-storage1731-us-east-2/1/"
    "pheno.csv?X-Amz-Algorithm=AWS4&X-Amz-Credential=SEGREDO&X-Amz-Signature=abc"
)
ZEN = "https://zenodo.org/records/1/files/pheno.csv?download=1"
GLOBAL_IP = "93.184.216.34"


class Fake:
    """Transporte falso: responde por (host, alvo) e guarda as requisições recebidas."""

    def __init__(self, routes: dict[str, HttpResponse]) -> None:
        self.routes = routes
        self.seen: list[PreparedRequest] = []

    def request(self, req: PreparedRequest) -> HttpResponse:
        self.seen.append(req)
        return self.routes[f"https://{req.host}{req.target}"]


def client(
    routes: dict[str, HttpResponse], ips: dict[str, str] | None = None
) -> tuple[SafeHttpClient, Fake]:
    fake = Fake(routes)

    def resolver(host: str) -> list[str]:
        return [(ips or {}).get(host, GLOBAL_IP)]

    limits = HttpLimits(max_bytes=df.MAX_FILE_BYTES, min_interval=0)
    return SafeHttpClient(df.ALLOWED_HOSTS, transport=fake, resolver=resolver, limits=limits), fake


def redirect(to: str) -> HttpResponse:
    return HttpResponse(302, {"location": to})


def ok(body: bytes = BODY) -> HttpResponse:
    return HttpResponse(200, {"content-type": "text/csv"}, body)


def file_entry(url: str = FIG, body: bytes = BODY, **kw: Any) -> dict[str, Any]:
    md5 = hashlib.md5(body, usedforsecurity=False).hexdigest()
    base = {"name": "pheno.csv", "role": "phenotype", "sha256": hashlib.sha256(body).hexdigest(),
            "size": len(body), "url": url, "md5": md5}  # fmt: skip
    return {**base, **kw}


def man(*files: dict[str, Any]) -> Any:
    return parse_manifest(json.dumps(manifest(files=list(files))), pending_ok=True)


def target(root: Path) -> Path:
    return root / slug(DOI) / "pheno.csv"


def test_figshare_redirect_to_its_s3_bucket_is_fetched(tmp_path: Path) -> None:
    c, fake = client({FIG: redirect(S3), S3: ok()})
    (r,) = df.fetch(man(file_entry()), tmp_path, c, clock=lambda: "T")
    assert (r["name"], r["status"], r["host"], r["final_host"]) == (
        "pheno.csv", "fetched", "ndownloader.figshare.com", "s3-us-east-2.amazonaws.com",
    )  # fmt: skip
    assert target(tmp_path).read_bytes() == BODY
    assert r["md5_ok"] is True
    for req in fake.seen:  # INV-77: sem credencial nem cookie
        assert set(req.headers) == {"User-Agent", "Accept", "Accept-Encoding"}
    receipt = json.loads((tmp_path / slug(DOI) / df.RECEIPT).read_text("utf-8"))
    assert receipt["files"][0]["sha256"] == hashlib.sha256(BODY).hexdigest()


def test_signed_url_never_appears_in_results_or_receipt(tmp_path: Path) -> None:
    c, _ = client({FIG: redirect(S3), S3: ok()})
    results = df.fetch(man(file_entry()), tmp_path, c, clock=lambda: "T")
    text = json.dumps(results) + (tmp_path / slug(DOI) / df.RECEIPT).read_text("utf-8")
    assert "X-Amz" not in text
    assert "SEGREDO" not in text


def test_zenodo_is_fetched_directly(tmp_path: Path) -> None:
    c, _ = client({ZEN: ok()})
    (r,) = df.fetch(man(file_entry(ZEN)), tmp_path, c, clock=lambda: "T")
    assert (r["status"], r["final_host"]) == ("fetched", "zenodo.org")


@pytest.mark.parametrize(
    "to",
    [
        "https://s3-us-east-2.amazonaws.com/outro-bucket/pheno.csv",
        "https://evil.example.org/pheno.csv",
        "http://s3-us-east-2.amazonaws.com/figshare-production-x/pheno.csv",
        "https://zenodo.org/records/1/files/pheno.csv",
    ],
)
def test_redirects_outside_the_rules_are_refused(tmp_path: Path, to: str) -> None:
    """INV-77: só ndownloader → bucket de produção do Figshare; nada mais."""
    c, _ = client({FIG: redirect(to)})
    (r,) = df.fetch(man(file_entry()), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "error"
    assert not target(tmp_path).exists()


def test_redirect_to_a_private_address_is_refused(tmp_path: Path) -> None:
    c, _ = client({FIG: redirect(S3)}, ips={"s3-us-east-2.amazonaws.com": "10.0.0.5"})
    (r,) = df.fetch(man(file_entry()), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "error"
    assert "privado" in r["error"]
    assert not target(tmp_path).exists()


@pytest.mark.parametrize(
    "url",
    [
        "https://s3-us-east-2.amazonaws.com/figshare-production-x/1/pheno.csv",
        "https://datadryad.org/stash/downloads/file_stream/1",
        "https://agdatacommons.nal.usda.gov/ndownloader/files/1",
    ],
)
def test_start_url_must_be_an_allowed_start_host(tmp_path: Path, url: str) -> None:
    c, fake = client({})
    (r,) = df.fetch(man(file_entry(url)), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "error"
    assert "host de início fora da allowlist" in r["error"]
    assert fake.seen == []


def test_md5_mismatch_writes_nothing(tmp_path: Path) -> None:
    c, _ = client({ZEN: ok()})
    (r,) = df.fetch(man(file_entry(ZEN, md5="0" * 32)), tmp_path, c, clock=lambda: "T")
    assert (r["status"], r["error"]) == ("error", "MD5 difere do publicado pelo repositório")
    assert not target(tmp_path).exists()


def test_sha256_mismatch_writes_nothing(tmp_path: Path) -> None:
    c, _ = client({ZEN: ok(BODY + b"x")})
    (r,) = df.fetch(man(file_entry(ZEN, md5=None)), tmp_path, c, clock=lambda: "T")
    assert (r["status"], r["error"]) == ("error", "SHA-256 baixado difere do manifesto")
    assert not target(tmp_path).exists()


def test_present_file_with_the_same_hash_is_not_downloaded(tmp_path: Path) -> None:
    target(tmp_path).parent.mkdir(parents=True)
    target(tmp_path).write_bytes(BODY)
    c, fake = client({})
    (r,) = df.fetch(man(file_entry(ZEN)), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "present"
    assert fake.seen == []


def test_existing_file_with_another_hash_is_never_overwritten(tmp_path: Path) -> None:
    """INV-77: nunca sobrescreve arquivo com hash diferente."""
    target(tmp_path).parent.mkdir(parents=True)
    target(tmp_path).write_bytes(b"outro conteudo")
    c, fake = client({ZEN: ok()})
    (r,) = df.fetch(man(file_entry(ZEN)), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "error"
    assert "arquivo existente difere" in r["error"]
    assert target(tmp_path).read_bytes() == b"outro conteudo"
    assert fake.seen == []


def test_pending_hash_is_only_shown(tmp_path: Path) -> None:
    """SHA-256 vazio: o comando mostra o hash calculado e não grava (o humano copia)."""
    c, _ = client({ZEN: ok()})
    entry = file_entry(ZEN, sha256=None, size=None)
    (r,) = df.fetch(man(entry), tmp_path, c, clock=lambda: "T")
    assert (r["status"], r["sha256"], r["size"]) == (
        "pending", hashlib.sha256(BODY).hexdigest(), len(BODY),
    )  # fmt: skip
    assert not target(tmp_path).exists()


def test_files_without_url_are_skipped(tmp_path: Path) -> None:
    c, fake = client({})
    entry = {k: v for k, v in file_entry().items() if k not in ("url", "md5")}
    (r,) = df.fetch(man(entry), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "manual"
    assert fake.seen == []


def test_oversized_download_is_refused(tmp_path: Path) -> None:
    fake = Fake({ZEN: ok(b"x" * 11)})
    small = SafeHttpClient(df.ALLOWED_HOSTS, transport=fake, resolver=lambda h: [GLOBAL_IP],
                           limits=HttpLimits(max_bytes=10, min_interval=0))  # fmt: skip
    (r,) = df.fetch(man(file_entry(ZEN)), tmp_path, small, clock=lambda: "T")
    assert r["status"] == "error"
    assert "tamanho máximo" in r["error"]
    assert not target(tmp_path).exists()


def test_redirect_rule_unit() -> None:
    assert df.redirect_ok(FIG, S3)
    assert not df.redirect_ok(ZEN, S3)  # só a partir do ndownloader
    assert not df.redirect_ok(FIG, "https://s3-us-east-2.amazonaws.com/figshare-production")
    assert not df.redirect_ok(S3, S3)
    assert not df.redirect_ok(FIG, S3.replace("https://", "http://", 1))
    assert not df.redirect_ok(FIG, "https://s3-us-east-2.amazonaws.com/figshare-production-/1/x")


def test_pending_hash_needs_a_url() -> None:
    entry = {k: v for k, v in file_entry(sha256=None, size=None).items() if k != "url"}
    with pytest.raises(DatasetError, match=r"files\[1\]\.url: exige url para hash pendente"):
        parse_manifest(json.dumps(manifest(files=[entry])), pending_ok=True)


def test_register_never_accepts_a_pending_hash() -> None:
    with pytest.raises(DatasetError, match=r"files\[1\]\.sha256: SHA-256 inválido"):
        parse_manifest(json.dumps(manifest(files=[file_entry(sha256=None, size=None)])))


def test_receipt_name_is_reserved() -> None:
    with pytest.raises(DatasetError, match="nome reservado"):
        parse_manifest(json.dumps(manifest(files=[file_entry(name=df.RECEIPT)])))


def test_errors_are_classified(tmp_path: Path) -> None:
    c, _ = client({ZEN: HttpResponse(404)})
    (r,) = df.fetch(man(file_entry(ZEN)), tmp_path, c, clock=lambda: "T")
    assert r["status"] == "error"
    assert "HTTP 404" in r["error"]
    assert isinstance(HttpError("x"), Exception)
    assert isinstance(PolicyViolation("x"), Exception)
