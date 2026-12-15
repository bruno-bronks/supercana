# Estratégia de testes e gates
TDD: red → green → refactor. Execução: `uv run python scripts/check.py [--offline] [--system-certs]`; relatório em `reports/check-<UTC>.json`.

## Camadas (situação em 2026-12-14, Sprint 3)
| Camada | Ferramenta | Local | Situação |
|---|---|---|---|
| Unitário | pytest | `tests/unit` | ativo |
| Propriedades | Hypothesis | `tests/property` | ativo (orçamento, router, grafo, busca, GraphRAG, cache, cultivar, registros ENA, gate de baseline, priorização) |
| Contrato | pytest (JSON da CLI) | `tests/contract` | ativo; Schemathesis quando houver OpenAPI (S7) |
| Adversarial | pytest | `tests/adversarial` | ativo (SSRF, injeção SQL/FTS/prompt, adulteração, segredos, limites de consulta, metadados ENA hostis, ligação falsa por nome, curadoria sem fonte, independência falsa no gate de baseline, hipóteses forjadas/autoaceite) |
| Benchmark de recuperação | `scripts/benchmark_search.py` | `benchmarks/sprint3` | ativo: P@5, R@10, nDCG@10, MRR, abstenção e latência por modo; julgamentos provisórios (sem revisão humana) |
| Performance | pytest + tempo | `tests/performance` | ativo, limites generosos; k6/Locust quando houver API |
| Cobertura | pytest-cov (linha + branch) | — | gate 90% geral |
| Estático/segurança | ruff, mypy --strict, bandit, pip-audit, CycloneDX | — | ativo |
| Mutação | mutmut 3.10.0 (`--max-children 2`) | `[tool.mutmut]` | críticos (2026-12-10, `--max-children 1`): router 99,4%, audit 98,4%, policy 98,1%, kg 95,3%, budget 91,5%. Sprints 1–2 (2026-12-13): kg 99,8%, kg_build 99,1%, kg_query 100%, kg_store 100%, service 99,5%, identifiers 98,3%, openalex 97,8%, http 97,4%, raw_store 93,9%, catalog 78,1% (todos os 66 sobreviventes são equivalentes, 62 deles de caixa SQL). Sprint 3 (2026-12-14): search 99,5%, graphrag 98,6%, cache 98,0%, evaluation 100%, kg_build 99,1% (866/875; os 9 sobreviventes são equivalentes). Sprint 4 (2026-12-15): cultivar 97,8%, ingest.ena 96,7%, ena_service 100%, inventory 84,9%, inventory_report 99,8% (1412/1468; os 56 sobreviventes são equivalentes, 31 de caixa SQL). Sprint 5 (2026-12-15): baseline_gate 99,5% (406/408; 2 equivalentes). Sprint 6 (2026-12-15): hypotheses 100%, inventory_report 99,9%, baseline_gate v2 99,6%, cultivar 97,9%, prioritize 96,6% (2058/2080; 20 equivalentes e 2 laços infinitos detectados por timeout) |
| Segredos | teste de padrões; gitleaks | — | provisório; gitleaks pendente (imagem Docker por digest) |
| SAST extra | Semgrep CE | — | pendente: sem binário Windows nativo confirmado; usar no CI Linux |
| Integração | Testcontainers | — | quando houver banco/serviço (S1+) |
| E2E / DAST / LLM eval | Playwright, ZAP, Promptfoo/Garak/RAGAS | — | após UI/API/LLM |

## Casos mínimos do projeto
Deduplicação; DOI inválido; licença desconhecida; unidade incompatível; massa seca correta; evidência ausente; grafo cíclico; timeout/429; retry idempotente; orçamento excedido ✅; prompt injection ✅ (núcleo); SSRF ✅; acesso negado ✅; segredo em logs ✅; cache invalidado; backup restaurado; vazamento treino/teste. ✅ = coberto na Sprint 0.

## Gates
Mutação no Windows: com processos paralelos surgem timeouts falsos. Mutantes com timeout devem ser rodados de novo com `--max-children 1` antes de entrar no score. Nas rodadas de mutação use `HYPOTHESIS_PROFILE=fast` (10 exemplos, `tests/conftest.py`); o CI usa o perfil padrão. Mutantes marcados como "suspicious" (o pytest termina com erro de coleta ou de finalização) devem ser conferidos à mão: `cd mutants`, `PYTHONPATH=src`, `MUTANT_UNDER_TEST=<nome>` e `../.venv/Scripts/python.exe -m pytest <teste>`. Se um módulo aparecer com muitos mutantes "sem teste", apague o cache `mutants/mutmut-stats.json` (mapa teste→função) e rode de novo.

100% dos testes obrigatórios aprovados; cobertura 90% geral e 95% nos módulos críticos (budget, router, policy, audit, kg); mutation score 80% nos críticos (quando houver ferramenta); zero vulnerabilidades altas/críticas não tratadas; zero citações inventadas. Fixtures sintéticas marcadas e nunca usadas como evidência.

## Avaliação científica
Split por família genética, ambiente e tempo; baseline média/regressão; MAE/RMSE com intervalos; evitar leakage; registrar versões e seeds.
