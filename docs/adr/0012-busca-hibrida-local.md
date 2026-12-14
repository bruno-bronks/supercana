# ADR-0012 — Busca híbrida local com stdlib (FTS5 + TF-IDF de n-gramas + RRF)
Status: aceito (Sprint 3, 2026-12-14).

## Contexto
RF04 pede pesquisa híbrida com fontes recuperáveis ou abstenção. As diretrizes priorizam ferramentas gratuitas, locais e open source, e o runtime é só stdlib (ADR-0007). Instalar dependências exige autorização. O corpus atual tem 153 títulos.

## Decisão
- Lexical: SQLite FTS5 (já incluído no Python 3.13; SQLite 3.50.4 verificado) com BM25 e tokenizador `porter unicode61 remove_diacritics 2`. O índice é em memória e reconstruído a cada execução; em 153 documentos isso custa milissegundos.
- Vetorial: TF-IDF esparso de n-gramas de caracteres (3–5) com cosseno, implementado em Python puro. Tolera variação morfológica e parte da diferença entre inglês e português ("fibra"/"fiber"), mas **não é semântico**.
- Fusão: Reciprocal Rank Fusion (k = 60), que dispensa calibrar escalas de score diferentes.
- Grafo: a vizinhança do grafo da Sprint 2 entra como mais uma lista na fusão.

## Alternativas adiadas
- Embeddings densos (sentence-transformers, ONNX e similares): exigem dependência nova e download de modelo. Ficam para quando houver autorização **e** o benchmark mostrar perda que justifique o custo.
- Neo4j, Elasticsearch e OpenSearch: serviços externos, sem ganho comprovado nesta escala.

## Consequências
- Zero custo e zero rede na busca; resultado determinístico e testável.
- O teto de qualidade é limitado pela ausência de semântica e de resumos. O benchmark registra essa perda em vez de escondê-la.
