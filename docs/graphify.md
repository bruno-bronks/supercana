# Graphify, grafos e GraphRAG

## Graphify (grafo de código) — identificado e restrito (ADR-0006)
- Pacote: PyPI `graphifyy` 0.9.91 (dois "y") → https://github.com/Graphify-Labs/graphify, Apache-2.0, tag v0.9.91 = `10130e79`. Verificado em 2026-12-10.
- Uso permitido: `uv run python scripts/graphify_code.py [alvo=.]`. Executa só `graphify update` (AST local, sem LLM) com ambiente sem chaves e alvo dentro do repositório. Saída em `graphify-out/` (ignorado pelo Git).
- Proibido até nova revisão: `install`, `hook install`, `add`, `clone`, `--neo4j-push`/`--falkordb-push`, `graphify-mcp`, modo semântico com LLM.
- Primeira execução (2026-12-10, commit af33bd21): 460 nós, 977 arestas, 69 comunidades; custo de tokens 0. Use `graphify query "<pergunta>" --budget 1500` sobre `graphify-out/graph.json` para navegar sem ler arquivos inteiros (Context Engineering).
- Limitação: 25% das arestas são INFERRED pela ferramenta. Servem para navegação, não para evidência.

## Três grafos separados (ADR-0002)
Código (Graphify), científico (`biogen.kg`) e execução (orquestrador futuro), sem misturar permissões ou confiança.

## Grafo científico — contrato implementado (`src/biogen/kg.py`)
Ontologia: Species, Cultivar, Gene, Marker, Sequence, Trait, Observation, Experiment, Publication, Dataset. Arestas: DERIVED_FROM, HAS_MARKER, ASSOCIATED_WITH, MEASURED_IN, SUPPORTED_BY, CONTRADICTED_BY. Status: proposed, quarantined, approved, rejected.
Garantias testadas: aresta exige evidência existente (INV-01); só aresta aprovada é publicada e não pode ser retratada em silêncio (INV-02); evidência com SHA-256 conferido e imutável (INV-06); exportação JSON.
Pendente (S1–S2): fonte/localizador/método/confiança/versão por relação, persistência, NetworkX, GraphML. Associação não implica causalidade.

## GraphRAG (Sprint 3)
Resolver entidades → busca lexical/vetorial opcional → expandir vizinhança limitada (profundidade 2, até 20 resultados, ajustáveis por benchmark) → selecionar evidências → resposta citada ou abstenção. Testar ciclos, ambiguidade, evidência ausente, conflitos e isolamento. Neo4j só após benchmark.
