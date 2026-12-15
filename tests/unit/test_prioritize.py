"""INV-40 e INV-41 — priorização sob incerteza. Relatórios sintéticos; não são evidência."""

import math
import random
from typing import Any

import pytest

from biogen.prioritize import (
    CRITERIA,
    SAMPLES,
    SEED,
    active_criteria,
    dirichlet,
    normalize,
    prioritize,
    ranks,
    raw_criteria,
    render_markdown,
    spearman,
)


def cultivar(assemblies: int = 0, runs: dict[str, int] | None = None, titles: int = 0,
             genotype: bool = True) -> dict[str, Any]:  # fmt: skip
    return {
        "genotype": genotype,
        "assemblies": [f"GCA_{i:09d}" for i in range(assemblies)],
        "runs": runs or {},
        "literature": [{"publication": "p"}] * titles,
    }


def test_raw_criteria_use_only_genomic_and_transcriptomic_runs() -> None:
    c = cultivar(
        assemblies=2,
        runs={"WGS (GENOMIC)": 3, "AMPLICON (GENOMIC)": 50, "WGS (METAGENOMIC)": 9,
              "RNA-Seq (TRANSCRIPTOMIC)": 4, "miRNA-Seq (TRANSCRIPTOMIC)": 2,
              "RNA-Seq (METATRANSCRIPTOMIC)": 7},
        titles=1,
    )  # fmt: skip
    assert raw_criteria(c, "RB867515") == {
        "genomic": math.log1p(5),
        "expression": math.log1p(6),
        "brazil": 1.0,
        "literature": 1.0,
    }
    assert raw_criteria(cultivar(), "R570") == {
        "genomic": 0.0, "expression": 0.0, "brazil": 0.0, "literature": 0.0,
    }  # fmt: skip


def test_normalize_divides_by_max_and_handles_zero_columns() -> None:
    raw = {"A": {"genomic": 2.0, "expression": 0.0, "brazil": 1.0, "literature": 0.0},
           "B": {"genomic": 1.0, "expression": 0.0, "brazil": 0.0, "literature": 0.0}}  # fmt: skip
    assert normalize(raw) == {
        "A": {"genomic": 1.0, "expression": 0.0, "brazil": 1.0, "literature": 0.0},
        "B": {"genomic": 0.5, "expression": 0.0, "brazil": 0.0, "literature": 0.0},
    }
    assert normalize({}) == {}


def test_ranks_break_ties_by_key() -> None:
    x = {k: dict.fromkeys(CRITERIA, 0.5) for k in ("B", "A", "C")}
    assert ranks(x, [0.25] * 4) == {"A": 1, "B": 2, "C": 3}
    x["C"]["genomic"] = 0.9
    assert ranks(x, [1.0, 0.0, 0.0, 0.0]) == {"C": 1, "A": 2, "B": 3}


def test_dirichlet_is_a_probability_vector() -> None:
    w = dirichlet(random.Random(1), 4)  # noqa: S311
    assert len(w) == 4
    assert all(v > 0 for v in w)
    assert sum(w) == pytest.approx(1.0)


def report() -> dict[str, Any]:
    return {
        "cultivars": {
            "SP803280": cultivar(assemblies=3, runs={"RNA-Seq (TRANSCRIPTOMIC)": 100}),
            "LAPURPLE": cultivar(assemblies=1, runs={"WGS (GENOMIC)": 100}),
            "RB867515": cultivar(runs={"WGS (GENOMIC)": 1}),
            "X1": cultivar(runs={"WGS (GENOMIC)": 1}),
            "NOGENO": cultivar(genotype=False, assemblies=50),
        }
    }


def test_prioritize_output_shape_and_bounds() -> None:
    rec = prioritize(report(), samples=200)
    assert rec["method"] == {
        "criteria": list(CRITERIA),
        "active_criteria": ["genomic", "expression", "brazil"],
        "inactive_criteria": ["literature"],
        "weights": "Dirichlet(1, 1, 1) sobre os critérios ativos",
        "seed": SEED,
        "samples": 200,
        "top_k": 10,
    }
    assert rec["candidates"] == 4
    assert {r["cultivar"] for r in rec["top"]} == {"SP803280", "LAPURPLE", "RB867515", "X1"}
    for r in rec["top"]:
        assert 1 <= r["rank_p5"] <= r["rank_p95"] <= 4
        assert 1 <= r["mean_rank"] <= 4
        assert 0.0 <= r["p_top10"] <= 1.0
    assert rec["stable_top"] == [r["cultivar"] for r in rec["top"]]  # todas no top 10
    assert [r["cultivar"] for r in rec["top"]][-1] == "X1"
    assert SAMPLES == 2000


