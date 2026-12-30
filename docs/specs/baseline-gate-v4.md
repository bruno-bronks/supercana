# Especificação — gate v4: alvos substitutos (fibra e TCH)

- **Estado:** aprovada pelo responsável em 2026-12-29. As quatro decisões estão abaixo, e as escolhas ficam registradas na [ADR-0025](../adr/0025-vocabulario-metodo-v2-tch.md).
  - Etapa 1 (vocabulário v2 e `trait:cane-yield`): implementada na Sprint 13.
  - Etapa 2 (gate v4): implementada na Sprint 13. Relatório em [baseline-decision-v4.md](../reports/baseline-decision-v4.md).
  - Sucedida pela v5 em 2026-12-30 ([marker-panel.md](marker-panel.md), ADR-0030): os alvos e os limites desta versão continuam valendo; mudam a marcação (vínculo de identidade) e o check novo `panel`.
- **Base:**
  - gate v3 ([baseline-gate.md](baseline-gate.md));
  - esquema de observação v2 ([observation-schema-v2.md](observation-schema-v2.md), ADR-0024);
  - pesquisa de dados abertos de 2026-12-29, registrada em docs/STATUS.md.
- **Fora do escopo:**
  - importar conjuntos abertos (exige spec própria, com conferência de licença por conjunto);
  - a especificação de marcadores (R-15);
  - código de treino;
  - mudar os limites numéricos.

## Problema
Os alvos primários do gate v3 quase não são medidos: biomassa seca anual da parte aérea e celulose do colmo.

A pesquisa de 2026-12-29 não achou nenhum conjunto aberto que junte esses alvos a marcadores. Os conjuntos abertos com marcadores medem outras coisas:
- produção de colmos (TCH, t/ha de massa fresca);
- fibra, ex.: LSU AgCenter e USDA-ARS, 567 clones e 20.451 SNPs, DOI 10.1002/tpg2.20545;
- Brix e componentes de produção.

Com o v3, o gate nunca abre com esses dados.

## Declaração de pré-registro
- **O que motivou a mudança:** esta versão foi decidida depois de saber quais conjuntos abertos existem (características medidas, número de clones). Nenhum modelo foi rodado e nenhum resultado foi visto.
- **Como o viés é limitado:**
  - os limites numéricos ficam iguais aos da v3;
  - os alvos substitutos são fixados aqui, antes de qualquer importação;
  - nada desta versão muda depois de importar dados, salvo por nova versão com motivo registrado.

## Regra central: alvos de energia e alvos substitutos
- **Coexistência:** os 5 grupos primários da v3 continuam valendo como **alvos de energia**. A v4 acrescenta **alvos substitutos**. Os dois níveis aparecem sempre no relatório, os de energia primeiro.
- **Registro do nível:** a decisão registra em `target_tier` (`energia` ou `substituto`) o nível do grupo que passou. Se grupos dos dois níveis passarem, o nível registrado é `energia`.
- **Só grupo-alvo decide:** só os 12 grupos-alvo podem abrir o gate. Um grupo observado fora deles (ex.: lignina) aparece no relatório com o nível "—", e mesmo passando nos checks não leva a treino. Na v3, qualquer grupo que passasse abria o gate. A v4 fecha essa porta para que todo treino tenha um nível declarado (INV-71).
- **Uso de um baseline substituto (INV-71):** um baseline treinado em alvo substituto **nunca** é apresentado como preditor de biomassa seca ou celulose.
  - Ele serve para validar o pipeline genótipo → fenótipo e a transferência entre fontes.
  - Também ordena clones em características que o melhoramento já mede.
  - Ligar TCH e fibra à biomassa seca exige teor de matéria seca medido. Isso é outra hipótese, com dados próprios.

## Mudanças de vocabulário (vocabulário de método v2)
**Nova característica:** `trait:cane-yield` (produção de colmos, TCH).

| Regra | Valor |
|---|---|
| unidade | `t/ha` (por colheita; nunca `t/ha/yr`, porque idade e ciclo variam) |
| base | só `fresh`: massa fresca de colmos é a definição do TCH |
| tecido | só `stalk` |
| léxico do grafo | rótulo "produção de colmos"; termos: cane yield, TCH, tons of cane per hectare, produtividade de colmos |

**Novas classes de método:**

| Classe | Vale para | Significado |
|---|---|---|
| `plot-weighing` | produção de colmos | colheita e pesagem dos colmos da parcela (massa fresca) |
| `press-method` | fibra | fibra estimada pelo bolo úmido da prensa hidráulica (ex.: método de Tanimoto, fórmula do sistema CONSECANA) |
| `direct-wash` | fibra | resíduo insolúvel em água, lavado e seco (determinação direta) |

**Classes existentes que passam a valer também para produção de colmos:**
- `model-estimate`: ex.: TCH estimado por número, altura e diâmetro de colmos. Nunca passa.
- `other`: nunca passa.

As demais classes não mudam.

**Fibra na base fresca:** a fibra industrial (fibra % cana) usa a base fresca. Hoje `trait:fiber` já aceita `fresh`. A v4 só a torna alvo. Fibra fresca e fibra seca nunca se somam, porque a base faz parte do grupo.

