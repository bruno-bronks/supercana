"""Priorização de alvos de curadoria sob incerteza dos pesos (Sprint 6; INV-40, INV-41).

Ordena cultivares com genótipo (metadado) por critérios observáveis no inventário e mede a
sensibilidade aos pesos com amostras Dirichlet de semente fixa. Não prevê fenótipo: indica
onde informação nova tem mais chance de gerar pares genótipo × fenótipo.
"""

import hashlib
import json
import math
import operator
import random
from collections.abc import Mapping, Sequence
from typing import Any

from biogen.inventory_report import (
    EXPRESSION,
    GENOMIC,
    GENOTYPING,
    TRANSCRIPTOMIC,
    brazil_program,
)

CRITERIA = ("genomic", "expression", "brazil", "literature")
SEED = 20261215
SAMPLES = 2000
TOP_K = 10
MAX_ROWS = 25
STABLE = 0.9
_GENOTYPE_LABELS = frozenset(f"{s} ({GENOMIC})" for s in GENOTYPING)
_EXPRESSION_LABELS = frozenset(f"{s} ({TRANSCRIPTOMIC})" for s in EXPRESSION)


def raw_criteria(c: Mapping[str, Any], key: str) -> dict[str, float]:
    runs: Mapping[str, int] = c["runs"]
    genomic = len(c["assemblies"]) + sum(int(n) for r, n in runs.items() if r in _GENOTYPE_LABELS)
    expression = sum(int(n) for r, n in runs.items() if r in _EXPRESSION_LABELS)
    return {
        "genomic": math.log1p(genomic),
        "expression": math.log1p(expression),
        "brazil": 1.0 if brazil_program(key) else 0.0,
        "literature": 1.0 if c["literature"] else 0.0,
    }


def normalize(raw: Mapping[str, Mapping[str, float]]) -> dict[str, dict[str, float]]:
    top = {k: max((r[k] for r in raw.values()), default=0.0) for k in CRITERIA}
    return {
        key: {k: (r[k] / top[k] if top[k] > 0 else 0.0) for k in CRITERIA} for key, r in raw.items()
    }


class Ranker:
    """Postos para muitos vetores de peso sobre a mesma matriz (Sprint 8, INV-52).

    Os vetores de critério são lidos uma vez; a soma segue a mesma ordem de `CRITERIA`
    a partir de 0, então os escores em ponto flutuante são os mesmos da Sprint 6.
    """

    def __init__(self, x: Mapping[str, Mapping[str, float]]) -> None:
        self._rows = [(k, tuple(x[k][c] for c in CRITERIA)) for k in x]

    def __call__(self, weights: Sequence[float]) -> dict[str, int]:
        if len(weights) != len(CRITERIA):
            raise ValueError(f"pesos: esperados {len(CRITERIA)}, recebidos {len(weights)}")
        w = tuple(weights)
        scored = sorted((-sum(map(operator.mul, w, v)), k) for k, v in self._rows)
        return {k: i for i, (_, k) in enumerate(scored, start=1)}


def ranks(x: Mapping[str, Mapping[str, float]], weights: Sequence[float]) -> dict[str, int]:
    """Posto 1 = melhor; empate desfeito pela chave (independe da ordem de entrada)."""
    return Ranker(x)(weights)


def dirichlet(rng: random.Random, n: int) -> list[float]:
    draws = [rng.expovariate(1.0) for _ in range(n)]
    total = sum(draws)
    return [d / total for d in draws]