def test_prioritize_is_deterministic_and_seed_sensitive() -> None:
    a = prioritize(report(), samples=100)
    assert a == prioritize(report(), samples=100)
    rev = {"cultivars": dict(reversed(list(report()["cultivars"].items())))}
    assert a["top"] == prioritize(rev, samples=100)["top"]
    means = [r["mean_rank"] for r in a["top"]]
    other = [r["mean_rank"] for r in prioritize(report(), samples=100, seed=1)["top"]]
    assert means != other or a["top"][0]["cultivar"] == "SP803280"


def test_samples_must_be_positive() -> None:
    with pytest.raises(ValueError, match=r"^samples deve ser ≥ 1$"):
        prioritize(report(), samples=0)


def test_top_is_capped_and_sorted_by_probability_then_mean_rank() -> None:
    rep = {"cultivars": {f"C{i:02d}": cultivar(runs={"WGS (GENOMIC)": i + 1}) for i in range(40)}}
    rec = prioritize(rep, samples=50)
    assert len(rec["top"]) == 25
    keys = [(-r["p_top10"], r["mean_rank"], r["cultivar"]) for r in rec["top"]]
    assert keys == sorted(keys)
    assert rec["top"][0]["cultivar"] == "C39"
    assert rec["top"][9]["p_top10"] == 1.0
    assert rec["top"][10]["p_top10"] == 0.0


def test_markdown_states_it_is_not_a_prediction() -> None:
    md = render_markdown(prioritize(report(), samples=20))
    assert md.startswith("# Priorização de alvos de curadoria sob incerteza (Sprint 6)\n")
    assert "**Não é previsão de biomassa**" in md
    assert "Candidatas: 4." in md
    assert "| SP803280 | " in md
    assert md.endswith("não garante o mesmo material genético.\n")
    empty = render_markdown(prioritize({"cultivars": {}}, samples=1))
    assert "Top 10 estável (P ≥ 0.9): nenhuma." in empty


def test_spearman_with_ties_and_degenerate_cases() -> None:
    assert spearman([1, 2, 3], [10, 20, 30]) == pytest.approx(1.0)
    assert spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 1, 2], [1, 2, 3]) == pytest.approx(math.sqrt(3) / 2)
    assert spearman([1], [1]) is None
    assert spearman([2, 2], [1, 3]) is None
    with pytest.raises(ValueError, match=r"^séries de tamanhos diferentes$"):
        spearman([1, 2], [1])


def test_constant_criteria_are_inactive_and_do_not_affect_ranks() -> None:
    x = {"A": {"genomic": 1.0, "expression": 0.0, "brazil": 1.0, "literature": 0.0},
         "B": {"genomic": 0.5, "expression": 0.0, "brazil": 1.0, "literature": 0.0}}  # fmt: skip
    assert active_criteria(x) == ["genomic"]
    assert active_criteria({}) == []
    rec = prioritize({"cultivars": {"RB1": cultivar(assemblies=2), "RB2": cultivar(assemblies=1)}},
                     samples=30)  # fmt: skip
    assert rec["method"]["active_criteria"] == ["genomic"]
    assert [(r["cultivar"], r["p_top10"], r["rank_p5"], r["rank_p95"]) for r in rec["top"]] == [
        ("RB1", 1.0, 1, 1),
        ("RB2", 1.0, 2, 2),
    ]
    assert rec["genomic_expression_spearman"] is None


def test_all_constant_falls_back_to_every_criterion() -> None:
    rec = prioritize({"cultivars": {"A1": cultivar(), "B1": cultivar()}}, samples=5)
    assert rec["method"]["active_criteria"] == list(CRITERIA)
    assert [r["cultivar"] for r in rec["top"]] == ["A1", "B1"]


def test_markdown_reports_inactive_criteria_and_correlation() -> None:
    md = render_markdown(prioritize(report(), samples=20))
    assert "inativos (constantes, fora da amostragem): literature." in md
    assert "genômico e de expressão: " in md
    md2 = render_markdown(prioritize({"cultivars": {"A1": cultivar()}}, samples=2))
    assert "inativos (constantes, fora da amostragem): nenhum." in md2
    assert "expressão: indefinida." in md2
