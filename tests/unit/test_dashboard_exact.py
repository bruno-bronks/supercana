"""Trechos exatos do painel apontados pela mutação da Sprint 7."""

from dataclasses import replace
from typing import Any

from biogen import dashboard, export
from tests.snapshot_fixture import HYPOTHESIS, SNAP, cultivar, report, snapshot


class FakeGraph:
    def __init__(self, doc: dict[str, Any]) -> None:
        self.doc = doc

    def to_dict(self) -> dict[str, Any]:
        return self.doc


def test_escape_none_and_quotes() -> None:
    assert dashboard._e(None) == "—"
    assert dashboard._e('a"b') == "a&quot;b"


def test_no_graph_section_is_exact() -> None:
    expected = "<h2>Grafo</h2><p>Grafo não construído (<code>biogen kg build</code>).</p>"
    assert dashboard._graph(snapshot(graph=False)) == expected


def test_top_entities_skip_publications_and_are_capped() -> None:
    n = dashboard.TOP_ENTITIES + 5
    entities = [{"id": f"E{i:02d}", "label": f"rótulo {i}", "type": "trait"} for i in range(n)]
    entities.append({"id": "P1", "label": "pub", "type": "publication"})
    edges = [
        {"object": f"E{i:02d}", "type": "MENTIONS", "status": "extracted"}
        for i in range(n)
        for _ in range(n - i)
    ] + [{"object": "P1", "type": "CITES", "status": "extracted"}] * 100
    graph = FakeGraph({"entities": entities, "edges": edges, "evidence": [], "published": []})
    html = dashboard._graph(replace(SNAP, graph=graph))  # type: ignore[arg-type]
    top = html.split("Publicações</th>")[1]
    assert "P1" not in top
    assert top.count("<tr>") == dashboard.TOP_ENTITIES
    assert "E00" in top
    assert f"E{dashboard.TOP_ENTITIES - 1:02d}" in top
    assert f"E{dashboard.TOP_ENTITIES:02d}" not in top


def test_evidence_lists_all_and_sorts_licenses_by_name() -> None:
    hyp = {**HYPOTHESIS, "evidence": ["W1", "W2"]}
    pubs: dict[str, dict[str, Any]] = {
        "a": {"license_status": "zz"},
        "b": {"license_status": "aa"},
        "c": {"license_status": "aa"},
        "d": {"license_status": "mm"},
        "e": {"license_status": "mm"},
        "f": {"license_status": "mm"},
        "g": {"license_status": None},
    }
    html = dashboard._evidence(replace(SNAP, hypotheses=(hyp,), publications=pubs))
    assert "W1, W2" in html
    assert html.index("aa") < html.index("mm") < html.index("zz")
    assert "<td>—</td><td>1</td>" in html


def test_gap_list_of_exactly_the_limit_has_no_ellipsis() -> None:
    base = len(snapshot().report["gaps"]["genotype_without_phenotype"])
    extra = {f"C{i:03d}": cultivar() for i in range(dashboard.MAX_GAP_KEYS - base)}
    html = dashboard._gaps(snapshot(rep=report(extra)))
    shown = html.split("Primeiras:")[1].split("</p>")[0]
    assert "…" not in shown


def test_gaps_labels_and_trait_list() -> None:
    rep = {**SNAP.report, "summary": {**SNAP.report["summary"], "chave_nova": 7}}
    rep["gaps"] = {**rep["gaps"], "traits_without_observations": ["brix", "fibra"]}
    html = dashboard._gaps(replace(SNAP, report=rep))
    assert "chave_nova" in html
    assert "Características sem observação: brix, fibra</p>" in html


def test_costs_shows_enabled_external_api() -> None:
    snap = replace(SNAP, metrics={**SNAP.metrics, "external_api_enabled": True})
    assert "<b>sim</b>API externa habilitada" in dashboard._costs(snap)
    assert "<b>não</b>API externa habilitada" in dashboard._costs(SNAP)


def test_export_canonical_keeps_utf8_and_caveats_are_exact() -> None:
    assert export.canonical({"b": "é", "a": 1}) == '{"a":1,"b":"é"}'
    assert export.payload(SNAP)["caveats"] == [
        "Genótipo = metadado ENA (sequência depositada), não genótipo chamado.",
        "Prioridade de curadoria, não previsão de fenótipo.",
        "Hipóteses sem revisor humano não são aceitas.",
    ]
