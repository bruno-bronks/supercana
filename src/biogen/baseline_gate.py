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

from biogen.inventory import METHOD_CLASSES
from biogen.inventory_report import GENOMIC, GENOTYPING, brazil_program

# v4 (Sprint 13, ADR-0025): alvos substitutos (TCH e fibra) ao lado dos alvos de energia
# da v3; só grupo-alvo decide; elegível = genótipo ENA ou matriz de marcadores. Limites da v3.
# v3 (Sprint 12, ADR-0024; R-17, R-18): grupo inclui tecido e classe do método; alvos
# primários só em classes medidas; publicações do mesmo ensaio (local, ano, identificador)
# contam como uma fonte. v1 a v3 ficam em docs/specs/baseline-gate.md.
PROTOCOL_VERSION = "4"
MIN_CULTIVARS = 30
MIN_PUBLICATIONS = 3  # mínimo de fontes independentes (nome mantido: partner.py)
MIN_FOLD_CULTIVARS = 10
MIN_FOLDS = 2
CONTEXT_FIELDS = ("cycle", "age_months", "irrigation", "site", "year", "replicates", "trial")
MAX_PRIORITIES = 25
PRIMARY_TARGETS: tuple[tuple[str, str, str], ...] = (
    ("trait:biomass", "t/ha/yr", "dry"),
    ("trait:cellulose", "%", "dry"),
)
PRIMARY_TISSUE = {"trait:biomass": "aboveground", "trait:cellulose": "stalk"}
UNCLASSIFIED = "unclassified"
NEVER_PASS = frozenset({"model-estimate", "other", UNCLASSIFIED})
MEASURED_CLASSES = frozenset(METHOD_CLASSES) - NEVER_PASS
GROUP_FIELDS = ("trait", "unit", "basis", "tissue", "method_class")
TRIAL_FIELDS = ("site", "year", "trial")
SOURCE_RULE = (
    "fonte = publicações ligadas por um mesmo ensaio (local, ano e identificador, todos "
    "informados e normalizados); sem os três campos, a publicação é a fonte"
)
VALIDATION = (
    "leave-one-source-out agrupado por fonte e cultivar (fonte = publicações do mesmo "
    "ensaio): cultivares da fonte de teste saem do treino"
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
TRAIN_PROXY = (
    "elegível só em alvo substituto: treinar baseline substituto conforme o protocolo "
    "pré-registrado; não prevê biomassa seca nem celulose (treino exige ADR e revisão)"
)
ENERGY = "energia"
PROXY = "substituto"
ELIGIBILITY = (
    "elegível = cultivar com genótipo no relatório ENA ou com linha na matriz de marcadores"
)
TIER_RULE = (
    "só grupo-alvo decide; nível registrado = energia se algum alvo de energia passa, "
    "senão substituto; baseline substituto nunca é apresentado como preditor de "
    "biomassa seca ou celulose"
)
NO_MARKERS = (
    "nenhuma matriz de marcadores local: metadado ENA indica sequência disponível, "
    "não genótipo chamado"
)
NO_CONTEXT = (
    "nenhuma observação com contexto de ensaio completo (ciclo, idade, irrigação, local, "
    "ano, repetições, ensaio): campo não informado na fonte fica nulo e a observação não conta"
)
_GENOTYPE_LABELS = frozenset(f"{s} ({GENOMIC})" for s in GENOTYPING)

Group = tuple[str, str, str, str, str]
# Ordem do vocabulário: biomassa (plot-harvest, component-sum); celulose (ácido, detergente, NIR).
PRIMARY_GROUPS: tuple[Group, ...] = tuple(
    (trait, unit, basis, PRIMARY_TISSUE[trait], cls)
    for trait, unit, basis in PRIMARY_TARGETS
    for cls in METHOD_CLASSES
    if cls in MEASURED_CLASSES and trait in METHOD_CLASSES[cls]
)
# Alvos substitutos da v4, fixados na spec antes de qualquer importação (ordem da spec).
PROXY_GROUPS: tuple[Group, ...] = (
    ("trait:cane-yield", "t/ha", "fresh", "stalk", "plot-weighing"),
    ("trait:fiber", "%", "fresh", "stalk", "press-method"),
    ("trait:fiber", "%", "fresh", "stalk", "direct-wash"),
    ("trait:fiber", "%", "fresh", "stalk", "nir-prediction"),
    ("trait:fiber", "%", "dry", "stalk", "two-stage-acid"),
    ("trait:fiber", "%", "dry", "stalk", "detergent"),
    ("trait:fiber", "%", "dry", "stalk", "nir-prediction"),
)
TARGET_GROUPS = PRIMARY_GROUPS + PROXY_GROUPS
_TIER = {**dict.fromkeys(PRIMARY_GROUPS, ENERGY), **dict.fromkeys(PROXY_GROUPS, PROXY)}


def protocol() -> dict[str, Any]:
    return {
        "version": PROTOCOL_VERSION,
        "group": list(GROUP_FIELDS),
        "min_cultivars": MIN_CULTIVARS,
        "min_sources": MIN_PUBLICATIONS,
        "source_rule": SOURCE_RULE,
        "never_pass": sorted(NEVER_PASS),
        "min_fold_cultivars": MIN_FOLD_CULTIVARS,
        "min_folds": MIN_FOLDS,
        "validation": VALIDATION,
        "fold_rule": "dobra = fonte com ≥ min_fold_cultivars cultivares exclusivas dela",
        "unit": UNIT,
        "context_fields": list(CONTEXT_FIELDS),
        "comparator": COMPARATOR,
        "metrics": list(METRICS),
        "win_rule": WIN_RULE,
        "primary_targets": [list(t) for t in PRIMARY_GROUPS],
        "proxy_targets": [list(t) for t in PROXY_GROUPS],
        "tier_rule": TIER_RULE,
        "eligibility": ELIGIBILITY,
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


def _norm(v: object) -> str | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    text = " ".join(str(v).split()).casefold()
    return text or None


def trial_key(o: Mapping[str, Any]) -> str | None:
    """Identidade normalizada do ensaio; None se local, ano ou identificador faltar (R-18)."""
    parts = [_norm(o.get(f)) for f in TRIAL_FIELDS]
    return None if None in parts else "|".join(p or "" for p in parts)


def _sources(obs: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Publicação → fonte: a menor publicação do componente ligado por ensaios em comum."""
    parent: dict[str, str] = {}

    def find(p: str) -> str:
        while parent.setdefault(p, p) != p:
            p = parent[p]
        return p

    first: dict[str, str] = {}
    for o in obs:
        pub = o["publication"]
        find(pub)
        key = trial_key(o)
        if key is None:
            continue
        a, b = find(pub), find(first.setdefault(key, pub))
        if a != b:
            parent[max(a, b)] = min(a, b)
    return {p: find(p) for p in parent}


def _group_of(o: Mapping[str, Any]) -> Group:
    return (
        o["trait"],
        o["unit"],
        o["basis"],
        o.get("tissue") or UNCLASSIFIED,
        o.get("method_class") or UNCLASSIFIED,
    )


def _group_stats(  # noqa: PLR0913  # depois do grupo, todos nomeados
    group: Group,
    pubs_by_cultivar: Mapping[str, set[str]],
    *,
    source_of: Mapping[str, str],
    genotyped: set[str],
    markers: frozenset[str],
    with_context: set[str],
) -> dict[str, Any]:
    eligible = sorted(k for k in pubs_by_cultivar if k in genotyped or k in markers)
    pubs: set[str] = set()
    sources: set[str] = set()
    exclusive: dict[str, int] = defaultdict(int)
    for key in eligible:
        pubs |= pubs_by_cultivar[key]
        own = {source_of[p] for p in pubs_by_cultivar[key]}
        sources |= own
        if len(own) == 1:
            exclusive[next(iter(own))] += 1
    folds = sum(n >= MIN_FOLD_CULTIVARS for n in exclusive.values())
    marked = sum(k in markers for k in eligible)
    contextual = sum(k in with_context for k in eligible)
    trait, unit, basis, tissue, cls = group
    checks = {
        "cultivars": len(eligible) >= MIN_CULTIVARS,
        "sources": len(sources) >= MIN_PUBLICATIONS,
        "folds": folds >= MIN_FOLDS,
        "markers": marked >= MIN_CULTIVARS,
        "context": contextual >= MIN_CULTIVARS,
        "method": cls in MEASURED_CLASSES and tissue != UNCLASSIFIED,  # INV-70
    }
    return {
        "trait": trait,
        "unit": unit,
        "basis": basis,
        "tissue": tissue,
        "method_class": cls,
        "primary": group in PRIMARY_GROUPS,
        "tier": _TIER.get(group),  # INV-71
        "cultivars_with_phenotype": len(pubs_by_cultivar),
        "eligible_cultivars": len(eligible),
        "publications": len(pubs),
        "sources": len(sources),
        "folds": folds,
        "cultivars_with_markers": marked,
        "cultivars_with_context": contextual,
        "checks": checks,
        "passes": all(checks.values()),
    }


def _reason(g: Mapping[str, Any]) -> str:
    return (
        f"{_label(g)}: "
        f"{g['eligible_cultivars']}/{MIN_CULTIVARS} cultivares com genótipo e fenótipo; "
        f"{g['sources']}/{MIN_PUBLICATIONS} fontes independentes; "
        f"{g['folds']}/{MIN_FOLDS} dobras; "
        f"{g['cultivars_with_markers']}/{MIN_CULTIVARS} com marcadores; "
        f"{g['cultivars_with_context']}/{MIN_CULTIVARS} com contexto de ensaio"
    )


def _label(g: Mapping[str, Any]) -> str:
    return f"{g['trait']} ({g['unit']}, {g['basis']}, {g['tissue']}, {g['method_class']})"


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
    verified = [o for o in obs if o["verified"]]
    source_of = _sources(verified)
    by_group: dict[Group, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    context: dict[Group, set[str]] = defaultdict(set)
    for o in verified:
        g = _group_of(o)
        by_group[g][o["cultivar_key"]].add(o["publication"])
        if _has_context(o):
            context[g].add(o["cultivar_key"])
    order = list(TARGET_GROUPS) + sorted(set(by_group) - set(TARGET_GROUPS))
    groups = [
        _group_stats(
            g,
            by_group.get(g, {}),
            source_of=source_of,
            genotyped=genotyped,
            markers=marker_set,
            with_context=context.get(g, set()),
        )
        for g in order
    ]
    passed = {g["tier"] for g in groups if g["passes"] and g["tier"]}
    tier = ENERGY if ENERGY in passed else PROXY if PROXY in passed else None
    train = tier is not None
    reasons = [] if train else [_reason(g) for g in groups if g["tier"]]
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
        "decision": {
            "train": train,
            "outcome": {ENERGY: TRAIN, PROXY: TRAIN_PROXY, None: NO_TRAIN}[tier],
            "target_tier": tier,
            "reasons": reasons,
        },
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
        "`docs/specs/baseline-gate.md` (v1 a v3) e `docs/specs/baseline-gate-v4.md`.",
        "",
        "## 1. Decisão",
        f"**{dec['outcome']}** (treinar: {_yes(dec['train'])}).",
        "",
    ]
    if dec["target_tier"]:
        lines += [f"Nível do alvo que passou: {dec['target_tier']}.", ""]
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
        f"- Grupo: {', '.join(p['group'])}; classes que nunca passam: "
        f"{', '.join(p['never_pass'])}.",
        f"- Alvos: {len(p['primary_targets'])} de energia e {len(p['proxy_targets'])} "
        f"substitutos; {p['tier_rule']}.",
        f"- Elegibilidade: {p['eligibility']}.",
        f"- Mínimo de fontes independentes: {p['min_sources']} ({p['source_rule']}).",
        f"- Dobras: fontes com ≥ {p['min_fold_cultivars']} cultivares elegíveis "
        f"exclusivas; mínimo {p['min_folds']}.",
        f"- Validação: {p['validation']}; comparador: {p['comparator']}; métricas: "
        f"{', '.join(p['metrics'])}.",
        f"- Unidade de análise: {p['unit']}.",
        f"- Contexto obrigatório: {', '.join(p['context_fields'])}.",
        f"- Regra de vitória: {p['win_rule']}.",
        "- Limites provisórios (decisão de engenharia, sujeitos à revisão científica).",
        "",
        "## 4. Grupos (característica, unidade, base, tecido, classe de método)",
        "",
        "| Grupo | Nível | Com fenótipo | Elegíveis | Publicações | Fontes | Dobras "
        "| Marcadores | Contexto | Passa |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {_label(g)} | {g['tier'] or '—'} | "
        f"{g['cultivars_with_phenotype']} | {g['eligible_cultivars']} | {g['publications']} | "
        f"{g['sources']} | {g['folds']} | {g['cultivars_with_markers']} | "
        f"{g['cultivars_with_context']} | {_yes(g['passes'])} |"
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
