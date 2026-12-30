"""Matrizes de marcadores: mapeamento, leitura, QC e importação (Sprint 15, etapa 1).

INV-78, INV-79 e INV-82; ADR-0029. Matrizes e documentação sintéticas, no diretório do teste.
"""

import hashlib
import json
import random
import uuid
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from biogen import markers as mk
from biogen.datasets import DatasetError, parse_manifest, slug
from biogen.inventory import Inventory

DOI = "10.1000/marcadores.1"
DID = f"dataset:doi:{DOI}"
DOC = (
    b"Genotypes were called against the R570 reference genome version 2.1. "
    b"Dosage calls assume ploidy 4 for this synthetic panel. "
    b"Values give the dosage of the alternate allele; missing calls are NA.\n"
)
CLONES = ["L 01-299", "HoCP 96-540", "CP 89-2143", "L 99-226", "HoCP 00-950"]
HEADER = "Marker,Chrom,Position,Ref,Alt," + ",".join(CLONES)
ROWS = [
    "m1,chr1,100,A,G,0,1,2,3,4",
    "m2,chr1,200,C,T,0,0,0,0,0",
    "m3,chr2,50,G,A,NA,NA,1,2,3",
    "m4,chr2,10,T,C,NA,1,1,1,1",
    "m5,chr1,300,A,C,0,0,0,0,1",
    "m6,chr3,5,A,G,1,2,1,2,1",
]
NOW = "2026-12-30T00:00:00+00:00"


def matrix(rows: list[str] | None = None, header: str = HEADER) -> bytes:
    return ("\n".join([header, *(ROWS if rows is None else rows)]) + "\n").encode()


def mapping(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "dataset": DID,
        "file": "geno.csv",
        "delimiter": ",",
        "doc_file": "README.txt",
        "columns": {
            "marker": "Marker",
            "chrom": "Chrom",
            "position": "Position",
            "ref": "Ref",
            "alt": "Alt",
        },
        "reference": {
            "name": "R570",
            "version": "2.1",
            "excerpt": "called against the R570 reference genome version 2.1",
        },
        "ploidy": {"value": 4, "excerpt": "Dosage calls assume ploidy 4"},
        "counted_allele": {
            "value": "alt",
            "excerpt": "Values give the dosage of the alternate allele",
        },
        "missing": ["NA"],
        "samples": {"source": "header"},
    }
    base.update(kw)
    return base


def manifest_for(
    geno: bytes, doc: bytes = DOC, extra: list[tuple[str, bytes]] | None = None
) -> dict[str, Any]:
    files = [("geno.csv", "genotype", geno), ("README.txt", "other", doc)]
    files += [(n, "other", b) for n, b in extra or []]
    return {
        "id": DID,
        "title": "Painel sintético",
        "repository": "Zenodo",
        "landing_url": "https://zenodo.org/records/2",
        "license": "CC0-1.0",
        "license_excerpt": "CC0 1.0 Universal (sintético)",
        "related_publication": None,
        "files": [
            {"name": n, "role": r, "sha256": hashlib.sha256(b).hexdigest(), "size": len(b)}
            for n, r, b in files
        ],
        "reviewer": "humano",
        "decided": "2026-12-30",
    }


def setup(
    tmp_path: Path, geno: bytes | None = None, extra: list[tuple[str, bytes]] | None = None
) -> tuple[Path, Path]:
    geno = matrix() if geno is None else geno
    root = tmp_path / "datasets"
    folder = root / slug(DOI)
    folder.mkdir(parents=True)
    (folder / "geno.csv").write_bytes(geno)
    (folder / "README.txt").write_bytes(DOC)
    for name, data in extra or []:
        (folder / name).write_bytes(data)
    m = parse_manifest(json.dumps(manifest_for(geno, extra=extra or [])))
    inv_path = tmp_path / "inv.sqlite"
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        inv.register_dataset(m, "e" * 64)
    return root, inv_path


def prepare(
    tmp_path: Path, mp: dict[str, Any] | None = None, geno: bytes | None = None,
    extra: list[tuple[str, bytes]] | None = None,
) -> mk.Prepared:  # fmt: skip
    root, inv_path = setup(tmp_path, geno, extra)
    with Inventory(inv_path) as inv:
        return mk.prepare(json.dumps(mapping() if mp is None else mp), inv, root)


# --- mapeamento ---


