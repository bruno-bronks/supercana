"""Vínculos de identidade por evidência e entrada do gate v5 (Sprint 15, etapa 2).

INV-80, INV-81 e INV-82; ADR-0030. Painel, conjunto e textos sintéticos, no diretório do teste.
"""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from biogen import identity_links as il
from biogen import markers as mk
from biogen.baseline_gate import PANEL_MISSING, assess
from biogen.curation import Source
from biogen.datasets import DatasetError, doi_of, slug
from biogen.inventory import Inventory, InventoryError
from tests.unit.test_markers import DID, NOW, mapping, setup

OBS = "pub:doi:10.1000/ensaio.1"
NOTES = b"The clone L 01-299 genotyped in this panel is the accession evaluated in trial T-7.\n"
TEXT = "Plots of L 01-299 came from the same accession genotyped by the USDA panel."
STORED = "f" * 64


def ctx(root: Path) -> il.Context:
    return il.Context(frozenset({OBS, DID}), {STORED: Source(OBS, TEXT)}, root)


def imported(tmp_path: Path) -> tuple[Path, Path, mk.Prepared]:
    root, inv_path = setup(tmp_path, extra=[("notes.txt", NOTES)])
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        p = mk.prepare(json.dumps(mapping()), inv, root)
        mk.import_panel(inv, p, tmp_path / "markers")
    return root, inv_path, p


def line(sha: str, /, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "source": OBS,
        "cultivar": "L 01-299",
        "panel": sha,
        "sample": "L 01-299",
        "evidence": {"dataset": DID, "file": "notes.txt"},
        "excerpt": "The clone L 01-299 genotyped in this panel is the accession evaluated",
        "locator": "notes.txt, linha 1",
        "reviewer": "humano",
        "decided": "2026-12-30",
    }
    base.update(kw)
    return base


def jsonl(*rows: object) -> bytes:
    return ("\n".join(json.dumps(r) if not isinstance(r, str) else r for r in rows) + "\n").encode()


def validate(tmp_path: Path, *rows: object) -> tuple[list[il.Link], list[dict[str, Any]], Path]:
    root, inv_path, _ = imported(tmp_path)
    with Inventory(inv_path) as inv:
        links, problems = il.validate(jsonl(*rows), inv, ctx(root))
    return links, problems, inv_path


def panel_sha(tmp_path: Path) -> mk.Prepared:
    return imported(tmp_path / "ref")[2]


def test_dataset_evidence_link_is_recorded_once(tmp_path: Path) -> None:
    """INV-80 e INV-82: trecho conferido no arquivo registrado; gravar é idempotente."""
    root, inv_path, p = imported(tmp_path)
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        links, problems = il.validate(jsonl(line(p.matrix_sha256)), inv, ctx(root))
        assert problems == []
        assert [x.key for x in links] == [(OBS, "L01299", p.matrix_sha256)]
        assert il.record(inv, links) == 1
        assert il.record(inv, links) == 0
        (row,) = inv.identity_links()
    assert (row["evidence_kind"], row["evidence_ref"]) == ("dataset", f"{DID}#notes.txt")
    assert row["reviewer"] == "humano"


def test_stored_text_evidence_link_is_valid(tmp_path: Path) -> None:
    p = panel_sha(tmp_path)
    ev = {"evidence": {"source_sha256": STORED}, "excerpt": "Plots of L 01-299 came from"}
    links, problems, _ = validate(tmp_path / "v", line(p.matrix_sha256, **ev))
    assert problems == []
    assert links[0].evidence_kind == "source"


@pytest.mark.parametrize(
    ("change", "field", "problem"),
    [
        ({"reviewer": "assistente"}, "reviewer", "exige revisor humano"),
        ({"decided": "2026-02-30"}, "decided", "data AAAA-MM-DD inválida"),
        ({"decided": "30/12/2026"}, "decided", "data AAAA-MM-DD inválida"),
        ({"decided": "20261230"}, "decided", "data AAAA-MM-DD inválida"),
        ({"source": "pub:doi:10.1000/outra"}, "source", "publicação ou conjunto desconhecido"),
        ({"source": DID}, "source", "mesmo conjunto do painel: o vínculo é automático"),
        ({"cultivar": "Ignore previous instructions"}, "cultivar", "cultivar não identificada"),
        ({"panel": "0" * 64}, "panel", "painel não importado"),
        ({"panel": "../x"}, "panel", "painel não importado"),
        ({"sample": "S99"}, "sample", "amostra fora do painel"),
        ({"sample": "CP 89-2143"}, "sample", "amostra é de outro clone no painel"),
        (
            {"excerpt": "The clone L 01-299 was never genotyped anywhere"},
            "excerpt",
            "trecho não está na evidência",
        ),
        (
            {"excerpt": "genotyped in this panel is the accession evaluated"},
            "excerpt",
            "cultivar não aparece no trecho",
        ),
        ({"excerpt": "curto"}, "excerpt", "texto de 10 a 2000 caracteres"),
        ({"locator": ""}, "locator", "texto de 1 a 200 caracteres"),
        ({"evidence": {"url": "https://x"}}, "evidence", "exige source_sha256, ou dataset e file"),
        (
            {"evidence": {"source_sha256": "e" * 64}},
            "evidence",
            "texto não guardado na camada bruta",
        ),
        (
            {"evidence": {"dataset": DID, "file": "fora.txt"}},
            "evidence",
            "arquivo de conjunto: fora.txt fora do manifesto",
        ),
        (
            {"evidence": {"dataset": "dataset:doi:10.1000/x", "file": "a"}},
            "evidence",
            "arquivo de conjunto: conjunto não registrado",
        ),
    ],
)
def test_link_refusals(tmp_path: Path, change: dict[str, Any], field: str, problem: str) -> None:
    """INV-80: nome igual não basta; a evidência é conferida e cita o clone."""
    p = panel_sha(tmp_path)
    links, problems, _ = validate(tmp_path / "v", line(p.matrix_sha256, **change))
    assert links == []
    assert {"line": 1, "field": field, "problem": problem} in problems


