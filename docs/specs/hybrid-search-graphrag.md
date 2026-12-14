# Especificação — busca híbrida, GraphRAG, cache e orçamento (Sprint 3)
Requisitos: RF04 (pesquisa híbrida com fontes recuperáveis ou abstenção), RF09/RNF07 (roteamento e orçamento). Decisão: [ADR-0012](../adr/0012-busca-hibrida-local.md). Aceite da sprint: benchmark comparativo.

## Escopo
- Corpus: publicações do catálogo (só título; resumos não são armazenados, ver ADR-0009).
- Modos: `lexical`, `vector`, `hybrid` e `graphrag`.
- Tudo local, stdlib, sem dependência nova e sem chamada a API paga. A síntese por LLM é só **planejada** (roteamento + orçamento); nenhum cliente de LLM é implementado nesta sprint.

## Componentes
| Módulo | Função |
|---|---|
| `search.py` | Índice lexical (SQLite FTS5, BM25, tokenizador `porter unicode61 remove_diacritics 2`), índice vetorial esparso (TF-IDF de n-gramas de caracteres 3–5, cosseno) e fusão por Reciprocal Rank Fusion (k = 60). |
| `graphrag.py` | Resolve entidades do léxico na consulta, recupera pela busca híbrida, expande a vizinhança no grafo de forma limitada, seleciona evidência verificada e responde com citações ou se abstém. Planeja a síntese com router + orçamento. |
| `cache.py` | Cache de respostas em SQLite, com chave derivada da consulta normalizada, dos parâmetros e da impressão digital do corpus, do grafo, do léxico e do código. |
| `scripts/benchmark_search.py` | Mede todos os modos contra `benchmarks/sprint3/queries.json`. |

## Contrato da consulta
- Texto: 1 a 512 caracteres após `strip`; fora disso é erro de entrada (exit 2 na CLI).
- `k` (resultados): 1 a 50. Expansão: profundidade 0 a 3, contada em níveis de publicação (1 = publicações que mencionam as entidades da consulta; 2 = também as ligadas a elas por uma entidade em comum). **Padrão 0, decidido pelo benchmark** (ver abaixo). No máximo 20 publicações vindas do grafo (1 a 50).
- Tokens: texto normalizado (NFKD, sem acentos, minúsculas), `[a-z0-9]+`, sem stopwords (lista fixa EN/PT) e com pelo menos 2 caracteres.

## Abstenção
O modo `graphrag` se abstém quando:
1. a consulta não tem nenhum token útil; ou
2. nenhuma entidade do léxico foi resolvida **e** nenhum título cobre pelo menos metade dos tokens da consulta (comparação por radical: os 5 primeiros caracteres); ou
3. nenhum resultado tem evidência verificada.

Os modos `lexical`, `vector` e `hybrid` só devolvem a lista ordenada. Neles, a abstenção é medida aplicando a regra 2 ao topo da lista.

## Invariantes
- **INV-23** — Texto de consulta é dado. A expressão FTS5 é montada só com tokens `[a-z0-9]+` entre aspas e unidos por `OR`. Nenhuma entrada provoca erro de sintaxe FTS nem altera a semântica da busca.
- **INV-24** — Determinismo. Mesmo corpus e mesma consulta produzem a mesma ordem; empates são desfeitos pelo id.
- **INV-25** — GraphRAG fundamentado e limitado. Todo resultado é uma publicação do corpus com pelo menos uma evidência cujo SHA-256 confere. A expansão termina em grafos com ciclos e respeita profundidade e teto de nós.
- **INV-26** — Cache transparente. Um acerto devolve exatamente o que seria recalculado. Mudar corpus, grafo, léxico, código ou parâmetros muda a chave. Entrada adulterada é descartada (hash do valor conferido na leitura). O tamanho é limitado, com descarte das entradas mais antigas.
- **INV-27** — Síntese nunca chama API quando `BIOGEN_EXTERNAL_API_ENABLED=false` ou o orçamento não cobre a estimativa. A decisão de roteamento e o motivo ficam no resultado, e o ledger não é cobrado por uma chamada que não acontece.

