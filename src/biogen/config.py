"""Configuração tipada; defaults seguros (docs/context.md, ADR-0003)."""

from collections.abc import Mapping
from dataclasses import dataclass

from biogen.budget import Limits
from biogen.router import Tier


class ConfigError(ValueError):
    pass


_INT_KEYS = {
    "BIOGEN_EXTERNAL_BUDGET_MICRO_USD": "external_budget_micro_usd",
    "BIOGEN_MAX_AGENT_STEPS": "max_agent_steps",
    "BIOGEN_MAX_LLM_CALLS": "max_llm_calls",
    "BIOGEN_MAX_INPUT_TOKENS": "max_input_tokens_per_call",
    "BIOGEN_MAX_OUTPUT_TOKENS": "max_output_tokens_per_call",
    "BIOGEN_MAX_RETRIES": "max_retries",
}
_KNOWN = {*_INT_KEYS, "BIOGEN_EXTERNAL_API_ENABLED", "BIOGEN_MODEL_MAX_TIER", "BIOGEN_AUDIT_PATH"}


@dataclass(frozen=True, slots=True)
class Settings:
    external_api_enabled: bool = False
    external_budget_micro_usd: int = 0
    max_agent_steps: int = 10
    max_llm_calls: int = 3
    max_input_tokens_per_call: int = 8000
    max_output_tokens_per_call: int = 2000
    max_retries: int = 2
    model_max_tier: Tier = Tier.FRONTIER
    audit_path: str = "var/audit.jsonl"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        unknown = sorted(k for k in env if k.startswith("BIOGEN_") and k not in _KNOWN)
        if unknown:
            raise ConfigError(f"variáveis desconhecidas: {', '.join(unknown)}")
        kw: dict[str, object] = {}
        if "BIOGEN_EXTERNAL_API_ENABLED" in env:
            raw = env["BIOGEN_EXTERNAL_API_ENABLED"].strip().lower()
            if raw not in {"true", "false"}:
                raise ConfigError("BIOGEN_EXTERNAL_API_ENABLED deve ser true|false")
            kw["external_api_enabled"] = raw == "true"
        for key, attr in _INT_KEYS.items():
            if key in env:
                raw = env[key].strip()
                if not raw.isdigit():
                    raise ConfigError(f"{key} deve ser inteiro >= 0")
                kw[attr] = int(raw)
        if "BIOGEN_MODEL_MAX_TIER" in env:
            try:
                kw["model_max_tier"] = Tier[env["BIOGEN_MODEL_MAX_TIER"].strip().upper()]
            except KeyError as exc:
                raise ConfigError("BIOGEN_MODEL_MAX_TIER inválido") from exc
        if "BIOGEN_AUDIT_PATH" in env:
            kw["audit_path"] = env["BIOGEN_AUDIT_PATH"]
        return cls(**kw)  # type: ignore[arg-type]

    def limits(self) -> Limits:
        """Limites por execução: tokens por chamada × chamadas permitidas."""
        return Limits(
            steps=self.max_agent_steps,
            llm_calls=self.max_llm_calls,
            input_tokens=self.max_input_tokens_per_call * self.max_llm_calls,
            output_tokens=self.max_output_tokens_per_call * self.max_llm_calls,
            retries=self.max_retries,
            cost_micro_usd=self.external_budget_micro_usd,
        )
