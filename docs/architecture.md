# Arquitetura C4 e decisões
Legenda: **[implementado]** existe em `src/` com testes; **[planejado]** ainda não existe. Decisões em [adr/](adr/).

## Nível 1 — Contexto
```mermaid
flowchart LR
  P[Pesquisador] -->|CLI, API local e dashboard| B[BioGen AI]
  C[Parceiro científico] -->|revisa hipóteses| B
  B -->|HTTPS allowlist| F[(Fontes públicas: PubMed, OpenAlex, GenBank…)]
  B -.->|opcional, orçamento > 0, autorizado| A[Claude API]
  D[Desenvolvedor + Claude Code] -->|subagentes por modelo| R[(Repositório Git)]
  D -->|AST local| G[Graphify]
```
Fronteiras de confiança: TB1 Internet → ingestão; TB2 conteúdo externo → agentes/LLM; TB3 processo → disco (audit/dados); TB4 ferramenta de terceiros (Graphify) → repositório.

## Nível 2 — Contêineres
```mermaid
flowchart TD
  CLI["CLI biogen [implementado]"] --> CORE
  API["API /v1 somente leitura, stdlib, loopback [implementado S7]"] --> CORE
  DASH["Dashboard estático [implementado S7]"] --> CORE
  subgraph CORE["Núcleo Python (monólito modular)"]
    CFG[config] --> RT[router de modelos]
    RT --> BUD[budget/ledger]
    POL[policy: ferramentas + URL] 
    KG[kg: grafo científico]
    AUD[audit + observability]
  end
  CORE --> DB[("SQLite/arquivos [planejado S1]")]
  CORE --> LOG[("var/audit.jsonl [implementado]")]
  CORE -.-> ING["Adaptadores de ingestão [planejado S1]"]
  ING --> F[(Fontes externas)]
```

## Nível 3 — Componentes do núcleo (Sprint 0)
| Componente | Módulo | Responsabilidade | Invariantes |
|---|---|---|---|
| Configuração | `biogen.config` | env → Settings tipado, defaults seguros, rejeita chaves desconhecidas | INV-11 |
| Orçamento | `biogen.budget`, `biogen.tokens` | Ledger de 6 dimensões; cobrança atômica; estimativa marcada | INV-03, INV-04 |
| Router | `biogen.router` | Tipo/ambiguidade/risco/contexto → modelo + esforço; escalonamento; reserva de custo | INV-R1…R5 |
| Política | `biogen.policy` | Allowlist por papel; conteúdo externo não aciona ferramenta; URL anti-SSRF | INV-05, INV-07, INV-09 |
| Grafo científico | `biogen.kg` | Ontologia, evidência com hash, arestas com suporte, publicação só aprovada | INV-01, INV-02, INV-06 |
| Auditoria | `biogen.audit` | JSONL somente-anexação com cadeia SHA-256 e redaction | INV-08, INV-10 |
| Observabilidade | `biogen.observability` | Logs JSON com run_id/agent_id/policy_version; contadores | INV-10 |

Regras: dependências apontam para o domínio; nenhum módulo do núcleo faz I/O de rede na Sprint 0 (o resolver DNS da política é injetável). Microserviços só após necessidade medida.

## Preparação para cloud (sem provisionar)
Configuração 100% por ambiente; estado em caminhos configuráveis (`BIOGEN_AUDIT_PATH`); processo sem estado além do ledger por execução; CI produz SBOM. Provedor, região e free tier dependem de autorização (docs/operations.md).
