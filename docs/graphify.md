# Graphify, grafos e GraphRAG

## Graphify (grafo de código) — identificado e restrito (ADR-0006)
- Pacote: PyPI `graphifyy` 0.9.91 (dois "y") → https://github.com/Graphify-Labs/graphify, Apache-2.0, tag v0.9.91 = `10130e79`. Verificado em 2026-12-10.
- Uso permitido: `uv run python scripts/graphify_code.py [alvo=.]`. Executa só `graphify update` (AST local, sem LLM) com ambiente sem chaves e alvo dentro do repositório. Saída em `graphify-out/` (ignorado pelo Git).
- Proibido até nova revisão: `install`, `hook install`, `add`, `clone`, `--neo4j-push`/`--falkordb-push`, `graphify-mcp`, modo semântico com LLM.
- Primeira execução (2026-12-10, commit af33bd21): 460 nós, 977 arestas, 69 comunidades; custo de tokens 0. Use `graphify query "<pergunta>" --budget 1500` sobre `graphify-out/graph.json` para navegar sem ler arquivos inteiros (Context Engineering).
- Limitação: 25% das arestas são INFERRED pela ferramenta. Servem para navegação, não para evidência.
- **Validação (Sprint 2, 2026-12-11):** `scripts/graphify_validate.py` compara pares (arquivo, linha) do Graphify com um oráculo `ast` da stdlib, em 63+ arquivos de src/scripts/tests e com o grafo recém-gerado (o relatório marca `stale` se o código for mais novo que o grafo):
  | Categoria | Precisão | Recall | Casos |
  |---|---|---|---|
  | imports | 100% | 97,6% | 280/287 |
  | classes | 100% | 98,3% | 57/58 |
  | funções e métodos | 100% | 99,75% | 407/408 |

  Todas as perdas foram explicadas: (a) uma aresta por módulo e arquivo, então um segundo `import` do mesmo módulo some; (b) uma classe definida dentro de função não é extraída; (c) um setter de `@property` funde com o getter de mesmo nome. Conclusão: as arestas EXTRACTED servem para navegação e mapa de dependências; para afirmações exatas sobre o código, usar o `ast`.

## Três grafos separados (ADR-0002)
Código (Graphify), científico (`biogen.kg`) e execução (orquestrador futuro), sem misturar permissões ou confiança.

## Grafo científico — contrato implementado (`src/biogen/kg.py`)
Ontologia: Species, Cultivar, Gene, Marker, Sequence, Trait, Observation, Experiment, Publication, Dataset. Arestas: DERIVED_FROM, HAS_MARKER, ASSOCIATED_WITH, MEASURED_IN, SUPPORTED_BY, CONTRADICTED_BY. Status: proposed, quarantined, approved, rejected.
Garantias testadas: aresta exige evidência existente (INV-01); só aresta aprovada é publicada e não pode ser retratada em silêncio (INV-02); evidência com SHA-256 conferido e imutável (INV-06); exportação JSON.
Sprint 2 (docs/specs/scientific-graph.md, ADR-0011): entidades, versão e histórico por aresta, persistência SQLite revalidada, exportação JSON/GraphML, consulta com evidência ou abstenção e `MENTIONS` léxico no título (sempre `proposed`). NetworkX adiado. Associação não implica causalidade.

## GraphRAG (Sprint 3)
Implementado em `src/biogen/graphrag.py` ([spec](specs/hybrid-search-graphrag.md), ADR-0012): resolve entidades do léxico → busca lexical (FTS5) e vetorial esparsa → vizinhança limitada no grafo (opcional) → fusão RRF → evidência com SHA-256 conferido → resposta extrativa citada ou abstenção. O benchmark da Sprint 3 mostrou que expandir pelas `MENTIONS` piora a recuperação (nDCG 0,80 → 0,44), e por isso a profundidade padrão é 0. Neo4j continua adiado: nada no benchmark o justifica.
