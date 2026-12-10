# ADR-0006 — Graphify restrito a extração AST local
Status: aceito · Data: 2026-12-10
Evidência: PyPI `graphifyy` 0.9.91 → Repository https://github.com/Graphify-Labs/graphify (Apache-2.0, tag v0.9.91 = 10130e79). Wheel sha256 47a7ce09…2484118 (PyPI). Não existe pacote PyPI `graphify` homônimo. Instalado via `uv tool`.
Riscos: `llm.py` envia conteúdo a provedores (Anthropic/OpenAI/Gemini/DeepSeek) se houver chave no ambiente; comandos com efeito externo: `install`, `hook install`, `add`, `clone`, `*-push`, `graphify-mcp`.
Decisão: usar apenas `graphify update <path>` através de `scripts/graphify_code.py`, que remove as chaves de LLM do ambiente filho, recusa caminhos fora do repositório e grava em `graphify-out/` (ignorado pelo Git). Demais comandos proibidos até nova revisão.
Revisão: a cada upgrade de versão, repetir a verificação de identidade e a varredura estática.
