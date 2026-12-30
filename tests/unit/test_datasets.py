"""Manifesto e registro de conjuntos abertos (Sprint 14, etapa 1; INV-73; ADR-0026).

Conjuntos e arquivos sintéticos, criados no diretório temporário do teste.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from biogen import datasets as ds
from biogen.datasets import DatasetError, dataset_dir, parse_manifest, slug, verify_files
from biogen.inventory import Inventory, InventoryError
from tests.unit.test_inventory_curated import NOW, extra, obs

DOI = "10.15482/USDA.ADC/32806406.v1"
DID = f"dataset:doi:{DOI}"
CSV = b"clone,site,year,tch\nL 01-299,Houma,2019,85.2\n"


def manifest(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": DID,
        "title": "Conjunto sintético de teste",
        "repository": "Ag Data Commons",
        "landing_url": "https://agdatacommons.nal.usda.gov/articles/dataset/x/1",
        "license": "CC0-1.0",
        "license_excerpt": "CC0 1.0 Universal (sintético)",
        "related_publication": "10.1002/tpg2.20545",
        "files": [
            {
                "name": "pheno.csv",
                "role": "phenotype",
                "sha256": hashlib.sha256(CSV).hexdigest(),
                "size": len(CSV),
            }
        ],
        "reviewer": "humano",
        "decided": "2026-12-30",
    }
    base.update(kw)
    return base


def place(root: Path, data: bytes = CSV, name: str = "pheno.csv") -> Path:
    folder = root / slug(DOI)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return folder


def test_slug_is_a_safe_folder_name() -> None:
    assert slug(DOI) == "10.15482-usda.adc-32806406.v1"
    assert slug("10.5061/dryad.0rxwdbs8p") == "10.5061-dryad.0rxwdbs8p"


def test_valid_manifest_parses_and_files_verify(tmp_path: Path) -> None:
    m = parse_manifest(json.dumps(manifest()))
    assert (m.id, m.doi, m.license, m.files[0].role) == (DID, DOI, "CC0-1.0", "phenotype")
    place(tmp_path)
    assert dataset_dir(m, tmp_path) == tmp_path / "10.15482-usda.adc-32806406.v1"
    verify_files(m, tmp_path)  # não levanta


def test_optional_download_fields() -> None:
    f = {**manifest()["files"][0], "url": "https://ndownloader.figshare.com/files/1",
         "md5": "a" * 32}  # fmt: skip
    m = parse_manifest(json.dumps(manifest(files=[f], related_publication=None)))
    assert (m.files[0].url, m.files[0].md5, m.related_publication) == (f["url"], "a" * 32, None)


def bad_file(**kw: Any) -> dict[str, Any]:
    return manifest(files=[{**manifest()["files"][0], **kw}])


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        (manifest(license="CC-BY-NC-4.0"), "license: fora da lista fechada"),
        (manifest(license="CC-BY-ND-4.0"), "license: fora da lista fechada"),
        (manifest(license_excerpt="  "), "license_excerpt: texto vazio"),
        (manifest(reviewer="ia"), "reviewer: exige revisor humano"),
        (manifest(decided="ontem"), "decided: deve ser AAAA-MM-DD"),
        (manifest(landing_url="http://x.org/a"), "landing_url: exige HTTPS"),
        (manifest(id="dataset:10.1/x"), "id: deve ser dataset:doi:<doi>"),
        (manifest(id="pub:doi:10.1/x"), "id: deve ser dataset:doi:<doi>"),
        (manifest(related_publication="não é doi"), "related_publication: DOI inválido"),
        (manifest(files=[]), "files: lista vazia"),
        (bad_file(name="../pheno.csv"), "files[1].name: nome inválido"),
        (bad_file(name="sub/pheno.csv"), "files[1].name: nome inválido"),
        (bad_file(name="..."), "files[1].name: nome inválido"),
        (bad_file(name="pheno.csv\n"), "files[1].name: nome inválido"),
        (bad_file(sha256="a" * 64 + "\n"), "files[1].sha256: SHA-256 inválido"),
        (manifest(decided="2026-12-30\n"), "decided: deve ser AAAA-MM-DD"),
        (bad_file(role="data"), "files[1].role: opção inválida"),
        (bad_file(sha256="xyz"), "files[1].sha256: SHA-256 inválido"),
        (bad_file(size=-1), "files[1].size: inteiro positivo"),
        (bad_file(size=True), "files[1].size: inteiro positivo"),
        (bad_file(size=ds.MAX_FILE_BYTES + 1), "files[1].size: acima do limite"),
        (bad_file(url="http://x.org/f"), "files[1].url: exige HTTPS"),
        (bad_file(md5="z" * 32), "files[1].md5: MD5 inválido"),
        (bad_file(extra=1), "files[1]: campos desconhecidos: extra"),
        (manifest(title=3), "title: tipo inválido"),
        ({**manifest(), "extra": 1}, "campos desconhecidos: extra"),
        ({k: v for k, v in manifest().items() if k != "license"}, "campos ausentes: license"),
    ],
)
def test_manifest_refusals(data: dict[str, Any], problem: str) -> None:
    """INV-73: licença da lista fechada, revisor humano, nomes e hashes bem formados."""
    with pytest.raises(DatasetError, match=problem.replace("[", r"\[").replace("]", r"\]")):
        parse_manifest(json.dumps(data))


def test_duplicate_file_names_are_refused() -> None:
    f = manifest()["files"][0]
    with pytest.raises(DatasetError, match="files: nomes repetidos"):
        parse_manifest(json.dumps(manifest(files=[f, f])))


@pytest.mark.parametrize("text", ["[]", "{", '"x"'])
def test_manifest_must_be_a_json_object(text: str) -> None:
    with pytest.raises(DatasetError, match="manifesto"):
        parse_manifest(text)


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        (None, "arquivo ausente"),
        (CSV + b"x", "tamanho difere do manifesto"),
        (CSV.replace(b"85.2", b"85.3"), "SHA-256 difere do manifesto"),
    ],
)
def test_files_on_disk_must_match(tmp_path: Path, data: bytes | None, problem: str) -> None:
    m = parse_manifest(json.dumps(manifest()))
    if data is None:
        (tmp_path / slug(DOI)).mkdir()
    else:
        place(tmp_path, data)
    with pytest.raises(DatasetError, match=f"pheno.csv: {problem}"):
        verify_files(m, tmp_path)


def test_missing_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="pasta do conjunto ausente"):
        verify_files(parse_manifest(json.dumps(manifest())), tmp_path)


def test_oversized_file_is_refused_before_hashing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = parse_manifest(json.dumps(manifest()))
    place(tmp_path)
    monkeypatch.setattr(ds, "MAX_FILE_BYTES", len(CSV) - 1)
    with pytest.raises(DatasetError, match=r"pheno\.csv: acima do limite"):
        verify_files(m, tmp_path)


def _symlink(link: Path, target: Path) -> None:
    try:
        os.symlink(target, link, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("criar link simbólico exige privilégio neste sistema")


def test_symlinked_file_is_refused(tmp_path: Path) -> None:
    m = parse_manifest(json.dumps(manifest()))
    folder = tmp_path / slug(DOI)
    folder.mkdir()
    outside = tmp_path / "fora.csv"
    outside.write_bytes(CSV)
    _symlink(folder / "pheno.csv", outside)
    with pytest.raises(DatasetError, match=r"pheno\.csv: link simbólico recusado"):
        verify_files(m, tmp_path)


def test_symlinked_folder_is_refused(tmp_path: Path) -> None:
    m = parse_manifest(json.dumps(manifest()))
    real = tmp_path / "real"
    real.mkdir()
    (real / "pheno.csv").write_bytes(CSV)
    root = tmp_path / "root"
    root.mkdir()
    _symlink(root / slug(DOI), real)
    with pytest.raises(DatasetError, match="pasta do conjunto: link simbólico recusado"):
        verify_files(m, root)


# --- inventário: registro e escopo da revisão ---


def test_register_is_idempotent_and_immutable(tmp_path: Path) -> None:
    m = parse_manifest(json.dumps(manifest()))
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        assert inv.register_dataset(m, "a" * 64) is True
        assert inv.register_dataset(m, "a" * 64) is False
        with pytest.raises(InventoryError, match="já registrado com outro manifesto"):
            inv.register_dataset(m, "b" * 64)
        assert inv.dataset_ids() == {DID}
        (row,) = inv.datasets()
    assert (row["id"], row["license"], row["manifest_sha256"], row["registered_at"]) == (
        DID,
        "CC0-1.0",
        "a" * 64,
        NOW,
    )
    assert row["files"] == [
        {"name": "pheno.csv", "role": "phenotype", "sha256": m.files[0].sha256,
         "size": len(CSV), "url": None, "md5": None}
    ]  # fmt: skip


def dataset_obs() -> Any:
    return obs(publication=DID, locator="pheno.csv:linha 2", excerpt="L 01-299,Houma,2019,85.2",
               value=85.2, trait="trait:cane-yield", unit="t/ha", basis="fresh")  # fmt: skip


def dataset_extra(**kw: object) -> dict[str, object]:
    base = {"drafted_by": "dataset", "method_class": "plot-weighing", "tissue": "stalk"}
    return extra(**{**base, **kw})


TRAITS = {"trait:fiber", "trait:cane-yield"}


def test_mapping_review_is_recorded(tmp_path: Path) -> None:
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        n = inv.add_curated([(dataset_obs(), dataset_extra())], {DID}, TRAITS, "humano",
                            review_scope="mapping")  # fmt: skip
        assert n == 1
        (row,) = inv.observations()
    assert (row["publication"], row["drafted_by"], row["review_scope"]) == (
        DID,
        "dataset",
        "mapping",
    )


def test_row_review_keeps_scope_null(tmp_path: Path) -> None:
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        inv.add_curated([(obs(), extra())], {"pub:doi:10.1/x"}, TRAITS, "humano")
        (row,) = inv.observations()
    assert row["review_scope"] is None


@pytest.mark.parametrize(
    ("o_kw", "e_kw", "scope", "problem"),
    [
        ({}, {}, None, "drafted_by dataset exige revisão por mapeamento"),
        (
            {},
            {"drafted_by": "assistant"},
            "mapping",
            "revisão por mapeamento exige drafted_by dataset",
        ),
        ({"publication": "pub:doi:10.1/x"}, {}, "mapping", "revisão por mapeamento exige conjunto"),
        ({}, {}, "linha", "review_scope: opção inválida"),
    ],
)
def test_review_scope_rules(
    tmp_path: Path, o_kw: dict[str, Any], e_kw: dict[str, Any], scope: str | None, problem: str
) -> None:
    o = obs(**{**_fields(), **o_kw})
    with Inventory(tmp_path / "i.sqlite", clock=lambda: NOW) as inv:
        with pytest.raises(InventoryError, match=problem):
            inv.add_curated([(o, dataset_extra(**e_kw))], {DID, "pub:doi:10.1/x"}, TRAITS,
                            "humano", review_scope=scope)  # fmt: skip
        assert inv.observations() == []


def _fields() -> dict[str, Any]:
    o = dataset_obs()
    return {f: getattr(o, f) for f in o.__slots__}
