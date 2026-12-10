# ADR-0002 — Três grafos separados; contrato próprio para o grafo científico
Status: aceito · Data: 2026-12-10
Contexto: o Graphify gera grafo de código; o projeto exige um grafo científico com evidência obrigatória.
Decisão: grafo de código (Graphify, só AST), grafo científico (`biogen.kg`, só biblioteca padrão na Sprint 0; NetworkX na Sprint 2) e grafo de execução (orquestrador), sem compartilhar permissões nem confiança. O GraphRAG do Graphify **não** é usado para ciência, porque suas arestas INFERRED não carregam evidência verificável.
Consequências: INV-01/02/06 são aplicados no código do domínio, não pela ferramenta externa.
