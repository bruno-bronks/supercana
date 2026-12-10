# Especificação — router de modelos e orçamento de tokens (RF09, RNF07)
Implementação: `src/biogen/router.py`, `src/biogen/budget.py`, `src/biogen/tokens.py`. Decisão: [ADR-0008](../adr/0008-orquestrador-e-router.md).

## Níveis
| Tier | Modelo | US$/MTok entrada / saída | Usar para |
|---|---|---|---|
| light | `claude-haiku-5-5` | 0,10 / 0,50 (>100K entrada: 0,50 / 2,50) | classificar, extrair, resumir, formatar docs |
| standard | `claude-sonnet-5-5` | 2 / 10 | mudança de código, revisão, desenho de testes, harmonização de dados |
| advanced | `claude-opus-5-5` | 4 / 20 | arquitetura, threat model, síntese científica |
| frontier | `claude-fable-5-2` | 8 / 40 | revisão de hipóteses científicas; tarefas advanced com ambiguidade ou risco alto |

Preços: tabela da referência oficial cacheada em 2026-11-03. **Revalidar antes de habilitar a API.**

## Regras (ordem de aplicação)
1. Tier base pelo `TaskKind`.
2. +1 se ambiguidade alta; +1 se risco ≥ alto (máximo frontier).
3. Risco crítico ⇒ mínimo advanced. Contexto > 100K tokens ⇒ mínimo standard.
4. Teto `BIOGEN_MODEL_MAX_TIER` (padrão frontier). Tarefa não crítica acima do teto é limitada ao teto, com o motivo registrado. Tarefa crítica acima do teto é **negada** (exit 3).
5. Esforço: frontier → high; advanced, ambiguidade alta ou risco alto → high; light com ambiguidade baixa → low; demais → medium.
6. Escalonamento após falha de validação: +1 tier, no máximo `max_escalations` (padrão 2), nunca acima do teto.
7. Chamada externa: `authorize_call` exige `BIOGEN_EXTERNAL_API_ENABLED=true` e reserva atomicamente 1 chamada + tokens + custo estimado no ledger. Com orçamento em zero, nada é chamado.

## Orçamento por execução
Limites: passos 10; chamadas 3; tokens de entrada 8 000 × chamadas; saída 2 000 × chamadas; retries 2; custo `BIOGEN_EXTERNAL_BUDGET_MICRO_USD` (padrão 0). A estimativa offline (bytes ÷ 3, superestimada de propósito) é registrada como `estimated`. Quando houver `response.usage` real, ele substitui a estimativa como cobrança `measured`.

## Desenvolvimento com Claude Code
Subagentes em `.claude/agents/` seguem a mesma tabela: `doc-scribe` (haiku), `implementer` e `test-engineer` (sonnet), `architect-security` (opus), `scientific-validator` (fable). A sessão principal usa o modelo escolhido pelo usuário (`/model`); o roteamento acontece ao delegar.

## Uso
`uv run biogen route --kind code_review --risk high --input-tokens 12000` → JSON com tier, modelo, esforço, motivos, custo estimado e `call_permitted`.

## Limitações
- As regras são heurísticas, não medidas. O benchmark de qualidade por tier (docs/context.md) é pré-requisito para habilitar a API.
- A classificação da tarefa (`TaskKind`, ambiguidade, risco) é informada por quem chama; não há classificador automático.
