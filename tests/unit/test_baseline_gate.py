"""INV-33 a INV-36 — gate de suficiência e decisão de baseline.

Relatórios e observações sintéticos, só para exercitar as regras; não são evidência.
"""

from typing import Any

import pytest

from biogen.baseline_gate import (
    MAX_PRIORITIES,
    MIN_CULTIVARS,
    NO_CONTEXT,
    NO_MARKERS,
    NO_TRAIN,
    TRAIN,
    input_sha256,
    protocol,
    render_markdown,
)
from tests.gate_marking import gate as assess
from tests.gate_marking import links, panel

BIO = ("trait:biomass", "t/ha/yr", "dry")


def cultivar(*, genotype: bool = True, assemblies: int = 0, runs: dict[str, int] | None = None,
             titles: int = 0) -> dict[str, Any]:  # fmt: skip
    return {
        "genotype": genotype,
        "assemblies": [f"GCA_{i:09d}" for i in range(assemblies)],
        "runs": runs or {},
        "literature": [{"publication": f"p{i}"} for i in range(titles)],
    }


def report(n: int, **kw: Any) -> dict[str, Any]:
    return {"cultivars": {f"C{i:03d}": cultivar(**kw) for i in range(n)}}


CONTEXT = {"cycle": "planta", "age_months": 12, "irrigation": "não", "site": "s",
           "year": 2020, "replicates": 4, "trial": "t"}  # fmt: skip


def classification(trait: str) -> dict[str, str]:
    """Classe medida e tecido do alvo primário (gate v3); ensaio próprio de cada publicação."""
    if trait == "trait:biomass":
        return {"tissue": "aboveground", "method_class": "plot-harvest"}
    return {"tissue": "stalk", "method_class": "two-stage-acid"}


def ob(
    key: str,
    pub: str,
    group: tuple[str, str, str] = BIO,
    *,
    verified: bool = True,
    context: bool = True,
) -> dict[str, Any]:
    trait, unit, basis = group
    base = {"cultivar_key": key, "trait": trait, "unit": unit, "basis": basis,
            "publication": pub, "value": 1.0, "verified": verified,
            **classification(trait)}  # fmt: skip
    return {**base, **({**CONTEXT, "trial": f"t-{pub}"} if context else {})}


def spread(n: int, pubs: int, group: tuple[str, str, str] = BIO) -> list[dict[str, Any]]:
    """n cultivares repartidas em `pubs` publicações, uma observação cada."""
    return [ob(f"C{i:03d}", f"pub{i % pubs}", group) for i in range(n)]


def keys(n: int) -> set[str]:
    return {f"C{i:03d}" for i in range(n)}


def reason(group: str) -> str:
    return (
        f"{group}: 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; "
        "0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; "
        "painel: nenhum painel ligado"
    )


def bio(rec: dict[str, Any]) -> dict[str, Any]:
    return next(g for g in rec["groups"] if (g["trait"], g["unit"], g["basis"]) == BIO)


def test_empty_inventory_means_do_not_train_with_numeric_reasons() -> None:
    rec = assess({"cultivars": {}}, [])
    assert rec["decision"] == {
        "train": False,
        "outcome": NO_TRAIN,
        "reasons": [
            reason("trait:biomass (t/ha/yr, dry, aboveground, plot-harvest)"),
            reason("trait:biomass (t/ha/yr, dry, aboveground, component-sum)"),
            reason("trait:cellulose (%, dry, stalk, two-stage-acid)"),
            reason("trait:cellulose (%, dry, stalk, detergent)"),
            reason("trait:cellulose (%, dry, stalk, nir-prediction)"),
            # v4: alvos substitutos (ADR-0025)
            reason("trait:cane-yield (t/ha, fresh, stalk, plot-weighing)"),
            reason("trait:fiber (%, fresh, stalk, press-method)"),
            reason("trait:fiber (%, fresh, stalk, direct-wash)"),
            reason("trait:fiber (%, fresh, stalk, nir-prediction)"),
            reason("trait:fiber (%, dry, stalk, two-stage-acid)"),
            reason("trait:fiber (%, dry, stalk, detergent)"),
            reason("trait:fiber (%, dry, stalk, nir-prediction)"),
            NO_MARKERS,
            NO_CONTEXT,
        ],
        "target_tier": None,
    }
    assert [(g["trait"], g["primary"], g["passes"]) for g in rec["groups"]] == [
        ("trait:biomass", True, False),
        ("trait:biomass", True, False),
        ("trait:cellulose", True, False),
        ("trait:cellulose", True, False),
        ("trait:cellulose", True, False),
        ("trait:cane-yield", False, False),
        *[("trait:fiber", False, False)] * 6,
    ]
    assert rec["inputs"] == {
        "named_cultivars": 0,
        "genotyped_cultivars": 0,
        "verified_observations": 0,
        "unverified_excluded": 0,
        "marker_cultivars": 0,
        "marker_panels": 0,
        "identity_links": 0,
    }
    assert rec["protocol"] == protocol()
    assert rec["curation_priorities"] == []


