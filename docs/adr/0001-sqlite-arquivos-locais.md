# ADR-0001 — SQLite e arquivos locais na fase inicial
Status: aceito (migrado de architecture.md v0.1) · Data: 2026-12-10
Contexto: não há requisito medido de concorrência nem de busca vetorial; o orçamento é R$ 0.
Decisão: usar SQLite e arquivos locais com manifest SHA-256. PostgreSQL/pgvector entra quando a concorrência ou a busca justificarem, com medição.
Consequências: implantação trivial e reprodutível; a migração futura exige uma camada de repositório desde já.