## Benchmark (aceite)
- Corpus congelado: `benchmarks/sprint3/corpus.jsonl` (153 títulos OpenAlex, CC0, SHA-256 registrado).
- Julgamentos: `benchmarks/sprint3/queries.json` — 22 consultas no escopo (2 em português) e 5 fora de escopo. Gravados **antes** de existir qualquer modo de busca (commit 06c085b). São rótulos provisórios do Claude, julgados só pelos títulos e **sem revisão humana**.
- Métricas por modo: P@5, R@10, nDCG@10, MRR, acurácia de abstenção (fora de escopo abstém, no escopo responde) e latência p50/p95.
- Comparação: `lexical` × `vector` × `hybrid` × `graphrag`. Nenhum modo é declarado melhor antes da medição. O relatório registra os números reais, inclusive quando o modo mais complexo perde.

## Limitações conhecidas
- Só títulos: a recuperação não vê resumo nem texto completo.
- O "vetorial" é esparso e lexical (n-gramas). Não captura sinônimos como um embedding denso. Embeddings densos exigem dependência e download de modelo, o que depende de autorização (ADR-0012).
- Os julgamentos são de um único anotador, que também escreveu o sistema. A mitigação é registrá-los antes da implementação, mas a revisão humana continua pendente.

## Resultado do benchmark (2026-12-14, `reports/benchmark-sprint3.json`)
k = 10; 22 consultas no escopo e 5 fora dele; latência = mediana de 3 execuções por consulta, em ms.

| Modo | P@5 | R@10 | nDCG@10 | MRR | Respondeu no escopo | Absteve fora | p50 / p95 |
|---|---|---|---|---|---|---|---|
| lexical | 0,536 | 0,796 | 0,773 | 0,856 | 20/22 | 5/5 | 0,46 / 0,67 |
| vector | 0,482 | 0,802 | 0,739 | 0,822 | 20/22 | 5/5 | 2,17 / 3,81 |
| hybrid | 0,509 | 0,826 | 0,774 | 0,856 | 20/22 | 5/5 | 2,73 / 3,97 |
| graphrag, profundidade 0 | 0,536 | **0,857** | **0,798** | **0,883** | **22/22** | 5/5 | 3,59 / 4,57 |
| graphrag, profundidade 1 | 0,264 | 0,597 | 0,445 | 0,454 | 22/22 | 5/5 | 3,62 / 4,48 |
| graphrag, profundidade 2 | 0,264 | 0,597 | 0,445 | 0,454 | 22/22 | 5/5 | 3,63 / 4,42 |

Leitura:
- **A expansão pelo grafo piora a recuperação** (nDCG 0,80 → 0,44). O grafo atual só tem `MENTIONS` extraídas dos mesmos títulos, então não traz informação nova. Além disso, `species:saccharum_spp` aparece em 124 de 153 títulos e não discrimina. Profundidades 1 e 2 empatam porque o teto de 20 já se esgota no nível 1. Por isso o padrão passou a ser 0, e a expansão segue disponível para quando o grafo tiver relações que não venham do texto (associações revisadas, citações).
- O ganho do GraphRAG com profundidade 0 sobre a busca híbrida vem da **resolução de entidades**. Nas 2 consultas em português, a busca textual se abstém (cobertura baixa), e o léxico reconhece "cana-energia" e "fibra".
- A busca híbrida melhora R@10 em relação à lexical, mas perde em P@5 (0,509 × 0,536). A busca vetorial esparsa sozinha é a pior em precisão.
- Os 5 modos acertaram as 5 abstenções fora de escopo.
- Ressalvas: os julgamentos são provisórios e de um único anotador; com 22 consultas, as diferenças pequenas (como lexical × hybrid) não são estatisticamente confiáveis; e o padrão foi escolhido olhando as mesmas consultas, sem conjunto separado. Validar exige consultas novas com julgamento humano.
