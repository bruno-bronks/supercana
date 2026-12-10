"""Wrapper restrito do Graphify (ADR-0006): só `graphify update <path>`, AST local.

Garantias: versão fixada; ambiente filho sem chaves/tokens nem endpoints de LLM;
alvo dentro do repositório; nenhum outro subcomando é construído.
"""

import json
import re
from collections.abc import Mapping
from pathlib import Path

PINNED_VERSION = "0.9.91"
_SECRETISH = re.compile(r"(_API_KEY|_KEY|_TOKEN|_SECRET|_PASSWORD)$", re.I)
_LLM_PREFIXES = (
    "ANTHROPIC",
    "OPENAI",
    "AZURE_OPENAI",
    "GEMINI",
    "GOOGLE",
    "DEEPSEEK",
    "MOONSHOT",
    "OLLAMA",
    "GROQ",
    "MISTRAL",
)


class GraphifyPolicyError(Exception):
    pass


def sanitized_env(env: Mapping[str, str]) -> dict[str, str]:
    out = {
        k: v
        for k, v in env.items()
        if not _SECRETISH.search(k) and not k.upper().startswith(_LLM_PREFIXES)
    }
    out["GRAPHIFY_NO_TIPS"] = "1"
    return out


def resolve_target(repo_root: Path, target: str) -> Path:
    root = repo_root.resolve()
    path = (root / target).resolve()
    if path != root and root not in path.parents:
        raise GraphifyPolicyError(f"alvo fora do repositório: {target}")
    if not path.exists():
        raise GraphifyPolicyError(f"alvo não existe: {target}")
    return path


def check_version(version_output: str) -> None:
    found = version_output.strip().split()[-1] if version_output.strip() else ""
    if found != PINNED_VERSION:
        raise GraphifyPolicyError(
            f"versão {found or '?'} difere da fixada {PINNED_VERSION}; revisar ADR-0006"
        )


def build_command(executable: str, target: Path) -> list[str]:
    return [executable, "update", str(target)]


def summarize_graph(graph_json: Path) -> dict[str, int]:
    data = json.loads(graph_json.read_text(encoding="utf-8"))
    edges = data.get("links", data.get("edges", []))
    return {"nodes": len(data.get("nodes", [])), "edges": len(edges)}
