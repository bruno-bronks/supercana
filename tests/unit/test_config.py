"""REQ: RNF01, RF06 — configuração segura por padrão (INV-03, INV-04)."""

import pytest

from biogen.config import ConfigError, Settings


def test_defaults_are_safe() -> None:
    s = Settings.from_env({})
    assert s.external_api_enabled is False
    assert s.external_budget_micro_usd == 0
    assert s.max_agent_steps == 10
    assert s.max_llm_calls == 3
    assert s.max_input_tokens_per_call == 8000
    assert s.max_output_tokens_per_call == 2000
    assert s.max_retries == 2


def test_env_overrides() -> None:
    s = Settings.from_env({"BIOGEN_EXTERNAL_API_ENABLED": "true", "BIOGEN_MAX_LLM_CALLS": "5"})
    assert s.external_api_enabled is True
    assert s.max_llm_calls == 5


@pytest.mark.parametrize("value", ["yes", "1", "TRUEISH", ""])
def test_bool_parsing_is_strict(value: str) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"BIOGEN_EXTERNAL_API_ENABLED": value})


@pytest.mark.parametrize("value", ["-1", "abc", "1.5"])
def test_ints_must_be_non_negative(value: str) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"BIOGEN_MAX_AGENT_STEPS": value})


def test_unknown_biogen_key_rejected() -> None:
    with pytest.raises(ConfigError, match="BIOGEN_TYPO"):
        Settings.from_env({"BIOGEN_TYPO": "1"})


def test_non_biogen_keys_ignored() -> None:
    assert Settings.from_env({"PATH": "x"}).max_agent_steps == 10


def test_max_model_tier_parsed() -> None:
    s = Settings.from_env({"BIOGEN_MODEL_MAX_TIER": "standard"})
    assert s.model_max_tier.name == "STANDARD"
    with pytest.raises(ConfigError):
        Settings.from_env({"BIOGEN_MODEL_MAX_TIER": "ultra"})


def test_limits_scale_with_calls_and_audit_path() -> None:
    s = Settings.from_env({"BIOGEN_MAX_LLM_CALLS": "2", "BIOGEN_AUDIT_PATH": "x/a.jsonl"})
    assert s.audit_path == "x/a.jsonl"
    lim = s.limits()
    assert lim.input_tokens == 16000
    assert lim.output_tokens == 4000
    assert lim.cost_micro_usd == 0


def test_ingest_settings_default_off() -> None:
    s = Settings.from_env({})
    assert s.ingest_network_enabled is False
    assert s.catalog_path == "var/catalog.sqlite"
    assert s.raw_dir == "data/raw"
    s2 = Settings.from_env({"BIOGEN_INGEST_NETWORK_ENABLED": "true", "BIOGEN_RAW_DIR": "r"})
    assert s2.ingest_network_enabled is True
    assert s2.raw_dir == "r"


def test_tls_relaxation_is_off_unless_explicit() -> None:
    """T13: a verificação X.509 estrita só cai com a variável explícita (Sprint 10)."""
    assert Settings.from_env({}).tls_relax_x509_strict is False
    on = Settings.from_env({"BIOGEN_TLS_RELAX_X509_STRICT": "true"})
    assert on.tls_relax_x509_strict is True
    with pytest.raises(ConfigError):
        Settings.from_env({"BIOGEN_TLS_RELAX_X509_STRICT": "yes"})
