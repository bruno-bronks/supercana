# ADR-0008 — Router de modelos determinístico; LangGraph adiado
Status: aceito · Data: 2026-12-10
Contexto: o responsável pediu modelos mais capazes para tarefas difíceis e menos capazes para tarefas simples. A referência oficial (skill claude-api) recomenda medir primeiro "modelo mais capaz com esforço menor" antes de montar cascatas, porque caches são por modelo.
Decisão: `biogen.router` escolhe **modelo e esforço** por regras explícitas (tipo de tarefa, ambiguidade, risco, contexto), com escalonamento limitado e sem rebaixamento silencioso de tarefa crítica. É uma função pura; não há SDK nem chamada de rede. No desenvolvimento com Claude Code, o mesmo mapeamento é aplicado por subagentes em `.claude/agents/` (campo `model`).
Alternativas: classificação por LLM (custo e não determinismo; rejeitada por ora); LangGraph (dependência pesada sem fluxo real ainda; reavaliar na Sprint 3).
Pendências: calibrar a tabela com benchmark (docs/context.md) antes de usar com API real; revalidar preços (tabela de 2026-11-03).
