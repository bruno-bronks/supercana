"""Router de modelos Claude por complexidade da tarefa (docs/specs/model-routing.md).

Função pura e determinística: decide modelo + esforço, nunca chama a API. A chamada só é
permitida por `authorize_call`, que exige API externa habilitada e reserva o orçamento
(INV-R5). Preços: tabela cacheada em 2026-11-03 (skill claude-api) — revalidar antes de uso.
"""

import math
from dataclasses import dataclass, field, replace
from enum import IntEnum, StrEnum
from typing import Literal

from biogen.budget import BudgetExceeded, Ledger, Usage

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Tier(IntEnum):
    LIGHT = 1
    STANDARD = 2
    ADVANCED = 3
    FRONTIER = 4


class Ambiguity(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3


class Risk(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


class TaskKind(StrEnum):
    CLASSIFY = "classify"
    EXTRACT = "extract"
    SUMMARIZE = "summarize"
    FORMAT_DOC = "format_doc"
    CODE_CHANGE = "code_change"
    CODE_REVIEW = "code_review"
    TEST_DESIGN = "test_design"
    DATA_HARMONIZATION = "data_harmonization"
    ARCHITECTURE = "architecture"
    THREAT_MODEL = "threat_model"
    SCIENTIFIC_SYNTHESIS = "scientific_synthesis"
    HYPOTHESIS_REVIEW = "hypothesis_review"


@dataclass(frozen=True, slots=True)
class ModelSpec:
    model_id: str
    input_usd_per_mtok: float
    output_usd_per_mtok: float
    long_input_threshold: int | None = None
    long_input_usd_per_mtok: float | None = None
    long_output_usd_per_mtok: float | None = None

    def cost_micro_usd(self, input_tokens: int, output_tokens: int) -> int:
        """tokens × US$/MTok = µUSD; arredonda para cima."""
        pin, pout = self.input_usd_per_mtok, self.output_usd_per_mtok
        if self.long_input_threshold is not None and input_tokens > self.long_input_threshold:
            pin = self.long_input_usd_per_mtok or pin
            pout = self.long_output_usd_per_mtok or pout
        return math.ceil(input_tokens * pin + output_tokens * pout)


MODELS: dict[Tier, ModelSpec] = {
    Tier.LIGHT: ModelSpec("claude-haiku-5-5", 0.10, 0.50, 100_000, 0.50, 2.50),
    Tier.STANDARD: ModelSpec("claude-sonnet-5-5", 2.00, 10.00),
    Tier.ADVANCED: ModelSpec("claude-opus-5-5", 4.00, 20.00),
    Tier.FRONTIER: ModelSpec("claude-fable-5-2", 8.00, 40.00),
}

BASE_TIER: dict[TaskKind, Tier] = {
    TaskKind.CLASSIFY: Tier.LIGHT,
    TaskKind.EXTRACT: Tier.LIGHT,
    TaskKind.SUMMARIZE: Tier.LIGHT,
    TaskKind.FORMAT_DOC: Tier.LIGHT,
    TaskKind.CODE_CHANGE: Tier.STANDARD,
    TaskKind.CODE_REVIEW: Tier.STANDARD,
    TaskKind.TEST_DESIGN: Tier.STANDARD,
    TaskKind.DATA_HARMONIZATION: Tier.STANDARD,
    TaskKind.ARCHITECTURE: Tier.ADVANCED,
    TaskKind.THREAT_MODEL: Tier.ADVANCED,
    TaskKind.SCIENTIFIC_SYNTHESIS: Tier.ADVANCED,
    TaskKind.HYPOTHESIS_REVIEW: Tier.FRONTIER,
}

LARGE_CONTEXT_TOKENS = 100_000


@dataclass(frozen=True, slots=True)
class TaskProfile:
    kind: TaskKind
    ambiguity: Ambiguity = Ambiguity.LOW
    risk: Risk = Risk.LOW
    input_tokens: int = 0
    max_output_tokens: int = 2000

    def with_(self, **changes: object) -> "TaskProfile":
        return replace(self, **changes)  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    tier: Tier
    model_id: str
    effort: Effort
    estimated_cost_micro_usd: int
    profile: TaskProfile
    reasons: tuple[str, ...] = field(default_factory=tuple)
    escalations: int = 0

    def as_dict(self) -> dict[str, object]:
        return {
            "tier": self.tier.name.lower(),
            "model_id": self.model_id,
            "effort": self.effort,
            "reasons": list(self.reasons),
            "estimated_cost_micro_usd": self.estimated_cost_micro_usd,
            "escalations": self.escalations,
        }


class RoutingDenied(Exception):
    pass


class ModelRouter:
    def __init__(self, max_tier: Tier = Tier.FRONTIER, max_escalations: int = 2) -> None:
        self.max_tier = max_tier
        self.max_escalations = max_escalations

    def _required_tier(self, p: TaskProfile) -> tuple[Tier, list[str]]:
        tier = BASE_TIER[p.kind]
        reasons = [f"tipo {p.kind.value} → {tier.name.lower()}"]
        bump = 0
        if p.ambiguity is Ambiguity.HIGH:
            bump += 1
            reasons.append("ambiguidade alta (+1)")
        if p.risk >= Risk.HIGH:
            bump += 1
            reasons.append(f"risco {p.risk.name.lower()} (+1)")
        tier = Tier(min(tier + bump, Tier.FRONTIER))
        if p.risk is Risk.CRITICAL and tier < Tier.ADVANCED:
            tier = Tier.ADVANCED
            reasons.append("risco crítico exige ≥ advanced")
        if p.input_tokens > LARGE_CONTEXT_TOKENS and tier < Tier.STANDARD:
            tier = Tier.STANDARD
            reasons.append(f"contexto > {LARGE_CONTEXT_TOKENS} tokens exige ≥ standard")
        return tier, reasons

    @staticmethod
    def _effort(tier: Tier, p: TaskProfile) -> Effort:
        if tier is Tier.FRONTIER:
            return "high"  # recomendação para Fable 5.2: começar em high
        if p.ambiguity is Ambiguity.HIGH or p.risk >= Risk.HIGH or tier is Tier.ADVANCED:
            return "high"
        if tier is Tier.LIGHT and p.ambiguity is Ambiguity.LOW:
            return "low"
        return "medium"

    def _decide(self, tier: Tier, p: TaskProfile, reasons: list[str], esc: int) -> RoutingDecision:
        spec = MODELS[tier]
        return RoutingDecision(
            tier=tier,
            model_id=spec.model_id,
            effort=self._effort(tier, p),
            estimated_cost_micro_usd=spec.cost_micro_usd(p.input_tokens, p.max_output_tokens),
            profile=p,
            reasons=tuple(reasons),
            escalations=esc,
        )

    def route(self, p: TaskProfile) -> RoutingDecision:
        tier, reasons = self._required_tier(p)
        if tier > self.max_tier:
            if p.risk is Risk.CRITICAL:
                raise RoutingDenied(
                    f"tarefa crítica exige {tier.name.lower()}, acima do teto "
                    f"{self.max_tier.name.lower()}; sem rebaixamento silencioso"
                )
            reasons.append(f"limitado ao teto {self.max_tier.name.lower()}")
            tier = self.max_tier
        return self._decide(tier, p, reasons, 0)

    def escalate(self, d: RoutingDecision, why: str) -> RoutingDecision:
        if d.escalations >= self.max_escalations:
            raise RoutingDenied(f"limite de escalonamento ({self.max_escalations}) atingido")
        if d.tier >= self.max_tier:
            raise RoutingDenied(f"já no teto {self.max_tier.name.lower()}")
        nxt = Tier(d.tier + 1)
        reasons = [*d.reasons, f"escalonado para {nxt.name.lower()}: {why}"]
        return self._decide(nxt, d.profile, reasons, d.escalations + 1)

    @staticmethod
    def authorize_call(d: RoutingDecision, ledger: Ledger, *, external_enabled: bool) -> bool:
        """Reserva o orçamento estimado antes da chamada. Falso = não chamar."""
        if not external_enabled:
            return False
        usage = Usage(
            llm_calls=1,
            input_tokens=d.profile.input_tokens,
            output_tokens=d.profile.max_output_tokens,
            cost_micro_usd=d.estimated_cost_micro_usd,
        )
        try:
            ledger.charge(usage, estimated=True)
        except BudgetExceeded:
            return False
        return True
