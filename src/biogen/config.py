"""Configuração tipada; defaults seguros (docs/context.md, ADR-0003)."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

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
_BOOL_KEYS = {
    "BIOGEN_EXTERNAL_API_ENABLED": "external_api_enabled",
    "BIOGEN_INGEST_NETWORK_ENABLED": "ingest_network_enabled",
    "BIOGEN_TLS_RELAX_X509_STRICT": "tls_relax_x509_strict",
}
_PATH_KEYS = {
    "BIOGEN_AUDIT_PATH": "audit_path",
    "BIOGEN_AUDIT_KEY_PATH": "audit_key_path",
    "BIOGEN_CATALOG_PATH": "catalog_path",
    "BIOGEN_RAW_DIR": "raw_dir",
    "BIOGEN_KG_PATH": "kg_path",
    "BIOGEN_CACHE_PATH": "cache_path",
    "BIOGEN_INVENTORY_PATH": "inventory_path",
    "BIOGEN_DATASETS_DIR": "datasets_dir",
    "BIOGEN_MARKERS_DIR": "markers_dir",
}
# Segredos lidos direto do ambiente por quem os usa; nunca entram em Settings (repr, logs).
_SECRET_KEYS = {"BIOGEN_API_TOKEN"}
# login web (Sprint 11; lidas por biogen.oidc.Provider.from_env): cliente público, sem segredo
OIDC_KEYS = frozenset(
    {
        "BIOGEN_OIDC_ISSUER",
        "BIOGEN_OIDC_CLIENT_ID",
        "BIOGEN_OIDC_AUTHORIZE_URL",
        "BIOGEN_OIDC_TOKEN_URL",
        "BIOGEN_OIDC_JWKS_URL",
        "BIOGEN_OIDC_REDIRECT_URI",
        "BIOGEN_OIDC_WEBAUTHN_ACR",
    }
)
_KNOWN = {
    *_INT_KEYS,
    *_BOOL_KEYS,
    *_PATH_KEYS,
    *_SECRET_KEYS,
    *OIDC_KEYS,
    "BIOGEN_MODEL_MAX_TIER",
}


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
    audit_key_path: str = ""  # vazio: ao lado da trilha (audit.jsonl → audit.key)
    ingest_network_enabled: bool = False
    tls_relax_x509_strict: bool = False  # só `biogen curation`; ver http.tls_context (T13)
    catalog_path: str = "var/catalog.sqlite"
    raw_dir: str = "data/raw"
    kg_path: str = "var/kg.sqlite"
    cache_path: str = "var/cache.sqlite"
    inventory_path: str = "var/inventory.sqlite"
    datasets_dir: str = "var/datasets"  # Sprint 14: arquivos de conjuntos abertos
    markers_dir: str = "var/markers"  # Sprint 15: matrizes canônicas de marcadores

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        unknown = sorted(k for k in env if k.startswith("BIOGEN_") and k not in _KNOWN)
        if unknown:
            raise ConfigError(f"variáveis desconhecidas: {', '.join(unknown)}")
        kw: dict[str, object] = {}
        for key, attr in _BOOL_KEYS.items():
            if key in env:
                raw = env[key].strip().lower()
                if raw not in {"true", "false"}:
                    raise ConfigError(f"{key} deve ser true|false")
                kw[attr] = raw == "true"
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
        for key, attr in _PATH_KEYS.items():
            if key in env:
                kw[attr] = env[key]
        return cls(**kw)  # type: ignore[arg-type]

    def audit_key(self) -> Path:
        """Chave HMAC da trilha (ADR-0017); padrão ao lado da trilha, nunca versionada."""
        if self.audit_key_path:
            return Path(self.audit_key_path)
        return Path(self.audit_path).with_suffix(".key")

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
