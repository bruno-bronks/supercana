"""Métricas do benchmark com valores calculados à mão."""

import math
import re

import pytest

from biogen.evaluation import (
    mean,
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)

RANKED = ["a", "x", "b", "y", "c"]
REL = {"a", "b", "z"}


def test_precision_recall() -> None:
    assert precision_at_k(RANKED, REL, 5) == pytest.approx(2 / 5)
    assert precision_at_k(RANKED, REL, 1) == 1.0
    assert precision_at_k([], REL, 5) == 0.0
    assert recall_at_k(RANKED, REL, 5) == pytest.approx(2 / 3)
    assert recall_at_k(RANKED, REL, 2) == pytest.approx(1 / 3)


def test_ndcg_by_hand() -> None:
    dcg = 1 / math.log2(2) + 1 / math.log2(4)
    ideal = 1 / math.log2(2) + 1 / math.log2(3) + 1 / math.log2(4)
    assert ndcg_at_k(RANKED, REL, 5) == pytest.approx(dcg / ideal)
    assert ndcg_at_k(["a", "b", "z"], REL, 3) == pytest.approx(1.0)
    assert ndcg_at_k(["q"], REL, 3) == 0.0
    assert ndcg_at_k(["b"], {"b"}, 10) == pytest.approx(1.0)


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(RANKED, REL, 10) == 1.0
    assert reciprocal_rank(["x", "y", "b"], REL, 10) == pytest.approx(1 / 3)
    assert reciprocal_rank(["x", "y", "b"], REL, 2) == 0.0


def test_percentile_and_mean() -> None:
    assert percentile([3.0, 1.0, 2.0, 4.0], 50) == pytest.approx(2.5)
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 95) == pytest.approx(4.8)
    assert percentile([7.0], 95) == 7.0
    assert percentile([1.0, 2.0], 0) == 1.0
    assert percentile([1.0, 2.0], 100) == 2.0
    assert mean([1.0, 2.0, 6.0]) == 3.0


@pytest.mark.parametrize(
    ("fn", "args", "msg"),
    [
        (precision_at_k, (RANKED, REL, 0), "k deve ser >= 1"),
        (recall_at_k, (RANKED, set(), 5), "recall indefinido sem documentos relevantes"),
        (ndcg_at_k, (RANKED, set(), 5), "nDCG indefinido sem documentos relevantes"),
        (percentile, ([], 50), "lista vazia"),
        (percentile, ([1.0], 101), "p deve estar entre 0 e 100"),
        (percentile, ([1.0], -1), "p deve estar entre 0 e 100"),
        (mean, ([],), "lista vazia"),
    ],
)
def test_invalid_inputs(fn: object, args: tuple[object, ...], msg: str) -> None:
    assert callable(fn)
    with pytest.raises(ValueError, match=f"^{re.escape(msg)}$"):
        fn(*args)