def test_sufficient_data_opens_the_gate() -> None:
    rec = assess(report(30), spread(30, 3), keys(30))
    g = bio(rec)
    assert g == {
        "trait": "trait:biomass",
        "unit": "t/ha/yr",
        "basis": "dry",
        "tissue": "aboveground",
        "method_class": "plot-harvest",
        "primary": True,
        "tier": "energia",
        "cultivars_with_phenotype": 30,
        "eligible_cultivars": 30,
        "publications": 3,
        "sources": 3,
        "folds": 3,
        "cultivars_with_markers": 30,
        "panels": 1,
        "reference": "R570 1",
        "common_markers": 1000,
        "panel_problem": None,
        "cultivars_with_context": 30,
        "checks": {
            "cultivars": True,
            "sources": True,
            "folds": True,
            "markers": True,
            "panel": True,
            "context": True,
            "method": True,
        },
        "passes": True,
    }
    assert rec["decision"] == {
        "train": True,
        "outcome": TRAIN,
        "target_tier": "energia",
        "reasons": [],
    }


@pytest.mark.parametrize(
    ("n", "pubs", "markers", "failed"),
    [
        (29, 3, 30, ["cultivars", "markers", "context"]),  # marcadas e contexto ⊆ elegíveis
        (30, 2, 30, ["sources"]),
        (30, 3, 29, ["markers"]),
    ],
)
def test_each_threshold_is_inclusive_and_independent(
    n: int, pubs: int, markers: int, failed: list[str]
) -> None:
    g = bio(assess(report(30), spread(n, pubs), keys(markers)))
    assert [k for k, ok in g["checks"].items() if not ok] == failed
    assert g["passes"] is False


def test_folds_count_only_cultivars_exclusive_to_the_publication() -> None:
    obs = [ob(f"C{i:03d}", "big") for i in range(20)]
    obs += [ob(f"C{i:03d}", "second") for i in range(20, 30)]
    obs += [ob("C000", "third")]
    g = bio(assess(report(30), obs, keys(30)))
    assert (g["publications"], g["folds"], g["passes"]) == (3, 2, True)
    obs.append(ob("C020", "big"))  # C020 deixa de ser exclusiva de "second": 9 < 10
    g = bio(assess(report(30), obs, keys(30)))
    assert (g["publications"], g["folds"]) == (3, 1)
    assert [k for k, ok in g["checks"].items() if not ok] == ["folds"]


def test_context_is_required_per_cultivar() -> None:
    obs = spread(30, 3)
    obs[0] = ob("C000", "pub0", context=False)
    obs[1] = {**ob("C001", "pub1"), "trial": ""}
    rec = assess(report(30), obs, keys(30))
    g = bio(rec)
    assert g["cultivars_with_context"] == 28
    assert [k for k, ok in g["checks"].items() if not ok] == ["context"]
    assert NO_CONTEXT not in rec["decision"]["reasons"]
    no_ctx = assess(report(30), [ob("C000", "p", context=False)], keys(30))
    assert no_ctx["decision"]["reasons"][-1] == NO_CONTEXT


