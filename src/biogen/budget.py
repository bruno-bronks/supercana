"""Orçamento multidimensional com cobrança atômica (INV-03, INV-04)."""

from dataclasses import astuple, dataclass, fields

DIMENSIONS = ("steps", "llm_calls", "input_tokens", "output_tokens", "retries", "cost_micro_usd")


@dataclass(frozen=True, slots=True)
class Usage:
    steps: int = 0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    retries: int = 0
    cost_micro_usd: int = 0

    def __post_init__(self) -> None:
        for f in fields(self):
            if getattr(self, f.name) < 0:
                raise ValueError(f"{f.name} negativo")

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(*(a + b for a, b in zip(astuple(self), astuple(other), strict=True)))


@dataclass(frozen=True, slots=True)
class Limits(Usage):
    """Limites máximos por execução; mesmas dimensões de Usage."""


class BudgetExceeded(Exception):
    def __init__(self, dimension: str, requested: int, limit: int) -> None:
        super().__init__(f"orçamento excedido em {dimension}: {requested} > {limit}")
        self.dimension = dimension
        self.requested = requested
        self.limit = limit


class Ledger:
    """Registro de gasto. Invariante: spent ≤ limits em toda dimensão."""

    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self.spent = Usage()
        self.estimated_charges = 0
        self.measured_charges = 0

    def _first_violation(self, usage: Usage) -> tuple[str, int, int] | None:
        total = self.spent + usage
        for d in DIMENSIONS:
            if getattr(total, d) > getattr(self.limits, d):
                return d, getattr(total, d), getattr(self.limits, d)
        return None

    def can_afford(self, usage: Usage) -> bool:
        return self._first_violation(usage) is None

    def charge(self, usage: Usage, *, estimated: bool = False) -> None:
        violation = self._first_violation(usage)
        if violation is not None:
            raise BudgetExceeded(*violation)  # estado inalterado (INV-04)
        self.spent = self.spent + usage
        if estimated:
            self.estimated_charges += 1
        else:
            self.measured_charges += 1

    def remaining(self) -> Usage:
        return Usage(*(lim - s for lim, s in zip(astuple(self.limits), astuple(self.spent),
                                                 strict=True)))
