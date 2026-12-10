"""Estimativa de tokens offline e conservadora (docs/specs/token-budget.md).

Não substitui a contagem do provedor: quando houver `usage` real, ela prevalece e a
cobrança é marcada como medida. Esta estimativa é marcada como `estimated=True`.
"""

import math

BYTES_PER_TOKEN = 3.0  # abaixo da média (~4) => superestima de propósito


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text.encode("utf-8")) / BYTES_PER_TOKEN)