def test_unverified_fresh_and_ungenotyped_never_count() -> None:
    rep = report(30)
    rep["cultivars"]["C000"]["genotype"] = False  # v4: sem genótipo ENA e sem marcadores
    obs = spread(30, 3)
    obs[1]["verified"] = False
    fresh = [ob(f"C{i:03d}", "pubF", ("trait:biomass", "t/ha/yr", "fresh")) for i in range(30)]
    rec = assess(rep, obs + fresh, keys(30) - {"C000"})
    g = bio(rec)
    assert (g["cultivars_with_phenotype"], g["eligible_cultivars"]) == (29, 28)
    fresh_g = next(  # v4: fibra fresca também é grupo listado
        x for x in rec["groups"] if x["basis"] == "fresh" and x["trait"] == "trait:biomass"
    )
    assert (fresh_g["primary"], fresh_g["publications"]) == (False, 1)
    assert rec["inputs"]["unverified_excluded"] == 1
    assert rec["decision"]["train"] is False


def test_groups_are_primary_first_then_sorted() -> None:
    obs = [
        ob("C000", "p", ("trait:lignin", "%", "dry")),
        ob("C000", "p", ("trait:fiber", "%", "dry")),
    ]
    rec = assess(report(1), obs)
    assert [g["trait"] for g in rec["groups"]] == [
        "trait:biomass",
        "trait:biomass",
        "trait:cellulose",
        "trait:cellulose",
        "trait:cellulose",
        "trait:cane-yield",  # v4: alvos substitutos depois dos de energia
        *["trait:fiber"] * 6,
        "trait:lignin",
    ]


def test_curation_priorities_order_flags_and_cap() -> None:
    cultivars = {
        "RB867515": cultivar(
            assemblies=1, runs={"WGS (GENOMIC)": 2, "RNA-Seq (TRANSCRIPTOMIC)": 9}
        ),
        "Q240": cultivar(runs={"GBS (GENOMIC)": 3, "WGS (METAGENOMIC)": 50}, titles=2),
        "AAA1": cultivar(runs={"WGS (GENOMIC)": 3}),
        "NOGENO": cultivar(genotype=False, runs={"RNA-Seq (TRANSCRIPTOMIC)": 99}),
        "OBSERVED": cultivar(assemblies=9),
    }
    rec = assess({"cultivars": cultivars}, [ob("OBSERVED", "p")])
    assert rec["curation_priorities"] == [
        {"cultivar": "AAA1", "genotype_evidence": 3, "brazil": False, "titles": 0},
        {"cultivar": "Q240", "genotype_evidence": 3, "brazil": False, "titles": 2},
        {"cultivar": "RB867515", "genotype_evidence": 3, "brazil": True, "titles": 0},
    ]
    assert len(assess(report(40), [])["curation_priorities"]) == MAX_PRIORITIES


def test_fingerprint_ignores_order_and_tracks_content() -> None:
    rep, obs = report(3), spread(3, 2)
    two = [panel(["C000", "C001"])]
    base = input_sha256(rep, obs, two, links(obs, ["C001", "C000"]))
    assert base == input_sha256(rep, list(reversed(obs)), two, links(obs, ["C000", "C001"]) * 2)
    assert base != input_sha256(rep, obs, [panel(["C000"])], links(obs, ["C000", "C001"]))
    assert base != input_sha256(rep, obs, two, links(obs, ["C000"]))
    assert base != input_sha256(rep, obs[:2], two, links(obs, ["C000", "C001"]))
    assert assess(rep, obs, ["C000", "C001"])["input_sha256"] == base


def test_markdown_states_decision_reasons_and_tables() -> None:
    md = render_markdown(assess(report(2, assemblies=1), []))
    assert md.startswith("# Decisão de baseline preditivo (protocolo v5)\n")
    assert "**não treinar** (treinar: não)." in md
    assert f"- {NO_MARKERS}" in md
    row = "| trait:biomass (t/ha/yr, dry, aboveground, plot-harvest) | energia | 0 | 0 | 0 | 0 |"
    assert row + " 0 | 0 | 0 | 0 | 0 | não |" in md
    assert "| C000 | 1 | não | 0 |" in md
    assert md.endswith("\n")
    open_md = render_markdown(assess(report(30), spread(30, 3), keys(30)))
    assert f"**{TRAIN}** (treinar: sim)." in open_md


def test_threshold_constant_matches_reason_text() -> None:
    assert (
        f"0/{MIN_CULTIVARS} cultivares" in assess({"cultivars": {}}, [])["decision"]["reasons"][0]
    )