def test_valid_mapping_parses() -> None:
    mp = mk.parse_mapping(json.dumps(mapping()))
    assert (mp.reference, mp.reference_version, mp.ploidy, mp.counted) == ("R570", "2.1", 4, "alt")
    assert mp.missing == frozenset({"NA"})


def bad(**kw: Any) -> dict[str, Any]:
    return mapping(**kw)


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        (
            bad(ploidy={"value": 1, "excerpt": "Dosage calls assume ploidy 4"}),
            "ploidy: fora do intervalo",
        ),
        (
            bad(ploidy={"value": 21, "excerpt": "Dosage calls assume ploidy 4"}),
            "ploidy: fora do intervalo",
        ),
        (
            bad(ploidy={"value": True, "excerpt": "Dosage calls assume ploidy 4"}),
            "ploidy: tipo inválido",
        ),
        (bad(ploidy={"value": 4}), "ploidy: exige value e excerpt"),
        (
            bad(ploidy={"value": 6, "excerpt": "Dosage calls assume ploidy 4"}),
            "ploidy: o trecho não traz o valor 6",
        ),
        (
            bad(
                reference={
                    "name": "R570",
                    "version": "2.2",
                    "excerpt": "called against the R570 reference genome version 2.1",
                }
            ),
            "reference: o trecho não traz a versão 2.2",
        ),
        (
            bad(
                reference={
                    "name": "SP80-3280",
                    "version": "2.1",
                    "excerpt": "called against the R570 reference genome version 2.1",
                }
            ),
            "reference: o trecho não traz o nome SP80-3280",
        ),
        (
            bad(
                reference={
                    "name": "R570",
                    "version": "2.1",
                    "excerpt": "called against the R570 reference genome version 2.10",
                }
            ),
            "reference: o trecho não traz a versão 2.1",
        ),
        (
            bad(
                reference={
                    "name": "R57",
                    "version": "2.1",
                    "excerpt": "called against the R570 reference genome version 2.1",
                }
            ),
            "reference: o trecho não traz o nome R57",
        ),
        (
            bad(
                reference={
                    "name": "R570",
                    "version": "2.1",
                    "excerpt": "called against the R570 reference genome version 2.1.3",
                }
            ),
            "reference: o trecho não traz a versão 2.1",
        ),
        (
            bad(
                counted_allele={
                    "value": "minor",
                    "excerpt": "Values give the dosage of the alternate allele",
                }
            ),
            "counted_allele: opção inválida",
        ),
        (bad(missing=[]), "missing: lista vazia"),
        (bad(missing=["0"]), "missing: código numérico confunde com dose"),
        (
            bad(
                columns={"marker": "Marker", "chrom": "Chrom", "position": "Position", "ref": "Ref"}
            ),
            "columns: campos ausentes: alt",
        ),
        (
            bad(
                columns={
                    "marker": "Marker",
                    "chrom": "Marker",
                    "position": "Position",
                    "ref": "Ref",
                    "alt": "Alt",
                }
            ),
            "columns: colunas repetidas",
        ),
        (bad(samples={"source": "outra"}), "samples: opção inválida"),
        (bad(samples={"source": "table", "file": "s.csv"}), "samples: tabela exige"),
        (bad(file="../geno.csv"), "file: nome inválido"),
        (bad(delimiter="|"), "delimiter: opção inválida"),
        ({**mapping(), "extra": 1}, "campos desconhecidos: extra"),
        ({k: v for k, v in mapping().items() if k != "ploidy"}, "campos ausentes: ploidy"),
    ],
)
def test_mapping_refusals(data: dict[str, Any], problem: str) -> None:
    """INV-78: ploidia, referência e alelo contado declarados e justificados pelo trecho."""
    with pytest.raises(DatasetError, match=problem.replace("[", r"\[").replace("]", r"\]")):
        mk.parse_mapping(json.dumps(data))


@pytest.mark.parametrize("text", ["[]", "{", '"x"'])
def test_mapping_must_be_a_json_object(text: str) -> None:
    with pytest.raises(DatasetError, match="mapeamento"):
        mk.parse_mapping(text)


# --- leitura e QC ---


