"""Saída exata de `prioritize` (mutação da Sprint 6). Relatório sintético; não é evidência.

Os critérios, o Spearman e os postos com pesos iguais do caso fixo foram conferidos à mão:
SP1 genômico = log1p(1)/log1p(2) = 0,6309; expressão = log1p(2)/log1p(5) = 0,6131;
Spearman = −6/√(9 · 9,5) = −0,649; B3 e C4 empatam (1,0) e a chave desfaz o empate.
Os postos amostrados (médio, 5–95%) são caracterização com semente fixa.
"""

from pathlib import Path
from typing import Any

import pytest

from biogen import prioritize as pz
from biogen.prioritize import _avg_ranks, prioritize, ranks, render_markdown, spearman

GOLDEN = Path(__file__).parent.parent / "fixtures" / "priorities_golden.md"


def cv(assemblies: int = 0, runs: dict[str, int] | None = None) -> dict[str, Any]:
    return {
        "genotype": True,
        "assemblies": [f"G{i}" for i in range(assemblies)],
        "runs": runs or {},
        "literature": [],
    }


def report() -> dict[str, Any]:
    return {
        "cultivars": {
            "SP1": cv(1, {"RNA-Seq (TRANSCRIPTOMIC)": 2}),
            "A2": cv(0, {"WGS (GENOMIC)": 2, "RNA-Seq (TRANSCRIPTOMIC)": 1}),
            "B3": cv(2),
            "C4": cv(0, {"RNA-Seq (TRANSCRIPTOMIC)": 5}),
            "Ä5": cv(0, {"WGS (GENOMIC)": 1}),
        }
    }


def row(c: str, crit: tuple[float, float, float], *, base: int, mean: float, p5: int,
        p95: int) -> dict[str, Any]:  # fmt: skip
    g, e, b = crit
    return {
        "cultivar": c,
        "criteria": {"genomic": g, "expression": e, "brazil": b, "literature": 0.0},
        "base_rank": base,
        "mean_rank": mean,
        "rank_p5": p5,
        "rank_p95": p95,
        "p_top10": 1.0,
    }


def test_exact_record() -> None:
    rec = prioritize(report(), samples=41)
    assert rec["input_sha256"] == (
        "eaaa0cbb6612e003e96ab23f9c43eaebe6cbbb41b52e1e043d483e88e8d8fa5e"
    )
    assert rec["candidates"] == 5
    assert rec["genomic_expression_spearman"] == -0.649
    assert rec["stable_top"] == ["SP1", "A2", "B3", "C4", "Ä5"]
    assert rec["top"] == [
        row("SP1", (0.6309, 0.6131, 1.0), base=1, mean=1.34, p5=1, p95=3),
        row("A2", (1.0, 0.3869, 0.0), base=2, mean=2.17, p5=1, p95=3),
        row("B3", (1.0, 0.0, 0.0), base=3, mean=3.39, p5=2, p95=4),
        row("C4", (0.0, 1.0, 0.0), base=4, mean=3.41, p5=1, p95=5),
        row("Ä5", (0.6309, 0.0, 0.0), base=5, mean=4.68, p5=4, p95=5),
    ]


def test_percentile_indices_with_twenty_samples() -> None:
    # índices: 5% = int(0,05 · 19) = 0; 95% = int(0,95 · 19) = 18 (caracterização)
    rec = prioritize(report(), samples=20)
    assert [(r["cultivar"], r["mean_rank"], r["rank_p5"], r["rank_p95"]) for r in rec["top"]] == [
        ("SP1", 1.2, 1, 2),
        ("A2", 2.35, 1, 3),
        ("C4", 3.05, 1, 5),
        ("B3", 3.55, 2, 4),
        ("Ä5", 4.85, 4, 5),
    ]


def test_input_hash_changes_with_content_only() -> None:
    a = prioritize(report(), samples=1)["input_sha256"]
    rev = {"cultivars": dict(reversed(list(report()["cultivars"].items())))}
    assert prioritize(rev, samples=1)["input_sha256"] == a
    other = report()
    other["cultivars"]["B3"]["assemblies"].append("G9")
    assert prioritize(other, samples=1)["input_sha256"] != a


def test_stable_threshold_is_inclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pz, "STABLE", 1.0)
    assert prioritize(report(), samples=41)["stable_top"] == ["SP1", "A2", "B3", "C4", "Ä5"]


def test_average_ranks_with_ties_anywhere() -> None:
    assert _avg_ranks([1, 2, 2]) == [1.0, 2.5, 2.5]
    assert _avg_ranks([3, 1, 3, 2]) == [3.5, 1.0, 3.5, 2.0]
    assert _avg_ranks([5, 5, 5]) == [2.0, 2.0, 2.0]
    assert _avg_ranks([]) == []


def test_spearman_two_points_and_partial_order() -> None:
    assert spearman([1, 2], [2, 1]) == -1.0
    assert spearman([1, 2, 3, 4], [1, 3, 2, 4]) == pytest.approx(0.8)  # 1 − 6·2/(4·15)


def test_ranks_reject_weight_vector_of_wrong_size() -> None:
    x = {"A": dict.fromkeys(pz.CRITERIA, 0.5)}
    with pytest.raises(ValueError, match="pesos: esperados 4, recebidos 3"):
        ranks(x, [1.0, 0.0, 0.0])


def test_markdown_golden() -> None:
    md = render_markdown(prioritize(report(), samples=41))
    assert md == GOLDEN.read_text(encoding="utf-8")


def test_markdown_formats_correlation_with_three_decimals() -> None:
    rec = prioritize(report(), samples=3)
    rec["genomic_expression_spearman"] = 0.2
    assert "expressão: 0.200. Os dois" in render_markdown(rec)


def test_percentile_index_with_twenty_one_samples() -> None:
    # índice 5% = int(0,05 · 20) = 1: o segundo melhor posto, não o melhor (caracterização)
    rec = prioritize(report(), samples=21)
    assert [(r["cultivar"], r["rank_p5"], r["rank_p95"]) for r in rec["top"]] == [
        ("SP1", 1, 2),
        ("A2", 1, 3),
        ("C4", 1, 5),
        ("B3", 3, 4),
        ("Ä5", 4, 5),
    ]


def test_probability_is_rounded_to_three_decimals() -> None:
    rep = {
        "cultivars": {
            f"C{i:02d}": cv(i % 4, {"RNA-Seq (TRANSCRIPTOMIC)": (7 * i) % 11}) for i in range(14)
        }
    }
    probs = {r["cultivar"]: r["p_top10"] for r in prioritize(rep, samples=7)["top"]}
    assert (probs["C05"], probs["C12"], probs["C11"], probs["C04"]) == (0.714, 0.571, 0.429, 0.286)


def test_markdown_lists_several_inactive_criteria() -> None:
    md = render_markdown(prioritize({"cultivars": {"A1": cv(1), "B1": cv(2)}}, samples=2))
    assert "inativos (constantes, fora da amostragem): expression, brazil, literature." in md
