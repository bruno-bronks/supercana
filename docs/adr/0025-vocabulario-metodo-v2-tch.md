# ADR-0025: vocabulário de método v2, produção de colmos (TCH) e gate v4

Data: 2026-12-29. Status: aceito pelo responsável. As quatro decisões da especificação foram respondidas e a implementação autorizada em 2026-12-29. Especificação: [baseline-gate-v4.md](../specs/baseline-gate-v4.md).

## Contexto
- **Alvos do gate v3:** biomassa seca anual da parte aérea e celulose do colmo. Em 2026-12-29, uma pesquisa de dados abertos não achou nenhum conjunto que junte esses alvos a marcadores.
- **O que os conjuntos abertos medem:** produção de colmos (TCH, massa fresca) e fibra.
- **O que o esquema v2 não tem:**
  - uma característica para TCH. A biomassa só aceita base seca, e não deve virar massa fresca;
  - classes para a fibra industrial (fibra % cana), que é medida pela prensa hidráulica ou por lavagem do resíduo.

## Decisão
1. **Característica nova `trait:cane-yield`:**
   - unidade `t/ha` por colheita;
   - só base `fresh`, só tecido `stalk` (INV-72);
   - a regra vale no `check`, na revisão e na gravação, nos caminhos v1 e curado;
   - entra no escopo da curadoria e no léxico do grafo, versão `2026-12-29.1`, com os termos cane yield, TCH, tons of cane per hectare e produtividade ou produção de colmos.
2. **Vocabulário de método v2:**
   - **classes novas:** `plot-weighing` (pesagem dos colmos, só TCH), `press-method` (prensa hidráulica, só fibra) e `direct-wash` (resíduo insolúvel lavado e seco, só fibra);
   - **classes que passam a valer também para TCH:** `model-estimate` e `other`, que continuam sem nunca passar no gate;
   - **classes da v1:** não mudam.
3. **Gate v4:** na etapa 2 da Sprint 13, entra o gate v4 com as decisões da especificação:
   - alvos de energia e alvos substitutos coexistem;
   - a fibra conta nas duas bases;
   - os ciclos ficam juntos, com o ciclo como covariável;
   - a elegibilidade vale também para clones com matriz de marcadores;
   - só os 12 grupos-alvo (5 de energia e 7 substitutos) decidem. Um grupo observado fora deles nunca abre o gate. Na v3, qualquer grupo que passasse abria. A mudança garante que todo treino tenha nível declarado (`target_tier`, INV-71).

## Alternativas rejeitadas
- **TCH como `trait:biomass` em base fresca:** misturaria massa fresca e seca na mesma característica. Isso contraria a regra "biomassa só em base seca" da curadoria e o rótulo dos alvos de energia.
- **Fibra industrial em `other`:** `other` nunca passa no gate. Assim a fibra % cana, o dado mais comum, nunca contaria.
- **Tecido livre para TCH:** TCH é, por definição, massa de colmos.

## Consequências
- **Invariante:** INV-72. Os testes de léxico e de grafo passam a contar 11 termos.
- **Registros já gravados:** os 87 não mudam. Nenhum usa as classes ou a característica novas.
- **Gate:** com os dados de hoje, a decisão continua "não treinar". A etapa 2 registra isso no relatório v4.