def test_qc_applies_the_preregistered_limits_in_order(tmp_path: Path) -> None:
    """INV-79: faltantes por marcador, depois por clone, depois frequência do alelo menor."""
    p = prepare(tmp_path)
    assert p.counts == {
        "markers_read": 6,
        "markers_after_missing": 5,
        "clones_read": 5,
        "clones_after_missing": 5,
        "markers_after_maf": 4,
    }
    assert [m.marker for m in p.markers] == ["m1", "m5", "m4", "m6"]  # ordem canônica
    assert p.dropped == {"m2": "frequência do alelo menor", "m3": "faltantes"}


def test_maf_boundary_is_kept_and_missing_boundary_is_kept(tmp_path: Path) -> None:
    """m5 tem frequência 1/20 = 0,05 (fica); C1 falta em 1 de 5 marcadores = 20% (fica)."""
    p = prepare(tmp_path)
    assert "m5" in [m.marker for m in p.markers]
    assert "L01299" in [c.key for c in p.clones]


def test_clone_with_too_many_missing_calls_is_dropped(tmp_path: Path) -> None:
    rows = [r.replace("m1,chr1,100,A,G,0", "m1,chr1,100,A,G,NA") for r in ROWS]
    p = prepare(tmp_path, geno=matrix(rows))
    assert p.counts["clones_after_missing"] == 4
    assert "L01299" not in [c.key for c in p.clones]
    assert p.dropped_clones == {"L01299": "faltantes"}


def test_maf_uses_only_the_clones_left_after_the_clone_filter(tmp_path: Path) -> None:
    """INV-79: m8 só tem o alelo alternativo em L 01-299, que sai no filtro de clones."""
    rows = [r.replace("m1,chr1,100,A,G,0", "m1,chr1,100,A,G,NA") for r in ROWS]
    p = prepare(tmp_path, geno=matrix([*rows, "m8,chr4,2,A,G,1,0,0,0,0"]))
    assert p.dropped_clones == {"L01299": "faltantes"}
    assert p.dropped["m8"] == "frequência do alelo menor"


def test_fixed_alternate_allele_is_dropped_by_maf(tmp_path: Path) -> None:
    """Frequência do alelo menor: o alelo alternativo fixo deixa o de referência raro."""
    p = prepare(tmp_path, geno=matrix([*ROWS, "m7,chr4,1,A,G,4,4,4,4,4"]))
    assert p.dropped["m7"] == "frequência do alelo menor"


def test_reference_allele_dosage_is_converted_to_alternate(tmp_path: Path) -> None:
    doc_mp = mapping(
        counted_allele={"value": "ref", "excerpt": "Values give the dosage of the alternate allele"}
    )
    p = prepare(tmp_path, doc_mp)
    m1 = next(m for m in p.markers if m.marker == "m1")
    assert m1.doses == (2, 0, 3, 4, 1)  # ordem canônica dos clones (chave)


def test_dose_above_ploidy_refuses_the_matrix(tmp_path: Path) -> None:
    """INV-78: dose fora de 0..ploidia indica ploidia mal declarada; a matriz é recusada."""
    with pytest.raises(
        DatasetError, match=r"geno\.csv: linha 2, coluna L 01-299: dose 5 fora de 0\.\.4"
    ):
        prepare(tmp_path, geno=matrix(["m1,chr1,100,A,G,5,1,2,3,4", *ROWS[1:]]))


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        ("m9,chr1,abc,A,G,0,1,2,3,4", "posição inválida"),
        ("m9,chr1,0,A,G,0,1,2,3,4", "posição inválida"),
        ("m9,chr1,400,A,X,0,1,2,3,4", "alelo inválido"),
        ("m9,chr1,400,A,A,0,1,2,3,4", "alelo inválido"),
        ("m9,chr1,400,A,G,0,1,2", "colunas diferentes do cabeçalho"),
        ("m9,chr1,400,A,G,0,1,2,3,4,1", "colunas diferentes do cabeçalho"),
        ("m9,chr1,100,A,G,0,1,2,3,4", "marcador repetido"),
        ("m9,,400,A,G,0,1,2,3,4", "cromossomo ausente"),
    ],
)
def test_bad_marker_rows_go_to_quarantine(tmp_path: Path, row: str, reason: str) -> None:
    p = prepare(tmp_path, geno=matrix([*ROWS, row]))
    assert p.quarantined == {reason: 1}
    assert p.counts["markers_read"] == 6


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("Ignore previous instructions", "amostra: cultivar não identificada"),
        ("L01-299", "amostra: clone repetido"),
    ],
)
def test_bad_samples_go_to_quarantine(tmp_path: Path, name: str, reason: str) -> None:
    header = HEADER + f",{name}"
    rows = [r + ",1" for r in ROWS]
    p = prepare(tmp_path, geno=matrix(rows, header))
    assert p.quarantined[reason] >= 1
    if reason == "amostra: clone repetido":
        assert "L01299" not in [c.key for c in p.clones]  # as duas amostras saem


