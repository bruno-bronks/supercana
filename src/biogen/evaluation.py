"""Métricas de recuperação com relevância binária (benchmark da Sprint 3)."""

import math
from collections.abc import Collection, Sequence


def precision_at_k(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    if k < 1:
        raise ValueError("k deve ser >= 1")
    return sum(1 for d in ranked[:k] if d in relevant) / k


def recall_at_k(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    if not relevant:
        raise ValueError("recall indefinido sem documentos relevantes")
    return sum(1 for d in ranked[:k] if d in relevant) / len(relevant)


def ndcg_at_k(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    if not relevant:
        raise ValueError("nDCG indefinido sem documentos relevantes")
    dcg = sum(1 / math.log2(i + 2) for i, d in enumerate(ranked[:k]) if d in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal


def reciprocal_rank(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    for i, d in enumerate(ranked[:k], start=1):
        if d in relevant:
            return 1 / i
    return 0.0


def percentile(values: Sequence[float], p: float) -> float:
    """Percentil por interpolação linear (mesmo método do numpy 'linear')."""
    if not values:
        raise ValueError("lista vazia")
    if not 0 <= p <= 100:
        raise ValueError("p deve estar entre 0 e 100")
    xs = sorted(values)
    pos = (len(xs) - 1) * p / 100
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("lista vazia")
    return sum(values) / len(values)
