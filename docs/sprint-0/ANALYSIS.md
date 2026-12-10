# Sprint 0 — Análise documental e plano

Data: 2026-12-10 · Base: commit `abb3564` · Escopo: somente leitura do repositório e inspeção do ambiente local. Nenhuma dependência instalada, nenhuma chamada de rede feita.

## 1. Inventário

| Item | Constatação (verificada) |
|---|---|
| Documentos | 19 arquivos Markdown, ~21 KB (README, START, AGENTS, CLAUDE, SECURITY, CONTRIBUTING, docs/*). |
| Skills | 30 `skills/*/SKILL.md`. **Corpo idêntico em todas** (mesmo hash MD5 a partir da linha 7); só mudam nome, descrição e missão. |
| Git | Já inicializado, branch `main`, 1 commit, **sem remote**. |
| Código / testes / CI | Inexistentes. |
| Ambiente | Windows 11; Python 3.13.13; uv 0.11.7; git 2.53; Docker 29.8.2; Node 24.14; ruff 0.15.13 (global). Ausentes: gh, gitleaks, semgrep, pipx. |
| Chaves de LLM no ambiente | `ANTHROPIC/OPENAI/GEMINI/GOOGLE/DEEPSEEK_API_KEY` ausentes (verificado somente presença, não valor). |

## 2. Graphify — verificação de identidade (pendente de confirmação do responsável)

Encontrado já instalado como ferramenta do uv (não foi instalado nesta sessão):

| Campo | Valor (dos metadados do pacote instalado) |
|---|---|
| Pacote PyPI | `graphifyy` **(dois "y")**, versão 0.9.91, executáveis `graphify` e `graphify-mcp` |
| Repositório declarado | https://github.com/Graphify-Labs/graphify |
| Licença | `License-Expression: Apache-2.0`; arquivos LICENSE, LICENSE-MIT e NOTICE presentes (revisar a relação entre eles) |
| Python | >=3.10; dependências principais: networkx, numpy, rapidfuzz, tree-sitter-* |

Varredura estática (grep, sem execução):
- Rede: imports de rede somente em `llm.py` e `security.py`. `llm.py` usa chaves de provedores (Anthropic, OpenAI, Gemini, Google, DeepSeek) **se presentes no ambiente** → risco de envio de código a serviço pago/externo.
- Telemetria: nenhum SDK de analytics encontrado; `querylog.py` declara postura "no-telemetry", desligado por padrão.
- `subprocess` em 15 módulos (cli, hooks, install, watch, prs, google_workspace…). Comandos `install`, `hook install`, `add <url>`, `clone` e o servidor `graphify-mcp` têm efeitos externos.

Não verificado ainda (exige rede): correspondência PyPI ↔ GitHub, hash do wheel, commit da tag 0.9.91, histórico do mantenedor. O nome com "yy" é comum em typosquatting; por isso a identidade precisa ser confirmada pelo responsável antes do uso.

Política proposta (ADR-006): usar somente extração AST local (`graphify update <path>`, sem LLM), executar com variáveis de chave de LLM removidas do ambiente, saída em `graphify-out/` ignorada pelo Git, proibidos `install`, `hook install`, `add`, `clone`, `--neo4j-push`, `--falkordb-push` e `graphify-mcp` até nova revisão.

## 3. Lacunas e inconsistências

| # | Onde | Problema | Proposta |
|---|---|---|---|
| L1 | docs/STATUS.md, docs/graphify.md | Dizem "Graphify não identificado" e "inicializar Git"; ambos já existem. | Atualizar com a evidência da seção 2. |
| L2 | skills/ | 30 skills com o mesmo procedimento genérico: não orientam nada específico, mas custam tokens se carregadas. Também não ficam em `.claude/skills/`, então nem Claude Code nem Antigravity as carregam automaticamente. | Manter como catálogo; especializar apenas as usadas na Sprint 0 (requirements, software-architect, developer, test-engineering, threat-modeling, supply-chain-security, token-optimization). Criar um registro `skills/INDEX.md` com gatilho, entradas, ferramentas permitidas e critério de aceite. |
| L3 | docs/formal.md | `publishedClaims`, `verifiedClaims` e `executedTools` são usados nos invariantes, mas não aparecem no estado. O orçamento é um único ℕ, enquanto context.md define 6 dimensões. | Reescrever como `docs/specs/` com estado completo, orçamento vetorial, invariantes numerados (INV-xx) e um teste por invariante. |
| L4 | docs/formal.md | Faltam invariantes de imutabilidade (camada raw, hash de evidência), monotonicidade de `spent`, idempotência de runs, escopo da chave de cache e trilha de auditoria somente-anexação. | Incluir como INV-05…INV-10. |
| L5 | .env.example × docs/context.md | O env não tem limites de tokens de entrada/saída nem de retries (8 000 / 2 000 / 2). | Unificar em um config tipado com defaults seguros; o env só sobrescreve. |
| L6 | docs/architecture.md | Há um único diagrama, sem níveis C4 separados. LangGraph aparece no diagrama sem ADR. ADRs estão inline, embora AGENTS.md exija ADRs. | Criar `docs/architecture/c4-*.md` (Contexto, Contêiner, Componente) e `docs/adr/NNNN-*.md`. ADR propondo adiar LangGraph: o orquestrador da Sprint 0 é uma interface + implementação determinística mínima. |
| L7 | docs/requirements.md | Não há requisitos de observabilidade, auditoria e rastreabilidade (pedidos pelo responsável), nem matriz requisito → teste. RNF01 está genérico. | Adicionar RNF05 (Observabilidade), RNF06 (Auditoria), RNF07 (Orçamento de tokens) e a matriz `docs/specs/traceability.md`. |
| L8 | docs/security.md | Ameaças ausentes: repúdio/adulteração de logs, path traversal e zip bomb na ingestão, desserialização insegura (pickle em ML), homóglifos em DOI/IDs, vazamento de `graphify-out/`, servidor MCP do Graphify, typosquatting de dependência. Não há DFD nem fronteiras numeradas. | Criar `docs/threat-model.md` (STRIDE por fronteira + OWASP LLM Top 10 + MITRE ATLAS), com ID de ameaça ligado a controle e teste. |
| L9 | docs/testing.md | As ferramentas citadas não foram validadas no Windows. Hipóteses a confirmar na instalação: o mutmut 3 pode não rodar nativamente no Windows, e o Semgrep CE não tem binário Windows nativo. Gitleaks, Semgrep e Trivy não estão instalados. | Escolher a execução por ferramenta: venv local, contêiner Docker ou só CI. Registrar a decisão em ADR. Não alegar gate atendido sem execução real. |
| L10 | docs/operations.md | O CI está previsto para o GitHub Actions, mas não há remote nem gh. "Ações fixadas por SHA" exige consultar SHAs reais. | Preparar o workflow e marcá-lo como "não executado"; fornecer um runner local equivalente (`scripts/check.py`). Os SHAs só serão preenchidos após consulta autorizada; não inventar. |
| L11 | .gitignore | Faltam `graphify-out/`, `.coverage`, `htmlcov/`, `.mypy_cache/`, `.ruff_cache/`, `.hypothesis/`, `dist/`, `*.log`, artefatos de SBOM e auditoria. | Ampliar. |
| L12 | docs/context.md | A contagem de tokens "8 mil" pressupõe um tokenizer. tiktoken baixa encodings da rede no primeiro uso. | Ledger agnóstico de provedor: usa o uso real informado pelo provedor quando houver; senão uma estimativa conservadora marcada `estimated=true`. |
| L13 | Diretrizes × roadmap | Knowledge Graph/GraphRAG são diretriz, mas o roadmap os coloca nas Sprints 2–3. | A Sprint 0 entrega apenas a ontologia como contrato tipado + invariantes + testes. Implementação segue o roadmap. |
| L14 | docs/data.md | `edge.status` sem enum, vocabulário de unidades indefinido, `run` sem vínculo com as evidências usadas. | Definir enums e unidades (UCUM candidato, a validar) em specs; adicionar a relação `run_evidence`. |
| L15 | .agent/rules/biogen.md | Formato e local das regras do Antigravity não confirmados. | Manter pendente; não é bloqueante. |

## 4. Validação das ferramentas propostas (estado atual)

| Ferramenta | Situação local | Decisão proposta para a Sprint 0 |
|---|---|---|
| uv, Python 3.13 | instalados | Gerenciador do projeto + `uv.lock` |
| ruff | global 0.15.13 | Fixar no lock do projeto |
| pytest, pytest-cov, hypothesis, mypy | ausentes no projeto | Instalar no `.venv` (requer autorização: download PyPI) |
| bandit, pip-audit | ausentes | `.venv` (requer autorização) |
| gitleaks, semgrep, trivy | ausentes | Imagem Docker fixada por digest ou somente CI (requer autorização para pull) |
| Mutação (mutmut/cosmic-ray) | ausente | Validar a compatibilidade com Windows antes de escolher; gate de mutação passa a valer na Sprint 1 |
| Schemathesis, Testcontainers, Playwright, k6, ZAP, Promptfoo/Garak/RAGAS | n/a | Fora da Sprint 0 (ainda não há API, UI nem LLM) |
| LangGraph, FastAPI, Pydantic | ausentes | Adiar; a Sprint 0 usa só a biblioteca padrão em runtime (superfície de supply chain mínima) |
| Graphify | instalado (seção 2) | Somente AST local, após confirmação |

## 5. Plano da Sprint 0

Cada pacote segue requisito → teste que falha → implementação mínima → revisão → commit.

| WP | Entrega | Critério de aceite (verificável) | Depende de |
|---|---|---|---|
| WP1 | Correções documentais L1, L5, L7, L11, L14; ADRs 0001–0007 em `docs/adr/` | Links do INDEX válidos (teste automático); cada ADR com status/contexto/decisão/consequências | — |
| WP2 | C4 Contexto/Contêiner/Componente (Mermaid) | Diagramas citam só componentes existentes ou marcados "planejado" | WP1 |
| WP3 | `docs/specs/`: estado formal revisado, INV-01…INV-10, matriz de rastreabilidade | Todo INV tem ≥1 teste mapeado; a matriz é verificada por teste | WP1 |
| WP4 | `docs/threat-model.md` | Toda ameaça tem controle e teste (ou "aceito/pendente" justificado) | WP2 |
| WP5 | Fundação Python: `pyproject.toml`, `uv.lock`, `src/biogen/` (config, cli `biogen --version/check`), `tests/` | `uv sync --locked` reproduzível; `uv run pytest` passa localmente | **Autorização A** |
| WP6 | Núcleo de controle: `budget` (ledger vetorial, cobrança atômica, nega sem mutar estado), `policy` (allowlist de ferramentas, validação de URL anti-SSRF), `audit` (log JSON estruturado com redaction e cadeia de hash somente-anexação) | Testes unitários + propriedades Hypothesis para INV de orçamento + adversariais (SSRF, segredo em log, ferramenta não permitida, adulteração de log) | WP5 |
| WP7 | Qualidade e segurança local: `scripts/check.py` (ruff, mypy --strict, pytest+cov, bandit, pip-audit, SBOM CycloneDX) | Relatório real salvo em `reports/` (ignorado pelo Git) + resumo no STATUS | WP5, Autorização A/B |
| WP8 | CI `.github/workflows/ci.yml` (permissões mínimas, ações por SHA, sem segredos) | YAML válido; marcado "não executado" até existir remote | Autorização C para buscar SHAs |
| WP9 | Integração Graphify: `scripts/graphify_code.py` (ambiente sem chaves de LLM, só AST, saída ignorada) + doc | Grafo gerado de `src/` com contagem real de nós/arestas registrada | **Confirmação G** |
| WP10 | `docs/STATUS.md` + relatório final da sprint | Comandos, resultados reais, riscos, pendências, próximo passo | todos |

Fora da Sprint 0: ingestão de fontes reais, LLM, API HTTP, Docker de aplicação, remote/publicação, cloud.

Critério de saída da Sprint 0: WP1–WP7 e WP10 concluídos com evidência real. WP8 e WP9 concluídos ou explicitamente bloqueados por autorização, com o bloqueio registrado.

## 6. Autorizações necessárias

- **G** — Confirmar que o Graphify pretendido é `graphifyy` 0.9.91 / github.com/Graphify-Labs/graphify, e autorizar seu uso restrito a AST local.
- **A** — Baixar do PyPI para o `.venv` do projeto (gratuito, open source): pytest, pytest-cov, hypothesis, mypy, ruff, bandit, pip-audit, cyclonedx-bom.
- **B** — (opcional) Baixar imagens Docker oficiais de gitleaks, semgrep e trivy para scans locais.
- **C** — (opcional) Consultar o GitHub (somente leitura) para obter os SHAs das actions. Criar remote/publicar continua fora de escopo.

## 7. Consumo de contexto

Corpus lido: ~21 KB de documentação, mais 2 skills completas e metadados do Graphify. Estimativa grosseira (≈4 caracteres/token, **não medida**): ~6–8 mil tokens de documentação. O consumo real da sessão não é exposto às ferramentas do agente e, portanto, não é reportado.
