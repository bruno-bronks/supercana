"""Relatório de compatibilidade e lacunas (aceite da Sprint 4; INV-32).

Derivado só do inventário gravado e do catálogo, sem rede. Determinístico: tudo ordenado,
sem relógio. Par comparável = genótipo + observação curada verificada da mesma
característica, unidade e base; massa seca e fresca nunca se misturam.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from biogen.cultivar import CultivarClass, find_codes
from biogen.inventory import UNITS, Inventory
from biogen.kg import EntityType
from biogen.kg_build import match_terms, publication_ref

# Genótipo do próprio material: estratégia de genoma amplo E origem GENOMIC. AMPLICON fica
# de fora: é dirigido a poucos genes e, nos dados reais, 120 das corridas AMPLICON da
# SP80-3280 eram METAGENOMIC (microbioma associado à planta), não genótipo da cana.
GENOTYPING = frozenset({"WGS", "WXS", "GBS", "RAD-Seq"})
EXPRESSION = frozenset({"RNA-Seq", "miRNA-Seq"})
GENOMIC, TRANSCRIPTOMIC = "GENOMIC", "TRANSCRIPTOMIC"
LINKED_KINDS = ("sample", "read_run", "assembly")
BRAZIL_PREFIXES = ("RB", "SP", "IAC", "CTC")
# Prefixo seguido de dígito; IAC inclui a série IACSP (revisão científica R-27).
_BRAZIL = {p: re.compile(rf"{p}(SP)?\d" if p == "IAC" else rf"{p}\d") for p in BRAZIL_PREFIXES}


def brazil_program(key: str) -> str | None:
    """Programa brasileiro da chave (RB, SP, IAC, CTC) ou None; um só critério no projeto."""
    return next((p for p, rx in _BRAZIL.items() if rx.match(key)), None)


MATRIX_ROWS = 40
NO_TRAIN = (
    "nenhum par genótipo × fenótipo comparável: não treinar modelo preditivo "
    "(docs/science.md, critério de parada); entregar catálogo e lacunas"
)
CAN_TRAIN = (
    "há pares comparáveis, mas isso não autoriza treino: o critério de ≥ 1 par é da "
    "Sprint 6 e foi substituído pelo gate v2 (hoje v4)"
)
GATE_V2_NOTE = (
    "Decisão vinculante de treino: gate v4 (`biogen baseline assess`, "
    "docs/reports/baseline-decision-v4.md, docs/specs/baseline-gate-v4.md). "
    "Este inventário não autoriza treino."
)
CAVEATS = (
    "Cana comercial é híbrida e poliploide/aneuploide: genótipo diploide não pode ser inferido.",
    "Mesmo nome de cultivar não garante o mesmo material genético (acessos, clones, "
    "erros de submissão).",
    "Menção em título não é medição; só observações curadas com trecho verificado contam.",
    "Fonte genômica: ENA/EMBL-EBI (metadados INSDC); cobertura não auditada contra o NCBI.",
)


def _cultivar_entry() -> dict[str, Any]:
    return {
        "variants": set(),
        "species": set(),
        "studies": set(),
        "assemblies": set(),
        "runs": Counter(),
        "genotype_runs": 0,
        "expression_runs": 0,
        "samples": 0,
    }


def _literature(keys: set[str], catalog: Iterable[Mapping[str, object]]) -> dict[str, list[Any]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in catalog:
        title = str(row.get("title") or "")
        found = find_codes(title, keys)
        if not found:
            continue
        pub, _ = publication_ref(row)
        traits = sorted(t.entity_id for t in match_terms(title) if t.type is EntityType.TRAIT)
        for key in found:
            out[key].append({"publication": pub, "title": title, "traits": traits})
    return {k: sorted(v, key=lambda x: x["publication"]) for k, v in out.items()}


def _snapshot(inv: Inventory, unverified: int) -> dict[str, Any]:
    latest: dict[str, dict[str, Any]] = {}
    for h in inv.harvests():
        if h["status"] == "completed":
            latest[h["kind"]] = {
                k: h[k] for k in ("kind", "url", "raw_sha256", "started_at", "status", "counts")
            }
    stats = inv.stats()
    return {
        "source": "ENA Portal API (EMBL-EBI), tax_tree(4546)",
        "records": dict(sorted(stats["records"].items())),
        "quarantined": stats["quarantined"],
        "harvests": [latest[k] for k in sorted(latest)],
        "observations": stats["observations"],
        "observations_unverified": unverified,
    }


def build_report(inv: Inventory, catalog: Iterable[Mapping[str, object]]) -> dict[str, Any]:
    quality: dict[str, Counter[str]] = defaultdict(Counter)
    without: Counter[str] = Counter()
    entries: dict[str, dict[str, Any]] = defaultdict(_cultivar_entry)
    for kind in LINKED_KINDS:
        for r in inv.records(kind):
            quality[kind][r["cultivar_class"]] += 1
            if r["cultivar_class"] != CultivarClass.NAMED.value:
                without[kind] += 1
                continue
            e = entries[r["cultivar_key"]]
            e["variants"].add(r["cultivar_raw"])
            if r["scientific_name"]:
                e["species"].add(r["scientific_name"])
            if r["study"]:
                e["studies"].add(r["study"])
            if kind == "sample":
                e["samples"] += 1
            elif kind == "assembly":
                e["assemblies"].add(r["accession"])
            else:
                strategy = r["strategy"] or "unknown"
                source = r["fields"].get("library_source", "unknown")
                e["runs"][f"{strategy} ({source})"] += 1
                e["genotype_runs"] += strategy in GENOTYPING and source == GENOMIC
                e["expression_runs"] += strategy in EXPRESSION and source == TRANSCRIPTOMIC

    obs = inv.observations()
    verified: dict[str, Counter[tuple[str, str, str]]] = defaultdict(Counter)
    for o in obs:
        if o["verified"]:
            verified[o["cultivar_key"]][(o["trait"], o["unit"], o["basis"])] += 1

    literature = _literature(set(entries), catalog)
    cultivars: dict[str, dict[str, Any]] = {}
    for key in sorted(entries):
        e = entries[key]
        genotype = bool(e["assemblies"]) or e["genotype_runs"] > 0
        groups = sorted(verified.get(key, Counter()).items())
        cultivars[key] = {
            "variants": sorted(e["variants"]),
            "species": sorted(e["species"]),
            "samples": e["samples"],
            "studies": sorted(e["studies"]),
            "assemblies": sorted(e["assemblies"]),
            "runs": dict(sorted(e["runs"].items())),
            "genotype": genotype,
            "expression": e["expression_runs"] > 0,
            "literature": literature.get(key, []),
            "observations": [
                {"trait": t, "unit": u, "basis": b, "n": n} for (t, u, b), n in groups
            ],
            "comparable": [
                {"trait": t, "unit": u, "basis": b} for (t, u, b), _ in groups if genotype
            ],
        }

    pairs = sum(len(c["comparable"]) for c in cultivars.values())
    observed_traits = {t for c in verified.values() for t, _, _ in c}
    return {
        "snapshot": _snapshot(inv, sum(not o["verified"] for o in obs)),
        "cultivar_quality": {k: dict(sorted(quality[k].items())) for k in sorted(quality)},
        "summary": {
            "named_cultivars": len(cultivars),
            "with_genotype": sum(c["genotype"] for c in cultivars.values()),
            "with_expression": sum(c["expression"] for c in cultivars.values()),
            "with_literature": sum(bool(c["literature"]) for c in cultivars.values()),
            "with_observations": sum(bool(c["observations"]) for c in cultivars.values()),
            "with_comparable_pairs": sum(bool(c["comparable"]) for c in cultivars.values()),
        },
        "cultivars": cultivars,
        "gaps": {
            "genotype_without_phenotype": [
                k for k, c in cultivars.items() if c["genotype"] and not c["observations"]
            ],
            "traits_without_observations": sorted(set(UNITS) - observed_traits),
            "records_without_cultivar": dict(sorted(without.items())),
        },
        "brazil": {p: [k for k in cultivars if brazil_program(k) == p] for p in BRAZIL_PREFIXES},
        "decision": {
            "comparable_pairs": pairs,
            "baseline_eligible": pairs > 0,
            "reason": CAN_TRAIN if pairs else NO_TRAIN,
        },
        "caveats": list(CAVEATS),
    }


def _volume(c: Mapping[str, Any]) -> int:
    runs: dict[str, int] = c["runs"]
    return int(c["samples"]) + sum(runs.values()) + len(c["assemblies"])


def _cell(items: Iterable[str]) -> str:
    text = ", ".join(items)
    return text.replace("|", "/") if text else "—"


def render_markdown(rep: Mapping[str, Any]) -> str:
    snap, summ, gaps = rep["snapshot"], rep["summary"], rep["gaps"]
    lines = [
        "# Inventário genômico e fenotípico — compatibilidade e lacunas",
        "",
        "Gerado por `biogen inventory report` a partir do inventário local e do catálogo, "
        "sem rede. Fonte genômica: ENA/EMBL-EBI (metadados INSDC); cada linha é "
        "rastreável às accessions no JSON do relatório.",
        "",
        "## 1. Instantâneo",
        f"Fonte: {snap['source']}. Quarentena: {snap['quarantined']}. Observações curadas: "
        f"{snap['observations']} (não verificadas: {snap['observations_unverified']}).",
        "",
        "| Tipo | Registros | Coleta | SHA-256 do bruto |",
        "|---|---|---|---|",
    ]
    by_kind = {h["kind"]: h for h in snap["harvests"]}
    for kind, n in snap["records"].items():
        h = by_kind.get(kind, {})
        lines.append(
            f"| {kind} | {n} | {h.get('started_at', '—')} | `{h.get('raw_sha256', '—')}` |"
        )
    lines += ["", "## 2. Qualidade do campo cultivar", "", "| Tipo | Classe | Registros |"]
    lines.append("|---|---|---|")
    for kind, classes in rep["cultivar_quality"].items():
        lines += [f"| {kind} | {cls} | {n} |" for cls, n in classes.items()]
    merged = {k: c["variants"] for k, c in rep["cultivars"].items() if len(c["variants"]) > 1}
    lines += [
        "",
        f"Chaves com mais de uma grafia de origem (fundidas só por caixa, acento e pontuação): "
        f"{len(merged)}. Lista completa no JSON.",
        "",
        "## 3. Matriz por cultivar",
        f"Cultivares nomeadas: {summ['named_cultivars']}. Tabela com as {MATRIX_ROWS} de maior "
        "volume de dados; a matriz completa está no JSON.",
        "",
        "| Cultivar | Grafias | Amostras | Corridas | Montagens | Genótipo | Expressão "
        "| Títulos | Observações |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    ranked = sorted(rep["cultivars"].items(), key=lambda kv: (-_volume(kv[1]), kv[0]))
    for key, c in ranked[:MATRIX_ROWS]:
        runs = _cell(f"{s} {n}" for s, n in c["runs"].items())
        lines.append(
            f"| {key} | {_cell(c['variants'])} | {c['samples']} | {runs} | "
            f"{len(c['assemblies'])} | {'sim' if c['genotype'] else 'não'} | "
            f"{'sim' if c['expression'] else 'não'} | {len(c['literature'])} | "
            f"{sum(o['n'] for o in c['observations'])} |"
        )
    lines += [
        "",
        "## 4. Compatibilidade",
        "Genótipo = montagem ou corrida de genoma amplo (WGS, WXS, GBS, RAD-Seq) com origem "
        "GENOMIC; AMPLICON (sequenciamento dirigido, não genoma amplo) não conta. "
        "Expressão = RNA-Seq "
        "ou miRNA-Seq com origem TRANSCRIPTOMIC. Par comparável = genótipo e observação curada "
        "verificada da mesma característica, unidade e base (seca e fresca separadas).",
        "",
        "| Indicador | Cultivares |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in summ.items()]
    lit = [(k, x) for k, c in rep["cultivars"].items() for x in c["literature"]]
    lines += ["", f"Títulos do catálogo que citam um código de cultivar: {len(lit)}."]
    lines += [f"- {k}: {x['title']} ({x['publication']}; {_cell(x['traits'])})" for k, x in lit]
    lines += [
        "",
        "## 5. Lacunas",
        f"- Cultivares com genótipo e sem nenhuma observação fenotípica: "
        f"{len(gaps['genotype_without_phenotype'])}.",
        "- Características do léxico sem observação: "
        f"{_cell(gaps['traits_without_observations'])}.",
        "- Registros sem cultivar identificada: "
        + _cell(f"{k} {n}" for k, n in gaps["records_without_cultivar"].items())
        + ".",
    ]
    for p, keys in rep["brazil"].items():
        listed = ", ".join(keys) if keys else "nenhuma"
        lines.append(f"- Prefixo {p} (Brasil): {len(keys)} — {listed}.")
    dec = rep["decision"]
    lines += [
        "",
        "## 6. Decisão para o baseline",
        f"Pares comparáveis: **{dec['comparable_pairs']}**. Critério da Sprint 6 (≥ 1 par): "
        f"**{'atendido' if dec['baseline_eligible'] else 'não atendido'}** — {dec['reason']}.",
        "",
        GATE_V2_NOTE,
        "",
        "## Ressalvas",
    ]
    lines += [f"- {c}" for c in rep["caveats"]]
    return "\n".join(lines) + "\n"
