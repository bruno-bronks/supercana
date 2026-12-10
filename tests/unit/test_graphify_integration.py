"""ADR-0006 — Graphify somente AST local, sem chaves de LLM, sem sair do repositório."""

from pathlib import Path

import pytest

from biogen.integrations.graphify import (
    PINNED_VERSION,
    GraphifyPolicyError,
    build_command,
    check_version,
    resolve_target,
    sanitized_env,
    summarize_graph,
)


def test_llm_keys_and_tokens_removed() -> None:
    env = {
        "PATH": "p",
        "ANTHROPIC_API_KEY": "x",
        "ANTHROPIC_AUTH_TOKEN": "x",
        "OPENAI_API_KEY": "x",
        "AZURE_OPENAI_API_KEY": "x",
        "MOONSHOT_API_KEY": "x",
        "OLLAMA_API_KEY": "x",
        "GITHUB_TOKEN": "x",
        "OLLAMA_HOST": "http://x",
    }
    out = sanitized_env(env)
    assert out["PATH"] == "p"
    assert out["GRAPHIFY_NO_TIPS"] == "1"
    leaked = {k for k in out if k.endswith(("_KEY", "_TOKEN")) or k.startswith("ANTHROPIC")}
    assert leaked == set()
    assert "OLLAMA_HOST" not in out


def test_target_must_be_inside_repo(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    assert resolve_target(tmp_path, "src") == (tmp_path / "src").resolve()
    with pytest.raises(GraphifyPolicyError, match="fora do repositório"):
        resolve_target(tmp_path, "..")
    with pytest.raises(GraphifyPolicyError, match="não existe"):
        resolve_target(tmp_path, "nada")


def test_only_update_command_is_built(tmp_path: Path) -> None:
    cmd = build_command("graphify.exe", tmp_path)
    assert cmd == ["graphify.exe", "update", str(tmp_path)]


@pytest.mark.parametrize(
    ("output", "ok"),
    [(f"graphify {PINNED_VERSION}", True), ("graphify 9.9.9", False), ("", False)],
)
def test_version_pinned(output: str, ok: bool) -> None:
    if ok:
        check_version(output)
    else:
        with pytest.raises(GraphifyPolicyError, match="versão"):
            check_version(output)


def test_summarize_graph(tmp_path: Path) -> None:
    g = tmp_path / "graph.json"
    g.write_text('{"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a"}]}', "utf-8")
    assert summarize_graph(g) == {"nodes": 2, "edges": 1}
