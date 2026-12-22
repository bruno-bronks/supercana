"""Gate de suficiência e decisão de baseline (Sprint 5; INV-33 a INV-36; ADR-0014).

Função pura sobre o relatório da Sprint 4 e as observações curadas: sem rede, sem relógio,
sem treino. O protocolo é pré-registrado (docs/specs/baseline-gate.md); mudar um limite
exige nova versão. O código de treino só existe depois que o gate abrir.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from biogen.inventory_report import GENOMIC, GENOTYPING, brazil_program

# v2 (Sprint 6, revisão científica R-11…R-18): dobras só com cultivares exclusivas da
# publicação, mínimo 10 por dobra, contexto de ensaio obrigatório, regra de vitória e unidade
# de análise pré-registradas. A v1 (Sprint 5) fica registrada em docs/specs/baseline-gate.md.
PROTOCOL_VERSION = "2"
MIN_CULTIVARS = 30
MIN_PUBLICATIONS = 3
MIN_FOLD_CULTIVARS = 10
MIN_FOLDS = 2
CONTEXT_FIELDS = ("cycle", "age_months", "irrigation", "site", "year", "replicates", "trial")
MAX_PRIORITIES = 25
PRIMARY_TARGETS: tuple[tuple[str, str, str], ...] = (
    ("trait:biomass", "t/ha/yr", "dry"),
    ("trait:cellulose", "%", "dry"),
)
VALIDATION = (
    "leave-one-publication-out agrupado por publicação e cultivar: "
    "cultivares da publicação de teste saem do treino"
)
UNIT = "cultivar × publicação × ambiente; média dentro da publicação, ponderada pelo n informado"
WIN_RULE = (
    "RMSE menor que o da média do treino em ≥ 2/3 das dobras e Spearman agrupado com "
    "IC 95% por bootstrap acima de 0; reportar também o RMSE após centralizar pela média "
    "da publicação de teste (limites de engenharia, sem calibração)"
)
COMPARATOR = "média do treino"
METRICS = ("RMSE", "Spearman")
NO_TRAIN = "não treinar"
TRAIN = "elegível: treinar conforme o protocolo pré-registrado (treino exige ADR e revisão)"
NO_MARKERS = (
    "nenhuma matriz de marcadores local: metadado ENA indica sequência disponível, "
    "não genótipo chamado"
)
NO_CONTEXT = (
    "nenhuma observação com contexto de ensaio completo (ciclo, idade, irrigação, local, "
    "ano, repetições, ensaio): campo não informado na fonte fica nulo e a observação não conta"
)
_GENOTYPE_LABELS = frozenset(f"{s} ({GENOMIC})" for s in GENOTYPING)

Group = tuple[str, str, str]


def protocol() -> dict[str, Any]:
    return {
        "version": PROTOCOL_VERSION,
        "min_cultivars": MIN_CULTIVARS,
        "min_publications": MIN_PUBLICATIONS,
        "min_fold_cultivars": MIN_FOLD_CULTIVARS,
        "min_folds": MIN_FOLDS,
        "validation": VALIDATION,
        "fold_rule": "dobra = publicação com ≥ min_fold_cultivars cultivares exclusivas dela",
        "unit": UNIT,
        "context_fields": list(CONTEXT_FIELDS),
        "comparator": COMPARATOR,
        "metrics": list(METRICS),
        "win_rule": WIN_RULE,
        "primary_targets": [list(t) for t in PRIMARY_TARGETS],
    }


def _canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def input_sha256(
    report: Mapping[str, Any],
    observations: Iterable[Mapping[str, Any]],
    markers: Iterable[str],
) -> str:
    obs = sorted(_canonical(dict(o)) for o in observations)
    payload = {"report": report, "observations": obs, "markers": sorted(set(markers))}
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _group_stats(
    group: Group,
    pubs_by_cultivar: Mapping[str, set[str]],
    genotyped: set[str],
    markers: frozenset[str],
    with_context: set[str],
) -> dict[str, Any]:
    eligible = sorted(k for k in pubs_by_cultivar if k in genotyped)
    pubs: set[str] = set()
    exclusive: dict[str, int] = defaultdict(int)
    for key in eligible:
        pubs |= pubs_by_cultivar[key]
        if len(pubs_by_cultivar[key]) == 1:
            exclusive[next(iter(pubs_by_cultivar[key]))] += 1
    folds = sum(n >= MIN_FOLD_CULTIVARS for n in exclusive.values())
    marked = sum(k in markers for k in eligible)
    contextual = sum(k in with_context for k in eligible)
    checks = {
        "cultivars": len(eligible) >= MIN_CULTIVARS,
        "publications": len(pubs) >= MIN_PUBLICATIONS,
        "folds": folds >= MIN_FOLDS,
        "markers": marked >= MIN_CULTIVARS,
        "context": contextual >= MIN_CULTIVARS,
    }
    trait, unit, basis = group
    return {
        "trait": trait,
        "unit": unit,
        "basis": basis,
        "primary": group in PRIMARY_TARGETS,
        "cultivars_with_phenotype": len(pubs_by_cultivar),
        "eligible_cultivars": len(eligible),
        "publications": len(pubs),
        "folds": folds,
        "cultivars_with_markers": marked,
        "cultivars_with_context": contextual,
        "checks": checks,
        "passes": all(checks.values()),
    }


def _reason(g: Mapping[str, Any]) -> str:
    return (
        f"{g['trait']} ({g['unit']}, {g['basis']}): "
        f"{g['eligible_cultivars']}/{MIN_CULTIVARS} cultivares com genótipo e fenótipo; "
        f"{g['publications']}/{MIN_PUBLICATIONS} publicações; "
        f"{g['folds']}/{MIN_FOLDS} dobras; "
        f"{g['cultivars_with_markers']}/{MIN_CULTIVARS} com marcadores; "
        f"{g['cultivars_with_context']}/{MIN_CULTIVARS} com contexto de ensaio"
    )


def _has_context(o: Mapping[str, Any]) -> bool:
    return all(o.get(f) not in (None, "") for f in CONTEXT_FIELDS)


def _genotype_evidence(c: Mapping[str, Any]) -> int:
    runs = sum(int(n) for label, n in c["runs"].items() if label in _GENOTYPE_LABELS)
    return len(c["assemblies"]) + runs


def _priorities(cultivars: Mapping[str, Mapping[str, Any]], observed: set[str]) -> list[Any]:
    rows: list[dict[str, Any]] = [
        {
            "cultivar": key,
            "genotype_evidence": _genotype_evidence(c),
            "brazil": brazil_program(key) is not None,
            "titles": len(c["literature"]),
        }
        for key, c in cultivars.items()
        if c["genotype"] and key not in observed
    ]
    rows.sort(key=lambda r: (-r["genotype_evidence"], r["cultivar"]))
    return rows[:MAX_PRIORITIES]


def assess(
    report: Mapping[str, Any],
    observations: Iterable[Mapping[str, Any]],
    markers: Iterable[str] = (),
) -> dict[str, Any]:
    obs = list(observations)
    marker_set = frozenset(markers)
    cultivars: Mapping[str, Mapping[str, Any]] = report["cultivars"]
    genotyped = {k for k, c in cultivars.items() if c["genotype"]}
    by_group: dict[Group, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    context: dict[Group, set[str]] = defaultdict(set)
    for o in obs:
        if o["verified"]:
            g = (o["trait"], o["unit"], o["basis"])
            by_group[g][o["cultivar_key"]].add(o["publication"])
            if _has_context(o):
                context[g].add(o["cultivar_key"])
    order = list(PRIMARY_TARGETS) + sorted(set(by_group) - set(PRIMARY_TARGETS))
    groups = [
        _group_stats(g, by_group.get(g, {}), genotyped, marker_set, context.get(g, set()))
        for g in order
    ]
    train = any(g["passes"] for g in groups)
    reasons = [] if train else [_reason(g) for g in groups if g["primary"]]
    if not train and not marker_set:
        reasons.append(NO_MARKERS)
    if not train and not any(context.values()):
        reasons.append(NO_CONTEXT)
    observed = {k for g in by_group.values() for k in g}
    return {
        "protocol": protocol(),
        "input_sha256": input_sha256(report, obs, marker_set),
        "inputs": {
            "named_cultivars": len(cultivars),
            "genotyped_cultivars": len(genotyped),
            "verified_observations": sum(bool(o["verified"]) for o in obs),
            "unverified_excluded": sum(not o["verified"] for o in obs),
            "marker_cultivars": len(marker_set),
        },
        "groups": groups,
        "decision": {"train": train, "outcome": TRAIN if train else NO_TRAIN, "reasons": reasons},
        "curation_priorities": _priorities(cultivars, observed),
    }


def _yes(flag: object) -> str:
    return "sim" if flag else "não"


def render_markdown(rec: Mapping[str, Any]) -> str:
    p, inp, dec = rec["protocol"], rec["inputs"], rec["decision"]
    lines = [
        f"# Decisão de baseline preditivo (protocolo v{rec['protocol']['version']})",
        "",
        "Gerado por `biogen baseline assess` a partir do inventário e do relatório da "
        "Sprint 4, sem rede e sem treino. Protocolo pré-registrado em "
        "`docs/specs/baseline-gate.md`.",
        "",
        "## 1. Decisão",
        f"**{dec['outcome']}** (treinar: {_yes(dec['train'])}).",
        "",
    ]
    lines += [f"- {r}" for r in dec["reasons"]]
    lines += [
        "",
        f"Impressão digital das entradas (SHA-256): `{rec['input_sha256']}`.",
        "",
        "## 2. Entradas",
        f"Cultivares nomeadas: {inp['named_cultivars']}. Com genótipo (metadado): "
        f"{inp['genotyped_cultivars']}. Observações verificadas: "
        f"{inp['verified_observations']} (excluídas por trecho não verificado: "
        f"{inp['unverified_excluded']}). Cultivares com matriz de marcadores: "
        f"{inp['marker_cultivars']}.",
        "",
        f"## 3. Protocolo (versão {p['version']})",
        f"- Mínimo de cultivares com genótipo e fenótipo no grupo: {p['min_cultivars']}.",
        f"- Mínimo de publicações distintas: {p['min_publications']}.",
        f"- Dobras: publicações com ≥ {p['min_fold_cultivars']} cultivares elegíveis "
        f"exclusivas; mínimo {p['min_folds']}.",
        f"- Validação: {p['validation']}; comparador: {p['comparator']}; métricas: "
        f"{', '.join(p['metrics'])}.",
        f"- Unidade de análise: {p['unit']}.",
        f"- Contexto obrigatório: {', '.join(p['context_fields'])}.",
        f"- Regra de vitória: {p['win_rule']}.",
        "- Limites provisórios (decisão de engenharia, sujeitos à revisão científica).",
        "",
        "## 4. Grupos (característica, unidade, base)",
        "",
        "| Grupo | Primário | Com fenótipo | Elegíveis | Publicações | Dobras | Marcadores "
        "| Contexto | Passa |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {g['trait']} ({g['unit']}, {g['basis']}) | {_yes(g['primary'])} | "
        f"{g['cultivars_with_phenotype']} | {g['eligible_cultivars']} | {g['publications']} | "
        f"{g['folds']} | {g['cultivars_with_markers']} | {g['cultivars_with_context']} | "
        f"{_yes(g['passes'])} |"
        for g in rec["groups"]
    ]
    lines += [
        "",
        "## 5. Prioridades de curadoria fenotípica",
        "Cultivares com genótipo (metadado ENA) e sem observação verificada, por volume de "
        "evidência genômica (montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC).",
        "",
        "| Cultivar | Evidência genômica | Brasil | Títulos no catálogo |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {r['cultivar']} | {r['genotype_evidence']} | {_yes(r['brazil'])} | {r['titles']} |"
        for r in rec["curation_priorities"]
    ]
    return "\n".join(lines) + "\n"