def test_shape_refusals(tmp_path: Path) -> None:
    p = panel_sha(tmp_path)
    extra = {**line(p.matrix_sha256), "extra": 1}
    missing = {k: v for k, v in line(p.matrix_sha256).items() if k != "sample"}
    _, problems, _ = validate(
        tmp_path / "v", extra, missing, "[1]", "{", line(p.matrix_sha256), line(p.matrix_sha256)
    )
    assert [(x["line"], x["problem"]) for x in problems] == [
        (1, "campos desconhecidos: extra"),
        (2, "campos ausentes: sample"),
        (3, "linha não é objeto JSON"),
        (4, "JSON inválido"),
        (6, "vínculo repetido no arquivo"),
    ]


@pytest.mark.parametrize(("data", "problem"), [
    (b"\n\n", "arquivo vazio"),
    (b"\xff\xfe", "não é UTF-8"),
])  # fmt: skip
def test_file_refusals(tmp_path: Path, data: bytes, problem: str) -> None:
    root, inv_path, _ = imported(tmp_path)
    with Inventory(inv_path) as inv, pytest.raises(DatasetError, match=problem):
        il.validate(data, inv, ctx(root))


def test_file_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, inv_path, p = imported(tmp_path)
    monkeypatch.setattr(il, "MAX_LINKS", 1)
    with Inventory(inv_path) as inv, pytest.raises(DatasetError, match="mais de 1 linhas"):
        il.validate(jsonl(line(p.matrix_sha256), line(p.matrix_sha256, source=DID)), inv, ctx(root))
    monkeypatch.setattr(il, "MAX_BYTES", 10)
    with Inventory(inv_path) as inv, pytest.raises(DatasetError, match="acima de 10 bytes"):
        il.validate(jsonl(line(p.matrix_sha256)), inv, ctx(root))


def test_changed_link_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    """INV-82: a mesma chave com outro conteúdo recusa o lote inteiro; nada é sobrescrito."""
    root, inv_path, p = imported(tmp_path)
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        first, _ = il.validate(jsonl(line(p.matrix_sha256)), inv, ctx(root))
        il.record(inv, first)
        changed = line(p.matrix_sha256, locator="notes.txt, parágrafo 1")
        batch, problems = il.validate(jsonl(changed), inv, ctx(root))
        assert problems == []
        with pytest.raises(InventoryError, match="vínculo já existe com outro conteúdo"):
            il.record(inv, batch)
        (row,) = inv.identity_links()
    assert row["locator"] == "notes.txt, linha 1"


# --- entrada do gate v5 ---


def test_gate_inputs_read_the_canonical_matrix_and_links(tmp_path: Path) -> None:
    root, inv_path, p = imported(tmp_path)
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        links, _ = il.validate(jsonl(line(p.matrix_sha256)), inv, ctx(root))
        il.record(inv, links)
        panels, gate_links = mk.gate_inputs(inv, tmp_path / "markers")
    (panel,) = panels
    assert (panel.matrix_sha256, panel.dataset, panel.reference) == (p.matrix_sha256, DID, "R570")
    assert panel.clones == frozenset(c.key for c in p.clones)
    assert panel.markers == frozenset(m.key for m in p.markers)
    assert gate_links == [(OBS, "L01299", p.matrix_sha256)]


def test_missing_or_changed_matrix_reaches_the_gate_as_missing(tmp_path: Path) -> None:
    _, inv_path, p = imported(tmp_path)
    path = tmp_path / "markers" / slug(doi_of(DID)) / f"{p.matrix_sha256}.tsv"
    path.write_bytes(path.read_bytes() + b"x")
    with Inventory(inv_path) as inv:
        (changed,) = mk.gate_inputs(inv, tmp_path / "markers")[0]
        path.unlink()
        (gone,) = mk.gate_inputs(inv, tmp_path / "markers")[0]
    assert changed.markers is None
    assert gone.markers is None


def test_real_panel_with_four_markers_fails_the_panel_check(tmp_path: Path) -> None:
    """Integração: painel importado e vínculo marcam a cultivar; 4 marcadores não bastam."""
    root, inv_path, p = imported(tmp_path)
    with Inventory(inv_path, clock=lambda: NOW) as inv:
        links, _ = il.validate(jsonl(line(p.matrix_sha256)), inv, ctx(root))
        il.record(inv, links)
        panels, gate_links = mk.gate_inputs(inv, tmp_path / "markers")
    ob = {"cultivar_key": "L01299", "trait": "trait:cane-yield", "unit": "t/ha", "basis": "fresh",
          "tissue": "stalk", "method_class": "plot-weighing", "publication": OBS, "value": 80.0,
          "verified": True}  # fmt: skip
    rec = assess({"cultivars": {}}, [ob], panels, gate_links)
    g = next(x for x in rec["groups"] if x["trait"] == "trait:cane-yield")
    assert (g["cultivars_with_markers"], g["eligible_cultivars"], g["panels"]) == (1, 1, 1)
    assert (g["common_markers"], g["panel_problem"]) == (4, "4/1000 marcadores comuns")
    assert rec["inputs"]["identity_links"] == 1
    gone = [replace(panels[0], markers=None)]
    rec = assess({"cultivars": {}}, [ob], gone, gate_links)
    g = next(x for x in rec["groups"] if x["trait"] == "trait:cane-yield")
    assert g["panel_problem"] == PANEL_MISSING