def _avg_ranks(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for t in range(i, j + 1):
            out[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Correlação de postos (empates com posto médio); None se n < 2 ou variância nula."""
    if len(xs) != len(ys):
        raise ValueError("séries de tamanhos diferentes")
    if len(xs) < 2:
        return None
    rx, ry = _avg_ranks(xs), _avg_ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx == 0 or vy == 0:
        return None
    return cov / math.sqrt(vx * vy)


def active_criteria(x: Mapping[str, Mapping[str, float]]) -> list[str]:
    """Critérios que variam entre as candidatas; constantes só diluiriam os pesos (R-28)."""
    return [c for c in CRITERIA if len({v[c] for v in x.values()}) > 1]


def _canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def prioritize(
    report: Mapping[str, Any], *, seed: int = SEED, samples: int = SAMPLES
) -> dict[str, Any]:
    if samples < 1:
        raise ValueError("samples deve ser ≥ 1")
    cultivars = report["cultivars"]
    raw = {k: raw_criteria(cultivars[k], k) for k in sorted(cultivars) if cultivars[k]["genotype"]}
    x = normalize(raw)
    active = active_criteria(x) or list(CRITERIA)

    def full(ws: Sequence[float]) -> list[float]:
        it = iter(ws)
        return [next(it) if c in active else 0.0 for c in CRITERIA]

    ranker = Ranker(x)
    base = ranker(full([1.0 / len(active)] * len(active)))
    # Amostragem reprodutível com semente fixa; nenhum uso criptográfico (B311 justificado).
    rng = random.Random(seed)  # noqa: S311  # nosec B311
    seen: dict[str, list[int]] = {k: [] for k in x}
    for _ in range(samples):
        for k, r in ranker(full(dirichlet(rng, len(active)))).items():
            seen[k].append(r)
    rows: list[dict[str, Any]] = []
    for k, rs in seen.items():
        rs.sort()
        rows.append(
            {
                "cultivar": k,
                "criteria": {c: round(x[k][c], 4) for c in CRITERIA},
                "base_rank": base[k],
                "mean_rank": round(sum(rs) / samples, 2),
                "rank_p5": rs[int(0.05 * (samples - 1))],
                "rank_p95": rs[int(0.95 * (samples - 1))],
                "p_top10": round(sum(r <= TOP_K for r in rs) / samples, 3),
            }
        )
    rows.sort(key=lambda r: (-r["p_top10"], r["mean_rank"], r["cultivar"]))
    return {
        "method": {
            "criteria": list(CRITERIA),
            "active_criteria": active,
            "inactive_criteria": [c for c in CRITERIA if c not in active],
            "weights": f"Dirichlet({', '.join(['1'] * len(active))}) sobre os critérios ativos",
            "seed": seed,
            "samples": samples,
            "top_k": TOP_K,
        },
        "input_sha256": hashlib.sha256(_canonical(report["cultivars"]).encode("utf-8")).hexdigest(),
        "candidates": len(x),
        "genomic_expression_spearman": (
            None
            if (
                rho := spearman(
                    [raw[k]["genomic"] for k in raw], [raw[k]["expression"] for k in raw]
                )
            )
            is None
            else round(rho, 3)
        ),
        "stable_top": [r["cultivar"] for r in rows if r["p_top10"] >= STABLE],
        "top": rows[:MAX_ROWS],
    }


def _fmt(value: float | None) -> str:
    return "indefinida" if value is None else f"{value:.3f}"


def render_markdown(rec: Mapping[str, Any]) -> str:
    m = rec["method"]
    lines = [
        "# Priorização de alvos de curadoria sob incerteza (Sprint 6)",
        "",
        "Gerado por `biogen prioritize` a partir do relatório de inventário, sem rede. **Não é "
        "previsão de biomassa**: ordena as cultivares com genótipo (metadado ENA) pela chance "
        "de uma curadoria fenotípica gerar pares genótipo × fenótipo. Especificação: "
        "`docs/specs/hypotheses-uncertainty-review.md`.",
        "",
        "## Método",
        f"Critérios normalizados em [0, 1]: {', '.join(m['criteria'])}. Ativos (variam entre "
        f"as candidatas): {', '.join(m['active_criteria'])}; inativos (constantes, fora da "
        f"amostragem): {', '.join(m['inactive_criteria']) or 'nenhum'}. Pesos incertos: "
        f"{m['samples']} amostras {m['weights']}, semente {m['seed']}. Para cada cultivar: "
        f"posto com pesos iguais, posto médio, intervalo 5–95% e P(top {m['top_k']}).",
        "",
        "Correlação de Spearman entre os critérios genômico e de expressão: "
        f"{_fmt(rec['genomic_expression_spearman'])}. Os dois medem esforço de sequenciamento; "
        "correlação alta significa que contam quase a mesma coisa duas vezes.",
        "",
        f"Candidatas: {rec['candidates']}. Impressão digital das entradas (SHA-256): "
        f"`{rec['input_sha256']}`.",
        "",
        f"Top {m['top_k']} estável (P ≥ {STABLE}): "
        f"{', '.join(rec['stable_top']) if rec['stable_top'] else 'nenhuma'}.",
        "",
        "| Cultivar | Genômica | Expressão | Brasil | Literatura | Posto (pesos iguais) "
        f"| Posto médio | Intervalo 5–95% | P(top {m['top_k']}) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rec["top"]:
        c = r["criteria"]
        lines.append(
            f"| {r['cultivar']} | {c['genomic']:.2f} | {c['expression']:.2f} | "
            f"{c['brazil']:.0f} | {c['literature']:.0f} | {r['base_rank']} | "
            f"{r['mean_rank']:.2f} | {r['rank_p5']}–{r['rank_p95']} | {r['p_top10']:.3f} |"
        )
    lines += [
        "",
        "## Ressalvas",
        "- Pesos e critérios são escolhas de engenharia sem calibração empírica; o intervalo "
        "mostra a sensibilidade a elas, não a correção delas.",
        "- Volume depositado reflete esforço de sequenciamento e interesse de grupos de "
        "pesquisa (viés de seleção), não mérito agronômico.",
        "- Mesmo nome de cultivar não garante o mesmo material genético.",
    ]
    return "\n".join(lines) + "\n"
