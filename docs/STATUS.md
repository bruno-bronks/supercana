# Estado e handoff
Sprint atual: **0 (fundação)**. Os critérios obrigatórios do roadmap foram atendidos (execução local reproduzível, testes reais, relatório de riscos). Pendências abertas estão na seção final. Registrar a cada sessão: data, commit, objetivo, arquivos, comandos, resultados, custos, riscos e próximo passo.

## Como reproduzir
```
uv sync --locked
uv run python scripts/check.py            # todos os gates (pip-audit precisa de rede)
uv run python scripts/check.py --offline  # sem rede
```
Nota TLS (máquina atual): a variável de usuário `SSL_CERT_FILE` aponta para uma única CA corporativa e faz o uv rejeitar o certificado do PyPI. Nesta máquina use `--system-certs` (remove a variável só nos processos filhos). A mudança no sistema fica a cargo do responsável (threat model T13).

## Sessões
### 2026-12-10 — Sprint 0, etapa 1: análise documental e planejamento
Commit 85189f1. Análise em [sprint-0/ANALYSIS.md](sprint-0/ANALYSIS.md): 15 lacunas, ferramentas validadas, plano WP1–WP10. Somente leitura; sem instalação nem rede.

### 2026-12-10 — Sprint 0, etapa 2: fundação, núcleo, segurança, router e Graphify
Autorizações: o responsável delegou a decisão ("o que achar melhor"). Executado: G (Graphify), A (PyPI dev), C (GitHub somente leitura). **B (imagens Docker) não executado.**

Entregas:
- Fundação: `pyproject.toml`, `uv.lock`, Python 3.13, runtime sem dependências (ADR-0007), CLI `biogen version|check|route`.
- Núcleo: `budget`/`tokens` (ledger de 6 dimensões), `router` (modelo Claude + esforço por complexidade, RF09), `policy` (allowlist + anti-SSRF), `audit` (cadeia SHA-256 + redaction), `observability` (logs JSON, métricas), `kg` (contrato do grafo científico), `integrations/graphify`.
- Documentos: ADR 0001–0008, C4 em 3 níveis, `formal.md` revisado (INV-01…11, INV-R1…R5), `specs/traceability.md` (verificada por teste), `specs/model-routing.md`, `threat-model.md` (T01–T17), `testing.md`, `graphify.md`, `skills/INDEX.md`, `.claude/agents/` (5 subagentes por tier).
- CI: `scripts/check.py` (local) e `.github/workflows/ci.yml` com actions fixadas por SHA de commit (checkout v7.0.1 `3d3c42e5`, setup-uv v10.4.2 `36300bab`, upload-artifact v7.0.2 `cf430e03`). **O workflow não foi executado** porque não há remote.

Resultados reais (última execução de `scripts/check.py`, 2026-12-10T14:59Z, ~43 s):
| Gate | Resultado |
|---|---|
| ruff lint / format | aprovado |
| mypy --strict (34 arquivos) | 0 erros |
| pytest | 109 aprovados, 0 falhas (6 de propriedade, 28 adversariais, 2 de performance, 6 de contrato) |
| Cobertura linha + branch | 99,57% (gate 90%) |
| bandit (src) | 0 achados |
| pip-audit (66 pacotes travados) | 0 vulnerabilidades conhecidas |
| SBOM CycloneDX 1.6 | 67 componentes |
| Graphify (AST, raiz) | 460 nós, 977 arestas, 69 comunidades; custo de tokens 0 |

Defeitos encontrados e corrigidos nesta sessão (todos com teste):
1. A redação tratava `input_tokens` (contagem) como segredo → regra de chave ajustada.
2. A auditoria abria e fechava o arquivo por evento: 1.000 anexos em 13,66 s → handle mantido aberto: 0,07 s.
3. A CLI quebrava no Windows com stdout em pipe (cp1252) → JSON em ASCII + teste de regressão com subprocesso.
4. Testes de propriedade sem marcador `property`.
5. O runner usava caminho parcial do `uv` (S607) → caminho absoluto.

Vulnerabilidades e limitações conhecidas (abertas):
- T09b: o log de auditoria não detecta truncamento do final nem reescrita completa da cadeia (há teste documentando a lacuna). Mitigação: âncora externa/HMAC (Sprint 8).
- T02: validação de DNS sujeita a TOCTOU até existir um cliente HTTP que fixe o IP resolvido (Sprint 1).
- T13: configuração TLS da máquina (`SSL_CERT_FILE`) — decisão do responsável.
- Preços dos modelos vêm de tabela cacheada em 2026-11-03: revalidar antes de habilitar a API.

Custos: R$ 0. Nenhuma API paga chamada; `call_permitted=false` em todas as decisões do router (API externa desligada, orçamento 0).
Tokens: o consumo desta sessão não é exposto às ferramentas do agente e, por isso, não foi medido. O Graphify reportou 0 tokens.

## Pendências antes de iniciar a Sprint 1
1. Teste de mutação: escolher a ferramenta compatível com Windows (mutmut × cosmic-ray × WSL) e medir o score nos módulos críticos. O gate de 80% ainda não foi medido.
2. gitleaks e Semgrep: imagem Docker fixada por digest (autorização B) ou só no CI Linux.
3. Criar remote privado para executar o CI (requer autorização; nada foi publicado).
4. Especializar as skills na sprint de uso (skills/INDEX.md).

Próxima tarefa: fechar a pendência 1 e iniciar a Sprint 1 (adaptador de uma fonte pública + catálogo + proveniência), após aprovação.