## Alvos substitutos (7 grupos, listados sempre)

| Característica | Unidade | Base | Tecido | Classes medidas |
|---|---|---|---|---|
| produção de colmos | t/ha | fresh | stalk | `plot-weighing` |
| fibra | % | fresh | stalk | `press-method`, `direct-wash`, `nir-prediction` |
| fibra | % | dry | stalk | `two-stage-acid`, `detergent`, `nir-prediction` |

Cada combinação de classe forma um grupo próprio: 1 + 3 + 3 = 7 grupos. Classes nunca se somam (INV-70).

## Regras herdadas e ajustes

**Limites (iguais à v3):**
- 30 cultivares elegíveis;
- 3 fontes independentes;
- 2 dobras, cada uma com ≥ 10 cultivares exclusivas;
- 30 cultivares com marcadores;
- check de contexto.

**Validação e fontes (iguais à v3):**
- leave-one-source-out agrupado por fonte e cultivar;
- fonte = publicações ligadas por um mesmo ensaio.

**Ciclo:** cana-planta e socas entram no mesmo grupo. O ciclo já é campo obrigatório do check de contexto e deve ser covariável do modelo. Separar por ciclo dividiria os dados sem ganho de independência.

**Elegibilidade (mudança):**
- **Regra nova:** elegível = cultivar com genótipo no relatório ENA **ou** com linha na matriz de marcadores.
- **Por quê:** os clones de programas de melhoramento (ex.: os clones de estágio 2 da LSU) não estão no catálogo ENA, mas trazem marcadores próprios.
- **Efeito hoje:** como ainda não há fonte de marcadores, esta regra ainda não muda nada.

## Dependências antes de qualquer treino
1. **Especificação de marcadores (R-15).** Ela deve exigir um **painel comum entre fontes**: posições na mesma referência, ex.: R570.
   - O leave-one-source-out treina numa fonte e testa em outra. Com plataformas diferentes (GBS, captura, DArT) e sem interseção de marcadores, a validação não existe.
   - A v4 não avalia o painel comum. Isso fica para a spec de marcadores.
2. **Spec de importação de conjuntos abertos:**
   - licença por conjunto (os dois do Dryad não informam licença);
   - proveniência e hash dos arquivos;
   - mapeamento para o esquema de observação, com revisão humana.

## Decisão esperada com os dados de hoje
**Não treinar.** Hoje há:
- 0 observações de produção de colmos;
- 0 observações de fibra fresca;
- 7 de fibra seca do colmo (`two-stage-acid`), com 6 elegíveis de 30;
- 0 marcadores.

## Invariantes
- **INV-71:**
  - `target_tier` acompanha toda decisão de treinar;
  - um grupo substituto nunca é rotulado como alvo de energia;
  - o relatório lista os 12 grupos (5 de energia e 7 substitutos), mesmo vazios.
- **INV-72:**
  - `trait:cane-yield` só aceita `t/ha`, base `fresh`, tecido `stalk` e classes compatíveis (`plot-weighing`, `model-estimate`, `other`);
  - rascunho que viole é inválido no `check`;
  - `press-method` e `direct-wash` valem só para fibra.
- **INV-70** (mantido): classes e tecidos diferentes nunca se somam; `other`, `model-estimate` e `unclassified` nunca passam.

## Testes (TDD)
- **Unidade e propriedade:**
  - compatibilidade característica × unidade × base × tecido × classe para o novo traço e as novas classes;
  - `target_tier` com grupos dos dois níveis passando;
  - elegibilidade por marcadores sem genótipo ENA.
- **Contrato:**
  - `check` e revisão recusam TCH seco, em `t/ha/yr` ou fora do colmo;
  - exportação e tela web mostram o nível do grupo.
- **Gate v4:**
  - decisão dourada com dados sintéticos;
  - relatório real `docs/reports/baseline-decision-v4.md`;
  - fingerprint v3 inalterado para entradas v3.
- **Mutação:** nos módulos alterados, como nas sprints anteriores.
- **Grafo:** o novo termo do léxico tem testes de extração e atualização revisada dos goldens afetados.

## Entregas (duas etapas, uma sprint)
1. **Etapa 1:**
   - vocabulário de método v2 e `trait:cane-yield` (inventário, curadoria, léxico do grafo, tela web);
   - ADR-0025.
2. **Etapa 2:**
   - gate v4 (`PROTOCOL_VERSION = "4"`, alvos substitutos, `target_tier`, elegibilidade por marcadores);
   - relatório v4 como padrão da CLI;
   - v3 registrada como substituída;
   - documentação sincronizada.

## Decisões do responsável (2026-12-29)
1. **Alvos:** os alvos de energia e os substitutos coexistem. A alternativa era substituir os alvos da v3.
2. **Fibra:** conta nas duas bases, fresca e seca, em grupos separados. A alternativa era só fibra fresca.
3. **Ciclo:** os ciclos ficam juntos, com o ciclo como covariável obrigatória. A alternativa era um grupo por ciclo.
4. **Elegibilidade:** vale também para quem tem matriz de marcadores, além do genótipo ENA. A alternativa era só o genótipo ENA.