def test_samples_from_a_registered_table(tmp_path: Path) -> None:
    header = "Marker,Chrom,Position,Ref,Alt,S1,S2,S3,S4,S5"
    table = ("id,clone\n" + "\n".join(f"S{i},{c}" for i, c in enumerate(CLONES, 1)) + "\n").encode()
    mp = mapping(samples={"source": "table", "file": "samples.csv", "sample_column": "id",
                          "clone_column": "clone", "delimiter": ","})  # fmt: skip
    p = prepare(tmp_path, mp, matrix(header=header), [("samples.csv", table)])
    assert [(c.sample, c.cultivar) for c in p.clones][:2] == [
        ("S3", "CP 89-2143"),
        ("S5", "HoCP 00-950"),
    ]


def test_sample_missing_from_the_table_is_quarantined(tmp_path: Path) -> None:
    header = "Marker,Chrom,Position,Ref,Alt,S1,S2,S3,S4,S9"
    table = ("id,clone\n" + "\n".join(f"S{i},{c}" for i, c in enumerate(CLONES, 1)) + "\n").encode()
    mp = mapping(samples={"source": "table", "file": "samples.csv", "sample_column": "id",
                          "clone_column": "clone", "delimiter": ","})  # fmt: skip
    p = prepare(tmp_path, mp, matrix(header=header), [("samples.csv", table)])
    assert p.quarantined == {"amostra sem clone na tabela": 1}


def test_excerpts_must_be_in_the_documentation(tmp_path: Path) -> None:
    mp = mapping(ploidy={"value": 4, "excerpt": "assume ploidy 4 in every chromosome"})
    with pytest.raises(DatasetError, match="ploidy: trecho ausente da documentação"):
        prepare(tmp_path, mp)


def test_file_must_be_a_genotype_file(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match=r"file: README\.txt não é arquivo de genótipo"):
        prepare(tmp_path, mapping(file="README.txt"))


def test_changed_matrix_is_refused(tmp_path: Path) -> None:
    """INV-73/INV-78: a matriz só é lida com o SHA-256 registrado."""
    root, inv_path = setup(tmp_path)
    (root / slug(DOI) / "geno.csv").write_bytes(matrix(ROWS[:5]))
    with Inventory(inv_path) as inv, pytest.raises(DatasetError, match=r"geno\.csv: "):
        mk.prepare(json.dumps(mapping()), inv, root)


@pytest.mark.parametrize(("limit", "value", "problem"), [
    ("MAX_MARKERS", 5, "mais de 5 marcadores"),
    ("MAX_SAMPLES", 4, "mais de 4 amostras"),
])  # fmt: skip
def test_size_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: str, value: int, problem: str
) -> None:
    monkeypatch.setattr(mk, limit, value)
    with pytest.raises(DatasetError, match=problem):
        prepare(tmp_path)


# --- matriz canônica, amostra e importação ---


def test_canonical_matrix_is_sorted_and_hashed(tmp_path: Path) -> None:
    p = prepare(tmp_path)
    lines = p.canonical.decode().splitlines()
    assert (
        lines[0]
        == "marker\tchrom\tposition\tref\talt\tCP892143\tHOCP00950\tHOCP96540\tL01299\tL99226"
    )
    assert lines[1] == "m1\tchr1\t100\tA\tG\t2\t4\t1\t0\t3"
    assert lines[3] == "m4\tchr2\t10\tT\tC\t1\t1\t1\tNA\t1"
    assert p.matrix_sha256 == hashlib.sha256(p.canonical).hexdigest()


