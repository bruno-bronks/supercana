"""T03 — nenhum segredo versionado (controle provisório até gitleaks; ver threat-model)."""

import re
import subprocess  # nosec B404
import tomllib
from pathlib import Path

import pytest

from biogen.audit import _SECRET_PATTERNS

pytestmark = pytest.mark.adversarial
ROOT = Path(__file__).resolve().parents[2]
# Arquivos que contêm segredos SINTÉTICOS de propósito (testes de redaction).
SYNTHETIC_FIXTURES = {"tests/unit/test_audit.py", "tests/unit/test_observability.py"}


def _tracked_files() -> list[str]:
    out = subprocess.run(  # nosec B603 - comando fixo
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [f for f in out.splitlines() if f not in SYNTHETIC_FIXTURES]


def test_no_secret_patterns_in_repository() -> None:
    hits = []
    for rel in _tracked_files():
        path = ROOT / rel
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        hits += [f"{rel}: {p.pattern[:20]}" for p in _SECRET_PATTERNS if p.search(text)]
    assert hits == []


def test_env_file_not_tracked() -> None:
    assert ".env" not in _tracked_files()


def test_gitleaks_allowlist_matches_synthetic_fixtures() -> None:
    """A isenção do gitleaks no CI não pode crescer sem passar por este teste."""
    doc = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    assert doc["extend"] == {"useDefault": True}
    (allow,) = doc["allowlists"]
    assert set(allow) == {"description", "paths"}
    exempt = {p.removeprefix("^").removesuffix("$").replace("\\.", ".") for p in allow["paths"]}
    assert exempt == SYNTHETIC_FIXTURES
    for pattern in allow["paths"]:
        assert re.fullmatch(r"\^[\w/\\.]+\$", pattern), pattern


def test_partner_folders_are_ignored_and_untracked() -> None:
    """T37: proposta e dados de parceiro nunca entram no repositório público."""
    rules = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {"propostas/", "dados-parceiros/"} <= set(rules)
    assert not [f for f in _tracked_files() if f.startswith(("propostas/", "dados-parceiros/"))]
