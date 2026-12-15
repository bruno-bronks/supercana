"""Valores exatos do gate de baseline (lacunas apontadas pela mutação). Dados sintéticos."""

from pathlib import Path
from typing import Any

from biogen.baseline_gate import (
    NO_CONTEXT,
    NO_MARKERS,
    assess,
    input_sha256,
    protocol,
    render_markdown,
)

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "baseline_decision_golden.md"
BIO = ("trait:biomass", "t/ha/yr", "dry")


def cultivar(assemblies: int = 0, runs: dict[str, int] | None = None, titles: int = 0,
             genotype: bool = True) -> dict[str, Any]:  # fmt: skip
    return {
        "genotype": genotype,
        "assemblies": [f"GCA_{i:09d}" for i in range(assemblies)],
        "runs": runs or {},
        "literature": [{"publication": f"p{i}"} for i in range(titles)],
    }


CONTEXT = {"cycle": "planta", "age_months": 12, "irrigation": "não", "site": "s",
           "year": 2020, "replicates": 4, "trial": "t"}  # fmt: skip


def ob(key: str, pub: str, *, value: float = 1.0, verified: bool = True,
       group: tuple[str, str, str] = BIO, context: bool = False) -> dict[str, Any]:  # fmt: skip
    trait, unit, basis = group
    base = {"cultivar_key": key, "trait": trait, "unit": unit, "basis": basis,
            "publication": pub, "value": value, "verified": verified}  # fmt: skip
    return {**base, **(CONTEXT if context else {})}


def test_protocol_is_exact() -> None:
    assert protocol() == {
        "version": "2",
        "min_cultivars": 30,
        "min_publications": 3,
        "min_fold_cultivars": 10,
        "min_folds": 2,
        "validation": "leave-one-publication-out agrupado por publicação e cultivar: "
        "cultivares da publicação de teste saem do treino",
        "fold_rule": "dobra = publicação com ≥ min_fold_cultivars cultivares exclusivas dela",
        "unit": "cultivar × publicação × ambiente; média dentro da publicação, ponderada pelo n "
        "informado",
        "context_fields": [
            "cycle",
            "age_months",
            "irrigation",
            "site",
            "year",
            "replicates",
            "trial",
        ],
        "comparator": "média do treino",
        "metrics": ["RMSE", "Spearman"],
        "win_rule": "RMSE menor que o da média do treino em ≥ 2/3 das dobras e Spearman "
        "agrupado com IC 95% por bootstrap acima de 0; reportar também o RMSE após centralizar "
        "pela média da publicação de teste (limites de engenharia, sem calibração)",
        "primary_targets": [["trait:biomass", "t/ha/yr", "dry"], ["trait:cellulose", "%", "dry"]],
    }


def test_fingerprint_is_pinned_and_covers_observation_content() -> None:
    rep = {"cultivars": {"Ä1": cultivar()}}
    obs = [ob("Ä1", "p")]
    pinned = input_sha256(rep, obs, ["Ä1"])
    assert pinned == "d3fa13f2b9f00466f822d334f60f8c49e0207c0e1808f4524e04005ad997cb1d"
    assert pinned != input_sha256(rep, [ob("Ä1", "p", value=2.0)], ["Ä1"])


def test_fold_needs_ten_cultivars_not_nine() -> None:
    rep = {"cultivars": {f"C{i}": cultivar() for i in range(19)}}
    obs = [ob(f"C{i}", "big") for i in range(10)] + [ob(f"C{i}", "small") for i in range(10, 19)]
    g = assess(rep, obs)["groups"][0]
    assert (g["publications"], g["folds"]) == (2, 1)


def test_priorities_put_more_evidence_first() -> None:
    rep = {"cultivars": {"A1": cultivar(assemblies=1), "B1": cultivar(assemblies=5)}}
    assert [r["cultivar"] for r in assess(rep, [])["curation_priorities"]] == ["B1", "A1"]


def test_no_markers_reason_only_when_markers_are_absent() -> None:
    rep = {"cultivars": {"A1": cultivar()}}
    reasons = assess(rep, [], ["A1"])["decision"]["reasons"]
    assert NO_MARKERS not in reasons
    assert reasons[-2].startswith("trait:cellulose")
    assert reasons[-1] == NO_CONTEXT
    with_ctx = assess(rep, [ob("A1", "p", context=True)], ["A1"])["decision"]["reasons"]
    assert with_ctx[-1].startswith("trait:cellulose")


def test_input_counts_are_exact() -> None:
    rep = {"cultivars": {"A1": cultivar(), "B1": cultivar(genotype=False)}}
    obs = [ob("A1", "p"), ob("A1", "q"), ob("B1", "p", verified=False)]
    assert assess(rep, obs, ["A1", "Z9"])["inputs"] == {
        "named_cultivars": 2,
        "genotyped_cultivars": 1,
        "verified_observations": 2,
        "unverified_excluded": 1,
        "marker_cultivars": 2,
    }


def golden_record() -> dict[str, Any]:
    rep = {
        "cultivars": {
            "RB867515": cultivar(assemblies=1, runs={"WGS (GENOMIC)": 2}, titles=1),
            "R570": cultivar(runs={"GBS (GENOMIC)": 1, "RNA-Seq (TRANSCRIPTOMIC)": 4}),
            "SP803280": cultivar(assemblies=2),
        }
    }
    obs = [
        ob("SP803280", "pub:doi:10.1/a", value=40.0),
        ob("SP803280", "pub:doi:10.1/b", value=38.0, verified=False),
        ob("R570", "pub:doi:10.1/a", value=21.0, group=("trait:lignin", "%", "dry")),
    ]
    return assess(rep, obs, ["SP803280"])


def test_markdown_matches_reviewed_golden_file() -> None:
    assert render_markdown(golden_record()) == GOLDEN.read_text(encoding="utf-8")


def test_markdown_marks_passing_group() -> None:
    rep = {"cultivars": {f"C{i:02d}": cultivar() for i in range(30)}}
    obs = [ob(f"C{i:02d}", f"pub{i % 3}", context=True) for i in range(30)]
    md = render_markdown(assess(rep, obs, [f"C{i:02d}" for i in range(30)]))
    assert "| trait:biomass (t/ha/yr, dry) | sim | 30 | 30 | 3 | 3 | 30 | 30 | sim |" in md