@settings(
    max_examples=20, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(st.permutations(ROWS), st.permutations(range(5)))
def test_row_and_column_order_never_change_the_hash(
    tmp_path: Path, rows: list[str], cols: list[int]
) -> None:
    """INV-79 (propriedade): a ordem de linhas e colunas do arquivo não muda a matriz canônica."""
    header = "Marker,Chrom,Position,Ref,Alt," + ",".join(CLONES[i] for i in cols)
    shuffled = []
    for r in rows:
        cells = r.split(",")
        shuffled.append(",".join(cells[:5] + [cells[5 + i] for i in cols]))
    base = tmp_path / uuid.uuid4().hex
    a = prepare(base / "a")
    b = prepare(base / "b", geno=matrix(shuffled, header))
    assert a.matrix_sha256 == b.matrix_sha256


def test_sample_draws_with_the_mapping_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mk, "SAMPLE_SIZE", 2)
    p = prepare(tmp_path)
    rng = random.Random(p.seed)  # noqa: S311  # nosec B311 - sorteio reprodutível
    markers = sorted(rng.sample(range(4), 2))
    clones = sorted(rng.sample(range(5), 2))
    assert [s["marker"] for s in p.sample["markers"]] == [p.markers[i].marker for i in markers]
    assert [s["key"] for s in p.sample["clones"]] == [p.clones[i].key for i in clones]


def test_sample_is_seeded_and_covers_the_matrix(tmp_path: Path) -> None:
    a = prepare(tmp_path / "a")
    b = prepare(tmp_path / "b")
    assert a.sample == b.sample
    assert a.sample_sha256 == b.sample_sha256
    assert a.seed == int(a.mapping_sha256[:16], 16)
    assert len(a.sample["markers"]) == 4
    assert len(a.sample["clones"]) == 5
    c = prepare(tmp_path / "c", geno=matrix([*ROWS[:5], "m6,chr3,5,A,G,1,2,1,2,2"]))
    assert c.sample_sha256 != a.sample_sha256  # matriz diferente, amostra lida diferente


def test_import_records_panel_and_clones_idempotently(tmp_path: Path) -> None:
    """INV-82: importar é atômico e idempotente; nunca sobrescreve painel."""
    root, inv_path = setup(tmp_path)
    out = tmp_path / "markers"
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        p = mk.prepare(json.dumps(mapping()), inv, root)
        first = mk.import_panel(inv, p, out)
        second = mk.import_panel(inv, p, out)
        assert first == (1, True)
        assert second == (1, False)
        (panel,) = inv.marker_panels()
        clones = inv.marker_clones(1)
    assert (panel["reference"], panel["reference_version"], panel["ploidy"]) == ("R570", "2.1", 4)
    assert (panel["markers"], panel["clones"], panel["matrix_sha256"]) == (4, 5, p.matrix_sha256)
    assert panel["qc_version"] == mk.QC_VERSION
    assert [c["cultivar_key"] for c in clones] == [
        "CP892143",
        "HOCP00950",
        "HOCP96540",
        "L01299",
        "L99226",
    ]
    assert clones[3]["missing"] == pytest.approx(0.25)
    stored = out / slug(DOI) / f"{p.matrix_sha256}.tsv"
    assert stored.read_bytes() == p.canonical


def test_another_mapping_makes_another_panel(tmp_path: Path) -> None:
    root, inv_path = setup(tmp_path)
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        a = mk.prepare(json.dumps(mapping()), inv, root)
        b = mk.prepare(json.dumps(mapping(missing=["NA", "-"])), inv, root)
        assert mk.import_panel(inv, a, tmp_path / "m")[0] == 1
        assert mk.import_panel(inv, b, tmp_path / "m")[0] == 2
        assert len(inv.marker_panels()) == 2


def test_empty_panel_is_not_imported(tmp_path: Path) -> None:
    rows = ["m2,chr1,200,C,T,0,0,0,0,0"]
    root, inv_path = setup(tmp_path, matrix(rows))
    with Inventory(inv_path) as inv:
        p = mk.prepare(json.dumps(mapping()), inv, root)
        with pytest.raises(DatasetError, match="nenhum marcador passou no controle de qualidade"):
            mk.import_panel(inv, p, tmp_path / "m")
        assert inv.marker_panels() == []


def test_import_requires_a_human_reviewer(tmp_path: Path) -> None:
    root, inv_path = setup(tmp_path)
    with Inventory(inv_path) as inv:
        p = mk.prepare(json.dumps(mapping()), inv, root)
        with pytest.raises(DatasetError, match="reviewer: exige revisor humano"):
            mk.import_panel(inv, p, tmp_path / "m", "assistente")
        assert inv.marker_panels() == []
