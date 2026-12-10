# Arquitetura C4 e decisões
Contexto: pesquisador → BioGen AI → fontes públicas; parceiro científico valida hipóteses. Limite de confiança entre fontes externas e ingestão.
```mermaid
flowchart TD
 U[Pesquisador] --> API[FastAPI ou CLI]
 API --> O[LangGraph]
 O --> R[Router e orçamento]
 R --> T[Ferramentas determinísticas]
 R --> L[LLM local opcional]
 T --> D[(SQLite inicial / PostgreSQL futuro)]
 T --> G[NetworkX / grafo científico]
 T --> S[Adaptadores de fontes]
 S --> X[Fontes externas permitidas]
 O --> A[Auditoria e métricas]
```
Componentes: adaptadores de ingestão, normalização, catálogo, evidências, recuperação, orquestração, orçamento, políticas e exportação. Dependências apontam para interfaces de domínio. Monólito modular inicialmente; microserviços apenas após necessidade medida.
ADR-001: SQLite + arquivos locais na Sprint 0; PostgreSQL/pgvector quando concorrência ou busca justificar. ADR-002: NetworkX para grafo científico; Graphify para navegação de código após validação. ADR-003: execução local e sem API paga por padrão. ADR-004: FastAPI/Pydantic, Python, pytest; React/TypeScript somente após núcleo funcional. ADR-005: Docker Compose antes de Kubernetes; OpenTelemetry incremental.
