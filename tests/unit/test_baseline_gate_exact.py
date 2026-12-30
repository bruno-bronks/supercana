"""Valores exatos do gate de baseline (lacunas apontadas pela mutação). Dados sintéticos."""

from pathlib import Path
from typing import Any

from biogen.baseline_gate import (
    NO_CONTEXT,
    NO_MARKERS,
    input_sha256,
    protocol,
    render_markdown,
)
from tests.gate_marking import gate as assess
from tests.gate_marking import links, panel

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


def classification(trait: str) -> dict[str, str]:
    """Classe medida e tecido do alvo primário (gate v3); ensaio próprio de cada publicação."""
    if trait == "trait:biomass":
        return {"tissue": "aboveground", "method_class": "plot-harvest"}
    return {"tissue": "stalk", "method_class": "two-stage-acid"}


def ob(key: str, pub: str, *, value: float = 1.0, verified: bool = True,
       group: tuple[str, str, str] = BIO, context: bool = False) -> dict[str, Any]:  # fmt: skip
    trait, unit, basis = group
    base = {"cultivar_key": key, "trait": trait, "unit": unit, "basis": basis,
            "publication": pub, "value": value, "verified": verified,
            **classification(trait)}  # fmt: skip
    return {**base, **({**CONTEXT, "trial": f"t-{pub}"} if context else {})}


def test_protocol_is_exact() -> None:
    assert protocol() == {
        "version": "5",
        "group": ["trait", "unit", "basis", "tissue", "method_class"],
        "min_cultivars": 30,
        "min_sources": 3,
        "source_rule": "fonte = publicações ligadas por um mesmo ensaio (local, ano e "
        "identificador, todos informados e normalizados); sem os três campos, a publicação é a "
        "fonte",
        "never_pass": ["model-estimate", "other", "unclassified"],
        "min_fold_cultivars": 10,
        "min_folds": 2,
        "validation": "leave-one-source-out agrupado por fonte e cultivar (fonte = "
        "publicações do mesmo ensaio): cultivares da fonte de teste saem do treino",
        "fold_rule": "dobra = fonte com ≥ min_fold_cultivars cultivares exclusivas dela",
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
        "primary_targets": [
            ["trait:biomass", "t/ha/yr", "dry", "aboveground", "plot-harvest"],
            ["trait:biomass", "t/ha/yr", "dry", "aboveground", "component-sum"],
            ["trait:cellulose", "%", "dry", "stalk", "two-stage-acid"],
            ["trait:cellulose", "%", "dry", "stalk", "detergent"],
            ["trait:cellulose", "%", "dry", "stalk", "nir-prediction"],
        ],
        "proxy_targets": [
            ["trait:cane-yield", "t/ha", "fresh", "stalk", "plot-weighing"],
            ["trait:fiber", "%", "fresh", "stalk", "press-method"],
            ["trait:fiber", "%", "fresh", "stalk", "direct-wash"],
            ["trait:fiber", "%", "fresh", "stalk", "nir-prediction"],
            ["trait:fiber", "%", "dry", "stalk", "two-stage-acid"],
            ["trait:fiber", "%", "dry", "stalk", "detergent"],
            ["trait:fiber", "%", "dry", "stalk", "nir-prediction"],
        ],
        "tier_rule": "só grupo-alvo decide; nível registrado = energia se algum alvo de energia "
        "passa, senão substituto; baseline substituto nunca é apresentado como preditor de "
        "biomassa seca ou celulose",
        "eligibility": "elegível = cultivar com genótipo no relatório ENA ou com vínculo de "
        "identidade a um painel de marcadores importado",
        "identity_rule": "marcada = cultivar do grupo cuja observação verificada tem vínculo de "
        "identidade: mesmo conjunto do painel e mesma chave, ou vínculo por evidência literal "
        "com revisor humano; nome igual sozinho nunca basta",
        "min_common_markers": 1000,
        "panel_rule": "painéis ligados às cultivares marcadas do grupo: mesma referência (nome "
        "e versão) e ≥ min_common_markers marcadores comuns a todos (cromossomo, posição, ref e "
        "alt; sem liftover nem reorientação de alelos)",
    }


def test_fingerprint_is_pinned_and_covers_observation_content() -> None:
    rep = {"cultivars": {"Ä1": cultivar()}}
    # v5: a fórmula passa a cobrir painéis e vínculos (ADR-0030); o valor fixado prova que ela
    # não muda sem querer. Forma da observação anterior à v3.
    obs = [{k: v for k, v in ob("Ä1", "p").items() if k not in ("tissue", "method_class")}]
    pan, lin = [panel(["Ä1"])], links(obs, ["Ä1"])
    pinned = input_sha256(rep, obs, pan, lin)
    assert pinned == "05f387f366db3eae614363e0d06de81cebd16e2a3e0ab03a717b63e9569955c0"
    assert pinned != input_sha256(rep, [ob("Ä1", "p", value=2.0)], pan, lin)
    assert pinned != input_sha256(rep, obs, [panel(["Ä1"], sha="b" * 64)], lin)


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
    last_target = "trait:fiber (%, dry, stalk, nir-prediction)"  # v4: último alvo substituto
    assert reasons[-2].startswith(last_target)
    assert reasons[-1] == NO_CONTEXT
    with_ctx = assess(rep, [ob("A1", "p", context=True)], ["A1"])["decision"]["reasons"]
    assert with_ctx[-1].startswith(last_target)


def test_input_counts_are_exact() -> None:
    rep = {"cultivars": {"A1": cultivar(), "B1": cultivar(genotype=False)}}
    obs = [ob("A1", "p"), ob("A1", "q"), ob("B1", "p", verified=False)]
    assert assess(rep, obs, ["A1", "Z9"])["inputs"] == {
        "named_cultivars": 2,
        "genotyped_cultivars": 1,
        "verified_observations": 2,
        "unverified_excluded": 1,
        "marker_cultivars": 2,
        "marker_panels": 1,
        "identity_links": 2,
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
    row = "| trait:biomass (t/ha/yr, dry, aboveground, plot-harvest) | energia | 30 | 30 | 3 | 3 |"
    assert row + " 3 | 30 | 1 | 1000 | 30 | sim |" in md
