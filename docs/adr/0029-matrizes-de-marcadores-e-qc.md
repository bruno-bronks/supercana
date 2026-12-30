# ADR-0029: matrizes de marcadores, controle de qualidade e painel canônico

Data: 2026-12-30. Status: aceito pelo responsável. As quatro decisões da especificação foram tomadas em 2026-12-30, e a implementação foi autorizada no mesmo dia. Especificação: [marker-panel.md](../specs/marker-panel.md), etapa 1 (Etapa A da spec). Decisões anteriores: ADR-0026 a ADR-0028 (conjuntos abertos).

## Contexto
A revisão científica R-15 apontou que "marcadores" não tinha definição. O gate v4 conta uma cultivar como marcada quando a chave dela aparece num conjunto `markers`, e esse conjunto está sempre vazio. A spec decidiu:
- dosagem inteira com ploidia declarada;
- painel comum pela mesma referência e posição;
- identidade por mesmo conjunto ou por evidência literal;
- limites usuais de QC, fixados antes de ler qualquer matriz.

Esta ADR registra como a etapa 1 implementa a leitura, o QC e a gravação do painel.

## Decisão
1. **Mapeamento `markers.json` (INV-78):**
   - aponta para um arquivo de papel `genotype` de um conjunto registrado e para um arquivo de documentação do mesmo manifesto;
   - declara as colunas do marcador (identificador, cromossomo, posição, ref, alt);
   - declara a referência (nome e versão), a ploidia (2 a 20) e o alelo contado (`alt` ou `ref`), cada um com trecho literal. O trecho tem de trazer o valor declarado como token: "2.1" não casa com "2.10", e "R57" não casa com "R570";
   - os trechos são conferidos na documentação registrada com `jats.contains`;
   - códigos de faltante formam uma lista fechada. Código numérico é recusado, porque se confundiria com dose;
   - amostra → clone vem do nome da coluna ou de uma tabela registrada no manifesto;
   - todos os problemas do mapeamento são relatados de uma vez; campo desconhecido é recusado.
2. **Leitura:**
   - os bytes são lidos uma vez, e o SHA-256 registrado é conferido nesses mesmos bytes (`read_verified`);
   - a leitura reaproveita as funções de tabela da ADR-0027 (`table_lines`, `split_cells`): UTF-8, sem byte nulo, até 64 KB por linha;
   - limites: 200.000 marcadores e 5.000 amostras, além dos 50 MB por arquivo do manifesto;
   - toda dose tem de ser inteira e estar em 0..ploidia; caso contrário, a matriz inteira é recusada, com linha e coluna. Uma dose fora da faixa indica ploidia mal declarada, não uma linha ruim;
   - a dose do alelo de referência é convertida para dose do alternativo (ploidia − dose).
3. **Quarentena com motivo:**
   - linha de marcador: posição inválida, alelo inválido (fora de ACGT, ou ref = alt), cromossomo ausente, número de colunas diferente do cabeçalho, marcador repetido (mesmo cromossomo, posição e alelos);
   - amostra: cultivar não identificada (`classify` mais a regra de código da ADR-0027), clone repetido (todas as amostras do clone saem) ou amostra sem clone na tabela.
4. **QC pré-registrado (INV-79):**
   - a ordem é fixa: faltantes por marcador (≤ 20%), depois faltantes por clone (≤ 20%, nos marcadores restantes), depois frequência do alelo menor (≥ 0,05, pela fração de dose, nos clones restantes);
   - a conta é toda inteira (`faltantes × 5 > total`; `min(soma, ploidia × n − soma) × 20 < ploidia × n`), sem ponto flutuante. O valor exatamente no limite fica, e sempre dá o mesmo resultado;
   - um marcador sem nenhuma dose presente sai;
   - versão do protocolo: `QC_VERSION = "1"`. Mudar um limite exige nova versão, antes de ver dados.
5. **Matriz canônica:**
   - TSV com marcadores ordenados por cromossomo, posição, ref e alt (ordem de texto), e clones ordenados pela chave da cultivar;
   - célula faltante vira `NA`;
   - o hash dessa matriz não depende da ordem das linhas nem das colunas do arquivo, o que é verificado com teste de propriedade.
6. **Revisão:**
   - `markers check` não grava nada. Ele mostra as contagens antes e depois de cada filtro, os descartes com motivo, a quarentena, o protocolo e uma amostra de até 20 marcadores e 20 clones;
   - a amostra é sorteada com semente derivada do hash do mapeamento. O hash da amostra cobre mapeamento, matriz, contagens e amostra;
   - `markers import` exige `--reviewer humano` e o hash da amostra que o `check` mostrou.
7. **Gravação (INV-82):**
   - a matriz canônica vai para `BIOGEN_MARKERS_DIR/<slug do DOI>/<sha256>.tsv`. Um arquivo já presente só é reaproveitado se o hash bater; nunca é sobrescrito;
   - no inventário, `marker_panel` tem `UNIQUE (mapping_sha256, matrix_sha256)`, e `marker_clone` guarda a chave da cultivar, o id da amostra e a fração de faltantes nos marcadores finais. Os dois são gravados numa só transação;
   - reimportar devolve o mesmo painel. Outro mapeamento gera outro painel, e o antigo fica;
   - painel sem marcador ou sem clone após o QC não é gravado;
   - observações nunca são tocadas;
   - auditoria `markers.imported`, com hashes do manifesto, do arquivo, do mapeamento e da matriz, mais as contagens.

## Alternativas rejeitadas
- **Ponto flutuante nos limites:** 0,05 e 20% podem errar por arredondamento exatamente no limite.
- **Descartar só a linha com dose acima da ploidia:** esconderia uma ploidia mal declarada.
- **Manter uma das amostras repetidas:** a regra de escolha não foi decidida (ponto em aberto da spec).
- **Guardar a matriz no Git ou no backup:** ela é derivada e reprodutível a partir do arquivo registrado e do mapeamento.

## Consequências
- **Invariantes:** INV-78, INV-79 e INV-82, com testes de unidade, propriedade e contrato.
- **Gate:** o gate continua v4, e o conjunto `markers` continua vazio. Painel importado ainda não marca ninguém: isso exige vínculo de identidade (etapa 2, INV-80) e o check `panel` do gate v5 (INV-81).
- **Dados reais:** nenhuma matriz real foi lida. O primeiro uso depende de um conjunto com licença conferida pelo responsável.
