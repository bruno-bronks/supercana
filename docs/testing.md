# Estratégia de testes e gates
TDD: red → green → refactor. Execução: `uv run python scripts/check.py [--offline] [--system-certs]`; relatório em `reports/check-<UTC>.json`.

## Camadas (situação em 2026-12-10, após a Sprint 1)
| Camada | Ferramenta | Local | Situação |
|---|---|---|---|
| Unitário | pytest | `tests/unit` | ativo |
| Propriedades | Hypothesis | `tests/property` | ativo (orçamento, router, grafo) |
| Contrato | pytest (JSON da CLI) | `tests/contract` | ativo; Schemathesis quando houver OpenAPI (S7) |
| Adversarial | pytest | `tests/adversarial` | ativo (SSRF, injeção, adulteração, segredos) |
| Performance | pytest + tempo | `tests/performance` | ativo, limites generosos; k6/Locust quando houver API |
| Cobertura | pytest-cov (linha + branch) | — | gate 90% geral |
| Estático/segurança | ruff, mypy --strict, bandit, pip-audit, CycloneDX | — | ativo |
| Mutação | mutmut 3.10.0 (`--max-children 2`) | `[tool.mutmut]` | críticos (2026-12-10, `--max-children 1`): router 99,4%, audit 98,4%, policy 98,1%, kg 95,3%, budget 91,5%. Ingestão/catálogo (linha de base, `--max-children 2`): identifiers 93,2%, raw_store 78,8%, openalex 75,6%, catalog 57,3%, http 50,0%, service 39,3% |
| Segredos | teste de padrões; gitleaks | — | provisório; gitleaks pendente (imagem Docker por digest) |
| SAST extra | Semgrep CE | — | pendente: sem binário Windows nativo confirmado; usar no CI Linux |
| Integração | Testcontainers | — | quando houver banco/serviço (S1+) |
| E2E / DAST / LLM eval | Playwright, ZAP, Promptfoo/Garak/RAGAS | — | após UI/API/LLM |

## Casos mínimos do projeto
Deduplicação; DOI inválido; licença desconhecida; unidade incompatível; massa seca correta; evidência ausente; grafo cíclico; timeout/429; retry idempotente; orçamento excedido ✅; prompt injection ✅ (núcleo); SSRF ✅; acesso negado ✅; segredo em logs ✅; cache invalidado; backup restaurado; vazamento treino/teste. ✅ = coberto na Sprint 0.

## Gates
Mutação no Windows: com processos paralelos surgem timeouts falsos. Mutantes com timeout devem ser rodados de novo com `--max-children 1` antes de entrar no score.

100% dos testes obrigatórios aprovados; cobertura 90% geral e 95% nos módulos críticos (budget, router, policy, audit, kg); mutation score 80% nos críticos (quando houver ferramenta); zero vulnerabilidades altas/críticas não tratadas; zero citações inventadas. Fixtures sintéticas marcadas e nunca usadas como evidência.

## Avaliação científica
Split por família genética, ambiente e tempo; baseline média/regressão; MAE/RMSE com intervalos; evitar leakage; registrar versões e seeds.
